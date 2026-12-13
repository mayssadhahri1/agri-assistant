// Mode hors-ligne partiel (besoin non fonctionnel « Disponibilité » du cahier des charges) :
// 1. les réponses du serveur sont gardées sur le téléphone pour être consultées sans réseau ;
// 2. les questions posées sans réseau attendent dans une file et partent au retour du réseau.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';

import 'api.dart';

/// Une question qui attend le réseau.
class QuestionEnAttente {
  final String id; // identifiant local
  int? conversationId; // null = nouvelle conversation à créer
  final int? parcelleId;
  final String texte; // vide pour une question vocale
  final String? audio; // chemin de l'enregistrement (question vocale)
  final List<String> photos; // chemins des photos copiées sur le téléphone
  final DateTime date;

  QuestionEnAttente({
    required this.id,
    required this.conversationId,
    required this.parcelleId,
    required this.texte,
    required this.audio,
    required this.photos,
    required this.date,
  });

  Map<String, dynamic> versJson() => {
        'id': id, 'conversation_id': conversationId, 'parcelle_id': parcelleId, 'texte': texte,
        'audio': audio, 'photos': photos, 'date': date.toIso8601String(),
      };

  QuestionEnAttente.depuisJson(Map<String, dynamic> j)
      : id = j['id'],
        conversationId = j['conversation_id'],
        parcelleId = j['parcelle_id'],
        texte = j['texte'] ?? '',
        audio = j['audio'],
        photos = [for (final p in j['photos'] ?? []) '$p'],
        date = DateTime.parse(j['date']);
}

class HorsLigne extends ChangeNotifier {
  final Directory dossier; // dossier de l'application sur le téléphone
  Api? api;
  bool horsLigne = false;
  List<QuestionEnAttente> file = [];
  bool _envoiEnCours = false;
  QuestionEnAttente? dernierEnvoi; // la dernière question partie (pour retrouver sa conversation)
  Timer? _minuteur;

  HorsLigne(this.dossier);

  File get _fichierFile => File('${dossier.path}/file_attente.json');
  Directory get _cache => Directory('${dossier.path}/cache');
  Directory get _pieces => Directory('${dossier.path}/pieces');

  Future<void> charger() async {
    await _cache.create(recursive: true);
    await _pieces.create(recursive: true);
    if (await _fichierFile.exists()) {
      try {
        file = [for (final q in jsonDecode(await _fichierFile.readAsString())) QuestionEnAttente.depuisJson(q)];
      } catch (_) {
        file = [];
      }
    }
    // Toutes les 20 s : si des questions attendent, on regarde si le réseau est revenu
    _minuteur = Timer.periodic(const Duration(seconds: 20), (_) => _verifierReseau());
  }

  @override
  void dispose() {
    _minuteur?.cancel();
    super.dispose();
  }

  // ------------------------------------------------------------------ cache des lectures
  String _nom(String chemin) => '${base64Url.encode(utf8.encode(chemin)).replaceAll('=', '')}.json';

  Future<void> garder(String chemin, dynamic corps) async {
    try {
      await File('${_cache.path}/${_nom(chemin)}').writeAsString(jsonEncode(corps));
    } catch (_) {
      // le cache n'est qu'un plus : une erreur d'écriture ne bloque pas l'application
    }
  }

  Future<dynamic> relire(String chemin) async {
    final f = File('${_cache.path}/${_nom(chemin)}');
    if (!await f.exists()) return null;
    try {
      return jsonDecode(await f.readAsString());
    } catch (_) {
      return null;
    }
  }

  /// Appelé par l'API : le serveur a répondu (en ligne) ou pas (hors ligne).
  void signaler({required bool enLigne}) {
    if (horsLigne == !enLigne) return;
    horsLigne = !enLigne;
    notifyListeners();
    if (enLigne) envoyerTout();
  }

  /// À la déconnexion : on efface les données gardées et les questions en attente (vie privée).
  Future<void> vider() async {
    file = [];
    for (final d in [_cache, _pieces]) {
      if (await d.exists()) await d.delete(recursive: true);
      await d.create(recursive: true);
    }
    if (await _fichierFile.exists()) await _fichierFile.delete();
    notifyListeners();
  }

  // ------------------------------------------------------------------ file d'attente des questions
  Future<QuestionEnAttente> ajouter({
    required int? conversationId,
    required int? parcelleId,
    required String texte,
    String? audio,
    List<String> photos = const [],
  }) async {
    final id = DateTime.now().microsecondsSinceEpoch.toString();
    // Copie des photos et de l'audio : les fichiers temporaires peuvent être effacés par Android
    Future<String> copier(String chemin) async {
      final nom = '${id}_${chemin.split(RegExp(r'[\\/]')).last}';
      return (await File(chemin).copy('${_pieces.path}/$nom')).path;
    }

    final q = QuestionEnAttente(
      id: id,
      conversationId: conversationId,
      parcelleId: parcelleId,
      texte: texte,
      audio: audio == null ? null : await copier(audio),
      photos: [for (final p in photos) await copier(p)],
      date: DateTime.now(),
    );
    file.add(q);
    await _sauver();
    notifyListeners();
    return q;
  }

  List<QuestionEnAttente> pour({required int? conversationId, required int? parcelleId}) => file
      .where((q) => conversationId != null ? q.conversationId == conversationId : (q.conversationId == null && q.parcelleId == parcelleId))
      .toList();

  Future<void> _sauver() async => _fichierFile.writeAsString(jsonEncode([for (final q in file) q.versJson()]));

  Future<void> _verifierReseau() async {
    if (api == null || (file.isEmpty && !horsLigne)) return;
    final probleme = await api!.verifier();
    signaler(enLigne: probleme == null);
  }

  /// Envoie les questions en attente, dans l'ordre. S'arrête au premier problème de réseau.
  Future<void> envoyerTout() async {
    if (_envoiEnCours || api == null || file.isEmpty) return;
    _envoiEnCours = true;
    try {
      while (file.isNotEmpty) {
        final q = file.first;
        try {
          if (q.conversationId == null) {
            final c = await api!.post('/conversations', {'parcelle_id': q.parcelleId});
            // les autres questions de la même nouvelle conversation suivent
            for (final autre in file.where((x) => x.conversationId == null && x.parcelleId == q.parcelleId)) {
              autre.conversationId = c['id'] as int;
            }
          }
          if (q.audio != null) {
            await api!.envoyerFichiers('/conversations/${q.conversationId}/messages/vocal', {},
                {'audio': [q.audio!], 'photos': q.photos});
          } else {
            await api!.envoyerFichiers('/conversations/${q.conversationId}/messages', {'question': q.texte},
                {'photos': q.photos});
          }
        } on ErreurApi catch (e) {
          if (e.statut == 0) break; // toujours pas de réseau : on réessaiera plus tard
          // erreur définitive (question refusée par le serveur) : on ne la renvoie pas en boucle
        }
        dernierEnvoi = q;
        file.removeAt(0);
        for (final chemin in [...q.photos, ?q.audio]) {
          try {
            await File(chemin).delete();
          } catch (_) {}
        }
        await _sauver();
        notifyListeners();
      }
    } finally {
      _envoiEnCours = false;
    }
  }
}
