"""Version des jetons pour révoquer les sessions existantes.

Revision ID: 0003_version_jeton
Revises: 0002_profil_utilisateur_role
Create Date: 2026-11-01

Ajoute un compteur de version sur l'utilisateur. Il est inclus dans les jetons
JWT (claim « ver ») et comparé à chaque authentification. Un changement de mot
de passe incrémente ce compteur, ce qui invalide immédiatement tous les jetons
déjà émis pour ce compte.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0003_version_jeton"
down_revision: Union[str, Sequence[str], None] = "0002_profil_utilisateur_role"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Ajoute la version de jeton, initialisée à 0 pour les comptes existants."""
    op.add_column(
        "utilisateur",
        sa.Column(
            "version_jeton",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Retire la version de jeton."""
    op.drop_column("utilisateur", "version_jeton")
