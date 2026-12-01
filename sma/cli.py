"""Ligne de commande : tester le système sans l'app Claude et gérer la base de connaissances.

Exemples :
    sma demande "Écris un script Python qui renomme les photos d'un dossier par date"
    sma importer ./mes-documents
    sma chercher "facturation"
    sma agents
"""

from __future__ import annotations

import argparse
import logging
import sys

from .orchestrateur import Systeme


def main() -> None:
    parser = argparse.ArgumentParser(prog="sma", description="Système multi-agent")
    sous = parser.add_subparsers(dest="commande", required=True)

    p = sous.add_parser("demande", help="Envoyer une demande au système")
    p.add_argument("texte", help="La demande")

    p = sous.add_parser("importer", help="Importer un fichier ou un dossier dans la base de connaissances")
    p.add_argument("chemin")

    p = sous.add_parser("chercher", help="Chercher dans la base de connaissances")
    p.add_argument("requete")

    p = sous.add_parser("documents", help="Lister les documents de la base")
    p.add_argument("--type", choices=["source", "recherche", "production"])

    sous.add_parser("agents", help="Lister les agents spécialisés")

    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    systeme = Systeme()

    if args.commande == "demande":
        resultat = systeme.traiter(args.texte, progression=lambda m: print(f"  · {m}", file=sys.stderr))
        print(resultat.en_texte())
    elif args.commande == "importer":
        from pathlib import Path

        chemin = Path(args.chemin).expanduser()
        ids = systeme.base.importer_dossier(chemin) if chemin.is_dir() else [systeme.base.importer_fichier(chemin)]
        print(f"{len(ids)} document(s) importé(s) : {', '.join(f'#{i}' for i in ids) or '-'}")
    elif args.commande == "chercher":
        for d in systeme.base.chercher(args.requete, limite=10):
            print(f"#{d.id} · {d.type} · {d.titre} : {d.apercu(150)}")
    elif args.commande == "documents":
        for d in systeme.base.lister(type=args.type):
            print(f"#{d.id} · {d.type} · {d.cree_le[:10]} · {d.titre}")
    elif args.commande == "agents":
        for a in systeme.registre.lister():
            print(f"- {a.nom} ({a.cree_par}) : {a.description}")


if __name__ == "__main__":
    main()
