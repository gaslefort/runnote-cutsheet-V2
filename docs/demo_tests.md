# Démonstration vidéo — Tests et scénarios à réaliser

**Projet :** RunNote & CutSheet V2
**Étudiant :** Ghassen Chraiet — L2CS01
**Encadrante :** Dr. Zakia ZOUAGHIA
**Durée conseillée de la vidéo :** 6 à 8 minutes

Ce document liste, dans l'ordre, les manipulations à filmer pour la démonstration
de l'application. Chaque scénario précise l'action, le résultat attendu et le point
du cahier des charges qu'il illustre.

---

## 0. Préparation avant d'enregistrer

- [ ] Créer un dossier `demo/` contenant au moins deux vidéos locales (`.mp4`, `.mkv` ou `.mov`).
- [ ] Préparer un fichier corrompu (ex. `video_corrompue.mkv` renommé depuis un fichier texte).
- [ ] Fermer les autres applications et masquer les informations personnelles du bureau.
- [ ] Lancer l'application avec `python main.py` et vérifier que la base `data/runnote.db` s'ouvre.
- [ ] Vérifier que le son du micro est correct et que la police de l'interface est lisible.
- [ ] Optionnel : noter la taille et le hash SHA-256 d'une vidéo pour prouver qu'elle reste intacte.

---

## 1. Lancement et présentation de l'interface (≈ 30 s)

**Actions :**
1. Lancer `python main.py`.
2. Montrer les trois zones : bibliothèque (gauche), lecteur vidéo (centre), onglets
   « Marqueurs » et « Fiche & Export » (droite).

**Résultat attendu :** la fenêtre s'ouvre, la bibliothèque se charge depuis SQLite,
la barre d'état affiche le nombre de vidéos et de marqueurs.

**À dire :** application 100 % locale, aucune donnée envoyée sur Internet.

---

## 2. Import d'une vidéo et alias virtuel (≈ 45 s)

**Actions :**
1. Cliquer sur **« ＋ Importer une vidéo »**.
2. Sélectionner une vidéo locale (ex. `2026-11-28_19-27-58.mkv`).
3. Saisir l'alias virtuel `PB 12` et valider.
4. Montrer le panneau « Fichier d'origine sur disque » et le chemin complet.
5. Double-cliquer sur la run (ou cliquer sur **« Renommer »**) pour ouvrir la boîte de dialogue et changer l'alias.

**Résultat attendu :**
- La run apparaît avec l'alias `PB 12` et l'indicateur `[OK]`.
- Le nom réel et le chemin d'origine restent affichés.
- Le fichier sur le disque n'est **jamais** renommé ni modifié.

**Point du cahier des charges :** OS2 — renommage virtuel, persistance SQLite.

---

## 3. Lecture vidéo, timeline et volume (≈ 45 s)

**Actions :**
1. Lancer la lecture avec le bouton **▶ Lire** puis appuyer sur **Espace** pour mettre en pause.
2. Déplacer la timeline à un autre instant.
3. Cliquer sur **−5 s** puis **+5 s**.
4. Modifier le volume avec le slider et montrer le pourcentage.
5. Changer la vitesse de lecture (0,5×, 1×, 1,5×, 2×).

**Résultat attendu :** lecture fluide, pause avec image figée, timecode courant/durée
affiché au format `MM:SS` ou `HH:MM:SS`, volume et vitesse appliqués immédiatement.

**Point du cahier des charges :** lecture vidéo intégrée + améliorations Priorité 2.

---

## 4. Reprise automatique de lecture (≈ 30 s)

**Actions :**
1. Lire la vidéo jusqu'à environ `01:00`.
2. Mettre en pause, puis sélectionner une autre vidéo dans la bibliothèque.
3. Revenir à la première vidéo.

**Résultat attendu :** la lecture reprend à la dernière position mémorisée
(indiquée dans la bibliothèque et dans « Dernière position mémorisée »).

**Point du cahier des charges :** persistance de `last_position_seconds` dans SQLite.

---

## 5. Marqueurs temporels — CRUD, filtre et saut au clic (≈ 1 min 30)

**Actions :**
1. Se placer à un instant précis et cliquer sur **« ＋ Marqueur à l'instant courant »**
   (ou appuyer sur la touche **M**).
2. Créer un marqueur de type `Split`, titre `Boss phase 2`, avec une description.
3. Créer un deuxième marqueur de type `Clip` à un autre instant.
4. Cliquer sur un marqueur dans la liste : la vidéo saute à son timecode.
5. Modifier un marqueur (titre, type, description) puis le supprimer après confirmation.
6. Utiliser le filtre par type (`Tous`, `Split`, `Reset`, `Clip`, `Effet`, `Autre`).

**Résultat attendu :**
- Les marqueurs sont triés chronologiquement et colorés par type.
- Le clic sur un marqueur positionne la vidéo exactement à son instant.
- Les erreurs sont refusées proprement : timecode invalide, titre vide, type inconnu.

**Point du cahier des charges :** OS4 — CRUD des marqueurs, seek, filtrage.

---

## 6. Fiche de synthèse d'une run (≈ 45 s)

**Actions :**
1. Ouvrir l'onglet **« Fiche & Export »**.
2. Renseigner : date, catégorie (`Any%`), temps (`19:13.40`), statut (`PB`) et notes d'analyse.
3. Cliquer sur **« 💾 Enregistrer la fiche »**.
4. Changer de run puis revenir : vérifier que les données sont conservées.

**Résultat attendu :** la fiche est persistée dans SQLite et rechargée automatiquement.

**Point du cahier des charges :** OS5 — fiche de synthèse par run.

---

## 7. Export JSON et Markdown (≈ 45 s)

**Actions :**
1. Cliquer sur **« { } JSON... »**, choisir un emplacement et enregistrer.
2. Ouvrir le fichier JSON généré et montrer sa structure (run + marqueurs).
3. Cliquer sur **« 📝 Markdown... »**, enregistrer puis ouvrir le fichier `.md`.
4. Montrer le tableau des marqueurs et l'échappement des caractères spéciaux.

**Résultat attendu :** deux fichiers UTF-8 lisibles, contenant la fiche et tous les marqueurs.

**Point du cahier des charges :** OS5 — export JSON / Markdown.

---

## 8. Sauvegarde et restauration SQLite (≈ 45 s)

**Actions :**
1. Cliquer sur **« ⬇ Sauvegarder... »** et enregistrer `runnote_backup.db`.
2. Supprimer une run de la bibliothèque (montrer que le fichier vidéo reste sur le disque).
3. Cliquer sur **« ⬆ Restaurer... »**, sélectionner la sauvegarde et confirmer.
4. Vérifier que la run supprimée et ses marqueurs réapparaissent.

**Résultat attendu :** la sauvegarde et la restauration préservent runs, fiches et marqueurs ;
un fichier SQLite invalide ou corrompu est refusé avec un message clair.

**Point du cahier des charges :** OS5 — backup / restauration avec validation d'intégrité.

---

## 9. Relocalisation d'une vidéo déplacée (≈ 45 s)

**Actions :**
1. Fermer l'application (ou cliquer sur **« 🔄 Vérifier »**).
2. Déplacer la vidéo dans un autre dossier avec l'explorateur Windows.
3. Revenir dans l'application : la run passe en `[Introuvable]` avec une bannière rouge.
4. Cliquer sur **« 📁 Relocaliser »** et sélectionner le nouvel emplacement.
5. Vérifier que l'alias, la fiche et tous les marqueurs sont conservés.

**Résultat attendu :** détection sans plantage, conservation intégrale des métadonnées.

**Point du cahier des charges :** OS3 — résilience face aux fichiers déplacés.

---

## 10. Gestion des erreurs multimédia (≈ 30 s)

**Actions :**
1. Importer le fichier corrompu `video_corrompue.mkv`.
2. Lancer sa lecture.

**Résultat attendu :** un message explicite « Impossible de décoder ce fichier vidéo »
s'affiche, sans fermeture ni plantage de l'application.

**Point du cahier des charges :** besoin non fonctionnel de fiabilité et de gestion d'erreurs.

---

## 11. Preuve de non-modification du fichier source (≈ 30 s)

**Actions :**
1. Avant l'import, calculer le hash SHA-256 de la vidéo :
   ```powershell
   Get-FileHash "chemin\vers\video.mp4" -Algorithm SHA256
   ```
2. Importer, renommer virtuellement, annoter et lire la vidéo.
3. Recalculer le hash après toutes les opérations.

**Résultat attendu :** hash identique avant/après → le fichier disque est intact.

**Point du cahier des charges :** exigence de fiabilité et d'intégrité (lecture seule).

---

## 12. Tests automatisés (≈ 45 s)

**Actions :**
1. Ouvrir un terminal dans le dossier du projet.
2. Exécuter :
   ```powershell
   .\.venv\Scripts\python.exe -m unittest discover -s tests -v
   ```
3. Montrer le résumé final : **22 tests, OK**.

**Résultat attendu :** 8 tests de modèles, 8 tests de base/services, 6 tests UI fonctionnels.
Les avertissements FFmpeg en console sont normaux et sans impact.

**Point du cahier des charges :** étape 4 — tests unitaires, d'intégration et fonctionnels.

---

## 13. Déploiement et conclusion (≈ 30 s)

**Actions :**
1. Montrer le dépôt GitHub : https://github.com/gaslefort/runnote-cutsheet-V2.git
2. Montrer le `README.md` (installation, lancement, tests).
3. Conclure sur les perspectives : packaging `.exe`, waveform, export de clips, recherche.

**Résultat attendu :** le projet est versionné, documenté et reproductible sur un autre poste.

---

## Checklist finale avant validation

- [ ] Tous les scénarios ci-dessus ont été filmés ou montrés en direct.
- [ ] Les captures/vidéos ne contiennent aucune donnée personnelle sensible.
- [ ] La démonstration dure entre 6 et 8 minutes.
- [ ] Les 22 tests automatisés passent (`OK`).
- [ ] Le dépôt GitHub est à jour et accessible.
- [ ] Les diapositives « Démonstration », « Tests », « Déploiement » et « Perspectives »
      sont prêtes pour la soutenance.
