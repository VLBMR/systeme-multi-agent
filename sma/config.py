"""Configuration du système, lue depuis les variables d'environnement (ou un fichier .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv est optionnel
    pass

RACINE = Path(__file__).resolve().parent.parent


def _chemin(variable: str, defaut: Path) -> Path:
    valeur = os.environ.get(variable)
    chemin = Path(valeur).expanduser() if valeur else defaut
    if not chemin.is_absolute():
        chemin = (RACINE / chemin).resolve()
    return chemin


@dataclass
class Config:
    modele: str = "claude-opus-5-5"
    max_essais: int = 5
    dossier_donnees: Path = RACINE / "donnees"
    dossier_agents: Path = RACINE / "agents"
    fallbacks: bool = True

    @classmethod
    def depuis_env(cls) -> "Config":
        return cls(
            modele=os.environ.get("SMA_MODELE", "claude-opus-5-5"),
            max_essais=int(os.environ.get("SMA_MAX_ESSAIS", "5")),
            dossier_donnees=_chemin("SMA_DOSSIER_DONNEES", RACINE / "donnees"),
            dossier_agents=_chemin("SMA_DOSSIER_AGENTS", RACINE / "agents"),
            fallbacks=os.environ.get("SMA_FALLBACKS", "1") not in ("0", "false", "non"),
        )

    @property
    def fichier_base(self) -> Path:
        return self.dossier_donnees / "connaissances.sqlite3"
