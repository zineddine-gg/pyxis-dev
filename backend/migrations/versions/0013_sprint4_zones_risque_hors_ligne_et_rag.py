"""Migration Sprint 4 : Zones à risque ORSEC, Envois différés hors-ligne et Assistant RAG.

Revision ID: 0013_sprint4
Revises: 0012_sprint3_odc05
Create Date: 2026-11-16

Implémente les tables du Sprint 4 :
1. Énumérations : statut_zone_risque, type_action_hors_ligne, statut_synchronisation.
2. Extension PostGIS & vector (pgvector).
3. Table zone_risque : zones à risque officielles du plan ORSEC (D9 & D10, OC-07) avec géométries PostGIS et index spatiaux GIST.
4. Table envoi_differe : journal de réconciliation hors-ligne (D6 & D7) pour les agents de terrain.
5. Table base_connaissance_rag : base vectorielle locale pour l'assistant IA ORSEC (D12).
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0013_sprint4"
down_revision: Union[str, Sequence[str], None] = "0012_sprint3_odc05"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. ÉNUMÉRATIONS DU SPRINT 4
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_zone_risque') THEN
                CREATE TYPE statut_zone_risque AS ENUM (
                    'DOCUMENTAIRE',
                    'BROUILLON',
                    'VALIDE_SG',
                    'EN_VIGUEUR',
                    'ARCHIVE'
                );
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'type_action_hors_ligne') THEN
                CREATE TYPE type_action_hors_ligne AS ENUM (
                    'CHANGEMENT_ETAT_TACHE',
                    'DEPOT_COMPTE_RENDU',
                    'REPONSE_APPEL_PCO',
                    'ALERTE_URGENCE_PCO'
                );
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_synchronisation') THEN
                CREATE TYPE statut_synchronisation AS ENUM (
                    'EN_ATTENTE',
                    'INTEGRE',
                    'REFUSE'
                );
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 2. TABLE DES ZONES À RISQUE OFFICIELLES DU PLAN ORSEC (D9 & D10, OC-07)
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS zone_risque (
            id BIGINT GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_zone_risque PRIMARY KEY,
            territoire_id BIGINT NOT NULL CONSTRAINT fk_zone_risque_territoire 
                REFERENCES territoire(id) ON DELETE CASCADE,
            plan_id BIGINT CONSTRAINT fk_zone_risque_plan 
                REFERENCES plan(id) ON DELETE SET NULL,
            type_catastrophe_id BIGINT NOT NULL CONSTRAINT fk_zone_risque_type 
                REFERENCES type_catastrophe(id),
            
            code_zone VARCHAR(50) NOT NULL,
            libelle VARCHAR(150) NOT NULL,
            description TEXT,
            
            -- Emprise géographique PostGIS (Polygone de danger ou Point avec rayon)
            geom_surface GEOMETRY(Polygon, 4326),
            geom_point GEOMETRY(Point, 4326),
            rayon_securite_m NUMERIC(10, 2) DEFAULT 0.0,
            
            statut statut_zone_risque NOT NULL DEFAULT 'DOCUMENTAIRE',
            est_source_documentaire BOOLEAN NOT NULL DEFAULT FALSE,
            valide_par_sg_id BIGINT CONSTRAINT fk_zone_risque_valideur 
                REFERENCES utilisateur(id),
            date_validation_sg TIMESTAMP,
            date_derniere_maj TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        -- Index spatiaux PostGIS obligatoires (Norme N3)
        CREATE INDEX IF NOT EXISTS idx_spatial_zone_risque_surface 
            ON zone_risque USING GIST(geom_surface);
        CREATE INDEX IF NOT EXISTS idx_spatial_zone_risque_point 
            ON zone_risque USING GIST(geom_point);
        CREATE INDEX IF NOT EXISTS idx_zone_risque_territoire 
            ON zone_risque (territoire_id);
        CREATE INDEX IF NOT EXISTS idx_zone_risque_plan 
            ON zone_risque (plan_id);
        """
    )

    # -------------------------------------------------------------------------
    # 3. TABLE DU JOURNAL DE RÉCONCILIATION HORS LIGNE (D6 & D7)
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS envoi_differe (
            action_uuid UUID CONSTRAINT pk_envoi_differe PRIMARY KEY,
            agent_id BIGINT NOT NULL CONSTRAINT fk_envoi_differe_agent 
                REFERENCES utilisateur(id) ON DELETE CASCADE,
            intervention_id BIGINT CONSTRAINT fk_envoi_differe_intervention 
                REFERENCES intervention(id) ON DELETE SET NULL,
            
            type_action type_action_hors_ligne NOT NULL,
            payload_json JSONB NOT NULL,
            
            date_action_reelle TIMESTAMP NOT NULL,
            date_reception_serveur TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            
            statut statut_synchronisation NOT NULL DEFAULT 'EN_ATTENTE',
            motif_refus VARCHAR(255),
            est_doublon BOOLEAN NOT NULL DEFAULT FALSE
        );

        CREATE INDEX IF NOT EXISTS idx_envoi_differe_agent 
            ON envoi_differe(agent_id, statut);
        CREATE INDEX IF NOT EXISTS idx_envoi_differe_intervention 
            ON envoi_differe(intervention_id);
        """
    )

    # -------------------------------------------------------------------------
    # 4. TABLE RAG / ASSISTANT IA LOCAL (D12 - Reportable / pgvector)
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            BEGIN
                CREATE EXTENSION IF NOT EXISTS vector;
            EXCEPTION WHEN OTHERS THEN
                RAISE NOTICE 'Extension vector non disponible sur cet hôte PostgreSQL, utilisation du type de repli.';
            END;

            IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'vector') THEN
                CREATE TABLE IF NOT EXISTS base_connaissance_rag (
                    id BIGINT GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_base_connaissance_rag PRIMARY KEY,
                    reference_document VARCHAR(100) NOT NULL,
                    article_ou_fiche VARCHAR(50) NOT NULL,
                    contenu_texte TEXT NOT NULL,
                    vecteur_embedding VECTOR(384),
                    date_indexation TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            ELSE
                CREATE TABLE IF NOT EXISTS base_connaissance_rag (
                    id BIGINT GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_base_connaissance_rag PRIMARY KEY,
                    reference_document VARCHAR(100) NOT NULL,
                    article_ou_fiche VARCHAR(50) NOT NULL,
                    contenu_texte TEXT NOT NULL,
                    vecteur_embedding TEXT,
                    date_indexation TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    # 1. Suppression des tables créées
    op.execute("DROP TABLE IF EXISTS base_connaissance_rag CASCADE;")
    op.execute("DROP TABLE IF EXISTS envoi_differe CASCADE;")
    op.execute("DROP TABLE IF EXISTS zone_risque CASCADE;")

    # 2. Suppression des énumérations
    op.execute("DROP TYPE IF EXISTS statut_synchronisation CASCADE;")
    op.execute("DROP TYPE IF EXISTS type_action_hors_ligne CASCADE;")
    op.execute("DROP TYPE IF EXISTS statut_zone_risque CASCADE;")
