"""Suite 7, tâche 49 : le PCO de la Protection civile corrige le type d'un signalement (souvent d'après la photo).

Constaté le 16/12 : « Incendie de forêt » signalé avec une photo d'inondation ; l'écart s'affiche mais rien ne permet de
corriger. Règles : seul le PCO de la Protection civile corrige, tant que le signalement n'est ni rejeté ni clos ; motif
prédéfini ; historique et journal ; les modules suivent le nouveau type ; l'IA ne corrige jamais seule ; un exercice
reste un exercice.
"""

import pytest
from sqlalchemy import select

from app import tasks
from app.core import database
from app.core.config import get_settings
from app.modules.analyse_photo import client as cl
from app.modules.analyse_photo import service as svc
from app.modules.analyse_photo.client import ResultatAnalyse
from app.modules.journal.models import Journal
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans import perimetre
from app.modules.signalements.models import CorrectionType, Signalement
from app.modules.signalements.referentiels import Statut
from tests.conftest import PNG, auth, create_signalement, register

PCO = "resp.m1.elkseur"
PCO_BEJAIA = "resp.m1.bejaia"
PHOTO = {"photo": ("p.png", PNG, "image/png")}
CORRIGER = {"categorie": "inondation", "motif": "photo", "precision": ""}

INONDATION_VUE = {
    "elements": [{"element": "inondation", "confiance": "forte"}],
    "degats_visibles": "legers",
    "passage": "gene",
    "personnes_visibles": "non",
    "personnes_en_danger": "non",
    "qualite": "bonne",
    "hors_sujet": False,
    "description": "Une rue couverte d'eau.",
}


@pytest.fixture
def photo_inondation(monkeypatch):
    """Analyse active, faux modèle qui voit une inondation."""
    settings = get_settings()
    monkeypatch.setattr(settings, "analyse_photo_active", True)
    monkeypatch.setattr(settings, "analyse_photo_delais_essais_secondes", [0, 0])
    monkeypatch.setattr(
        svc,
        "analyser_fichier",
        lambda chemin: ResultatAnalyse(analyse=cl.controler_analyse(INONDATION_VUE), modele="faux-modele", duree_ms=1),
    )


def _feu(client, citoyen: str) -> int:
    res = create_signalement(client, citoyen, categorie="incendie_foret", files=PHOTO)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _corriger(client, token, sid, **corps):
    return client.post(f"/api/signalements/{sid}/corriger-type", headers=auth(token), json={**CORRIGER, **corps})


def _detail(client, token, sid) -> dict:
    return client.get(f"/api/signalements/{sid}", headers=auth(token)).json()


def _notifs(client, token, evenement) -> list[dict]:
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _journal(action: str, sid: int) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action, Journal.objet_id == sid)))


def _modules(type_code: str) -> set[int]:
    with database.new_session() as db:
        return {m.numero for m in ModuleRepository(db).modules_for(type_code, "urgence")}


# ------------------------------------------------------------------------------------------------- bouton et IA


def test_ecart_propose_le_type_vu_sur_la_photo_sans_rien_changer(client, demo, photo_inondation):
    citoyen = register(client, "feu@test.dz")
    sid = _feu(client, citoyen)
    tasks.analyser_photos()
    vue = client.get(f"/api/signalements/{sid}/analyse-photo", headers=auth(demo(PCO))).json()
    assert vue["croisement"]["type"]["accord"] == "ecart"
    assert vue["peut_corriger_type"] is True and vue["types_proposes"] == ["inondation"]
    # L'IA ne corrige jamais seule : sans clic du PCO, le signalement garde son type.
    assert _detail(client, demo(PCO), sid)["categorie"] == "incendie_foret"
    assert _detail(client, citoyen, sid)["categorie"] == "incendie_foret"
    assert _journal("SIGNALEMENT_TYPE_CORRIGE", sid) == []


def test_les_autres_comptes_ne_voient_pas_de_bouton(client, demo, photo_inondation):
    sid = _feu(client, register(client, "feu2@test.dz"))
    tasks.analyser_photos()
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(PCO)), json={"gravite": 2}).status_code == 200
    # Un PCO d'un autre module prévenu lit l'analyse mais ne corrige pas.
    autre = next(n for n in sorted(_modules("C4")) if n not in (1, 2))
    vue = client.get(f"/api/signalements/{sid}/analyse-photo", headers=auth(demo(f"resp.m{autre}.elkseur"))).json()
    assert vue["peut_corriger_type"] is False and vue["types_proposes"] == []


# ------------------------------------------------------------------------------------------------------- droits


def test_seul_le_pco_de_la_protection_civile_corrige(client, demo):
    citoyen = register(client, "droits@test.dz")
    sid = _feu(client, citoyen)
    assert _corriger(client, citoyen, sid).status_code == 403  # citoyen (pas la permission)
    assert _corriger(client, demo("pcf.elkseur"), sid).status_code == 403  # PCF
    assert _corriger(client, demo("agent.m1.elkseur"), sid).status_code == 403  # agent
    assert _corriger(client, demo("apc.elkseur"), sid).status_code == 403  # autorité
    assert _corriger(client, demo(PCO_BEJAIA), sid).status_code == 404  # autre commune : il ne le voit pas
    assert _detail(client, demo(PCO), sid)["categorie"] == "incendie_foret"
    res = _corriger(client, demo(PCO), sid)
    assert res.status_code == 200, res.text
    assert res.json()["categorie"] == "inondation" and res.json()["type_code"] == "C2"


def test_pco_d_un_autre_module_refuse(client, demo):
    sid = _feu(client, register(client, "m2@test.dz"))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(PCO)), json={"gravite": 2}).status_code == 200
    assert _corriger(client, demo("resp.m2.elkseur"), sid).status_code == 403


@pytest.mark.parametrize(
    ("corps", "code"),
    [
        ({"categorie": "incendie_foret"}, 409),  # même type
        ({"categorie": "autre"}, 422),  # ancien type plus proposé
        ({"categorie": "texte libre"}, 422),
        ({"motif": "autre"}, 422),  # motif hors liste
        ({"precision": "x" * 301}, 422),
    ],
)
def test_valeurs_refusees(client, demo, corps, code):
    sid = _feu(client, register(client, "valeurs@test.dz"))
    assert _corriger(client, demo(PCO), sid, **corps).status_code == code
    assert _detail(client, demo(PCO), sid)["categorie"] == "incendie_foret"


def test_rejete_ou_clos_ne_se_corrige_plus(client, demo):
    sid = _feu(client, register(client, "rejet@test.dz"))
    assert client.post(f"/api/signalements/{sid}/rejeter", headers=auth(demo(PCO)), json={"nature": "bonne_foi", "motif": "Fausse alerte vérifiée."}).status_code == 200
    assert _corriger(client, demo(PCO), sid).status_code == 409
    sid2 = _feu(client, register(client, "clos@test.dz"))
    with database.new_session() as db:
        db.get(Signalement, sid2).statut = Statut.CLOS
        db.commit()
    assert _corriger(client, demo(PCO), sid2).status_code == 409


# ------------------------------------------------------------------------------------------------- historique


def test_historique_journal_et_vue_du_citoyen(client, demo):
    citoyen = register(client, "histo@test.dz")
    sid = _feu(client, citoyen)
    res = _corriger(client, demo(PCO), sid, motif="appel_verification", precision="Le voisin confirme l'eau.")
    assert res.status_code == 200
    historique = res.json()["corrections_type"]
    assert len(historique) == 1
    ligne = historique[0]
    assert (ligne["ancienne_categorie"], ligne["nouvelle_categorie"]) == ("incendie_foret", "inondation")
    assert ligne["motif"] == "appel_verification" and ligne["motif_libelle_ar"]
    assert ligne["precision"] == "Le voisin confirme l'eau." and ligne["le"]
    assert ligne["auteur"]["role_code"] == "responsable_module"
    journal = _journal("SIGNALEMENT_TYPE_CORRIGE", sid)
    assert len(journal) == 1 and journal[0].acteur_id is not None
    assert journal[0].details["ancien_type"] == "Incendie de forêt" and journal[0].details["nouveau_type"] == "Inondation"
    assert journal[0].details["motif"] == "appel_verification"
    # Le citoyen voit le nouveau type, sans l'historique ni le nom du PCO.
    vue = _detail(client, citoyen, sid)
    assert vue["categorie"] == "inondation" and vue["type_corrige"] is True and "corrections_type" not in vue
    # Une deuxième correction s'ajoute à l'historique.
    assert _corriger(client, demo(PCO), sid, categorie="submersion_marine", motif="constat_sur_place").status_code == 200
    assert [c["nouvelle_categorie"] for c in _detail(client, demo(PCO), sid)["corrections_type"]] == [
        "inondation",
        "submersion_marine",
    ]


def test_avant_confirmation_seule_la_protection_civile_est_prevenue(client, demo):
    """Avant la confirmation, seul le module 1 a l'alerte : la correction ne prévient personne d'autre, et c'est le
    nouveau type qui décide des modules à la confirmation (OC-11)."""
    sid = _feu(client, register(client, "avant@test.dz"))
    assert _corriger(client, demo(PCO), sid).status_code == 200
    assert _detail(client, demo(PCO), sid)["modules_alertes"] == [1]
    assert _journal("MODULES_ALERTES_CORRECTION", sid) == []
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(PCO)), json={"gravite": 2})
    assert res.status_code == 200
    assert set(res.json()["modules_alertes"]) - {2} == _modules("C2") - {2} | {1}


# -------------------------------------------------------------------------------------------- modules prévenus


def test_apres_confirmation_les_modules_suivent_le_nouveau_type(client, demo):
    sid = _feu(client, register(client, "apres@test.dz"))
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(PCO)), json={"gravite": 3})
    assert res.status_code == 200
    avant = set(res.json()["modules_alertes"])
    c4, c2 = _modules("C4"), _modules("C2")
    nouveaux = sorted(c2 - c4 - {1, 2})
    plus_concernes = sorted(c4 - c2 - {1, 2})
    assert nouveaux or plus_concernes, "le jeu de démonstration doit faire changer des modules de C4 à C2"

    res = _corriger(client, demo(PCO), sid)
    assert res.status_code == 200, res.text
    apres = set(res.json()["modules_alertes"])
    assert apres == avant | set(nouveaux)
    for numero in nouveaux:
        notes = _notifs(client, demo(f"resp.m{numero}.elkseur"), "ALERTE_CONFIRMEE")
        assert any("Type corrigé par la Protection civile" in n["message"] for n in notes), numero
    for numero in plus_concernes:
        notes = _notifs(client, demo(f"resp.m{numero}.elkseur"), "ALERTE_NE_CONCERNE_PLUS")
        assert len(notes) == 1 and "ne concerne plus votre module" in notes[0]["message"] and notes[0]["message_ar"]
    # Le module 2 (associé à toute alerte confirmée) et les modules qui restent concernés ne reçoivent rien de neuf.
    for numero in (2, *sorted(c4 & c2 - {1, 2})):
        assert _notifs(client, demo(f"resp.m{numero}.elkseur"), "ALERTE_NE_CONCERNE_PLUS") == []
    journal = _journal("MODULES_ALERTES_CORRECTION", sid)
    assert len(journal) == 1
    assert journal[0].details["modules"] == nouveaux and journal[0].details["plus_concernes"] == plus_concernes
    # Rien d'autre : statut, gravité et interventions inchangés.
    detail = _detail(client, demo(PCO), sid)
    assert detail["statut"] == "confirme" and detail["gravite"] == 3 and detail["interventions"] == []


def test_meme_categorie_aucun_module_change(client, demo):
    """Inondation → submersion marine : même catégorie C2, mêmes modules : personne n'est dérangé."""
    res = create_signalement(client, register(client, "c2@test.dz"), categorie="inondation")
    sid = res.json()["id"]
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(PCO)), json={"gravite": 2}).status_code == 200
    avant = _detail(client, demo(PCO), sid)["modules_alertes"]
    assert _corriger(client, demo(PCO), sid, categorie="submersion_marine").status_code == 200
    assert _detail(client, demo(PCO), sid)["modules_alertes"] == avant
    assert _journal("MODULES_ALERTES_CORRECTION", sid) == []


# ------------------------------------------------------------------------------------------------------ exercice


def test_un_signalement_d_exercice_reste_d_exercice(client, demo, monkeypatch):
    """Le marqueur d'exercice d'un signalement ne dépend pas de son type (plans/perimetre.py) : on force un
    signalement d'exercice et la correction garde le marqueur sur ses notifications et son journal."""
    sid = _feu(client, register(client, "exo@test.dz"))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(PCO)), json={"gravite": 2}).status_code == 200
    monkeypatch.setattr(perimetre, "marqueur_exercice_objet", lambda db, objet_type, objet_id: objet_id == sid)
    assert _corriger(client, demo(PCO), sid).status_code == 200
    journal = _journal("SIGNALEMENT_TYPE_CORRIGE", sid)
    assert journal[0].details.get("exercice") is True
    nouveaux = sorted(_modules("C2") - _modules("C4") - {1, 2})
    plus_concernes = sorted(_modules("C4") - _modules("C2") - {1, 2})
    for numero, evenement in [*((n, "ALERTE_CONFIRMEE") for n in nouveaux), *((n, "ALERTE_NE_CONCERNE_PLUS") for n in plus_concernes)]:
        notes = [n for n in _notifs(client, demo(f"resp.m{numero}.elkseur"), evenement) if "corrig" in n["message"]]
        assert notes and all(n["message"].startswith("[EXERCICE]") for n in notes), (numero, evenement)


def test_anonymisation_efface_la_precision(client, demo):
    from app.modules.donnees_personnelles.purge import anonymiser_signalement

    sid = _feu(client, register(client, "anon@test.dz"))
    assert _corriger(client, demo(PCO), sid, precision="Appel de M. Untel au 0555.").status_code == 200
    with database.new_session() as db:
        anonymiser_signalement(db, db.get(Signalement, sid))
        db.commit()
        ligne = db.scalar(select(CorrectionType).where(CorrectionType.signalement_id == sid))
        assert ligne.precision == "" and ligne.nouvelle_categorie == "inondation"


# ---------------------------------------------------------------------------------------- écran (fichiers lus)

RACINE = __import__("pathlib").Path(__file__).resolve().parents[2]


def test_l_ecran_reprend_les_listes_du_serveur_en_francais_et_en_arabe():
    import re

    from app.modules.analyse_photo.referentiels import TYPE_PROPOSE
    from app.modules.signalements.referentiels import EVENEMENTS, MOTIFS_CORRECTION_TYPE, PRECISION_CORRECTION_MAX

    domaine = (RACINE / "frontend/src/domain/signalement.ts").read_text(encoding="utf-8")
    bloc = re.search(r"TYPES_EVENEMENT = \[(.*?)\] as const", domaine, re.S).group(1)
    assert re.findall(r'"([a-z_]+)"', bloc) == list(EVENEMENTS)
    motifs = re.search(r"MOTIFS_CORRECTION_TYPE = \[(.*?)\] as const", domaine, re.S).group(1)
    assert re.findall(r'"([a-z_]+)"', motifs) == list(MOTIFS_CORRECTION_TYPE)
    assert f"PRECISION_CORRECTION_MAX = {PRECISION_CORRECTION_MAX};" in domaine
    assert set(TYPE_PROPOSE.values()) <= set(EVENEMENTS)

    textes = (RACINE / "frontend/src/application/i18n/suite7.ts").read_text(encoding="utf-8")
    fr, ar = textes.split("export const S7_AR")
    for code in [*EVENEMENTS, *(f"motif.{m}" for m in MOTIFS_CORRECTION_TYPE)]:
        cle = f'"s7.evt.{code}"' if not code.startswith("motif.") else f'"s7.ct.{code}"'
        assert cle in fr and cle in ar, cle
    assert re.findall(r'^\s+"(s7\.[^"]+)"', fr, re.M) == re.findall(r'^\s+"(s7\.[^"]+)"', ar, re.M)
    bloc_ecran = (RACINE / "frontend/src/presentation/pro/AnalysePhotoBloc.tsx").read_text(encoding="utf-8")
    # Jamais pré-rempli : aucun type n'est choisi tant que le PCO ne clique pas.
    assert "useState<string | null>(null)" in bloc_ecran and "corrigerType" in bloc_ecran
