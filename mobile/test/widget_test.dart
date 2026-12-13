// Tests de base : les textes existent dans les deux langues.
import 'package:agri_assistant/core/i18n.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('les textes de connexion existent en français et en arabe', () {
    expect(traduire('fr', 'se_connecter'), 'Se connecter');
    expect(traduire('ar', 'se_connecter'), 'دخول');
    expect(traduire('ar', 'cle_inconnue'), 'cle_inconnue');
  });
}
