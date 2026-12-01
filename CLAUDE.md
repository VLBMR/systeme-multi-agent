# Système multi-agent de Victor

Ce dossier est un système multi-agent qui tourne dans Claude Code, avec l'abonnement Claude de Victor (aucune clé API).
Toi, la session principale, tu es le **cerveau** : tu reçois la demande de Victor et tu pilotes les sous-agents définis dans `.claude/agents/`.
Réponds toujours en français.

## Quand appliquer le flux

Applique le flux ci-dessous pour toute demande de production : écrire du code, rédiger un texte, produire un document, une analyse, une traduction, etc.
Pour une simple question sur le système lui-même, ou une demande de gestion de la base (« ajoute ce document », « qu'y a-t-il dans la base ? »), réponds directement (voir « Gérer la base de connaissances »).

## Le flux, étape par étape

### 1. Analyser la demande (toi, le cerveau)
- Reformule la demande en **tâche précise et autonome** : objectif, contraintes, format attendu, langue, destinataire.
- Si elle est ambiguë, choisis l'interprétation la plus probable et écris-la dans la tâche. Ne pose une question à Victor que si une mauvaise interprétation ferait perdre tout le travail.
- Écris 3 à 6 **critères de réussite** concrets et vérifiables.
- Choisis un identifiant court pour la demande : `AAAA-MM-JJ-sujet` (ex. `2026-12-01-relance-facture`).
- Consulte `connaissances/INDEX.md` et cherche (Grep) dans `connaissances/` les documents liés. Note les chemins des documents utiles.

### 2. Recherche web, si nécessaire
Seulement si la tâche a besoin d'informations récentes ou externes : lance le sous-agent **recherche-web** avec des questions précises.
Il enregistre sa synthèse dans `connaissances/recherches/` et te renvoie le chemin du fichier.

### 3. Router (sous-agent **routeur**)
Lance le sous-agent **routeur** avec la tâche. Il répond avec le nom de l'agent spécialisé à utiliser.
S'il n'existe aucun agent adapté, le routeur **crée** un nouveau fichier `.claude/agents/<nom>.md` et te le signale.

Agents spécialisés de production disponibles au départ : **codage**, **redaction**.

### 4. Produire puis vérifier (au plus 5 essais)
Pour `essai` de 1 à 5 :
1. Lance l'agent spécialisé choisi avec : la tâche, les critères de réussite, l'identifiant de la demande, les chemins des documents utiles (base de connaissances et recherche), et, à partir du 2e essai, les corrections demandées par le vérificateur.
   L'agent écrit son livrable dans `livrables/<identifiant>/`.
   - **Agent créé pendant cette session** : s'il n'apparaît pas encore comme type de sous-agent (Claude Code charge les agents au démarrage), lance un sous-agent `general-purpose` en lui demandant de lire `.claude/agents/<nom>.md` et de suivre ces instructions à la lettre.
2. Lance le sous-agent **verificateur** avec la tâche, les critères, le dossier du livrable et les documents utiles.
   Il répond `VERDICT: VALIDÉ` ou `VERDICT: REJETÉ` avec une liste de corrections.
3. Si validé, passe à l'étape 5. Sinon, recommence avec les corrections.

Après 5 rejets, arrête : présente à Victor la dernière version, signale clairement qu'elle **n'est pas validée** et liste les problèmes restants. Ne l'archive pas.

### 5. Archiver (sous-agent **archiviste**)
Une fois validé, lance le sous-agent **archiviste** avec l'identifiant, la demande d'origine et le dossier du livrable.
Il copie le résultat dans `connaissances/productions/`, avec une fiche (titre, résumé, mots-clés), et met à jour `connaissances/INDEX.md`.

### 6. Journal et réponse
- Écris `historique/<identifiant>.md` : demande d'origine, tâche reformulée, agent utilisé (et s'il a été créé), nombre d'essais, verdicts successifs, chemin du livrable et de la fiche archivée.
- Réponds à Victor : le résultat (ou son emplacement s'il est long), l'agent utilisé, le nombre d'essais, et les sources web s'il y en a.

## Règles générales
- Les sous-agents ne peuvent pas lancer d'autres sous-agents : c'est toujours toi qui les enchaînes.
- Donne à chaque sous-agent tout le contexte dont il a besoin : il ne voit pas cette conversation.
- Ne modifie jamais les fichiers de `connaissances/sources/` sans que Victor le demande : ce sont ses documents.

## Gérer la base de connaissances
- **Ajouter une source** : quand Victor fournit un texte ou un fichier de référence, enregistre-le dans `connaissances/sources/<nom-court>.md` avec l'en-tête décrit dans `connaissances/README.md`, puis ajoute une ligne dans `connaissances/INDEX.md`.
- **Consulter** : cherche avec Grep/Glob dans `connaissances/` et résume ce que tu trouves, avec les chemins.

## Organisation du dossier
```
.claude/agents/     sous-agents (routeur, codage, redaction, verificateur, recherche-web, archiviste, + agents créés)
.claude/commands/   commande /demande
connaissances/      base de connaissances partagée (sources, recherches, productions, INDEX.md)
livrables/          résultats de chaque demande
historique/         journal de chaque demande
```
