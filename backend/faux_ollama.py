"""Faux serveur Ollama pour tester le backend SANS installer de modèle.

    python faux_ollama.py            # écoute sur http://127.0.0.1:11434 (comme Ollama)
    python faux_ollama.py 11500      # autre port (mettre OLLAMA_URL=http://127.0.0.1:11500)

Il répond comme /api/chat d'Ollama avec un JSON fixe (fr ou ar). Si la question contient
le mot « doute », il renvoie une confiance basse pour tester ce cas.
Ne pas lancer en même temps que le vrai Ollama sur le même port.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 11434
MODELE = "qwen3-vl:2b-instruct"

REPONSES = {
    "fr": {
        "observations": "Feuilles jaunies sur les bords, quelques taches brunes",
        "diagnostic": "Carence en azote probable",
        "confiance": 0.78,
        "causes": ["Sol pauvre en azote", "Irrigation irrégulière"],
        "actions": ["Apporter un engrais azoté adapté à l'olivier", "Arroser régulièrement le matin"],
        "contacter_expert": "Si les feuilles tombent en grand nombre d'ici deux semaines",
        "questions_complementaires": [],
    },
    "ar": {
        "observations": "اصفرار في أطراف الأوراق مع بعض البقع البنية",
        "diagnostic": "نقص محتمل في الآزوت",
        "confiance": 0.74,
        "causes": ["تربة فقيرة بالآزوت", "ري غير منتظم"],
        "actions": ["إضافة سماد آزوتي مناسب للزيتون", "الري بانتظام في الصباح"],
        "contacter_expert": "إذا تساقطت الأوراق بكثرة خلال أسبوعين",
        "questions_complementaires": [],
    },
}


class Faux(BaseHTTPRequestHandler):
    def _json(self, code, data):
        corps = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        if self.path == "/api/tags":
            return self._json(200, {"models": [{"name": MODELE}]})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/chat":
            return self._json(404, {"error": "not found"})
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if req.get("model") != MODELE:
            return self._json(404, {"error": f"model '{req.get('model')}' not found"})
        systeme, user = req["messages"][0]["content"], req["messages"][-1]
        langue = "ar" if "أجب" in systeme else "fr"
        rep = dict(REPONSES[langue])
        nb = len(user.get("images", []))
        rep["observations"] += f" [{nb} photo(s) reçue(s) par le faux Ollama]"
        if "doute" in user["content"]:
            rep["confiance"] = 0.3
            rep["questions_complementaires"] = ["Depuis quand voyez-vous ce problème ?", "Avez-vous irrigué récemment ?"]
        self._json(200, {"model": MODELE, "message": {"role": "assistant",
                         "content": json.dumps(rep, ensure_ascii=False)}, "done": True})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"Faux Ollama sur http://127.0.0.1:{PORT} (Ctrl+C pour arrêter)")
    HTTPServer(("127.0.0.1", PORT), Faux).serve_forever()
