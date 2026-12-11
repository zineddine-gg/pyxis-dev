"""Profil utilisateur complété et description des rôles.

Revision ID: 0002_profil_utilisateur_role
Revises: 0001_initial_schema
Create Date: 2026-11-01

Aligne la base sur les modèles du module utilisateurs :
- role.description ;
- utilisateur.prenom, num_tel, fonction_officielle ;
- index unique sur utilisateur.num_tel (facultatif mais unique s'il est renseigné).

Ces colonnes existaient déjà dans database/sprint1_schema.sql mais pas dans la
migration 0001, qui est la source de vérité appliquée par l'application.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0002_profil_utilisateur_role"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Ajoute les champs de profil et la description des rôles."""
    op.add_column("role", sa.Column("description", sa.Text(), nullable=True))

    op.add_column(
        "utilisateur",
        sa.Column("prenom", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "utilisateur",
        sa.Column("num_tel", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "utilisateur",
        sa.Column("fonction_officielle", sa.String(length=150), nullable=True),
    )

    # PostgreSQL autorise plusieurs NULL dans un index unique : le numéro reste
    # facultatif, mais deux comptes ne peuvent pas partager le même numéro.
    op.create_index(
        "uq_utilisateur_num_tel",
        "utilisateur",
        ["num_tel"],
        unique=True,
    )


def downgrade() -> None:
    """Retire les champs ajoutés par cette migration."""
    op.drop_index("uq_utilisateur_num_tel", table_name="utilisateur")

    op.drop_column("utilisateur", "fonction_officielle")
    op.drop_column("utilisateur", "num_tel")
    op.drop_column("utilisateur", "prenom")

    op.drop_column("role", "description")
