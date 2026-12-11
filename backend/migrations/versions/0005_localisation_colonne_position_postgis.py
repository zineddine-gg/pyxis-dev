"""Migration ajout colonne spatiale position PostGIS et retrait latitude/longitude.

Revision ID: 0005_localisation_position
Revises: 43c080aae872
Create Date: 2026-11-04

Aligne la table localisation sur le diagramme de classes UML et les normes PostGIS :
- Ajout de la colonne spatiale `position` (Geometry Point, SRID 4326)
- Migration automatique des coordonnées existantes (latitude/longitude -> position)
- Création de l'index spatial GiST `idx_localisation_position`
- Suppression des colonnes redondantes `latitude` et `longitude`
- Mise à jour de la contrainte ck_localisation_presente avec position
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from geoalchemy2 import Geometry

# revision identifiers, used by Alembic.
revision: str = "0005_localisation_position"
down_revision: Union[str, Sequence[str], None] = "43c080aae872"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Ajout de la colonne spatiale PostGIS
    op.execute(
        "ALTER TABLE localisation ADD COLUMN IF NOT EXISTS position geometry(Point, 4326);"
    )

    # 2. Remplissage des géométries à partir des données existantes (si présentes)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='localisation' AND column_name='latitude'
            ) THEN
                UPDATE localisation
                SET position = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)
                WHERE latitude IS NOT NULL AND longitude IS NOT NULL AND position IS NULL;
            END IF;
        END $$;
        """
    )

    # 3. Création de l'index spatial GiST
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_localisation_position ON localisation USING GIST (position);"
    )

    # 4. Suppression des anciennes contraintes et colonnes scalaires
    op.execute(
        """
        ALTER TABLE localisation DROP CONSTRAINT IF EXISTS ck_coords_completes;
        ALTER TABLE localisation DROP CONSTRAINT IF EXISTS ck_latitude;
        ALTER TABLE localisation DROP CONSTRAINT IF EXISTS ck_longitude;
        ALTER TABLE localisation DROP CONSTRAINT IF EXISTS ck_localisation_presente;
        ALTER TABLE localisation DROP COLUMN IF EXISTS latitude;
        ALTER TABLE localisation DROP COLUMN IF EXISTS longitude;
        ALTER TABLE localisation ADD CONSTRAINT ck_localisation_presente
            CHECK ((adresse IS NOT NULL AND btrim(adresse::text) <> ''::text) OR position IS NOT NULL);
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE localisation ADD COLUMN latitude double precision;")
    op.execute("ALTER TABLE localisation ADD COLUMN longitude double precision;")
    op.execute(
        """
        UPDATE localisation
        SET longitude = ST_X(position), latitude = ST_Y(position)
        WHERE position IS NOT NULL;
        """
    )
    op.execute("DROP INDEX IF EXISTS idx_localisation_position;")
    op.execute("ALTER TABLE localisation DROP COLUMN IF EXISTS position;")
