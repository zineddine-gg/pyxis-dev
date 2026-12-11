"""Migration Sprint 3 - Hydrologie, Surveillance des Cours d'Eau et PostGIS.

Revision ID: 0010_sprint3_bloc5
Revises: 0009_sprint3_bloc4
Create Date: 2026-11-08

Implémente le Bloc 5 du diagramme UML Sprint 3 :
1. CoursEau : ajout de la colonne spatiale PostGIS `trace_geom` (LineString, 4326).
2. Spatial Index : index GiST `idx_cours_eau_trace_geom` pour l'analyse spatiale.
3. Territoire_Cours_Eau : table de jonction N-N pour les cours d'eau traversant plusieurs territoires.
4. Rétrocompatibilité : synchronisation des territoires rattachés existants.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from geoalchemy2 import Geometry


revision: str = "0010_sprint3_bloc5"
down_revision: Union[str, Sequence[str], None] = "0009_sprint3_bloc4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. COURS_EAU : colonne spatiale PostGIS trace_geom
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='cours_eau' AND column_name='trace_geom'
            ) THEN
                ALTER TABLE cours_eau ADD COLUMN trace_geom geometry(LineString, 4326);
            END IF;
        END $$;
        """
    )

    # Rendre territoire_id optionnel pour permettre l'affectation N-N
    op.execute(
        """
        ALTER TABLE cours_eau ALTER COLUMN territoire_id DROP NOT NULL;
        """
    )

    # Index spatial GiST sur le tracé géographique
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_cours_eau_trace_geom
            ON cours_eau USING GIST (trace_geom);
        """
    )

    # -------------------------------------------------------------------------
    # 2. TERRITOIRE_COURS_EAU : table de jonction N-N
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS territoire_cours_eau (
            territoire_id BIGINT NOT NULL,
            cours_eau_id BIGINT NOT NULL,
            ordre_passage INT,
            CONSTRAINT pk_territoire_cours_eau PRIMARY KEY (territoire_id, cours_eau_id),
            CONSTRAINT fk_tce_territoire FOREIGN KEY (territoire_id)
                REFERENCES territoire(id) ON DELETE CASCADE,
            CONSTRAINT fk_tce_cours_eau FOREIGN KEY (cours_eau_id)
                REFERENCES cours_eau(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_tce_territoire ON territoire_cours_eau (territoire_id);
        CREATE INDEX IF NOT EXISTS idx_tce_cours_eau ON territoire_cours_eau (cours_eau_id);
        """
    )

    # -------------------------------------------------------------------------
    # 3. SYNCHRONISATION RÉTROCOMPATIBLE DES ASSOCIATIONS EXISTANTES
    # -------------------------------------------------------------------------
    op.execute(
        """
        INSERT INTO territoire_cours_eau (territoire_id, cours_eau_id, ordre_passage)
        SELECT territoire_id, id, 1
        FROM cours_eau
        WHERE territoire_id IS NOT NULL
        ON CONFLICT (territoire_id, cours_eau_id) DO NOTHING;
        """
    )


def downgrade() -> None:
    # 1. Suppression de la table de jonction
    op.execute("DROP TABLE IF EXISTS territoire_cours_eau CASCADE;")

    # 2. Suppression de l'index spatial et de la colonne géométrique
    op.execute("DROP INDEX IF EXISTS idx_cours_eau_trace_geom;")
    op.execute(
        """
        ALTER TABLE cours_eau DROP COLUMN IF EXISTS trace_geom;
        """
    )

