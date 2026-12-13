"""Tests des métriques : python -m pytest evaluation/test_metriques.py"""
from metriques import bleu, centile, classification, couverture_mots_cles, precision_contexte, recall_at_k, rouge_l, wer


def test_mots_cles_accents_et_alternatives():
    assert couverture_mots_cles("C'est l'Œil de paon ; traitez au cuivre.", ["œil de paon", "cuivre"]) == 1
    assert couverture_mots_cles("مرض عين الطاووس", ["عين الطاووس", "نوفمبر|novembre"]) == 0.5


def test_rouge_et_bleu():
    assert rouge_l("le mildiou de la tomate", "le mildiou de la tomate") == 1
    assert 0 < rouge_l("mildiou probable", "c'est le mildiou de la tomate") < 1
    assert bleu("a b c d e", "a b c d e") > 0.99 and bleu("x y", "a b c") < 0.5


def test_rag():
    sources = ["a.pdf", "b.docx", "a.pdf"]
    assert recall_at_k(sources, ["b.docx"], 1) == 0 and recall_at_k(sources, ["b.docx"], 3) == 1
    assert abs(precision_contexte(sources, ["a.pdf"]) - 2 / 3) < 1e-9


def test_wer():
    assert wer("pourquoi les feuilles jaunissent", "pourquoi les feuilles jaunissent") == 0
    assert wer("pourquoi feuilles jaunissent vite", "pourquoi les feuilles jaunissent") == 0.5


def test_classification():
    r = classification(["a", "a", "b", "b"], ["a", "b", "b", "b"])
    assert r["accuracy"] == 0.75 and r["matrice"] == [[1, 1], [0, 2]]
    assert abs(r["f1_macro"] - (2 / 3 + 0.8) / 2) < 1e-9


def test_centile():
    assert centile([1, 2, 3, 4, 5], 0.5) == 3
