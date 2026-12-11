"""Tests unitaires des modèles et entités du Sprint 4 (Zones à risque, Envois différés, Assistant RAG)."""

from datetime import UTC, datetime
import uuid

import pytest
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.interventions.models import (
    EnvoiDiffere,
    Intervention,
    StatutSynchronisation,
    TypeActionHorsLigne,
)
from app.modules.plans.models import Plan, StatutZoneRisque, ZoneRisque
from app.modules.rag.models import BaseConnaissanceRag
from app.modules.territoires.models import Territoire


def test_zone_risque_creation(db: Session) -> None:
    """Vérifie la création et la persistance d'une zone à risque ORSEC (D9 & D10)."""
    commune = db.query(Territoire).filter_by(type="commune").first()
    assert commune is not None

    zr = ZoneRisque(
        territoire_id=commune.id,
        code_zone="ZR-ALGER-01",
        libelle="Zone inondable Oued El Harrach",
        description="Risque de débordement rapide en cas de précipitations intenses",
        rayon_securite_m=250.0,
        statut=StatutZoneRisque.DOCUMENTAIRE.value,
        est_source_documentaire=True,
    )
    db.add(zr)
    db.commit()
    db.refresh(zr)

    assert zr.id is not None
    assert zr.code_zone == "ZR-ALGER-01"
    assert zr.statut == "DOCUMENTAIRE"
    assert zr.est_source_documentaire is True
    assert zr.rayon_securite_m == 250.0


def test_envoi_differe_offline(db: Session) -> None:
    """Vérifie le journal de réconciliation hors ligne pour agent de terrain (D6 & D7)."""
    agent = db.query(User).first()
    assert agent is not None

    action_id = uuid.uuid4()
    maintenant = datetime.now(UTC)

    action = EnvoiDiffere(
        action_uuid=action_id,
        agent_id=agent.id,
        type_action=TypeActionHorsLigne.CHANGEMENT_ETAT_TACHE.value,
        payload_json={"nouvel_etat": "SUR_PLACE", "observations": "Équipe arrivée sur les lieux"},
        date_action_reelle=maintenant,
        statut=StatutSynchronisation.EN_ATTENTE.value,
    )
    db.add(action)
    db.commit()

    recuperee = db.query(EnvoiDiffere).filter_by(action_uuid=action_id).first()
    assert recuperee is not None
    assert recuperee.type_action == "CHANGEMENT_ETAT_TACHE"
    assert recuperee.payload_json["nouvel_etat"] == "SUR_PLACE"
    assert recuperee.statut == "EN_ATTENTE"
    assert recuperee.est_doublon is False


def test_base_connaissance_rag(db: Session) -> None:
    """Vérifie l'indexation de documents réglementaires pour le RAG local (D12)."""
    vecteur_demo = [0.05 * i for i in range(10)]

    rag_item = BaseConnaissanceRag(
        reference_document="Décret exécutif 19-59",
        article_ou_fiche="Article 28",
        contenu_texte="Le wali assure la direction générale des opérations de secours dans la wilaya.",
        vecteur_embedding=vecteur_demo,
    )
    db.add(rag_item)
    db.commit()
    db.refresh(rag_item)

    assert rag_item.id is not None
    assert rag_item.reference_document == "Décret exécutif 19-59"
    assert rag_item.article_ou_fiche == "Article 28"
    assert "wali" in rag_item.contenu_texte
