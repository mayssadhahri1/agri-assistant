// Données reçues du backend : parcelles, traitements, météo (F3, F5).
import 'package:material_ui/material_ui.dart';

const cultures = ['olivier', 'tomate', 'ble', 'agrumes', 'palmier_dattier', 'autre'];

/// Couleur et icône de chaque culture (pour reconnaître une parcelle d'un coup d'œil).
const Map<String, (Color, IconData)> apparenceCulture = {
  'olivier': (Color(0xFF4E6B2F), Icons.eco),
  'tomate': (Color(0xFFC0392B), Icons.local_florist),
  'ble': (Color(0xFFB8860B), Icons.grass),
  'agrumes': (Color(0xFFE67E22), Icons.brightness_7),
  'palmier_dattier': (Color(0xFF8D6E63), Icons.park),
  'autre': (Color(0xFF607D8B), Icons.spa),
};

const typesTraitement = ['engrais', 'fongicide', 'insecticide', 'herbicide', 'irrigation', 'taille', 'recolte', 'autre'];

const Map<String, IconData> iconeTraitement = {
  'engrais': Icons.science_outlined,
  'fongicide': Icons.coronavirus_outlined,
  'insecticide': Icons.bug_report_outlined,
  'herbicide': Icons.grass_outlined,
  'irrigation': Icons.water_drop_outlined,
  'taille': Icons.content_cut,
  'recolte': Icons.shopping_basket_outlined,
  'autre': Icons.more_horiz,
};

double? _nombre(dynamic v) => v == null ? null : (v as num).toDouble();

class Parcelle {
  final int id;
  final String nom;
  final String culture;
  final double? surfaceHa;
  final double? latitude;
  final double? longitude;
  final DateTime? datePlantation;

  Parcelle.depuisJson(Map<String, dynamic> j)
      : id = j['id'],
        nom = j['nom'],
        culture = j['culture'],
        surfaceHa = _nombre(j['surface_ha']),
        latitude = _nombre(j['latitude']),
        longitude = _nombre(j['longitude']),
        datePlantation = j['date_plantation'] == null ? null : DateTime.parse(j['date_plantation']);

  bool get localisee => latitude != null && longitude != null;
}

class Traitement {
  final int id;
  final DateTime date;
  final String type;
  final String? produit;
  final String? quantite;
  final String? notes;

  Traitement.depuisJson(Map<String, dynamic> j)
      : id = j['id'],
        date = DateTime.parse(j['date']),
        type = j['type'],
        produit = j['produit'],
        quantite = j['quantite'],
        notes = j['notes'];
}

class JourMeteo {
  final DateTime date;
  final double? tMin;
  final double? tMax;
  final double? pluieMm;
  final int? probaPluie;

  JourMeteo.depuisJson(Map<String, dynamic> j)
      : date = DateTime.parse(j['date']),
        tMin = _nombre(j['t_min']),
        tMax = _nombre(j['t_max']),
        pluieMm = _nombre(j['pluie_mm']),
        probaPluie = j['proba_pluie'];
}

class Meteo {
  final String resume;
  final double? temperature;
  final int? humidite;
  final double? vent;
  final List<JourMeteo> jours;
  final List<String> conseils;
  final List<({String maladie, String niveau, String raison})> risques;

  Meteo.depuisJson(Map<String, dynamic> j)
      : resume = j['resume'] ?? '',
        temperature = _nombre(j['temperature']),
        humidite = j['humidite'],
        vent = _nombre(j['vent']),
        jours = [for (final x in j['jours'] ?? []) JourMeteo.depuisJson(x)],
        conseils = [for (final x in j['conseils'] ?? []) '$x'],
        risques = [
          for (final x in j['risques'] ?? []) (maladie: '${x['maladie']}', niveau: '${x['niveau']}', raison: '${x['raison']}')
        ];
}

/// Date courte : 13/12/2026
String dateCourte(DateTime d) =>
    '${d.day.toString().padLeft(2, '0')}/${d.month.toString().padLeft(2, '0')}/${d.year}';

/// Date pour le backend : 2026-12-13
String dateIso(DateTime d) =>
    '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';


// ---------------------------------------------------------------- assistant (F1 à F4, F7)
class Source {
  final String? document;
  final int? page;
  final String? extrait;
  Source.depuisJson(Map<String, dynamic> j)
      : document = j['source'],
        page = j['page'],
        extrait = j['extrait'];
}

class Outil {
  final String outil; // historique, meteo, maladie, rag, vlm
  final bool succes;
  final String? resultat;
  final int? dureeMs;
  Outil.depuisJson(Map<String, dynamic> j)
      : outil = j['outil'],
        succes = j['succes'] ?? true,
        resultat = j['resultat'],
        dureeMs = j['duree_ms'];
}

class Message {
  final int id;
  final int conversationId;
  final String role; // user ou assistant
  final String contenu;
  final String? langue;
  final String? diagnostic;
  final double? confiance;
  final DateTime date;
  final List<String> photos; // adresses /uploads/...
  bool? avisUtile;
  final String? statutExpert; // en_attente, valide, corrige, rejete
  final String? correction;
  final String? expertNom;
  final List<Source> sources;
  final List<Outil> outils;

  bool get estReponse => role == 'assistant';

  Message.depuisJson(Map<String, dynamic> j)
      : id = j['id'],
        conversationId = j['conversation_id'],
        role = j['role'],
        contenu = j['contenu'] ?? '',
        langue = j['langue'],
        diagnostic = j['diagnostic'],
        confiance = _nombre(j['confiance']),
        date = DateTime.parse(j['created_at']),
        photos = [for (final p in j['photos'] ?? []) '${p['url']}'],
        avisUtile = j['avis_utile'],
        statutExpert = j['verification']?['statut'],
        correction = j['verification']?['correction'],
        expertNom = j['verification']?['expert_nom'],
        sources = [for (final x in j['sources'] ?? []) Source.depuisJson(x)],
        outils = [for (final x in j['outils'] ?? []) Outil.depuisJson(x)];
}

class Conversation {
  final int id;
  final int? parcelleId;
  final String? titre;
  final DateTime date;
  final int nbMessages;
  Conversation.depuisJson(Map<String, dynamic> j)
      : id = j['id'],
        parcelleId = j['parcelle_id'],
        titre = j['titre'],
        date = DateTime.parse(j['created_at']),
        nbMessages = j['nb_messages'] ?? 0;
}

/// Réponse du backend à une question (POST /messages, /vocal ou évènement « fin » du flux).
class ResultatQuestion {
  final Message question;
  final Message? reponse;
  final String? erreurAssistant;
  final String? transcription;
  final List<String> photosAReprendre; // « fichier : problème »
  ResultatQuestion.depuisJson(Map<String, dynamic> j)
      : question = Message.depuisJson(j['message']),
        reponse = j['reponse'] == null ? null : Message.depuisJson(j['reponse']),
        erreurAssistant = j['assistant_erreur'],
        transcription = j['transcription'],
        photosAReprendre = [for (final p in j['photos_a_reprendre'] ?? []) '${p['probleme'] ?? p['fichier']}'];
}
