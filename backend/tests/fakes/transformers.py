"""Faux classifieur d'images : « voit » toujours du mildiou sur la tomate."""


def pipeline(tache, model=None, device=None):
    def classer(image, top_k=None):
        return [{"label": "Tomato___Late_blight", "score": 0.6},
                {"label": "Tomato___Septoria_leaf_spot", "score": 0.15},
                {"label": "Tomato___healthy", "score": 0.05},
                {"label": "Apple___Apple_scab", "score": 0.2}]
    return classer
