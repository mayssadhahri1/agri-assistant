"""Informations sur l'assistant IA (Ollama + VLM)."""
from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from ..schemas import EtatAssistant
from ..security import get_current_user
from ..services.documents import etat_rag
from ..services.vlm import etat_ollama
from ..services.agent import moteur_agent
from ..services.voix import voix_installee

router = APIRouter(prefix="/assistant", tags=["Assistant IA"])


@router.get("/etat", response_model=EtatAssistant, dependencies=[Depends(get_current_user)])
async def etat():
    """Vérifie Ollama et le modèle VLM, le RAG (F2) et la voix (F4)."""
    etat = await run_in_threadpool(etat_ollama)
    rag, extraits, erreur = await run_in_threadpool(etat_rag)
    entree, lecture = voix_installee()
    import importlib.util
    return EtatAssistant(**etat, rag=rag, rag_extraits=extraits, rag_erreur=erreur,
                         voix_entree=entree, voix_lecture=lecture, agent=moteur_agent(),
                         modele_maladies=importlib.util.find_spec("transformers") is not None)
