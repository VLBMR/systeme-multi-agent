# Base de connaissances

Base partagée par tous les agents du système. Ce sont de simples fichiers Markdown : tu peux les lire, les modifier et en ajouter toi-même.

| Dossier | Contenu | Qui écrit |
|---|---|---|
| `sources/` | Tes documents de référence : notes, consignes de style, informations sur ton activité, code à réutiliser… | Toi (ou le cerveau quand tu lui donnes un document) |
| `recherches/` | Synthèses des recherches web, avec leurs sources | Agent `recherche-web` |
| `productions/` | Résultats validés par le vérificateur, avec une fiche | Agent `archiviste` |

`INDEX.md` liste tous les documents avec un résumé d'une ligne : c'est le point d'entrée des agents.

## Ajouter une source à la main

Crée un fichier dans `sources/`, par exemple `sources/style-courriels.md`, avec cet en-tête :

```
---
titre: Mon style pour les courriels
type: source
date: 2026-12-01
mots-cles: [courriel, style, ton]
---

(le contenu)
```

Puis ajoute une ligne dans `INDEX.md`, section « Sources ». Tu peux aussi déposer d'autres types de fichiers (PDF, .txt, .py…) : les agents savent les lire.
