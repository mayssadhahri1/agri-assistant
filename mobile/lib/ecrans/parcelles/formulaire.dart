// F5 : créer ou modifier une parcelle (nom, culture, surface, GPS, date de plantation).
import 'package:geolocator/geolocator.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/i18n.dart';
import '../../core/modeles.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/communs.dart';

class FormulaireParcelle extends StatefulWidget {
  final Parcelle? parcelle; // null = nouvelle parcelle
  const FormulaireParcelle({super.key, this.parcelle});

  @override
  State<FormulaireParcelle> createState() => _FormulaireParcelleState();
}

class _FormulaireParcelleState extends State<FormulaireParcelle> {
  final _formulaire = GlobalKey<FormState>();
  late final TextEditingController _nom, _surface, _latitude, _longitude;
  late String _culture;
  DateTime? _plantation;
  bool _enCours = false;
  bool _gpsEnCours = false;
  String? _erreurGps;
  ErreurApi? _erreur;

  @override
  void initState() {
    super.initState();
    final p = widget.parcelle;
    _nom = TextEditingController(text: p?.nom ?? '');
    _surface = TextEditingController(text: p?.surfaceHa?.toString() ?? '');
    _latitude = TextEditingController(text: p?.latitude?.toString() ?? '');
    _longitude = TextEditingController(text: p?.longitude?.toString() ?? '');
    _culture = p?.culture ?? 'olivier';
    _plantation = p?.datePlantation;
  }

  @override
  void dispose() {
    for (final c in [_nom, _surface, _latitude, _longitude]) {
      c.dispose();
    }
    super.dispose();
  }

  /// Demande la position au téléphone (autorisation demandée la première fois).
  Future<void> _maPosition() async {
    setState(() {
      _gpsEnCours = true;
      _erreurGps = null;
    });
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        setState(() => _erreurGps = 'gps_eteint');
        return;
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) permission = await Geolocator.requestPermission();
      if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) {
        setState(() => _erreurGps = 'gps_refuse');
        return;
      }
      final pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(accuracy: LocationAccuracy.high, timeLimit: Duration(seconds: 20)),
      );
      setState(() {
        _latitude.text = pos.latitude.toStringAsFixed(6);
        _longitude.text = pos.longitude.toStringAsFixed(6);
      });
    } catch (e) {
      setState(() => _erreurGps = '$e');
    } finally {
      if (mounted) setState(() => _gpsEnCours = false);
    }
  }

  Future<void> _choisirDate() async {
    final choisie = await showDatePicker(
      context: context,
      initialDate: _plantation ?? DateTime.now(),
      firstDate: DateTime(1900),
      lastDate: DateTime.now(),
    );
    if (choisie != null) setState(() => _plantation = choisie);
  }

  double? _lireNombre(String texte) => texte.trim().isEmpty ? null : double.tryParse(texte.trim().replaceAll(',', '.'));

  Future<void> _enregistrer() async {
    if (!_formulaire.currentState!.validate()) return;
    final api = SessionScope.of(context).api;
    setState(() {
      _enCours = true;
      _erreur = null;
    });
    final corps = {
      'nom': _nom.text.trim(),
      'culture': _culture,
      'surface_ha': _lireNombre(_surface.text),
      'latitude': _lireNombre(_latitude.text),
      'longitude': _lireNombre(_longitude.text),
      'date_plantation': _plantation == null ? null : dateIso(_plantation!),
    };
    try {
      if (widget.parcelle == null) {
        await api.post('/parcelles', corps);
      } else {
        await api.patch('/parcelles/${widget.parcelle!.id}', corps);
      }
      if (mounted) Navigator.of(context).pop(true);
    } on ErreurApi catch (e) {
      setState(() => _erreur = e);
    } finally {
      if (mounted) setState(() => _enCours = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(context.t(widget.parcelle == null ? 'ajouter_parcelle' : 'modifier_parcelle'))),
      body: SafeArea(
        child: Form(
          key: _formulaire,
          child: ListView(padding: const EdgeInsets.fromLTRB(20, 4, 20, 24), children: [
            TextFormField(
              controller: _nom,
              textCapitalization: TextCapitalization.sentences,
              decoration: InputDecoration(labelText: context.t('nom_parcelle'), hintText: context.t('nom_parcelle_aide')),
              validator: (v) => (v == null || v.trim().isEmpty) ? context.t('champ_obligatoire') : null,
            ),
            const SizedBox(height: 22),
            Text(context.t('culture'), style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 10),
            // Cultures en grandes pastilles avec icône (plus simple qu'une liste déroulante)
            Wrap(spacing: 8, runSpacing: 8, children: [
              for (final c in cultures)
                ChoiceChip(
                  selected: _culture == c,
                  onSelected: (_) => setState(() => _culture = c),
                  avatar: Icon(apparenceCulture[c]!.$2, size: 18,
                      color: _culture == c ? Couleurs.olive : apparenceCulture[c]!.$1),
                  label: Text(context.t('c_$c')),
                  labelStyle: const TextStyle(fontSize: 15),
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
                  showCheckmark: false,
                ),
            ]),
            const SizedBox(height: 22),
            TextFormField(
              controller: _surface,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: InputDecoration(labelText: context.t('surface'), suffixText: context.t('ha')),
              validator: (v) {
                if (v == null || v.trim().isEmpty) return null;
                final n = _lireNombre(v);
                return (n == null || n <= 0) ? context.t('surface') : null;
              },
            ),
            const SizedBox(height: 16),
            OutlinedButton.icon(
              onPressed: _choisirDate,
              icon: const Icon(Icons.event_outlined),
              label: Text(_plantation == null ? context.t('date_plantation') : '${context.t('date_plantation')} : ${dateCourte(_plantation!)}'),
            ),
            const SizedBox(height: 26),
            Text(context.t('position'), style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 4),
            Text(context.t('position_aide'), style: const TextStyle(color: Couleurs.encre2, height: 1.4)),
            const SizedBox(height: 12),
            FilledButton.tonalIcon(
              onPressed: _gpsEnCours ? null : _maPosition,
              icon: _gpsEnCours
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.my_location),
              label: Text(context.t('ma_position')),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
            ),
            if (_erreurGps != null) ...[const SizedBox(height: 10), BandeauErreur(_erreurGps!)],
            const SizedBox(height: 12),
            Row(children: [
              Expanded(child: _champCoordonnee(_latitude, 'latitude', 90)),
              const SizedBox(width: 12),
              Expanded(child: _champCoordonnee(_longitude, 'longitude', 180)),
            ]),
            if (_erreur != null) ...[const SizedBox(height: 16), BandeauErreur(_erreur!.message, technique: _erreur!.technique)],
            const SizedBox(height: 28),
            BoutonPrincipal(texte: context.t('enregistrer'), chargement: _enCours, onPressed: _enregistrer),
          ]),
        ),
      ),
    );
  }

  Widget _champCoordonnee(TextEditingController c, String cle, double max) {
    return TextFormField(
      controller: c,
      textDirection: TextDirection.ltr,
      keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
      decoration: InputDecoration(labelText: context.t(cle)),
      validator: (v) {
        if (v == null || v.trim().isEmpty) {
          // les deux ou aucun
          final autre = c == _latitude ? _longitude.text : _latitude.text;
          return autre.trim().isEmpty ? null : context.t('champ_obligatoire');
        }
        final n = _lireNombre(v);
        return (n == null || n.abs() > max) ? context.t(cle) : null;
      },
    );
  }
}
