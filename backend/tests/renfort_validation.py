"""Aide des tests (L1) : la demande de renfort du PCO attend la validation de son PCF avant d'être transmise.

Les tests qui ne portent pas sur ce circuit valident tout de suite, comme le ferait le PCF de la Protection civile de
la commune (pcf.elkseur pour El Kseur).
"""

from tests.conftest import auth


class Reponse:
    """Réponse rejouée après la validation : l'intervention relue, avec ses demandes transmises."""

    def __init__(self, status_code: int, corps: dict):
        self.status_code = status_code
        self._corps = corps
        self.text = str(corps)

    def json(self) -> dict:
        return self._corps


def valider_renforts(client, pcf_token: str, intervention_id: int | None = None) -> list[int]:
    """Le PCF valide toutes les demandes qui l'attendent (celles d'une intervention si elle est donnée)."""
    valides = []
    for a in client.get("/api/demandes-renfort/a-valider", headers=auth(pcf_token)).json():
        if intervention_id is None or a["intervention_id"] == intervention_id:
            res = client.post(f"/api/demandes-renfort/{a['id']}/valider", headers=auth(pcf_token))
            assert res.status_code == 200, res.text
            valides.append(a["id"])
    return valides


def demander_et_valider(client, pco_token: str, pcf_token: str, intervention_id: int, corps: dict):
    """Le PCO demande, son PCF valide : renvoie l'intervention relue (comme la réponse de la demande avant L1)."""
    res = client.post(f"/api/interventions/{intervention_id}/renforts", headers=auth(pco_token), json=corps)
    if res.status_code != 200:
        return res
    valider_renforts(client, pcf_token, intervention_id)
    relue = client.get(f"/api/interventions/{intervention_id}", headers=auth(pco_token))
    assert relue.status_code == 200, relue.text
    return Reponse(200, relue.json())


# ---------------------------------------------------------------------- L4 : le PCF du module demandé décide


def renforts_a_decider(client, pcf_token: str) -> list[dict]:
    """L4 : renforts transmis au module de ce PCF, qui attendent sa décision."""
    res = client.get("/api/demandes-renfort/a-decider", headers=auth(pcf_token))
    assert res.status_code == 200, res.text
    return res.json()


def envoyer_renfort(client, pcf_token: str, renfort_id: int, agents=(), moyens=()):
    """L4 : le PCF du module demandé accepte en envoyant ses agents (et ses moyens)."""
    return client.post(f"/api/demandes-renfort/{renfort_id}/envoyer", headers=auth(pcf_token),
                       json={"agents": list(agents), "moyens": list(moyens)})


def refuser_renfort(client, pcf_token: str, renfort_id: int, motif_code: str = "aucun_agent_disponible",
                    precision: str = ""):
    """L4 : le PCF du module demandé refuse avec un motif prédéfini."""
    return client.post(f"/api/demandes-renfort/{renfort_id}/refus-pcf", headers=auth(pcf_token),
                       json={"motif_code": motif_code, "precision": precision})
