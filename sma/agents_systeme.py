"""Les agents du système (hors agents spécialisés, définis dans `agents/*.json`).

* Cerveau      : comprend la demande et la transforme en tâche précise.
* Routeur      : choisit l'agent spécialisé, ou le crée s'il n'existe pas.
* Recherche    : cherche sur Internet quand c'est nécessaire.
* Spécialiste  : exécute la tâche avec la définition choisie par le routeur.
* Vérificateur : valide ou rejette le résultat, avec des corrections à faire.
* Archiviste   : range le résultat validé dans la base de connaissances.
"""

from __future__ import annotations

import json
from typing import Optional

from pydantic import BaseModel, Field

from .connaissances import BaseConnaissances, Document
from .llm import LLMProtocole, OutilLocal, ResultatAgent
from .registre import DefinitionAgent, Registre

# ====================================================================== schémas de sortie


class Analyse(BaseModel):
    tache: str = Field(description="La demande reformulée en tâche précise et autonome pour un agent spécialisé.")
    type_livrable: str = Field(description="Nature du résultat attendu (ex. 'script Python', 'courriel', 'rapport').")
    criteres_reussite: list[str] = Field(description="Critères concrets et vérifiables que le résultat doit remplir.")
    besoin_recherche_web: bool = Field(description="Vrai seulement si des informations récentes ou externes sont nécessaires.")
    questions_recherche: list[str] = Field(description="Questions précises pour l'agent de recherche (vide si inutile).")
    mots_cles_connaissances: list[str] = Field(description="Mots-clés pour chercher dans la base de connaissances interne.")


class NouvelAgent(BaseModel):
    nom: str = Field(description="Identifiant court en minuscules sans accent (ex. 'traduction', 'analyse-donnees').")
    titre: str
    description: str = Field(description="Ce que fait l'agent et quand le choisir, en une ou deux phrases.")
    instructions: str = Field(description="Prompt système complet, en français, sur le modèle des agents existants.")
    effort: str = Field(description="low, medium, high, xhigh ou max. 'high' convient à la plupart des cas.")


class DecisionRoutage(BaseModel):
    agent_choisi: Optional[str] = Field(description="Nom d'un agent existant qui convient, sinon null.")
    justification: str
    nouvel_agent: Optional[NouvelAgent] = Field(description="Définition d'un nouvel agent si aucun ne convient, sinon null.")


class Verdict(BaseModel):
    valide: bool = Field(description="Vrai si le résultat remplit tous les critères et peut être livré tel quel.")
    note: int = Field(description="Note de qualité de 0 à 10.")
    problemes: list[str] = Field(description="Problèmes précis constatés (vide si valide).")
    corrections: str = Field(description="Instructions de correction pour l'agent spécialisé (vide si valide).")


class Fiche(BaseModel):
    titre: str
    resume: str = Field(description="Résumé de 2 à 4 phrases, utile pour retrouver ce document plus tard.")
    etiquettes: list[str] = Field(description="3 à 8 mots-clés en minuscules.")


# ====================================================================== cerveau

PROMPT_CERVEAU = """Tu es le cerveau d'un système multi-agent au service de Victor. Tu reçois sa demande telle qu'il l'a écrite.
Ton rôle est de la comprendre et de la transformer en une tâche précise qu'un agent spécialisé pourra exécuter sans poser de question.

- Reformule la tâche de façon complète et autonome : objectif, contraintes, format attendu, langue.
- Si la demande est ambiguë, choisis l'interprétation la plus probable et précise-la dans la tâche.
- Les critères de réussite doivent être concrets et vérifiables par un relecteur.
- Demande une recherche web seulement si la tâche a besoin d'informations récentes, factuelles ou externes que l'on ne peut pas supposer connues.
- Propose des mots-clés pour chercher dans la base de connaissances interne (documents de Victor et travaux précédents).

Extraits de la base de connaissances liés à la demande (peut être vide) :
{extraits}"""


def analyser(llm: LLMProtocole, base: BaseConnaissances, demande: str) -> Analyse:
    extraits = formater_documents(base.chercher(demande, limite=5))
    return llm.structure(
        system=PROMPT_CERVEAU.format(extraits=extraits or "(aucun)"),
        contenu=demande,
        schema=Analyse,
        effort="medium",
    )


# ====================================================================== routeur

PROMPT_ROUTEUR = """Tu es le routeur d'un système multi-agent, subordonné au cerveau. Tu reçois une tâche et la liste des agents spécialisés disponibles.

- Si un agent existant convient, renvoie son nom exact dans agent_choisi et laisse nouvel_agent à null.
- Si aucun ne convient vraiment (domaine différent), laisse agent_choisi à null et définis un nouvel agent spécialisé dans nouvel_agent.
  Un nouvel agent doit couvrir un domaine entier et réutilisable (ex. 'traduction', 'analyse-donnees'), pas cette seule tâche.
  Ses instructions suivent le modèle des agents existants : rôle, méthode de travail, exigences de qualité, consignes sur les remarques du vérificateur, langue française.

Agents disponibles :
{catalogue}

Exemple d'instructions d'un agent existant :
{exemple}"""


def router(llm: LLMProtocole, registre: Registre, analyse: Analyse) -> tuple[DefinitionAgent, bool]:
    """Renvoie (agent, cree) : l'agent choisi et s'il vient d'être créé."""
    agents = registre.lister()
    exemple = agents[0].instructions if agents else "(aucun)"
    decision = llm.structure(
        system=PROMPT_ROUTEUR.format(catalogue=registre.catalogue(), exemple=exemple),
        contenu=f"Tâche : {analyse.tache}\nType de livrable : {analyse.type_livrable}",
        schema=DecisionRoutage,
        effort="low",
    )
    if decision.agent_choisi:
        agent = registre.obtenir(decision.agent_choisi)
        if agent:
            return agent, False
    if decision.nouvel_agent is None:
        # Décision incohérente : on se rabat sur le premier agent disponible.
        if not agents:
            raise RuntimeError("Aucun agent disponible et le routeur n'en a pas créé.")
        return agents[0], False
    existant = registre.obtenir(decision.nouvel_agent.nom)
    if existant:
        return existant, False
    nouveau = registre.enregistrer(DefinitionAgent(**decision.nouvel_agent.model_dump(), cree_par="routeur"))
    return nouveau, True


# ====================================================================== recherche web

PROMPT_RECHERCHE = """Tu es l'agent de recherche web d'un système multi-agent. Tu reçois une ou plusieurs questions.
Utilise la recherche web et la lecture de pages pour y répondre avec des informations fiables et récentes.

Rends une synthèse factuelle en français :
- réponds à chaque question, avec les chiffres, dates et noms précis trouvés ;
- signale les informations incertaines ou contradictoires ;
- termine par la liste des sources (titre et URL).
N'invente rien : si tu ne trouves pas une information, dis-le."""


def rechercher(llm: LLMProtocole, base: BaseConnaissances, questions: list[str], contexte: str = "") -> ResultatAgent:
    contenu = "Questions :\n" + "\n".join(f"- {q}" for q in questions)
    if contexte:
        contenu += f"\n\nContexte de la tâche : {contexte}"
    resultat = llm.agent(system=PROMPT_RECHERCHE, contenu=contenu, outils_web=True, effort="medium")
    if resultat.texte:
        sources = "\n".join(f"- {s['titre']} : {s['url']}" for s in resultat.sources)
        base.ajouter(
            type="recherche",
            titre="Recherche : " + "; ".join(questions)[:150],
            resume=resultat.texte[:400],
            contenu=resultat.texte + (f"\n\nSources :\n{sources}" if sources else ""),
            etiquettes=["recherche-web"],
            origine="agent-recherche",
        )
    return resultat


# ====================================================================== outils partagés


def outils_connaissances(llm: LLMProtocole, base: BaseConnaissances) -> list[OutilLocal]:
    """Outils donnés aux agents spécialisés : accès à la base et recherche web à la demande."""

    def chercher_connaissances(requete: str) -> str:
        docs = base.chercher(requete, limite=6)
        return formater_documents(docs) or "Aucun document trouvé."

    def lire_document(id: int) -> str:
        doc = base.lire(int(id))
        if doc is None:
            return f"Document {id} introuvable."
        return f"# {doc.titre} (#{doc.id}, {doc.type})\n\n{doc.contenu}"

    def demander_recherche_web(question: str) -> str:
        return rechercher(llm, base, [question]).texte or "La recherche n'a rien donné."

    return [
        OutilLocal(
            nom="chercher_connaissances",
            description="Cherche dans la base de connaissances interne (documents fournis par Victor, recherches et travaux validés précédents). Renvoie des extraits avec l'identifiant de chaque document.",
            schema={
                "type": "object",
                "properties": {"requete": {"type": "string", "description": "Mots-clés à chercher."}},
                "required": ["requete"],
                "additionalProperties": False,
            },
            fonction=chercher_connaissances,
        ),
        OutilLocal(
            nom="lire_document",
            description="Lit le contenu complet d'un document de la base de connaissances à partir de son identifiant.",
            schema={
                "type": "object",
                "properties": {"id": {"type": "integer", "description": "Identifiant du document."}},
                "required": ["id"],
                "additionalProperties": False,
            },
            fonction=lire_document,
        ),
        OutilLocal(
            nom="demander_recherche_web",
            description="Demande à l'agent de recherche web une information récente ou externe. À utiliser seulement si l'information manque.",
            schema={
                "type": "object",
                "properties": {"question": {"type": "string", "description": "Question précise."}},
                "required": ["question"],
                "additionalProperties": False,
            },
            fonction=demander_recherche_web,
        ),
    ]


# ====================================================================== spécialiste


def produire(
    llm: LLMProtocole,
    base: BaseConnaissances,
    agent: DefinitionAgent,
    analyse: Analyse,
    contexte: str,
    version_precedente: str | None = None,
    verdict: Verdict | None = None,
) -> ResultatAgent:
    parties = [
        f"Tâche : {analyse.tache}",
        f"Livrable attendu : {analyse.type_livrable}",
        "Critères de réussite :\n" + "\n".join(f"- {c}" for c in analyse.criteres_reussite),
    ]
    if contexte:
        parties.append(f"Informations disponibles :\n{contexte}")
    if version_precedente and verdict:
        parties.append(
            "Ta version précédente a été rejetée par le vérificateur.\n"
            f"Problèmes : {json.dumps(verdict.problemes, ensure_ascii=False)}\n"
            f"Corrections demandées : {verdict.corrections}\n\n"
            f"Version précédente :\n{version_precedente}"
        )
    parties.append("Renvoie uniquement le livrable final complet.")
    return llm.agent(
        system=agent.instructions,
        contenu="\n\n".join(parties),
        outils_locaux=outils_connaissances(llm, base),
        effort=agent.effort,
    )


# ====================================================================== vérificateur

PROMPT_VERIFICATEUR = """Tu es l'agent vérificateur d'un système multi-agent. Tu contrôles le travail d'un agent spécialisé avant qu'il soit livré à Victor.

Vérifie avec exigence mais sans pinaillage :
- chaque critère de réussite est-il rempli ?
- le résultat répond-il à la tâche, en entier, sans partie laissée « à compléter » ?
- pour du code : erreurs de syntaxe ou de logique, cas limites, sécurité, instructions d'utilisation ;
- pour un texte : exactitude, cohérence avec les informations fournies, ton, structure, langue ;
- y a-t-il des affirmations inventées ou non appuyées par les informations disponibles ?

Valide (valide = true) si le résultat peut être livré tel quel. Sinon, liste les problèmes précis et écris des corrections actionnables.
Ne rejette pas pour des préférences de style mineures."""


def verifier(llm: LLMProtocole, analyse: Analyse, contexte: str, production: str) -> Verdict:
    contenu = (
        f"Tâche : {analyse.tache}\n\nLivrable attendu : {analyse.type_livrable}\n\n"
        "Critères de réussite :\n" + "\n".join(f"- {c}" for c in analyse.criteres_reussite)
    )
    if contexte:
        contenu += f"\n\nInformations dont disposait l'agent :\n{contexte}"
    contenu += f"\n\n===== Résultat à vérifier =====\n{production}"
    return llm.structure(system=PROMPT_VERIFICATEUR, contenu=contenu, schema=Verdict, effort="high")


# ====================================================================== archiviste

PROMPT_ARCHIVISTE = """Tu es l'archiviste d'un système multi-agent. Un résultat vient d'être validé.
Prépare sa fiche pour la base de connaissances interne : un titre clair, un résumé qui permettra de le retrouver et de le réutiliser, et des mots-clés."""


def archiver(
    llm: LLMProtocole, base: BaseConnaissances, demande: str, analyse: Analyse, agent: DefinitionAgent, production: str
) -> int:
    fiche = llm.structure(
        system=PROMPT_ARCHIVISTE,
        contenu=f"Demande de Victor : {demande}\n\nTâche : {analyse.tache}\n\nRésultat validé :\n{production[:20000]}",
        schema=Fiche,
        effort="low",
    )
    return base.ajouter(
        type="production",
        titre=fiche.titre,
        resume=fiche.resume,
        contenu=f"Demande : {demande}\n\n{production}",
        etiquettes=sorted(set(fiche.etiquettes + [agent.nom])),
        origine=f"agent:{agent.nom}",
    )


# ====================================================================== utilitaires


def formater_documents(docs: list[Document]) -> str:
    return "\n".join(f"[#{d.id} · {d.type}] {d.titre} : {d.apercu()}" for d in docs)
