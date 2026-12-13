// Tests de base : les textes existent dans les deux langues.
import 'package:agri_assistant/core/i18n.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:agri_assistant/core/theme.dart';

void main() {
  // Le thème arabe (texte un peu plus grand) ne doit pas planter (erreur « fontSize != null »)
  test('thème arabe : texte agrandi sans erreur', () {
    final fr = themeApplication('fr').textTheme.bodyMedium!.fontSize!;
    final ar = themeApplication('ar').textTheme.bodyMedium!.fontSize!;
    expect(ar, greaterThan(fr));
  });

  test('les textes de connexion existent en français et en arabe', () {
    expect(traduire('fr', 'se_connecter'), 'Se connecter');
    expect(traduire('ar', 'se_connecter'), 'دخول');
    expect(traduire('ar', 'cle_inconnue'), 'cle_inconnue');
  });
}
