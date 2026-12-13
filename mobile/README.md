# Application mobile — Assistant agricole

Application Flutter (Android) de l'agriculteur : il prend une photo de sa culture, pose une question
en français ou en arabe (par écrit ou à voix haute) et reçoit un conseil fiable, avec ses sources.

## Fonctionnalités (cahier des charges)

| Besoin | Dans l'application |
|---|---|
| F1 Questions sur une image | 0 à 3 photos (caméra ou galerie), diagnostic, niveau de confiance, photo floue à reprendre |
| F2 RAG | sources de chaque réponse (document, page, extrait) |
| F3 Agent | étapes de l'agent affichées en direct (historique, météo, maladie, documents, VLM) |
| F4 Voix et langues | question à voix haute (Whisper), lecture de la réponse, français / arabe de droite à gauche |
| F5 Parcelles | nom, culture, surface, position GPS du téléphone, date de plantation, météo et risques, journal des traitements, historique |
| F6 Comptes | inscription (validée par l'admin), connexion, profil, langue |
| F7 Avis | utile / pas utile avec commentaire ; réponse vérifiée ou corrigée par un expert affichée |
| Hors-ligne partiel | données déjà vues consultables sans réseau ; questions sans réseau mises en file et envoyées au retour du réseau |

## Lancer

1. Backend sur le PC : `uvicorn app.main:app --host 0.0.0.0 --port 8000` (dossier `backend`).
2. Téléphone et PC sur le même Wi-Fi. Adresse du PC : `ipconfig` → Adresse IPv4.
3. Android Studio : ouvrir le dossier `mobile`, choisir le téléphone, ▶ Run.
4. Dans l'application : icône serveur (écran de connexion) → `http://ADRESSE_DU_PC:8000` → Tester → Enregistrer.

```
flutter pub get
flutter analyze
flutter test
flutter build apk --release      # APK dans build/app/outputs/flutter-apk/
```

## Organisation du code

```
lib/
  main.dart               démarrage, langue (fr / ar, droite à gauche), thème
  core/
    api.dart              appels au backend (JWT, erreurs, envoi de fichiers, réponse en direct SSE)
    session.dart          compte connecté, langue, serveur (gardés sur le téléphone)
    hors_ligne.dart       cache des lectures et file d'attente des questions
    i18n.dart             textes en français et en arabe
    modeles.dart          parcelles, traitements, météo, messages, conversations
    theme.dart            couleurs (mêmes que le dashboard web), grands boutons
  ecrans/
    connexion.dart, inscription.dart, serveur.dart, profil.dart, accueil.dart
    assistant/            onglet Assistant, fil de la conversation, bulles des messages
    parcelles/            liste, formulaire (GPS), fiche (météo, journal, questions)
    historique.dart       toutes les conversations
  widgets/communs.dart    logo, bandeau d'erreur, boutons
```

Flutter 3.50 : les composants Material viennent du package `material_ui`
(`import 'package:material_ui/material_ui.dart'`), qui remplace `package:flutter/material.dart`.
