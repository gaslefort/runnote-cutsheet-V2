# Documentation des Tests — RunNote & CutSheet (V2)

Ce document présente la stratégie de test (unitaires et fonctionnels) mise en place pour valider l'application **RunNote & CutSheet (V2)** basée sur **Python 3 + PySide6 + SQLite 3**.

---

## 1. Comment exécuter la suite de tests automatisés

Depuis la racine du projet dans PowerShell :

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Aucun outil externe payant ou serveur n'est requis : la suite utilise `unittest` (inclus en standard dans Python) et crée ses bases SQLite et vidéos synthétiques temporaires dans un dossier isolé (`tempfile.TemporaryDirectory`) afin de **ne jamais modifier** la vraie base `data/runnote.db` ni tes vidéos personnelles.

---

## 2. Catalogue des tests automatisés (`tests/`)

### A. `tests/test_models.py` — Modèles métier et timecodes
| Test | Ce qui est vérifié | Résultat attendu |
| :--- | :--- | :--- |
| `test_format_seconds_basic_and_hours` | Formatage `0`, valeurs négatives, minutes et heures (`01:01:01`) | Chaînes `MM:SS` ou `HH:MM:SS` conformes |
| `test_format_seconds_precise` | Conservation des dixièmes (`02:15.4`) et arrondi (`59.99` $\rightarrow$ `01:00`) | Formatage propre sans dépassement |
| `test_parse_timecode_valid_formats` | Saisie `0`, `42,5`, `02:15`, `01:02:15.5` | Conversion exacte en secondes |
| `test_parse_timecode_rejects_invalid_values` | Saisies invalides (`-5`, `nan`, `inf`, `02:60`, texte) | Exception `ValueError` levée |
| `test_display_title_uses_alias_or_fallback` | Affichage de l'alias virtuel ou repli sur le nom réel | Alias prioritaire si non vide |
| `test_check_file_exists_without_modifying_file` | Détection de présence/absence sur disque | Octets du fichier original inchangés |
| `test_marker_formatted_timecode` | Méthode `formatted_timecode()` d'un marqueur | `02:05` pour `125.0 s` |
| `test_format_iso_datetime_for_display` | Formatage d'horodatages ISO (vide, invalide, UTC → heure locale) | Chaîne lisible `YYYY-MM-DD HH:MM` ou valeur de repli |

### B. `tests/test_database_and_services.py` — SQLite, services et gestion d'erreurs
| Test | Ce qui est vérifié | Résultat attendu |
| :--- | :--- | :--- |
| `test_import_virtual_rename_never_modifies_disk_file` | Import, alias virtuel, refus alias vide, refus doublon et fichier absent | Disque intact ; erreurs propres levées |
| `test_detect_missing_file_and_relocate_preserves_markers_and_notes` | Fichier déplacé/renommé sur disque puis relocalisé | `is_available` bascule `False` $\rightarrow$ `True` ; alias, fiche et marqueurs conservés |
| `test_remove_from_library_keeps_disk_file_and_cascades_markers` | Suppression de la bibliothèque (`ON DELETE CASCADE`) | Entrée et marqueurs supprimés en BDD ; fichier vidéo intact sur disque |
| `test_legacy_database_migration_preserves_existing_runs` | Migration automatique d'une ancienne base sans `last_position_seconds` / `run_time` | Anciennes runs conservées avec valeurs par défaut |
| `test_playback_position_save_and_clamp` | Sauvegarde de la reprise de lecture (bornage $\ge 0$, rejet `NaN`) | Valeur persistée en SQLite |
| `test_marker_count_filter_and_sqlite_optimizations` | Comptage des marqueurs, filtre SQL par type, mode WAL et index `(run_id, time_seconds)` / `(run_id, marker_type)` | Comptes exacts, filtres corrects, index présents, journal en mode WAL |
| `test_markers_crud_sorting_filter_and_validation` | Ajout, tri chronologique, filtre par type, édition, suppression, validations | Tri exact ; rejet temps négatif / `NaN` / infini / label vide / type invalide |
| `test_exports_and_backup_restore` | Export JSON/Markdown (échappement `\|`), sauvegarde BDD, rejet fichier corrompu/étranger, restauration complète | Fichiers lisibles ; restauration restaure run + marqueurs ; mauvais fichiers rejetés |

### C. `tests/test_ui_functional.py` — Scénarios fonctionnels de l'interface PySide6
| Test | Scénario simulé | Résultat attendu |
| :--- | :--- | :--- |
| `test_empty_state_and_live_status_counts` | Bibliothèque vide puis import d'une run + ajout de marqueurs | État vide affiché, compteur de runs et barre d'état mis à jour en temps réel |
| `test_volume_percentage_and_arrow_step_when_focused` | Focus sur le slider audio + touches `←` et `→` | Variation de `1 %` (`80 %` $\rightarrow$ `79 %` $\rightarrow$ `80 %`) |
| `test_resume_playback_and_marker_click_seek` | Bascule entre 2 vidéos (`1.5 s` et `3.0 s`) + clic sur marqueur (`3.6 s`) | Reprise conservée par vidéo et saut au marqueur fonctionnel |
| `test_summary_panel_saves_notes_and_invalid_media_emits_error` | Chargement d'un `.mkv` corrompu + édition/sauvegarde de la fiche | Signal `playback_error` émis sans plantage ; fiche sauvegardée |
| `test_double_click_rename_triggers_dialog` | Double-clic sur une run dans la bibliothèque | Boîte de dialogue de renommage ouverte, alias persisté, fichier disque intact |
| `test_fullscreen_toggle_and_youtube_overlay_controls` | Bascule plein écran et contrôles superposés dans le cadre vidéo | Contrôles dans le cadre vidéo, bascule plein écran puis retour propre à la fenêtre |

---

## 3. Scénarios de tests manuels sur vidéos réelles (à valider sur poste local)

| Scénario | Action utilisateur | Vérification attendue |
| :--- | :--- | :--- |
| **M1 — Formats vidéo locaux** | Importer et lire `.mp4`, `.mkv`, `.mov` | Image et son lus (ou message d'erreur clair si codec non supporté) ; fichiers originaux intacts |
| **M2 — Touche Espace & Pause** | Appuyer sur `Espace` pendant lecture et saisie texte | `Espace` bascule Lire/Pause hors champs texte ; la frame reste affichée en pause |
| **M3 — Reprise après fermeture** | Lire jusqu'à `01:30`, fermer l'application, relancer | La vidéo s'ouvre directement à `01:30` avec l'image correspondante |
| **M4 — Relocalisation réelle** | Déplacer une vidéo de test dans Windows, cliquer *Vérifier fichiers*, puis *Relocaliser* | Passage en `[Introuvable]` puis retour en `[OK]` avec conservation des marqueurs |
