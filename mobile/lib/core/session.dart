// État de l'application : serveur, jeton, utilisateur connecté, langue.
// Gardé sur le téléphone (shared_preferences) pour rester connecté après fermeture.
import 'package:flutter/widgets.dart';
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'hors_ligne.dart';

class Utilisateur {
  final int id;
  final String nom;
  final String? email;
  final String? telephone;
  final String role;
  final String langue;

  Utilisateur.depuisJson(Map<String, dynamic> j)
      : id = j['id'],
        nom = j['nom'],
        email = j['email'],
        telephone = j['telephone'],
        role = j['role'],
        langue = j['langue'] ?? 'fr';
}

class Session extends ChangeNotifier {
  // Adresse du PC sur le Wi-Fi (ipconfig -> Adresse IPv4). Modifiable dans l'application (icône serveur).
  // Pour l'émulateur Android, ce serait http://10.0.2.2:8000.
  static const serveurParDefaut = 'http://192.168.100.12:8000';

  late final Api api;
  late final SharedPreferences _prefs;
  late final HorsLigne horsLigne;
  Utilisateur? utilisateur;
  String langue = 'fr';
  bool pret = false;

  bool get connecte => utilisateur != null;

  Future<void> charger() async {
    _prefs = await SharedPreferences.getInstance();
    final garde = _prefs.getString('serveur');
    api = Api(garde == null || garde.contains('10.0.2.2') ? serveurParDefaut : garde);
    api.surDeconnexion = deconnecter;
    horsLigne = HorsLigne(await getApplicationDocumentsDirectory())..api = api;
    await horsLigne.charger();
    api.horsLigne = horsLigne;
    langue = _prefs.getString('langue') ?? 'fr';
    final jeton = _prefs.getString('jeton');
    if (jeton != null) {
      api.jeton = jeton;
      try {
        utilisateur = Utilisateur.depuisJson(await api.get('/auth/me'));
      } on ErreurApi catch (e) {
        // Hors réseau : on garde le jeton, l'utilisateur se reconnecte plus tard
        if (e.statut != 0) await _oublierJeton();
      }
    }
    pret = true;
    notifyListeners();
  }

  Future<void> connecter(String identifiant, String motDePasse) async {
    final r = await api.post('/auth/login/json', {'identifiant': identifiant, 'password': motDePasse});
    final u = Utilisateur.depuisJson(r['user']);
    if (u.role != 'agriculteur') throw ErreurApi(403, 'compte_pro');
    api.jeton = r['access_token'];
    await _prefs.setString('jeton', api.jeton!);
    utilisateur = u;
    await changerLangue(u.langue, synchroniser: false);
    notifyListeners();
  }

  Future<void> deconnecter() async {
    await _oublierJeton();
    await horsLigne.vider();
    utilisateur = null;
    notifyListeners();
  }

  Future<void> _oublierJeton() async {
    api.jeton = null;
    await _prefs.remove('jeton');
  }

  /// Change la langue de l'interface (et du compte, pour les réponses de l'assistant).
  Future<void> changerLangue(String nouvelle, {bool synchroniser = true}) async {
    langue = nouvelle;
    await _prefs.setString('langue', nouvelle);
    notifyListeners();
    if (synchroniser && connecte) {
      try {
        utilisateur = Utilisateur.depuisJson(await api.patch('/auth/me', {'langue': nouvelle}));
        notifyListeners();
      } on ErreurApi {
        // pas grave : la langue de l'écran a déjà changé
      }
    }
  }

  /// F6 : modifier son nom et son téléphone (PATCH /auth/me).
  Future<void> modifierProfil({required String nom, String? telephone}) async {
    final t = telephone?.trim() ?? '';
    utilisateur = Utilisateur.depuisJson(
        await api.patch('/auth/me', {'nom': nom.trim(), 'telephone': t.isEmpty ? null : t}));
    notifyListeners();
  }

  /// F6 : changer son mot de passe (l'ancien est demandé par le serveur).
  Future<void> changerMotDePasse(String ancien, String nouveau) async {
    await api.post('/auth/me/mot-de-passe', {'ancien_mot_de_passe': ancien, 'nouveau_mot_de_passe': nouveau});
  }

  Future<void> changerServeur(String adresse) async {
    api.serveur = adresse.trim();
    await _prefs.setString('serveur', api.serveur);
    notifyListeners();
  }
}

/// Donne accès à la session partout : SessionScope.of(context)
class SessionScope extends InheritedNotifier<Session> {
  const SessionScope({super.key, required Session session, required super.child}) : super(notifier: session);

  static Session of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<SessionScope>()!.notifier!;
}
