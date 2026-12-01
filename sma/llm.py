"""Accès à l'API Claude.

Toutes les requêtes des agents passent par la classe `LLM`. Elle offre deux opérations :

* `structure(...)` : une réponse JSON validée par un modèle Pydantic (décisions du cerveau,
  du routeur, du vérificateur, de l'archiviste) ;
* `agent(...)` : une boucle d'agent avec outils (agents spécialisés, agent de recherche).

Les tests remplacent cette classe par une fausse implémentation, sans appel réseau.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, TypeVar

from pydantic import BaseModel

from .config import Config

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Outils serveur d'Anthropic : la recherche et la lecture web s'exécutent chez Anthropic.
OUTIL_RECHERCHE_WEB = {"type": "web_search_20260209", "name": "web_search", "max_uses": 8}
OUTIL_LECTURE_WEB = {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 8}

BETA_FALLBACK = "server-side-fallback-2026-07-01"


class RefusError(RuntimeError):
    """Le modèle a refusé la demande (stop_reason == "refusal")."""


@dataclass
class OutilLocal:
    """Un outil exécuté par notre code (ex. : chercher dans la base de connaissances)."""

    nom: str
    description: str
    schema: dict[str, Any]
    fonction: Callable[..., str]

    def definition(self) -> dict[str, Any]:
        return {
            "name": self.nom,
            "description": self.description,
            "input_schema": self.schema,
            "strict": True,
        }


@dataclass
class ResultatAgent:
    texte: str
    sources: list[dict[str, str]] = field(default_factory=list)


class LLMProtocole(Protocol):
    def structure(self, *, system: str, contenu: str, schema: type[T], effort: str = "medium") -> T: ...

    def agent(
        self,
        *,
        system: str,
        contenu: str,
        outils_locaux: list[OutilLocal] | None = None,
        outils_web: bool = False,
        effort: str = "high",
        max_tours: int = 25,
    ) -> ResultatAgent: ...


class LLM:
    def __init__(self, config: Config, client: Any | None = None):
        import anthropic

        self.config = config
        self.client = client or anthropic.Anthropic()

    # ------------------------------------------------------------------ utilitaires
    def _options(self) -> dict[str, Any]:
        options: dict[str, Any] = {"model": self.config.modele}
        if self.config.fallbacks:
            # Si le modèle refuse pour raison de sécurité, l'API relance sur un modèle de secours.
            options["betas"] = [BETA_FALLBACK]
            options["fallbacks"] = "default"
        return options

    @staticmethod
    def _verifier_refus(reponse: Any) -> None:
        if getattr(reponse, "stop_reason", None) == "refusal":
            details = getattr(reponse, "stop_details", None)
            explication = getattr(details, "explanation", None) or "aucune explication"
            raise RefusError(f"Le modèle a refusé la demande : {explication}")

    # ------------------------------------------------------------------ réponse structurée
    def structure(self, *, system: str, contenu: str, schema: type[T], effort: str = "medium") -> T:
        reponse = self.client.beta.messages.parse(
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": contenu}],
            output_format=schema,
            output_config={"effort": effort},
            **self._options(),
        )
        self._verifier_refus(reponse)
        if reponse.parsed_output is None:
            raise RuntimeError(f"Réponse structurée illisible (stop_reason={reponse.stop_reason})")
        return reponse.parsed_output

    # ------------------------------------------------------------------ boucle d'agent
    def agent(
        self,
        *,
        system: str,
        contenu: str,
        outils_locaux: list[OutilLocal] | None = None,
        outils_web: bool = False,
        effort: str = "high",
        max_tours: int = 25,
    ) -> ResultatAgent:
        outils_locaux = outils_locaux or []
        par_nom = {o.nom: o for o in outils_locaux}
        outils: list[dict[str, Any]] = [o.definition() for o in outils_locaux]
        if outils_web:
            outils += [OUTIL_RECHERCHE_WEB, OUTIL_LECTURE_WEB]

        messages: list[dict[str, Any]] = [{"role": "user", "content": contenu}]
        sources: list[dict[str, str]] = []
        reponse = None

        for _ in range(max_tours):
            parametres: dict[str, Any] = dict(
                max_tokens=64000,
                system=system,
                messages=messages,
                output_config={"effort": effort},
                **self._options(),
            )
            if outils:
                parametres["tools"] = outils
            # Streaming : évite les délais d'attente sur les longues réponses (code, rapports).
            with self.client.beta.messages.stream(**parametres) as flux:
                reponse = flux.get_final_message()

            self._verifier_refus(reponse)
            sources += _extraire_sources(reponse.content)
            # On renvoie toujours le contenu complet (y compris les blocs de réflexion).
            messages.append({"role": "assistant", "content": reponse.content})

            if reponse.stop_reason == "pause_turn":
                continue  # un outil serveur (web) a besoin de continuer
            if reponse.stop_reason != "tool_use":
                break

            resultats = []
            for bloc in reponse.content:
                if getattr(bloc, "type", None) != "tool_use":
                    continue
                outil = par_nom.get(bloc.name)
                try:
                    if outil is None:
                        raise ValueError(f"Outil inconnu : {bloc.name}")
                    entree = bloc.input if isinstance(bloc.input, dict) else json.loads(bloc.input)
                    sortie = outil.fonction(**entree)
                    resultats.append({"type": "tool_result", "tool_use_id": bloc.id, "content": sortie})
                except Exception as erreur:  # l'erreur est renvoyée au modèle, pas levée
                    log.warning("Échec de l'outil %s : %s", bloc.name, erreur)
                    resultats.append(
                        {"type": "tool_result", "tool_use_id": bloc.id, "content": str(erreur), "is_error": True}
                    )
            messages.append({"role": "user", "content": resultats})
        else:
            log.warning("Nombre maximal de tours atteint (%s)", max_tours)

        if reponse is not None and reponse.stop_reason == "max_tokens":
            log.warning("Réponse tronquée (max_tokens atteint)")

        texte = "\n".join(
            b.text for b in (reponse.content if reponse else []) if getattr(b, "type", None) == "text"
        ).strip()
        return ResultatAgent(texte=texte, sources=_dedoublonner(sources))


def _extraire_sources(contenu: list[Any]) -> list[dict[str, str]]:
    sources = []
    for bloc in contenu:
        if getattr(bloc, "type", None) == "web_search_tool_result" and isinstance(bloc.content, list):
            for r in bloc.content:
                url = getattr(r, "url", None)
                if url:
                    sources.append({"titre": getattr(r, "title", "") or url, "url": url})
        elif getattr(bloc, "type", None) == "text":
            for c in getattr(bloc, "citations", None) or []:
                url = getattr(c, "url", None)
                if url:
                    sources.append({"titre": getattr(c, "title", "") or url, "url": url})
    return sources


def _dedoublonner(sources: list[dict[str, str]]) -> list[dict[str, str]]:
    vus, uniques = set(), []
    for s in sources:
        if s["url"] not in vus:
            vus.add(s["url"])
            uniques.append(s)
    return uniques
