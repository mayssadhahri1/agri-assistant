// Point d'entrée de l'application mobile (F1 à F7 du cahier des charges, côté agriculteur).
import 'package:material_ui/material_ui.dart';

import 'core/session.dart';
import 'core/theme.dart';
import 'ecrans/accueil.dart';
import 'ecrans/connexion.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final session = Session();
  await session.charger();
  runApp(SessionScope(session: session, child: const AgriApp()));
}

class AgriApp extends StatelessWidget {
  const AgriApp({super.key});

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.of(context);
    return MaterialApp(
      title: 'Assistant agricole',
      debugShowCheckedModeBanner: false,
      theme: themeApplication(session.langue),
      // Français ou arabe : avec « ar », Flutter met tout l'écran de droite à gauche
      locale: Locale(session.langue),
      supportedLocales: const [Locale('fr'), Locale('ar')],
      // Traductions des composants (calendrier, boutons...) fournies par material_ui
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      home: !session.pret
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : session.connecte
              ? const Accueil()
              : const Connexion(),
    );
  }
}
