"""Tests du système sans appel réseau : l'API Claude est remplacée par un faux LLM."""

from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from sma import agents_systeme as ag
from sma.config import Config
from sma.connaissances import BaseConnaissances
from sma.llm import LLM, OutilLocal, ResultatAgent
from sma.orchestrateur import Systeme

RACINE = Path(__file__).resolve().parent.parent


class FauxLLM:
    """Renvoie des réponses programmées selon le schéma demandé."""

    def __init__(self, verdicts=None, routage=None, recherche=False):
        self.verdicts = list(verdicts or [True])
        self.routage = routage or ag.DecisionRoutage(agent_choisi="codage", justification="code", nouvel_agent=None)
        self.recherche = recherche
        self.appels: list[str] = []
        self.productions = 0

    def structure(self, *, system, contenu, schema, effort="medium"):
        self.appels.append(schema.__name__)
        if schema is ag.Analyse:
            return ag.Analyse(
                tache="Écrire une fonction Python qui additionne deux nombres",
                type_livrable="fonction Python",
                criteres_reussite=["La fonction renvoie la somme"],
                besoin_recherche_web=self.recherche,
                questions_recherche=["Quelle est la dernière version de Python ?"] if self.recherche else [],
                mots_cles_connaissances=["addition"],
            )
        if schema is ag.DecisionRoutage:
            return self.routage
        if schema is ag.Verdict:
            valide = self.verdicts.pop(0) if self.verdicts else False
            return ag.Verdict(
                valide=valide, note=9 if valide else 4,
                problemes=[] if valide else ["Pas de gestion d'erreur"],
                corrections="" if valide else "Ajoute une gestion d'erreur",
            )
        if schema is ag.Fiche:
            return ag.Fiche(titre="Fonction d'addition", resume="Additionne deux nombres.", etiquettes=["python"])
        raise AssertionError(schema)

    def agent(self, *, system, contenu, outils_locaux=None, outils_web=False, effort="high", max_tours=25):
        if outils_web:
            self.appels.append("recherche")
            return ResultatAgent(texte="Python 3.14 est la dernière version.", sources=[{"titre": "python.org", "url": "https://python.org"}])
        self.productions += 1
        self.appels.append("production")
        self.dernier_contenu = contenu
        return ResultatAgent(texte=f"def somme(a, b):\n    return a + b  # version {self.productions}")


@pytest.fixture
def config(tmp_path):
    shutil.copytree(RACINE / "agents", tmp_path / "agents")
    return Config(dossier_donnees=tmp_path / "donnees", dossier_agents=tmp_path / "agents", max_essais=5)


def test_parcours_complet_valide(config):
    llm = FauxLLM(verdicts=[True])
    systeme = Systeme(config, llm=llm)
    resultat = systeme.traiter("Fais-moi une fonction qui additionne deux nombres")
    assert resultat.valide and resultat.essais == 1 and resultat.agent == "codage"
    assert resultat.document_id is not None
    doc = systeme.base.lire(resultat.document_id)
    assert doc.type == "production" and "def somme" in doc.contenu
    assert llm.appels == ["Analyse", "DecisionRoutage", "production", "Verdict", "Fiche"]
    assert (config.dossier_donnees / "historique" / f"{resultat.id}.json").exists()


def test_corrections_puis_validation(config):
    llm = FauxLLM(verdicts=[False, False, True])
    resultat = Systeme(config, llm=llm).traiter("addition")
    assert resultat.valide and resultat.essais == 3
    assert "Ajoute une gestion d'erreur" in llm.dernier_contenu
    assert "version 2" in llm.dernier_contenu  # la version précédente est renvoyée


def test_limite_de_cinq_essais(config):
    llm = FauxLLM(verdicts=[False] * 10)
    systeme = Systeme(config, llm=llm)
    resultat = systeme.traiter("addition")
    assert not resultat.valide and resultat.essais == 5 and llm.productions == 5
    assert resultat.document_id is None and "Fiche" not in llm.appels
    assert systeme.base.lister(type="production") == []
    assert "NON validé" in resultat.en_texte()


def test_routeur_cree_un_agent(config):
    routage = ag.DecisionRoutage(
        agent_choisi=None, justification="domaine nouveau",
        nouvel_agent=ag.NouvelAgent(nom="Traduction", titre="Agent de traduction",
                                    description="Traduit des textes.", instructions="Tu traduis.", effort="medium"),
    )
    systeme = Systeme(config, llm=FauxLLM(routage=routage))
    resultat = systeme.traiter("Traduis ce texte en anglais")
    assert resultat.agent == "traduction" and resultat.agent_cree
    assert (config.dossier_agents / "traduction.json").exists()
    assert systeme.registre.obtenir("traduction").cree_par == "routeur"
    # Deuxième fois : l'agent existe déjà, il n'est pas recréé.
    assert not systeme.traiter("Traduis encore").agent_cree


def test_recherche_web_enregistree(config):
    llm = FauxLLM(recherche=True)
    systeme = Systeme(config, llm=llm)
    resultat = systeme.traiter("Quelle version de Python utiliser ?")
    assert "recherche" in llm.appels
    assert resultat.sources == [{"titre": "python.org", "url": "https://python.org"}]
    assert len(systeme.base.lister(type="recherche")) == 1
    assert "Python 3.14" in llm.dernier_contenu


def test_base_de_connaissances(tmp_path):
    base = BaseConnaissances(tmp_path / "kb.sqlite3")
    i = base.ajouter(type="source", titre="Tarifs 2026", contenu="Le tarif horaire de Victor est de 80 euros.", etiquettes=["prix"])
    base.ajouter(type="source", titre="Autre", contenu="Rien à voir.")
    assert [d.id for d in base.chercher("tarif horaire")] == [i]
    assert [d.id for d in base.chercher("tarifs euros inexistant")] == [i]  # repli sur « OU »
    assert base.chercher("été") == [] and base.chercher("  ") == []
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "note.md").write_text("Procédure de facturation", encoding="utf-8")
    assert len(base.importer_dossier(tmp_path / "docs")) == 1
    assert base.importer_dossier(tmp_path / "docs") == []  # pas de doublon
    assert base.chercher("facturation")[0].titre == "note.md"
    with pytest.raises(ValueError):
        base.ajouter(type="autre", titre="x", contenu="y")


def test_outils_connaissances(config):
    systeme = Systeme(config, llm=FauxLLM())
    i = systeme.base.ajouter(type="source", titre="Charte", contenu="Toujours tutoyer le client.")
    outils = {o.nom: o for o in ag.outils_connaissances(systeme.llm, systeme.base)}
    assert f"#{i}" in outils["chercher_connaissances"].fonction(requete="tutoyer")
    assert "Toujours tutoyer" in outils["lire_document"].fonction(id=i)
    for o in outils.values():
        d = o.definition()
        assert d["strict"] and d["input_schema"]["additionalProperties"] is False


# ---------------------------------------------------------------------- boucle d'outils réelle avec un faux client


class FauxFlux:
    def __init__(self, message):
        self.message = message

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.message


class FauxClient:
    def __init__(self, messages):
        self.file = list(messages)
        self.requetes = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream, parse=self._parse))

    def _stream(self, **kw):
        self.requetes.append(kw)
        return FauxFlux(self.file.pop(0))

    def _parse(self, **kw):
        self.requetes.append(kw)
        return self.file.pop(0)


def bloc(**kw):
    return SimpleNamespace(**kw)


def test_boucle_agent_avec_outil():
    client = FauxClient([
        bloc(stop_reason="tool_use", content=[bloc(type="tool_use", id="t1", name="echo", input={"texte": "salut"})]),
        bloc(stop_reason="end_turn", content=[bloc(type="text", text="Terminé", citations=None)]),
    ])
    llm = LLM(Config(), client=client)
    outil = OutilLocal("echo", "écho", {"type": "object", "properties": {"texte": {"type": "string"}},
                                        "required": ["texte"], "additionalProperties": False}, lambda texte: texte.upper())
    resultat = llm.agent(system="s", contenu="c", outils_locaux=[outil])
    assert resultat.texte == "Terminé"
    derniere = client.requetes[1]["messages"][2]["content"][0]  # [demande, assistant, résultats, ...]
    assert derniere["content"] == "SALUT" and derniere["tool_use_id"] == "t1"
    assert client.requetes[0]["model"] == "claude-opus-5-5"
    assert client.requetes[0]["fallbacks"] == "default"


def test_refus_detecte():
    from sma.llm import RefusError
    client = FauxClient([bloc(stop_reason="refusal", stop_details=bloc(explanation="non"), content=[], parsed_output=None)])
    with pytest.raises(RefusError):
        LLM(Config(), client=client).structure(system="s", contenu="c", schema=ag.Fiche)


def test_serveur_mcp_outils():
    from sma.serveur_mcp import creer_serveur
    import anyio

    serveur = creer_serveur()
    noms = {t.name for t in anyio.run(serveur.list_tools)}
    assert {"traiter_demande", "lancer_demande", "suivre_demande", "ajouter_source",
            "chercher_connaissances", "lire_document", "lister_documents", "lister_agents"} <= noms
