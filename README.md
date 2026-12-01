# Système multi-agent

Un système d'agents Claude, écrit en Python, que tu pilotes depuis une conversation de l'application Claude.
Tu écris ta demande normalement ; Claude la transmet au système, qui la fait traiter par le bon agent spécialisé,
la fait vérifier, puis range le résultat validé dans une base de connaissances réutilisable.

## Comment ça marche

```
 Ta demande (app Claude)
        │
        ▼
 ┌─────────────┐   cherche dans    ┌──────────────────────────┐
 │   Cerveau   │ ────────────────▶ │  Base de connaissances   │◀──────────────┐
 │ (analyse)   │                   │  sources · recherches ·  │               │
 └─────┬───────┘                   │  productions validées    │               │
       │ si besoin                 └──────────────────────────┘               │
       ├──────────▶ Agent de recherche web ── enregistre ──▶ (base)           │
       ▼                                                                       │
 ┌─────────────┐  choisit, ou crée s'il n'existe pas                           │
 │   Routeur   │ ─────────────────────────────▶ agents/*.json                  │
 └─────┬───────┘                                                               │
       ▼                                                                       │
 ┌──────────────────────┐   résultat   ┌──────────────┐                       │
 │ Agent spécialisé     │ ───────────▶ │ Vérificateur │── validé ──▶ Archiviste┘
 │ (codage, rédaction…) │ ◀─────────── │              │
 └──────────────────────┘  corrections └──────────────┘
                           (5 essais maximum)
```

| Agent | Rôle |
|---|---|
| **Cerveau** | Comprend ta demande et la transforme en tâche précise, avec des critères de réussite. Décide si une recherche web est utile. |
| **Routeur** | Subordonné au cerveau. Choisit l'agent spécialisé adapté. S'il n'en existe aucun pour ce domaine, il en **crée un** (fichier JSON dans `agents/`), réutilisé ensuite. |
| **Agents spécialisés** | Groupe de production. Au départ : `codage` et `redaction`. Ils ont accès à la base de connaissances et peuvent demander une recherche web. |
| **Vérificateur** | Contrôle chaque résultat. S'il le rejette, il renvoie des corrections précises à l'agent spécialisé. **5 essais maximum.** |
| **Recherche web** | Cherche et lit des pages web (outils web d'Anthropic) quand une information récente ou externe manque. Ses synthèses sont enregistrées dans la base. |
| **Archiviste** | Une fois le résultat validé, lui donne un titre, un résumé et des mots-clés, puis l'enregistre dans la base. |

La **base de connaissances** (`donnees/connaissances.sqlite3`) contient :
- tes **sources** : documents que tu fournis (fichiers, dossiers, ou texte collé depuis l'app Claude) ;
- les **recherches** web faites par les agents ;
- les **productions** validées (code, textes…).

Tous les agents peuvent y chercher et y lire des documents. Chaque demande est aussi journalisée dans `donnees/historique/`.

Tous les agents utilisent **Claude Opus 5.5** (`claude-opus-5-5`), modifiable dans `.env`.

## Installation

Il te faut **Python 3.10 ou plus récent** et une **clé API Claude** (à créer sur https://console.anthropic.com/settings/keys).
L'API est facturée à l'usage, séparément de ton abonnement à l'app Claude.

```bash
git clone https://github.com/VLBMR/systeme-multi-agent.git
cd systeme-multi-agent
python -m venv .venv
# Windows :
.venv\Scripts\activate
# macOS / Linux :
source .venv/bin/activate

pip install -e .
```

Copie ensuite `.env.example` en `.env` et mets ta clé API dedans :

```
ANTHROPIC_API_KEY=sk-ant-...
```

Test rapide, sans l'app Claude :

```bash
sma demande "Écris un script Python qui renomme les photos d'un dossier selon leur date"
```

## Brancher le système dans l'application Claude

Le système est un **serveur MCP** : l'app Claude le voit comme un connecteur avec des outils.

### Option A : Claude Desktop sur ton ordinateur (le plus simple)

1. Dans Claude Desktop : **Paramètres → Développeur → Modifier la configuration**. Cela ouvre `claude_desktop_config.json`
   (sous Windows : `%APPDATA%\Claude\claude_desktop_config.json`).
2. Ajoute le serveur (adapte le chemin à l'endroit où tu as cloné le dépôt) :

   ```json
   {
     "mcpServers": {
       "systeme-multi-agent": {
         "command": "C:\\chemin\\vers\\systeme-multi-agent\\.venv\\Scripts\\sma-mcp.exe",
         "env": { "ANTHROPIC_API_KEY": "sk-ant-..." }
       }
     }
   }
   ```

   Sous macOS / Linux, `command` vaut `/chemin/vers/systeme-multi-agent/.venv/bin/sma-mcp`.
3. Redémarre Claude Desktop. Le connecteur « systeme-multi-agent » apparaît dans le menu des outils de la conversation.

### Option B : connecteur personnalisé par URL (app web et mobile)

L'app Claude sur le web ou le téléphone ne peut joindre qu'un serveur accessible sur Internet en HTTPS.

1. Lance le serveur en mode HTTP :
   ```bash
   sma-mcp --http --port 8000
   ```
2. Rends-le accessible en HTTPS, par exemple avec un tunnel (Cloudflare Tunnel, ngrok…) ou en l'hébergeant sur un serveur.
3. **Protège l'URL** : mets une valeur longue et aléatoire dans `SMA_SECRET_URL` du fichier `.env`. L'adresse devient
   `https://ton-domaine/<secret>/mcp`. Sans ça, n'importe qui connaissant l'URL pourrait utiliser ta clé API.
4. Dans l'app Claude : **Paramètres → Connecteurs → Ajouter un connecteur personnalisé**, et colle l'URL.

## Utilisation dans une conversation

Écris simplement ta demande en précisant que tu veux passer par ton système, par exemple :

> Avec mon système multi-agent : rédige un courriel de relance pour un client qui n'a pas payé sa facture de mars.

> Utilise mon système pour écrire un script Python qui sauvegarde chaque soir le dossier Documents sur un disque externe.

Outils disponibles pour Claude :

| Outil | Usage |
|---|---|
| `traiter_demande` | Traite une demande et renvoie le résultat validé (peut prendre quelques minutes). |
| `lancer_demande` / `suivre_demande` | Même chose en arrière-plan, pour les longues tâches. |
| `ajouter_source` | Ajoute un texte de référence dans la base (« Ajoute ce document à ma base : … »). |
| `chercher_connaissances`, `lire_document`, `lister_documents` | Consulter la base de connaissances. |
| `lister_agents` | Voir les agents spécialisés, y compris ceux créés par le routeur. |

### Ajouter tes propres documents

- Depuis l'app Claude : colle le texte et demande de l'ajouter à ta base (outil `ajouter_source`).
- En ligne de commande : `sma importer chemin/vers/un/dossier` (fichiers .txt, .md, .py, .json, .csv, .html… ;
  pour les PDF, installe d'abord `pip install pypdf`). Les fichiers déjà importés sont ignorés.

## Ajouter ou modifier un agent spécialisé

Chaque agent est un fichier JSON dans `agents/` :

```json
{
  "nom": "traduction",
  "titre": "Agent de traduction",
  "description": "Traduit des textes… (le routeur lit cette description pour choisir)",
  "instructions": "Tu es l'agent de traduction… (prompt système de l'agent)",
  "effort": "high",
  "cree_par": "victor"
}
```

Tu peux les modifier à la main. Les agents créés automatiquement par le routeur portent `"cree_par": "routeur"` :
relis-les de temps en temps pour ajuster leurs instructions.

## Réglages (`.env`)

| Variable | Défaut | Rôle |
|---|---|---|
| `ANTHROPIC_API_KEY` | | Clé API Claude (obligatoire) |
| `SMA_MODELE` | `claude-opus-5-5` | Modèle utilisé par les agents |
| `SMA_MAX_ESSAIS` | `5` | Essais de correction maximum |
| `SMA_DOSSIER_DONNEES` | `./donnees` | Base de connaissances et historique |
| `SMA_DOSSIER_AGENTS` | `./agents` | Définitions des agents spécialisés |
| `SMA_FALLBACKS` | `1` | Si le modèle refuse une demande pour raison de sécurité, l'API la relance automatiquement sur un modèle de secours |
| `SMA_SECRET_URL` | | Segment secret de l'URL en mode HTTP |

## Structure du code

```
sma/
  config.py          réglages
  llm.py             accès à l'API Claude (réponses structurées, boucle d'outils, recherche web)
  connaissances.py   base de connaissances SQLite avec recherche plein texte
  registre.py        registre des agents spécialisés (agents/*.json)
  agents_systeme.py  cerveau, routeur, recherche, spécialiste, vérificateur, archiviste
  orchestrateur.py   enchaînement des agents et suivi des demandes
  serveur_mcp.py     serveur MCP pour l'app Claude
  cli.py             commande `sma`
agents/              agents spécialisés (codage, rédaction, + ceux créés par le routeur)
tests/               tests sans appel à l'API
```

Lancer les tests : `pip install -e ".[dev]"` puis `pytest`.

## Coûts

Chaque demande fait plusieurs appels à l'API : analyse, routage, production, vérification, archivage, et éventuellement
recherche web et corrections. Le coût dépend surtout de la longueur des résultats et du nombre d'essais ;
suis ta consommation dans la console Anthropic (https://console.anthropic.com) et fixe-y une limite de dépense. Pour réduire les coûts,
tu peux baisser `SMA_MAX_ESSAIS` ou choisir un modèle moins cher dans `SMA_MODELE` (par exemple `claude-sonnet-5-5`).
