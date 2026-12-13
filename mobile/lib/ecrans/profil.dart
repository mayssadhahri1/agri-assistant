// F6 : profil de l'agriculteur — ses informations, mot de passe, langue de l'application, déconnexion.
import 'package:material_ui/material_ui.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/communs.dart';

class Profil extends StatelessWidget {
  const Profil({super.key});

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.of(context);
    final u = session.utilisateur!;
    return ListView(padding: const EdgeInsets.all(20), children: [
      Text(context.t('profil'), style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w700)),
      const SizedBox(height: 20),
      Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(children: [
            CircleAvatar(
              radius: 28,
              backgroundColor: Couleurs.olive,
              child: Text(u.nom.isNotEmpty ? u.nom[0].toUpperCase() : '?',
                  style: const TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w600)),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(u.nom, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
                const SizedBox(height: 2),
                Text(context.t('role_${u.role}'), style: const TextStyle(color: Couleurs.encre2)),
                if (u.email != null) Text(u.email!, textDirection: TextDirection.ltr, style: const TextStyle(color: Couleurs.encre2)),
                if (u.telephone != null)
                  Text(u.telephone!, textDirection: TextDirection.ltr, style: const TextStyle(color: Couleurs.encre2)),
              ]),
            ),
          ]),
        ),
      ),
      const SizedBox(height: 12),
      Card(
        child: Column(children: [
          ListTile(
            leading: const Icon(Icons.edit_outlined, color: Couleurs.olive),
            title: Text(context.t('modifier_profil')),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => _ouvrir(context, const _FormulaireProfil()),
          ),
          const Divider(height: 1),
          ListTile(
            leading: const Icon(Icons.lock_outline, color: Couleurs.olive),
            title: Text(context.t('changer_mdp')),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => _ouvrir(context, const _FormulaireMotDePasse()),
          ),
        ]),
      ),
      const SizedBox(height: 24),
      Text(context.t('langue_app'), style: const TextStyle(fontWeight: FontWeight.w600)),
      const SizedBox(height: 10),
      ChoixLangue(valeur: session.langue, changer: (l) => session.changerLangue(l)),
      const SizedBox(height: 32),
      OutlinedButton.icon(
        style: OutlinedButton.styleFrom(foregroundColor: Couleurs.critique),
        onPressed: () => session.deconnecter(),
        icon: const Icon(Icons.logout),
        label: Text(context.t('deconnexion')),
      ),
    ]);
  }
}

/// Ouvre un formulaire en bas de l'écran (au-dessus du clavier).
void _ouvrir(BuildContext context, Widget formulaire) {
  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: formulaire,
    ),
  );
}

/// Modifier son nom et son téléphone.
class _FormulaireProfil extends StatefulWidget {
  const _FormulaireProfil();
  @override
  State<_FormulaireProfil> createState() => _FormulaireProfilState();
}

class _FormulaireProfilState extends State<_FormulaireProfil> {
  late final TextEditingController _nom;
  late final TextEditingController _telephone;
  ErreurApi? _erreur;
  bool _envoi = false;

  bool _rempli = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_rempli) return; // une seule fois : sinon le texte tapé serait effacé
    _rempli = true;
    final u = SessionScope.of(context).utilisateur!;
    _nom = TextEditingController(text: u.nom);
    _telephone = TextEditingController(text: u.telephone ?? '');
  }

  @override
  void dispose() {
    _nom.dispose();
    _telephone.dispose();
    super.dispose();
  }

  Future<void> _enregistrer() async {
    if (_nom.text.trim().length < 2) {
      setState(() => _erreur = ErreurApi(422, 'nom_court'));
      return;
    }
    setState(() {
      _envoi = true;
      _erreur = null;
    });
    final messager = ScaffoldMessenger.of(context);
    final texte = context.t('profil_enregistre');
    try {
      await SessionScope.of(context).modifierProfil(nom: _nom.text, telephone: _telephone.text);
      if (!mounted) return;
      Navigator.pop(context);
      messager.showSnackBar(SnackBar(content: Text(texte)));
    } on ErreurApi catch (e) {
      setState(() => _erreur = e);
    } finally {
      if (mounted) setState(() => _envoi = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(context.t('modifier_profil'), style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
        const SizedBox(height: 16),
        TextField(
          controller: _nom,
          textCapitalization: TextCapitalization.words,
          decoration: InputDecoration(labelText: context.t('nom')),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _telephone,
          keyboardType: TextInputType.phone,
          textDirection: TextDirection.ltr,
          decoration: InputDecoration(labelText: context.t('telephone')),
        ),
        if (_erreur != null) ...[const SizedBox(height: 12), BandeauErreur(_erreur!.message, technique: _erreur!.technique)],
        const SizedBox(height: 20),
        BoutonPrincipal(texte: context.t('enregistrer'), chargement: _envoi, onPressed: _enregistrer),
      ]),
    );
  }
}

/// Changer son mot de passe : l'ancien, puis le nouveau deux fois.
class _FormulaireMotDePasse extends StatefulWidget {
  const _FormulaireMotDePasse();
  @override
  State<_FormulaireMotDePasse> createState() => _FormulaireMotDePasseState();
}

class _FormulaireMotDePasseState extends State<_FormulaireMotDePasse> {
  final _ancien = TextEditingController();
  final _nouveau = TextEditingController();
  final _confirmation = TextEditingController();
  ErreurApi? _erreur;
  bool _envoi = false;

  @override
  void dispose() {
    _ancien.dispose();
    _nouveau.dispose();
    _confirmation.dispose();
    super.dispose();
  }

  Future<void> _changer() async {
    if (_nouveau.text != _confirmation.text) {
      setState(() => _erreur = ErreurApi(422, 'mdp_differents'));
      return;
    }
    setState(() {
      _envoi = true;
      _erreur = null;
    });
    final messager = ScaffoldMessenger.of(context);
    final texte = context.t('mdp_change');
    try {
      await SessionScope.of(context).changerMotDePasse(_ancien.text, _nouveau.text);
      if (!mounted) return;
      Navigator.pop(context);
      messager.showSnackBar(SnackBar(content: Text(texte)));
    } on ErreurApi catch (e) {
      setState(() => _erreur = e);
    } finally {
      if (mounted) setState(() => _envoi = false);
    }
  }

  Widget _champ(TextEditingController c, String cle) => Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: TextField(controller: c, obscureText: true, decoration: InputDecoration(labelText: context.t(cle))),
      );

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(context.t('changer_mdp'), style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
        const SizedBox(height: 16),
        _champ(_ancien, 'ancien_mdp'),
        _champ(_nouveau, 'nouveau_mdp'),
        _champ(_confirmation, 'confirmer_mdp'),
        Text(context.t('regles_mdp'), style: const TextStyle(fontSize: 12, color: Couleurs.encre2)),
        if (_erreur != null) ...[const SizedBox(height: 12), BandeauErreur(_erreur!.message, technique: _erreur!.technique)],
        const SizedBox(height: 20),
        BoutonPrincipal(texte: context.t('changer_mdp'), chargement: _envoi, onPressed: _changer),
      ]),
    );
  }
}
