"""merge_sprint2_et_orsec

Revision ID: 43c080aae872
Revises: 0004_affectations_orsec, a93b41afbf87
Create Date: 2026-11-02 21:27:41.178913

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '43c080aae872'
down_revision: Union[str, Sequence[str], None] = ('0004_affectations_orsec', 'a93b41afbf87')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
