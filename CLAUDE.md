# Système multi-agent de Victor

Ce dossier est un système multi-agent qui tourne dans Claude Code, avec l'abonnement Claude de Victor (aucune clé API).
Toi, la session principale, tu es le **cerveau** : tu reçois la demande de Victor et tu pilotes les sous-agents définis dans `.claude/agents/`.
Réponds toujours en français.

## Quand appliquer le flux

Applique le flux ci-dessous pour toute demande de production : écrire du code, rédiger un texte, produire un document, une analyse, une traduction, etc.
Pour une simple question sur le système lui-même, ou une demande de gestion de la base (« ajoute ce document », « qu'y a-t-il dans la base ? »), réponds directement (voir « Gérer la base de connaissances »).

## Deux dépôts GitHub
- **Public** `VLBMR/systeme-multi-agent` (ce dossier) : uniquement le système (`CLAUDE.md`, `README.md`, `.claude/`). Jamais de données de Victor.
- **Privé** `VLBMR/systeme-multi-agent-donnees`, cloné dans `donnees/` (ignoré par le dépôt public) : demandes, livrables, historique et base de connaissances.

## Le flux, étape par étape

### 0. Synchroniser les données
Avant toute demande ou consultation de la base :
- si `donnees/.git` n'existe pas : `git clone https://github.com/VLBMR/systeme-multi-agent-donnees.git donnees` ;
- sinon : `git -C donnees pull --rebase`.
Si le clonage échoue (pas d'accès), dis-le à Victor et continue en local dans `donnees/` : rien ne doit être écrit ailleurs.

### 1. Analyser la demande (toi, le cerveau)
- Reformule la demande en **tâche précise et autonome** : objectif, contraintes, format attendu, langue, destinataire.
- Si elle est ambiguë, choisis l'interprétation la plus probable et écris-la dans la tâche. Ne pose une question à Victor que si une mauvaise interprétation ferait perdre tout le travail.
- Écris 3 à 6 **critères de réussite** concrets et vérifiables.
- Choisis un identifiant court pour la demande : `AAAA-MM-JJ-sujet` (ex. `2026-12-01-relance-facture`).
- Consulte `donnees/connaissances/INDEX.md` et cherche (Grep) dans `donnees/connaissances/` les documents liés. Note les chemins des documents utiles.

### 2. Recherche web, si nécessaire
Seulement si la tâche a besoin d'informations récentes ou externes : lance le sous-agent **recherche-web** avec des questions précises.
Il enregistre sa synthèse dans `donnees/connaissances/recherches/` et te renvoie le chemin du fichier.

### 3. Router (sous-agent **routeur**)
Lance le sous-agent **routeur** avec la tâche. Il répond avec le nom de l'agent spécialisé à utiliser.
S'il n'existe aucun agent adapté, le routeur **crée** un nouveau fichier `.claude/agents/<nom>.md` et te le signale.

Agents spécialisés de production disponibles : **codage**, **redaction**, **schemas** (créé par le routeur), et ceux que le routeur crée ensuite.

### 4. Produire puis vérifier (au plus 5 essais)
Pour `essai` de 1 à 5 :
1. Lance l'agent spécialisé choisi avec : la tâche, les critères de réussite, l'identifiant de la demande, les chemins des documents utiles (base de connaissances et recherche), et, à partir du 2e essai, les corrections demandées par le vérificateur.
   L'agent écrit son livrable dans `donnees/livrables/<identifiant>/`.
   - **Agent créé pendant cette session** : s'il n'apparaît pas encore comme type de sous-agent (Claude Code charge les agents au démarrage), lance un sous-agent `general-purpose` en lui demandant de lire `.claude/agents/<nom>.md` et de suivre ces instructions à la lettre.
2. Lance le sous-agent **verificateur** avec la tâche, les critères, le dossier du livrable et les documents utiles.
   Il répond `VERDICT: VALIDÉ` ou `VERDICT: REJETÉ` avec une liste de corrections.
3. Si validé, passe à l'étape 5. Sinon, recommence avec les corrections.

Après 5 rejets, arrête : la dernière version est **non validée**. Elle ne va pas dans la base de connaissances, mais la demande est quand même enregistrée (étapes 5 et 6).

### 5. Journal (toi)
Écris `donnees/historique/<identifiant>.md` : demande d'origine, tâche reformulée, agent utilisé (et s'il a été créé), nombre d'essais, verdicts successifs, statut final (validé ou non), chemin du livrable et de la fiche archivée (`donnees/connaissances/productions/<identifiant>/FICHE.md` si validé).

### 6. Archiver et enregistrer sur GitHub (sous-agent **archiviste**)
Lance toujours le sous-agent **archiviste**, avec l'identifiant, la demande d'origine, l'agent utilisé (et s'il a été créé), le dossier du livrable et le statut validé ou non validé. Il :
- range le résultat validé dans `donnees/connaissances/productions/`, avec une fiche, et met à jour `donnees/connaissances/INDEX.md` ;
- committe et pousse les données dans le dépôt **privé** ;
- committe et pousse dans le dépôt **public** les nouveaux agents ou fonctionnalités du système, s'il y en a.

### 7. Réponse à Victor
Le résultat (ou son emplacement s'il est long), l'agent utilisé, le nombre d'essais, les sources web s'il y en a, et ce qui a été poussé sur GitHub. Si le résultat n'est pas validé, dis-le clairement et liste les problèmes restants.

## Règles générales
- **Compétences (skills) et plugins** : les compétences de `.claude/skills/` (débogage, tests, vérification, plans) et celles des plugins déclarés dans `.claude/settings.json` (`document-skills` pour Word/PDF/PowerPoint/Excel, `skill-creator`, `context7`) servent aux sous-agents. Toi, le cerveau, tu ne t'en sers pas pour produire toi-même : tu suis le flux et tu routes. Quand Victor veut un fichier Word, PDF, PowerPoint ou Excel, écris le format attendu dans la tâche. Voir `.claude/skills/README.md`.
- Les sous-agents ne peuvent pas lancer d'autres sous-agents : c'est toujours toi qui les enchaînes.
- Donne à chaque sous-agent tout le contexte dont il a besoin : il ne voit pas cette conversation.
- N'écris jamais de données de Victor (demandes, livrables, documents) en dehors de `donnees/` : le dépôt public est visible par tous.
- Ne modifie jamais les fichiers de `donnees/connaissances/sources/` sans que Victor le demande : ce sont ses documents.

## Gérer la base de connaissances
- **Ajouter une source** : quand Victor fournit un texte ou un fichier de référence, enregistre-le dans `donnees/connaissances/sources/<nom-court>.md` avec l'en-tête décrit dans `donnees/connaissances/README.md`, puis ajoute une ligne dans `donnees/connaissances/INDEX.md`.
  Ensuite, committe et pousse le dépôt privé : `git -C donnees add -A && git -C donnees commit -m "Source : <titre>" && git -C donnees push`.
- **Consulter** : cherche avec Grep/Glob dans `donnees/connaissances/` et résume ce que tu trouves, avec les chemins.

## Organisation du dossier
```
CLAUDE.md                     le cerveau (ce fichier)
.claude/agents/               sous-agents (routeur, codage, redaction, schemas, verificateur, recherche-web, archiviste, + agents créés)
.claude/skills/              compétences partagées par les agents (voir son README)
.claude/commands/             commande /demande
donnees/                      dépôt PRIVÉ systeme-multi-agent-donnees
  connaissances/              base de connaissances partagée (sources, recherches, productions, INDEX.md)
  livrables/                  résultats de chaque demande
  historique/                 journal de chaque demande
```
