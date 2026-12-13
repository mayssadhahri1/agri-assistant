// Onglet « Assistant » : on choisit la parcelle concernée, puis on discute avec l'assistant.
// L'assistant connaît alors la culture, la météo et l'historique de la parcelle (F3, F5).
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/i18n.dart';
import '../../core/modeles.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import 'fil.dart';

class OngletAssistant extends StatefulWidget {
  const OngletAssistant({super.key});

  @override
  State<OngletAssistant> createState() => _OngletAssistantState();
}

class _OngletAssistantState extends State<OngletAssistant> {
  List<Parcelle> _parcelles = [];
  int? _parcelleId; // null = sans parcelle
  int? _conversationId;
  int _version = 0; // change quand on ouvre une nouvelle conversation
  bool _pret = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!_pret) _chargerParcelles();
  }

  Api get _api => SessionScope.of(context).api;

  Future<void> _chargerParcelles() async {
    try {
      final liste = await _api.get('/parcelles') as List;
      final parcelles = [for (final p in liste) Parcelle.depuisJson(p)];
      setState(() {
        _parcelles = parcelles;
        _pret = true;
      });
      // Par défaut : la première parcelle, et sa dernière conversation
      await _choisir(parcelles.isEmpty ? null : parcelles.first.id);
    } on ErreurApi {
      setState(() => _pret = true);
    }
  }

  /// Ouvre la dernière conversation de la parcelle (ou une nouvelle s'il n'y en a pas).
  Future<void> _choisir(int? parcelleId) async {
    int? derniere;
    try {
      final liste = await _api.get(parcelleId == null ? '/conversations' : '/conversations?parcelle_id=$parcelleId') as List;
      final convs = [for (final c in liste) Conversation.depuisJson(c)].where((c) => c.parcelleId == parcelleId);
      derniere = convs.isEmpty ? null : convs.first.id; // le backend les trie de la plus récente à la plus ancienne
    } on ErreurApi {
      derniere = null;
    }
    if (!mounted) return;
    setState(() {
      _parcelleId = parcelleId;
      _conversationId = derniere;
      _version++;
    });
  }

  void _nouvelle() => setState(() {
        _conversationId = null;
        _version++;
      });

  @override
  Widget build(BuildContext context) {
    if (!_pret) return const Center(child: CircularProgressIndicator());
    return Scaffold(
      appBar: AppBar(
        title: Text(context.t('assistant_titre')),
        actions: [
          IconButton(
            tooltip: context.t('nouvelle_conversation'),
            onPressed: _nouvelle,
            icon: const Icon(Icons.add_comment_outlined),
          ),
        ],
        // Choix de la parcelle : pastilles qui défilent
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(52),
          child: SizedBox(
            height: 52,
            child: ListView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.fromLTRB(12, 4, 12, 8),
              children: [
                for (final p in _parcelles)
                  Padding(
                    padding: const EdgeInsetsDirectional.only(end: 8),
                    child: ChoiceChip(
                      selected: _parcelleId == p.id,
                      onSelected: (_) => _choisir(p.id),
                      showCheckmark: false,
                      avatar: Icon(apparenceCulture[p.culture]!.$2, size: 18,
                          color: _parcelleId == p.id ? Couleurs.olive : apparenceCulture[p.culture]!.$1),
                      label: Text(p.nom),
                    ),
                  ),
                ChoiceChip(
                  selected: _parcelleId == null,
                  onSelected: (_) => _choisir(null),
                  showCheckmark: false,
                  label: Text(context.t('sans_parcelle')),
                ),
              ],
            ),
          ),
        ),
      ),
      body: FilConversation(
        key: ValueKey('$_parcelleId-$_version'),
        conversationId: _conversationId,
        parcelleId: _parcelleId,
        conversationCreee: (id) => _conversationId = id,
      ),
    );
  }
}
