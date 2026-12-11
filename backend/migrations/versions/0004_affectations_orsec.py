"""Affectations ORSEC, composantes et rôles simplifiés.

Revision ID: 0004_affectations_orsec
Revises: 0003_version_jeton
Create Date: 2026-11-01

Aligne la base sur le MCD « accès » :

- trois rôles seulement : Citoyen, Admin, Membre ORSEC ;
- les droits généraux restent portés par role_permission ;
- les droits opérationnels sont portés par une affectation à une composante
  ORSEC (affectation_permission), donc limités à cette composante ;
- une composante ORSEC est une structure opérationnelle (PC01, OPS01…), pas
  un rôle.

Le rôle « Admin » remplace « Administrateur système » : le trigger qui protège
le dernier administrateur est recréé avec le nouveau nom.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0004_affectations_orsec"
down_revision: Union[str, Sequence[str], None] = "0003_version_jeton"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crée les composantes, les affectations et le nouveau socle de rôles."""

    # ---------------------------------------------------------------- #
    # 1. Structures ORSEC
    # ---------------------------------------------------------------- #
    op.create_table(
        "composante_orsec",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("nom", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "actif", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "date_creation",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_composante_orsec")),
        sa.UniqueConstraint("code", name=op.f("uq_composante_orsec_code")),
    )

    op.create_table(
        "affectation",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("utilisateur_id", sa.BigInteger(), nullable=False),
        sa.Column("composante_id", sa.BigInteger(), nullable=False),
        sa.Column("role_temporaire", sa.String(length=150), nullable=True),
        sa.Column(
            "date_debut",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("date_fin", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "date_fin IS NULL OR date_fin >= date_debut",
            name=op.f("ck_affectation_dates"),
        ),
        sa.ForeignKeyConstraint(
            ["composante_id"],
            ["composante_orsec.id"],
            name=op.f("fk_affectation_composante_id_composante_orsec"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["utilisateur_id"],
            ["utilisateur.id"],
            name=op.f("fk_affectation_utilisateur_id_utilisateur"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_affectation")),
    )
    op.create_index(
        "idx_affectation_utilisateur", "affectation", ["utilisateur_id"], unique=False
    )
    op.create_index(
        "idx_affectation_composante", "affectation", ["composante_id"], unique=False
    )

    op.create_table(
        "affectation_permission",
        sa.Column("affectation_id", sa.BigInteger(), nullable=False),
        sa.Column("permission_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["affectation_id"],
            ["affectation.id"],
            name=op.f("fk_affectation_permission_affectation_id_affectation"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permission.id"],
            name=op.f("fk_affectation_permission_permission_id_permission"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "affectation_id", "permission_id", name=op.f("pk_affectation_permission")
        ),
    )

    # ---------------------------------------------------------------- #
    # 2. Données de référence ORSEC
    # ---------------------------------------------------------------- #
    op.execute(
        """
        INSERT INTO composante_orsec (code, nom, description) VALUES
            ('PC01', 'Poste de commandement principal',
             'Coordination générale de la réponse ORSEC.'),
            ('PC02', 'Poste de commandement avancé',
             'Coordination opérationnelle sur le terrain.'),
            ('OPS01', 'Opérations de secours',
             'Protection civile, secours et lutte.'),
            ('SEC01', 'Sécurité publique',
             'Police, gendarmerie et sécurisation.'),
            ('SAN01', 'Santé',
             'Prise en charge médicale et évacuation sanitaire.'),
            ('SOC01', 'Action sociale et humanitaire',
             'Accueil, hébergement et aide aux sinistrés.')
        """
    )

    # Droits opérationnels : ils existent dans le catalogue mais ne sont
    # volontairement rattachés à aucun rôle. Seule une affectation les accorde.
    op.execute(
        """
        INSERT INTO permission (code, description) VALUES
            ('CONSULTER_SITUATION_COMPOSANTE',
             'Consulter la situation de sa composante ORSEC'),
            ('ENGAGER_RESSOURCE',
             'Engager une ressource de sa composante'),
            ('ORDONNER_OPERATION',
             'Donner un ordre opérationnel dans sa composante'),
            ('DEMANDER_RENFORT',
             'Demander un renfort pour sa composante'),
            ('DIFFUSER_CONSIGNE_COMPOSANTE',
             'Diffuser une consigne au nom de sa composante'),
            ('VALIDER_RAPPORT_COMPOSANTE',
             'Valider un rapport de sa composante'),
            ('GERER_AFFECTATIONS_COMPOSANTE',
             'Gérer les affectations de sa composante')
        ON CONFLICT (code) DO NOTHING
        """
    )

    # ---------------------------------------------------------------- #
    # 3. Trois rôles : Citoyen, Admin, Membre ORSEC
    # ---------------------------------------------------------------- #
    op.execute(
        """
        INSERT INTO role (nom, description)
        SELECT 'Membre ORSEC', 'Membre affecté à une composante du dispositif ORSEC'
        WHERE NOT EXISTS (SELECT 1 FROM role WHERE nom = 'Membre ORSEC')
        """
    )
    op.execute(
        """
        UPDATE utilisateur
           SET role_id = (SELECT id FROM role WHERE nom = 'Membre ORSEC')
         WHERE role_id IN (
             SELECT id FROM role WHERE nom IN ('Agriculteur', 'Gestionnaire de crise')
         )
        """
    )
    op.execute(
        "DELETE FROM role WHERE nom IN ('Agriculteur', 'Gestionnaire de crise')"
    )
    # « Administrateur système » devient « Admin ». Si un rôle « Admin »
    # existe déjà, on fusionne les comptes pour ne laisser que trois rôles.
    op.execute(
        """
        DO $$
        DECLARE
            v_admin BIGINT;
            v_ancien BIGINT;
        BEGIN
            SELECT id INTO v_admin  FROM role WHERE nom = 'Admin';
            SELECT id INTO v_ancien FROM role WHERE nom = 'Administrateur système';

            IF v_admin IS NULL AND v_ancien IS NOT NULL THEN
                UPDATE role
                   SET nom = 'Admin',
                       description = 'Administrateur de la plateforme'
                 WHERE id = v_ancien;
            ELSIF v_admin IS NOT NULL AND v_ancien IS NOT NULL THEN
                UPDATE utilisateur SET role_id = v_admin WHERE role_id = v_ancien;
                DELETE FROM role WHERE id = v_ancien;
            END IF;
        END $$;
        """
    )

    # Matrice des droits généraux : les droits opérationnels n'y figurent pas.
    op.execute("DELETE FROM role_permission")
    op.execute(
        """
        INSERT INTO role_permission (role_id, permission_id)
        SELECT r.id, p.id
          FROM (VALUES
                ('Citoyen',       'SIGNALER_CATASTROPHE'),
                ('Citoyen',       'SIGNALER_DEGAT_AGRICOLE'),
                ('Citoyen',       'CONSULTER_SES_SIGNALEMENTS'),
                ('Membre ORSEC',  'CONSULTER_VALIDER_TOUS_SIGNALEMENTS'),
                ('Membre ORSEC',  'CONSULTER_SES_SIGNALEMENTS'),
                ('Admin',         'GERER_COMPTES_ROLES')
               ) AS m(role_nom, perm_code)
          JOIN role r       ON r.nom  = m.role_nom
          JOIN permission p ON p.code = m.perm_code
        """
    )

    # ---------------------------------------------------------------- #
    # 4. Fonctions de contrôle
    # ---------------------------------------------------------------- #
    # Le contrôle général reste basé sur le rôle.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION a_permission(p_utilisateur_id BIGINT, p_code TEXT)
        RETURNS BOOLEAN AS $$
            SELECT EXISTS (
                SELECT 1
                  FROM utilisateur u
                  JOIN role_permission rp ON rp.role_id = u.role_id
                  JOIN permission p       ON p.id = rp.permission_id
                 WHERE u.id = p_utilisateur_id
                   AND u.actif
                   AND p.code = p_code
            );
        $$ LANGUAGE sql STABLE
        """
    )
    # Le contrôle opérationnel exige une affectation valide dans la composante.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION a_permission_affectation(
            p_utilisateur_id BIGINT,
            p_composante_id BIGINT,
            p_code TEXT
        )
        RETURNS BOOLEAN AS $$
            SELECT EXISTS (
                SELECT 1
                  FROM affectation a
                  JOIN affectation_permission ap ON ap.affectation_id = a.id
                  JOIN permission p              ON p.id = ap.permission_id
                 WHERE a.utilisateur_id = p_utilisateur_id
                   AND a.composante_id  = p_composante_id
                   AND a.date_debut <= now()
                   AND (a.date_fin IS NULL OR a.date_fin >= now())
                   AND p.code = p_code
            );
        $$ LANGUAGE sql STABLE
        """
    )

    # Le trigger protège le dernier admin : il doit utiliser le nouveau nom.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_dernier_admin() RETURNS trigger AS $$
        DECLARE
            v_admin_role BIGINT;
        BEGIN
            SELECT id INTO v_admin_role FROM role WHERE nom = 'Admin';
            IF OLD.role_id = v_admin_role AND OLD.actif
               AND (NOT NEW.actif OR NEW.role_id <> v_admin_role) THEN
                IF NOT EXISTS (SELECT 1 FROM utilisateur
                                WHERE role_id = v_admin_role AND actif AND id <> OLD.id) THEN
                    RAISE EXCEPTION 'Impossible de désactiver le dernier administrateur actif (H-09)';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )


def downgrade() -> None:
    """Restaure le socle précédent (quatre rôles, sans affectations)."""

    # 1. Retirer les structures ORSEC.
    op.drop_table("affectation_permission")
    op.drop_index("idx_affectation_composante", table_name="affectation")
    op.drop_index("idx_affectation_utilisateur", table_name="affectation")
    op.drop_table("affectation")
    op.drop_table("composante_orsec")

    # 2. Retirer les permissions opérationnelles.
    op.execute(
        """
        DELETE FROM permission WHERE code IN (
            'CONSULTER_SITUATION_COMPOSANTE',
            'ENGAGER_RESSOURCE',
            'ORDONNER_OPERATION',
            'DEMANDER_RENFORT',
            'DIFFUSER_CONSIGNE_COMPOSANTE',
            'VALIDER_RAPPORT_COMPOSANTE',
            'GERER_AFFECTATIONS_COMPOSANTE'
        )
        """
    )

    # 3. Restaurer les anciens rôles.
    op.execute(
        """
        INSERT INTO role (nom) VALUES ('Agriculteur')
        ON CONFLICT (nom) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO role (nom) VALUES ('Gestionnaire de crise')
        ON CONFLICT (nom) DO NOTHING
        """
    )
    op.execute(
        """
        UPDATE role
           SET nom = 'Administrateur système'
         WHERE nom = 'Admin'
           AND NOT EXISTS (SELECT 1 FROM role r2 WHERE r2.nom = 'Administrateur système')
        """
    )
    op.execute(
        """
        UPDATE utilisateur
           SET role_id = (SELECT id FROM role WHERE nom = 'Citoyen')
         WHERE role_id = (SELECT id FROM role WHERE nom = 'Membre ORSEC')
        """
    )
    op.execute("DELETE FROM role WHERE nom = 'Membre ORSEC'")

    op.execute("DELETE FROM role_permission")
    op.execute(
        """
        INSERT INTO role_permission (role_id, permission_id)
        SELECT r.id, p.id
          FROM (VALUES
                ('Citoyen',                'SIGNALER_CATASTROPHE'),
                ('Citoyen',                'CONSULTER_SES_SIGNALEMENTS'),
                ('Agriculteur',            'SIGNALER_CATASTROPHE'),
                ('Agriculteur',            'SIGNALER_DEGAT_AGRICOLE'),
                ('Agriculteur',            'CONSULTER_SES_SIGNALEMENTS'),
                ('Gestionnaire de crise',  'CONSULTER_VALIDER_TOUS_SIGNALEMENTS'),
                ('Administrateur système', 'GERER_COMPTES_ROLES')
               ) AS m(role_nom, perm_code)
          JOIN role r       ON r.nom  = m.role_nom
          JOIN permission p ON p.code = m.perm_code
        """
    )

    # 4. Restaurer la fonction de contrôle historique.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_dernier_admin() RETURNS trigger AS $$
        DECLARE
            v_admin_role BIGINT;
        BEGIN
            SELECT id INTO v_admin_role FROM role WHERE nom = 'Administrateur système';
            IF OLD.role_id = v_admin_role AND OLD.actif
               AND (NOT NEW.actif OR NEW.role_id <> v_admin_role) THEN
                IF NOT EXISTS (SELECT 1 FROM utilisateur
                                WHERE role_id = v_admin_role AND actif AND id <> OLD.id) THEN
                    RAISE EXCEPTION 'Impossible de désactiver le dernier administrateur actif (H-09)';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute("DROP FUNCTION IF EXISTS a_permission_affectation(BIGINT, BIGINT, TEXT)")
