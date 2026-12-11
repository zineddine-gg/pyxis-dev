"""Suggestion côté PCO (EQ02-317) : proposée au responsable de module, jamais appliquée seule (RG05)."""

from app.modules.signalements.classifier import classifier_texte
from app.modules.signalements.referentiels import EVENEMENTS
from tests.conftest import auth, territoire_id


def _signaler(client, token: str, description: str) -> dict:
    res = client.post(
        "/api/signalements",
        headers=auth(token),
        data={
            "categorie": "inondation",
            "description": description,
            "commune_id": str(territoire_id(client, token, "El Kseur")),
            "nombre_personnes": "3",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_suggestion_ne_modifie_pas_le_signalement(client, demo):
    citoyen = demo("citoyen.elkseur")
    sig = _signaler(client, citoyen, "Feu de forêt important, des flammes dans le maquis près du village")
    pco = next(
        t
        for t in (demo(f"resp.m{n}.elkseur") for n in (1, 2))
        if any(a["id"] == sig["id"] for a in client.get("/api/module/alertes", headers=auth(t)).json())
    )
    res = client.post(
        "/api/signalements/suggerer",
        headers=auth(pco),
        json={"description": sig["description"], "degats": sig["degats"], "nombre_personnes": sig["nombre_personnes"]},
    )
    assert res.status_code == 200, res.text
    assert res.json()["categorie"] == "incendie_foret"

    # Le signalement garde le type du citoyen et reste à vérifier, sans gravité.
    apres = client.get(f"/api/signalements/{sig['id']}", headers=auth(pco)).json()
    assert (apres["categorie"], apres["statut"], apres["gravite"]) == ("inondation", "non_verifie", None)

    # La gravité enregistrée est celle choisie par le PCO, même si elle diffère de la suggestion.
    choix = 1 if res.json()["gravite"] != 1 else 3
    res = client.post(f"/api/signalements/{sig['id']}/confirmer", headers=auth(pco), json={"gravite": choix, "motif": None})
    assert res.status_code == 200, res.text
    assert res.json()["gravite"] == choix


def test_texte_non_reconnu_sous_le_seuil_affiche():
    """L'interface n'affiche rien sous 0,7 : un texte sans mot connu (ou en arabe) doit rester en dessous."""
    for texte in ("Il se passe quelque chose ici", "حريق كبير في الغابة"):
        assert classifier_texte(texte)["confiance"] < 0.7
    assert classifier_texte("Fuite de gaz dans une école")["confiance"] >= 0.7


def test_types_suggeres_existent_dans_le_referentiel():
    from app.modules.signalements.classifier import CATEGORIES_PATTERNS

    assert set(CATEGORIES_PATTERNS) <= set(EVENEMENTS)
