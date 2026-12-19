"""Suite 9, tâche 65 : la note de l'exercice, calculée par des règles.

Deux familles de tests :
- chronologies fixes (la note seule, sans base) : un exercice joué correctement a une bonne note ; des étapes
  manquantes ou des délais dépassés la baissent, et chaque point perdu est expliqué en français et en arabe ;
  « répondre ok partout » ne donne pas 20/20 ;
- le vrai circuit (lot 1) puis le bilan : droits de lecture (tout pour l'autorité, le secrétaire général et le pilote ;
  la note de son module seulement pour un PCF ou un PCO), bilan joint au rapport de l'art. 48, constats du pilote,
  poids réglables par l'administrateur, commentaire de l'IA seulement une fois l'exercice terminé.

Jeu de démonstration (El Kseur) ; date du jour fixée (fixture `jour`)."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.exercices import attendus as referentiel
from app.modules.exercices import notation
from app.modules.exercices.notation import Faits
from app.modules.plans.schemas import ParametresOut
from app.modules.rapports.models import RapportLevee
from tests.conftest import auth
from tests.exercice_circuit import plan_par_le_circuit
from tests.levee import remettre_comptes_rendus

EX = "/api/exercices"
APC, SG, PCF_PC = "apc.elkseur", "sg.elkseur", "pcf.elkseur"
T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
C4_URGENCE = referentiel.modules_du_type("C4", referentiel.URGENCE)
C4_RELEVE = referentiel.modules_du_type("C4", referentiel.RELEVEMENT)


def _params(**changes):
    return SimpleNamespace(**{**ParametresOut(delai_relance_minutes=15).model_dump(), **changes})


def _m(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def _faits_parfaits() -> Faits:
    """Exercice C4 joué correctement : chaque étape faite, dans son délai de référence."""
    sig = SimpleNamespace(cree_le=_m(0), decide_le=_m(5), gravite=3)
    interv = SimpleNamespace(debut=_m(10))
    demande = SimpleNamespace(cree_le=_m(40))
    f = Faits(type_code="C4", plan=SimpleNamespace(id=1), signalement=sig, intervention=interv, demande=demande)
    f.sur_place_le, f.perimetre_le, f.renfort_demande_le = _m(25), _m(28), _m(22)
    f.hors_controle_le, f.declenche_le = _m(35), _m(50)
    f.tente_le = _m(60)
    f.passage_le, f.leve_le = _m(170), _m(290)
    f.rapport_art48 = True
    f.prevus = {referentiel.URGENCE: C4_URGENCE, referentiel.RELEVEMENT: C4_RELEVE}
    for n in C4_URGENCE:
        f.engage_le[n] = _m(60)
        f.agents_prets_le[n] = _m(55)
        f.comptes_rendus[(n, referentiel.URGENCE)] = (_m(160), _m(165))
    for n in C4_RELEVE:
        f.comptes_rendus[(n, referentiel.RELEVEMENT)] = (_m(270), _m(275))
        f.points[n] = [_m(171), _m(260)]
    f.points[1] = [_m(51), _m(80), _m(110), _m(140)]  # un point toutes les 30 min, de 50 à 170
    f.points_superieurs = {referentiel.URGENCE: [_m(52)], referentiel.RELEVEMENT: [_m(172)]}
    f.evacuations = [(_m(50), [1, 2, 7, 12], {1: _m(52), 2: _m(53), 7: _m(54), 12: _m(55)})]
    f.appuis_recus = {2: [True]}
    return f


def _pertes(detail: dict) -> list[dict]:
    pertes = list(detail.get("pertes", []))
    for c in detail.get("criteres", []):
        pertes += c["pertes"]
    return pertes


def _verifier_explications(resultat: dict) -> None:
    """Chaque point perdu est expliqué (fr et ar) et la somme des pertes rejoint le maximum."""
    for m in [*resultat["modules"], resultat["autorite"]]:
        for c in m["criteres"]:
            perdu = sum(p["points"] for p in c["pertes"])
            assert abs(c["points"] + perdu - c["max"]) <= 0.3, (m.get("module"), c)
            for p in c["pertes"]:
                assert p["fr"] and p["ar"] and p["points"] > 0
    chaine = resultat["chaine"]
    assert abs(chaine["note"] + sum(p["points"] for p in chaine["pertes"]) - 20) <= 0.3


def _resultat(f: Faits, params=None) -> dict:
    params = params or _params()
    p = notation.poids(params)
    chaine, autorite = notation.noter_chaine(f, params), notation.noter_autorite(f, params)
    modules = [notation.noter_module(n, f, params, p) for n in notation.modules_notes(f)]
    total = sum(2 if m["module"] == 1 else 1 for m in modules)
    moyenne = sum(m["note"] * (2 if m["module"] == 1 else 1) for m in modules) / total
    globale = (p["note_poids_chaine"] * chaine["note"] + p["note_poids_modules"] * moyenne
               + p["note_poids_autorite"] * autorite["note"]) / 100
    resultat = {"global": {"note": round(globale, 1), "chaine": chaine["note"], "modules": round(moyenne, 1),
                           "autorite": autorite["note"]},
                "chaine": chaine, "autorite": autorite, "modules": modules, "plan_declenche": True}
    _verifier_explications(resultat)
    return resultat


# ---------------------------------------------------------------------- chronologies fixes


def test_un_exercice_joue_correctement_a_une_bonne_note():
    r = _resultat(_faits_parfaits())
    assert r["chaine"]["note"] == 20
    assert r["autorite"]["note"] == 20
    assert {m["module"] for m in r["modules"]} == set(C4_URGENCE) | set(C4_RELEVE)
    assert all(m["note"] == 20 for m in r["modules"]), [(m["module"], m["note"]) for m in r["modules"]]
    assert r["global"]["note"] == 20
    # Les actions que la machine ne voit pas (contrôle « manuel ») et celles faites à la demande de la Protection
    # civile, sans demande, ne sont pas comptées : elles sont listées à part.
    module_8 = next(m for m in r["modules"] if m["module"] == 8)
    assert module_8["non_comptes"]


def test_etapes_manquantes_et_delais_depasses_baissent_la_note_et_chaque_point_perdu_est_explique():
    bonne = _resultat(_faits_parfaits())["global"]["note"]
    f = _faits_parfaits()
    f.signalement.decide_le = _m(25)  # 25 min pour une référence de 10 : au-delà du double, 0
    f.sur_place_le = _m(70)  # 60 min pour 30 : au double, 50 %
    f.engage_le.pop(8)  # module 8 jamais engagé
    f.comptes_rendus[(8, referentiel.URGENCE)] = (_m(160), None)  # compte rendu non remis
    f.points[1] = [_m(51)]  # un seul point de situation sur quatre attendus
    f.points_superieurs = {}
    f.evacuations[0][2].pop(7)  # le module 7 n'accuse pas réception de l'évacuation
    r = _resultat(f)
    assert r["global"]["note"] < bonne
    chaine = {e["code"]: e for e in r["chaine"]["etapes"]}
    assert chaine["confirmation"]["points"] == 0 and chaine["sur_place"]["points"] == 2
    assert any("25 min pour une référence de 10 min" in p["fr"] for p in r["chaine"]["pertes"])
    module_8 = next(m for m in r["modules"] if m["module"] == 8)
    assert module_8["note"] < 20
    textes = [p["fr"] for p in _pertes(module_8)]
    assert any("Engager le module" in t for t in textes)
    assert any("Compte rendu non remis" in t for t in textes)
    module_1 = next(m for m in r["modules"] if m["module"] == 1)
    assert any("Points de situation (urgence) : 1 sur 4" in p["fr"] for p in _pertes(module_1))
    module_7 = next(m for m in r["modules"] if m["module"] == 7)
    assert any("sans accusé" in p["fr"] for p in _pertes(module_7))
    assert r["autorite"]["note"] < 20
    assert any("wali" in p["fr"] for p in _pertes(r["autorite"]))


def test_repondre_ok_partout_ne_donne_pas_20_sur_20():
    """Les joueurs accusent tout en une minute (signalement confirmé, modules engagés, accusés d'évacuation) mais ne font
    rien d'autre : pas d'agents sur place, pas de point de situation, pas de compte rendu, pas de relèvement."""
    f = _faits_parfaits()
    f.sur_place_le = f.perimetre_le = f.tente_le = None
    f.points, f.points_superieurs, f.comptes_rendus = {}, {}, {}
    f.passage_le = None
    f.rapport_art48 = False
    for n in C4_URGENCE:
        f.engage_le[n] = _m(51)
    r = _resultat(f)
    assert r["global"]["note"] < 16
    assert all(m["note"] < 20 for m in r["modules"])


def test_sans_plan_declenche_les_modules_n_ont_rien_pu_faire():
    f = _faits_parfaits()
    f.plan = None
    f.demande = f.declenche_le = f.passage_le = f.leve_le = None
    f.engage_le, f.agents_prets_le, f.comptes_rendus, f.points, f.points_superieurs = {}, {}, {}, {}, {}
    f.evacuations, f.prevus = [], {}
    r = _resultat(f)
    assert r["chaine"]["note"] < 20
    assert r["global"]["note"] < 10
    # Un module non prévu pour le type n'est jamais noté (C4 : ni 5, ni 6, ni 9, ni 11).
    assert not {5, 6, 9, 11} & {m["module"] for m in r["modules"]}


def test_les_poids_reglables_changent_la_note_et_gardent_leurs_totaux():
    f = _faits_parfaits()
    f.sur_place_le = None
    base = _resultat(f)
    chaine_lourde = _resultat(f, _params(note_poids_chaine=80, note_poids_modules=10, note_poids_autorite=10))
    assert chaine_lourde["global"]["note"] < base["global"]["note"]
    with pytest.raises(Exception):
        notation.verifier_poids(_params(note_poids_chaine=50))
    with pytest.raises(Exception):
        notation.verifier_poids(_params(note_poids_reactivite=10))
    notation.verifier_poids(_params())


def test_bareme_des_delais():
    assert notation.bareme(10, 10) == 1 and notation.bareme(20, 10) == 0.5 and notation.bareme(21, 10) == 0
    assert notation.bareme(None, 10) == 0


# ---------------------------------------------------------------------- vrai circuit et bilan


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _exercice_lance(client, demo, jour, type_code="C4") -> int:
    res = client.post(EX, headers=auth(demo(APC)), json={"date_prevue": "2026-12-01", "type_code": type_code})
    assert res.status_code == 201, res.text
    url = f"{EX}/{res.json()['id']}"
    assert client.post(f"{url}/avis", headers=auth(demo(PCF_PC)), json={"avis": "favorable"}).status_code == 200
    assert client.post(f"{url}/arreter", headers=auth(demo(APC))).status_code == 200
    jour(date(2026, 12, 1))
    assert client.post(f"{url}/lancer", headers=auth(demo(SG)), json={}).status_code == 200
    return res.json()["id"]


def _exercice_joue_et_termine(client, demo, jour) -> tuple[int, int]:
    ex_id = _exercice_lance(client, demo, jour)
    pid, _, _ = plan_par_le_circuit(client, demo, ex_id)
    apc = auth(demo(APC))
    # Pendant l'exercice : pas de bilan (409), pas de relecture de l'IA (plan actif).
    assert client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo(SG))).status_code == 409
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Fin de l'exercice."}).status_code == 200
    # Plan levé mais exercice pas encore terminé : ni bilan, ni commentaire de l'IA.
    assert client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo(SG))).status_code == 409
    assert client.post(f"/api/conseil/plans/{pid}/apres-exercice", headers=apc, json={}).status_code == 409
    assert client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG))).status_code == 200
    return ex_id, pid


def test_bilan_droits_de_lecture_et_rapport_de_l_art_48(client, demo, jour):
    ex_id, pid = _exercice_joue_et_termine(client, demo, jour)
    res = client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo(SG)))
    assert res.status_code == 200, res.text
    bilan = res.json()
    assert bilan["portee"] == "tout" and bilan["pilote"]
    assert 0 <= bilan["global"]["global"]["note"] <= 20
    assert bilan["chaine"]["etapes"] and bilan["autorite"]["criteres"]
    assert {m["module"] for m in bilan["modules"]} == set(C4_URGENCE) | set(C4_RELEVE)
    assert bilan["chronologie"] and bilan["commentaire_fr"].startswith("Note globale")
    assert bilan["commentaire_ar"]
    # L'autorité lit tout ; le PCF du module 2 ne lit que la note de son module.
    assert client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo(APC))).json()["portee"] == "tout"
    m2 = client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo("pcf.m2.elkseur"))).json()
    assert m2["portee"] == "module" and m2["module"] == 2
    assert m2["global"] is None and m2["chaine"] is None and not m2["chronologie"]
    assert [m["module"] for m in m2["modules"]] == [2]
    pco = client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo("resp.m1.elkseur"))).json()
    assert pco["portee"] == "module" and [m["module"] for m in pco["modules"]] == [1]
    # Un agent n'a pas le bilan ; un compte d'un autre territoire ne voit pas l'exercice.
    assert client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo("agent.m1.elkseur"))).status_code == 403
    assert client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo("citoyen.elkseur"))).status_code == 403
    assert client.get(f"{EX}/{ex_id}/bilan", headers=auth(demo("pcf.m2.bejaia"))).status_code == 404
    # Le PCF du module 2 retrouve la note de son module dans ses notes d'exercice.
    notes = client.get(f"{EX}/notes/miennes", headers=auth(demo("pcf.m2.elkseur"))).json()
    assert [(n["exercice_id"], n["module"]) for n in notes] == [(ex_id, 2)]
    assert client.get(f"{EX}/notes/miennes", headers=auth(demo(SG))).status_code == 403
    # Le bilan est joint au rapport de l'exercice (rapport de levée, décret 19-59, art. 48).
    with database.new_session() as db:
        contenu = db.scalar(select(RapportLevee).where(RapportLevee.plan_id == pid)).contenu
    assert contenu["bilan_exercice"]["exercice_id"] == ex_id
    assert contenu["bilan_exercice"]["note"] == bilan["global"]["global"]["note"]
    # Seul le pilote recalcule.
    assert client.post(f"{EX}/{ex_id}/bilan/recalculer", headers=auth(demo(APC))).status_code == 403
    assert client.post(f"{EX}/{ex_id}/bilan/recalculer", headers=auth(demo(SG))).status_code == 200


def test_constats_du_pilote_et_commentaire_de_l_ia_apres_l_exercice(client, demo, jour):
    ex_id, pid = _exercice_joue_et_termine(client, demo, jour)
    sg = auth(demo(SG))
    constats = client.get(f"{EX}/{ex_id}/constats", headers=sg).json()
    assert constats and all(c["fait"] is None for c in constats)
    code = constats[0]["code"]
    assert client.get(f"{EX}/{ex_id}/constats", headers=auth(demo(APC))).status_code == 403
    assert client.post(f"{EX}/{ex_id}/constats", headers=sg, json={"code": "U-M01-01", "fait": True}).status_code == 422
    res = client.post(f"{EX}/{ex_id}/constats", headers=sg, json={"code": code, "fait": False})
    assert res.status_code == 200 and next(c for c in res.json() if c["code"] == code)["fait"] is False
    bilan = client.post(f"{EX}/{ex_id}/bilan/recalculer", headers=sg).json()
    manquantes = {c for m in bilan["modules"] for c in m["manquantes"]} | set(
        p["attendu"] for c in bilan["autorite"]["criteres"] for p in c["pertes"])
    assert code in manquantes
    # Le commentaire de l'IA (route « après l'exercice », suite 6) est accepté une fois l'exercice terminé, et la
    # note calculée entre dans les faits qu'elle commente.
    assert client.post(f"/api/conseil/plans/{pid}/apres-exercice", headers=auth(demo(APC)), json={}).status_code == 202
    from app.modules.auth.models import User
    from app.modules.conseil_ia.conseiller import _dossier_plan

    with database.new_session() as db:
        apc = db.scalar(select(User).where(User.email == f"{APC}@cadm.dz"))
        dossier = _dossier_plan(db, apc, pid, "apres_exercice")
    assert any(f.categorie == "note_exercice" and "calculée par les règles" in f.texte for f in dossier.faits)


def test_poids_de_la_note_reglables_par_l_administrateur(client, admin_token):
    res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"note_poids_chaine": 50})
    assert res.status_code == 422
    res = client.patch("/api/admin/parametres", headers=auth(admin_token),
                       json={"note_poids_chaine": 50, "note_poids_modules": 30, "note_poids_autorite": 20,
                             "note_poids_reactivite": 8, "note_poids_etapes": 4})
    assert res.status_code == 200, res.text
    assert res.json()["note_poids_chaine"] == 50 and res.json()["note_poids_reactivite"] == 8


def test_messages_du_bilan_en_arabe():
    from app.core.messages_ar import MESSAGES_AR
    from tests.extraction_messages import textes_serveur

    manquants = [t for t, fichiers in textes_serveur().items()
                 if any("exercices/" in f for f in fichiers) and t not in MESSAGES_AR
                 and any(c.isalpha() for c in t.replace("{0}", "").replace("{1}", ""))]
    assert not manquants, manquants
