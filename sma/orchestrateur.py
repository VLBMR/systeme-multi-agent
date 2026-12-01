"""Le chef d'orchestre : enchaîne cerveau → routeur → (recherche) → spécialiste ⇄ vérificateur → archiviste."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable

from . import agents_systeme as ag
from .config import Config
from .connaissances import BaseConnaissances
from .llm import LLM, LLMProtocole
from .registre import Registre

log = logging.getLogger(__name__)


@dataclass
class Resultat:
    id: str
    demande: str
    reponse: str
    valide: bool
    agent: str
    agent_cree: bool
    essais: int
    note: int | None
    problemes_restants: list[str] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)
    document_id: int | None = None
    journal: list[str] = field(default_factory=list)

    def en_texte(self) -> str:
        entete = [
            f"Agent : {self.agent}" + (" (créé pour cette demande)" if self.agent_cree else ""),
            f"Essais : {self.essais}" + (f" · note du vérificateur : {self.note}/10" if self.note is not None else ""),
        ]
        if self.valide:
            entete.append(
                "Statut : validé par le vérificateur"
                + (f", enregistré dans la base (document #{self.document_id})" if self.document_id else "")
            )
        else:
            entete.append("Statut : NON validé après le nombre maximal d'essais. Dernière version ci-dessous.")
            entete += [f"  - {p}" for p in self.problemes_restants]
        texte = "\n".join(entete) + "\n\n" + self.reponse
        if self.sources:
            texte += "\n\nSources web :\n" + "\n".join(f"- {s['titre']} : {s['url']}" for s in self.sources)
        return texte


class Systeme:
    def __init__(self, config: Config | None = None, llm: LLMProtocole | None = None):
        self.config = config or Config.depuis_env()
        self.base = BaseConnaissances(self.config.fichier_base)
        self.registre = Registre(self.config.dossier_agents)
        self.llm = llm or LLM(self.config)
        self._travaux: dict[str, dict] = {}
        self._verrou = threading.Lock()

    # ------------------------------------------------------------------ traitement d'une demande
    def traiter(self, demande: str, progression: Callable[[str], None] | None = None) -> Resultat:
        identifiant = uuid.uuid4().hex[:10]
        journal: list[str] = []

        def noter(message: str) -> None:
            horodatage = datetime.now(timezone.utc).strftime("%H:%M:%S")
            journal.append(f"{horodatage} {message}")
            log.info(message)
            if progression:
                progression(message)

        # 1. Cerveau : comprendre la demande
        noter("Cerveau : analyse de la demande")
        analyse = ag.analyser(self.llm, self.base, demande)
        noter(f"Cerveau : tâche = {analyse.tache[:200]}")

        # 2. Base de connaissances : documents utiles
        documents = {}
        for requete in [demande, *analyse.mots_cles_connaissances]:
            for doc in self.base.chercher(requete, limite=3):
                documents[doc.id] = doc
        contexte = ag.formater_documents(list(documents.values())[:8])
        if documents:
            noter(f"Base de connaissances : {len(documents)} document(s) pertinent(s)")

        # 3. Recherche web si nécessaire
        sources: list[dict[str, str]] = []
        if analyse.besoin_recherche_web and analyse.questions_recherche:
            noter(f"Recherche web : {len(analyse.questions_recherche)} question(s)")
            recherche = ag.rechercher(self.llm, self.base, analyse.questions_recherche, analyse.tache)
            sources = recherche.sources
            if recherche.texte:
                contexte = (contexte + "\n\n" if contexte else "") + "Résultats de la recherche web :\n" + recherche.texte

        # 4. Routeur : choisir (ou créer) l'agent spécialisé
        agent, cree = ag.router(self.llm, self.registre, analyse)
        noter(f"Routeur : agent « {agent.nom} »" + (" créé" if cree else " choisi"))

        # 5. Production ⇄ vérification (au plus max_essais)
        production, verdict = "", None
        essai = 0
        for essai in range(1, self.config.max_essais + 1):
            noter(f"Agent {agent.nom} : essai {essai}/{self.config.max_essais}")
            resultat = ag.produire(self.llm, self.base, agent, analyse, contexte, production or None, verdict)
            production = resultat.texte
            sources += resultat.sources
            verdict = ag.verifier(self.llm, analyse, contexte, production)
            noter(f"Vérificateur : {'validé' if verdict.valide else 'rejeté'} (note {verdict.note}/10)")
            if verdict.valide:
                break

        # 6. Archiviste : enregistrer le résultat validé
        document_id = None
        if verdict and verdict.valide:
            document_id = ag.archiver(self.llm, self.base, demande, analyse, agent, production)
            noter(f"Archiviste : enregistré comme document #{document_id}")

        resultat = Resultat(
            id=identifiant,
            demande=demande,
            reponse=production,
            valide=bool(verdict and verdict.valide),
            agent=agent.nom,
            agent_cree=cree,
            essais=essai,
            note=verdict.note if verdict else None,
            problemes_restants=[] if (verdict and verdict.valide) else (verdict.problemes if verdict else []),
            sources=_uniques(sources),
            document_id=document_id,
            journal=journal,
        )
        self._sauver_historique(resultat, analyse)
        return resultat

    def _sauver_historique(self, resultat: Resultat, analyse: ag.Analyse) -> None:
        dossier = self.config.dossier_donnees / "historique"
        dossier.mkdir(parents=True, exist_ok=True)
        contenu = {"resultat": asdict(resultat), "analyse": analyse.model_dump()}
        (dossier / f"{resultat.id}.json").write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------ demandes en arrière-plan
    def lancer(self, demande: str) -> str:
        """Lance une demande dans un fil séparé et renvoie son identifiant de suivi."""
        identifiant = uuid.uuid4().hex[:8]
        travail = {"etat": "en cours", "demande": demande, "journal": [], "resultat": None, "erreur": None}
        with self._verrou:
            self._travaux[identifiant] = travail

        def executer() -> None:
            try:
                travail["resultat"] = self.traiter(demande, progression=travail["journal"].append)
                travail["etat"] = "terminé"
            except Exception as erreur:  # noqa: BLE001
                log.exception("Échec de la demande %s", identifiant)
                travail["erreur"] = str(erreur)
                travail["etat"] = "échec"

        threading.Thread(target=executer, daemon=True, name=f"demande-{identifiant}").start()
        return identifiant

    def suivre(self, identifiant: str) -> dict | None:
        with self._verrou:
            return self._travaux.get(identifiant)


def _uniques(sources: list[dict[str, str]]) -> list[dict[str, str]]:
    vus, sortie = set(), []
    for s in sources:
        if s["url"] not in vus:
            vus.add(s["url"])
            sortie.append(s)
    return sortie
