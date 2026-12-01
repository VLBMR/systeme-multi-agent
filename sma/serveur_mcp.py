"""Serveur MCP : expose le système multi-agent comme connecteur dans l'application Claude.

Deux modes :
* stdio (par défaut) pour Claude Desktop sur le même ordinateur ;
* HTTP (`--http`) pour un connecteur personnalisé accessible par une URL.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

import anyio
from mcp.server.mcpserver import MCPServer

from .orchestrateur import Systeme

INSTRUCTIONS = """Système multi-agent de Victor. Quand Victor demande de produire quelque chose (code, texte, document...)
et veut passer par son système, appelle `traiter_demande` avec sa demande complète, telle qu'il l'a formulée.
Le système choisit l'agent spécialisé, fait vérifier le résultat (jusqu'à 5 essais) et l'enregistre dans sa base de connaissances.
Pour une longue tâche, préfère `lancer_demande` puis `suivre_demande`.
Pour ajouter des documents de référence, utilise `ajouter_source`."""

_systeme: Systeme | None = None


def systeme() -> Systeme:
    global _systeme
    if _systeme is None:
        _systeme = Systeme()
    return _systeme


def creer_serveur() -> MCPServer:
    serveur = MCPServer(name="systeme-multi-agent", instructions=INSTRUCTIONS, version="0.1.0")

    @serveur.tool()
    async def traiter_demande(demande: str) -> str:
        """Envoie une demande au système multi-agent et attend le résultat validé.

        Le cerveau analyse la demande, le routeur choisit (ou crée) l'agent spécialisé, une recherche web
        est faite si besoin, le vérificateur contrôle le résultat (5 essais maximum), puis le résultat
        validé est enregistré dans la base de connaissances. Peut prendre plusieurs minutes.
        """
        resultat = await anyio.to_thread.run_sync(systeme().traiter, demande)
        return resultat.en_texte()

    @serveur.tool()
    def lancer_demande(demande: str) -> str:
        """Lance une demande en arrière-plan et renvoie tout de suite un identifiant de suivi.
        Utiliser ensuite `suivre_demande` avec cet identifiant."""
        identifiant = systeme().lancer(demande)
        return f"Demande lancée. Identifiant de suivi : {identifiant}"

    @serveur.tool()
    def suivre_demande(identifiant: str) -> str:
        """Donne l'état d'une demande lancée avec `lancer_demande` et son résultat quand elle est terminée."""
        travail = systeme().suivre(identifiant)
        if travail is None:
            return f"Aucune demande avec l'identifiant {identifiant} (le serveur a peut-être redémarré)."
        lignes = [f"État : {travail['etat']}", "Étapes :"] + [f"- {e}" for e in travail["journal"]]
        if travail["erreur"]:
            lignes.append(f"Erreur : {travail['erreur']}")
        if travail["resultat"] is not None:
            lignes += ["", travail["resultat"].en_texte()]
        return "\n".join(lignes)

    @serveur.tool()
    def ajouter_source(titre: str, contenu: str, etiquettes: list[str] | None = None) -> str:
        """Ajoute un document de référence de Victor dans la base de connaissances, accessible à tous les agents."""
        identifiant = systeme().base.ajouter(
            type="source", titre=titre, contenu=contenu, etiquettes=etiquettes or [], origine="app-claude"
        )
        return f"Document #{identifiant} ajouté à la base de connaissances."

    @serveur.tool()
    def chercher_connaissances(requete: str, type: str | None = None) -> str:
        """Cherche dans la base de connaissances. `type` peut valoir 'source', 'recherche' ou 'production'."""
        documents = systeme().base.chercher(requete, limite=10, type=type)
        if not documents:
            return "Aucun document trouvé."
        return "\n".join(f"#{d.id} · {d.type} · {d.titre} : {d.apercu(200)}" for d in documents)

    @serveur.tool()
    def lire_document(id: int) -> str:
        """Affiche le contenu complet d'un document de la base de connaissances."""
        doc = systeme().base.lire(id)
        if doc is None:
            return f"Document #{id} introuvable."
        return f"# {doc.titre}\n(#{doc.id} · {doc.type} · {doc.cree_le} · {', '.join(doc.etiquettes)})\n\n{doc.contenu}"

    @serveur.tool()
    def lister_documents(type: str | None = None, limite: int = 30) -> str:
        """Liste les derniers documents de la base. `type` : 'source', 'recherche' ou 'production'."""
        documents = systeme().base.lister(type=type, limite=limite)
        if not documents:
            return "La base de connaissances est vide."
        return "\n".join(f"#{d.id} · {d.type} · {d.cree_le[:10]} · {d.titre}" for d in documents)

    @serveur.tool()
    def lister_agents() -> str:
        """Liste les agents spécialisés de production disponibles (y compris ceux créés par le routeur)."""
        agents = systeme().registre.lister()
        return "\n".join(f"- {a.nom} ({a.titre}, créé par {a.cree_par}) : {a.description}" for a in agents)

    return serveur


def main() -> None:
    parser = argparse.ArgumentParser(description="Serveur MCP du système multi-agent")
    parser.add_argument("--http", action="store_true", help="Servir en HTTP (connecteur personnalisé) au lieu de stdio")
    parser.add_argument("--hote", default="127.0.0.1", help="Adresse d'écoute en mode HTTP (défaut : 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port en mode HTTP (défaut : 8000)")
    args = parser.parse_args()

    # En stdio, la sortie standard est réservée au protocole : les journaux vont sur stderr.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(message)s")

    serveur = creer_serveur()
    if args.http:
        secret = os.environ.get("SMA_SECRET_URL", "").strip("/")
        chemin = f"/{secret}/mcp" if secret else "/mcp"
        serveur.run("streamable-http", host=args.hote, port=args.port, streamable_http_path=chemin)
    else:
        serveur.run("stdio")


if __name__ == "__main__":
    main()
