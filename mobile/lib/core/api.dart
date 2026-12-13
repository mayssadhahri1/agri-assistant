// Appels au backend FastAPI : jeton JWT, JSON, messages d'erreur lisibles.
import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'hors_ligne.dart';

class ErreurApi implements Exception {
  final int statut; // 0 = serveur injoignable
  final String message; // texte du backend, ou clé de traduction (ex. « reseau_ko »)
  final String? technique; // détail pour comprendre un problème de réseau (adresse, cause)
  ErreurApi(this.statut, this.message, {this.technique});
  @override
  String toString() => message;
}

class Api {
  String serveur; // ex. http://192.168.1.20:8000
  String? jeton;
  /// Appelée quand le jeton n'est plus valable (401) : retour à l'écran de connexion
  void Function()? surDeconnexion;
  /// Mode hors-ligne : cache des lectures et file d'attente des questions
  HorsLigne? horsLigne;

  Api(this.serveur);

  Uri _url(String chemin) => Uri.parse('${serveur.replaceAll(RegExp(r'/+$'), '')}$chemin');

  Map<String, String> _entetes({bool json = true}) => {
        if (json) 'Content-Type': 'application/json',
        'Accept': 'application/json',
        if (jeton != null) 'Authorization': 'Bearer $jeton',
      };

  /// Lecture : la réponse est gardée sur le téléphone ; sans réseau, on rend la dernière réponse gardée.
  Future<dynamic> get(String chemin) async {
    try {
      final corps = await _envoyer(() => http.get(_url(chemin), headers: _entetes()));
      await horsLigne?.garder(chemin, corps);
      return corps;
    } on ErreurApi catch (e) {
      if (e.statut != 0) rethrow;
      final garde = await horsLigne?.relire(chemin);
      if (garde == null) rethrow;
      return garde;
    }
  }

  Future<dynamic> post(String chemin, [Object? corps]) =>
      _envoyer(() => http.post(_url(chemin), headers: _entetes(), body: corps == null ? null : jsonEncode(corps)));

  Future<dynamic> patch(String chemin, Object corps) =>
      _envoyer(() => http.patch(_url(chemin), headers: _entetes(), body: jsonEncode(corps)));

  Future<dynamic> delete(String chemin) => _envoyer(() => http.delete(_url(chemin), headers: _entetes()));

  Future<dynamic> _envoyer(Future<http.Response> Function() requete,
      {Duration attente = const Duration(seconds: 30)}) async {
    final http.Response r;
    try {
      r = await requete().timeout(attente);
    } on TimeoutException {
      horsLigne?.signaler(enLigne: false);
      throw ErreurApi(0, 'reseau_ko', technique: '$serveur : pas de réponse en ${attente.inSeconds} s');
    } on Exception catch (e) {
      // SocketException, ClientException, adresse mal écrite... : on garde la cause exacte
      horsLigne?.signaler(enLigne: false);
      throw ErreurApi(0, 'reseau_ko', technique: '$serveur : $e');
    }
    horsLigne?.signaler(enLigne: true);
    if (r.statusCode == 401 && jeton != null) surDeconnexion?.call();
    if (r.statusCode == 204 || r.bodyBytes.isEmpty) return null;
    final corps = jsonDecode(utf8.decode(r.bodyBytes));
    if (r.statusCode >= 400) throw ErreurApi(r.statusCode, _message(corps, r.statusCode));
    return corps;
  }

  /// Texte d'une erreur FastAPI : « detail » texte ou liste d'erreurs de validation.
  static String _message(dynamic corps, int statut) {
    final detail = corps is Map ? corps['detail'] : null;
    if (detail is String) return detail;
    if (detail is List && detail.isNotEmpty) {
      return detail
          .map((d) => (d is Map ? '${d['msg'] ?? ''}' : '$d').replaceFirst('Value error, ', ''))
          .where((m) => m.isNotEmpty)
          .join('\n');
    }
    return 'Erreur $statut';
  }

  /// Envoi d'un formulaire avec fichiers (photos, enregistrement vocal).
  Future<dynamic> envoyerFichiers(String chemin, Map<String, String> champs, Map<String, List<String>> fichiers,
      {Duration attente = const Duration(minutes: 6)}) async {
    final requete = await _requeteMultipart(chemin, champs, fichiers);
    return _envoyer(() async => http.Response.fromStream(await requete.send()), attente: attente);
  }

  /// Question avec réponse en direct (Server-Sent Events) : chaque étape de l'agent arrive dès qu'elle est finie.
  Stream<Map<String, dynamic>> flux(String chemin, Map<String, String> champs, Map<String, List<String>> fichiers) async* {
    final requete = await _requeteMultipart(chemin, champs, fichiers);
    final http.StreamedResponse r;
    try {
      r = await requete.send().timeout(const Duration(seconds: 30));
    } on Exception catch (e) {
      horsLigne?.signaler(enLigne: false);
      throw ErreurApi(0, 'reseau_ko', technique: '$serveur : $e');
    }
    horsLigne?.signaler(enLigne: true);
    if (r.statusCode >= 400) {
      final corps = await r.stream.bytesToString();
      if (r.statusCode == 401) surDeconnexion?.call();
      throw ErreurApi(r.statusCode, _message(_jsonOuNull(corps), r.statusCode));
    }
    // Chaque évènement : une ligne « data: {...} » suivie d'une ligne vide
    await for (final ligne in r.stream.transform(utf8.decoder).transform(const LineSplitter())) {
      if (ligne.startsWith('data:')) {
        yield jsonDecode(ligne.substring(5).trim()) as Map<String, dynamic>;
      }
    }
  }

  /// Télécharge un fichier protégé (ex. lecture vocale mp3 d'une réponse).
  Future<List<int>> octets(String chemin) async {
    final http.Response r;
    try {
      r = await http.get(_url(chemin), headers: _entetes(json: false)).timeout(const Duration(minutes: 2));
    } on Exception catch (e) {
      throw ErreurApi(0, 'reseau_ko', technique: '$serveur : $e');
    }
    if (r.statusCode >= 400) throw ErreurApi(r.statusCode, _message(_jsonOuNull(utf8.decode(r.bodyBytes)), r.statusCode));
    return r.bodyBytes;
  }

  /// Adresse complète d'une photo (/uploads/... est public).
  String urlFichier(String chemin) => _url(chemin).toString();

  Future<http.MultipartRequest> _requeteMultipart(
      String chemin, Map<String, String> champs, Map<String, List<String>> fichiers) async {
    final requete = http.MultipartRequest('POST', _url(chemin))
      ..headers.addAll(_entetes(json: false))
      ..fields.addAll(champs);
    for (final entree in fichiers.entries) {
      for (final cheminFichier in entree.value) {
        requete.files.add(await http.MultipartFile.fromPath(entree.key, cheminFichier));
      }
    }
    return requete;
  }

  static dynamic _jsonOuNull(String texte) {
    try {
      return jsonDecode(texte);
    } catch (_) {
      return null;
    }
  }

  /// Vérifie que le serveur répond (page /health du backend).
  /// Renvoie null si tout va bien, sinon la cause du problème.
  Future<String?> verifier() async {
    try {
      final r = await http.get(_url('/health')).timeout(const Duration(seconds: 8));
      return r.statusCode == 200 ? null : 'HTTP ${r.statusCode}';
    } on TimeoutException {
      return 'pas de réponse en 8 s';
    } catch (e) {
      return '$e';
    }
  }
}
