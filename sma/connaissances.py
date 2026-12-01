"""Base de connaissances interne, partagée par tous les agents.

Elle contient trois sortes de documents :

* `source`    : documents fournis par Victor (textes, notes, fichiers ajoutés) ;
* `recherche` : synthèses produites par l'agent de recherche web ;
* `production`: résultats validés par le vérificateur (code, textes...).

Stockage : un fichier SQLite avec index plein texte (FTS5), sans service externe.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

TYPES = ("source", "recherche", "production")
EXTENSIONS_TEXTE = {".txt", ".md", ".markdown", ".py", ".json", ".csv", ".html", ".xml", ".yaml", ".yml", ".rst"}


@dataclass
class Document:
    id: int
    type: str
    titre: str
    resume: str
    contenu: str
    etiquettes: list[str]
    origine: str
    cree_le: str

    def apercu(self, longueur: int = 300) -> str:
        texte = self.resume or self.contenu
        return texte[:longueur] + ("…" if len(texte) > longueur else "")


class BaseConnaissances:
    def __init__(self, chemin: Path | str):
        self.chemin = Path(chemin)
        if str(chemin) != ":memory:":
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
        self._verrou = threading.Lock()
        self._cnx = sqlite3.connect(str(chemin), check_same_thread=False)
        self._cnx.row_factory = sqlite3.Row
        self._creer_tables()

    def _creer_tables(self) -> None:
        with self._verrou, self._cnx:
            self._cnx.execute(
                """CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL,
                    titre TEXT NOT NULL,
                    resume TEXT NOT NULL DEFAULT '',
                    contenu TEXT NOT NULL,
                    etiquettes TEXT NOT NULL DEFAULT '[]',
                    origine TEXT NOT NULL DEFAULT '',
                    cree_le TEXT NOT NULL
                )"""
            )
            self._cnx.execute(
                """CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
                    titre, resume, contenu, etiquettes,
                    content='documents', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
                )"""
            )
            self._cnx.execute(
                """CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN
                    INSERT INTO documents_fts(rowid, titre, resume, contenu, etiquettes)
                    VALUES (new.id, new.titre, new.resume, new.contenu, new.etiquettes);
                END"""
            )
            self._cnx.execute(
                """CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN
                    INSERT INTO documents_fts(documents_fts, rowid, titre, resume, contenu, etiquettes)
                    VALUES ('delete', old.id, old.titre, old.resume, old.contenu, old.etiquettes);
                END"""
            )

    # ------------------------------------------------------------------ écriture
    def ajouter(
        self,
        *,
        type: str,
        titre: str,
        contenu: str,
        resume: str = "",
        etiquettes: list[str] | None = None,
        origine: str = "",
    ) -> int:
        if type not in TYPES:
            raise ValueError(f"Type inconnu : {type} (attendu : {', '.join(TYPES)})")
        with self._verrou, self._cnx:
            curseur = self._cnx.execute(
                "INSERT INTO documents (type, titre, resume, contenu, etiquettes, origine, cree_le) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    type,
                    titre.strip() or "Sans titre",
                    resume.strip(),
                    contenu,
                    json.dumps(etiquettes or [], ensure_ascii=False),
                    origine,
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                ),
            )
            return int(curseur.lastrowid)

    def importer_fichier(self, chemin: Path | str, etiquettes: list[str] | None = None) -> int:
        chemin = Path(chemin).expanduser()
        if chemin.suffix.lower() == ".pdf":
            contenu = _lire_pdf(chemin)
        else:
            contenu = chemin.read_text(encoding="utf-8", errors="replace")
        return self.ajouter(
            type="source", titre=chemin.name, contenu=contenu, etiquettes=etiquettes, origine=str(chemin)
        )

    def importer_dossier(self, dossier: Path | str) -> list[int]:
        ids = []
        for fichier in sorted(Path(dossier).expanduser().rglob("*")):
            if fichier.is_file() and (fichier.suffix.lower() in EXTENSIONS_TEXTE or fichier.suffix.lower() == ".pdf"):
                if not self._deja_importe(str(fichier)):
                    ids.append(self.importer_fichier(fichier))
        return ids

    def _deja_importe(self, origine: str) -> bool:
        with self._verrou:
            ligne = self._cnx.execute("SELECT 1 FROM documents WHERE origine = ? LIMIT 1", (origine,)).fetchone()
        return ligne is not None

    def supprimer(self, id: int) -> bool:
        with self._verrou, self._cnx:
            return self._cnx.execute("DELETE FROM documents WHERE id = ?", (id,)).rowcount > 0

    # ------------------------------------------------------------------ lecture
    def lire(self, id: int) -> Document | None:
        with self._verrou:
            ligne = self._cnx.execute("SELECT * FROM documents WHERE id = ?", (id,)).fetchone()
        return _document(ligne) if ligne else None

    def lister(self, type: str | None = None, limite: int = 50) -> list[Document]:
        requete, params = "SELECT * FROM documents", []
        if type:
            requete += " WHERE type = ?"
            params.append(type)
        requete += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        with self._verrou:
            return [_document(l) for l in self._cnx.execute(requete, params).fetchall()]

    def chercher(self, requete: str, limite: int = 5, type: str | None = None) -> list[Document]:
        """Recherche plein texte : tous les mots d'abord, puis n'importe lequel en secours."""
        mots = [m for m in re.findall(r"\w+", requete.lower()) if len(m) > 1]
        if not mots:
            return []
        for operateur in (" AND ", " OR "):
            expression = operateur.join(f'"{m}"*' for m in mots)
            sql = (
                "SELECT d.* FROM documents_fts f JOIN documents d ON d.id = f.rowid "
                "WHERE documents_fts MATCH ?" + (" AND d.type = ?" if type else "") + " ORDER BY bm25(documents_fts) LIMIT ?"
            )
            params: list = [expression] + ([type] if type else []) + [limite]
            with self._verrou:
                lignes = self._cnx.execute(sql, params).fetchall()
            if lignes:
                return [_document(l) for l in lignes]
        return []

    def fermer(self) -> None:
        self._cnx.close()


def _document(ligne: sqlite3.Row) -> Document:
    return Document(
        id=ligne["id"],
        type=ligne["type"],
        titre=ligne["titre"],
        resume=ligne["resume"],
        contenu=ligne["contenu"],
        etiquettes=json.loads(ligne["etiquettes"]),
        origine=ligne["origine"],
        cree_le=ligne["cree_le"],
    )


def _lire_pdf(chemin: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as erreur:
        raise RuntimeError("Pour importer des PDF, installez pypdf : pip install pypdf") from erreur
    return "\n\n".join(page.extract_text() or "" for page in PdfReader(str(chemin)).pages)
