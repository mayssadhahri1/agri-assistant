// F6 : profil de l'agriculteur — langue de l'application, serveur, déconnexion.
import 'package:material_ui/material_ui.dart';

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
