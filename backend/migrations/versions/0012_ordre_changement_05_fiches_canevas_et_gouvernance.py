"""Migration Sprint 3 - Ordre de Changement N°05 : Canevas ORSEC, Imports CSV et Gouvernance.

Revision ID: 0012_sprint3_odc05
Revises: 0011_sprint3_bloc6
Create Date: 2026-11-08

Implémente les ajustements de l'Ordre de Changement N°05 :
1. FicheCanevas : fiches 01 à 09 du canevas ORSEC (pré-remplissage et exports).
2. ImportCSV & JournalImport : traçabilité des imports de données tabulaires CSV.
3. RapportLevee : synthèse officielle générée lors de la levée d'un plan ORSEC.
4. Gouvernance PCO : 1 responsable et 2 suppléants obligatoires sur Module et Organisme.
5. Escalade Décret 19-59 : origine MAIRE ou WALI sur DemandeDeclenchement et Plan.
6. Alerte multi-communes : raison MULTI_COMMUNES_ALERTE sur MiseEnAlerte sans déclenchement auto.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0012_sprint3_odc05"
down_revision: Union[str, Sequence[str], None] = "0011_sprint3_bloc6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. ÉNUMÉRATIONS : origine_declenchement, raison_alerte, statut_import
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'origine_declenchement') THEN
                CREATE TYPE origine_declenchement AS ENUM ('MAIRE', 'WALI', 'MINISTRE');
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'raison_alerte') THEN
                CREATE TYPE raison_alerte AS ENUM (
                    'PRE_ALERTE_METEO',
                    'MULTI_COMMUNES_ALERTE',
                    'INCIDENT_MAJEUR',
                    'DEMANDE_APPUI',
                    'ORDRE_AUTORITE'
                );
            END IF;

            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'statut_import') THEN
                CREATE TYPE statut_import AS ENUM ('SUCCES', 'ECHEC_VALIDATION');
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 2. GOUVERNANCE PCO : responsable et 2 suppléants (Fiche 03)
    # -------------------------------------------------------------------------
    op.execute(
        """
        -- Module : PCO (1 Responsable + 2 Suppléants)
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='module' AND column_name='responsable_id'
            ) THEN
                ALTER TABLE module ADD COLUMN responsable_id BIGINT;
                ALTER TABLE module ADD CONSTRAINT fk_module_responsable
                    FOREIGN KEY (responsable_id) REFERENCES utilisateur(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='module' AND column_name='suppleant1_id'
            ) THEN
                ALTER TABLE module ADD COLUMN suppleant1_id BIGINT;
                ALTER TABLE module ADD CONSTRAINT fk_module_suppleant1
                    FOREIGN KEY (suppleant1_id) REFERENCES utilisateur(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='module' AND column_name='suppleant2_id'
            ) THEN
                ALTER TABLE module ADD COLUMN suppleant2_id BIGINT;
                ALTER TABLE module ADD CONSTRAINT fk_module_suppleant2
                    FOREIGN KEY (suppleant2_id) REFERENCES utilisateur(id) ON DELETE SET NULL;
            END IF;
        END $$;

        -- Organisme : PCO (1 Responsable + 2 Suppléants)
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='organisme' AND column_name='responsable_id'
            ) THEN
                ALTER TABLE organisme ADD COLUMN responsable_id BIGINT;
                ALTER TABLE organisme ADD CONSTRAINT fk_organisme_responsable
                    FOREIGN KEY (responsable_id) REFERENCES utilisateur(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='organisme' AND column_name='suppleant1_id'
            ) THEN
                ALTER TABLE organisme ADD COLUMN suppleant1_id BIGINT;
                ALTER TABLE organisme ADD CONSTRAINT fk_organisme_suppleant1
                    FOREIGN KEY (suppleant1_id) REFERENCES utilisateur(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='organisme' AND column_name='suppleant2_id'
            ) THEN
                ALTER TABLE organisme ADD COLUMN suppleant2_id BIGINT;
                ALTER TABLE organisme ADD CONSTRAINT fk_organisme_suppleant2
                    FOREIGN KEY (suppleant2_id) REFERENCES utilisateur(id) ON DELETE SET NULL;
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 3. ESCALADE DÉCRET 19-59 : origine sur DemandeDeclenchement et Plan
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='demande_declenchement' AND column_name='origine'
            ) THEN
                ALTER TABLE demande_declenchement ADD COLUMN origine origine_declenchement NOT NULL DEFAULT 'MAIRE';
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='plan' AND column_name='origine'
            ) THEN
                ALTER TABLE plan ADD COLUMN origine origine_declenchement NOT NULL DEFAULT 'WALI';
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='mise_en_alerte' AND column_name='raison'
            ) THEN
                ALTER TABLE mise_en_alerte ADD COLUMN raison raison_alerte;
            END IF;
        END $$;

        CREATE INDEX IF NOT EXISTS idx_demande_origine ON demande_declenchement (origine);
        CREATE INDEX IF NOT EXISTS idx_plan_origine ON plan (origine);
        CREATE INDEX IF NOT EXISTS idx_mise_en_alerte_raison ON mise_en_alerte (raison);
        """
    )

    # -------------------------------------------------------------------------
    # 4. FICHE_CANEVAS : Fiches 01 à 09 du canevas ORSEC
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fiche_canevas (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            numero_fiche VARCHAR(10) NOT NULL,
            titre VARCHAR(160) NOT NULL,
            territoire_id BIGINT,
            module_id BIGINT,
            contenu_json JSONB DEFAULT '{}',
            derniere_maj TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT fk_fiche_territoire FOREIGN KEY (territoire_id)
                REFERENCES territoire(id) ON DELETE SET NULL,
            CONSTRAINT fk_fiche_module FOREIGN KEY (module_id)
                REFERENCES module(id) ON DELETE SET NULL,
            CONSTRAINT uq_fiche_canevas_scope UNIQUE (numero_fiche, territoire_id, module_id)
        );

        CREATE INDEX IF NOT EXISTS idx_fiche_numero ON fiche_canevas (numero_fiche);
        CREATE INDEX IF NOT EXISTS idx_fiche_territoire ON fiche_canevas (territoire_id);
        CREATE INDEX IF NOT EXISTS idx_fiche_module ON fiche_canevas (module_id);
        """
    )

    # -------------------------------------------------------------------------
    # 5. IMPORT_CSV & JOURNAL_IMPORT : Traçabilité des imports
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS import_csv (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            fichier_nom VARCHAR(255) NOT NULL,
            type_fiche VARCHAR(50) NOT NULL,
            auteur_id BIGINT NOT NULL,
            statut statut_import NOT NULL DEFAULT 'SUCCES',
            lignes_traitees INT NOT NULL DEFAULT 0,
            erreurs_json JSONB,
            date_import TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT fk_import_auteur FOREIGN KEY (auteur_id)
                REFERENCES utilisateur(id)
        );

        CREATE INDEX IF NOT EXISTS idx_import_type_fiche ON import_csv (type_fiche);
        CREATE INDEX IF NOT EXISTS idx_import_auteur ON import_csv (auteur_id);
        CREATE INDEX IF NOT EXISTS idx_import_statut ON import_csv (statut);
        CREATE INDEX IF NOT EXISTS idx_import_date ON import_csv (date_import DESC);

        CREATE TABLE IF NOT EXISTS journal_import (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            import_id BIGINT NOT NULL,
            ligne_numero INT NOT NULL,
            action VARCHAR(100) NOT NULL,
            details JSONB,
            CONSTRAINT fk_journal_import FOREIGN KEY (import_id)
                REFERENCES import_csv(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_journal_import_id ON journal_import (import_id);
        """
    )

    # -------------------------------------------------------------------------
    # 6. RAPPORT_LEVEE : Rapport officiel de levée ORSEC
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS rapport_levee (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            plan_id BIGINT NOT NULL UNIQUE,
            date_generation TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            duree_totale_minutes INT,
            chronologie_decisions JSONB,
            effectifs_mobilises_totaux INT,
            modules_engages_json JSONB,
            signe_par_id BIGINT,
            CONSTRAINT fk_rapport_plan FOREIGN KEY (plan_id)
                REFERENCES plan(id) ON DELETE CASCADE,
            CONSTRAINT fk_rapport_signe_par FOREIGN KEY (signe_par_id)
                REFERENCES utilisateur(id)
        );

        CREATE INDEX IF NOT EXISTS idx_rapport_plan ON rapport_levee (plan_id);
        CREATE INDEX IF NOT EXISTS idx_rapport_signe_par ON rapport_levee (signe_par_id);
        """
    )


def downgrade() -> None:
    # 1. Suppression des nouvelles tables
    op.execute("DROP TABLE IF EXISTS rapport_levee CASCADE;")
    op.execute("DROP TABLE IF EXISTS journal_import CASCADE;")
    op.execute("DROP TABLE IF EXISTS import_csv CASCADE;")
    op.execute("DROP TABLE IF EXISTS fiche_canevas CASCADE;")

    # 2. Suppression des colonnes ajoutées
    op.execute(
        """
        ALTER TABLE mise_en_alerte DROP COLUMN IF EXISTS raison;
        ALTER TABLE plan DROP COLUMN IF EXISTS origine;
        ALTER TABLE demande_declenchement DROP COLUMN IF EXISTS origine;
        ALTER TABLE organisme DROP COLUMN IF EXISTS suppleant2_id;
        ALTER TABLE organisme DROP COLUMN IF EXISTS suppleant1_id;
        ALTER TABLE organisme DROP COLUMN IF EXISTS responsable_id;
        ALTER TABLE module DROP COLUMN IF EXISTS suppleant2_id;
        ALTER TABLE module DROP COLUMN IF EXISTS suppleant1_id;
        ALTER TABLE module DROP COLUMN IF EXISTS responsable_id;
        """
    )

    # 3. Suppression des énumérations
    op.execute("DROP TYPE IF EXISTS statut_import CASCADE;")
    op.execute("DROP TYPE IF EXISTS raison_alerte CASCADE;")
    op.execute("DROP TYPE IF EXISTS origine_declenchement CASCADE;")

