# Schéma du système multi-agent de Victor

Version Mermaid du schéma `schema.svg` (même contenu). GitHub l'affiche directement ; `schema.svg` s'ouvre dans n'importe quel navigateur (double-clic sous Windows).

```mermaid
flowchart TB
    V["Victor<br/>abonnement Claude"]
    D["Commande /demande<br/>ou demande directe"]
    V --> D

    subgraph CERVEAU["CERVEAU : session principale Claude Code (abonnement Claude de Victor, aucune clé API) : il enchaîne tous les sous-agents, qui ne s'appellent jamais entre eux"]
        direction LR
        C1["1. Analyser<br/>tâche précise, 3 à 6 critères,<br/>identifiant, consulte INDEX.md + Grep"]
        C2["2. Recherche web<br/>si infos récentes ou externes<br/>(optionnel)"]
        C3["3. Router<br/>demande au routeur<br/>quel agent doit produire"]
        C4["4. Produire puis vérifier<br/>a. lance la production<br/>b. lance le vérificateur<br/>(5 essais au maximum)"]
        C5["5. Archiver<br/>lance l'archiviste"]
        C6["6. Journal + réponse"]
        C1 -.-> C2
        C2 -.-> C3
        C1 --> C3
        C3 --> C4
        C4 -->|"REJETÉ : corrections → nouvel essai"| C4
        C4 ==>|"VALIDÉ"| C5
        C5 --> C6
    end

    D --> C1
    C6 -->|"Réponse : résultat, agent utilisé, nombre d'essais, sources web"| V

    RW["recherche-web (optionnel)<br/>WebSearch, WebFetch<br/>synthèse sourcée"]
    R["routeur<br/>lit .claude/agents/, choisit l'agent<br/>répond AGENT, CRÉÉ, RAISON"]
    NEW["Nouvel agent créé<br/>.claude/agents/#lt;nom#gt;.md<br/>ex. : schemas"]
    P["Agent de production<br/>codage, redaction, agents créés<br/>lit la base (Grep), écrit le livrable"]
    VER["vérificateur<br/>contrôle les critères, ne modifie jamais le livrable<br/>VERDICT : VALIDÉ ou REJETÉ + note et corrections"]
    A["archiviste<br/>copie le livrable dans productions/<br/>+ FICHE.md + ligne dans INDEX.md"]
    FAIL["Après 5 rejets : arrêt<br/>dernière version présentée à Victor comme NON validée,<br/>avec les problèmes restants ; pas d'archivage"]

    C2 <-.-> RW
    C3 <--> R
    R -.->|"crée si aucun agent adapté"| NEW
    NEW -.->|"rejoint la production"| P
    C4 <--> P
    C4 <--> VER
    C5 <--> A
    VER -.->|"REJETÉ au 5e essai"| FAIL

    LIV["livrables/#lt;id#gt;/<br/>le livrable de chaque essai"]
    P -->|"écrit"| LIV
    LIV -->|"lu par"| VER

    subgraph KB["connaissances/ : base de connaissances partagée (fichiers Markdown)"]
        INDEX["INDEX.md<br/>point d'entrée"]
        RECH["recherches/<br/>synthèses web"]
        SRC["sources/<br/>documents de Victor<br/>(jamais modifiés sans son accord)"]
        PROD["productions/<br/>résultats validés + FICHE.md"]
    end
    HIST["historique/#lt;id#gt;.md<br/>journal de la demande"]

    C1 -->|"consulte INDEX.md + Grep"| INDEX
    RW -->|"écrit la synthèse + ligne INDEX"| RECH
    V -->|"ajoute ses documents (ou via le cerveau)"| SRC
    A -->|"écrit fiche + copie + ligne INDEX"| PROD
    C6 -->|"écrit le journal"| HIST

    classDef vic fill:#fde7c8,stroke:#c77700,color:#1b1f24
    classDef brain fill:#ffffff,stroke:#2f5fd0,color:#1b1f24
    classDef sys fill:#dfe9ff,stroke:#2f5fd0,color:#1b1f24
    classDef prod fill:#dff3e3,stroke:#1e7a3a,color:#1b1f24
    classDef store fill:#f1f1f1,stroke:#6b6f75,color:#1b1f24
    classDef fail fill:#fde4e2,stroke:#b3261e,color:#1b1f24
    classDef opt stroke-dasharray:6 4
    class V,D vic
    class C1,C3,C4,C5,C6 brain
    class C2 brain
    class C2 opt
    class RW,R,VER,A sys
    class RW opt
    class P,NEW prod
    class NEW opt
    class LIV,INDEX,RECH,SRC,PROD,HIST store
    class FAIL fail
    style CERVEAU fill:#e8eefc,stroke:#2f5fd0
    style KB fill:#fafafa,stroke:#8a8f96
```

## Légende

**Couleurs** : orange = Victor et sa demande ; bleu = cerveau et sous-agents du système (routeur, recherche-web, vérificateur, archiviste) ; vert = agents de production ; gris = dossiers et fichiers ; rouge = issue après 5 rejets.
**Traits** : pointillé = optionnel ou conditionnel ; double flèche = le cerveau lance le sous-agent et reçoit sa réponse ; flèche épaisse = livrable validé.

## Les étapes

1. **Analyser** : le cerveau (la session principale Claude Code, qui tourne avec l'abonnement Claude de Victor, sans clé API) reformule la demande en tâche précise, écrit 3 à 6 critères de réussite, choisit un identifiant `AAAA-MM-JJ-sujet` et consulte `connaissances/INDEX.md` (+ Grep).
2. **Recherche web (optionnelle)** : seulement si la tâche a besoin d'informations récentes ou externes. L'agent `recherche-web` enregistre sa synthèse dans `connaissances/recherches/` et renvoie son chemin.
3. **Router** : le `routeur` choisit l'agent de production adapté (`codage`, `redaction`…). S'il n'en existe aucun, il crée un nouvel agent dans `.claude/agents/<nom>.md` (exemple : `schemas`).
4. **Produire puis vérifier (5 essais au maximum)** : le cerveau lance l'agent de production, qui écrit dans `livrables/<identifiant>/`, puis le `vérificateur`, qui répond VALIDÉ ou REJETÉ avec des corrections. En cas de rejet, le cerveau relance la production avec les corrections. Après 5 rejets : arrêt, la dernière version est présentée à Victor comme **non validée**, avec les problèmes restants, sans archivage.
5. **Archiver** : une fois validé, l'`archiviste` copie le livrable dans `connaissances/productions/<identifiant>/` avec une `FICHE.md` et ajoute une ligne dans `INDEX.md`.
6. **Journal et réponse** : le cerveau écrit `historique/<identifiant>.md` et répond à Victor (résultat ou son emplacement, agent utilisé, nombre d'essais, sources web).

Les sous-agents ne s'appellent jamais entre eux : c'est toujours le cerveau qui les enchaîne et leur transmet le contexte (tâche, critères, corrections, chemins des documents).

## Fichiers

- `schema.svg` : schéma autonome (aucune ressource externe), à ouvrir dans un navigateur.
- `schema.md` : ce fichier (version Mermaid + légende).
- `apercu.png` : rendu PNG du SVG, utilisé pour vérifier visuellement la mise en page.

Vérifications : XML du SVG validé (`xml.dom.minidom` et `xmllint --noout`) ; rendu Chromium (Playwright) contrôlé à l'œil, sans texte chevauché ni flèche traversant un texte. Le Mermaid a été relu ligne par ligne (syntaxe `flowchart` standard supportée par GitHub) mais pas compilé automatiquement.
