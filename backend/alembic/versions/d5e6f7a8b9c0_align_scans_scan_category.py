"""align scans.scan_category length and nullability with Scan model

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-26 20:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d5e6f7a8b9c0"
down_revision: Union[str, Sequence[str], None] = "c4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Allow nullable scan_category up to 100 chars to match Scan SQLAlchemy model."""
    with op.batch_alter_table("scans", schema=None) as batch_op:
        batch_op.alter_column(
            "scan_category",
            existing_type=sa.String(50),
            type_=sa.String(100),
            nullable=True,
        )


def downgrade() -> None:
    """Restore NOT NULL only when no NULL/oversized values exist."""
    bind = op.get_bind()
    has_null_or_long = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM scans "
            "WHERE scan_category IS NULL OR LENGTH(scan_category) > 50"
        )
    ).scalar()
    if not has_null_or_long:
        with op.batch_alter_table("scans", schema=None) as batch_op:
            batch_op.alter_column(
                "scan_category",
                existing_type=sa.String(100),
                type_=sa.String(50),
                nullable=False,
            )
