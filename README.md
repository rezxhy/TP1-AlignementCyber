# Projet TP1 – Conception d'un Agent de Stratégie et d'Alignement Cyber
## Cas d'étude : TotalEnergies

## 1. Présentation du projet

Ce projet consiste à concevoir un agent intelligent d'analyse et d'alignement cyber destiné à accompagner la veille réglementaire et technique d'une organisation du secteur de l'énergie.

L'objectif est d'automatiser une partie de l'analyse des sources de veille, de transformer les informations collectées en exigences de sécurité et de faciliter leur validation par un humain.

Le projet s'appuie sur le cas d'étude TotalEnergies.

## 2. Objectifs

- Automatiser l'analyse de sources de veille cyber.
- Identifier les exigences de sécurité pertinentes.
- Classer les exigences selon différents axes de sécurité.
- Associer les exigences aux textes et aux risques correspondants.
- Intégrer une validation humaine dans le processus.
- Centraliser les informations dans Notion.
- Visualiser et piloter les résultats à travers un tableau de bord.

## 3. Architecture technique

Le projet repose sur les technologies suivantes :

| Technologie | Utilisation |
|---|---|
| Python | Développement du cockpit de supervision |
| Streamlit | Interface de visualisation et de validation |
| TypeScript | Développement des agents |
| Vercel AI SDK | Orchestration des appels au modèle IA |
| Google Gemini | Analyse et génération des exigences |
| Zod | Validation des données structurées |
| Notion API | Stockage et gestion des données |
| Git / GitHub | Gestion de versions du projet |

## 4. Fonctionnalités développées

### 4.1 Agent d'analyse à partir d'un fichier texte

Le fichier `agent.ts` permet de :
- Lire une source de veille locale.
- Analyser son contenu avec Google Gemini.
- Générer une exigence de sécurité structurée.
- Enregistrer le résultat dans `veille_ds.json`.
- Créer une entrée dans la base Notion des exigences.

### 4.2 Agent d'analyse à partir de Notion

Le fichier `agent-notion.ts` permet de :
- Récupérer directement le contenu d'une page Notion.
- Extraire les informations textuelles disponibles.
- Transmettre le contenu au modèle Gemini.
- Générer une exigence structurée.
- Enregistrer le résultat localement et dans Notion.

### 4.3 Cockpit de supervision

Le fichier `app.py` contient une interface Streamlit organisée autour de quatre vues :

- **Fil de veille** : consultation des sources et des exigences associées.
- **Textes et matrices** : visualisation des relations entre les bases Notion.
- **Validation humaine** : validation, correction ou rejet des exigences.
- **Pilotage et échéances** : consultation des lots d'action, responsables, échéances et avancement.

### 4.4 Validation humaine

L'intervention humaine permet de contrôler les propositions de l'agent avant leur validation.

Les décisions sont synchronisées avec Notion et enregistrées localement dans le fichier JSON.

## 5. Organisation du projet

```text
TP1-AlignementCyber/
│
├── .agents/
│   └── skills/
│       └── total-data-security-audit/
│           └── SKILL.md
│
├── agent.ts
├── agent-notion.ts
├── app.py
├── inspect_notion.py
├── test-notion.ts
├── texte.txt
├── veille_ds.json
├── package.json
├── package-lock.json
├── .env.example
├── .gitignore
└── README.md
```

## 6. Installation et configuration

### Prérequis

- Node.js et npm
- Python 3
- Un compte Google Gemini
- Un espace Notion avec les bases de données nécessaires

### Installation des dépendances

Installer les dépendances Node.js :

```bash
npm install
```

Installer les dépendances Python nécessaires :

```bash
pip install streamlit requests
```

### Configuration des variables d'environnement

Créer un fichier `.env` à partir de `.env.example` :

```bash
cp .env.example .env
```

Renseigner ensuite les variables nécessaires :
- Clé API Gemini
- Token d'intégration Notion
- Identifiants des bases Notion
- Modèle Gemini utilisé

**Important :** le fichier `.env` contient des informations confidentielles. Il ne doit jamais être publié sur GitHub.

## 7. Exécution du projet

### Lancer l'agent à partir d'un fichier texte

```bash
node --env-file=.env --import tsx agent.ts texte.txt ID_PAGE_NOTION
```

### Lancer l'agent à partir d'une page Notion

```bash
node --env-file=.env --import tsx agent-notion.ts ID_PAGE_NOTION
```

Remplacer `ID_PAGE_NOTION` par l'identifiant de la page Notion à analyser.

### Lancer le cockpit Streamlit

```bash
streamlit run app.py
```

L'interface de supervision sera accessible depuis le navigateur.

## 8. Sécurité et bonnes pratiques

- Ne jamais publier le fichier `.env`.
- Ne jamais exposer les clés API ou les tokens Notion.
- Conserver `.env.example` avec des valeurs fictives.
- Vérifier les exigences générées par l'IA avant leur validation.
- Contrôler les relations entre les bases Notion.
- Maintenir une traçabilité des corrections humaines.

## 9. Limites du projet

Les exigences générées par l'IA constituent des propositions qui nécessitent une validation humaine.

La qualité des résultats dépend notamment de la pertinence et de l'exhaustivité des sources transmises au modèle.

L'agent connecté à Notion analyse le contenu textuel récupérable des pages ; les pièces jointes et les contenus externes ne sont pas automatiquement interprétés.

## 10. Conclusion

Ce projet met en œuvre une approche combinant intelligence artificielle, veille cyber, structuration des exigences et supervision humaine.

Il permet de proposer un processus d'analyse plus automatisé tout en conservant le contrôle humain sur les décisions de sécurité.

---

**Projet réalisé dans le cadre du TP1 – Agent de Stratégie et d'Alignement Cyber.**
