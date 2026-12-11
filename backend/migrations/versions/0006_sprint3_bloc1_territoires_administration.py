"""Migration Sprint 3 - Bloc 1 : Territoires & Organisation Administration.

Revision ID: 0006_sprint3_bloc1
Revises: 0005_localisation_position
Create Date: 2026-11-08

Implémente le Bloc 1 du diagramme UML Sprint 3 :
1. Territoire : ajout latitude, longitude, actif et contraintes géographiques.
2. Voisinage : table d'adjacence entre territoires (contiguïté géographique).
3. Organisme : structures administratives et opérationnelles ORSEC.
4. Role & Permission : ajout code, libelle, groupe pour les rôles et libellé permissions.
5. Utilisateur : ajout nom_complet, role_code, organisme_id, territoire_id, module_id, disponible.
6. Utilisateur_Role : table de jonction N-N pour l'attribution multiple des rôles.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006_sprint3_bloc1"
down_revision: Union[str, Sequence[str], None] = "0005_localisation_position"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. TERRITOIRE : colonnes latitude, longitude, actif
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='territoire' AND column_name='latitude'
            ) THEN
                ALTER TABLE territoire ADD COLUMN latitude DOUBLE PRECISION;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='territoire' AND column_name='longitude'
            ) THEN
                ALTER TABLE territoire ADD COLUMN longitude DOUBLE PRECISION;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='territoire' AND column_name='actif'
            ) THEN
                ALTER TABLE territoire ADD COLUMN actif BOOLEAN NOT NULL DEFAULT TRUE;
            END IF;
        END $$;
        """
    )

    # Contraintes sur les coordonnées du territoire
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'ck_territoire_latitude'
            ) THEN
                ALTER TABLE territoire ADD CONSTRAINT ck_territoire_latitude
                    CHECK (latitude IS NULL OR (latitude BETWEEN -90 AND 90));
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'ck_territoire_longitude'
            ) THEN
                ALTER TABLE territoire ADD CONSTRAINT ck_territoire_longitude
                    CHECK (longitude IS NULL OR (longitude BETWEEN -180 AND 180));
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 2. VOISINAGE : adjacence spatiale entre territoires
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS voisinage (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            territoire_a_id BIGINT NOT NULL,
            territoire_b_id BIGINT NOT NULL,
            CONSTRAINT fk_voisinage_territoire_a FOREIGN KEY (territoire_a_id)
                REFERENCES territoire(id) ON DELETE CASCADE,
            CONSTRAINT fk_voisinage_territoire_b FOREIGN KEY (territoire_b_id)
                REFERENCES territoire(id) ON DELETE CASCADE,
            CONSTRAINT ck_voisinage_distincts CHECK (territoire_a_id <> territoire_b_id),
            CONSTRAINT uq_voisinage_paire UNIQUE (territoire_a_id, territoire_b_id)
        );
        CREATE INDEX IF NOT EXISTS idx_voisinage_territoire_a ON voisinage (territoire_a_id);
        CREATE INDEX IF NOT EXISTS idx_voisinage_territoire_b ON voisinage (territoire_b_id);
        """
    )

    # -------------------------------------------------------------------------
    # 3. ORGANISME : structures rattachées aux modules et territoires
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS organisme (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            nom VARCHAR(150) NOT NULL,
            sigle VARCHAR(50),
            module_id BIGINT,
            territoire_id BIGINT,
            actif BOOLEAN NOT NULL DEFAULT TRUE,
            CONSTRAINT fk_organisme_territoire FOREIGN KEY (territoire_id)
                REFERENCES territoire(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_organisme_territoire ON organisme (territoire_id);
        CREATE INDEX IF NOT EXISTS idx_organisme_module ON organisme (module_id);
        """
    )

    # -------------------------------------------------------------------------
    # 4. ROLE & PERMISSION : enrichissement du modèle de sécurité
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='role' AND column_name='code'
            ) THEN
                ALTER TABLE role ADD COLUMN code VARCHAR(50);
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='role' AND column_name='libelle'
            ) THEN
                ALTER TABLE role ADD COLUMN libelle VARCHAR(100);
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='role' AND column_name='groupe'
            ) THEN
                ALTER TABLE role ADD COLUMN groupe VARCHAR(50);
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='permission' AND column_name='libelle'
            ) THEN
                ALTER TABLE permission ADD COLUMN libelle VARCHAR(150);
            END IF;
        END $$;
        """
    )

    # Synchroniser les rôles standards du Sprint 3 dans la table role
    op.execute(
        """
        -- Normaliser les rôles préexistants de manière insensible à la casse
        UPDATE role SET nom = 'citoyen', code = 'citoyen', libelle = 'Citoyen', groupe = 'PUBLIC'
        WHERE LOWER(nom) = 'citoyen';

        UPDATE role SET nom = 'admin', code = 'admin', libelle = 'Administrateur', groupe = 'ADMIN'
        WHERE LOWER(nom) = 'admin';

        UPDATE role SET nom = 'membre_orsec', code = 'membre_orsec', libelle = 'Membre ORSEC', groupe = 'ORSEC'
        WHERE LOWER(nom) = 'membre orsec';

        -- Insérer les rôles du Sprint 3
        INSERT INTO role (nom, code, libelle, groupe, description)
        VALUES
            ('citoyen', 'citoyen', 'Citoyen', 'PUBLIC', 'Citoyen signalant des événements'),
            ('agent_module', 'agent_module', 'Agent de Module', 'ORSEC', 'Agent opérationnel de module ORSEC'),
            ('responsable_module', 'responsable_module', 'Responsable de Module', 'ORSEC', 'Responsable d''un module ORSEC'),
            ('directeur_module', 'directeur_module', 'Directeur de Module', 'ORSEC', 'Directeur coordonnateur de module'),
            ('president_apc', 'president_apc', 'Président d''APC', 'AUTORITE', 'Maire / Président d''Assemblée Populaire Communale'),
            ('wali', 'wali', 'Wali', 'AUTORITE', 'Wali de Wilaya déclencheur du plan ORSEC'),
            ('ministre', 'ministre', 'Ministre de l''Intérieur', 'AUTORITE', 'Autorité nationale de crise'),
            ('admin', 'admin', 'Administrateur', 'ADMIN', 'Administrateur technique du système')
        ON CONFLICT (nom) DO UPDATE SET
            code = EXCLUDED.code,
            libelle = EXCLUDED.libelle,
            groupe = EXCLUDED.groupe;

        -- Renseigner le code pour tout rôle résiduel
        UPDATE role SET code = LOWER(REPLACE(nom, ' ', '_')) WHERE code IS NULL;

        -- Assurer la contrainte UNIQUE sur code si absente
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'uq_role_code'
            ) THEN
                ALTER TABLE role ADD CONSTRAINT uq_role_code UNIQUE (code);
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 5. UTILISATEUR : colonnes Sprint 3 & Rattachements
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='utilisateur' AND column_name='nom_complet'
            ) THEN
                ALTER TABLE utilisateur ADD COLUMN nom_complet VARCHAR(255);
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='utilisateur' AND column_name='role_code'
            ) THEN
                ALTER TABLE utilisateur ADD COLUMN role_code VARCHAR(50);
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='utilisateur' AND column_name='organisme_id'
            ) THEN
                ALTER TABLE utilisateur ADD COLUMN organisme_id BIGINT;
                ALTER TABLE utilisateur ADD CONSTRAINT fk_utilisateur_organisme
                    FOREIGN KEY (organisme_id) REFERENCES organisme(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='utilisateur' AND column_name='territoire_id'
            ) THEN
                ALTER TABLE utilisateur ADD COLUMN territoire_id BIGINT;
                ALTER TABLE utilisateur ADD CONSTRAINT fk_utilisateur_territoire
                    FOREIGN KEY (territoire_id) REFERENCES territoire(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='utilisateur' AND column_name='module_id'
            ) THEN
                ALTER TABLE utilisateur ADD COLUMN module_id BIGINT;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='utilisateur' AND column_name='disponible'
            ) THEN
                ALTER TABLE utilisateur ADD COLUMN disponible BOOLEAN NOT NULL DEFAULT TRUE;
            END IF;
        END $$;

        CREATE INDEX IF NOT EXISTS idx_utilisateur_organisme ON utilisateur (organisme_id);
        CREATE INDEX IF NOT EXISTS idx_utilisateur_territoire ON utilisateur (territoire_id);
        CREATE INDEX IF NOT EXISTS idx_utilisateur_module ON utilisateur (module_id);
        """
    )

    # -------------------------------------------------------------------------
    # 6. UTILISATEUR_ROLE : table de jonction N-N
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS utilisateur_role (
            utilisateur_id BIGINT NOT NULL,
            role_id BIGINT NOT NULL,
            CONSTRAINT pk_utilisateur_role PRIMARY KEY (utilisateur_id, role_id),
            CONSTRAINT fk_utilisateur_role_user FOREIGN KEY (utilisateur_id)
                REFERENCES utilisateur(id) ON DELETE CASCADE,
            CONSTRAINT fk_utilisateur_role_role FOREIGN KEY (role_id)
                REFERENCES role(id) ON DELETE CASCADE
        );

        -- Synchroniser les rôles existants dans la table de jonction
        INSERT INTO utilisateur_role (utilisateur_id, role_id)
        SELECT u.id, u.role_id FROM utilisateur u
        WHERE u.role_id IS NOT NULL
        ON CONFLICT DO NOTHING;

        -- Synchroniser nom_complet et role_code existants
        UPDATE utilisateur u
        SET nom_complet = TRIM(CONCAT(COALESCE(u.prenom, ''), ' ', COALESCE(u.nom, ''))),
            role_code = r.code
        FROM role r
        WHERE u.role_id = r.id AND (u.nom_complet IS NULL OR u.role_code IS NULL);
        """
    )


def downgrade() -> None:
    # Suppression utilisateur_role
    op.execute("DROP TABLE IF EXISTS utilisateur_role CASCADE;")

    # Suppression colonnes utilisateur
    op.execute(
        """
        ALTER TABLE utilisateur DROP COLUMN IF EXISTS disponible;
        ALTER TABLE utilisateur DROP COLUMN IF EXISTS module_id;
        ALTER TABLE utilisateur DROP COLUMN IF EXISTS territoire_id;
        ALTER TABLE utilisateur DROP COLUMN IF EXISTS organisme_id;
        ALTER TABLE utilisateur DROP COLUMN IF EXISTS role_code;
        ALTER TABLE utilisateur DROP COLUMN IF EXISTS nom_complet;
        """
    )

    # Suppression colonnes role & permission
    op.execute(
        """
        ALTER TABLE role DROP CONSTRAINT IF EXISTS uq_role_code;
        ALTER TABLE role DROP COLUMN IF EXISTS groupe;
        ALTER TABLE role DROP COLUMN IF EXISTS libelle;
        ALTER TABLE role DROP COLUMN IF EXISTS code;
        ALTER TABLE permission DROP COLUMN IF EXISTS libelle;
        """
    )

    # Suppression table organisme & voisinage
    op.execute("DROP TABLE IF EXISTS organisme CASCADE;")
    op.execute("DROP TABLE IF EXISTS voisinage CASCADE;")

    # Suppression colonnes territoire
    op.execute(
        """
        ALTER TABLE territoire DROP CONSTRAINT IF EXISTS ck_territoire_longitude;
        ALTER TABLE territoire DROP CONSTRAINT IF EXISTS ck_territoire_latitude;
        ALTER TABLE territoire DROP COLUMN IF EXISTS actif;
        ALTER TABLE territoire DROP COLUMN IF EXISTS longitude;
        ALTER TABLE territoire DROP COLUMN IF EXISTS latitude;
        """
    )

