"""Suite 6 : SMS envoyés par la passerelle SMS Gate en mode serveur local.

Aucun envoi réel : un faux serveur SMS Gate (httpx.MockTransport) répond à la place du téléphone.
"""

import base64
import json

import httpx
import pytest
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.modules.auth.models import User
from app.modules.journal.models import Journal
from app.modules.notifications.service import Evenement, notifier
from app.modules.sms import passerelle
from app.modules.sms import service as sms_service
from app.modules.sms.models import SmsEnvoi
from app.tasks import envoyer_sms
from tests.conftest import plan_sans_evacuation, register

URL = "http://192.168.1.50:8080"


class FauxSmsGate:
    """Répond comme le serveur local de l'application : 202 avec l'état du message, ou le code demandé."""

    def __init__(self):
        self.requetes: list[httpx.Request] = []
        self.codes: list[int] = []  # codes à rendre, dans l'ordre (202 ensuite)

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.requetes.append(requete)
        code = self.codes.pop(0) if self.codes else 202
        if code == -1:
            raise httpx.ConnectError("téléphone injoignable", request=requete)
        corps = json.loads(requete.content)
        return httpx.Response(code, json={"id": corps.get("id"), "state": "Pending"})

    def corps(self, i: int = -1) -> dict:
        return json.loads(self.requetes[i].content)


@pytest.fixture
def faux_gate(monkeypatch):
    faux = FauxSmsGate()
    monkeypatch.setattr(passerelle, "_TRANSPORT", httpx.MockTransport(faux))
    monkeypatch.setattr(sms_service, "_DEJA_DIT", set())
    return faux


@pytest.fixture
def sms_local(monkeypatch, faux_gate):
    s = get_settings()
    monkeypatch.setattr(s, "sms_gate_actif", True)
    monkeypatch.setattr(s, "sms_gate_url", URL)
    monkeypatch.setattr(s, "sms_gate_utilisateur", "sms")
    monkeypatch.setattr(s, "sms_gate_mot_de_passe", "mot-de-passe-de-test")
    return faux_gate


def _compte(client, db, email: str, telephone: str | None = "0550000001", role: str | None = None) -> User:
    """Compte citoyen (inscription) ; `role` change ensuite son rôle (PCF : directeur_module…)."""
    # Suite 11, tâche 83 : le téléphone est obligatoire à l'inscription ; un compte « sans numéro » est un ancien
    # compte, créé avant la règle (son numéro est retiré après l'inscription).
    register(client, email, telephone=telephone or "0550000009")
    user = db.scalar(select(User).where(User.email == email))
    if not telephone:
        user.telephone = None
        db.commit()
    if role:
        user.role_code = role
        db.commit()
    return user


def _envois(db) -> list[SmsEnvoi]:
    db.expire_all()
    return list(db.scalars(select(SmsEnvoi).order_by(SmsEnvoi.id)))


def _journal(db, action: str) -> list[Journal]:
    db.expire_all()
    return list(db.scalars(select(Journal).where(Journal.action == action)))


# ---------------------------------------------------------------------- désactivé : rien ne change


def test_desactive_par_defaut_aucun_sms_et_aucun_appel(client, db, faux_gate):
    assert Settings().sms_gate_actif is False
    user = _compte(client, db, "a@test.dz")
    notifier(db, [user], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    assert _envois(db) == []
    assert envoyer_sms() == {"envoye": 0, "echec": 0, "abandonne": 0, "a_envoyer": 0}
    assert faux_gate.requetes == []


# ---------------------------------------------------------------------- activé : envoi au serveur local


def test_envoi_au_serveur_local_et_journal_sans_numero(client, db, sms_local):
    user = _compte(client, db, "a@test.dz", "0550 12 34 56")
    notifs = notifier(db, [user], Evenement.CONSIGNES, "Ne prenez pas la RN27.")
    db.commit()
    [envoi] = _envois(db)
    assert envoi.etat == "a_envoyer" and envoi.notification_id == notifs[0].id
    assert sms_local.requetes == []  # rien n'est envoyé pendant l'action elle-même

    assert envoyer_sms()["envoye"] == 1
    [requete] = sms_local.requetes
    assert str(requete.url) == f"{URL}/message" and requete.method == "POST"
    assert requete.headers["authorization"] == "Basic " + base64.b64encode(b"sms:mot-de-passe-de-test").decode()
    corps = sms_local.corps()
    assert corps["phoneNumbers"] == ["+213550123456"]
    assert corps["textMessage"] == {"text": "CADM : Ne prenez pas la RN27."}
    assert corps["id"] == envoi.reference and "simNumber" not in corps

    [envoi] = _envois(db)
    assert envoi.etat == "envoye" and envoi.tentatives == 1 and envoi.traite_le is not None
    [ligne] = _journal(db, "SMS_ENVOYE")
    assert ligne.objet_type == "notification" and ligne.objet_id == notifs[0].id and ligne.acteur_id is None
    assert ligne.details["destinataire"] == user.id and ligne.details["evenement"] == "CONSIGNES"
    # Loi 25-11 : ni le numéro ni le texte dans le journal.
    assert "550123456" not in json.dumps(ligne.details) and "RN27" not in json.dumps(ligne.details)
    # Un second tour n'envoie rien de plus.
    envoyer_sms()
    assert len(sms_local.requetes) == 1


def test_carte_sim_choisie(client, db, sms_local, monkeypatch):
    monkeypatch.setattr(get_settings(), "sms_gate_sim", 2)
    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    envoyer_sms()
    assert sms_local.corps()["simNumber"] == 2


def test_evenement_hors_liste_et_compte_sans_numero_pas_de_sms(client, db, sms_local):
    avec = _compte(client, db, "a@test.dz")
    sans = _compte(client, db, "b@test.dz", telephone=None)
    notifier(db, [avec], Evenement.SIGNALEMENT_SUIVI, "Votre signalement est suivi.")  # pas dans la liste
    notifier(db, [sans], Evenement.CONSIGNES, "Consignes.")  # aucun numéro
    db.commit()
    assert _envois(db) == []


def test_liste_des_evenements_reglable(client, db, sms_local, monkeypatch):
    monkeypatch.setattr(get_settings(), "sms_gate_evenements", ["signalement_suivi", "INCONNU"])
    assert sms_service.evenements_sms() == {"SIGNALEMENT_SUIVI"}  # nom inconnu ignoré (et signalé au journal)
    user = _compte(client, db, "a@test.dz")
    notifier(db, [user], Evenement.SIGNALEMENT_SUIVI, "Votre signalement est suivi.")
    notifier(db, [user], Evenement.APPEL, "Appel.")
    db.commit()
    assert len(_envois(db)) == 1


def test_evenements_par_defaut_existent():
    connus = {e.value for e in Evenement}
    assert Settings().sms_gate_evenements and set(Settings().sms_gate_evenements) <= connus


def test_action_annulee_aucun_sms(client, db, sms_local):
    user = _compte(client, db, "a@test.dz")
    notifier(db, [user], Evenement.CONSIGNES, "Consignes.")
    db.rollback()
    assert _envois(db) == []


def test_exercice_marque_dans_le_texte_et_le_journal(client, db, sms_local):
    pcf = _compte(client, db, "pcf@test.dz", role="directeur_module")
    notifier(db, [pcf], Evenement.PLAN_DECLENCHE, "Plan déclenché.", exercice=True)
    db.commit()
    envoyer_sms()
    assert sms_local.corps()["textMessage"]["text"] == "CADM : [EXERCICE] Plan déclenché."
    [ligne] = _journal(db, "SMS_ENVOYE")
    assert ligne.details["exercice"] is True


def test_texte_long_coupe(client, db, sms_local, monkeypatch):
    monkeypatch.setattr(get_settings(), "sms_gate_longueur_max", 40)
    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "mot " * 50)
    db.commit()
    envoyer_sms()
    texte = sms_local.corps()["textMessage"]["text"]
    assert len(texte) <= 40 and texte.endswith("...") and texte.startswith("CADM : mot")


def test_caracteres_hors_alphabet_sms_remplaces_sauf_en_arabe():
    from app.modules.sms.service import _GSM, _corps_sms

    texte = _corps_sms("Plan communal — Béjaïa : « même zone », à l’écart…")
    assert texte == 'CADM : Plan communal - Béjaia : "meme zone", à l\'écart...' and set(texte) <= _GSM
    assert _corps_sms("خطر الفيضان — ابتعدوا") == "CADM : خطر الفيضان — ابتعدوا"


def test_meme_numero_sur_deux_comptes_un_seul_sms(client, db, sms_local):
    comptes = [_compte(client, db, "a@test.dz"), _compte(client, db, "b@test.dz")]
    notifier(db, comptes, Evenement.CONSIGNES, "Consignes.")
    db.commit()
    assert len(_envois(db)) == 1


# ---------------------------------------------------------------------- erreurs et essais


def test_passerelle_injoignable_reessaie_puis_echec(client, db, sms_local, monkeypatch):
    monkeypatch.setattr(get_settings(), "sms_gate_essais_max", 2)
    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    sms_local.codes = [-1, 500]
    assert envoyer_sms()["a_envoyer"] == 1
    [envoi] = _envois(db)
    assert envoi.etat == "a_envoyer" and envoi.tentatives == 1 and "injoignable" in envoi.erreur
    assert envoyer_sms()["echec"] == 1
    [envoi] = _envois(db)
    assert envoi.etat == "echec" and envoi.tentatives == 2
    # Le même identifiant est renvoyé à chaque essai (pas de double SMS si le premier était passé).
    assert sms_local.corps(0)["id"] == sms_local.corps(1)["id"]
    assert len(_journal(db, "SMS_ECHEC")) == 1 and not _journal(db, "SMS_ENVOYE")


def test_message_refuse_echec_definitif(client, db, sms_local):
    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    sms_local.codes = [400]
    assert envoyer_sms()["echec"] == 1
    assert _envois(db)[0].tentatives == 1


def test_identifiant_deja_recu_compte_comme_envoye(client, db, sms_local):
    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    sms_local.codes = [409]
    assert envoyer_sms()["envoye"] == 1


def test_redirection_non_suivie(client, db, sms_local):
    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    sms_local.codes = [302]
    envoyer_sms()
    assert len(sms_local.requetes) == 1 and _envois(db)[0].etat == "a_envoyer"


def test_message_trop_ancien_abandonne(client, db, sms_local):
    from datetime import UTC, datetime, timedelta

    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    [envoi] = _envois(db)
    envoi.cree_le = datetime.now(UTC) - timedelta(minutes=61)
    db.commit()
    assert envoyer_sms()["abandonne"] == 1
    assert sms_local.requetes == []
    assert _journal(db, "SMS_ABANDONNE")[0].details["motif"] == "message trop ancien, plus envoyé"


def test_compte_desactive_ou_numero_retire_abandonne(client, db, sms_local):
    user = _compte(client, db, "a@test.dz")
    notifier(db, [user], Evenement.CONSIGNES, "Consignes.")
    user.telephone = None
    db.commit()
    assert envoyer_sms()["abandonne"] == 1
    assert sms_local.requetes == []


def test_notification_effacee_ligne_retiree(client, db, sms_local):
    from app.modules.notifications.models import Notification

    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    envoi = _envois(db)[0]
    notification = db.get(Notification, envoi.notification_id)
    envoi.notification_id = notification.id + 1000  # comme une notification effacée sans cascade (SQLite)
    db.commit()
    envoyer_sms()
    assert _envois(db) == [] and sms_local.requetes == []


# ---------------------------------------------------------------------- confidentialité : jamais de cloud


@pytest.mark.parametrize("url", [
    "https://api.sms-gate.app/3rdparty/v1", "https://sms-gate.app", "http://API.SMS-GATE.APP.", "192.168.1.50:8080", "",
])
def test_adresse_cloud_ou_invalide_refusee(url):
    assert passerelle.adresse_refusee(url) is not None


@pytest.mark.parametrize("url", ["http://192.168.1.50:8080", "http://telephone.local:8080", "https://sms.wilaya.dz/api"])
def test_adresse_locale_ou_privee_acceptee(url):
    assert passerelle.adresse_refusee(url) is None


def test_cloud_regle_envoi_desactive(client, db, sms_local, monkeypatch):
    monkeypatch.setattr(get_settings(), "sms_gate_url", "https://api.sms-gate.app/3rdparty/v1")
    assert sms_service.sms_actif() is False
    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    assert _envois(db) == [] and envoyer_sms()["envoye"] == 0 and sms_local.requetes == []


def test_reglage_incomplet_envoi_desactive(sms_local, monkeypatch):
    monkeypatch.setattr(get_settings(), "sms_gate_mot_de_passe", "")
    assert sms_service.sms_actif() is False


def test_aucun_proxy_ni_redirection(sms_local, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.exemple:3128")
    with passerelle._client() as client:
        assert client.trust_env is False and client.follow_redirects is False


@pytest.mark.parametrize("telephone, attendu", [
    ("0550123456", "+213550123456"), ("0661 23 45 67", "+213661234567"), ("213770123456", "+213770123456"),
    ("034123456", None), ("12345", None), (None, None), ("", None),
])
def test_numero_e164(telephone, attendu):
    assert passerelle.numero_e164(telephone) == attendu


# ---------------------------------------------------------------------- dans un vrai parcours et dans les tâches


def test_les_deux_cas_par_defaut():
    """Demande de l'utilisateur (15/12) : SMS au PCF au déclenchement, consignes aux citoyens ; rien d'autre."""
    assert set(Settings().sms_gate_evenements) == {"PLAN_DECLENCHE", "CONSIGNES"}
    assert set(Settings().sms_gate_roles) == {"directeur_module", "citoyen"}
    assert Settings().sms_gate_numeros == []


@pytest.mark.parametrize("role, sms", [
    ("directeur_module", True), ("responsable_module", False), ("agent_module", False), ("president_apc", False),
    ("wali", False), ("citoyen", True),
])
def test_seul_le_pcf_et_le_citoyen_recoivent_un_sms(client, db, sms_local, role, sms):
    user = _compte(client, db, "a@test.dz", role=role)
    notifier(db, [user], Evenement.PLAN_DECLENCHE, "Plan déclenché.")
    db.commit()
    assert bool(_envois(db)) is sms


def test_jamais_d_exercice_aux_citoyens(client, db, sms_local):
    citoyen = _compte(client, db, "a@test.dz")
    notifier(db, [citoyen], Evenement.CONSIGNES, "Consignes.", exercice=True)
    db.commit()
    assert _envois(db) == []


def test_numeros_fictifs_de_la_demonstration_jamais_appeles(client, db, sms_local):
    from app.seed import telephones_fictifs

    fictif = _compte(client, db, "a@test.dz", telephones_fictifs("a@test.dz")[0])
    notifier(db, [fictif], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    assert _envois(db) == []


def test_liste_blanche_des_numeros(client, db, sms_local, monkeypatch):
    autorise = _compte(client, db, "a@test.dz", "0550123456")
    autre = _compte(client, db, "b@test.dz", "0550654321")
    monkeypatch.setattr(get_settings(), "sms_gate_numeros", ["+213 550 12 34 56"])
    notifier(db, [autorise, autre], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    assert envoyer_sms()["envoye"] == 1
    assert [sms_local.corps(i)["phoneNumbers"] for i in range(len(sms_local.requetes))] == [["+213550123456"]]
    # Numéro retiré de la liste avant l'envoi : le SMS n'est pas envoyé.
    notifier(db, [autorise], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    monkeypatch.setattr(get_settings(), "sms_gate_numeros", ["+213550000999"])
    assert envoyer_sms()["abandonne"] == 1 and len(sms_local.requetes) == 1


def test_liste_blanche_sans_numero_valide_personne(client, db, sms_local, monkeypatch):
    monkeypatch.setattr(get_settings(), "sms_gate_numeros", ["12345"])
    notifier(db, [_compte(client, db, "a@test.dz")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    assert _envois(db) == []


def _demo_el_kseur(db, monkeypatch) -> tuple[User, User]:
    """Démonstration du 16/12 : vrais numéros (ici inventés) sur le PCF et le citoyen d'El Kseur, liste blanche."""
    from app.modules.organismes.models import TypeCatastrophe

    pcf = db.scalar(select(User).where(User.email == "pcf.elkseur@cadm.dz"))
    citoyen = db.scalar(select(User).where(User.email == "citoyen.elkseur@cadm.dz"))
    pcf.telephone, citoyen.telephone = "0661000001", "0770000002"
    db.get(TypeCatastrophe, "C2").consignes = "Ne prenez pas la RN27 pour aller à Béjaïa : inondations."
    db.commit()
    monkeypatch.setattr(get_settings(), "sms_gate_numeros", ["+213661000001", "+213770000002"])
    return pcf, citoyen


def test_demo_plan_inondation_el_kseur(client, demo, db, sms_local, monkeypatch):
    from app.modules.notifications.models import Notification

    pcf, citoyen = _demo_el_kseur(db, monkeypatch)
    plan_id = plan_sans_evacuation("apc.elkseur@cadm.dz", "C2", "Crue de la Soummam à El Kseur.")
    envois = _envois(db)
    recus = {db.get(Notification, e.notification_id).destinataire_id: db.get(Notification, e.notification_id)
             for e in envois}
    assert set(recus) == {pcf.id, citoyen.id} and len(envois) == 2
    assert recus[pcf.id].evenement == "PLAN_DECLENCHE" and recus[pcf.id].objet_id == plan_id
    assert recus[citoyen.id].evenement == "CONSIGNES" and "RN27" in recus[citoyen.id].message
    assert envoyer_sms()["envoye"] == 2
    textes = {sms_local.corps(i)["phoneNumbers"][0]: sms_local.corps(i)["textMessage"]["text"] for i in range(2)}
    assert "RN27" in textes["+213770000002"] and textes["+213661000001"].startswith("CADM : ")


def test_demo_sans_liste_blanche_les_numeros_fictifs_restent_muets(client, demo, db, sms_local, monkeypatch):
    from app.modules.notifications.models import Notification

    pcf, citoyen = _demo_el_kseur(db, monkeypatch)
    monkeypatch.setattr(get_settings(), "sms_gate_numeros", [])
    plan_sans_evacuation("apc.elkseur@cadm.dz", "C2", "Crue de la Soummam à El Kseur.")
    assert {db.get(Notification, e.notification_id).destinataire_id for e in _envois(db)} == {pcf.id, citoyen.id}


def test_demo_exercice_rien_aux_citoyens(client, demo, db, sms_local, monkeypatch):
    from app.modules.notifications.models import Notification

    pcf, citoyen = _demo_el_kseur(db, monkeypatch)
    plan_sans_evacuation("apc.elkseur@cadm.dz", "C2", "Exercice crue de la Soummam.", exercice=True)
    destinataires = {db.get(Notification, e.notification_id).destinataire_id for e in _envois(db)}
    assert citoyen.id not in destinataires


def test_sms_dans_le_tour_des_taches_et_le_worker(monkeypatch):
    import asyncio

    from app import tasks

    appels = []
    for nom in dir(tasks):
        if callable(getattr(tasks, nom)) and (nom.startswith(("relancer_", "rappeler_", "appliquer_", "supprimer_",
                                                                "purger_", "envoyer_"))):
            monkeypatch.setattr(tasks, nom, lambda nom=nom: appels.append(nom))
    asyncio.run(tasks._un_tour_de_taches())
    assert "envoyer_sms" in appels

    worker = pytest.importorskip("app.worker")
    assert worker.celery_app.conf.beat_schedule["envoyer-sms"]["task"] == "cadm.envoyer_sms"


def test_reglages_documentes():
    """Chaque réglage SMS_GATE_* de .env.example existe dans le serveur et est décrit dans INSTALLATION.md, § 13."""
    import re
    from pathlib import Path

    racine = Path(__file__).resolve().parents[2]
    doc = (racine / "docs-projet" / "INSTALLATION.md").read_text(encoding="utf-8")
    assert "## 13. SMS par un téléphone Android en réseau local" in doc
    for fichier in (racine / ".env.example", racine / "backend" / ".env.example"):
        cles = set(re.findall(r"^# (SMS_GATE_[A-Z_]+)=", fichier.read_text(encoding="utf-8"), re.M))
        assert {"SMS_GATE_ACTIF", "SMS_GATE_URL", "SMS_GATE_UTILISATEUR", "SMS_GATE_MOT_DE_PASSE"} <= cles, fichier
        for cle in cles:
            assert cle.lower() in Settings.model_fields, cle
            assert f"`{cle}`" in doc, cle


# ---------------------------------------------------------------------- accusés renvoyés par le téléphone (ZSMS)

CLE = "cle-de-signature-de-test"
RETOUR = "http://192.168.1.20:8000/api/sms/etat"


@pytest.fixture
def accuses(sms_local, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "sms_gate_cle_signature", CLE)
    monkeypatch.setattr(s, "sms_gate_url_retour", RETOUR)
    monkeypatch.setattr(sms_service, "_ACCUSES_INSCRITS", False)
    return sms_local


def _accuse(client, evenement: str, reference: str, cle: str = CLE, decalage: int = 0, **detail):
    """Accusé signé comme le fait l'application : HMAC-SHA256(clé, corps + horodatage), en hexadécimal."""
    import hashlib
    import hmac
    import time

    corps = json.dumps({
        "id": "evt1", "webhookId": "cadm-sms-recu", "event": evenement, "deviceId": "tel",
        "payload": {"messageId": reference, "phoneNumber": "+213550123456", "recipient": "+213550123456",
                    "sender": None, "simNumber": 1, **detail},
    }).encode()
    horodatage = str(int(time.time()) + decalage)
    signature = hmac.new(cle.encode(), corps + horodatage.encode(), hashlib.sha256).hexdigest()
    return client.post("/api/sms/etat", content=corps,
                       headers={"X-Signature": signature, "X-Timestamp": horodatage, "Content-Type": "application/json"})


def _un_sms_envoye(client, db) -> SmsEnvoi:
    notifier(db, [_compte(client, db, "a@test.dz", "0550123456")], Evenement.CONSIGNES, "Consignes.")
    db.commit()
    envoyer_sms()
    [envoi] = _envois(db)
    return envoi


def test_accuses_desactives_par_defaut(client, db, sms_local):
    assert Settings().sms_gate_cle_signature == "" and Settings().sms_gate_url_retour == ""
    assert _accuse(client, "sms:delivered", "x").status_code == 401
    envoyer_sms()
    assert not any(r.url.path.endswith("/webhooks") for r in sms_local.requetes)


def test_cadm_inscrit_son_adresse_de_retour_une_fois(client, db, accuses):
    envoyer_sms()
    envoyer_sms()
    inscriptions = [json.loads(r.content) for r in accuses.requetes if str(r.url) == f"{URL}/webhooks"]
    assert inscriptions == [
        {"id": "cadm-sms-parti", "url": RETOUR, "event": "sms:sent"},
        {"id": "cadm-sms-recu", "url": RETOUR, "event": "sms:delivered"},
        {"id": "cadm-sms-echoue", "url": RETOUR, "event": "sms:failed"},
    ]


def test_inscription_refusee_reessayee_au_tour_suivant(client, db, accuses):
    accuses.codes = [400]  # SMS Gate refuse une adresse http du réseau local
    envoyer_sms()
    assert sms_service._ACCUSES_INSCRITS is False
    envoyer_sms()
    assert sms_service._ACCUSES_INSCRITS is True


def test_parti_puis_recu_au_journal_sans_numero(client, db, accuses):
    envoi = _un_sms_envoye(client, db)
    assert _accuse(client, "sms:sent", envoi.reference, partsCount=1).status_code == 204
    assert _envois(db)[0].remise == "parti"
    assert _accuse(client, "sms:delivered", envoi.reference).status_code == 204
    [envoi] = _envois(db)
    assert envoi.remise == "recu" and envoi.remise_le is not None
    # Un accusé en retard ne fait pas reculer l'état ; un doublon n'écrit rien de plus.
    _accuse(client, "sms:sent", envoi.reference)
    _accuse(client, "sms:delivered", envoi.reference)
    assert _envois(db)[0].remise == "recu"
    [parti], [recu] = _journal(db, "SMS_PARTI"), _journal(db, "SMS_RECU")
    assert recu.details["evenement"] == "CONSIGNES" and recu.objet_id == envoi.notification_id
    for ligne in (parti, recu):
        assert "550123456" not in json.dumps(ligne.details)


def test_echec_du_telephone_avec_sa_raison(client, db, accuses):
    envoi = _un_sms_envoye(client, db)
    assert _accuse(client, "sms:failed", envoi.reference, reason="RESULT_ERROR_NO_SERVICE " * 20).status_code == 204
    [envoi] = _envois(db)
    assert envoi.remise == "echoue" and len(envoi.remise_motif) == 200
    assert _journal(db, "SMS_ECHOUE")[0].details["motif"].startswith("RESULT_ERROR_NO_SERVICE")


@pytest.mark.parametrize("cle, decalage", [("autre-cle", 0), (CLE, -3600), (CLE, 3600)])
def test_accuse_mal_signe_ou_trop_ancien_refuse(client, db, accuses, cle, decalage):
    envoi = _un_sms_envoye(client, db)
    assert _accuse(client, "sms:delivered", envoi.reference, cle=cle, decalage=decalage).status_code == 401
    assert _envois(db)[0].remise is None and not _journal(db, "SMS_RECU")


def test_accuse_sans_signature_refuse(client, db, accuses):
    assert client.post("/api/sms/etat", json={"event": "sms:delivered"}).status_code == 401


def test_accuse_inconnu_ou_illisible(client, db, accuses):
    envoi = _un_sms_envoye(client, db)
    assert _accuse(client, "sms:delivered", "reference-inconnue").status_code == 204
    assert _accuse(client, "sms:received", envoi.reference).status_code == 204  # SMS entrants : non traités
    assert _envois(db)[0].remise is None
    import hashlib
    import hmac
    import time

    horodatage = str(int(time.time()))
    corps = b"pas du json"
    signature = hmac.new(CLE.encode(), corps + horodatage.encode(), hashlib.sha256).hexdigest()
    reponse = client.post("/api/sms/etat", content=corps, headers={"X-Signature": signature, "X-Timestamp": horodatage})
    assert reponse.status_code == 400
