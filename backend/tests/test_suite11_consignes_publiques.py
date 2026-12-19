"""Suite 11, tâche 85 (point 5 de la suite 10) : consignes publiques par type de risque, sans compte ni commune.
Seulement les consignes déjà saisies dans l'application ; une consigne vide n'est pas renvoyée."""

from app.core import database
from app.modules.organismes.models import TypeCatastrophe


def test_consignes_publiques_sans_compte_seulement_celles_saisies(client, demo):
    res = client.get("/api/public/consignes")
    assert res.status_code == 200, res.text
    lignes = res.json()
    with database.new_session() as s:
        saisies = {t.code: t.consignes.strip() for t in s.query(TypeCatastrophe) if (t.consignes or "").strip()}
    # Exactement les consignes de la base, dans l'ordre C1 … C10 : rien d'inventé, rien de vide.
    assert {ligne["code"]: ligne["consignes"] for ligne in lignes} == saisies
    assert [ligne["code"] for ligne in lignes] == sorted(saisies, key=lambda c: int(c[1:]))
    assert all(ligne["consignes"] and ligne["libelle"] for ligne in lignes)


def test_consigne_videe_par_l_administrateur_n_est_plus_publiee(client, demo):
    with database.new_session() as s:
        s.get(TypeCatastrophe, "C7").consignes = "   "
        s.commit()
    codes = [ligne["code"] for ligne in client.get("/api/public/consignes").json()]
    assert "C7" not in codes
