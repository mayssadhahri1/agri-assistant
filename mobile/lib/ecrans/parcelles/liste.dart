// F5 : liste des parcelles de l'agriculteur.
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/i18n.dart';
import '../../core/modeles.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/communs.dart';
import 'detail.dart';
import 'formulaire.dart';

class ListeParcelles extends StatefulWidget {
  const ListeParcelles({super.key});

  @override
  State<ListeParcelles> createState() => _ListeParcellesState();
}

class _ListeParcellesState extends State<ListeParcelles> {
  List<Parcelle>? _parcelles;
  ErreurApi? _erreur;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_parcelles == null && _erreur == null) _charger();
  }

  Future<void> _charger() async {
    try {
      final liste = await SessionScope.of(context).api.get('/parcelles') as List;
      setState(() {
        _parcelles = [for (final p in liste) Parcelle.depuisJson(p)];
        _erreur = null;
      });
    } on ErreurApi catch (e) {
      setState(() => _erreur = e);
    }
  }

  Future<void> _ouvrir(Widget ecran) async {
    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ecran));
    _charger(); // au retour : la liste est à jour (ajout, modification, suppression)
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(context.t('mes_parcelles'))),
      floatingActionButton: (_parcelles?.isNotEmpty ?? false)
          ? FloatingActionButton.extended(
              onPressed: () => _ouvrir(const FormulaireParcelle()),
              icon: const Icon(Icons.add),
              label: Text(context.t('ajouter_parcelle')),
            )
          : null,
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
    if (_parcelles == null) return const Center(child: CircularProgressIndicator());
    if (_parcelles!.isEmpty) {
      // Écran vide : on invite à créer la première parcelle
      return ListView(padding: const EdgeInsets.all(28), children: [
        const SizedBox(height: 40),
        Container(
          width: 84,
          height: 84,
          alignment: Alignment.center,
          decoration: const BoxDecoration(color: Couleurs.olivePale, shape: BoxShape.circle),
          child: const Icon(Icons.landscape_outlined, size: 42, color: Couleurs.olive),
        ),
        const SizedBox(height: 20),
        Text(context.t('aucune_parcelle'), textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
        const SizedBox(height: 8),
        Text(context.t('aucune_parcelle_aide'), textAlign: TextAlign.center,
            style: const TextStyle(color: Couleurs.encre2, height: 1.4)),
        const SizedBox(height: 28),
        FilledButton.icon(
          onPressed: () => _ouvrir(const FormulaireParcelle()),
          icon: const Icon(Icons.add),
          label: Text(context.t('ajouter_parcelle')),
        ),
      ]);
    }
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 96),
      itemCount: _parcelles!.length,
      separatorBuilder: (_, _) => const SizedBox(height: 12),
      itemBuilder: (_, i) => CarteParcelle(parcelle: _parcelles![i], onTap: () => _ouvrir(DetailParcelle(parcelle: _parcelles![i]))),
    );
  }
}

/// Une parcelle dans la liste : icône de la culture, nom, surface, GPS.
class CarteParcelle extends StatelessWidget {
  final Parcelle parcelle;
  final VoidCallback onTap;
  const CarteParcelle({super.key, required this.parcelle, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final (couleur, icone) = apparenceCulture[parcelle.culture]!;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(children: [
            Container(
              width: 52,
              height: 52,
              decoration: BoxDecoration(color: couleur.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(14)),
              child: Icon(icone, color: couleur, size: 28),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(parcelle.nom, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
                const SizedBox(height: 4),
                Wrap(spacing: 10, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
                  Text(context.t('c_${parcelle.culture}'), style: const TextStyle(color: Couleurs.encre2)),
                  if (parcelle.surfaceHa != null)
                    Text('${parcelle.surfaceHa} ${context.t('ha')}', style: const TextStyle(color: Couleurs.encre2)),
                  Row(mainAxisSize: MainAxisSize.min, children: [
                    Icon(parcelle.localisee ? Icons.location_on : Icons.location_off_outlined, size: 15,
                        color: parcelle.localisee ? Couleurs.bon : Couleurs.encre2),
                    const SizedBox(width: 3),
                    Text(context.t(parcelle.localisee ? 'localisee' : 'non_localisee'),
                        style: TextStyle(fontSize: 13, color: parcelle.localisee ? Couleurs.bon : Couleurs.encre2)),
                  ]),
                ]),
              ]),
            ),
            const Icon(Icons.chevron_right, color: Couleurs.encre2),
          ]),
        ),
      ),
    );
  }
}
