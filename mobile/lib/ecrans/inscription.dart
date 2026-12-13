// F6 : inscription d'un agriculteur. Le compte attend la validation d'un administrateur.
import 'package:material_ui/material_ui.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/communs.dart';

class Inscription extends StatefulWidget {
  const Inscription({super.key});

  @override
  State<Inscription> createState() => _InscriptionState();
}

class _InscriptionState extends State<Inscription> {
  final _formulaire = GlobalKey<FormState>();
  final _nom = TextEditingController();
  final _email = TextEditingController();
  final _telephone = TextEditingController();
  final _motDePasse = TextEditingController();
  String? _langue;
  bool _enCours = false;
  bool _envoye = false;
  ErreurApi? _erreur;

  @override
  void dispose() {
    for (final c in [_nom, _email, _telephone, _motDePasse]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _envoyer() async {
    if (!_formulaire.currentState!.validate()) return;
    final session = SessionScope.of(context);
    setState(() {
      _enCours = true;
      _erreur = null;
    });
    try {
      await session.api.post('/auth/register', {
        'nom': _nom.text.trim(),
        'email': _email.text.trim().isEmpty ? null : _email.text.trim(),
        'telephone': _telephone.text.trim().isEmpty ? null : _telephone.text.trim(),
        'password': _motDePasse.text,
        'langue': _langue ?? session.langue,
      });
      setState(() => _envoye = true);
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
      appBar: AppBar(title: Text(context.t('creer_compte'))),
      body: SafeArea(child: _envoye ? _confirmation(context) : _formulaireInscription(context, session)),
    );
  }

  // Après l'envoi : on explique que le compte doit être validé
  Widget _confirmation(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const Spacer(),
        Container(
          width: 72,
          height: 72,
          alignment: Alignment.center,
          decoration: const BoxDecoration(color: Couleurs.olivePale, shape: BoxShape.circle),
          child: const Icon(Icons.hourglass_top_rounded, color: Couleurs.olive, size: 36),
        ),
        const SizedBox(height: 24),
        Text(context.t('inscription_ok_titre'), textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
        const SizedBox(height: 12),
        Text(context.t('inscription_ok_texte'), textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 16, color: Couleurs.encre2, height: 1.5)),
        const Spacer(),
        FilledButton(onPressed: () => Navigator.of(context).pop(), child: Text(context.t('retour_connexion'))),
      ]),
    );
  }

  Widget _formulaireInscription(BuildContext context, Session session) {
    String? contact(String? _) =>
        _email.text.trim().isEmpty && _telephone.text.trim().isEmpty ? context.t('contact_obligatoire') : null;
    return Form(
      key: _formulaire,
      child: ListView(padding: const EdgeInsets.fromLTRB(24, 8, 24, 24), children: [
        TextFormField(
          controller: _nom,
          textCapitalization: TextCapitalization.words,
          decoration: InputDecoration(labelText: context.t('nom'), prefixIcon: const Icon(Icons.badge_outlined)),
          validator: (v) => (v == null || v.trim().length < 2) ? context.t('champ_obligatoire') : null,
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _telephone,
          keyboardType: TextInputType.phone,
          textDirection: TextDirection.ltr,
          decoration: InputDecoration(labelText: context.t('telephone'), prefixIcon: const Icon(Icons.phone_outlined),
              hintText: '+216 20 123 456'),
          validator: contact,
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _email,
          keyboardType: TextInputType.emailAddress,
          textDirection: TextDirection.ltr,
          decoration: InputDecoration(labelText: context.t('email'), prefixIcon: const Icon(Icons.alternate_email)),
          validator: contact,
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _motDePasse,
          obscureText: true,
          textDirection: TextDirection.ltr,
          decoration: InputDecoration(
            labelText: context.t('mot_de_passe'),
            prefixIcon: const Icon(Icons.lock_outline),
            helperText: context.t('regles_mdp'),
          ),
          validator: (v) {
            if (v == null || v.length < 8 || !RegExp(r'[A-Za-z]').hasMatch(v) || !RegExp(r'\d').hasMatch(v)) {
              return context.t('regles_mdp');
            }
            return null;
          },
        ),
        const SizedBox(height: 20),
        Text(context.t('langue'), style: const TextStyle(fontWeight: FontWeight.w500)),
        const SizedBox(height: 8),
        ChoixLangue(valeur: _langue ?? session.langue, changer: (l) => setState(() => _langue = l)),
        if (_erreur != null) ...[const SizedBox(height: 16), BandeauErreur(_erreur!.message, technique: _erreur!.technique)],
        const SizedBox(height: 28),
        BoutonPrincipal(texte: context.t('creer_compte'), chargement: _enCours, onPressed: _envoyer),
      ]),
    );
  }
}
