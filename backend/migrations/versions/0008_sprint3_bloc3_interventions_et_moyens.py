"""Migration Sprint 3 - Interventions, Routage et Moyens opérationnels.

Revision ID: 0008_sprint3_bloc3
Revises: 0007_sprint3_bloc2
Create Date: 2026-11-08

Implémente le Bloc 3 du diagramme UML Sprint 3 :
1. Signalement : enrichissement avec type_code, commune_id, gravite, module_id, degats.
2. Routage : distribution des signalements aux modules ORSEC.
3. Intervention : interventions de terrain, statuts (EN_COURS, HORS_DE_CONTROLE, TERMINEE).
4. AffectationAgent : affectation des agents de module sur les interventions.
5. DemandeAppui : demandes de renfort et d'appui inter-modules.
6. Moyen : gestion des moyens humains, matériels, logistiques et médicaux.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0008_sprint3_bloc3"
down_revision: Union[str, Sequence[str], None] = "0007_sprint3_bloc2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. TYPES ÉNUMÉRÉS POUR L'INTERVENTION ET LES MOYENS
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_intervention') THEN
                CREATE TYPE statut_intervention AS ENUM ('EN_COURS', 'HORS_DE_CONTROLE', 'TERMINEE');
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_appui') THEN
                CREATE TYPE statut_appui AS ENUM ('EN_ATTENTE', 'ACCEPTE', 'REFUSE');
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'type_moyen') THEN
                CREATE TYPE type_moyen AS ENUM ('HUMAIN', 'MATERIEL', 'LOGISTIQUE', 'MEDICAL');
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_moyen') THEN
                CREATE TYPE statut_moyen AS ENUM ('DISPONIBLE', 'ENGAGE', 'EN_MAINTENANCE');
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 2. SIGNALEMENT : colonnes opérationnelles Sprint 3
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='signalement' AND column_name='type_code'
            ) THEN
                ALTER TABLE signalement ADD COLUMN type_code VARCHAR(50);
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='signalement' AND column_name='commune_id'
            ) THEN
                ALTER TABLE signalement ADD COLUMN commune_id BIGINT;
                ALTER TABLE signalement ADD CONSTRAINT fk_signalement_commune
                    FOREIGN KEY (commune_id) REFERENCES territoire(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='signalement' AND column_name='gravite'
            ) THEN
                ALTER TABLE signalement ADD COLUMN gravite INT;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='signalement' AND column_name='module_id'
            ) THEN
                ALTER TABLE signalement ADD COLUMN module_id BIGINT;
                ALTER TABLE signalement ADD CONSTRAINT fk_signalement_module
                    FOREIGN KEY (module_id) REFERENCES module(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='signalement' AND column_name='degats'
            ) THEN
                ALTER TABLE signalement ADD COLUMN degats JSONB;
            END IF;
        END $$;

        CREATE INDEX IF NOT EXISTS idx_signalement_type_code ON signalement (type_code);
        CREATE INDEX IF NOT EXISTS idx_signalement_commune ON signalement (commune_id);
        CREATE INDEX IF NOT EXISTS idx_signalement_module ON signalement (module_id);
        """
    )

    # -------------------------------------------------------------------------
    # 3. ROUTAGE : table de distribution aux modules ORSEC
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS routage (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            signalement_id BIGINT NOT NULL,
            module_id BIGINT NOT NULL,
            destinataire_id BIGINT,
            envoye_le TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            lu_le TIMESTAMPTZ,
            CONSTRAINT fk_routage_signalement FOREIGN KEY (signalement_id)
                REFERENCES signalement(id) ON DELETE CASCADE,
            CONSTRAINT fk_routage_module FOREIGN KEY (module_id)
                REFERENCES module(id) ON DELETE CASCADE,
            CONSTRAINT fk_routage_destinataire FOREIGN KEY (destinataire_id)
                REFERENCES utilisateur(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_routage_signalement ON routage (signalement_id);
        CREATE INDEX IF NOT EXISTS idx_routage_module ON routage (module_id);
        CREATE INDEX IF NOT EXISTS idx_routage_destinataire ON routage (destinataire_id);
        """
    )

    # -------------------------------------------------------------------------
    # 4. INTERVENTION : opérations de terrain
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS intervention (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            signalement_id BIGINT UNIQUE,
            module_id BIGINT NOT NULL,
            responsable_id BIGINT NOT NULL,
            etat statut_intervention NOT NULL DEFAULT 'EN_COURS',
            debut TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            fin TIMESTAMPTZ,
            motif_hors_controle TEXT,
            CONSTRAINT fk_intervention_signalement FOREIGN KEY (signalement_id)
                REFERENCES signalement(id) ON DELETE SET NULL,
            CONSTRAINT fk_intervention_module FOREIGN KEY (module_id)
                REFERENCES module(id) ON DELETE CASCADE,
            CONSTRAINT fk_intervention_responsable FOREIGN KEY (responsable_id)
                REFERENCES utilisateur(id),
            CONSTRAINT ck_intervention_dates CHECK (fin IS NULL OR fin >= debut)
        );

        CREATE INDEX IF NOT EXISTS idx_intervention_signalement ON intervention (signalement_id);
        CREATE INDEX IF NOT EXISTS idx_intervention_module ON intervention (module_id);
        CREATE INDEX IF NOT EXISTS idx_intervention_responsable ON intervention (responsable_id);
        CREATE INDEX IF NOT EXISTS idx_intervention_etat ON intervention (etat);
        """
    )

    # -------------------------------------------------------------------------
    # 5. AFFECTATION_AGENT : agents mobilisés sur les interventions
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS affectation_agent (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            intervention_id BIGINT NOT NULL,
            agent_id BIGINT NOT NULL,
            role_mission VARCHAR(150) NOT NULL,
            date_affectation TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT fk_affectation_agent_intervention FOREIGN KEY (intervention_id)
                REFERENCES intervention(id) ON DELETE CASCADE,
            CONSTRAINT fk_affectation_agent_user FOREIGN KEY (agent_id)
                REFERENCES utilisateur(id)
        );

        CREATE INDEX IF NOT EXISTS idx_affectation_agent_intervention ON affectation_agent (intervention_id);
        CREATE INDEX IF NOT EXISTS idx_affectation_agent_user ON affectation_agent (agent_id);
        """
    )

    # -------------------------------------------------------------------------
    # 6. DEMANDE_APPUI : renforts inter-modules
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS demande_appui (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            intervention_id BIGINT NOT NULL,
            module_source_id BIGINT NOT NULL,
            module_dest_id BIGINT NOT NULL,
            description TEXT NOT NULL,
            statut statut_appui NOT NULL DEFAULT 'EN_ATTENTE',
            date_demande TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT fk_appui_intervention FOREIGN KEY (intervention_id)
                REFERENCES intervention(id) ON DELETE CASCADE,
            CONSTRAINT fk_appui_source FOREIGN KEY (module_source_id)
                REFERENCES module(id),
            CONSTRAINT fk_appui_dest FOREIGN KEY (module_dest_id)
                REFERENCES module(id),
            CONSTRAINT ck_appui_modules_distincts CHECK (module_source_id <> module_dest_id)
        );

        CREATE INDEX IF NOT EXISTS idx_appui_intervention ON demande_appui (intervention_id);
        CREATE INDEX IF NOT EXISTS idx_appui_source ON demande_appui (module_source_id);
        CREATE INDEX IF NOT EXISTS idx_appui_dest ON demande_appui (module_dest_id);
        CREATE INDEX IF NOT EXISTS idx_appui_statut ON demande_appui (statut);
        """
    )

    # -------------------------------------------------------------------------
    # 7. MOYEN : ressources matérielles, humaines et logistiques
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS moyen (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            code VARCHAR(50) NOT NULL UNIQUE,
            nom VARCHAR(150) NOT NULL,
            type type_moyen NOT NULL,
            module_id BIGINT NOT NULL,
            intervention_id BIGINT,
            quantite INT NOT NULL DEFAULT 1,
            statut statut_moyen NOT NULL DEFAULT 'DISPONIBLE',
            CONSTRAINT fk_moyen_module FOREIGN KEY (module_id)
                REFERENCES module(id),
            CONSTRAINT fk_moyen_intervention FOREIGN KEY (intervention_id)
                REFERENCES intervention(id) ON DELETE SET NULL,
            CONSTRAINT ck_moyen_quantite_positive CHECK (quantite >= 0)
        );

        CREATE INDEX IF NOT EXISTS idx_moyen_module ON moyen (module_id);
        CREATE INDEX IF NOT EXISTS idx_moyen_intervention ON moyen (intervention_id);
        CREATE INDEX IF NOT EXISTS idx_moyen_type ON moyen (type);
        CREATE INDEX IF NOT EXISTS idx_moyen_statut ON moyen (statut);
        """
    )


def downgrade() -> None:
    # 1. Suppression des tables opérationnelles
    op.execute("DROP TABLE IF EXISTS moyen CASCADE;")
    op.execute("DROP TABLE IF EXISTS demande_appui CASCADE;")
    op.execute("DROP TABLE IF EXISTS affectation_agent CASCADE;")
    op.execute("DROP TABLE IF EXISTS intervention CASCADE;")
    op.execute("DROP TABLE IF EXISTS routage CASCADE;")

    # 2. Suppression des colonnes ajoutées à signalement
    op.execute(
        """
        ALTER TABLE signalement DROP CONSTRAINT IF EXISTS fk_signalement_module;
        ALTER TABLE signalement DROP CONSTRAINT IF EXISTS fk_signalement_commune;
        ALTER TABLE signalement DROP COLUMN IF EXISTS degats;
        ALTER TABLE signalement DROP COLUMN IF EXISTS module_id;
        ALTER TABLE signalement DROP COLUMN IF EXISTS gravite;
        ALTER TABLE signalement DROP COLUMN IF EXISTS commune_id;
        ALTER TABLE signalement DROP COLUMN IF EXISTS type_code;
        """
    )

    # 3. Suppression des types énumérés
    op.execute("DROP TYPE IF EXISTS statut_moyen CASCADE;")
    op.execute("DROP TYPE IF EXISTS type_moyen CASCADE;")
    op.execute("DROP TYPE IF EXISTS statut_appui CASCADE;")
    op.execute("DROP TYPE IF EXISTS statut_intervention CASCADE;")

