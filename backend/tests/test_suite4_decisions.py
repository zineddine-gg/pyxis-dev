"""Suite 4, tâche 26 : décisions de l'utilisateur sur les points à faire valider de la suite 3."""

from __future__ import annotations

import re
from pathlib import Path

from tests.conftest import auth, create_signalement, register

RACINE = Path(__file__).resolve().parents[2]
CI = RACINE / ".github" / "workflows" / "ci.yml"


# ---------------------------------------------------------------------- 5. CI sur Node 24


def test_ci_sur_node_24_sans_action_node_20():
    """Node 24 LTS dans la CI, et aucune action qui vise encore Node 20 (avertissement dans le journal)."""
    ci = CI.read_text(encoding="utf-8")
    versions = re.findall(r'node-version:\s*"?(\d+)', ci)
    assert versions and set(versions) == {"24"}
    # Actions qui visent Node 20 (champ runs.using de leur action.yml) : interdites.
    for ancienne in ("actions/upload-artifact@v5", "actions/upload-artifact@v4", "actions/checkout@v4",
                     "actions/setup-node@v4", "actions/setup-python@v5", "actions/cache@v4"):
        assert ancienne not in ci
    assert "actions/upload-artifact@v6" in ci
    assert '"suite4-*"' in ci


# ---------------------------------------------------------------------- 7. Aucune adresse dans le journal


def test_journaliser_retire_toute_adresse_electronique(db):
    from app.modules.journal.service import ADRESSE_RETIREE, journaliser

    entree = journaliser(db, None, "ESSAI", "utilisateur", 7, email="a.b@cadm.dz", courriel="c@x.dz",
                         motif="doublon signalé par jean.dupont@exemple.dz",
                         changements={"email": "x@y.dz", "nom": "Ali", "contacts": ["k@m.dz", "0550"]}, nombre=2)
    texte = repr(entree.details)
    assert "@" not in texte
    assert "email" not in entree.details and "courriel" not in entree.details
    assert entree.details["motif"] == f"doublon signalé par {ADRESSE_RETIREE}"
    assert entree.details["changements"] == {"nom": "Ali", "contacts": [ADRESSE_RETIREE, "0550"]}
    assert entree.details["nombre"] == 2 and entree.objet_id == 7


def test_bannir_et_reactiver_sans_adresse_dans_le_journal(client, admin_token):
    citoyen = register(client, "banni.essai@cadm.dz")
    create_signalement(client, citoyen)
    compte = client.get("/api/auth/me", headers=auth(citoyen)).json()["id"]
    assert client.post(f"/api/admin/signalements/auteurs/{compte}/bannir", headers=auth(admin_token),
                       json={"motif": "faux_repetes"}).status_code == 200
    assert client.post(f"/api/admin/signalements/auteurs/{compte}/reactiver",
                       headers=auth(admin_token)).status_code == 200
    for action in ("COMPTE_BANNI", "COMPTE_REACTIVE"):
        entree = client.get("/api/journal", headers=auth(admin_token), params={"action": action}).json()[0]
        assert entree["objet_id"] == compte and "@" not in repr(entree["details"])


def test_creation_de_compte_sans_adresse_dans_le_journal(client, admin_token):
    territoires = client.get("/api/territoires", headers=auth(admin_token)).json()
    commune = next(t for t in territoires if t["type"] == "commune")
    cree = client.post("/api/utilisateurs", headers=auth(admin_token),
                       json={"nom_complet": "Essai Journal", "email": "essai.journal@cadm.dz",
                             "mot_de_passe": "Essai-Journal-2026!", "role_code": "citoyen",
                             "territoire_id": commune["id"]})
    assert cree.status_code in (200, 201), cree.text
    entree = client.get("/api/journal", headers=auth(admin_token), params={"action": "COMPTE_CREE"}).json()[0]
    assert entree["objet_id"] == cree.json()["id"] and "@" not in repr(entree["details"])



# ---------------------------------------------------------------------- 2. Copie du plan figée à l'approbation


def _soumettre(db, sg_email: str) -> int:
    from app.modules.auth.repository import UserRepository
    from app.modules.redaction.service import RedactionService

    plan = RedactionService(db).ouvrir(UserRepository(db).get_by_email(sg_email))
    plan.etat = "soumis"  # contrôles et commission testés ailleurs
    db.commit()
    return plan.id


def _approuver(client, demo, pid: int, autorite: str):
    from tests.plan_orsec_l5 import DELIBERATION, deposer_scan, joindre_deliberation, rendre_pret

    rendre_pret(pid)
    deposer_scan(client, demo(autorite), pid)
    joindre_deliberation(client, demo(autorite), pid)
    res = client.post(f"/api/plans-orsec/{pid}/decision", headers=auth(demo(autorite)),
                      json={"approuver": True, "arrete_numero": "12/2026", **DELIBERATION})
    assert res.status_code == 200, res.text
    return res.json()


def test_plan_de_wilaya_approuve_lu_dans_sa_copie_figee(client, demo, db):
    from app.modules.redaction.models import PlanOrsec

    directeur = auth(demo("directeur.m7"))
    reserve = client.post("/api/moyens", headers=directeur,
                          json={"designation": "Tentes familiales (réserve)", "type": "reserve", "quantite": 500})
    assert reserve.status_code == 201, reserve.text
    pid = _soumettre(db, "sg.wilaya@cadm.dz")
    url = f"/api/plans-orsec/{pid}/document"
    avant = client.get(url, headers=auth(demo("sg.wilaya"))).json()
    assert avant["fige_le"] is None and avant["moyens_a_signaler"]

    assert _approuver(client, demo, pid, "wali")["etat"] == "en_vigueur"
    fige = client.get(url, headers=auth(demo("sg.wilaya"))).json()
    assert fige["fige_le"] is not None and fige["plan"]["etat"] == "en_vigueur"
    assert [r["designation"] for r in fige["reserves"]] == ["Tentes familiales (réserve)"]
    assert fige["moyens_a_signaler"] == avant["moyens_a_signaler"]
    assert [f["id"] for f in fige["fiches"]] == [f["id"] for f in avant["fiches"]]

    # L'inventaire change après l'approbation : le document du plan, lui, ne change pas.
    client.patch(f"/api/moyens/{reserve.json()['id']}", headers=directeur, json={"quantite": 3})
    client.post("/api/moyens", headers=directeur,
                json={"designation": "Couvertures (réserve)", "type": "reserve", "quantite": 40})
    for m in fige["moyens_a_signaler"][:3]:
        client.post(f"/api/moyens/{m['moyen_id']}/controle", headers=auth(demo("directeur.m%d" % m["module_numero"])))
    apres = client.get(url, headers=auth(demo("sg.wilaya"))).json()
    assert apres["reserves"] == fige["reserves"] and apres["moyens_a_signaler"] == fige["moyens_a_signaler"]
    assert apres["moyens_calcules_le"] == fige["moyens_calcules_le"]

    # Plan archivé : plus de liste absente, la copie reste lue.
    db.execute(PlanOrsec.__table__.update().where(PlanOrsec.id == pid).values(etat="archive"))
    db.commit()
    archive = client.get(url, headers=auth(demo("sg.wilaya"))).json()
    assert archive["plan"]["etat"] == "archive" and all(f["plan_etat"] == "archive" for f in archive["fiches"])
    assert archive["reserves"] == fige["reserves"] and archive["moyens_a_signaler"] == fige["moyens_a_signaler"]


def test_fiche_02_figee_avec_le_plan_approuve(client, demo, db):
    """22/12 (décret 19-59, art. 10) : la table des modules par type d'un plan approuvé est celle de l'approbation ; un
    plan approuvé avant cette règle (copie sans la partie) garde, au démarrage, la table d'avant sa remise aux valeurs
    fixes."""
    from sqlalchemy import select

    from app.modules.organismes.models import Module, ModuleParType
    from app.modules.redaction.models import PlanOrsec
    from app.seed import TYPES, seed

    def urgence(document: dict, code: str) -> list[int]:
        return sorted(x["module_numero"] for x in document["modules_par_type"]
                      if x["type_code"] == code and x["etape"] == "urgence")

    pid = _soumettre(db, "sg.wilaya@cadm.dz")
    url = f"/api/plans-orsec/{pid}/document"
    sg = auth(demo("sg.wilaya"))
    prevus = TYPES["C4"][2]
    assert urgence(client.get(url, headers=sg).json(), "C4") == prevus  # en rédaction : la table du jour
    _approuver(client, demo, pid, "wali")

    # Révision de la table après l'approbation : le module 5 ajouté aux feux de forêts.
    m5 = db.scalar(select(Module).where(Module.numero == 5))
    db.add(ModuleParType(type_code="C4", module_id=m5.id, etape="urgence"))
    db.commit()
    fige = client.get(url, headers=sg).json()
    assert fige["fige_le"] and urgence(fige, "C4") == prevus
    assert {x["etape"] for x in fige["modules_par_type"]} == {"urgence", "rehabilitation"}

    # Copie faite avant cette règle : la partie manque, la table actuelle est affichée.
    plan = db.get(PlanOrsec, pid)
    db.refresh(plan)
    plan.document_fige = {k: v for k, v in plan.document_fige.items() if k != "modules_par_type"}
    db.commit()
    assert urgence(client.get(url, headers=sg).json(), "C4") == sorted([*prevus, 5])
    seed(db)
    db.commit()
    apres = client.get(url, headers=sg).json()
    assert urgence(apres, "C4") == sorted([*prevus, 5]) and apres["fige_le"]
    referentiel = db.scalars(select(ModuleParType).where(ModuleParType.type_code == "C4", ModuleParType.etape == "urgence"))
    assert sorted(m.module.numero for m in referentiel) == prevus  # la table du jour, elle, est remise aux valeurs fixes
    # L'écran lit la table du document avant celle du référentiel.
    page = (FRONT / "presentation" / "pro" / "pages" / "ConsultationPlanPage.tsx").read_text(encoding="utf-8")
    assert "marques(doc?.modules_par_type?.length ? doc.modules_par_type : referentiel.data?.modules_par_type)" in page


def test_plan_communal_fige_au_visa_et_fiches_lues_selon_le_compte(client, demo, db):
    from tests.plan_orsec_l5 import deposer_scan

    pid = _soumettre(db, "sg.bejaia@cadm.dz")
    assert _approuver(client, demo, pid, "apc.bejaia")["etat"] == "vise_attente"
    url = f"/api/plans-orsec/{pid}/document"
    assert client.get(url, headers=auth(demo("sg.bejaia"))).json()["fige_le"] is None  # pas encore visé
    assert deposer_scan(client, demo("wali"), pid, "visa").status_code == 200
    assert client.post(f"/api/plans-orsec/{pid}/visa", headers=auth(demo("wali")), json={"viser": True}).status_code == 200
    sg = client.get(url, headers=auth(demo("sg.bejaia"))).json()
    assert sg["fige_le"] is not None and len(sg["fiches"]) == 13
    # Le responsable d'un module ne lit que la fiche de son module, dans la copie comme dans le calcul.
    resp = client.get(url, headers=auth(demo("resp.m2.bejaia")))
    if resp.status_code == 200:
        numeros = {f["module_numero"] for f in resp.json()["fiches"]}
        assert numeros <= {2}
        assert {m["module_numero"] for m in resp.json()["moyens_a_signaler"]} <= numeros


# ---------------------------------------------------------------------- 1. Fiche vide reste vide (03ب)

FRONT = RACINE / "frontend" / "src"


def _fonction(source: str, nom: str) -> str:
    debut = source.index(f"function {nom}(")
    fin = source.find("\nfunction ", debut + 10)
    return source[debut:fin if fin > 0 else None]


def test_03b_releve_ne_reprend_pas_le_responsable_de_l_urgence():
    """03ب : cases « …… » ; ni le responsable, ni le suppléant, ni l'organisme de la fiche d'urgence."""
    f03 = _fonction((FRONT / "presentation" / "pro" / "pages" / "CanevasFeuilles.tsx").read_text(encoding="utf-8"), "F03")
    assert 'const urgence = phase === "urgence";' in f03
    assert "const resp = urgence && fiche" in f03
    assert "const sup = urgence ? (fiche?.suppleants" in f03
    assert "cellules(resp, urgence ? fiche : undefined)" in f03 and "cellules(sup, urgence ? fiche : undefined)" in f03
    # Les feuilles 09 de relèvement restent vides, elles aussi.
    feuilles = (FRONT / "presentation" / "pro" / "pages" / "CanevasFeuilles.tsx").read_text(encoding="utf-8")
    assert 'const personnes = phase === "urgence" ? repartirMembres(fiche).postes : [];' in _fonction(feuilles, "F09Membres")
    assert 'phase === "urgence" && fiche ? fiche.moyens.slice' in _fonction(feuilles, "F09Ressources")


def test_ecran_dit_que_la_copie_est_figee():
    feuilles = (FRONT / "presentation" / "pro" / "pages" / "CanevasFeuilles.tsx").read_text(encoding="utf-8")
    assert "ctx.doc?.fige_le" in _fonction(feuilles, "F09Signales")
    assert "ctx.doc?.fige_le" in _fonction(feuilles, "Reserves")
    assert "fige_le?: string | null;" in (FRONT / "domain" / "redaction.ts").read_text(encoding="utf-8")


def test_aucun_appel_au_journal_ne_recoit_une_adresse():
    """Analyse de tout le code du serveur : aucun appel à journaliser() ne passe une adresse électronique (argument
    nommé « email… », attribut `.email` ou clé "email")."""
    import ast

    fautes = []
    for fichier in (RACINE / "backend" / "app").rglob("*.py"):
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8-sig"))):
            if not (isinstance(noeud, ast.Call) and getattr(noeud.func, "id", getattr(noeud.func, "attr", "")) == "journaliser"):
                continue
            for mot in noeud.keywords:
                if mot.arg and "mail" in mot.arg.lower():
                    fautes.append(f"{fichier.name}:{noeud.lineno} {mot.arg}=")
            # Une comparaison (k != "email") sert à retirer l'adresse : elle n'en passe pas.
            comparees = {id(c) for sous in ast.walk(noeud) if isinstance(sous, ast.Compare)
                         for c in ast.walk(sous)}
            for sous in ast.walk(noeud):
                if id(sous) in comparees:
                    continue
                if isinstance(sous, ast.Attribute) and sous.attr == "email":
                    fautes.append(f"{fichier.name}:{noeud.lineno} .email")
                if isinstance(sous, ast.Constant) and sous.value == "email":
                    fautes.append(f"{fichier.name}:{noeud.lineno} 'email'")
    assert fautes == []
