// Couleurs et styles de l'application (mêmes couleurs que le dashboard web).
import 'package:material_ui/material_ui.dart';

class Couleurs {
  static const olive = Color(0xFF3F5F26); // actions principales
  static const oliveFonce = Color(0xFF2F4A1C);
  static const olivePale = Color(0xFFE8EFDF);
  static const bleu = Color(0xFF1F5AA6); // bleu de Sidi Bou Saïd : liens, sélection
  static const fond = Color(0xFFF5F6F2);
  static const encre = Color(0xFF16201A);
  static const encre2 = Color(0xFF5A685E);
  static const trait = Color(0xFFE2E6DF);
  static const bon = Color(0xFF17803D);
  static const attention = Color(0xFF8F5B00);
  static const attentionPale = Color(0xFFFBF1DC);
  static const critique = Color(0xFFB42324);
  static const critiquePale = Color(0xFFFBE8E7);
}

ThemeData themeApplication(String langue) {
  // Police du système ; en arabe, le texte est un peu plus grand pour être lisible
  final echelle = langue == 'ar' ? 1.06 : 1.0;
  final base = ThemeData(
    useMaterial3: true,
    colorScheme: ColorScheme.fromSeed(
      seedColor: Couleurs.olive,
      primary: Couleurs.olive,
      secondary: Couleurs.bleu,
      surface: Colors.white,
      error: Couleurs.critique,
    ),
    scaffoldBackgroundColor: Couleurs.fond,
  );
  return base.copyWith(
    // Les tailles de texte viennent de Typography (base.textTheme n'en a pas encore) : sans cela,
    // agrandir le texte en arabe (fontSizeFactor) provoque l'erreur « fontSize != null ».
    textTheme: Typography.material2021(platform: TargetPlatform.android)
        .englishLike
        .merge(base.textTheme)
        .apply(bodyColor: Couleurs.encre, displayColor: Couleurs.encre, fontSizeFactor: echelle),
    appBarTheme: const AppBarTheme(
      backgroundColor: Couleurs.fond,
      foregroundColor: Couleurs.encre,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(fontSize: 20, fontWeight: FontWeight.w600, color: Couleurs.encre),
    ),
    // Grands boutons : l'application est faite pour des agriculteurs peu habitués au numérique
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size.fromHeight(54),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size.fromHeight(54),
        foregroundColor: Couleurs.encre,
        side: const BorderSide(color: Couleurs.trait, width: 1.5),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w500),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Couleurs.trait)),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Couleurs.trait)),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Couleurs.bleu, width: 2)),
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14), side: const BorderSide(color: Couleurs.trait)),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.white,
      indicatorColor: Couleurs.olivePale,
      height: 70,
      labelTextStyle: WidgetStateProperty.all(const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500)),
    ),
    snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
  );
}
