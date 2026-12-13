// F5 : historique de toutes les conversations, par parcelle.
import 'package:material_ui/material_ui.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/modeles.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/communs.dart';
import 'assistant/fil.dart';

class Historique extends StatefulWidget {
  const Historique({super.key});

  @override
  State<Historique> createState() => _HistoriqueState();
}

class _HistoriqueState extends State<Historique> {
  List<Conversation>? _conversations;
  Map<int, Parcelle> _parcelles = {};
  ErreurApi? _erreur;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_conversations == null && _erreur == null) _charger();
  }

  Future<void> _charger() async {
    final api = SessionScope.of(context).api;
    try {
      final reponses = await Future.wait([api.get('/conversations'), api.get('/parcelles')]);
      setState(() {
        _conversations = [for (final c in reponses[0] as List) Conversation.depuisJson(c)]
            .where((c) => c.nbMessages > 0)
            .toList();
        _parcelles = {for (final p in reponses[1] as List) p['id'] as int: Parcelle.depuisJson(p)};
        _erreur = null;
      });
    } on ErreurApi catch (e) {
      setState(() => _erreur = e);
    }
  }

  Future<void> _ouvrir(Conversation c) async {
    final parcelle = _parcelles[c.parcelleId];
    await Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => Scaffold(
        appBar: AppBar(title: Text(parcelle?.nom ?? context.t('conversation'))),
        body: FilConversation(conversationId: c.id, parcelleId: c.parcelleId),
      ),
    ));
    _charger();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(context.t('historique_titre'))),
      body: RefreshIndicator(onRefresh: _charger, child: _contenu(context)),
    );
  }

  Widget _contenu(BuildContext context) {
    if (_erreur != null) {
      return ListView(padding: const EdgeInsets.all(20), children: [
        BandeauErreur(_erreur!.message, technique: _erreur!.technique),
        const SizedBox(height: 12),
        OutlinedButton(onPressed: _charger, child: Text(context.t('reessayer'))),
      ]);
    }
    final liste = _conversations;
    if (liste == null) return const Center(child: CircularProgressIndicator());
    if (liste.isEmpty) {
      return ListView(padding: const EdgeInsets.all(32), children: [
        const SizedBox(height: 40),
        const Icon(Icons.history, size: 48, color: Couleurs.encre2),
        const SizedBox(height: 16),
        Text(context.t('aucune_conversation'), textAlign: TextAlign.center,
            style: const TextStyle(color: Couleurs.encre2, height: 1.45)),
      ]);
    }
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
      itemCount: liste.length,
      separatorBuilder: (_, _) => const SizedBox(height: 10),
      itemBuilder: (_, i) {
        final c = liste[i];
        final p = _parcelles[c.parcelleId];
        final (couleur, icone) = p == null ? (Couleurs.encre2, Icons.chat_bubble_outline) : apparenceCulture[p.culture]!;
        return Card(
          clipBehavior: Clip.antiAlias,
          child: ListTile(
            contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
            leading: CircleAvatar(backgroundColor: couleur.withValues(alpha: 0.12), child: Icon(icone, color: couleur)),
            title: Text(c.titre ?? p?.nom ?? context.t('sans_parcelle'), style: const TextStyle(fontWeight: FontWeight.w600)),
            subtitle: Text('${dateCourte(c.date)} · ${c.nbMessages} ${context.t('messages_n')}'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => _ouvrir(c),
          ),
        );
      },
    );
  }
}
