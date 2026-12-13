// F3 / F5 : fiche d'une parcelle — météo et risques, journal des traitements, questions posées.
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/i18n.dart';
import '../../core/modeles.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/communs.dart';
import 'formulaire.dart';

class DetailParcelle extends StatefulWidget {
  final Parcelle parcelle;
  const DetailParcelle({super.key, required this.parcelle});

  @override
  State<DetailParcelle> createState() => _DetailParcelleState();
}

class _DetailParcelleState extends State<DetailParcelle> {
  late Parcelle _parcelle;
  Meteo? _meteo;
  ErreurApi? _erreurMeteo;
  List<Traitement>? _traitements;
  List<Map<String, dynamic>>? _questions;
  bool _premierChargement = true;

  @override
  void initState() {
    super.initState();
    _parcelle = widget.parcelle;
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_premierChargement) {
      _premierChargement = false;
      _charger();
    }
  }

  Api get _api => SessionScope.of(context).api;

  Future<void> _charger() async {
    await Future.wait([_chargerMeteo(), _chargerTraitements(), _chargerQuestions()]);
  }

  Future<void> _chargerMeteo() async {
    if (!_parcelle.localisee) return;
    try {
      final m = Meteo.depuisJson(await _api.get('/parcelles/${_parcelle.id}/meteo'));
      if (mounted) setState(() => _meteo = m);
    } on ErreurApi catch (e) {
      if (mounted) setState(() => _erreurMeteo = e);
    }
  }

  Future<void> _chargerTraitements() async {
    try {
      final liste = await _api.get('/parcelles/${_parcelle.id}/traitements') as List;
      if (mounted) setState(() => _traitements = [for (final t in liste) Traitement.depuisJson(t)]);
    } on ErreurApi {
      if (mounted) setState(() => _traitements = []);
    }
  }

  Future<void> _chargerQuestions() async {
    try {
      final convs = await _api.get('/parcelles/${_parcelle.id}/historique') as List;
      // Chaque question de l'agriculteur avec le diagnostic de la réponse qui suit
      final questions = <Map<String, dynamic>>[];
      for (final c in convs) {
        final messages = (c['messages'] as List).cast<Map<String, dynamic>>();
        for (var i = 0; i < messages.length; i++) {
          if (messages[i]['role'] != 'user') continue;
          final reponse = i + 1 < messages.length && messages[i + 1]['role'] == 'assistant' ? messages[i + 1] : null;
          questions.add({'texte': messages[i]['contenu'], 'date': messages[i]['created_at'], 'diagnostic': reponse?['diagnostic']});
        }
      }
      questions.sort((a, b) => '${b['date']}'.compareTo('${a['date']}'));
      if (mounted) setState(() => _questions = questions);
    } on ErreurApi {
      if (mounted) setState(() => _questions = []);
    }
  }

  Future<void> _modifier() async {
    final modifiee = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => FormulaireParcelle(parcelle: _parcelle)),
    );
    if (modifiee == true) {
      final p = Parcelle.depuisJson(await _api.get('/parcelles/${_parcelle.id}'));
      setState(() {
        _parcelle = p;
        _meteo = null;
        _erreurMeteo = null;
      });
      _chargerMeteo();
    }
  }

  Future<void> _supprimer() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialogue) => AlertDialog(
        title: Text(context.t('supprimer_parcelle')),
        content: Text(context.t('supprimer_parcelle_texte')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogue, false), child: Text(context.t('annuler'))),
          TextButton(
            onPressed: () => Navigator.pop(dialogue, true),
            style: TextButton.styleFrom(foregroundColor: Couleurs.critique),
            child: Text(context.t('supprimer')),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await _api.delete('/parcelles/${_parcelle.id}');
      if (mounted) Navigator.of(context).pop();
    } on ErreurApi catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(context.t(e.message))));
    }
  }

  Future<void> _ajouterTraitement() async {
    final ajoute = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _FormulaireTraitement(parcelleId: _parcelle.id),
    );
    if (ajoute == true) {
      _chargerTraitements();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(context.t('enregistre'))));
    }
  }

  Future<void> _supprimerTraitement(Traitement t) async {
    // La ligne glissée disparaît tout de suite de l'écran (obligatoire avec Dismissible)
    setState(() => _traitements = _traitements!.where((x) => x.id != t.id).toList());
    try {
      await _api.delete('/parcelles/${_parcelle.id}/traitements/${t.id}');
    } on ErreurApi catch (e) {
      _chargerTraitements(); // échec : la ligne revient
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(context.t(e.message))));
    }
  }

  @override
  Widget build(BuildContext context) {
    final (couleur, icone) = apparenceCulture[_parcelle.culture]!;
    return Scaffold(
      appBar: AppBar(
        title: Text(_parcelle.nom),
        actions: [
          IconButton(tooltip: context.t('modifier_parcelle'), icon: const Icon(Icons.edit_outlined), onPressed: _modifier),
          PopupMenuButton<String>(
            onSelected: (_) => _supprimer(),
            itemBuilder: (_) => [
              PopupMenuItem(
                value: 'supprimer',
                child: Row(children: [
                  const Icon(Icons.delete_outline, color: Couleurs.critique),
                  const SizedBox(width: 10),
                  Text(context.t('supprimer_parcelle'), style: const TextStyle(color: Couleurs.critique)),
                ]),
              ),
            ],
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _ajouterTraitement,
        icon: const Icon(Icons.add_task),
        label: Text(context.t('ajouter_traitement')),
      ),
      body: RefreshIndicator(
        onRefresh: _charger,
        child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 96), children: [
          // En-tête : culture, surface, plantation, GPS
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(children: [
                Container(
                  width: 56,
                  height: 56,
                  decoration: BoxDecoration(color: couleur.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(16)),
                  child: Icon(icone, color: couleur, size: 30),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(context.t('c_${_parcelle.culture}'), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
                    const SizedBox(height: 4),
                    Wrap(spacing: 12, runSpacing: 4, children: [
                      if (_parcelle.surfaceHa != null) _info(Icons.straighten, '${_parcelle.surfaceHa} ${context.t('ha')}'),
                      if (_parcelle.datePlantation != null) _info(Icons.event, dateCourte(_parcelle.datePlantation!)),
                      _info(_parcelle.localisee ? Icons.location_on : Icons.location_off_outlined,
                          context.t(_parcelle.localisee ? 'localisee' : 'non_localisee')),
                    ]),
                  ]),
                ),
              ]),
            ),
          ),
          const SizedBox(height: 20),
          _Titre(context.t('meteo')),
          _carteMeteo(context),
          const SizedBox(height: 20),
          _Titre(context.t('journal')),
          _journal(context),
          const SizedBox(height: 20),
          _Titre(context.t('questions_posees')),
          _listeQuestions(context),
        ]),
      ),
    );
  }

  Widget _info(IconData icone, String texte) => Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icone, size: 15, color: Couleurs.encre2),
        const SizedBox(width: 4),
        Text(texte, style: const TextStyle(color: Couleurs.encre2)),
      ]);

  Widget _carteMeteo(BuildContext context) {
    if (!_parcelle.localisee) {
      return Card(
        child: ListTile(
          leading: const Icon(Icons.location_searching, color: Couleurs.bleu),
          title: Text(context.t('meteo_sans_gps')),
          trailing: const Icon(Icons.chevron_right),
          onTap: _modifier,
        ),
      );
    }
    if (_erreurMeteo != null) return BandeauErreur(_erreurMeteo!.message, technique: _erreurMeteo!.technique);
    final m = _meteo;
    if (m == null) return const Card(child: SizedBox(height: 120, child: Center(child: CircularProgressIndicator())));
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(m.temperature == null ? '—' : '${m.temperature!.round()}°',
                style: const TextStyle(fontSize: 40, fontWeight: FontWeight.w600, height: 1)),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(m.resume, style: const TextStyle(height: 1.35)),
                const SizedBox(height: 6),
                Wrap(spacing: 12, children: [
                  if (m.humidite != null) _info(Icons.water_drop_outlined, '${context.t('humidite')} ${m.humidite} %'),
                  if (m.vent != null) _info(Icons.air, '${context.t('vent')} ${m.vent!.round()} km/h'),
                ]),
              ]),
            ),
          ]),
          if (m.jours.isNotEmpty) ...[
            const SizedBox(height: 14),
            // Les prochains jours : températures et pluie
            SizedBox(
              height: 92,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: m.jours.length,
                separatorBuilder: (_, _) => const SizedBox(width: 8),
                itemBuilder: (_, i) {
                  final j = m.jours[i];
                  final pluie = (j.pluieMm ?? 0) > 0.5;
                  return Container(
                    width: 70,
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    decoration: BoxDecoration(color: Couleurs.fond, borderRadius: BorderRadius.circular(12)),
                    child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                      Text('${j.date.day}/${j.date.month}', style: const TextStyle(fontSize: 12, color: Couleurs.encre2)),
                      const SizedBox(height: 4),
                      Icon(pluie ? Icons.water_drop : Icons.wb_sunny_outlined, size: 20,
                          color: pluie ? Couleurs.bleu : const Color(0xFFE0A100)),
                      const SizedBox(height: 4),
                      Text('${j.tMin?.round() ?? '—'}° / ${j.tMax?.round() ?? '—'}°',
                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                    ]),
                  );
                },
              ),
            ),
          ],
          for (final r in m.risques) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: r.niveau == 'élevé' ? Couleurs.critiquePale : Couleurs.attentionPale,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Icon(Icons.warning_amber_rounded, color: r.niveau == 'élevé' ? Couleurs.critique : Couleurs.attention),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('${context.t('risque')} ${r.niveau} : ${r.maladie}', style: const TextStyle(fontWeight: FontWeight.w600)),
                    Text(r.raison, style: const TextStyle(fontSize: 13.5, height: 1.35)),
                  ]),
                ),
              ]),
            ),
          ],
          if (m.conseils.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text(context.t('conseils'), style: const TextStyle(fontWeight: FontWeight.w600)),
            for (final c in m.conseils)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Icon(Icons.check_circle_outline, size: 18, color: Couleurs.bon),
                  const SizedBox(width: 8),
                  Expanded(child: Text(c, style: const TextStyle(height: 1.35))),
                ]),
              ),
          ],
        ]),
      ),
    );
  }

  Widget _journal(BuildContext context) {
    final liste = _traitements;
    if (liste == null) return const Center(child: Padding(padding: EdgeInsets.all(16), child: CircularProgressIndicator()));
    if (liste.isEmpty) {
      return Card(child: Padding(padding: const EdgeInsets.all(16),
          child: Text(context.t('journal_vide'), style: const TextStyle(color: Couleurs.encre2, height: 1.4))));
    }
    return Card(
      child: Column(children: [
        for (var i = 0; i < liste.length; i++) ...[
          if (i > 0) const Divider(height: 1, indent: 16, endIndent: 16, color: Couleurs.trait),
          // Glisser vers le côté pour supprimer une ligne du journal
          Dismissible(
            key: ValueKey(liste[i].id),
            direction: DismissDirection.endToStart,
            background: Container(
              alignment: AlignmentDirectional.centerEnd,
              padding: const EdgeInsetsDirectional.only(end: 20),
              color: Couleurs.critiquePale,
              child: const Icon(Icons.delete_outline, color: Couleurs.critique),
            ),
            onDismissed: (_) => _supprimerTraitement(liste[i]),
            child: ListTile(
              leading: CircleAvatar(
                backgroundColor: Couleurs.olivePale,
                child: Icon(iconeTraitement[liste[i].type], color: Couleurs.olive, size: 20),
              ),
              title: Text([context.t('t_${liste[i].type}'), if (liste[i].produit != null) liste[i].produit!].join(' : ')),
              subtitle: Text([dateCourte(liste[i].date), if (liste[i].quantite != null) liste[i].quantite!, if (liste[i].notes != null) liste[i].notes!]
                  .join(' · ')),
            ),
          ),
        ],
      ]),
    );
  }

  Widget _listeQuestions(BuildContext context) {
    final q = _questions;
    if (q == null) return const Center(child: Padding(padding: EdgeInsets.all(16), child: CircularProgressIndicator()));
    if (q.isEmpty) {
      return Card(child: Padding(padding: const EdgeInsets.all(16),
          child: Text(context.t('aucune_question'), style: const TextStyle(color: Couleurs.encre2))));
    }
    return Card(
      child: Column(children: [
        for (var i = 0; i < q.length; i++) ...[
          if (i > 0) const Divider(height: 1, indent: 16, endIndent: 16, color: Couleurs.trait),
          ListTile(
            leading: const Icon(Icons.chat_bubble_outline, color: Couleurs.bleu),
            title: Text('${q[i]['texte']}', maxLines: 2, overflow: TextOverflow.ellipsis),
            subtitle: Text([dateCourte(DateTime.parse(q[i]['date'])), if (q[i]['diagnostic'] != null) '${q[i]['diagnostic']}'].join(' · ')),
          ),
        ],
      ]),
    );
  }
}

class _Titre extends StatelessWidget {
  final String texte;
  const _Titre(this.texte);

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsetsDirectional.only(start: 4, bottom: 10),
        child: Text(texte, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
      );
}

/// Formulaire en bas de l'écran pour noter un traitement.
class _FormulaireTraitement extends StatefulWidget {
  final int parcelleId;
  const _FormulaireTraitement({required this.parcelleId});

  @override
  State<_FormulaireTraitement> createState() => _FormulaireTraitementState();
}

class _FormulaireTraitementState extends State<_FormulaireTraitement> {
  final _produit = TextEditingController();
  final _quantite = TextEditingController();
  final _notes = TextEditingController();
  String _type = 'engrais';
  DateTime _date = DateTime.now();
  bool _enCours = false;
  ErreurApi? _erreur;

  @override
  void dispose() {
    for (final c in [_produit, _quantite, _notes]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _enregistrer() async {
    setState(() {
      _enCours = true;
      _erreur = null;
    });
    try {
      await SessionScope.of(context).api.post('/parcelles/${widget.parcelleId}/traitements', {
        'date': dateIso(_date),
        'type': _type,
        'produit': _produit.text.trim(),
        'quantite': _quantite.text.trim(),
        'notes': _notes.text.trim(),
      });
      if (mounted) Navigator.of(context).pop(true);
    } on ErreurApi catch (e) {
      setState(() => _erreur = e);
    } finally {
      if (mounted) setState(() => _enCours = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(context.t('ajouter_traitement'), style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
          const SizedBox(height: 16),
          Text(context.t('type'), style: const TextStyle(fontWeight: FontWeight.w500)),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 8, children: [
            for (final t in typesTraitement)
              ChoiceChip(
                selected: _type == t,
                onSelected: (_) => setState(() => _type = t),
                avatar: Icon(iconeTraitement[t], size: 18),
                label: Text(context.t('t_$t')),
                showCheckmark: false,
              ),
          ]),
          const SizedBox(height: 16),
          OutlinedButton.icon(
            onPressed: () async {
              final d = await showDatePicker(context: context, initialDate: _date, firstDate: DateTime(2000), lastDate: DateTime.now());
              if (d != null) setState(() => _date = d);
            },
            icon: const Icon(Icons.event_outlined),
            label: Text('${context.t('date')} : ${dateCourte(_date)}'),
          ),
          const SizedBox(height: 12),
          TextField(controller: _produit, decoration: InputDecoration(labelText: context.t('produit'))),
          const SizedBox(height: 12),
          TextField(controller: _quantite, decoration: InputDecoration(labelText: context.t('quantite'), hintText: '2 kg, 20 L…')),
          const SizedBox(height: 12),
          TextField(controller: _notes, maxLines: 2, decoration: InputDecoration(labelText: context.t('notes'))),
          if (_erreur != null) ...[const SizedBox(height: 12), BandeauErreur(_erreur!.message, technique: _erreur!.technique)],
          const SizedBox(height: 20),
          BoutonPrincipal(texte: context.t('enregistrer'), chargement: _enCours, onPressed: _enregistrer),
        ]),
      ),
    );
  }
}
