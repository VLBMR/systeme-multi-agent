# Système multi-agent

Un système d'agents Claude qui fonctionne avec **ton abonnement Claude**, sans clé API ni facturation à part.
Il tourne dans **Claude Code**, l'outil de Claude qui sait lire et écrire des fichiers. Claude Code est inclus dans
l'application Claude (onglet **Code**) et dans les offres Pro et Max.

Tu écris ta demande. Le système la fait traiter par le bon agent spécialisé, la fait vérifier jusqu'à 5 fois, puis range
le résultat validé dans une base de connaissances que tous les agents peuvent réutiliser.

## Comment ça marche

```
 Ta demande
     │
     ▼
 ┌──────────────────────┐  consulte   ┌────────────────────────────┐
 │ Cerveau              │ ──────────▶ │ Base de connaissances      │◀─────────────┐
 │ (la session Claude,  │             │ connaissances/             │              │
 │  guidée par          │             │ sources · recherches ·     │              │
 │  CLAUDE.md)          │             │ productions                │              │
 └──┬───────────────────┘             └────────────────────────────┘              │
    │ si besoin ──▶ recherche-web ── enregistre ──▶ connaissances/recherches/      │
    ▼                                                                              │
 routeur ── choisit l'agent, ou le CRÉE dans .claude/agents/ s'il n'existe pas     │
    │                                                                              │
    ▼                                                                              │
 agent spécialisé ──▶ livrables/<demande>/ ──▶ vérificateur ── validé ──▶ archiviste
 (codage, redaction…) ◀── corrections (5 essais au maximum) ──┘
```

| Agent | Fichier | Rôle |
|---|---|---|
| **Cerveau** | `CLAUDE.md` | La session principale. Comprend ta demande, la reformule en tâche précise avec des critères de réussite, puis enchaîne les autres agents. |
| **Routeur** | `.claude/agents/routeur.md` | Subordonné au cerveau. Choisit l'agent spécialisé. S'il n'en existe aucun pour ce domaine, il **en crée un nouveau**, qui sera réutilisé ensuite. |
| **Codage** | `.claude/agents/codage.md` | Agent de production pour le code. Il le teste quand c'est possible. |
| **Rédaction** | `.claude/agents/redaction.md` | Agent de production pour les textes. |
| **Vérificateur** | `.claude/agents/verificateur.md` | Valide ou rejette chaque livrable avec des corrections précises. **5 essais maximum.** |
| **Recherche web** | `.claude/agents/recherche-web.md` | Cherche sur Internet si nécessaire et enregistre une synthèse avec ses sources. |
| **Archiviste** | `.claude/agents/archiviste.md` | Range chaque résultat validé dans la base, avec une fiche, et met à jour l'index. |

**Base de connaissances** (`connaissances/`) : de simples fichiers Markdown que tous les agents peuvent consulter.
- `sources/` : **tes** documents (consignes, infos sur ton activité, modèles, code à réutiliser…) ;
- `recherches/` : les recherches web des agents ;
- `productions/` : les résultats validés ;
- `INDEX.md` : la liste de tout ce qu'elle contient.

Chaque demande laisse aussi son résultat dans `livrables/` et un journal dans `historique/`.

## Installation

1. Récupère le dossier : télécharge l'archive et décompresse-la (par exemple dans `Documents\systeme-multi-agent`),
   ou clone le dépôt GitHub une fois qu'il est créé.
2. Il te faut un abonnement Claude **Pro ou Max**, qui inclut Claude Code.

## Utilisation

### Dans l'application Claude sur ton ordinateur (recommandé)

1. Ouvre l'application Claude sur ton PC et va dans l'onglet **Code**.
2. Choisis le dossier `systeme-multi-agent` comme dossier de travail.
3. Écris ta demande, par exemple :

   ```
   /demande Rédige un courriel de relance pour un client qui n'a pas payé sa facture de mars
   ```

   Tu peux aussi écrire ta demande sans `/demande` : le fichier `CLAUDE.md` indique au cerveau qu'il doit appliquer le flux
   à toute demande de production.

Claude te demandera parfois l'autorisation de lancer une commande, par exemple pour tester du code. Les lectures, les recherches web
et l'écriture dans `livrables/`, `connaissances/` et `historique/` sont déjà autorisées dans `.claude/settings.json`.

### Dans un terminal

Si tu préfères le terminal : installe Claude Code (voir https://code.claude.com), ouvre un terminal dans le dossier, lance `claude`,
connecte-toi avec ton compte Claude (pas de clé API), puis écris ta demande.

### Depuis le web ou ton téléphone

Une fois le dossier sur GitHub, tu peux aussi ouvrir le dépôt dans Claude Code sur le web (claude.ai/code) ou dans l'application
mobile, et y faire tes demandes de la même façon.

> **À savoir** : une conversation « classique » de l'app Claude (onglet Chat) ne peut pas faire tourner ce système, parce qu'elle
> ne lance pas de sous-agents et n'écrit pas dans tes dossiers. Il faut passer par l'onglet **Code** de la même application.

## Ajouter tes documents à la base

- Dépose tes fichiers dans `connaissances/sources/` (Markdown de préférence ; PDF, .txt et code fonctionnent aussi), puis ajoute une ligne
  dans `connaissances/INDEX.md`. Le modèle d'en-tête est dans `connaissances/README.md`.
- Ou demande simplement au système : « Ajoute ce document à ma base : … ».

## Agents créés par le routeur

Quand le routeur crée un agent, par exemple `.claude/agents/traduction.md`, il est utilisé tout de suite pour ta demande.
Claude Code ne le charge comme sous-agent à part entière qu'à la session suivante. D'ici là, le cerveau lui fait suivre ses
instructions via un agent généraliste. Relis de temps en temps ces nouveaux agents (ils portent la mention « Créé par le routeur »)
pour ajuster leurs instructions. Tu peux aussi en écrire toi-même sur le même modèle.

## Limites d'utilisation

Le système utilise ton quota d'abonnement. Une demande mobilise plusieurs agents (routeur, production, vérification, archivage,
parfois recherche web et corrections) : elle consomme donc nettement plus qu'une question simple. Avec l'offre Pro, tu risques
d'atteindre la limite plus vite ; l'offre Max donne plus de marge. Pour économiser, tu peux réduire le nombre d'essais dans `CLAUDE.md`
(étape 4).

## Organisation du dossier

```
CLAUDE.md                 le cerveau : décrit tout le flux
.claude/agents/           routeur, codage, redaction, verificateur, recherche-web, archiviste (+ agents créés)
.claude/commands/         commande /demande
.claude/settings.json     autorisations par défaut
connaissances/            base de connaissances partagée
livrables/                résultat de chaque demande
historique/               journal de chaque demande
```
