"""Faux classifieur d'images : « voit » toujours du mildiou sur la tomate."""
from types import SimpleNamespace

ETIQUETTES = ["Tomato___Late_blight", "Tomato___Septoria_leaf_spot", "Tomato___healthy", "Apple___Apple_scab",
              "Orange___Haunglongbing_(Citrus_greening)"]


class _Classifieur:
    # comme le vrai pipeline : appelable, avec model.config.id2label
    model = SimpleNamespace(config=SimpleNamespace(id2label=dict(enumerate(ETIQUETTES))))

    def __call__(self, image, top_k=None):
        return [{"label": "Tomato___Late_blight", "score": 0.6},
                {"label": "Tomato___Septoria_leaf_spot", "score": 0.15},
                {"label": "Tomato___healthy", "score": 0.05},
                {"label": "Apple___Apple_scab", "score": 0.2}]


def pipeline(tache, model=None, device=None):
    return _Classifieur()
