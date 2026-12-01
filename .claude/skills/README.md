# Compétences (skills) du système

Compétences chargées par Claude Code pour ce dossier. Les agents qui ont l'outil `Skill` les utilisent à la demande (rien n'est préchargé, pour économiser le quota).

| Compétence | Utilisée par | Origine |
|---|---|---|
| `systematic-debugging` | codage, verificateur | obra/superpowers |
| `test-driven-development` | codage | obra/superpowers |
| `verification-before-completion` | codage, redaction, schemas, verificateur | obra/superpowers |
| `writing-plans` | codage | obra/superpowers |

## Origine et licence

Ces quatre dossiers sont des copies **modifiées** de [obra/superpowers](https://github.com/obra/superpowers)
(commit `22f0b463e7a5e579904dd6211a520321035526f7`, 2026-12-01), sous licence MIT, Copyright (c) 2025 Jesse Vincent.
Le texte de la licence est dans `LICENSE-superpowers`.

Modifications : description en français, encadré « Adaptation » en tête de chaque `SKILL.md` (sous-agent sans contact direct avec Victor,
livrables dans `donnees/livrables/<identifiant>/`, pas de commit), références `superpowers:<nom>` remplacées par `<nom>`,
et, dans `writing-plans`, emplacement du plan et section « Execution Handoff » réécrits pour suivre le flux du cerveau.

Le plugin superpowers complet n'est **pas** installé : son crochet de démarrage oblige Claude à passer par ses compétences avant
toute réponse, ce qui entrerait en conflit avec `CLAUDE.md`.

## Plugins déclarés dans `.claude/settings.json`

| Plugin | Catalogue | Apport |
|---|---|---|
| `document-skills` | `anthropic-agent-skills` (dépôt anthropics/skills, Apache 2.0) | Créer et lire des fichiers Word, PDF, PowerPoint et Excel. Nécessite Python. |
| `skill-creator` | `claude-plugins-official` (Anthropic) | Créer ou améliorer une compétence. |
| `context7` | `claude-plugins-official` (serveur d'Upstash) | Documentation à jour des bibliothèques de code, sans clé. |
