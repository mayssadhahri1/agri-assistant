// F1 à F4 : le fil d'une conversation avec l'assistant.
// Question écrite (réponse en direct, étape par étape) ou à voix haute, avec 0 à 3 photos.
import 'dart:async';
import 'dart:io';

import 'package:audioplayers/audioplayers.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

import '../../core/api.dart';
import '../../core/hors_ligne.dart';
import '../../core/i18n.dart';
import '../../core/modeles.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../widgets/communs.dart';
import 'bulle.dart';

class FilConversation extends StatefulWidget {
  final int? conversationId; // null = nouvelle conversation, créée à la première question
  final int? parcelleId;
  final ValueChanged<int>? conversationCreee;
  const FilConversation({super.key, this.conversationId, this.parcelleId, this.conversationCreee});

  @override
  State<FilConversation> createState() => _FilConversationState();
}

/// Une étape de l'agent pendant la réponse en direct.
class _Etape {
  final String outil;
  bool? succes;
  String? detail;
  _Etape(this.outil);
}

class _FilConversationState extends State<FilConversation> {
  final _texte = TextEditingController();
  final _defilement = ScrollController();
  final _enregistreur = AudioRecorder();
  final _lecteur = AudioPlayer();

  int? _conversationId;
  List<Message> _messages = [];
  bool _chargement = false;
  ErreurApi? _erreur;

  // Question en cours d'envoi
  final List<String> _photos = []; // chemins locaux des photos choisies
  bool _envoi = false;
  bool _vocal = false;
  String? _questionEnvoyee;
  List<String> _photosEnvoyees = [];
  final List<_Etape> _etapes = [];
  int _jetons = 0;
  bool _enregistre = false; // micro en cours
  List<String> _aReprendre = [];

  // Lecture vocale
  int? _enLecture;
  int? _chargementAudio;
  StreamSubscription<void>? _finLecture;

  HorsLigne? _horsLigne;
  int _enAttenteAvant = 0;

  @override
  void initState() {
    super.initState();
    _conversationId = widget.conversationId;
    _finLecture = _lecteur.onPlayerComplete.listen((_) => setState(() => _enLecture = null));
  }

  /// Questions de cette conversation qui attendent le réseau
  List<QuestionEnAttente> get _enAttente =>
      _horsLigne?.pour(conversationId: _conversationId, parcelleId: widget.parcelleId) ?? [];

  /// La file d'attente a changé : si une de nos questions est partie, on recharge le fil.
  void _fileChangee() {
    final maintenant = _enAttente.length;
    if (maintenant < _enAttenteAvant) {
      // une nouvelle conversation a pu être créée pendant l'envoi
      _conversationId ??= _horsLigne!.dernierEnvoi?.conversationId;
      if (_conversationId != null) {
        widget.conversationCreee?.call(_conversationId!);
        _charger();
      }
    }
    _enAttenteAvant = maintenant;
    if (mounted) setState(() {});
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_horsLigne == null) {
      _horsLigne = SessionScope.of(context).horsLigne..addListener(_fileChangee);
      _enAttenteAvant = _enAttente.length;
    }
    if (_conversationId != null && _messages.isEmpty && !_chargement && _erreur == null) _charger();
  }

  @override
  void dispose() {
    _horsLigne?.removeListener(_fileChangee);
    _texte.dispose();
    _defilement.dispose();
    _enregistreur.dispose();
    _finLecture?.cancel();
    _lecteur.dispose();
    super.dispose();
  }

  Api get _api => SessionScope.of(context).api;

  Future<void> _charger() async {
    setState(() => _chargement = true);
    try {
      final c = await _api.get('/conversations/$_conversationId');
      setState(() {
        _messages = [for (final m in c['messages']) Message.depuisJson(m)];
        _erreur = null;
      });
      _allerEnBas();
    } on ErreurApi catch (e) {
      setState(() => _erreur = e);
    } finally {
      if (mounted) setState(() => _chargement = false);
    }
  }

  void _allerEnBas() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_defilement.hasClients) {
        _defilement.animateTo(_defilement.position.maxScrollExtent + 200,
            duration: const Duration(milliseconds: 300), curve: Curves.easeOut);
      }
    });
  }

  /// Crée la conversation (liée à la parcelle) au moment de la première question.
  Future<int> _conversation() async {
    if (_conversationId != null) return _conversationId!;
    final c = await _api.post('/conversations', {'parcelle_id': widget.parcelleId});
    _conversationId = c['id'] as int;
    widget.conversationCreee?.call(_conversationId!);
    return _conversationId!;
  }

  // ------------------------------------------------------------------ photos
  Future<void> _ajouterPhoto() async {
    if (_photos.length >= 3) {
      _message(context.t('max_photos'));
      return;
    }
    final source = await showModalBottomSheet<ImageSource>(
      context: context,
      showDragHandle: true,
      builder: (feuille) => SafeArea(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          ListTile(
            leading: const Icon(Icons.photo_camera_outlined),
            title: Text(context.t('appareil_photo')),
            onTap: () => Navigator.pop(feuille, ImageSource.camera),
          ),
          ListTile(
            leading: const Icon(Icons.photo_library_outlined),
            title: Text(context.t('galerie')),
            onTap: () => Navigator.pop(feuille, ImageSource.gallery),
          ),
          const SizedBox(height: 12),
        ]),
      ),
    );
    if (source == null) return;
    // Photo réduite à 1600 px : envoi plus rapide, assez précise pour le modèle
    final photo = await ImagePicker().pickImage(source: source, maxWidth: 1600, maxHeight: 1600, imageQuality: 85);
    if (photo != null) setState(() => _photos.add(photo.path));
  }

  // ------------------------------------------------------------------ question écrite (réponse en direct)
  Future<void> _envoyerTexte([String? texteImpose]) async {
    final texte = (texteImpose ?? _texte.text).trim();
    if (texte.isEmpty || _envoi) return;
    FocusScope.of(context).unfocus();
    _debutEnvoi(texte, vocal: false);
    try {
      final id = await _conversation();
      await for (final ev in _api.flux('/conversations/$id/messages/flux', {'question': texte}, {'photos': _photosEnvoyees})) {
        if (!mounted) return;
        switch (ev['type']) {
          case 'outil':
            setState(() {
              final e = _etape('${ev['outil']}');
              e.succes = ev['succes'] == true;
              e.detail = ev['resultat'];
            });
          case 'outil_debut':
            setState(() => _etape('${ev['outil']}'));
          case 'generation':
            setState(() => _jetons = (ev['jetons'] as num).toInt());
          case 'fin':
            _finEnvoi(ResultatQuestion.depuisJson(ev['resultat']));
          case 'erreur':
            throw ErreurApi((ev['code'] as num?)?.toInt() ?? 500, '${ev['detail']}');
        }
      }
    } on ErreurApi catch (e) {
      _echecEnvoi(e);
    }
  }

  _Etape _etape(String outil) {
    for (final e in _etapes) {
      if (e.outil == outil) return e;
    }
    final e = _Etape(outil);
    _etapes.add(e);
    return e;
  }

  // ------------------------------------------------------------------ question à voix haute
  Future<void> _micro() async {
    if (_envoi) return;
    if (_enregistre) {
      final chemin = await _enregistreur.stop();
      setState(() => _enregistre = false);
      if (chemin != null) await _envoyerVocal(chemin);
      return;
    }
    if (!await _enregistreur.hasPermission()) {
      if (mounted) _message(context.t('micro_refuse'));
      return;
    }
    final dossier = await getTemporaryDirectory();
    await _enregistreur.start(const RecordConfig(encoder: AudioEncoder.aacLc, sampleRate: 16000, numChannels: 1),
        path: '${dossier.path}/question_${DateTime.now().millisecondsSinceEpoch}.m4a');
    setState(() => _enregistre = true);
  }

  Future<void> _envoyerVocal(String cheminAudio) async {
    _debutEnvoi('', vocal: true);
    try {
      final id = await _conversation();
      final r = await _api.envoyerFichiers('/conversations/$id/messages/vocal', {},
          {'audio': [cheminAudio], 'photos': _photosEnvoyees});
      if (mounted) _finEnvoi(ResultatQuestion.depuisJson(r));
    } on ErreurApi catch (e) {
      _echecEnvoi(e, audio: cheminAudio);
    }
  }

  // ------------------------------------------------------------------ étapes communes de l'envoi
  void _debutEnvoi(String texte, {required bool vocal}) {
    setState(() {
      _envoi = true;
      _vocal = vocal;
      _questionEnvoyee = texte;
      _photosEnvoyees = List.of(_photos);
      _photos.clear();
      _texte.clear();
      _etapes.clear();
      _jetons = 0;
      _erreur = null;
      _aReprendre = [];
    });
    _allerEnBas();
  }

  void _finEnvoi(ResultatQuestion r) {
    setState(() {
      _messages.add(r.question);
      if (r.reponse != null) _messages.add(r.reponse!);
      _aReprendre = r.photosAReprendre;
      if (r.reponse == null && r.erreurAssistant != null) {
        _erreur = ErreurApi(0, 'reponse_impossible', technique: r.erreurAssistant);
      }
      _envoi = false;
      _questionEnvoyee = null;
    });
    _allerEnBas();
  }

  void _echecEnvoi(ErreurApi e, {String? audio}) {
    if (!mounted) return;
    if (e.statut == 0) {
      // Pas de réseau : la question attend sur le téléphone et partira toute seule au retour du réseau
      _mettreEnAttente(audio);
      return;
    }
    setState(() {
      _envoi = false;
      _erreur = e;
      // la question n'est pas perdue : on la remet dans la zone de saisie
      if (!_vocal && _questionEnvoyee != null) _texte.text = _questionEnvoyee!;
      _photos
        ..clear()
        ..addAll(_photosEnvoyees);
      _questionEnvoyee = null;
    });
  }

  Future<void> _mettreEnAttente(String? audio) async {
    final texte = _questionEnvoyee ?? '';
    final photos = List.of(_photosEnvoyees);
    await _horsLigne!.ajouter(
      conversationId: _conversationId, parcelleId: widget.parcelleId, texte: texte, audio: audio, photos: photos);
    if (!mounted) return;
    setState(() {
      _envoi = false;
      _questionEnvoyee = null;
      _photosEnvoyees = [];
      _enAttenteAvant = _enAttente.length;
    });
    _allerEnBas();
  }

  // ------------------------------------------------------------------ écouter une réponse (F4)
  Future<void> _ecouter(Message m) async {
    if (_enLecture == m.id) {
      await _lecteur.stop();
      setState(() => _enLecture = null);
      return;
    }
    setState(() => _chargementAudio = m.id);
    try {
      final octets = await _api.octets('/conversations/${m.conversationId}/messages/${m.id}/audio');
      final fichier = File('${(await getTemporaryDirectory()).path}/reponse_${m.id}.mp3');
      await fichier.writeAsBytes(octets);
      await _lecteur.stop();
      await _lecteur.play(DeviceFileSource(fichier.path));
      if (mounted) setState(() => _enLecture = m.id);
    } on ErreurApi catch (e) {
      if (mounted) _message(context.t(e.message));
    } finally {
      if (mounted) setState(() => _chargementAudio = null);
    }
  }

  // ------------------------------------------------------------------ avis (F7)
  Future<void> _avis(Message m, bool utile) async {
    String? commentaire;
    if (!utile) {
      commentaire = await _demanderCommentaire();
      if (commentaire == null) return; // annulé
    }
    try {
      await _api.post('/conversations/${m.conversationId}/messages/${m.id}/avis',
          {'utile': utile, 'commentaire': commentaire});
      setState(() => m.avisUtile = utile);
      if (mounted) _message(context.t('merci_avis'));
    } on ErreurApi catch (e) {
      if (mounted) _message(context.t(e.message));
    }
  }

  Future<String?> _demanderCommentaire() {
    final champ = TextEditingController();
    return showDialog<String>(
      context: context,
      builder: (dialogue) => AlertDialog(
        title: Text(context.t('avis_negatif_titre')),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(context.t('avis_negatif_aide'), style: const TextStyle(color: Couleurs.encre2)),
          const SizedBox(height: 12),
          TextField(controller: champ, maxLines: 3, autofocus: true),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogue), child: Text(context.t('annuler'))),
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(0, 44)),
            onPressed: () => Navigator.pop(dialogue, champ.text.trim()),
            child: Text(context.t('envoyer')),
          ),
        ],
      ),
    );
  }

  void _message(String texte) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(texte)));

  // ------------------------------------------------------------------ affichage
  @override
  Widget build(BuildContext context) {
    return Column(children: [
      Expanded(child: _fil(context)),
      _saisie(context),
    ]);
  }

  Widget _fil(BuildContext context) {
    if (_chargement) return const Center(child: CircularProgressIndicator());
    final vide = _messages.isEmpty && !_envoi && _enAttente.isEmpty;
    return ListView(controller: _defilement, padding: const EdgeInsets.fromLTRB(14, 8, 14, 16), children: [
      if (vide) _accueil(context),
      for (final m in _messages)
        Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: m.estReponse
              ? BulleReponse(
                  message: m,
                  enLecture: _enLecture == m.id,
                  chargementAudio: _chargementAudio == m.id,
                  onEcouter: () => _ecouter(m),
                  onAvis: (utile) => _avis(m, utile),
                )
              : BulleQuestion(texte: m.contenu, photos: m.photos),
        ),
      if (_envoi) ...[
        if (_questionEnvoyee != null && (_questionEnvoyee!.isNotEmpty || _photosEnvoyees.isNotEmpty))
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: BulleQuestion(texte: _questionEnvoyee!, photos: _photosEnvoyees, locales: true),
          ),
        _attente(context),
      ],
      for (final q in _enAttente)
        Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
            BulleQuestion(texte: q.audio != null && q.texte.isEmpty ? '🎤' : q.texte, photos: q.photos, locales: true),
            const SizedBox(height: 4),
            Row(mainAxisSize: MainAxisSize.min, children: [
              const Icon(Icons.schedule, size: 15, color: Couleurs.attention),
              const SizedBox(width: 4),
              Text(context.t('en_attente_reseau'), style: const TextStyle(fontSize: 12.5, color: Couleurs.attention)),
            ]),
          ]),
        ),
      for (final p in _aReprendre)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: BandeauErreur('photos_a_reprendre', technique: p),
        ),
      if (_erreur != null) BandeauErreur(_erreur!.message, technique: _erreur!.technique),
    ]);
  }

  /// Écran d'accueil d'une conversation vide : explication et exemples de questions.
  Widget _accueil(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(8, 24, 8, 8),
      child: Column(children: [
        const Logo(taille: 60),
        const SizedBox(height: 16),
        Text(context.t('accueil_assistant'), textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 16, color: Couleurs.encre2, height: 1.45)),
        const SizedBox(height: 20),
        for (final cle in ['exemple_1', 'exemple_2', 'exemple_3'])
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: OutlinedButton(
              style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48), alignment: AlignmentDirectional.centerStart),
              onPressed: () => _envoyerTexte(context.t(cle)),
              child: Text(context.t(cle), style: const TextStyle(fontSize: 14.5)),
            ),
          ),
      ]),
    );
  }

  /// Pendant la réponse : les étapes de l'agent en direct (historique, météo, documents, VLM).
  Widget _attente(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2.2)),
            const SizedBox(width: 10),
            Expanded(child: Text(context.t(_vocal ? 'ecoute_question' : 'reflexion'),
                style: const TextStyle(fontWeight: FontWeight.w600))),
          ]),
          if (_etapes.isNotEmpty) const SizedBox(height: 12),
          for (final e in _etapes)
            LigneOutil(
              outil: e.outil,
              succes: e.succes,
              detail: e.outil == 'vlm' && e.succes == null && _jetons > 0
                  ? '${context.t('redaction')} : $_jetons ${context.t('mots')}'
                  : e.detail,
            ),
        ]),
      ),
    );
  }

  /// Zone du bas : photos choisies, bouton photo, texte, micro, envoyer.
  Widget _saisie(BuildContext context) {
    final aDuTexte = _texte.text.trim().isNotEmpty;
    return Material(
      color: Colors.white,
      elevation: 8,
      shadowColor: Colors.black26,
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(8, 8, 8, 8),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            if (_photos.isNotEmpty)
              SizedBox(
                height: 76,
                child: ListView(scrollDirection: Axis.horizontal, children: [
                  for (var i = 0; i < _photos.length; i++)
                    Padding(
                      padding: const EdgeInsetsDirectional.only(end: 8, bottom: 8),
                      child: Stack(children: [
                        ClipRRect(borderRadius: BorderRadius.circular(10),
                            child: Image.file(File(_photos[i]), width: 68, height: 68, fit: BoxFit.cover)),
                        PositionedDirectional(
                          top: 2,
                          end: 2,
                          child: InkWell(
                            onTap: () => setState(() => _photos.removeAt(i)),
                            child: const CircleAvatar(radius: 11, backgroundColor: Colors.black54,
                                child: Icon(Icons.close, size: 14, color: Colors.white)),
                          ),
                        ),
                      ]),
                    ),
                ]),
              ),
            if (_enregistre)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Row(children: [
                  const Icon(Icons.fiber_manual_record, color: Couleurs.critique, size: 14),
                  const SizedBox(width: 8),
                  Text(context.t('enregistrement'), style: const TextStyle(color: Couleurs.critique)),
                ]),
              ),
            Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
              IconButton.filledTonal(
                tooltip: context.t('photo'),
                onPressed: _envoi || _enregistre ? null : _ajouterPhoto,
                icon: const Icon(Icons.add_a_photo_outlined),
                style: IconButton.styleFrom(minimumSize: const Size(48, 48)),
              ),
              const SizedBox(width: 6),
              Expanded(
                child: TextField(
                  controller: _texte,
                  enabled: !_envoi && !_enregistre,
                  minLines: 1,
                  maxLines: 5,
                  textCapitalization: TextCapitalization.sentences,
                  onChanged: (_) => setState(() {}),
                  decoration: InputDecoration(
                    hintText: context.t('poser_question'),
                    filled: true,
                    fillColor: Couleurs.fond,
                    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                    border: OutlineInputBorder(borderRadius: BorderRadius.circular(24), borderSide: BorderSide.none),
                    enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(24), borderSide: BorderSide.none),
                    focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(24),
                        borderSide: const BorderSide(color: Couleurs.bleu, width: 1.5)),
                  ),
                ),
              ),
              const SizedBox(width: 6),
              // Texte écrit -> bouton envoyer ; sinon -> micro (question à voix haute)
              IconButton.filled(
                tooltip: aDuTexte ? context.t('envoyer') : context.t('enregistrement'),
                onPressed: _envoi ? null : (aDuTexte ? _envoyerTexte : _micro),
                style: IconButton.styleFrom(
                  minimumSize: const Size(48, 48),
                  backgroundColor: _enregistre ? Couleurs.critique : Couleurs.olive,
                ),
                icon: Icon(aDuTexte ? Icons.send : (_enregistre ? Icons.stop : Icons.mic)),
              ),
            ]),
          ]),
        ),
      ),
    );
  }
}
