"""Étape 13 (F2) : lire le texte des documents — PDF, Word (.docx) et pages web.

Chaque fonction renvoie des « pages » : [{"text": ..., "source": ..., "page": n}],
le format attendu par le découpage du RAG de Nour (create_chunks).
"""
import html
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

TAILLE_PAGE = 3000          # caractères par « page » pour Word et le web (pas de vraies pages)
MAX_PAGE_WEB = 3 * 1024 * 1024


class ExtractionImpossible(Exception):
    """Fichier illisible, page web inaccessible ou sans texte."""


def _en_pages(paragraphes: list[str], source: str) -> list[dict]:
    """Regroupe des paragraphes en pages d'environ TAILLE_PAGE caractères."""
    pages, courant = [], ""
    for p in paragraphes:
        p = " ".join(p.split())
        if not p:
            continue
        if courant and len(courant) + len(p) > TAILLE_PAGE:
            pages.append(courant)
            courant = ""
        courant = f"{courant}\n{p}" if courant else p
    if courant:
        pages.append(courant)
    return [{"text": t, "source": source, "page": i} for i, t in enumerate(pages, start=1)]


def extraire_pdf(chemin: Path, source: str) -> list[dict]:
    from .rag.pdf_loader import load_pdf   # code de Nour (pymupdf)
    pages = load_pdf(str(chemin))
    for p in pages:
        p["source"] = source
    return pages


def extraire_docx(chemin: Path, source: str) -> list[dict]:
    try:
        import docx
    except ImportError:
        raise ExtractionImpossible("python-docx n'est pas installé : pip install -r requirements.txt")
    try:
        document = docx.Document(str(chemin))
    except Exception as e:
        raise ExtractionImpossible(f"Fichier Word illisible ({type(e).__name__})")
    paragraphes = [p.text for p in document.paragraphs]
    for table in document.tables:          # le texte des tableaux aussi
        for ligne in table.rows:
            paragraphes.append(" | ".join(c.text.strip() for c in ligne.cells))
    return _en_pages(paragraphes, source)


class _TexteHTML(HTMLParser):
    """Garde le texte visible d'une page web (sans menus, scripts, styles...)."""
    IGNORER = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"}
    BLOCS = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "br", "section", "article", "td"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ignore = 0
        self.morceaux = [""]
        self.titre = ""
        self._dans_titre = False

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORER:
            self.ignore += 1
        elif tag == "title":
            self._dans_titre = True
        elif tag in self.BLOCS:
            self.morceaux.append("")

    def handle_endtag(self, tag):
        if tag in self.IGNORER and self.ignore:
            self.ignore -= 1
        elif tag == "title":
            self._dans_titre = False

    def handle_data(self, data):
        if self._dans_titre:
            self.titre += data
        elif not self.ignore:
            self.morceaux[-1] += data


def lire_page_web(url: str) -> tuple[str, list[str]]:
    """(titre, paragraphes) d'une page web."""
    if not re.match(r"^https?://", url):
        raise ExtractionImpossible("L'adresse doit commencer par http:// ou https://")
    requete = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (assistant agricole)"})
    try:
        with urllib.request.urlopen(requete, timeout=15) as r:
            if "html" not in (r.headers.get_content_type() or ""):
                raise ExtractionImpossible("Cette adresse n'est pas une page web (HTML)")
            brut = r.read(MAX_PAGE_WEB)
            encodage = r.headers.get_content_charset() or "utf-8"
    except ExtractionImpossible:
        raise
    except Exception as e:
        raise ExtractionImpossible(f"Page web inaccessible ({type(e).__name__})")
    lecteur = _TexteHTML()
    lecteur.feed(brut.decode(encodage, errors="replace"))
    paragraphes = [m for m in (" ".join(x.split()) for x in lecteur.morceaux) if len(m) > 30]
    return html.unescape(" ".join(lecteur.titre.split())), paragraphes


def extraire_web(url: str) -> list[dict]:
    _, paragraphes = lire_page_web(url)
    return _en_pages(paragraphes, url)
