"""Informations sur l'assistant IA (Ollama + VLM)."""
from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from ..schemas import EtatAssistant
from ..security import get_current_user
from ..services.vlm import etat_ollama

router = APIRouter(prefix="/assistant", tags=["Assistant IA"])


@router.get("/etat", response_model=EtatAssistant, dependencies=[Depends(get_current_user)])
async def etat():
    """Vérifie qu'Ollama tourne et que le modèle VLM est installé."""
    return await run_in_threadpool(etat_ollama)
