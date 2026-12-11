"""Migration Sprint 3 - Audit, Journalisation et Notifications.

Revision ID: 0011_sprint3_bloc6
Revises: 0010_sprint3_bloc5
Create Date: 2026-11-08

Implémente le Bloc 6 du diagramme UML Sprint 3 :
1. TypeNotification : énumération des types de notifications (ALERTE, INFO, URGENCE, ROUTAGE).
2. Notification : notifications transmises aux utilisateurs avec état de lecture.
3. Journal : traçabilité complète, audit des actions sensibles et conformité ISO/IEC 27001.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0011_sprint3_bloc6"
down_revision: Union[str, Sequence[str], None] = "0010_sprint3_bloc5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. TYPE_NOTIFICATION : énumération des catégories de notifications
    # -------------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'type_notification') THEN
                CREATE TYPE type_notification AS ENUM ('ALERTE', 'INFO', 'URGENCE', 'ROUTAGE');
            END IF;
        END $$;
        """
    )

    # -------------------------------------------------------------------------
    # 2. NOTIFICATION : table des alertes et messages opérationnels
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS notification (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            destinataire_id BIGINT NOT NULL,
            titre VARCHAR(200) NOT NULL,
            message TEXT NOT NULL,
            type type_notification NOT NULL,
            lue BOOLEAN NOT NULL DEFAULT FALSE,
            date_envoi TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT fk_notification_destinataire FOREIGN KEY (destinataire_id)
                REFERENCES utilisateur(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_notification_destinataire ON notification (destinataire_id);
        CREATE INDEX IF NOT EXISTS idx_notification_type ON notification (type);
        CREATE INDEX IF NOT EXISTS idx_notification_lue ON notification (lue);
        CREATE INDEX IF NOT EXISTS idx_notification_dest_lue ON notification (destinataire_id, lue);
        CREATE INDEX IF NOT EXISTS idx_notification_date ON notification (date_envoi DESC);
        """
    )

    # -------------------------------------------------------------------------
    # 3. JOURNAL : table d'audit et traçabilité des opérations
    # -------------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS journal (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            utilisateur_id BIGINT,
            action VARCHAR(100) NOT NULL,
            entite VARCHAR(100) NOT NULL,
            entite_id BIGINT,
            details JSONB,
            ip_adresse VARCHAR(45),
            date_action TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT fk_journal_utilisateur FOREIGN KEY (utilisateur_id)
                REFERENCES utilisateur(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_journal_user ON journal (utilisateur_id);
        CREATE INDEX IF NOT EXISTS idx_journal_action ON journal (action);
        CREATE INDEX IF NOT EXISTS idx_journal_entite ON journal (entite, entite_id);
        CREATE INDEX IF NOT EXISTS idx_journal_date ON journal (date_action DESC);
        """
    )


def downgrade() -> None:
    # 1. Suppression des tables
    op.execute("DROP TABLE IF EXISTS journal CASCADE;")
    op.execute("DROP TABLE IF EXISTS notification CASCADE;")

    # 2. Suppression de l'énumération
    op.execute("DROP TYPE IF EXISTS type_notification CASCADE;")

