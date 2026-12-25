"""Textes lus par l'assistant (ai-service/textes) : ils suivent le guide de l'application, et le service d'IA sait qui
pose la question (25/12)."""
import os
import shutil
from unittest.mock import patch

import pytest

from app.modules.assistant_ia.schemas import DemandeAssistantIn
from app.modules.assistant_ia.service import AssistantIAService
from scripts import textes_assistant
from tests.conftest import auth
from tests.test_assistant_ia import _mock_httpx_client

QUESTION = "Que dit le décret 19-59 sur le représentant du wali ?"
REPONSE = {"reponse": "Le wali ou son représentant dirige.", "sources": ["Décret 19-59"], "passages": []}


def test_les_textes_du_guide_sont_a_jour():
    """Le guide a changé ? cd backend && python scripts/textes_assistant.py --ecrire"""
    if shutil.which("node") is None or not (textes_assistant.RACINE / "frontend/node_modules/vite").exists():
        if os.getenv("CI"):
            pytest.fail("Node et frontend/node_modules (npm ci) sont nécessaires en CI")
        pytest.skip("Node ou frontend/node_modules absent")
    assert textes_assistant.en_retard(textes_assistant.textes()) == {}


def test_les_lois_sont_les_memes_dans_l_application_et_pour_l_ia():
    officiels = textes_assistant.RACINE / "backend/app/modules/assistant_ia/textes_officiels"
    fichiers = sorted(officiels.glob("*.txt"))
    assert len(fichiers) == 5
    for f in fichiers:
        copie = textes_assistant.DOSSIER / f.name
        assert copie.read_text(encoding="utf-8").splitlines() == f.read_text(encoding="utf-8").splitlines(), f.name


def _envoye(client, jeton) -> dict:
    faux = _mock_httpx_client(200, REPONSE)
    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=faux):
        res = client.post("/api/assistant/ask", headers=auth(jeton), json={"question": QUESTION})
    assert res.status_code == 200, res.text
    return faux.__enter__.return_value.post.call_args.kwargs["json"]


def test_l_ia_recoit_le_role_et_le_module_du_compte_rien_d_autre(client, demo):
    envoye = _envoye(client, demo("resp.m5.elkseur"))
    assert envoye == {"question": QUESTION, "k": envoye["k"], "owner_role": "responsable_module", "module": 5}
    assert "module" not in _envoye(client, demo("apc.elkseur"))


def test_le_representant_de_l_autorite_est_signale_a_l_ia(client, demo, monkeypatch):
    from app.modules.assistant_ia import service
    monkeypatch.setattr(service, "delegation_de", lambda db, user: object())
    assert _envoye(client, demo("pcf.elkseur"))["representant"] is True


def test_la_reponse_gardee_ne_sert_pas_a_un_autre_module():
    demande = DemandeAssistantIn(question=QUESTION)
    compte = type("Compte", (), {"role_code": "responsable_module"})()
    cles = {AssistantIAService._cache_key(compte, demande, qui) for qui in (
        {"module": 5}, {"module": 9}, {"module": 5, "representant": True}, {})}
    assert len(cles) == 4 and all(c.startswith("assistant:v2:responsable_module:") for c in cles)
