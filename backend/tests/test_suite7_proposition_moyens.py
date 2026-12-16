"""Suite 7, tâche 50 : proposition de l'IA au PCO (agents, tâches, renforts). L'IA conseille, le PCO décide.

Feu de forêt à El Kseur (C4), confirmé gravité 3 par la Protection civile. Le modèle est remplacé par un faux modèle
(`modele.appeler`) qui enregistre ce qu'il reçoit : on vérifie qu'il ne reçoit ni nom ni numéro, que le serveur relit
chaque ligne, que rien ne part sans le clic « Valider », que la validation passe par les mêmes services que l'envoi à la
main (un agent = une mission, circuit des renforts L1/L4), et le repli « sans IA ».
"""

import json
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select

from app.core import database
from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.interventions.models import DemandeAppui, Intervention
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.proposition_ia import modele
from app.modules.proposition_ia import service as svc
from app.modules.proposition_ia.service import PropositionService
from app.modules.signalements.models import Signalement
from app.modules.suivi_gps.models import PositionSuivi
from tests.conftest import EVAC_DECL, auth, territoire_id

PCO = "resp.m1.elkseur"
URL = "/api/signalements/{sid}/proposition-moyens"


class FauxModele:
    """Faux modèle : garde les faits reçus et renvoie la réponse prévue par le test."""

    def __init__(self, reponse: dict | None = None):
        self.reponse = reponse or {}
        self.recus: list[dict] = []

    def __call__(self, faits: dict) -> tuple[dict, int]:
        self.recus.append(json.loads(json.dumps(faits)))
        return self.reponse, 12


@pytest.fixture
def faux(monkeypatch):
    f = FauxModele()
    monkeypatch.setattr(modele, "appeler", f)
    return f


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _feu(client, demo, gravite: int | None = 3, personnes: int = 4) -> int:
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": "Le feu avance vers les maisons du haut du village.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
        "nombre_personnes": str(personnes),
    })
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    if gravite is not None:
        res = client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(PCO)), json={"gravite": gravite})
        assert res.status_code == 200, res.text
    return sid


def _proposer(client, token, sid, attendu=200) -> dict:
    res = client.post(URL.format(sid=sid), headers=auth(token))
    assert res.status_code == attendu, res.text
    return res.json()


def _modules_c4() -> dict[int, int]:
    with database.new_session() as db:
        return {m.numero: m.id for m in ModuleRepository(db).modules_for("C4", "urgence")}


def _module_id(numero) -> int:
    with database.new_session() as db:
        return db.scalar(select(Module.id).where(Module.numero == numero))


def _journal(action: str) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


def _interventions(sid) -> list[Intervention]:
    with database.new_session() as db:
        return list(db.scalars(select(Intervention).where(Intervention.signalement_id == sid)))


def _appuis(sid) -> list[DemandeAppui]:
    with database.new_session() as db:
        return list(db.scalars(
            select(DemandeAppui).join(Intervention, DemandeAppui.intervention_id == Intervention.id)
            .where(Intervention.signalement_id == sid)
        ))


def _renfort_possible() -> int:
    """Un module de la table de l'OC-11 pour C4 (case « Intervention »), autre que la Protection civile."""
    return next(n for n in sorted(_modules_c4()) if n != 1)


# ---------------------------------------------------------------------- proposer : rien n'est envoyé


def test_la_proposition_n_envoie_rien(client, demo, faux):
    sid = _feu(client, demo)
    numero = _renfort_possible()
    faux.reponse = {"agents": 2, "taches": [{"code": "T1-1", "priorite": 1}, {"code": "T1-2", "priorite": 2}],
                    "renforts": [{"module": numero, "agents": 2, "moyens": []}]}
    p = _proposer(client, demo(PCO), sid)
    assert p["statut"] == "proposee" and p["mode"] == "ia" and p["exercice"] is False
    # Les noms viennent du serveur : deux agents libres du module 1 d'El Kseur.
    assert len(p["agents"]) == 2 and all(a["nom"] for a in p["agents"])
    assert {a["agent_id"] for a in p["agents"]} <= {a["agent_id"] for a in p["agents_libres"]}
    assert [t["code"] for t in p["taches"]] == ["T1-1", "T1-2"]
    assert p["renforts"][0]["module_numero"] == numero and p["renforts"][0]["missions"]
    # Rien n'est parti : ni intervention, ni demande de renfort, ni notification aux agents.
    assert _interventions(sid) == [] and _appuis(sid) == []
    agent = demo("agent.m1.elkseur")
    assert not [n for n in client.get("/api/notifications", headers=auth(agent)).json() if n["evenement"] == "AFFECTATION"]
    (ligne,) = _journal("PROPOSITION_MOYENS_DEMANDEE")
    assert ligne.details["mode"] == "ia" and ligne.details["agents"] == 2
    # Le PCO retrouve sa dernière proposition.
    assert client.get(URL.format(sid=sid), headers=auth(demo(PCO))).json()["id"] == p["id"]


def test_le_modele_ne_recoit_aucun_nom_ni_numero(client, demo, faux):
    sid = _feu(client, demo)
    _proposer(client, demo(PCO), sid)
    (faits,) = faux.recus
    assert set(faits) == {
        "type", "evenement", "gravite", "personnes_concernees", "photo", "mon_module", "agents_libres",
        "taches_possibles", "renfort_possible", "modules_possibles", "moyens_disponibles", "exercice",
    }
    assert faits["type"] == "C4" and faits["gravite"] == 3 and faits["personnes_concernees"] == 4
    texte = json.dumps(faits, ensure_ascii=False)
    with database.new_session() as db:
        comptes = list(db.scalars(select(User)))
        signalement = db.get(Signalement, sid)
        description, adresse = signalement.description, signalement.adresse
    for u in comptes:
        assert u.nom_complet not in texte and u.email not in texte
        for tel in (getattr(u, "telephone", None), getattr(u, "telephone2", None)):
            assert not tel or tel not in texte
    assert description not in texte and (not adresse or adresse not in texte)
    assert "36.68" not in texte and "4.85" not in texte  # pas de coordonnées non plus
    assert "agent_id" not in texte and "@" not in texte


# ---------------------------------------------------------------------- droits


def test_seul_le_pco_du_module_demande(client, demo, faux):
    sid = _feu(client, demo)
    assert client.post(URL.format(sid=sid), headers=auth(demo("citoyen.elkseur"))).status_code == 403
    assert client.post(URL.format(sid=sid), headers=auth(demo("agent.m1.elkseur"))).status_code == 403
    assert client.post(URL.format(sid=sid), headers=auth(demo("apc.elkseur"))).status_code == 403
    # PCO de la Protection civile d'une autre commune : il ne voit pas ce signalement.
    assert client.post(URL.format(sid=sid), headers=auth(demo("resp.m1.bejaia"))).status_code == 404
    # PCO d'un module en alerte : il part quand la Protection civile lui demande un renfort (même règle qu'à la main).
    numero = _renfort_possible()
    res = client.post(URL.format(sid=sid), headers=auth(demo(f"resp.m{numero}.elkseur")))
    assert res.status_code in (404, 409), res.text
    p = _proposer(client, demo(PCO), sid)
    # Valider ou donner un avis sur la proposition d'un autre : introuvable.
    for compte in ("resp.m1.bejaia", f"resp.m{numero}.elkseur"):
        assert client.post(f"/api/propositions-moyens/{p['id']}/valider", headers=auth(demo(compte)),
                           json={"taches": [{"code": "T1-1", "priorite": 1}]}).status_code in (403, 404)
    assert client.post(f"/api/propositions-moyens/{p['id']}/valider", headers=auth(demo("citoyen.elkseur")),
                       json={}).status_code == 403


def test_signalement_non_confirme_refuse(client, demo, faux):
    sid = _feu(client, demo, gravite=None)
    _proposer(client, demo(PCO), sid, attendu=409)


# ---------------------------------------------------------------------- contrôles du serveur


def test_les_lignes_fausses_sont_retirees_et_comptees(client, demo, faux):
    sid = _feu(client, demo)
    possibles = _modules_c4()
    absent = next(n for n in range(2, 14) if n not in possibles)
    numero = _renfort_possible()
    faux.reponse = {
        "agents": 40,
        "taches": [{"code": "T1-1", "priorite": 1}, {"code": "T9-1", "priorite": 1}, {"code": "T1-2", "priorite": 7},
                   {"code": "T1-1", "priorite": 2}, "n'importe quoi"],
        "renforts": [
            {"module": 99, "agents": 2},
            {"module": absent, "agents": 2},
            {"module": numero, "agents": 2, "moyens": [{"type": "fusee", "quantite": 1}]},
            {"module": numero, "agents": 1},
        ],
    }
    p = _proposer(client, demo(PCO), sid)
    motifs = sorted((r["partie"], r["motif"]) for r in p["retirees"])
    assert motifs == sorted([
        ("agents", "nombre_superieur_agents_libres"),
        ("taches", "tache_inexistante"), ("taches", "priorite_invalide"), ("taches", "doublon"),
        ("taches", "ligne_illisible"),
        ("renforts", "module_inexistant"), ("renforts", "module_non_prevu"), ("moyens", "moyen_inexistant"),
        ("renforts", "doublon"),
    ])
    assert p["agents"] == [] and [t["code"] for t in p["taches"]] == ["T1-1"]
    assert [(r["module_numero"], r["moyens"]) for r in p["renforts"]] == [(numero, [])]


def test_moyens_de_l_inventaire_seulement(client, demo, faux):
    sid = _feu(client, demo)
    _proposer(client, demo(PCO), sid)
    disponibles = {m["module"]: m["types"] for m in faux.recus[0]["moyens_disponibles"]}
    numero, types = next((n, t) for n, t in disponibles.items() if t)
    type_, total = next(iter(types.items()))
    faux.reponse = {"renforts": [{"module": numero, "agents": 1, "moyens": [
        {"type": type_, "quantite": 1}, {"type": type_, "quantite": 1}]}]}
    p = _proposer(client, demo(PCO), sid)
    assert p["renforts"][0]["moyens"] == [{"type": type_, "quantite": 1}]
    assert [r["motif"] for r in p["retirees"]] == ["doublon"]
    faux.reponse = {"renforts": [{"module": numero, "agents": 1, "moyens": [{"type": type_, "quantite": total + 1}]}]}
    p = _proposer(client, demo(PCO), sid)
    assert p["renforts"][0]["moyens"] == [] and [r["motif"] for r in p["retirees"]] == ["nombre_invalide"]


def test_rien_de_valable_pas_assez_d_elements(client, demo, faux):
    sid = _feu(client, demo)
    faux.reponse = {"agents": 0, "taches": [{"code": "X", "priorite": 1}], "renforts": [{"module": 99, "agents": 1}]}
    p = _proposer(client, demo(PCO), sid)
    assert p["statut"] == "insuffisante" and len(p["retirees"]) == 3
    assert "taches" in p["manques"] and "photo" in p["manques"]
    res = client.post(f"/api/propositions-moyens/{p['id']}/valider", headers=auth(demo(PCO)),
                      json={"taches": [{"code": "T1-1", "priorite": 1}]})
    assert res.status_code == 409


def test_renfort_reserve_a_la_protection_civile(client, demo):
    """Dans le code, seule la Protection civile demande des renforts : la ligne d'un autre module est retirée."""
    sid = _feu(client, demo)
    with database.new_session() as db:
        pco_m2 = db.scalar(select(User).where(User.email == "resp.m2.elkseur@cadm.dz"))
        signalement = db.get(Signalement, sid)
        lignes, retirees = PropositionService(db)._relire(
            {"renforts": [{"module": 3, "agents": 1}]}, pco_m2, signalement, [], [], {})
    assert lignes["renforts"] == [] and retirees == [{"partie": "renforts", "motif": "renfort_reserve_protection_civile"}]


# ---------------------------------------------------------------------- valider : les mêmes routes qu'à la main


def test_la_validation_lance_l_intervention_et_passe_par_le_circuit_des_renforts(client, demo, faux):
    sid = _feu(client, demo)
    numero = _renfort_possible()
    faux.reponse = {"agents": 1, "taches": [{"code": "T1-1", "priorite": 1}],
                    "renforts": [{"module": numero, "agents": 3, "moyens": []}]}
    p = _proposer(client, demo(PCO), sid)
    autre = next(a for a in p["agents_libres"] if a["agent_id"] != p["agents"][0]["agent_id"])
    # Le PCO change le nom (liste prédéfinie), garde la tâche, baisse le nombre d'agents du renfort.
    res = client.post(f"/api/propositions-moyens/{p['id']}/valider", headers=auth(demo(PCO)), json={
        "agents": [autre["agent_id"]], "taches": [{"code": "T1-1", "priorite": 1}],
        "renforts": [{"module_id": _module_id(numero), "agents": 2, "moyens": []}],
    })
    assert res.status_code == 200, res.text
    v = res.json()
    assert v["statut"] == "validee" and v["resultat"]["intervention_lancee"] is True
    (intervention,) = _interventions(sid)
    assert [a.agent_id for a in intervention.affectations] == [autre["agent_id"]]
    # Circuit L1/L4 : la demande attend la validation du PCF de la Protection civile, rien n'est court-circuité.
    (appui,) = _appuis(sid)
    assert appui.etat == "a_valider" and appui.validation is None
    assert "Agents souhaités : 2." in (appui.message or "")
    assert [r["etat"] for r in v["resultat"]["renforts"]] == ["a_valider"]
    # Mêmes traces qu'à la main, plus la validation de la proposition.
    assert _journal("INTERVENTION_LANCEE") and _journal("RENFORT_DEMANDE")
    (ligne,) = _journal("PROPOSITION_MOYENS_VALIDEE")
    assert ligne.details["modifiee"] is True and ligne.details["taches"] == ["T1-1"]
    # Une seule validation.
    assert client.post(f"/api/propositions-moyens/{p['id']}/valider", headers=auth(demo(PCO)),
                       json={"taches": [{"code": "T1-1", "priorite": 1}]}).status_code == 409


def test_un_agent_une_mission(client, demo, faux):
    premier = _feu(client, demo)
    faux.reponse = {"agents": 1}
    p = _proposer(client, demo(PCO), premier)
    envoye = p["agents"][0]["agent_id"]
    assert client.post(f"/api/propositions-moyens/{p['id']}/valider", headers=auth(demo(PCO)),
                       json={"agents": [envoye]}).status_code == 200
    second = _feu(client, demo)
    q = _proposer(client, demo(PCO), second)
    assert envoye not in {a["agent_id"] for a in q["agents_libres"]}
    # Le PCO qui remet quand même cet agent : refusé comme à la main (409), rien n'est envoyé (tout ou rien).
    res = client.post(f"/api/propositions-moyens/{q['id']}/valider", headers=auth(demo(PCO)), json={
        "agents": [envoye], "taches": [{"code": "T1-1", "priorite": 1}]})
    assert res.status_code == 409, res.text
    assert _interventions(second) == []
    assert client.get(URL.format(sid=second), headers=auth(demo(PCO))).json()["statut"] == "proposee"


def test_validation_vide_ou_fausse_refusee(client, demo, faux):
    sid = _feu(client, demo)
    faux.reponse = {"agents": 1}
    p = _proposer(client, demo(PCO), sid)
    url = f"/api/propositions-moyens/{p['id']}/valider"
    assert client.post(url, headers=auth(demo(PCO)), json={}).status_code == 422
    assert client.post(url, headers=auth(demo(PCO)), json={"taches": [{"code": "T5-1", "priorite": 1}]}).status_code == 422
    assert client.post(url, headers=auth(demo(PCO)), json={"renforts": [
        {"module_id": _module_id(1), "agents": 1, "moyens": [{"type": "fusee", "quantite": 1}]}]}).status_code == 422
    assert _interventions(sid) == []


# ---------------------------------------------------------------------- sans IA


def test_ia_eteinte_regles_simples_sans_ia(client, demo, monkeypatch):
    monkeypatch.setattr(get_settings(), "proposition_ia_active", False)
    sid = _feu(client, demo, gravite=3)
    p = _proposer(client, demo(PCO), sid)
    assert p["mode"] == "regles" and p["repli"] == "desactivee" and p["statut"] == "proposee"
    assert len(p["agents"]) == min(3, len(p["agents_libres"]))
    assert [t["code"] for t in p["taches"]] == ["T1-1", "T1-2", "T1-3"] and p["taches"][0]["priorite"] == 1
    attendus = sorted(n for n in _modules_c4() if n != 1)
    assert [r["module_numero"] for r in p["renforts"]] == attendus
    assert all(r["agents"] == 2 and r["moyens"] == [] for r in p["renforts"])
    # Gravité 2 : pas de renfort par les règles.
    sid2 = _feu(client, demo, gravite=2)
    assert _proposer(client, demo(PCO), sid2)["renforts"] == []


def test_ia_trop_lente_regles_simples(client, demo, monkeypatch):
    monkeypatch.setattr(get_settings(), "proposition_ia_active", True)

    def lent(self, *args, **kwargs):
        raise httpx.ReadTimeout("trop lent")

    monkeypatch.setattr(httpx.Client, "post", lent)
    sid = _feu(client, demo)
    p = _proposer(client, demo(PCO), sid)
    assert p["mode"] == "regles" and p["repli"] == "trop_lent" and p["taches"]


def test_ia_reponse_illisible_regles_simples(client, demo, monkeypatch):
    monkeypatch.setattr(get_settings(), "proposition_ia_active", True)

    class Reponse:
        status_code = 200

        @staticmethod
        def json():
            return ["pas", "un", "objet"]

    monkeypatch.setattr(httpx.Client, "post", lambda self, *a, **k: Reponse())
    sid = _feu(client, demo)
    assert _proposer(client, demo(PCO), sid)["repli"] == "reponse_non_conforme"


# ---------------------------------------------------------------------- distance et exercice


def _plan_reel(client, demo) -> int:
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")), json={
        "evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": False})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _position(plan_id: int, compte_id: int, lat: float, lng: float, exercice: bool = False) -> None:
    with database.new_session() as db:
        db.add(PositionSuivi(plan_id=plan_id, compte_id=compte_id, fonction="agent", module_id=_module_id(1),
                             latitude=lat, longitude=lng, source="gps", releve_le=datetime.now(UTC),
                             exercice=exercice))
        db.commit()


def test_les_plus_proches_d_abord_et_jamais_l_exercice_avec_le_reel(client, demo, faux, monkeypatch):
    pid = _plan_reel(client, demo)
    sid = _feu(client, demo)
    loin = _id(client, demo("agent.m1.elkseur"))
    p = _proposer(client, demo(PCO), sid)
    proche = next(a["agent_id"] for a in p["agents_libres"] if a["agent_id"] != loin)
    _position(pid, proche, 36.6801, 4.8501)
    _position(pid, loin, 36.75, 4.95)
    faux.reponse = {"agents": 2}
    p = _proposer(client, demo(PCO), sid)
    assert [a["agent_id"] for a in p["agents"]] == [proche, loin]
    assert p["agents"][0]["distance_km"] < p["agents"][1]["distance_km"]
    # Exercice : la proposition est marquée, le modèle le sait, et les positions du plan réel ne servent pas.
    monkeypatch.setattr(svc, "marqueur_exercice_objet", lambda db, t, i: True)
    e = _proposer(client, demo(PCO), sid)
    assert e["exercice"] is True and faux.recus[-1]["exercice"] is True
    assert all(a["distance_km"] is None for a in e["agents"])
    (ligne,) = [j for j in _journal("PROPOSITION_MOYENS_DEMANDEE") if j.details["proposition"] == e["id"]]
    assert ligne.details["exercice"] is True
    # Une proposition d'exercice ne se valide pas sur une situation devenue réelle (et inversement).
    monkeypatch.setattr(svc, "marqueur_exercice_objet", lambda db, t, i: False)
    res = client.post(f"/api/propositions-moyens/{e['id']}/valider", headers=auth(demo(PCO)),
                      json={"taches": [{"code": "T1-1", "priorite": 1}]})
    assert res.status_code == 409


# ---------------------------------------------------------------------- avis


def test_avis_utile_ou_pas_utile_avec_motif_predefini(client, demo, faux):
    sid = _feu(client, demo)
    p = _proposer(client, demo(PCO), sid)
    url = f"/api/propositions-moyens/{p['id']}/avis"
    assert client.put(url, headers=auth(demo(PCO)), json={"avis": "utile", "motif": "trop_d_agents"}).status_code == 422
    assert client.put(url, headers=auth(demo(PCO)), json={"avis": "bof", "motif": "autre"}).status_code == 422
    assert client.put(url, headers=auth(demo(PCO)), json={"avis": "pas_utile", "motif": "autre"}).status_code == 422
    res = client.put(url, headers=auth(demo(PCO)), json={"avis": "pas_utile", "motif": "renfort_manquant"})
    assert res.status_code == 200 and res.json()["avis"] == "pas_utile"
    assert client.put(url, headers=auth(demo("resp.m1.bejaia")), json={"avis": "utile", "motif": "conforme"}).status_code == 404
    (ligne,) = _journal("PROPOSITION_MOYENS_AVIS")
    assert ligne.details["motif"] == "renfort_manquant"


def test_referentiel_en_francais_et_en_arabe(client, demo):
    res = client.get("/api/propositions-moyens/referentiel", headers=auth(demo(PCO)))
    assert res.status_code == 200
    r = res.json()
    assert [t["code"] for t in r["taches"]] == ["T1-1", "T1-2", "T1-3"]
    for liste in [r["taches"], r["priorites"], r["types_moyen"], r["motifs_retrait"], r["manques"],
                  *r["motifs_avis"].values()]:
        assert all(x["fr"] and x["ar"] and x["fr"] != x["ar"] for x in liste)
    assert client.get("/api/propositions-moyens/referentiel", headers=auth(demo("citoyen.elkseur"))).status_code == 403


# ---------------------------------------------------------------------------------------- écran (fichiers lus)

RACINE = __import__("pathlib").Path(__file__).resolve().parents[2]


def test_l_ecran_a_le_bandeau_et_tous_ses_textes_en_francais_et_en_arabe():
    import re

    from app.modules.proposition_ia.referentiel import AGENTS_PAR_LIGNE_MAX, PRECISION_MAX

    ecran = (RACINE / "frontend/src/presentation/pro/PropositionMoyens.tsx").read_text(encoding="utf-8")
    textes = (RACINE / "frontend/src/application/i18n/suite7.ts").read_text(encoding="utf-8")
    fr, ar = textes.split("export const S7_AR")
    assert '"s7.pm.bandeau": "Aide à la décision : c\'est vous qui décidez"' in fr
    cles = set(re.findall(r'"(s7\.pm\.[A-Za-z_.]+)"', ecran))
    cles |= {f"s7.pm.repli.{c}" for c in modele.CODES_ECHEC} | {f"s7.pm.avis.{a}" for a in ("utile", "pas_utile")}
    for cle in cles:
        assert f'"{cle}"' in fr and f'"{cle}"' in ar, cle
    domaine = (RACINE / "frontend/src/domain/propositionMoyens.ts").read_text(encoding="utf-8")
    assert f"AGENTS_PAR_LIGNE_MAX = {AGENTS_PAR_LIGNE_MAX};" in domaine and f"PRECISION_AVIS_MAX = {PRECISION_MAX};" in domaine
    # Rien ne part sans le clic : la seule écriture de l'écran est derrière le bouton « Valider ».
    assert ecran.count("propositionActions.valider(") == 1 and 'onClick={() => void valider()}' in ecran
    page = (RACINE / "frontend/src/presentation/pro/pages/AlertesModulePage.tsx").read_text(encoding="utf-8")
    assert "<PropositionMoyensBloc" in page
