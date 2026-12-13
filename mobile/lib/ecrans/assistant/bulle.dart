// Un message du fil : question de l'agriculteur ou réponse de l'assistant
// (diagnostic, confiance, sources, étapes de l'agent, avis, lecture vocale, vérification par un expert).
import 'dart:io';

import 'package:material_ui/material_ui.dart';

import '../../core/i18n.dart';
import '../../core/modeles.dart';
import '../../core/session.dart';
import '../../core/theme.dart';

class BulleQuestion extends StatelessWidget {
  final String texte;
  final List<String> photos; // adresses /uploads/... ou chemins locaux (pendant l'envoi)
  final bool locales;
  const BulleQuestion({super.key, required this.texte, this.photos = const [], this.locales = false});

  @override
  Widget build(BuildContext context) {
    final api = SessionScope.of(context).api;
    return Align(
      alignment: AlignmentDirectional.centerEnd,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.82),
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: const BoxDecoration(
            color: Couleurs.olive,
            borderRadius: BorderRadiusDirectional.only(
              topStart: Radius.circular(18), topEnd: Radius.circular(18),
              bottomStart: Radius.circular(18), bottomEnd: Radius.circular(4),
            ),
          ),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            if (photos.isNotEmpty) ...[
              Wrap(spacing: 6, runSpacing: 6, children: [
                for (final p in photos)
                  ClipRRect(
                    borderRadius: BorderRadius.circular(10),
                    child: locales
                        ? Image.file(File(p), width: 92, height: 92, fit: BoxFit.cover)
                        : Image.network(api.urlFichier(p), width: 92, height: 92, fit: BoxFit.cover,
                            errorBuilder: (_, _, _) => Container(width: 92, height: 92, color: Couleurs.oliveFonce,
                                child: const Icon(Icons.broken_image_outlined, color: Colors.white70))),
                  ),
              ]),
              if (texte.isNotEmpty) const SizedBox(height: 8),
            ],
            if (texte.isNotEmpty)
              Text(texte, style: const TextStyle(color: Colors.white, fontSize: 15.5, height: 1.4)),
          ]),
        ),
      ),
    );
  }
}

class BulleReponse extends StatelessWidget {
  final Message message;
  final bool enLecture; // la lecture vocale de ce message est en cours
  final bool chargementAudio;
  final VoidCallback onEcouter;
  final void Function(bool utile) onAvis;
  const BulleReponse({
    super.key,
    required this.message,
    required this.enLecture,
    required this.chargementAudio,
    required this.onEcouter,
    required this.onAvis,
  });

  @override
  Widget build(BuildContext context) {
    final m = message;
    final douteuse = m.confiance != null && m.confiance! < 0.5;
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 12, 14, 6),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          // En-tête : assistant, diagnostic, confiance
          Row(children: [
            const CircleAvatar(radius: 14, backgroundColor: Couleurs.olivePale, child: Icon(Icons.eco, size: 16, color: Couleurs.olive)),
            const SizedBox(width: 8),
            Text(context.t('assistant_titre'), style: const TextStyle(fontWeight: FontWeight.w600)),
            const Spacer(),
            if (m.confiance != null)
              _Pastille(
                texte: '${context.t('confiance')} ${(m.confiance! * 100).round()} %',
                fond: douteuse ? Couleurs.attentionPale : Couleurs.fond,
                couleur: douteuse ? Couleurs.attention : Couleurs.encre2,
              ),
          ]),
          if (m.diagnostic != null) ...[
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              decoration: BoxDecoration(color: const Color(0xFFE6EEF9), borderRadius: BorderRadius.circular(10)),
              child: Row(children: [
                const Icon(Icons.medical_information_outlined, color: Couleurs.bleu, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text('${context.t('diagnostic')} : ${m.diagnostic}',
                      style: const TextStyle(color: Couleurs.bleu, fontWeight: FontWeight.w600)),
                ),
              ]),
            ),
          ],
          // Vérification par un expert (F7)
          if (m.statutExpert != null) ...[const SizedBox(height: 10), _EtatExpert(m)],
          const SizedBox(height: 10),
          SelectableText(m.contenu, style: const TextStyle(fontSize: 15, height: 1.5)),
          if (m.outils.isNotEmpty || m.sources.isNotEmpty) ...[
            const SizedBox(height: 4),
            Theme(
              data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
              child: Column(children: [
                if (m.sources.isNotEmpty)
                  ExpansionTile(
                    tilePadding: EdgeInsets.zero,
                    leading: const Icon(Icons.menu_book_outlined, size: 20),
                    title: Text('${context.t('sources')} (${m.sources.length})', style: const TextStyle(fontSize: 14)),
                    children: [
                      for (final s in m.sources)
                        Container(
                          width: double.infinity,
                          margin: const EdgeInsets.only(bottom: 8),
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(color: Couleurs.fond, borderRadius: BorderRadius.circular(10)),
                          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            Text('${s.document ?? ''}${s.page != null ? ' · p. ${s.page}' : ''}',
                                style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                            if (s.extrait != null)
                              Text(s.extrait!, maxLines: 4, overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 13, color: Couleurs.encre2)),
                          ]),
                        ),
                    ],
                  ),
                if (m.outils.isNotEmpty)
                  ExpansionTile(
                    tilePadding: EdgeInsets.zero,
                    leading: const Icon(Icons.fact_check_outlined, size: 20),
                    title: Text(context.t('etapes_agent'), style: const TextStyle(fontSize: 14)),
                    children: [for (final o in m.outils) LigneOutil(outil: o.outil, succes: o.succes, detail: o.resultat)],
                  ),
              ]),
            ),
          ],
          // Actions : écouter, avis utile / pas utile
          const Divider(color: Couleurs.trait),
          Row(children: [
            TextButton.icon(
              onPressed: chargementAudio ? null : onEcouter,
              icon: chargementAudio
                  ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                  : Icon(enLecture ? Icons.stop_circle_outlined : Icons.volume_up_outlined),
              label: Text(context.t(enLecture ? 'arreter' : 'ecouter')),
            ),
            const Spacer(),
            _BoutonAvis(actif: m.avisUtile == true, utile: true, onTap: () => onAvis(true)),
            const SizedBox(width: 4),
            _BoutonAvis(actif: m.avisUtile == false, utile: false, onTap: () => onAvis(false)),
          ]),
        ]),
      ),
    );
  }
}

/// Une étape de l'agent : icône, nom de l'outil, résultat.
class LigneOutil extends StatelessWidget {
  final String outil;
  final bool? succes; // null = en cours
  final String? detail;
  const LigneOutil({super.key, required this.outil, this.succes, this.detail});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SizedBox(
          width: 20,
          height: 20,
          child: succes == null
              ? const Padding(padding: EdgeInsets.all(2), child: CircularProgressIndicator(strokeWidth: 2))
              : Icon(succes! ? Icons.check_circle : Icons.error_outline, size: 20,
                  color: succes! ? Couleurs.bon : Couleurs.critique),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(context.t('e_$outil'), style: const TextStyle(fontWeight: FontWeight.w500)),
            if (detail != null && detail!.isNotEmpty)
              Text(detail!, maxLines: 2, overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 12.5, color: Couleurs.encre2)),
          ]),
        ),
      ]),
    );
  }
}

class _EtatExpert extends StatelessWidget {
  final Message m;
  const _EtatExpert(this.m);

  @override
  Widget build(BuildContext context) {
    final (cle, fond, couleur, icone) = switch (m.statutExpert) {
      'valide' => ('verifie_expert', const Color(0xFFE5F3EA), Couleurs.bon, Icons.verified_outlined),
      'corrige' => ('corrige_expert', const Color(0xFFE5F3EA), Couleurs.bon, Icons.edit_note),
      'rejete' => ('rejete_expert', Couleurs.critiquePale, Couleurs.critique, Icons.report_outlined),
      _ => ('en_verification', Couleurs.attentionPale, Couleurs.attention, Icons.hourglass_top),
    };
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(color: fond, borderRadius: BorderRadius.circular(10)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Icon(icone, size: 18, color: couleur),
          const SizedBox(width: 8),
          Expanded(
            child: Text('${context.t(cle)}${m.expertNom != null ? ' (${m.expertNom})' : ''}',
                style: TextStyle(color: couleur, fontWeight: FontWeight.w600)),
          ),
        ]),
        // La correction de l'expert est la bonne réponse : on la montre en premier
        if (m.correction != null && m.statutExpert == 'corrige') ...[
          const SizedBox(height: 6),
          Text(m.correction!, style: const TextStyle(height: 1.45)),
        ],
      ]),
    );
  }
}

class _Pastille extends StatelessWidget {
  final String texte;
  final Color fond, couleur;
  const _Pastille({required this.texte, required this.fond, required this.couleur});

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(color: fond, borderRadius: BorderRadius.circular(20)),
        child: Text(texte, style: TextStyle(fontSize: 12, color: couleur, fontWeight: FontWeight.w500)),
      );
}

class _BoutonAvis extends StatelessWidget {
  final bool actif, utile;
  final VoidCallback onTap;
  const _BoutonAvis({required this.actif, required this.utile, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final couleur = utile ? Couleurs.bon : Couleurs.critique;
    return IconButton(
      tooltip: context.t(utile ? 'utile' : 'pas_utile'),
      onPressed: onTap,
      style: IconButton.styleFrom(backgroundColor: actif ? couleur.withValues(alpha: 0.12) : null),
      icon: Icon(
        utile ? (actif ? Icons.thumb_up : Icons.thumb_up_outlined) : (actif ? Icons.thumb_down : Icons.thumb_down_outlined),
        color: actif ? couleur : Couleurs.encre2,
      ),
    );
  }
}
