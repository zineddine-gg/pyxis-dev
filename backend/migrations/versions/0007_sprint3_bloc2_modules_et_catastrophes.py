"""Migration Sprint 3 - Bloc 2 : Modules ORSEC & Types de Catastrophes.

Revision ID: 0007_sprint3_bloc2
Revises: 0006_sprint3_bloc1
Create Date: 2026-11-08

Implémente le Bloc 2 du diagramme UML Sprint 3 :
1. Module : création de la table des 13 modules ORSEC (1 à 13).
2. TypeCatastrophe : peuplement / synchronisation des 10 types de catastrophes (C1 à C10).
3. EtapeModule : énumération des étapes d'intervention (PREMIER_ENVOI, URGENCE, EVALUATION, REHABILITATION).
4. ModuleParType : table de jonction des modules mobilisés par type et par étape.
5. Clés étrangères : rattachement de organisme.module_id et utilisateur.module_id à module(id).
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0007_sprint3_bloc2"
down_revision: Union[str, Sequence[str], None] = "0006_sprint3_bloc1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. MODULE : Table des 13 modules ORSEC
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS module (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            numero INT NOT NULL UNIQUE,
            nom VARCHAR(150) NOT NULL,
            nom_arabe VARCHAR(150),
            CONSTRAINT ck_module_numero_valide CHECK (numero BETWEEN 1 AND 13)
        );
        CREATE INDEX IF NOT EXISTS idx_module_numero ON module (numero);

        -- Insertion des 13 modules ORSEC réglementaires
        INSERT INTO module (numero, nom, nom_arabe)
        VALUES
            (1, 'Commandement et coordination opérationnelle', 'القيادة والتنسيق'),
            (2, 'Secours et sauvetage', 'النجدة والإنقاذ'),
            (3, 'Soins médicaux et secours d''urgence', 'العلاج الطبي والإسعاف'),
            (4, 'Police et ordre public', 'الشرطة والنظام العام'),
            (5, 'Transmissions et télécommunications', 'المواصلات السلكية واللاسلكية'),
            (6, 'Ravitaillement et hébergement', 'التموين والإيواء'),
            (7, 'Déblaiement et travaux publics', 'رفع الأنقاض والأشغال العمومية'),
            (8, 'Transports et circulation', 'النقل والمرور'),
            (9, 'Énergie et eau potable', 'الطاقة والماء الشروب'),
            (10, 'Évaluation et expertise', 'التقييم والخبرة'),
            (11, 'Information et communication', 'الإعلام والاتصال'),
            (12, 'Assistance sociale et psychologique', 'المساعدة الاجتماعية والنفسية'),
            (13, 'Logistique et soutien', 'اللوجستيك والدعم')
        ON CONFLICT (numero) DO UPDATE SET
            nom = EXCLUDED.nom,
            nom_arabe = EXCLUDED.nom_arabe;
        """
    )

    # -------------------------------------------------------------------------
    # 2. TYPE_CATASTROPHE : Référentiel des 10 types de catastrophes (C1 à C10)
    # -------------------------------------------------------------------------
    op.execute(
        """
        INSERT INTO type_catastrophe (code, libelle, consignes_citoyens, actif)
        VALUES
            ('C1', 'Séismes et mouvements telluriques', 'Mettez-vous à l''abri sous une table robuste. Coupez gaz et électricité.', TRUE),
            ('C2', 'Inondations et crues', 'Gagnez les hauteurs. Ne traversez jamais une zone inondée à pied ou en voiture.', TRUE),
            ('C3', 'Feux de forêts et d''espaces naturels', 'Évacuez selon les consignes des autorités. Fermez volets et portes.', TRUE),
            ('C4', 'Risques climatiques extrêmes', 'Restez à l''abri. Évitez les déplacements non urgents.', TRUE),
            ('C5', 'Glissements de terrain et effondrements', 'Évacuez immédiatement le périmètre instable. Alertez les secours.', TRUE),
            ('C6', 'Risques industriels et technologiques majeurs', 'Confinez-vous à l''intérieur d''un bâtiment. Écoutez les consignes radio.', TRUE),
            ('C7', 'Risques radiologiques et nucléaires', 'Mettez-vous à l''abri dans un bâtiment clos. Suivez les instructions officielles.', TRUE),
            ('C8', 'Risques sanitaires et épidémies', 'Respectez les mesures d''hygiène et de confinement décrétées par les autorités.', TRUE),
            ('C9', 'Pollution marine et marées noires', 'Évitez tout contact avec la nappe polluante. Respectez l''interdiction de pêche.', TRUE),
            ('C10', 'Catastrophes de transport et grands accidents', 'Facilitez le passage des secours. N''encombrez pas les lignes d''urgence.', TRUE)
        ON CONFLICT (code) DO UPDATE SET
            libelle = EXCLUDED.libelle,
            consignes_citoyens = EXCLUDED.consignes_citoyens,
            actif = EXCLUDED.actif;
        """
    )

    # -------------------------------------------------------------------------
    # 3. ETAPE_MODULE : Type énuméré pour les étapes d'intervention
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'etape_module') THEN
                CREATE TYPE etape_module AS ENUM (
                    'PREMIER_ENVOI',
                    'URGENCE',
                    'EVALUATION',
                    'REHABILITATION'
                );
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 4. MODULE_PAR_TYPE : Association Type de Catastrophe <-> Modules ORSEC
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS module_par_type (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            type_catastrophe_id BIGINT NOT NULL,
            type_code VARCHAR(50),
            module_id BIGINT NOT NULL,
            etape etape_module NOT NULL,
            CONSTRAINT fk_mpt_type_catastrophe FOREIGN KEY (type_catastrophe_id)
                REFERENCES type_catastrophe(id) ON DELETE CASCADE,
            CONSTRAINT fk_mpt_module FOREIGN KEY (module_id)
                REFERENCES module(id) ON DELETE CASCADE,
            CONSTRAINT uq_module_par_type_etape UNIQUE (type_catastrophe_id, module_id, etape)
        );

        CREATE INDEX IF NOT EXISTS idx_mpt_type_catastrophe ON module_par_type (type_catastrophe_id);
        CREATE INDEX IF NOT EXISTS idx_mpt_module ON module_par_type (module_id);
        CREATE INDEX IF NOT EXISTS idx_mpt_type_code ON module_par_type (type_code);
        """
    )

    # Peupler les modules types d'intervention par catastrophe
    op.execute(
        """
        -- Exemple C2 (Inondations) : M1 (Commandement), M2 (Secours) en PREMIER_ENVOI, M3 (Santé), M7 (Déblaiement) en URGENCE
        INSERT INTO module_par_type (type_catastrophe_id, type_code, module_id, etape)
        SELECT tc.id, tc.code, m.id, 'PREMIER_ENVOI'::etape_module
        FROM type_catastrophe tc, module m
        WHERE tc.code = 'C2' AND m.numero IN (1, 2)
        ON CONFLICT DO NOTHING;

        INSERT INTO module_par_type (type_catastrophe_id, type_code, module_id, etape)
        SELECT tc.id, tc.code, m.id, 'URGENCE'::etape_module
        FROM type_catastrophe tc, module m
        WHERE tc.code = 'C2' AND m.numero IN (3, 4, 7, 9)
        ON CONFLICT DO NOTHING;

        -- Exemple C1 (Séismes) : M1, M2 en PREMIER_ENVOI, M3, M4, M6, M7 en URGENCE
        INSERT INTO module_par_type (type_catastrophe_id, type_code, module_id, etape)
        SELECT tc.id, tc.code, m.id, 'PREMIER_ENVOI'::etape_module
        FROM type_catastrophe tc, module m
        WHERE tc.code = 'C1' AND m.numero IN (1, 2)
        ON CONFLICT DO NOTHING;

        INSERT INTO module_par_type (type_catastrophe_id, type_code, module_id, etape)
        SELECT tc.id, tc.code, m.id, 'URGENCE'::etape_module
        FROM type_catastrophe tc, module m
        WHERE tc.code = 'C1' AND m.numero IN (3, 4, 6, 7)
        ON CONFLICT DO NOTHING;

        -- Exemple C3 (Feux de forêts) : M1, M2 en PREMIER_ENVOI, M4, M5, M8 en URGENCE
        INSERT INTO module_par_type (type_catastrophe_id, type_code, module_id, etape)
        SELECT tc.id, tc.code, m.id, 'PREMIER_ENVOI'::etape_module
        FROM type_catastrophe tc, module m
        WHERE tc.code = 'C3' AND m.numero IN (1, 2)
        ON CONFLICT DO NOTHING;
        """
    )

    # -------------------------------------------------------------------------
    # 5. CLÉS ÉTRANGÈRES : organisme.module_id et utilisateur.module_id
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_organisme_module'
            ) THEN
                ALTER TABLE organisme ADD CONSTRAINT fk_organisme_module
                    FOREIGN KEY (module_id) REFERENCES module(id) ON DELETE SET NULL;
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_utilisateur_module'
            ) THEN
                ALTER TABLE utilisateur ADD CONSTRAINT fk_utilisateur_module
                    FOREIGN KEY (module_id) REFERENCES module(id) ON DELETE SET NULL;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    # 1. Suppression des contraintes FK vers module
    op.execute(
        """
        ALTER TABLE utilisateur DROP CONSTRAINT IF EXISTS fk_utilisateur_module;
        ALTER TABLE organisme DROP CONSTRAINT IF EXISTS fk_organisme_module;
        """
    )

    # 2. Suppression de module_par_type
    op.execute("DROP TABLE IF EXISTS module_par_type CASCADE;")

    # 3. Suppression du type énuméré etape_module
    op.execute("DROP TYPE IF EXISTS etape_module CASCADE;")

    # 4. Suppression de la table module
    op.execute("DROP TABLE IF EXISTS module CASCADE;")

