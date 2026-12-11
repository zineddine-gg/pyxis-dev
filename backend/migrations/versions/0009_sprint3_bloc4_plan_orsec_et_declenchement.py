"""Migration Sprint 3 - Plan ORSEC et Demandes de Déclenchement.

Revision ID: 0009_sprint3_bloc4
Revises: 0008_sprint3_bloc3
Create Date: 2026-11-08

Implémente le Bloc 4 du diagramme UML Sprint 3 :
1. Énumérations : niveau_plan, statut_demande, statut_plan, statut_alerte_module.
2. DemandeDeclenchement : sollicitation d'activation du plan d'urgence.
3. Plan : plan ORSEC décrété par l'autorité administrative compétente (P-APC, Wali, Ministre).
4. ModuleMobilise : modules ORSEC engagés dans l'opération de crise.
5. Participation : intervenants et autorités impliqués dans le dispositif ORSEC.
6. MiseEnAlerte : accusés de réception et réactivité des modules d'intervention.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0009_sprint3_bloc4"
down_revision: Union[str, Sequence[str], None] = "0008_sprint3_bloc3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. ÉNUMÉRATIONS DU PLAN ORSEC ET DES DÉCLENCHEMENTS
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'niveau_plan') THEN
                CREATE TYPE niveau_plan AS ENUM ('COMMUNAL', 'WILAYA', 'INTER_WILAYAS', 'NATIONAL');
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_demande') THEN
                CREATE TYPE statut_demande AS ENUM ('EN_ATTENTE', 'APPROUVEE', 'REJETEE');
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_plan') THEN
                CREATE TYPE statut_plan AS ENUM ('EN_PREPARATION', 'ACTIF', 'CLOS');
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_alerte_module') THEN
                CREATE TYPE statut_alerte_module AS ENUM ('ENVOYEE', 'ACCUSEE', 'EN_ACTION');
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 2. DEMANDE_DECLENCHEMENT : sollicitation d'activation ORSEC
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS demande_declenchement (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            intervention_id BIGINT,
            demandeur_id BIGINT NOT NULL,
            autorite_id BIGINT,
            niveau_demande niveau_plan NOT NULL,
            justification TEXT NOT NULL,
            statut statut_demande NOT NULL DEFAULT 'EN_ATTENTE',
            date_demande TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            date_decision TIMESTAMPTZ,
            motif_rejet TEXT,
            CONSTRAINT fk_demande_intervention FOREIGN KEY (intervention_id)
                REFERENCES intervention(id) ON DELETE SET NULL,
            CONSTRAINT fk_demande_demandeur FOREIGN KEY (demandeur_id)
                REFERENCES utilisateur(id),
            CONSTRAINT fk_demande_autorite FOREIGN KEY (autorite_id)
                REFERENCES utilisateur(id),
            CONSTRAINT ck_demande_motif_rejet CHECK (
                (statut <> 'REJETEE') OR (motif_rejet IS NOT NULL)
            )
        );

        CREATE INDEX IF NOT EXISTS idx_demande_intervention ON demande_declenchement (intervention_id);
        CREATE INDEX IF NOT EXISTS idx_demande_demandeur ON demande_declenchement (demandeur_id);
        CREATE INDEX IF NOT EXISTS idx_demande_autorite ON demande_declenchement (autorite_id);
        CREATE INDEX IF NOT EXISTS idx_demande_statut ON demande_declenchement (statut);
        """
    )

    # -------------------------------------------------------------------------
    # 3. PLAN : dispositif ORSEC activé
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS plan (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            code VARCHAR(50) NOT NULL UNIQUE,
            type_catastrophe_id BIGINT NOT NULL,
            niveau niveau_plan NOT NULL,
            territoire_id BIGINT NOT NULL,
            declencheur_id BIGINT NOT NULL,
            demande_id BIGINT UNIQUE,
            date_declenchement TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            date_levee TIMESTAMPTZ,
            statut statut_plan NOT NULL DEFAULT 'ACTIF',
            CONSTRAINT fk_plan_type_catastrophe FOREIGN KEY (type_catastrophe_id)
                REFERENCES type_catastrophe(id),
            CONSTRAINT fk_plan_territoire FOREIGN KEY (territoire_id)
                REFERENCES territoire(id),
            CONSTRAINT fk_plan_declencheur FOREIGN KEY (declencheur_id)
                REFERENCES utilisateur(id),
            CONSTRAINT fk_plan_demande FOREIGN KEY (demande_id)
                REFERENCES demande_declenchement(id) ON DELETE SET NULL,
            CONSTRAINT ck_plan_dates CHECK (date_levee IS NULL OR date_levee >= date_declenchement)
        );

        CREATE INDEX IF NOT EXISTS idx_plan_code ON plan (code);
        CREATE INDEX IF NOT EXISTS idx_plan_type_catastrophe ON plan (type_catastrophe_id);
        CREATE INDEX IF NOT EXISTS idx_plan_territoire ON plan (territoire_id);
        CREATE INDEX IF NOT EXISTS idx_plan_declencheur ON plan (declencheur_id);
        CREATE INDEX IF NOT EXISTS idx_plan_demande ON plan (demande_id);
        CREATE INDEX IF NOT EXISTS idx_plan_statut ON plan (statut);
        CREATE INDEX IF NOT EXISTS idx_plan_niveau ON plan (niveau);
        """
    )

    # -------------------------------------------------------------------------
    # 4. MODULE_MOBILISE : modules ORSEC affectés au plan
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS module_mobilise (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            plan_id BIGINT NOT NULL,
            module_id BIGINT NOT NULL,
            role_dans_plan VARCHAR(150) NOT NULL,
            date_mobilisation TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT fk_modmob_plan FOREIGN KEY (plan_id)
                REFERENCES plan(id) ON DELETE CASCADE,
            CONSTRAINT fk_modmob_module FOREIGN KEY (module_id)
                REFERENCES module(id),
            CONSTRAINT uq_module_mobilise_plan UNIQUE (plan_id, module_id)
        );

        CREATE INDEX IF NOT EXISTS idx_modmob_plan ON module_mobilise (plan_id);
        CREATE INDEX IF NOT EXISTS idx_modmob_module ON module_mobilise (module_id);
        """
    )

    # -------------------------------------------------------------------------
    # 5. PARTICIPATION : intervenants rattachés au plan ORSEC
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS participation (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            plan_id BIGINT NOT NULL,
            utilisateur_id BIGINT NOT NULL,
            role_dans_plan VARCHAR(150) NOT NULL,
            date_rejoint TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT fk_part_plan FOREIGN KEY (plan_id)
                REFERENCES plan(id) ON DELETE CASCADE,
            CONSTRAINT fk_part_user FOREIGN KEY (utilisateur_id)
                REFERENCES utilisateur(id),
            CONSTRAINT uq_participation_plan_user UNIQUE (plan_id, utilisateur_id)
        );

        CREATE INDEX IF NOT EXISTS idx_part_plan ON participation (plan_id);
        CREATE INDEX IF NOT EXISTS idx_part_user ON participation (utilisateur_id);
        """
    )

    # -------------------------------------------------------------------------
    # 6. MISE_EN_ALERTE : transmission de l'alerte et accusé de réception
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mise_en_alerte (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            plan_id BIGINT NOT NULL,
            module_id BIGINT NOT NULL,
            alerte_le TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            accuse_le TIMESTAMPTZ,
            statut statut_alerte_module NOT NULL DEFAULT 'ENVOYEE',
            CONSTRAINT fk_alerte_plan FOREIGN KEY (plan_id)
                REFERENCES plan(id) ON DELETE CASCADE,
            CONSTRAINT fk_alerte_module FOREIGN KEY (module_id)
                REFERENCES module(id)
        );

        CREATE INDEX IF NOT EXISTS idx_alerte_plan ON mise_en_alerte (plan_id);
        CREATE INDEX IF NOT EXISTS idx_alerte_module ON mise_en_alerte (module_id);
        CREATE INDEX IF NOT EXISTS idx_alerte_statut ON mise_en_alerte (statut);
        """
    )


def downgrade() -> None:
    # 1. Suppression des tables
    op.execute("DROP TABLE IF EXISTS mise_en_alerte CASCADE;")
    op.execute("DROP TABLE IF EXISTS participation CASCADE;")
    op.execute("DROP TABLE IF EXISTS module_mobilise CASCADE;")
    op.execute("DROP TABLE IF EXISTS plan CASCADE;")
    op.execute("DROP TABLE IF EXISTS demande_declenchement CASCADE;")

    # 2. Suppression des énumérations
    op.execute("DROP TYPE IF EXISTS statut_alerte_module CASCADE;")
    op.execute("DROP TYPE IF EXISTS statut_plan CASCADE;")
    op.execute("DROP TYPE IF EXISTS statut_demande CASCADE;")
    op.execute("DROP TYPE IF EXISTS niveau_plan CASCADE;")

