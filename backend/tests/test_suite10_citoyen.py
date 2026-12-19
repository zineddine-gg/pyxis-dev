"""Suite 10, tâche 74 (revue IHM, espace citoyen).

Décision 6 : la description devient facultative quand une photo est jointe ; sans photo elle reste obligatoire
(10 caractères). Une position seule ne suffit pas. Catégorie et commune restent obligatoires.
Pages du menu : chaque chemin du menu professionnel est connu de l'assistant (« Où est-ce ? »).
"""

from app.core.messages_ar import MESSAGES_AR
from tests.conftest import PNG, auth, create_signalement, register

MESSAGE = "Décrivez ce qui se passe (10 caractères au moins), ou joignez une photo."


def test_photo_sans_description_acceptee(client):
    token = register(client, "photo@test.dz")
    res = create_signalement(client, token, description="", files={"photo": ("p.png", PNG, "image/png")})
    assert res.status_code == 201, res.text
    assert res.json()["a_photo"] is True


def test_photo_avec_description_courte_acceptee(client):
    token = register(client, "photo2@test.dz")
    res = create_signalement(client, token, description="feu", files={"photo": ("p.png", PNG, "image/png")})
    assert res.status_code == 201, res.text


def test_sans_photo_la_description_reste_obligatoire(client):
    token = register(client, "sans@test.dz")
    for texte in ("", "   ", "court"):
        res = create_signalement(client, token, description=texte)
        assert res.status_code == 422, texte
        assert MESSAGE in res.text


def test_position_seule_ne_suffit_pas(client):
    token = register(client, "pos@test.dz")
    res = client.post(
        "/api/signalements", headers=auth(token),
        data={"categorie": "inondation", "latitude": "36.6833", "longitude": "4.85"},
    )
    assert res.status_code == 422


def test_categorie_toujours_obligatoire_meme_avec_photo(client):
    token = register(client, "cat@test.dz")
    res = client.post(
        "/api/signalements", headers=auth(token),
        data={"latitude": "36.6833", "longitude": "4.85"}, files={"photo": ("p.png", PNG, "image/png")},
    )
    assert res.status_code == 422


def test_message_en_arabe():
    assert MESSAGES_AR.get(MESSAGE)


def test_menu_pro_connu_de_l_assistant():
    import re
    from pathlib import Path

    from app.modules.assistant_ia.base.pages import PAGES_PRO

    menu = Path(__file__).resolve().parents[2] / "frontend/src/presentation/pro/menu.ts"
    chemins = set(re.findall(r'path:\s*"([^"]+)"', menu.read_text(encoding="utf-8")))
    assert {"plans-reels", "plans-exercice", "notes-exercice"} <= chemins
    assert chemins <= {p.chemin for p in PAGES_PRO}
