from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.api import actions, anomalies, assistant, exercices, rapports, scenarios, suggestion
from app.api.conseil import router as conseil_router  # suite 6 (Duet) : conseiller
from app.api.vision import router as vision_router  # suite 5 (Duet) : analyse des photos
from app.api.zone_evacuation import router as zone_router  # suite 10 : zone d'évacuation proposée
from app.api.proposition_moyens import router as moyens_router  # suite 7 : moyens proposés au PCO
from app.core.db import engine, init_db
from app.llm.client import status as llm_status
from app.rag import textes_cadm


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    textes_cadm.demarrer()
    yield


app = FastAPI(title="CADM - IA locale", version="0.1.0", lifespan=lifespan)
app.include_router(exercices.router)
app.include_router(anomalies.router)
app.include_router(scenarios.router)
app.include_router(assistant.router)
app.include_router(actions.router)
app.include_router(suggestion.router)
app.include_router(rapports.router)
app.include_router(conseil_router)
app.include_router(vision_router)
app.include_router(zone_router)
app.include_router(moyens_router)


@app.get("/health")
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    return {"status": "ok", "db": db_ok, "textes": textes_cadm.etat(), **llm_status()}
