"""Add identification columns to ai_analyses

Revision ID: e36d8fb9b8ed
Revises: 
Create Date: 2026-12-19 09:18:48.158356+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'e36d8fb9b8ed'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("ai_analyses") as batch_op:
        batch_op.add_column(sa.Column("identified_region", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("identification_source", sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column("identification_status", sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column("identification_message", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("ai_analyses") as batch_op:
        batch_op.drop_column("identified_region")
        batch_op.drop_column("identification_source")
        batch_op.drop_column("identification_status")
        batch_op.drop_column("identification_message")
