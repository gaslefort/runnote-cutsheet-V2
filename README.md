# 🎮 RunNote & CutSheet V2

**Application locale d'analyse de runs et de marqueurs vidéo**

> Projet de Génie Logiciel — Licence 2 Informatique, ISI Tunis (2026–2027)

---

## 📋 Description

RunNote & CutSheet V2 est une application de bureau **100% locale** conçue pour les
joueurs (speedrunners, analystes de parties) et les créateurs de contenu vidéo.
Elle permet de :

- **Visionner** des fichiers vidéo locaux (`.mp4`, `.mkv`, `.mov`, `.avi`, `.webm`…)
  directement dans l'application, sans jamais modifier les fichiers originaux sur le disque.
- **Renommer virtuellement** les enregistrements bruts (ex. `2026-11-28_19-27-58.mkv` →
  `PB 12`) tout en conservant le chemin et le nom d'origine.
- **Annoter** la vidéo avec des **marqueurs temporels interactifs** (Split, Reset, Clip,
  Effet, Autre) et sauter à n'importe quel instant d'un simple clic.
- **Rédiger une fiche de synthèse** par run (date, catégorie, temps, statut, notes libres).
- **Exporter** les données en **JSON** et **Markdown**, et **sauvegarder / restaurer** la
  base de données SQLite.

**Aucun serveur distant, aucun compte requis, aucune donnée envoyée sur Internet.**

---

## ✨ Fonctionnalités

| Fonctionnalité | Détail |
|:---------------|:-------|
| 🎥 Lecteur vidéo intégré | Contrôles superposés style YouTube, Play/Pause (`Espace`), plein écran (`F` / double-clic), timeline, vitesse, volume |
| 📝 Alias virtuels | Renommage dans l'application sans toucher au fichier disque |
| 📍 Marqueurs temporels | CRUD complet, 5 types (Split, Reset, Clip, Effet, Autre), clic → seek vidéo |
| 🔍 Filtrage des marqueurs | Par type via un menu déroulant |
| 📊 Fiche de synthèse | Date, catégorie/mode, temps/résultat, statut (PB, Reset, À analyser, Terminée), notes |
| 📤 Export JSON & Markdown | Fichiers structurés et lisibles, générés sur le disque |
| 💾 Backup & Restauration | Copie sécurisée de la base SQLite avec validation d'intégrité |
| 🔄 Relocalisation | Détection automatique des vidéos déplacées + pointage vers le nouvel emplacement |
| ⏱️ Reprise de lecture | Mémorisation automatique de la dernière position par vidéo |
| 🧪 Suite de tests | 22 tests automatisés (unitaires, services, UI fonctionnels) |

---

## 🏗️ Architecture

L'application suit une **architecture en trois couches** séparant clairement
l'affichage, la logique métier et l'accès aux données :

```
┌─────────────────────────────────────────────────────────┐
│           Couche Présentation (PySide6 / UI)            │
│  MainWindow │ VideoPlayerWidget │ MarkerPanel │ Summary │
├─────────────────────────────────────────────────────────┤
│        Couche Logique Métier & Services (Python)        │
│     RunService  │  MarkerService  │  ExportBackupService│
├─────────────────────────────────────────────────────────┤
│        Couche Accès aux Données (DAO / Repository)      │
│           SQLiteRepository (requêtes paramétrées)       │
└─────────────────────────────────────────────────────────┘
              │                           │
        Vidéos locales              runnote.db
     (lecture seule, jamais      (métadonnées uniquement,
       modifiées sur disque)      zéro binaire vidéo)
```

---

## 📁 Structure du projet

```
runnote-cutsheetV2/
├── main.py                          # Point d'entrée de l'application
├── requirements.txt                 # Dépendances Python (PySide6)
├── README.md                        # Ce fichier
├── .gitignore
├── data/
│   └── runnote.db                   # Base SQLite locale (créée automatiquement)
├── src/
│   └── runnote/
│       ├── __init__.py
│       ├── models.py                # Modèles de données (VideoRun, Marker, enums)
│       ├── database.py              # Repository SQLite (DAO, schéma, migrations)
│       ├── services.py              # Logique métier (RunService, MarkerService, ExportBackupService)
│       └── ui/
│           ├── __init__.py
│           ├── delegates.py             # Délégués de rendu personnalisé (runs, marqueurs)
│           ├── main_window.py           # Fenêtre principale et bibliothèque des runs
│           ├── player_widget.py         # Lecteur vidéo intégré (QMediaPlayer + QVideoWidget)
│           ├── marker_panel.py          # Panneau des marqueurs temporels interactifs
│           └── summary_panel.py         # Fiche de synthèse, exports et backup/restauration
├── tests/
│   ├── __init__.py
│   ├── test_models.py               # Tests unitaires des modèles et helpers
│   ├── test_database_and_services.py # Tests des services et de la base SQLite
│   └── test_ui_functional.py        # Tests fonctionnels de l'interface graphique
├── RunNote_CutSheet_Presentation.pptx # Support de présentation (soutenance)
├── RunNote___CutSheet_V2.pdf        # Dossier / cahier des charges compilé (PDF)
└── docs/
    ├── cahier_des_charges.tex        # Source LaTeX du cahier de charge
    ├── conception_uml.md             # Documentation de la conception UML
    ├── demo_tests.md                 # Script de démonstration et checklist soutenance
    ├── tests_documentation.md        # Catalogue des tests et plan de tests manuels
    └── uml/
        ├── 01_use_case_global.puml   # Diagramme de cas d'utilisation global
        ├── 02_use_case_detail.puml   # Diagramme de cas d'utilisation détaillé
        ├── 03_sequence_chargement_relocalisation.puml
        ├── 04_sequence_marqueurs_export.puml
        ├── 05_class_diagram.puml     # Diagramme de classes
        └── images/                   # Rendus PNG des diagrammes
```

---

## 🛠️ Prérequis

- **Python 3.12+** (testé avec Python 3.14)
- **Windows 10/11** (le backend FFmpeg intégré dans PySide6 est utilisé pour le décodage
  vidéo)
- **Git** (pour cloner le dépôt)

> **Note :** Aucune installation externe de FFmpeg n'est nécessaire. PySide6 embarque
> son propre backend multimédia FFmpeg.

---

## 🚀 Installation et lancement

### 1. Cloner le dépôt

```bash
git clone https://github.com/gaslefort/runnote-cutsheet-V2.git
cd runnote-cutsheet-V2
```

### 2. Créer et activer l'environnement virtuel

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Installer les dépendances

```powershell
pip install -r requirements.txt
```

### 4. Lancer l'application

```powershell
python main.py
```

La base de données SQLite (`data/runnote.db`) est créée automatiquement au premier
lancement. Aucune configuration supplémentaire n'est nécessaire.

---

## 🧪 Exécution des tests

La suite de tests automatisés couvre les modèles, les services, la base de données et
l'interface graphique :

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**Résultat attendu :** 22 tests, tous `OK`.

Les tests incluent :
- **8 tests unitaires** — modèles de données, helpers de timecode, formatage de dates ISO, vérification de fichiers
- **8 tests de services** — CRUD SQLite, migrations, comptage/filtrage SQL, WAL/index, exports, backup/restauration
- **6 tests fonctionnels UI** — état vide, renommage double-clic, plein écran & overlay YouTube, compteurs temps réel, reprise de lecture, seek par marqueur, volume, gestion
  d'erreurs multimédia

> **Note :** Les messages en rouge/jaune affichés dans la console lors des tests
> (`[h264 @ ...]`, `[swscaler @ ...]`, `deprecated pixel format`) sont des
> avertissements internes du décodeur FFmpeg. Ils sont **normaux et sans impact**
> sur le fonctionnement de l'application.

---

## 📖 Utilisation

### Importer une vidéo
Cliquez sur **« + Importer une vidéo »** dans la bibliothèque à gauche et sélectionnez
un fichier vidéo local. Le fichier n'est ni copié ni déplacé — seule sa référence est
enregistrée dans la base SQLite.

### Renommer virtuellement
Double-cliquez sur le nom d'une vidéo dans la bibliothèque pour lui attribuer un alias
lisible (ex. `PB 12`). Le fichier original sur le disque n'est jamais modifié.

### Poser des marqueurs
Pendant la lecture, cliquez sur **« + Marqueur »** pour créer un marqueur à l'instant
courant. Choisissez un type (Split, Reset, Clip, Effet, Autre), un titre et une
description optionnelle. Cliquez sur un marqueur dans la liste pour sauter directement
à cet instant dans la vidéo.

### Rédiger la fiche de synthèse
Dans l'onglet **« Fiche & Export »**, renseignez la date, la catégorie, le temps réalisé,
le statut et vos notes d'analyse. Cliquez sur **« Enregistrer la fiche »** (la fiche est aussi
sauvegardée automatiquement lors du changement de run ou à la fermeture de l'application).

### Exporter et sauvegarder
- **Export JSON / Markdown** : génère un fichier structuré contenant la fiche et tous
  les marqueurs de la run sélectionnée.
- **Sauvegarde SQLite** : crée une copie sécurisée de toute la base de données à
  l'emplacement de votre choix.
- **Restauration** : restaure une sauvegarde préalablement créée (avec validation
  d'intégrité automatique).

### Relocaliser une vidéo manquante
Si une vidéo a été déplacée sur le disque, l'application le détecte automatiquement et
affiche un avertissement. Cliquez sur **« Relocaliser »** pour pointer vers le nouvel
emplacement — tous les marqueurs et notes sont conservés intacts.

---

## 🔧 Technologies utilisées

| Composant | Technologie | Rôle |
|:----------|:------------|:-----|
| Langage | **Python 3** | Langage principal, modulaire et testable |
| Interface graphique | **PySide6** (Qt6) | Fenêtre native, widgets, signaux/slots |
| Moteur vidéo | **QtMultimedia** (FFmpeg intégré) | Lecture locale de vidéos sans dépendance externe |
| Base de données | **SQLite 3** | Persistance locale, zéro serveur, requêtes paramétrées |
| Tests | **unittest** | Tests unitaires, services et fonctionnels UI |
| Versionnement | **Git / GitHub** | Branches, Issues, Pull Requests, Code Review |
| Documentation | **LaTeX** (Overleaf) + **Markdown** | Cahier de charge, conception UML, documentation des tests |

---

## 📐 Diagrammes UML

Les diagrammes de conception sont disponibles dans [`docs/uml/`](docs/uml/) :

1. **Cas d'utilisation global** — Vue d'ensemble des acteurs et fonctionnalités
2. **Cas d'utilisation détaillé** — Décomposition des cas d'utilisation principaux
3. **Séquence : Chargement & Relocalisation** — Flux d'import et de récupération d'une
   vidéo déplacée
4. **Séquence : Marqueurs & Export** — Flux d'ajout de marqueur et d'export de données
5. **Diagramme de classes** — Architecture des classes Python et relations

---

## ⚠️ Remarques sur la compatibilité vidéo

L'application ouvre la sélection de fichiers aux principaux conteneurs vidéo courants
(`.mp4`, `.mkv`, `.mov`, `.avi`, `.webm`) via le backend FFmpeg intégré dans PySide6.

Toutefois, **aucun lecteur ne peut garantir la lecture de 100% des combinaisons
conteneur/codec** existantes (fichiers chiffrés par DRM, codecs propriétaires rares ou
fichiers corrompus). Toute erreur de décodage est **interceptée proprement** par
l'application sans plantage, avec un message explicite affiché à l'utilisateur.

---

## 👤 Auteur

**Projet réalisé dans le cadre du module de Génie Logiciel**
Licence 2 Informatique — Institut Supérieur d'Informatique de Tunis (ISI Tunis)
Année universitaire 2026–2027

---

## 📄 Licence

Ce projet est un travail académique réalisé dans un cadre pédagogique.
