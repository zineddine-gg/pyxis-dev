"""Information de la population (D16) : le président de l'APC (plan communal) ou le wali (plan de wilaya) échange avec
le PCF du module 4 « Communication et information » de son territoire ; le secrétaire général ne le fait plus, mais
ses anciens messages restent lisibles. Droits par rôle et par territoire, notifications, journal sans texte, contrôles
du message et du plan cité."""

from sqlalchemy import select

from app.modules.auth.models import User
from app.modules.echanges_information.models import MessageInformation
from app.modules.journal.models import Journal
from app.modules.notifications.models import Notification
from app.modules.territoires.models import Territoire
from tests.conftest import EVAC_DECL, auth

URL = "/api/echanges-information"


def _envoyer(client, token, texte="Annoncez la fermeture de la RN26 et l'ouverture du centre d'accueil.", **extra):
    return client.post(f"{URL}/messages", headers=auth(token), json={"texte": texte, **extra})


def _plan(client, demo, apc="apc.elkseur") -> int:
    res = client.post("/api/plans", headers=auth(demo(apc)), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de la Soummam."})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _id(db, email: str) -> int:
    return db.scalar(select(User.id).where(User.email == email))


def test_president_of_the_apc_and_module_4_pcf_of_the_same_commune_exchange(client, demo, db):
    apc, pcf = demo("apc.elkseur"), demo("pcf.m4.elkseur")
    vide = client.get(URL, headers=auth(apc)).json()
    assert vide["cote"] == "apc" and vide["messages"] == [] and vide["peut_ecrire"] is True
    assert vide["territoire"] == "la commune de El Kseur" and vide["territoire_nom"] == "El Kseur"
    assert [i["role"] for i in vide["interlocuteurs"]] == ["PCF du module 4"]
    # Le PCF du module 4 d'une commune porte le titre du référentiel officiel : le maire y tient la place du wali.
    assert [i["titre"] for i in vide["interlocuteurs"]] == ["Cabinet du président de l'APC"]

    res = _envoyer(client, apc)
    assert res.status_code == 201, res.text
    message = res.json()
    assert message["de_moi"] is True and message["cote"] == "apc" and message["lu_le"] is None
    assert message["auteur"]["titre"] == "Président de l'APC de El Kseur"
    assert message["auteur"]["role"] == "Président de l'APC"

    # Le PCF du module 4 est prévenu (par le président de l'APC) et voit le message non lu ; le journal ne garde pas
    # le texte.
    notif = db.scalar(select(Notification).where(Notification.destinataire_id == _id(db, "pcf.m4.elkseur@cadm.dz"),
                                                 Notification.evenement == "ECHANGE_INFORMATION"))
    assert notif is not None and notif.objet_type == "echange_information" and notif.objet_id == message["id"]
    assert notif.message.startswith("Le président de l'APC de la commune de El Kseur")
    entree = db.scalar(select(Journal).where(Journal.action == "MESSAGE_INFORMATION_ENVOYE"))
    assert entree is not None and entree.objet_id == message["id"]
    assert "RN26" not in str(entree.details) and entree.details["cote"] == "apc"

    assert client.get(f"{URL}/non-lus", headers=auth(pcf)).json() == {"non_lus": 1}
    assert client.get(f"{URL}/non-lus", headers=auth(apc)).json() == {"non_lus": 0}
    vu = client.get(URL, headers=auth(pcf)).json()
    assert vu["cote"] == "pcf" and vu["non_lus"] == 1 and vu["messages"][0]["de_moi"] is False
    assert [(i["role"], i["titre"]) for i in vu["interlocuteurs"]] == [("Président de l'APC", "Président de l'APC de El Kseur")]

    # Lecture : la date est posée, la notification est lue elle aussi.
    assert client.post(f"{URL}/lu", headers=auth(pcf)).json() == {"non_lus": 0}
    db.expire_all()
    assert db.get(Notification, notif.id).lu_le is not None
    assert client.get(URL, headers=auth(apc)).json()["messages"][0]["lu_le"] is not None

    # Le PCF répond ; le président de l'APC est prévenu. Fil du plus ancien au plus récent.
    assert _envoyer(client, pcf, "Communiqué diffusé à la radio locale à 10 h.").status_code == 201
    assert db.scalar(select(Notification).where(Notification.destinataire_id == _id(db, "apc.elkseur@cadm.dz"),
                                                Notification.evenement == "ECHANGE_INFORMATION")) is not None
    fil = client.get(URL, headers=auth(apc)).json()
    assert [m["cote"] for m in fil["messages"]] == ["apc", "pcf"] and fil["non_lus"] == 1

    # Pagination : les plus récents d'abord chargés, les plus anciens sur demande.
    page = client.get(URL, headers=auth(apc), params={"limit": 1}).json()
    assert [m["cote"] for m in page["messages"]] == ["pcf"] and page["a_plus"] is True
    avant = client.get(URL, headers=auth(apc), params={"limit": 1, "avant": page["messages"][0]["id"]}).json()
    assert [m["cote"] for m in avant["messages"]] == ["apc"] and avant["a_plus"] is False


def test_the_wali_talks_to_the_wilaya_module_4_director(client, demo, db):
    wali, dir_m4 = demo("wali"), demo("directeur.m4")
    res = _envoyer(client, wali)
    assert res.status_code == 201 and res.json()["cote"] == "wali"
    assert res.json()["auteur"]["titre"] == "Wali de la wilaya de Béjaïa"
    notif = db.scalar(select(Notification).where(Notification.destinataire_id == _id(db, "directeur.m4@cadm.dz"),
                                                 Notification.evenement == "ECHANGE_INFORMATION"))
    assert notif is not None and notif.message.startswith("Le wali de la wilaya de Béjaïa")
    conv = client.get(URL, headers=auth(dir_m4)).json()
    assert conv["territoire_type"] == "wilaya" and len(conv["messages"]) == 1
    assert [i["titre"] for i in conv["interlocuteurs"]] == ["Wali de la wilaya de Béjaïa"]
    assert [i["titre"] for i in client.get(URL, headers=auth(wali)).json()["interlocuteurs"]] == ["Cabinet de wilaya"]
    # Le PCF de wilaya répond au wali (et non à un président d'APC).
    assert _envoyer(client, dir_m4, "Communiqué de la wilaya publié.").status_code == 201
    prevenus = db.scalars(select(Notification.destinataire_id).where(Notification.evenement == "ECHANGE_INFORMATION",
                                                                     Notification.destinataire_id != _id(db, "directeur.m4@cadm.dz")))
    assert sorted(db.get(User, i).email for i in prevenus) == ["wali@cadm.dz"]
    # Les conversations sont cloisonnées : la commune ne voit pas la wilaya, et inversement.
    assert client.get(URL, headers=auth(demo("apc.elkseur"))).json()["messages"] == []
    assert client.get(URL, headers=auth(demo("pcf.m4.elkseur"))).json()["messages"] == []
    assert _envoyer(client, demo("apc.elkseur")).status_code == 201
    assert len(client.get(URL, headers=auth(wali)).json()["messages"]) == 2
    assert client.get(URL, headers=auth(demo("apc.bejaia"))).json()["messages"] == []
    assert client.get(URL, headers=auth(demo("pcf.m4.bejaia"))).json()["messages"] == []


def test_every_other_role_or_module_is_refused(client, demo):
    # Le secrétaire général n'échange plus avec le module 4 (D16) ; le ministre non plus (plan national hors périmètre).
    for name in ("sg.elkseur", "sg.wilaya", "pcf.elkseur", "pcf.m3.elkseur", "directeur.m1", "resp.m4.elkseur",
                 "agent.m4.elkseur", "citoyen.elkseur", "ministre"):
        token = demo(name)
        assert client.get(URL, headers=auth(token)).status_code == 403, name
        assert client.get(f"{URL}/non-lus", headers=auth(token)).status_code == 403, name
        assert _envoyer(client, token).status_code == 403, name
        assert client.post(f"{URL}/lu", headers=auth(token)).status_code == 403, name
    assert client.get(URL).status_code == 401


def test_an_authority_only_speaks_for_the_territory_of_its_level(client, demo, db):
    """Un président de l'APC rattaché par erreur à une wilaya, ou un wali à une commune, n'ouvre aucune conversation."""
    apc, wali = demo("apc.elkseur"), demo("wali")
    compte_apc = db.scalar(select(User).where(User.email == "apc.elkseur@cadm.dz"))
    compte_wali = db.scalar(select(User).where(User.email == "wali@cadm.dz"))
    wilaya_id, commune_id = compte_wali.territoire_id, compte_apc.territoire_id
    compte_apc.territoire_id, compte_wali.territoire_id = wilaya_id, commune_id
    db.commit()
    assert client.get(URL, headers=auth(apc)).status_code == 403
    assert client.get(URL, headers=auth(wali)).status_code == 403
    # Le PCF de la wilaya ne voit pas le président de l'APC comme interlocuteur : seulement un wali de sa wilaya.
    conv = client.get(URL, headers=auth(demo("directeur.m4"))).json()
    assert conv["interlocuteurs"] == [] and conv["peut_ecrire"] is False


def test_message_text_is_checked(client, demo):
    apc = demo("apc.elkseur")
    assert _envoyer(client, apc, "   \n  ").status_code == 422
    trop = _envoyer(client, apc, "x" * 2001)
    assert trop.status_code == 422 and "2000" in trop.json()["detail"]
    assert _envoyer(client, apc, "y" * 2000).status_code == 201
    # Blancs de bord retirés, retours à la ligne gardés.
    assert _envoyer(client, apc, "  1. Fermer la RN26\n2. Ouvrir le centre  ").json()["texte"] == "1. Fermer la RN26\n2. Ouvrir le centre"


def test_only_an_active_plan_of_the_same_territory_can_be_cited(client, demo, db):
    apc = demo("apc.elkseur")
    plan_kseur = _plan(client, demo)
    res = _envoyer(client, apc, plan_id=plan_kseur)
    assert res.status_code == 201 and res.json()["plan_reference"] == f"PLAN-{plan_kseur:04d}"
    assert [p["id"] for p in client.get(URL, headers=auth(apc)).json()["plans_actifs"]] == [plan_kseur]
    # Plan d'une autre commune, plan inconnu : refusés ; le wali ne cite pas un plan communal.
    plan_bejaia = _plan(client, demo, "apc.bejaia")
    assert _envoyer(client, apc, plan_id=plan_bejaia).status_code == 422
    assert _envoyer(client, apc, plan_id=999_999).status_code == 422
    assert _envoyer(client, demo("wali"), plan_id=plan_kseur).status_code == 422
    # Plan levé : il disparaît de la liste et ne peut plus être cité.
    from app.modules.plans.models import Plan

    db.get(Plan, plan_kseur).etat = "leve"
    db.commit()
    assert client.get(URL, headers=auth(apc)).json()["plans_actifs"] == []
    assert _envoyer(client, apc, plan_id=plan_kseur).status_code == 422


def test_without_the_other_side_the_sender_gets_a_clear_error(client, demo, db):
    apc, pcf = demo("apc.bejaia"), demo("pcf.m4.bejaia")
    compte_pcf = db.scalar(select(User).where(User.email == "pcf.m4.bejaia@cadm.dz"))
    compte_pcf.actif = False
    db.commit()
    conv = client.get(URL, headers=auth(apc)).json()
    assert conv["peut_ecrire"] is False and conv["interlocuteurs"] == []
    res = _envoyer(client, apc)
    assert res.status_code == 422
    assert "Aucun compte de PCF du module 4" in res.json()["detail"] and "administrateur" in res.json()["detail"]

    compte_pcf.actif = True
    db.scalar(select(User).where(User.email == "apc.bejaia@cadm.dz")).actif = False
    db.commit()
    res = _envoyer(client, pcf, "Réponse sans destinataire.")
    assert res.status_code == 422 and "Aucun compte de président de l'APC sur la commune de Béjaïa" in res.json()["detail"]
    assert db.scalar(select(MessageInformation)) is None


def test_old_secretary_general_messages_stay_readable_but_he_can_no_longer_write(client, demo, db):
    """Historique : les messages écrits par un secrétaire général avant le sprint 6 restent dans le fil, avec son rôle ;
    le PCF les voit comme reçus, le président de l'APC les lit aussi ; le secrétaire général n'écrit plus."""
    sg, pcf, apc = demo("sg.elkseur"), demo("pcf.m4.elkseur"), demo("apc.elkseur")
    commune = db.scalar(select(Territoire).where(Territoire.nom == "El Kseur", Territoire.type == "commune"))
    db.add(MessageInformation(territoire_id=commune.id, auteur_id=_id(db, "sg.elkseur@cadm.dz"), cote="sg",
                              texte="Ancienne consigne du secrétaire général."))
    db.commit()

    assert _envoyer(client, sg).status_code == 403
    assert client.get(URL, headers=auth(sg)).status_code == 403
    for token in (pcf, apc):
        ancien = client.get(URL, headers=auth(token)).json()["messages"][0]
        assert ancien["cote"] == "sg" and ancien["de_moi"] is False
        assert ancien["auteur"]["role"] == "Secrétaire général"
        assert ancien["auteur"]["titre"] == "Secrétaire général de la commune de El Kseur"
    # Le message ancien compte pour le PCF (à qui il était adressé), pas pour le président de l'APC.
    assert client.get(f"{URL}/non-lus", headers=auth(pcf)).json() == {"non_lus": 1}
    assert client.get(f"{URL}/non-lus", headers=auth(apc)).json() == {"non_lus": 0}
    assert _envoyer(client, apc).status_code == 201
    assert [m["cote"] for m in client.get(URL, headers=auth(pcf)).json()["messages"]] == ["sg", "apc"]


def test_access_follows_the_current_account_and_only_the_module_4_pcf_is_notified(client, demo, db):
    """Relecture : seul le PCF du module 4 du territoire est prévenu ; un compte changé de module, de rôle ou
    désactivé perd l'accès aussitôt, avec le même jeton."""
    from app.core.access.permissions import RoleCode
    from app.modules.organismes.models import Module

    apc, pcf = demo("apc.elkseur"), demo("pcf.m4.elkseur")
    assert _envoyer(client, apc, "Consigne de relecture").status_code == 201
    prevenus = db.scalars(select(Notification.destinataire_id).where(Notification.evenement == "ECHANGE_INFORMATION"))
    assert sorted(db.get(User, i).email for i in prevenus) == ["pcf.m4.elkseur@cadm.dz"]
    assert all("relecture" not in n.message for n in db.scalars(select(Notification)))

    compte = db.scalar(select(User).where(User.email == "pcf.m4.elkseur@cadm.dz"))
    compte.module_id = db.scalar(select(Module.id).where(Module.numero == 3))
    db.commit()
    assert client.get(URL, headers=auth(pcf)).status_code == 403
    assert client.get(URL, headers=auth(apc)).json()["peut_ecrire"] is False

    maire = db.scalar(select(User).where(User.email == "apc.elkseur@cadm.dz"))
    maire.role_code = RoleCode.SECRETAIRE_GENERAL
    db.commit()
    assert client.get(URL, headers=auth(apc)).status_code == 403
    maire.role_code, maire.actif = RoleCode.PRESIDENT_APC, False
    db.commit()
    assert client.get(URL, headers=auth(apc)).status_code == 401
