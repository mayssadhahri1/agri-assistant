"""L'assistant : questions, photos, agent LangGraph (F3), langues (F4), direct, cache, limites."""
import json
from datetime import date, timedelta

from .conftest import RESEAU, conversation, photo_jpeg, poser


def outils(reponse):
    return [o["outil"] for o in reponse["outils"]]


def test_question_simple(client, agriculteur):
    cid = conversation(client, agriculteur, culture="olivier")
    r = poser(client, agriculteur, cid, "Pourquoi les feuilles de mon olivier jaunissent ?")
    assert r.status_code == 201
    rep = r.json()["reponse"]
    assert rep["role"] == "assistant" and rep["langue"] == "fr"
    assert rep["diagnostic"] == "Carence en azote" and rep["confiance"] == 0.8
    assert outils(rep) == ["historique", "rag", "vlm"]                    # ni GPS ni photo


def test_question_en_arabe(client, agriculteur):
    cid = conversation(client, agriculteur)
    rep = poser(client, agriculteur, cid, "علاش أوراق الزيتونة صفرت؟").json()["reponse"]
    assert rep["langue"] == "ar" and rep["diagnostic"] == "نقص الآزوت"


def test_tunisien_en_lettres_latines(client, agriculteur):
    cid = conversation(client, agriculteur)
    r = poser(client, agriculteur, cid, "3lech wra9 zitouna sfaret ? chnowa na3mel ?").json()
    assert r["tunisien_latin"] is True and r["message"]["langue"] == "ar"
    assert "lettres arabes" in RESEAU.derniere_demande["messages"][-1]["content"]


def test_photos_controlees(client, agriculteur):
    cid = conversation(client, agriculteur)
    assert poser(client, agriculteur, cid, "x", [photo_jpeg()] * 4).status_code == 422          # 3 max
    r = client.post(f"/conversations/{cid}/messages", data={"question": "x"},
                    files=[("photos", ("a.jpg", b"pas une image", "image/jpeg"))], headers=agriculteur)
    assert r.status_code == 422
    sombre = photo_jpeg(couleur=(5, 5, 5))
    r = poser(client, agriculteur, cid, "Photo de nuit", [sombre]).json()
    assert r["photos_a_reprendre"]                                             # photo trop sombre signalée


def test_agent_tous_les_outils(client, agriculteur):
    cid = conversation(client, agriculteur, culture="tomate", latitude=36.4, longitude=10.6)
    rep = poser(client, agriculteur, cid, "Taches sur les feuilles ?", [photo_jpeg()]).json()["reponse"]
    assert outils(rep) == ["historique", "meteo", "maladie", "rag", "vlm"]
    maladie = next(o for o in rep["outils"] if o["outil"] == "maladie")
    assert "photo : Mildiou 75 %" in maladie["resultat"]                    # modèle d'images (renormalisé)
    assert "Météo et risques" in rep["contenu"] and "Reconnaissance sur la photo" in rep["contenu"]


def test_agent_sans_parcelle(client, agriculteur):
    cid = conversation(client, agriculteur)
    assert outils(poser(client, agriculteur, cid, "Bonjour").json()["reponse"]) == ["rag", "vlm"]


def test_agent_meteo_en_panne(client, agriculteur):
    RESEAU.meteo_en_panne = True
    cid = conversation(client, agriculteur, culture="olivier", latitude=35.0, longitude=10.0)
    rep = poser(client, agriculteur, cid, "Et la météo ?").json()["reponse"]
    meteo = next(o for o in rep["outils"] if o["outil"] == "meteo")
    assert meteo["succes"] is False and rep["role"] == "assistant"          # l'agent continue


def test_agent_utilise_historique_et_traitements(client, agriculteur):
    pid = client.post("/parcelles", json={"nom": "P", "culture": "olivier"}, headers=agriculteur).json()["id"]
    client.post(f"/parcelles/{pid}/traitements", json={"date": (date.today() - timedelta(days=14)).isoformat(),
                                                       "type": "fongicide", "produit": "cuivre"}, headers=agriculteur)
    cid = client.post("/conversations", json={"parcelle_id": pid}, headers=agriculteur).json()["id"]
    poser(client, agriculteur, cid, "Premières taches")
    rep = poser(client, agriculteur, cid, "Les taches reviennent").json()["reponse"]
    historique = rep["outils"][0]["resultat"]
    assert "Carence en azote" in historique and "il y a 14 jours" in historique and "cuivre" in historique


def test_ollama_arrete(client, agriculteur):
    RESEAU.ollama_en_panne = True
    cid = conversation(client, agriculteur)
    r = poser(client, agriculteur, cid, "Question sans réponse").json()
    assert r["reponse"] is None and "Ollama" in r["assistant_erreur"]
    assert client.get(f"/conversations/{cid}", headers=agriculteur).json()["messages"][0]["role"] == "user"


def test_confiance_basse_envoyee_a_l_expert(client, agriculteur):
    cid = conversation(client, agriculteur)
    rep = poser(client, agriculteur, cid, "J'ai un doute sur ces feuilles").json()["reponse"]
    assert rep["verification"]["motif"] == "confiance_basse"


def test_reponse_en_direct(client, agriculteur):
    cid = conversation(client, agriculteur, culture="olivier", latitude=35.8, longitude=10.6)
    with client.stream("POST", f"/conversations/{cid}/messages/flux", data={"question": "Arroser ?"},
                       headers=agriculteur) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        evenements = [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ")]
    types = [e["type"] for e in evenements]
    assert types[0] == "debut" and types[-1] == "fin" and "generation" in types
    assert [e["outil"] for e in evenements if e["type"] == "outil"] == ["historique", "meteo", "maladie", "rag", "vlm"]
    assert evenements[-1]["resultat"]["reponse"]["diagnostic"] == "Carence en azote"


def test_cache_des_reponses(client, agriculteur):
    cid = conversation(client, agriculteur)
    poser(client, agriculteur, cid, "Comment protéger les plants du froid ?")
    rep = poser(client, agriculteur, cid, "Comment protéger les plants du froid ?").json()["reponse"]
    assert RESEAU.appels_vlm == 1 and "(cache)" in rep["outils"][-1]["resultat"]


def test_limite_de_questions(client, agriculteur):
    cid = conversation(client, agriculteur)
    codes = [poser(client, agriculteur, cid, f"q{i}").status_code for i in range(11)]
    assert codes[:10] == [201] * 10 and codes[10] == 429


def test_supprimer_conversation_et_photos(client, agriculteur):
    from app.services import photos
    cid = conversation(client, agriculteur)
    r = poser(client, agriculteur, cid, "Avec photo", [photo_jpeg()]).json()
    fichier = photos.UPLOAD_DIR / r["message"]["photos"][0]["url"].removeprefix("/uploads/")
    assert fichier.exists()
    assert client.delete(f"/conversations/{cid}", headers=agriculteur).status_code == 204
    assert not fichier.exists()


def test_etat_de_l_assistant(client, agriculteur):
    e = client.get("/assistant/etat", headers=agriculteur).json()
    assert e["ollama"] and e["modele_installe"] and e["agent"] == "langgraph"
    assert e["voix_entree"] and e["voix_lecture"] and e["modele_maladies"]


def test_agent_sans_meteo_pour_une_question_de_connaissance(client, agriculteur):
    """F3 : l'agent lit la question et n'appelle que les outils utiles."""
    cid = conversation(client, agriculteur, culture="olivier", latitude=35.8, longitude=10.6)
    avant = RESEAU.appels_meteo
    rep = poser(client, agriculteur, cid, "Quelle distance entre les oliviers à la plantation ?").json()["reponse"]
    assert outils(rep) == ["historique", "rag", "vlm"] and RESEAU.appels_meteo == avant


def test_choix_de_la_meteo_selon_la_question():
    from app.services.intentions import besoin_meteo
    oui = ["Est-ce que je peux traiter demain ?", "Arroser ?", "Taches noires sur les feuilles", "هل أرش الزيتون اليوم؟",
           "متى نسقي الطماطم؟", "3lech wra9 zitouna sfaret ? chnowa na3mel ?"]
    non = ["Quelle variété de tomate choisir ?", "Combien de pieds par hectare ?", "ما هي أفضل أصناف الزيتون في صفاقس؟",
           "إرشادات الغراسة", "Il y a beaucoup de nouveau rendement"]
    assert all(besoin_meteo(q) for q in oui) and not any(besoin_meteo(q) for q in non)
    assert besoin_meteo("Quelle variété ?", avec_photo=True)   # une photo : le risque météo aide au diagnostic


def test_choix_de_la_meteo_symptomes_varies():
    from app.services.intentions import besoin_meteo
    assert all(besoin_meteo(q) for q in ["Mes olives ont des piqûres", "لماذا تصفر أوراق الزيتون؟",
                                         "جريدة النخلة تيبس", "Des toiles couvrent mes régimes"])
    assert not besoin_meteo("Je trouve que la récolte est bonne")


def test_reponse_json_coupee_reparee():
    """Réponse coupée par la limite de jetons : on garde le texte au lieu d'afficher du JSON brut."""
    from app.services.vlm import lire_json
    coupe = '{"observations": "Taches rondes", "diagnostic": "Œil de paon", "confiance": 0.8, "causes": ["Humidité", "Arbre den'
    d = lire_json(coupe)
    assert d["diagnostic"] == "Œil de paon" and d["confiance"] == 0.8 and d["causes"][0] == "Humidité"
    assert lire_json('{"diagnostic": "Mildiou"}') == {"diagnostic": "Mildiou"}
    assert lire_json("pas de json") is None


def test_consigne_sans_photo(client, agriculteur):
    """Sans photo, le modèle reçoit la consigne de ne pas parler de photo."""
    cid = conversation(client, agriculteur)
    poser(client, agriculteur, cid, "Comment tailler un jeune olivier ?")
    assert "AUCUNE photo" in RESEAU.derniere_demande["messages"][0]["content"]
    poser(client, agriculteur, cid, "Et sur cette feuille ?", [photo_jpeg()])
    assert "AUCUNE photo" not in RESEAU.derniere_demande["messages"][0]["content"]


def test_maladie_pas_de_score_avec_une_seule_classe():
    """Oranger : une seule classe dans PlantVillage (Huanglongbing) -> pas de faux « 100 % »."""
    from PIL import Image
    from app.services.maladies_image import reconnaitre
    assert reconnaitre([Image.new("RGB", (32, 32))], "agrumes") == []
    assert reconnaitre([Image.new("RGB", (32, 32))], "tomate")[0].maladie == "Mildiou"


def test_listes_sans_doublons():
    from app.services.vlm import _liste
    assert _liste(["Vérifier les feuilles", "vérifier les feuilles ", "Arroser"]) == ["Vérifier les feuilles", "Arroser"]


def test_phrases_repetees_supprimees():
    from app.services.vlm import _sans_repetition
    texte = "نصيحة: افحص الورقة. نصيحة: افحص الورقة. نصيحة: افحص الورقة. اتصل بخبير."
    assert _sans_repetition(texte) == "نصيحة: افحص الورقة. اتصل بخبير."


def test_diagnostic_du_modele_de_maladies_en_premier(client, agriculteur):
    """Photo de tomate : le modèle de maladies est sûr (Mildiou) -> c'est le diagnostic affiché, aussi en arabe."""
    from app.services import agent
    ancien, agent.SEUIL_MODELE_SUR = agent.SEUIL_MODELE_SUR, 0.5   # le faux modèle donne 75 %
    try:
        cid = conversation(client, agriculteur, culture="tomate")
        rep = poser(client, agriculteur, cid, "ما هذا المرض على ورقة الطماطم؟", [photo_jpeg()]).json()["reponse"]
        assert rep["diagnostic"] == "البياض الزغبي (الميلديو)"
        assert rep["contenu"].startswith("نموذج التعرف على الأمراض")
    finally:
        agent.SEUIL_MODELE_SUR = ancien
