"""Suite 11, tâche 86 (point 6 de la suite 10) : signalement fait hors ligne, envoyé au retour du réseau. Une clé unique
par signalement évite le double envoi ; l'heure réelle (heure du téléphone corrigée de son décalage) est gardée."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.modules.signalements.models import Signalement
from tests.conftest import create_signalement

CITOYEN = "citoyen.elkseur"


def _nombre(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(Signalement))


def test_envoi_rejoue_avec_la_meme_cle_ne_cree_pas_de_doublon(client, demo, db):
    jeton = demo(CITOYEN)
    cle = str(uuid.uuid4())
    avant = _nombre(db)
    premier = create_signalement(client, jeton, cle_envoi=cle)
    assert premier.status_code == 201, premier.text
    rejoue = create_signalement(client, jeton, cle_envoi=cle)
    assert rejoue.status_code == 201 and rejoue.json()["id"] == premier.json()["id"]
    assert _nombre(db) == avant + 1
    # Une autre clé : un autre signalement.
    assert create_signalement(client, jeton, cle_envoi=str(uuid.uuid4())).json()["id"] != premier.json()["id"]


def test_heure_reelle_corrigee_du_decalage_du_telephone(client, demo):
    maintenant = datetime.now(UTC)
    # Téléphone en avance de 10 minutes ; signalement fait 30 minutes avant l'envoi.
    envoye_le = maintenant + timedelta(minutes=10)
    fait_le = envoye_le - timedelta(minutes=30)
    res = create_signalement(client, demo(CITOYEN), cle_envoi=str(uuid.uuid4()), fait_le=fait_le.isoformat(),
                             envoye_le=envoye_le.isoformat())
    assert res.status_code == 201, res.text
    signale_le = datetime.fromisoformat(res.json()["signale_le"].replace("Z", "+00:00"))
    if signale_le.tzinfo is None:
        signale_le = signale_le.replace(tzinfo=UTC)
    assert abs(signale_le - (maintenant - timedelta(minutes=30))) < timedelta(seconds=30)


def test_envoi_direct_sans_heure_et_cle_invalide(client, demo):
    res = create_signalement(client, demo(CITOYEN))
    assert res.status_code == 201 and res.json()["signale_le"] is None
    res = create_signalement(client, demo(CITOYEN), cle_envoi="pas-une-cle")
    assert res.status_code == 422 and res.json()["detail_ar"]
    res = create_signalement(client, demo(CITOYEN), cle_envoi=str(uuid.uuid4()), fait_le="hier")
    assert res.status_code == 422 and res.json()["detail_ar"]
