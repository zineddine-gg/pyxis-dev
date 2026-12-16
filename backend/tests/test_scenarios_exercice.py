from unittest.mock import MagicMock, patch

from tests.conftest import auth


def _mock_ai(payload: dict):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = payload
    client_inst = MagicMock()
    client_inst.post.return_value = resp
    cm = MagicMock()
    cm.__enter__.return_value = client_inst
    return cm


def _sample_ai_payload(risque: str) -> dict:
    return {
        "titre": f"[EXERCICE] Simulation {risque} — El Kseur",
        "mention_exercice": "EXERCICE — SIMULATION UNIQUEMENT (AUCUNE ALERTE RÉELLE)",
        "est_exercice": True,
        "type_risque": risque,
        "territoire": "El Kseur",
        "niveau": "commune",
        "duree_heures": 3,
        "langue": "fr",
        "objectif_pedagogique": f"Tester la mobilisation ORSEC face au risque {risque}.",
        "contexte_initial": f"Exercice annuel art. 47 simulant un incident {risque}.",
        "deroule_minute": [
            {
                "horaire": "T+00:00",
                "phase": "Alerte",
                "evenement": f"Alerte fictive {risque}",
                "modules_impliques": ["M1 - Secours", "M4 - Communication"],
                "actions_a_jouer": ["Confirmer le signalement fictif"],
                "resultat_attendu": "Chaîne d'alerte activée en < 10 min",
            },
            {
                "horaire": "T+00:30",
                "phase": "Intervention",
                "evenement": "Déploiement fictif sur zone",
                "modules_impliques": ["M1 - Secours", "M2 - Sécurité"],
                "actions_a_jouer": ["Sécuriser le périmètre"],
                "resultat_attendu": "Périmètre sécurisé",
            },
            {
                "horaire": "T+01:30",
                "phase": "Relèvement",
                "evenement": "Vérification des infrastructures",
                "modules_impliques": ["M8 - Travaux publics"],
                "actions_a_jouer": ["Contrôler les axes routiers"],
                "resultat_attendu": "Axes dégagés",
            },
            {
                "horaire": "T+02:30",
                "phase": "Clôture",
                "evenement": "Débriefing et comptes rendus",
                "modules_impliques": ["M4 - Communication"],
                "actions_a_jouer": ["Rédiger le bilan d'exercice"],
                "resultat_attendu": "RETEX établi",
            },
        ],
        "resultats_attendus_globaux": [
            "Respect des délais",
            "Coordination inter-modules",
            "Aucune alerte réelle déclenchée",
        ],
        "sources": ["DecretN°19-59.pdf", "CANEVAS ORSEC COMMUNE 2022.docx"],
    }


def test_scenarios_exercice_citoyen_refuse(client, demo):
    citoyen_token = demo("citoyen.elkseur")
    res = client.post(
        "/api/scenarios-exercice/generer",
        headers=auth(citoyen_token),
        json={"type_risque": "C2 - Inondation", "territoire": "El Kseur"},
    )
    assert res.status_code == 403


def test_scenarios_exercice_trois_risques_sources_validation_humaine_et_sans_alerte_reelle(client, demo):
    sg_token = demo("sg.elkseur")
    risques = ["C2 - Inondations", "C1 - Séismes et risques géologiques", "C4 - Feux de forêts"]
    created_ids = []

    for risque in risques:
        with patch(
            "app.modules.scenarios_exercice.service.httpx.Client",
            return_value=_mock_ai(_sample_ai_payload(risque)),
        ):
            res = client.post(
                "/api/scenarios-exercice/generer",
                headers=auth(sg_token),
                json={"type_risque": risque, "territoire": "El Kseur", "niveau": "commune", "duree_heures": 3},
            )
        assert res.status_code == 201
        data = res.json()
        assert data["est_exercice"] is True
        assert "EXERCICE" in data["mention_exercice"].upper()
        assert data["statut"] == "brouillon"  # jamais validé automatiquement
        assert len(data["sources"]) >= 2
        created_ids.append(data["id"])

    # Vérifier qu'aucun plan réel n'a été déclenché
    apc_token = demo("apc.elkseur")
    plans_actifs = client.get("/api/plans/actifs", headers=auth(apc_token))
    assert plans_actifs.status_code == 200
    assert plans_actifs.json() == []

    # Validation humaine explicite sur le premier scénario
    val = client.post(
        f"/api/scenarios-exercice/{created_ids[0]}/valider",
        headers=auth(sg_token),
        json={"approuver": True, "commentaire": "Validé pour le programme annuel art. 47."},
    )
    assert val.status_code == 200
    assert val.json()["statut"] == "valide"
    assert val.json()["valide_par"] is not None

    # Filtre par statut=valide (pour intégration L6)
    valides = client.get("/api/scenarios-exercice?statut=valide", headers=auth(sg_token))
    assert valides.status_code == 200
    assert len(valides.json()) == 1
    assert valides.json()[0]["id"] == created_ids[0]
