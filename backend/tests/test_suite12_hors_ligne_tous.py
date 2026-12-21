"""Suite 12, tâche 95 : hors ligne pour tous les comptes (citoyen, PCO, PCF, P/APC, SG, wali…).

Côté serveur : une action envoyée avec l'en-tête `X-Cadm-Action` n'est appliquée qu'une fois ; un renvoi reçoit la même
réponse (acceptée ou refusée) ; l'heure réelle va au journal ; une action de plus de 48 heures est refusée ; les
décisions pour la population ou le plan ne sont jamais appliquées en différé. Côté écran : mêmes règles que le serveur.
"""

import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from app.core import database
from app.modules.echanges_information.models import MessageInformation
from app.modules.hors_ligne.differe import JAMAIS_DIFFERE, ActionDifferee
from app.modules.journal.models import Journal
from app.modules.plans.models import Plan
from tests.conftest import EVAC_DECL, auth, register

URL = "/api/echanges-information/messages"
TEXTE = {"texte": "Annoncez la fermeture de la RN26 et l'ouverture du centre d'accueil."}
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _entetes(token: str, action: str, fait_il_y_a: timedelta | None = None) -> dict[str, str]:
    entetes = {**auth(token), "X-Cadm-Action": action}
    if fait_il_y_a is not None:
        maintenant = datetime.now(UTC)
        entetes["X-Cadm-Fait-Le"] = (maintenant - fait_il_y_a).isoformat()
        entetes["X-Cadm-Envoye-Le"] = maintenant.isoformat()
    return entetes


def _nombre(modele) -> int:
    with database.new_session() as db:
        return db.scalar(select(func.count()).select_from(modele))


def test_action_faite_sans_reseau_appliquee_une_seule_fois_avec_son_heure_reelle(client, demo):
    apc = demo("apc.elkseur")
    action = str(uuid.uuid4())
    premier = client.post(URL, headers=_entetes(apc, action, timedelta(minutes=20)), json=TEXTE)
    assert premier.status_code == 201, premier.text
    # La réponse s'est perdue : le téléphone renvoie la même action, le serveur rend la même réponse sans la refaire.
    second = client.post(URL, headers=_entetes(apc, action, timedelta(minutes=20)), json=TEXTE)
    assert second.status_code == 201 and second.json()["id"] == premier.json()["id"]
    assert second.headers.get("X-Cadm-Rejoue") == "1"
    assert _nombre(MessageInformation) == 1

    with database.new_session() as db:
        trace = db.get(ActionDifferee, uuid.UUID(action))
        assert trace.etat == "fait" and trace.differe is True and trace.est_doublon is True
        entree = db.scalar(select(Journal).where(Journal.action == "MESSAGE_INFORMATION_ENVOYE"))
    # Le journal garde l'heure réelle de l'action (20 minutes avant l'envoi) et son identifiant.
    assert entree.details["action_id"] == action and entree.details["differe"] is True
    fait_le = datetime.fromisoformat(entree.details["fait_le"])
    assert timedelta(minutes=19) < datetime.now(UTC) - fait_le < timedelta(minutes=21)


def test_envoi_direct_avec_identifiant_sans_heure_au_journal(client, demo):
    res = client.post(URL, headers=_entetes(demo("apc.elkseur"), str(uuid.uuid4())), json=TEXTE)
    assert res.status_code == 201, res.text
    with database.new_session() as db:
        entree = db.scalar(select(Journal).where(Journal.action == "MESSAGE_INFORMATION_ENVOYE"))
    assert "action_id" not in entree.details


def test_refus_garde_et_rendu_a_l_identique(client, demo):
    citoyen = register(client, "hors.ligne@test.dz")
    action = str(uuid.uuid4())
    refus = client.post(URL, headers=_entetes(citoyen, action, timedelta(minutes=5)), json=TEXTE)
    assert refus.status_code == 403
    encore = client.post(URL, headers=_entetes(citoyen, action, timedelta(minutes=5)), json=TEXTE)
    assert encore.status_code == 403 and encore.json() == refus.json()
    assert _nombre(MessageInformation) == 0


def test_decision_pour_la_population_jamais_appliquee_en_differe(client, demo):
    apc = demo("apc.elkseur")
    corps = {"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de la Soummam."}
    res = client.post("/api/plans", headers=_entetes(apc, str(uuid.uuid4()), timedelta(minutes=30)), json=corps)
    assert res.status_code == 409
    assert "jamais envoyée plus tard" in res.json()["detail"] and res.json()["detail_ar"]
    assert _nombre(Plan) == 0
    # En ligne (pas d'heure d'action), la même décision passe normalement.
    res = client.post("/api/plans", headers=_entetes(apc, str(uuid.uuid4())), json=corps)
    assert res.status_code == 201, res.text


def test_action_de_plus_de_48_heures_refusee(client, demo):
    res = client.post(URL, headers=_entetes(demo("apc.elkseur"), str(uuid.uuid4()), timedelta(hours=50)), json=TEXTE)
    assert res.status_code == 422 and "48 heures" in res.json()["detail"]
    assert _nombre(MessageInformation) == 0


def test_identifiant_d_un_autre_compte_ou_invalide_refuse(client, demo):
    action = str(uuid.uuid4())
    assert client.post(URL, headers=_entetes(demo("apc.elkseur"), action), json=TEXTE).status_code == 201
    autre = client.post(URL, headers=_entetes(demo("pcf.m4.elkseur"), action), json=TEXTE)
    assert autre.status_code == 409 and "autre action" in autre.json()["detail"]
    invalide = client.post(URL, headers=_entetes(demo("apc.elkseur"), "pas-un-uuid"), json=TEXTE)
    assert invalide.status_code == 422
    assert _nombre(MessageInformation) == 1


def test_sans_entete_ou_sans_session_rien_n_est_garde(client, demo):
    assert client.post(URL, headers=auth(demo("apc.elkseur")), json=TEXTE).status_code == 201
    res = client.post(URL, headers=_entetes("jeton-faux", str(uuid.uuid4()), timedelta(minutes=5)), json=TEXTE)
    assert res.status_code == 401
    assert _nombre(ActionDifferee) == 0


def _motifs_ecran(nom: str) -> list[str]:
    source = (FRONT / "data" / "actionsHorsLigne.ts").read_text(encoding="utf-8")
    bloc = source.split(f"export const {nom}", 1)[1].split("];", 1)[0]
    return [m.replace("\\\\", "\\") for m in re.findall(r'"(/api[^"]*)"', bloc)]


def test_l_ecran_et_le_serveur_ont_les_memes_decisions_jamais_differees():
    ecran = {f"^{m}$" for m in _motifs_ecran("JAMAIS_DIFFEREES")}
    assert ecran == {p.pattern for p in JAMAIS_DIFFERE}
    # Aucune action mise en file par l'écran n'est une de ces décisions.
    exemples = ["/api/plans", "/api/plans/3/lever", "/api/plans/3/gravite", "/api/demandes/4/traiter",
                "/api/alertes-autorite", "/api/plans/3/evacuations", "/api/communiques/2/valider"]
    differables = [re.compile(f"^{m}$") for m in _motifs_ecran("ACTIONS_DIFFERABLES")]
    for chemin in exemples:
        assert not any(d.match(chemin) for d in differables), chemin


def test_tous_les_comptes_gardent_leurs_donnees_et_leurs_actions():
    auth_provider = (FRONT / "application" / "auth" / "AuthProvider.tsx").read_text(encoding="utf-8")
    rattacher = auth_provider.split("function rattacher", 1)[1].split("\n}\n", 1)[0]
    assert "agent_module" not in rattacher and "definirProprietaire(user.id)" in rattacher
    assert 'user?.role_code === "agent_module" ? user.id' not in auth_provider
    http = (FRONT / "data" / "http.ts").read_text(encoding="utf-8")
    assert "lectures.set(cle, data)" in http and '"X-Cadm-Action"' in http
    shell = (FRONT / "presentation" / "layouts" / "AppShell.tsx").read_text(encoding="utf-8")
    assert "<HorsLigneGlobal />" in shell
