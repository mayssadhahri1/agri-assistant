// Petits éléments réutilisés sur plusieurs écrans.
import 'package:material_ui/material_ui.dart';

import '../core/i18n.dart';
import '../core/theme.dart';

/// Logo de l'application : feuille d'olivier stylisée dans un carré vert.
class Logo extends StatelessWidget {
  final double taille;
  const Logo({super.key, this.taille = 56});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: taille,
      height: taille,
      decoration: BoxDecoration(color: const Color(0xFF2F4A22), borderRadius: BorderRadius.circular(taille * 0.22)),
      child: Stack(alignment: Alignment.center, children: [
        Icon(Icons.eco_rounded, color: const Color(0xFFDCE6CF), size: taille * 0.58),
        PositionedDirectional(
          bottom: taille * 0.16,
          start: taille * 0.18,
          child: Container(
            width: taille * 0.17,
            height: taille * 0.17,
            decoration: const BoxDecoration(color: Color(0xFF5B8FD6), shape: BoxShape.circle),
          ),
        ),
      ]),
    );
  }
}

/// Bandeau d'erreur rouge (message déjà traduit ou clé de traduction).
class BandeauErreur extends StatelessWidget {
  final String message;
  final String? technique; // détail technique en petit (adresse du serveur, cause)
  const BandeauErreur(this.message, {super.key, this.technique});

  @override
  Widget build(BuildContext context) {
    final texte = context.t(message);
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Couleurs.critiquePale,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Couleurs.critique.withValues(alpha: 0.25)),
      ),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Icon(Icons.error_outline, color: Couleurs.critique, size: 20),
        const SizedBox(width: 10),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(texte, style: const TextStyle(color: Couleurs.critique)),
            if (technique != null) ...[
              const SizedBox(height: 4),
              Text(technique!, textDirection: TextDirection.ltr,
                  style: TextStyle(fontSize: 12, color: Couleurs.critique.withValues(alpha: 0.8))),
            ],
          ]),
        ),
      ]),
    );
  }
}

/// Bouton principal avec une roue de chargement pendant l'envoi.
class BoutonPrincipal extends StatelessWidget {
  final String texte;
  final bool chargement;
  final VoidCallback? onPressed;
  const BoutonPrincipal({super.key, required this.texte, this.chargement = false, this.onPressed});

  @override
  Widget build(BuildContext context) {
    return FilledButton(
      onPressed: chargement ? null : onPressed,
      child: chargement
          ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white))
          : Text(texte),
    );
  }
}

/// Choix de la langue (Français / العربية) en deux boutons.
class ChoixLangue extends StatelessWidget {
  final String valeur;
  final ValueChanged<String> changer;
  const ChoixLangue({super.key, required this.valeur, required this.changer});

  @override
  Widget build(BuildContext context) {
    return SegmentedButton<String>(
      segments: [
        ButtonSegment(value: 'fr', label: Text(context.t('francais'))),
        ButtonSegment(value: 'ar', label: Text(context.t('arabe'))),
      ],
      selected: {valeur},
      showSelectedIcon: false,
      onSelectionChanged: (s) => changer(s.first),
    );
  }
}
