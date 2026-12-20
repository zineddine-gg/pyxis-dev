from unittest.mock import MagicMock, patch

from tests.conftest import auth


def _mock_httpx_client(status_code: int, json_data):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    client_inst = MagicMock()
    client_inst.post.return_value = resp
    client_inst.get.return_value = resp
    client_inst.delete.return_value = resp
    cm = MagicMock()
    cm.__enter__.return_value = client_inst
    return cm


def test_assistant_orsec_non_authentifie_refuse(client):
    res = client.post("/api/assistant/ask", json={"question": "Comment réagir en cas d'inondation ?"})
    assert res.status_code == 401


def test_assistant_orsec_validation_question_trop_courte(client, demo):
    citoyen_token = demo("citoyen.elkseur")
    res = client.post(
        "/api/assistant/ask",
        headers=auth(citoyen_token),
        json={"question": ""},
    )
    assert res.status_code == 422


def test_assistant_orsec_reponse_avec_passages_et_sources(client, demo):
    citoyen_token = demo("citoyen.elkseur")

    payload = {
        "reponse": "Montez immediatement sur les hauteurs.",
        "sources": ["Plan ORSEC Inondations"],
        "passages": [
            {
                "source": "plan_inondation.pdf",
                "section": "Securite",
                "texte": "Couper le gaz et lelectricite.",
                "distance": 0.14,
            }
        ],
    }

    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=_mock_httpx_client(200, payload)):
        res = client.post(
            "/api/assistant/ask",
            headers=auth(citoyen_token),
            # Suite 12, tâche 93 : « que faire en cas de crue » reçoit désormais numéros, consignes et abris (base/secours.py) ;
            # une question sur les textes suit toujours le chemin du service d'IA.
            json={"question": "Qui déclenche le plan ORSEC communal ?"},
        )
        assert res.status_code == 200
        data = res.json()
        assert "reponse" in data
        assert len(data["sources"]) == 1
        assert len(data["passages"]) == 1
        assert data["passages"][0]["source"] == "plan_inondation.pdf"
        assert data["demande_par"] == "citoyen.elkseur@cadm.dz"
        assert data["role"] == "citoyen"


def test_assistant_orsec_acces_responsable_module(client, demo):
    resp_m1_token = demo("resp.m1.elkseur")
    payload = {
        "reponse": "Mobiliser les motopompes et l ambulance.",
        "sources": ["Fiche M1"],
        "passages": [],
    }

    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=_mock_httpx_client(200, payload)):
        res = client.post(
            "/api/assistant/ask",
            headers=auth(resp_m1_token),
            json={"question": "Quels sont les moyens du module 1 ?"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["role"] == "responsable_module"
        assert data["demande_par"] == "resp.m1.elkseur@cadm.dz"


def test_assistant_documents_rbac_citoyen_refuse_upload(client, demo):
    citoyen_token = demo("citoyen.elkseur")
    res = client.post(
        "/api/assistant/documents",
        headers=auth(citoyen_token),
        files={"file": ("note.txt", b"contenu test", "text/plain")},
    )
    assert res.status_code == 403


def test_assistant_documents_statut_et_apercu(client, demo):
    sg_token = demo("sg.elkseur")
    statut_payload = {
        "document_id": 12,
        "source": "directive.txt",
        "status": "pret",
        "error": None,
        "chunks_count": 2,
        "origin": "upload",
        "preview": [
            {"chunk_index": 0, "section": "Mesure 09-08", "type": "row", "text": "Extrait 1"},
            {"chunk_index": 1, "section": None, "type": "text", "text": "Extrait 2"},
        ],
    }
    with patch(
        "app.modules.assistant_ia.service.httpx.Client",
        return_value=_mock_httpx_client(200, statut_payload),
    ):
        res = client.get(
            "/api/assistant/documents/12/status",
            headers=auth(sg_token),
        )

    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "pret"
    assert data["chunks_count"] == 2
    assert data["preview"][0]["type"] == "row"


def test_assistant_documents_rbac_sg_autorise_upload_et_liste(client, demo):
    sg_token = demo("sg.elkseur")
    upload_payload = {
        "source": "directive.txt",
        "chunks_count": 2,
        "origin": "upload",
        "uploaded_by": "SG El Kseur (secretaire_general)",
        "uploaded_by_role": "secretaire_general",
    }
    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=_mock_httpx_client(201, upload_payload)):
        res = client.post(
            "/api/assistant/documents",
            headers=auth(sg_token),
            files={"file": ("directive.txt", b"Consigne ORSEC test", "text/plain")},
        )
        assert res.status_code == 201
        assert res.json()["source"] == "directive.txt"

    docs_payload = [upload_payload]
    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=_mock_httpx_client(200, docs_payload)):
        res_list = client.get("/api/assistant/documents", headers=auth(sg_token))
        assert res_list.status_code == 200
        assert res_list.json()[0]["source"] == "directive.txt"


def test_assistant_historique_conversations_memoire_et_suppression(client, demo):
    citoyen_token = demo("citoyen.elkseur")
    autre_token = demo("sg.elkseur")

    first_payload = {
        "reponse": "Le Maire déclenche le plan ORSEC communal.",
        "sources": ["DecretN°19-59.pdf"],
        "passages": [],
    }
    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=_mock_httpx_client(200, first_payload)):
        res1 = client.post(
            "/api/assistant/ask",
            headers=auth(citoyen_token),
            json={"question": "Qui déclenche le plan ORSEC communal ?"},
        )
    assert res1.status_code == 200
    conv_id = res1.json()["conversation_id"]
    assert conv_id is not None

    # Liste à gauche : la conversation apparaît pour l'utilisateur
    listed = client.get("/api/assistant/conversations", headers=auth(citoyen_token))
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == conv_id
    assert listed.json()[0]["message_count"] == 2

    # Un autre utilisateur ne voit pas et ne peut pas ouvrir cette conversation
    assert client.get("/api/assistant/conversations", headers=auth(autre_token)).json() == []
    assert client.get(f"/api/assistant/conversations/{conv_id}", headers=auth(autre_token)).status_code == 404

    # Poursuite de la conversation : la mémoire en base est transmise automatiquement
    second_payload = {
        "reponse": "Au niveau de la wilaya, c'est le Wali.",
        "sources": ["DecretN°19-59.pdf"],
        "passages": [],
    }
    mock_cm = _mock_httpx_client(200, second_payload)
    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=mock_cm):
        res2 = client.post(
            "/api/assistant/ask",
            headers=auth(citoyen_token),
            json={"question": "Et pour la wilaya ?", "conversation_id": conv_id},
        )
    assert res2.status_code == 200
    sent_json = mock_cm.__enter__.return_value.post.call_args.kwargs["json"]
    assert len(sent_json["history"]) == 2
    assert sent_json["history"][0]["role"] == "user"

    # Détail : contient les 4 messages (2 questions + 2 réponses)
    detail = client.get(f"/api/assistant/conversations/{conv_id}", headers=auth(citoyen_token))
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 4

    # Renommage
    renamed = client.patch(
        f"/api/assistant/conversations/{conv_id}",
        headers=auth(citoyen_token),
        json={"titre": "Plan ORSEC communal et wilaya"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["titre"] == "Plan ORSEC communal et wilaya"

    # Suppression
    deleted = client.delete(f"/api/assistant/conversations/{conv_id}", headers=auth(citoyen_token))
    assert deleted.status_code == 200
    assert client.get("/api/assistant/conversations", headers=auth(citoyen_token)).json() == []

