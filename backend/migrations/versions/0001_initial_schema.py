"""Schéma initial CADM (Sprint 1) : authentification et signalements.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-10-31

Cette migration est la source de vérité du schéma. Elle active PostGIS, crée
les types, les tables, les contraintes, les index, les fonctions/triggers
métier et les données de référence (rôles, permissions, catégories).
Le script database/sprint1_schema.sql sert uniquement de référence de
comparaison et n'est plus exécuté par l'application.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crée le schéma initial, les données de référence et les triggers."""
    # L'extension précède toute colonne spatiale (même si geom arrive au P1).
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "categorie_catastrophe",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("libelle", sa.String(length=100), nullable=False),
        sa.Column("actif", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categorie_catastrophe")),
        sa.UniqueConstraint("libelle", name=op.f("uq_categorie_catastrophe_libelle")),
    )
    op.create_table(
        "permission",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permission")),
        sa.UniqueConstraint("code", name=op.f("uq_permission_code")),
    )
    op.create_table(
        "role",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role")),
        sa.UniqueConstraint("nom", name=op.f("uq_role_nom")),
    )
    op.create_table(
        "role_permission",
        sa.Column("role_id", sa.BigInteger(), nullable=False),
        sa.Column("permission_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permission.id"],
            name=op.f("fk_role_permission_permission_id_permission"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["role.id"],
            name=op.f("fk_role_permission_role_id_role"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name=op.f("pk_role_permission")),
    )
    op.create_table(
        "utilisateur",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("nom", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("mot_de_passe_hache", sa.String(length=255), nullable=False),
        sa.Column("actif", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "date_creation",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("role_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["role.id"], name=op.f("fk_utilisateur_role_id_role")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_utilisateur")),
    )
    op.create_index("idx_utilisateur_role", "utilisateur", ["role_id"], unique=False)
    op.create_index(
        "uq_utilisateur_email",
        "utilisateur",
        [sa.literal_column("lower(email)")],
        unique=True,
    )
    op.create_table(
        "signalement",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column(
            "type",
            sa.Enum("CATASTROPHE", "DEGAT_AGRICOLE", name="type_signalement"),
            nullable=False,
        ),
        sa.Column("categorie_id", sa.BigInteger(), nullable=True),
        sa.Column("nombre_personnes", sa.Integer(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "date_creation",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "statut",
            sa.Enum(
                "NON_VERIFIE",
                "CONFIRME",
                "REJETE",
                name="statut_signalement",
            ),
            server_default=sa.text("'NON_VERIFIE'"),
            nullable=False,
        ),
        sa.Column("date_verification", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verificateur_id", sa.BigInteger(), nullable=True),
        sa.Column("motif_rejet", sa.Text(), nullable=True),
        sa.Column("auteur_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "(statut = 'NON_VERIFIE' AND date_verification IS NULL AND verificateur_id IS NULL AND motif_rejet IS NULL) "
            "OR (statut = 'CONFIRME' AND date_verification IS NOT NULL AND verificateur_id IS NOT NULL AND motif_rejet IS NULL) "
            "OR (statut = 'REJETE' AND date_verification IS NOT NULL AND verificateur_id IS NOT NULL)",
            name=op.f("ck_signalement_verif_coherente"),
        ),
        sa.CheckConstraint(
            "type = 'DEGAT_AGRICOLE' OR categorie_id IS NOT NULL",
            name=op.f("ck_signalement_categorie_catastrophe"),
        ),
        sa.CheckConstraint("nombre_personnes > 0", name=op.f("ck_signalement_nombre_personnes")),
        sa.ForeignKeyConstraint(
            ["auteur_id"],
            ["utilisateur.id"],
            name=op.f("fk_signalement_auteur_id_utilisateur"),
        ),
        sa.ForeignKeyConstraint(
            ["categorie_id"],
            ["categorie_catastrophe.id"],
            name=op.f("fk_signalement_categorie_id_categorie_catastrophe"),
        ),
        sa.ForeignKeyConstraint(
            ["verificateur_id"],
            ["utilisateur.id"],
            name=op.f("fk_signalement_verificateur_id_utilisateur"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_signalement")),
    )
    op.create_index("idx_signalement_auteur", "signalement", ["auteur_id"], unique=False)
    op.create_index(
        "idx_signalement_date",
        "signalement",
        [sa.literal_column("date_creation DESC"), sa.literal_column("id DESC")],
        unique=False,
    )
    op.create_index("idx_signalement_statut", "signalement", ["statut"], unique=False)
    op.create_index("idx_signalement_type", "signalement", ["type"], unique=False)
    op.create_index(
        "idx_signalement_verificateur",
        "signalement",
        ["verificateur_id"],
        unique=False,
    )
    op.create_table(
        "degat_agricole",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column(
            "categorie",
            sa.Enum("CULTURES", "ANIMAUX", "BATIMENTS", name="type_degat"),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("signalement_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["signalement_id"],
            ["signalement.id"],
            name=op.f("fk_degat_agricole_signalement_id_signalement"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_degat_agricole")),
        sa.UniqueConstraint("signalement_id", "categorie", name="uq_degat_par_signalement"),
    )
    op.create_table(
        "localisation",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("adresse", sa.String(length=500), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("precision_m", sa.Float(), nullable=True),
        sa.Column("signalement_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "(adresse IS NOT NULL AND btrim(adresse) <> '') OR latitude IS NOT NULL",
            name=op.f("ck_localisation_localisation_presente"),
        ),
        sa.CheckConstraint(
            "(latitude IS NULL) = (longitude IS NULL)",
            name=op.f("ck_localisation_coords_completes"),
        ),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name=op.f("ck_localisation_latitude")),
        sa.CheckConstraint(
            "longitude BETWEEN -180 AND 180",
            name=op.f("ck_localisation_longitude"),
        ),
        sa.CheckConstraint("precision_m >= 0", name=op.f("ck_localisation_precision_m")),
        sa.ForeignKeyConstraint(
            ["signalement_id"],
            ["signalement.id"],
            name=op.f("fk_localisation_signalement_id_signalement"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_localisation")),
        sa.UniqueConstraint("signalement_id", name="uq_localisation_signalement"),
    )
    op.create_table(
        "photo",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("chemin_fichier", sa.String(length=500), nullable=False),
        sa.Column("format", sa.String(length=10), nullable=False),
        sa.Column("taille_octets", sa.BigInteger(), nullable=False),
        sa.Column("signalement_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("taille_octets > 0", name=op.f("ck_photo_taille_octets")),
        sa.ForeignKeyConstraint(
            ["signalement_id"],
            ["signalement.id"],
            name=op.f("fk_photo_signalement_id_signalement"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_photo")),
        sa.UniqueConstraint("signalement_id", name="uq_photo_signalement"),
    )

    # ---------------------------------------------------------------- #
    # Données de référence (authentification et catégories)
    # ---------------------------------------------------------------- #
    op.execute(
        """
        INSERT INTO role (nom) VALUES
            ('Citoyen'),
            ('Agriculteur'),
            ('Gestionnaire de crise'),
            ('Administrateur système')
        """
    )
    op.execute(
        """
        INSERT INTO categorie_catastrophe (libelle) VALUES
            ('Incendie de forêt'),
            ('Inondation'),
            ('Séisme'),
            ('Glissement de terrain'),
            ('Tempête'),
            ('Accident de la route'),
            ('Accident industriel'),
            ('Autre')
        """
    )
    op.execute(
        """
        INSERT INTO permission (code, description) VALUES
            ('SIGNALER_CATASTROPHE', 'Signaler une catastrophe (formulaire standard)'),
            ('SIGNALER_DEGAT_AGRICOLE', 'Signaler des dégâts agricoles'),
            ('CONSULTER_SES_SIGNALEMENTS', 'Consulter ses propres signalements'),
            ('CONSULTER_VALIDER_TOUS_SIGNALEMENTS', 'Consulter, confirmer ou rejeter tous les signalements'),
            ('GERER_COMPTES_ROLES', 'Gérer les comptes et les rôles')
        """
    )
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

    # ---------------------------------------------------------------- #
    # Fonctions et triggers métier (référence sprint1_schema.sql)
    # ---------------------------------------------------------------- #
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
    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_signalement_creation() RETURNS trigger AS $$
        BEGIN
            IF NEW.type = 'CATASTROPHE' AND NOT a_permission(NEW.auteur_id, 'SIGNALER_CATASTROPHE') THEN
                RAISE EXCEPTION 'Utilisateur % non autorisé à signaler une catastrophe', NEW.auteur_id;
            END IF;
            IF NEW.type = 'DEGAT_AGRICOLE' AND NOT a_permission(NEW.auteur_id, 'SIGNALER_DEGAT_AGRICOLE') THEN
                RAISE EXCEPTION 'Utilisateur % non autorisé à signaler des dégâts agricoles', NEW.auteur_id;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER signalement_creation
            BEFORE INSERT ON signalement
            FOR EACH ROW EXECUTE FUNCTION trg_signalement_creation()
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_signalement_maj() RETURNS trigger AS $$
        BEGIN
            IF OLD.statut <> 'NON_VERIFIE' AND NEW.statut IS DISTINCT FROM OLD.statut THEN
                RAISE EXCEPTION 'Le statut d''un signalement déjà traité ne peut pas être modifié (H-10)';
            END IF;
            IF NEW.verificateur_id IS NOT NULL
               AND NEW.verificateur_id IS DISTINCT FROM OLD.verificateur_id
               AND NOT a_permission(NEW.verificateur_id, 'CONSULTER_VALIDER_TOUS_SIGNALEMENTS') THEN
                RAISE EXCEPTION 'Utilisateur % non autorisé à valider les signalements', NEW.verificateur_id;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER signalement_maj
            BEFORE UPDATE ON signalement
            FOR EACH ROW EXECUTE FUNCTION trg_signalement_maj()
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_degat_type() RETURNS trigger AS $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM signalement WHERE id = NEW.signalement_id AND type = 'DEGAT_AGRICOLE') THEN
                RAISE EXCEPTION 'Le signalement % n''est pas de type DEGAT_AGRICOLE', NEW.signalement_id;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER degat_type
            BEFORE INSERT ON degat_agricole
            FOR EACH ROW EXECUTE FUNCTION trg_degat_type()
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_degat_obligatoire() RETURNS trigger AS $$
        DECLARE
            v_id BIGINT;
        BEGIN
            IF TG_TABLE_NAME = 'degat_agricole' THEN
                v_id := OLD.signalement_id;
            ELSE
                v_id := NEW.id;
            END IF;
            IF EXISTS (SELECT 1 FROM signalement WHERE id = v_id AND type = 'DEGAT_AGRICOLE')
               AND NOT EXISTS (SELECT 1 FROM degat_agricole WHERE signalement_id = v_id) THEN
                RAISE EXCEPTION 'Le signalement % doit avoir au moins un type de dégât (RG-T5-1)', v_id;
            END IF;
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER degat_obligatoire_signalement
            AFTER INSERT ON signalement
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW EXECUTE FUNCTION trg_degat_obligatoire()
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER degat_obligatoire_suppression
            AFTER DELETE ON degat_agricole
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW EXECUTE FUNCTION trg_degat_obligatoire()
        """
    )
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
    op.execute(
        """
        CREATE TRIGGER dernier_admin
            BEFORE UPDATE OF actif, role_id ON utilisateur
            FOR EACH ROW EXECUTE FUNCTION trg_dernier_admin()
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION confirmer_signalement(p_signalement_id BIGINT, p_verificateur_id BIGINT)
        RETURNS VOID AS $$
        BEGIN
            UPDATE signalement
               SET statut = 'CONFIRME',
                   date_verification = now(),
                   verificateur_id = p_verificateur_id,
                   motif_rejet = NULL
             WHERE id = p_signalement_id
               AND statut = 'NON_VERIFIE';

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Signalement % introuvable ou déjà traité', p_signalement_id;
            END IF;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION rejeter_signalement(p_signalement_id BIGINT, p_verificateur_id BIGINT, p_motif TEXT DEFAULT NULL)
        RETURNS VOID AS $$
        BEGIN
            UPDATE signalement
               SET statut = 'REJETE',
                   date_verification = now(),
                   verificateur_id = p_verificateur_id,
                   motif_rejet = p_motif
             WHERE id = p_signalement_id
               AND statut = 'NON_VERIFIE';

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Signalement % introuvable ou déjà traité', p_signalement_id;
            END IF;
        END;
        $$ LANGUAGE plpgsql
        """
    )


def downgrade() -> None:
    """Supprime les objets créés par la migration, dans l'ordre inverse."""
    op.drop_table("photo")
    op.drop_table("localisation")
    op.drop_table("degat_agricole")
    op.drop_index("idx_signalement_verificateur", table_name="signalement")
    op.drop_index("idx_signalement_type", table_name="signalement")
    op.drop_index("idx_signalement_statut", table_name="signalement")
    op.drop_index("idx_signalement_date", table_name="signalement")
    op.drop_index("idx_signalement_auteur", table_name="signalement")
    op.drop_table("signalement")
    op.drop_index("uq_utilisateur_email", table_name="utilisateur")
    op.drop_index("idx_utilisateur_role", table_name="utilisateur")
    op.drop_table("utilisateur")
    op.drop_table("role_permission")
    op.drop_table("role")
    op.drop_table("permission")
    op.drop_table("categorie_catastrophe")

    for function in (
        "rejeter_signalement",
        "confirmer_signalement",
        "trg_dernier_admin",
        "trg_degat_obligatoire",
        "trg_degat_type",
        "trg_signalement_maj",
        "trg_signalement_creation",
        "a_permission",
    ):
        op.execute(f"DROP FUNCTION IF EXISTS {function} CASCADE")

    op.execute("DROP TYPE IF EXISTS type_degat")
    op.execute("DROP TYPE IF EXISTS statut_signalement")
    op.execute("DROP TYPE IF EXISTS type_signalement")
