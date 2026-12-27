"""add attached_scan_id to appointments

Revision ID: b3c4d5e6f7a8
Revises: a2b3c4d5e6f7
Create Date: 2026-12-25 19:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b3c4d5e6f7a8"
down_revision: Union[str, Sequence[str], None] = "a2b3c4d5e6f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable attached_scan_id FK to appointments."""
    with op.batch_alter_table("appointments", schema=None) as batch_op:
        batch_op.add_column(sa.Column("attached_scan_id", sa.UUID(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_appointments_attached_scan_id"),
            ["attached_scan_id"],
            unique=False,
        )
        batch_op.create_foreign_key(
            "fk_appointments_attached_scan_id_scans",
            "scans",
            ["attached_scan_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Remove attached_scan_id FK from appointments."""
    with op.batch_alter_table("appointments", schema=None) as batch_op:
        batch_op.drop_constraint(
            "fk_appointments_attached_scan_id_scans", type_="foreignkey"
        )
        batch_op.drop_index(batch_op.f("ix_appointments_attached_scan_id"))
        batch_op.drop_column("attached_scan_id")
