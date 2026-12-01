"""Registre des agents spécialisés de production.

Chaque agent est un fichier JSON dans le dossier `agents/`. On peut en ajouter ou en modifier
à la main ; le routeur en crée automatiquement quand aucun agent existant ne convient.
"""

from __future__ import annotations

import json
import re
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field


class DefinitionAgent(BaseModel):
    nom: str = Field(description="Identifiant court en minuscules, sans espace ni accent (ex. 'codage').")
    titre: str = Field(description="Nom lisible de l'agent.")
    description: str = Field(description="Ce que fait l'agent et quand le choisir (utilisé par le routeur).")
    instructions: str = Field(description="Prompt système complet de l'agent.")
    effort: str = Field(default="high", description="Effort de réflexion : low, medium, high, xhigh ou max.")
    cree_par: str = Field(default="victor")
    cree_le: str = Field(default="")


def slug(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", texte.lower()).strip("-") or "agent"


class Registre:
    def __init__(self, dossier: Path | str):
        self.dossier = Path(dossier)
        self.dossier.mkdir(parents=True, exist_ok=True)
        self._verrou = threading.Lock()

    def lister(self) -> list[DefinitionAgent]:
        agents = []
        for fichier in sorted(self.dossier.glob("*.json")):
            agents.append(DefinitionAgent.model_validate_json(fichier.read_text(encoding="utf-8")))
        return agents

    def obtenir(self, nom: str) -> DefinitionAgent | None:
        fichier = self.dossier / f"{slug(nom)}.json"
        if not fichier.exists():
            return None
        return DefinitionAgent.model_validate_json(fichier.read_text(encoding="utf-8"))

    def enregistrer(self, agent: DefinitionAgent) -> DefinitionAgent:
        with self._verrou:
            agent = agent.model_copy(update={"nom": slug(agent.nom)})
            if agent.effort not in ("low", "medium", "high", "xhigh", "max"):
                agent.effort = "high"
            if not agent.cree_le:
                agent.cree_le = datetime.now(timezone.utc).isoformat(timespec="seconds")
            fichier = self.dossier / f"{agent.nom}.json"
            fichier.write_text(
                json.dumps(agent.model_dump(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            return agent

    def catalogue(self) -> str:
        """Liste lisible des agents, donnée au routeur pour qu'il choisisse."""
        return "\n".join(f"- {a.nom} : {a.description}" for a in self.lister()) or "(aucun agent)"
