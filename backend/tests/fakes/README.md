# Faux services pour les tests

Ces modules remplacent les bibliothèques lourdes pendant `pytest` (pas de téléchargement, pas de GPU) :
`chromadb` (base vectorielle en mémoire), `sentence_transformers` (embeddings « sac de mots »),
`transformers` (classifieur de maladies), `faster_whisper` (transcription), `edge_tts` (lecture vocale).
Ils sont mis en premier dans `sys.path` par `conftest.py`. Le vrai code du projet tourne au-dessus.
