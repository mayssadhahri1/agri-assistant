// Écran principal après la connexion : menu en bas (Assistant, Parcelles, Historique, Profil).
import 'package:material_ui/material_ui.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import '../core/theme.dart';
import 'assistant/onglet.dart';
import 'historique.dart';
import 'parcelles/liste.dart';
import 'profil.dart';

class Accueil extends StatefulWidget {
  const Accueil({super.key});

  @override
  State<Accueil> createState() => _AccueilState();
}

class _AccueilState extends State<Accueil> {
  int _onglet = 0;

  @override
  Widget build(BuildContext context) {
    final pages = <Widget>[
      const OngletAssistant(),
      const ListeParcelles(),
      const Historique(),
      const Profil(),
    ];
    return Scaffold(
      body: SafeArea(
        child: Column(children: [
          // Bandeau orange quand le serveur ne répond pas (données enregistrées, questions en attente)
          ListenableBuilder(
            listenable: SessionScope.of(context).horsLigne,
            builder: (context, _) {
              final h = SessionScope.of(context).horsLigne;
              if (!h.horsLigne && h.file.isEmpty) return const SizedBox.shrink();
              return Container(
                width: double.infinity,
                color: Couleurs.attentionPale,
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                child: Row(children: [
                  Icon(h.horsLigne ? Icons.cloud_off : Icons.cloud_upload_outlined, size: 18, color: Couleurs.attention),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      [if (h.horsLigne) context.t('hors_ligne'), if (h.file.isNotEmpty) '${h.file.length} ${context.t('questions_en_attente')}']
                          .join(' '),
                      style: const TextStyle(color: Couleurs.attention, fontSize: 13.5),
                    ),
                  ),
                ]),
              );
            },
          ),
          Expanded(child: IndexedStack(index: _onglet, children: pages)),
        ]),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _onglet,
        onDestinationSelected: (i) => setState(() => _onglet = i),
        destinations: [
          NavigationDestination(icon: const Icon(Icons.forum_outlined), selectedIcon: const Icon(Icons.forum),
              label: context.t('nav_assistant')),
          NavigationDestination(icon: const Icon(Icons.landscape_outlined), selectedIcon: const Icon(Icons.landscape),
              label: context.t('nav_parcelles')),
          NavigationDestination(icon: const Icon(Icons.history), label: context.t('nav_historique')),
          NavigationDestination(icon: const Icon(Icons.person_outline), selectedIcon: const Icon(Icons.person),
              label: context.t('nav_profil')),
        ],
      ),
    );
  }
}
