# Conception UML et Modèle SQLite — RunNote & CutSheet (V2)

Ce document accompagne les 5 diagrammes PlantUML situés dans `docs/uml/` et explique en termes simples comment chaque diagramme modélise notre architecture définitive (**Python 3 + PySide6 + SQLite 3**).

---

## 1. Petit lexique UML (zéro jargon non expliqué)

- **Acteur** : personne ou système externe qui interagit avec notre application (ex. `Utilisateur local`).
- **Cas d'utilisation (Use Case)** : une action concrète que l'utilisateur veut accomplir avec le logiciel (ex. *Ajouter un marqueur*, *Relocaliser un fichier*).
- **`<<include>>`** : relation qui veut dire **« inclut obligatoirement »** (pour réaliser A, le logiciel exécute toujours B ; ex. *Importer une vidéo* inclut toujours *Persister dans SQLite*). La flèche va de A vers B.
- **`<<extend>>`** : relation qui veut dire **« complète dans un cas particulier »** (B s'exécute seulement sous une condition à partir de A ; ex. *Relocaliser un fichier* étend *Ouvrir une vidéo* uniquement si le fichier a disparu du disque). La flèche va de l'extension vers le cas de base.
- **Diagramme de séquence** : montre **dans l'ordre chronologique (de haut en bas)** qui parle à qui dans le code quand l'utilisateur clique sur un bouton.
- **Diagramme de classes** : montre les « plans » des objets Python du programme (leurs données = **attributs**, leurs actions = **méthodes**) et leurs liens (`1` pour un, `0..*` pour zéro ou plusieurs).

---

## 2. Cas d'utilisation : Vue globale et Fiches détaillées

- Diagramme global : [`01_use_case_global.puml`](uml/01_use_case_global.puml)
- Diagramme détaillé : [`02_use_case_detail.puml`](uml/02_use_case_detail.puml)

### Fiche descriptive détaillée — UC : Ouvrir une run et relocaliser un fichier manquant

- **Acteur principal** : Utilisateur local.
- **Préconditions** : L'application est lancée ; au moins une *run* existe dans `runnote.db`.
- **Scénario nominal** :
  1. L'utilisateur clique sur une *run* dans la bibliothèque (ex. affichée sous son alias `PB 12`).
  2. Le système vérifie l'existence du fichier à son chemin d'origine (`file_path`) sans le modifier.
  3. Le fichier est présent : le lecteur `QMediaPlayer` charge la vidéo en lecture seule et affiche la liste triée des marqueurs ainsi que la fiche de synthèse.
- **Scénarios alternatifs / d'erreur** :
  - *A1 (Fichier déplacé, renommé ou supprimé sur le disque)* : `RunService` détecte que `file_path` n'existe plus. L'application ne plante pas : elle affiche un avertissement clair, laisse tous les marqueurs et notes consultables, et propose le bouton **« Relocaliser »**. Si l'utilisateur sélectionne le nouvel emplacement via `QFileDialog`, seul le chemin (`file_path` / `original_filename`) est mis à jour en SQLite : **aucun marqueur ni aucune note n'est perdu(e)**.
  - *A2 (Format ou codec non supporté / fichier corrompu)* : `QMediaPlayer` émet un signal d'erreur ; l'application intercepte ce signal et affiche un message explicite sans se fermer.
- **Postconditions** : Soit la vidéo est prête à être lue, soit les métadonnées restent protégées et consultables en attendant une relocalisation.

### Fiche descriptive détaillée — UC : Ajouter un marqueur et naviguer au clic

- **Acteur principal** : Utilisateur local.
- **Préconditions** : Une *run* est sélectionnée et sa vidéo est ouverte dans le lecteur.
- **Scénario nominal** :
  1. L'utilisateur met la vidéo en pause (ou laisse lire) et clique sur **« Ajouter un marqueur »**.
  2. Le logiciel lit le temps exact courant (`position()` en millisecondes $\rightarrow$ `time_seconds` en secondes).
  3. L'utilisateur choisit un type (`Split`, `Reset`, `Clip`, `Effet`, `Autre`), saisit un label (obligatoire) et une description (facultative), puis valide.
  4. `MarkerService` enregistre le marqueur dans la table `markers` de SQLite avec sa date de création, puis rafraîchit la liste triée par ordre chronologique.
  5. Plus tard, l'utilisateur clique sur ce marqueur dans la liste : `VideoPlayerWidget` appelle `setPosition(int(time_seconds * 1000))` et positionne la lecture exactement à cet instant.
- **Scénario alternatif** :
  - *A1 (Label vide)* : Le logiciel refuse l'enregistrement et demande un titre court.
  - *A2 (Modification / Suppression)* : L'utilisateur peut à tout moment modifier un marqueur existant ou le supprimer de SQLite.
- **Postconditions** : Le marqueur est persisté dans `runnote.db` et cliquable immédiatement.

---

## 3. Diagrammes de séquence

1. **Chargement, alias virtuel et relocalisation** : [`03_sequence_chargement_relocalisation.puml`](uml/03_sequence_chargement_relocalisation.puml)
2. **Ajout de marqueur, saut au clic et export JSON/Markdown** : [`04_sequence_marqueurs_export.puml`](uml/04_sequence_marqueurs_export.puml)

---

## 4. Diagramme de classes et passage au modèle relationnel SQLite

Diagramme de classes UML : [`05_class_diagram.puml`](uml/05_class_diagram.puml)

### Règle de passage UML $\rightarrow$ SQLite (ce que l'enseignant vérifie)

Dans notre diagramme de classes, une `VideoRun` possède de `0` à `N` (`0..*`) objets `Marker` (relation de **composition**). En base de données relationnelle SQLite :
1. Chaque entité devient une **table** (`runs` et `markers`).
2. L'association `1` $\rightarrow$ `0..*` se traduit par une **clé étrangère (`FOREIGN KEY`)** `run_id` dans la table `markers` qui pointe vers `runs(id)`.
3. L'option **`ON DELETE CASCADE`** (avec `PRAGMA foreign_keys = ON;` activé à chaque connexion SQLite) garantit que si l'utilisateur retire une *run* de la bibliothèque, ses marqueurs associés ne restent pas orphelins (sans jamais supprimer le fichier vidéo du disque dur).
4. **Aucune vidéo binaire (`BLOB`) n'est stockée dans SQLite** : seule la colonne `file_path` conserve le chemin vers le fichier original sur le disque.

### Schéma SQLite exact dérivé du diagramme de classes

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS runs (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    original_filename     TEXT NOT NULL,
    file_path             TEXT NOT NULL UNIQUE,
    virtual_alias         TEXT NOT NULL,
    run_date              TEXT NOT NULL DEFAULT '',
    category              TEXT NOT NULL DEFAULT '',
    run_time              TEXT NOT NULL DEFAULT '',
    status                TEXT NOT NULL DEFAULT 'À analyser',
    notes                 TEXT NOT NULL DEFAULT '',
    last_position_seconds REAL NOT NULL DEFAULT 0.0,
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS markers (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER NOT NULL,
    time_seconds REAL NOT NULL CHECK (time_seconds >= 0),
    marker_type  TEXT NOT NULL,
    label        TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_markers_run_time
    ON markers(run_id, time_seconds);
CREATE INDEX IF NOT EXISTS idx_markers_run_type
    ON markers(run_id, marker_type);
```

La base est ouverte en mode **WAL** (`journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`) pour améliorer la réactivité des lectures/écritures concurrentes et la robustesse en cas d'arrêt brutal.
