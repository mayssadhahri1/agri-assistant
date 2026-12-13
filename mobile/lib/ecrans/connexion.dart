// F6 : connexion de l'agriculteur (email ou téléphone + mot de passe).
import 'package:material_ui/material_ui.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/communs.dart';
import 'inscription.dart';
import 'serveur.dart';

class Connexion extends StatefulWidget {
  const Connexion({super.key});

  @override
  State<Connexion> createState() => _ConnexionState();
}

class _ConnexionState extends State<Connexion> {
  final _formulaire = GlobalKey<FormState>();
  final _identifiant = TextEditingController();
  final _motDePasse = TextEditingController();
  bool _enCours = false;
  bool _cache = true;
  ErreurApi? _erreur;

  @override
  void dispose() {
    _identifiant.dispose();
    _motDePasse.dispose();
    super.dispose();
  }

  Future<void> _envoyer() async {
    if (!_formulaire.currentState!.validate()) return;
    setState(() {
      _enCours = true;
      _erreur = null;
    });
    try {
      await SessionScope.of(context).connecter(_identifiant.text.trim(), _motDePasse.text);
    } on ErreurApi catch (e) {
      setState(() => _erreur = e);
    } finally {
      if (mounted) setState(() => _enCours = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.of(context);
    return Scaffold(
      body: SafeArea(
        child: Form(
          key: _formulaire,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(24, 12, 24, 24),
            children: [
              // Langue et adresse du serveur, en haut
              Row(children: [
                ChoixLangue(valeur: session.langue, changer: (l) => session.changerLangue(l)),
                const Spacer(),
                IconButton(
                  tooltip: context.t('serveur'),
                  icon: const Icon(Icons.dns_outlined),
                  onPressed: () => afficherReglageServeur(context),
                ),
              ]),
              const SizedBox(height: 36),
              const Logo(taille: 64),
              const SizedBox(height: 20),
              Text(context.t('app_nom'), style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w700, height: 1.2)),
              const SizedBox(height: 8),
              Text(context.t('accroche'), style: const TextStyle(fontSize: 16, color: Couleurs.encre2, height: 1.4)),
              const SizedBox(height: 36),
              TextFormField(
                controller: _identifiant,
                keyboardType: TextInputType.emailAddress,
                textDirection: TextDirection.ltr,
                autofillHints: const [AutofillHints.username],
                decoration: InputDecoration(labelText: context.t('identifiant'), prefixIcon: const Icon(Icons.person_outline)),
                validator: (v) => (v == null || v.trim().isEmpty) ? context.t('champ_obligatoire') : null,
              ),
              const SizedBox(height: 16),
              TextFormField(
                controller: _motDePasse,
                obscureText: _cache,
                textDirection: TextDirection.ltr,
                autofillHints: const [AutofillHints.password],
                onFieldSubmitted: (_) => _envoyer(),
                decoration: InputDecoration(
                  labelText: context.t('mot_de_passe'),
                  prefixIcon: const Icon(Icons.lock_outline),
                  suffixIcon: IconButton(
                    icon: Icon(_cache ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                    onPressed: () => setState(() => _cache = !_cache),
                  ),
                ),
                validator: (v) => (v == null || v.isEmpty) ? context.t('champ_obligatoire') : null,
              ),
              if (_erreur != null) ...[const SizedBox(height: 16), BandeauErreur(_erreur!.message, technique: _erreur!.technique)],
              const SizedBox(height: 24),
              BoutonPrincipal(texte: context.t('se_connecter'), chargement: _enCours, onPressed: _envoyer),
              const SizedBox(height: 28),
              Center(child: Text(context.t('pas_de_compte'), style: const TextStyle(color: Couleurs.encre2))),
              const SizedBox(height: 10),
              OutlinedButton(
                onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const Inscription())),
                child: Text(context.t('creer_compte')),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
