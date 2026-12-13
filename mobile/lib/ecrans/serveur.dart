// Réglage de l'adresse du backend (le téléphone et le PC doivent être sur le même Wi-Fi).
import 'package:material_ui/material_ui.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import '../core/theme.dart';

Future<void> afficherReglageServeur(BuildContext context) {
  return showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => const _ReglageServeur(),
  );
}

class _ReglageServeur extends StatefulWidget {
  const _ReglageServeur();

  @override
  State<_ReglageServeur> createState() => _ReglageServeurState();
}

class _ReglageServeurState extends State<_ReglageServeur> {
  late final TextEditingController _adresse;
  bool? _ok; // null = pas encore testé
  String? _cause; // pourquoi le test a échoué
  bool _enCours = false;

  @override
  void initState() {
    super.initState();
    _adresse = TextEditingController();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_adresse.text.isEmpty) _adresse.text = SessionScope.of(context).api.serveur;
  }

  @override
  void dispose() {
    _adresse.dispose();
    super.dispose();
  }

  Future<void> _tester() async {
    final session = SessionScope.of(context);
    setState(() => _enCours = true);
    final ancien = session.api.serveur;
    session.api.serveur = _adresse.text.trim();
    final cause = await session.api.verifier();
    session.api.serveur = ancien;
    if (mounted) {
      setState(() {
        _ok = cause == null;
        _cause = cause;
        _enCours = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(24, 0, 24, 24 + MediaQuery.of(context).viewInsets.bottom),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(context.t('serveur'), style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
        const SizedBox(height: 8),
        Text(context.t('serveur_aide'), style: const TextStyle(color: Couleurs.encre2, height: 1.4)),
        const SizedBox(height: 16),
        TextField(
          controller: _adresse,
          keyboardType: TextInputType.url,
          textDirection: TextDirection.ltr,
          onChanged: (_) => setState(() => _ok = null),
          decoration: InputDecoration(
            hintText: 'http://192.168.100.12:8000',
            suffixIcon: _ok == null
                ? null
                : Icon(_ok! ? Icons.check_circle : Icons.error, color: _ok! ? Couleurs.bon : Couleurs.critique),
          ),
        ),
        if (_ok != null) ...[
          const SizedBox(height: 8),
          Text(context.t(_ok! ? 'serveur_ok' : 'reseau_ko'),
              style: TextStyle(color: _ok! ? Couleurs.bon : Couleurs.critique)),
          if (_cause != null)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(_cause!, textDirection: TextDirection.ltr,
                  style: const TextStyle(fontSize: 12, color: Couleurs.encre2)),
            ),
        ],
        const SizedBox(height: 20),
        Row(children: [
          Expanded(
            child: OutlinedButton(
              onPressed: _enCours ? null : _tester,
              child: _enCours
                  ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                  : Text(context.t('tester')),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: FilledButton(
              onPressed: () async {
                await SessionScope.of(context).changerServeur(_adresse.text);
                if (context.mounted) Navigator.of(context).pop();
              },
              child: Text(context.t('enregistrer')),
            ),
          ),
        ]),
      ]),
    );
  }
}
