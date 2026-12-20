"""Add scan uploader ownership and nullable patient link

Revision ID: c7e3f1a9b2d4
Revises: b8f1a2c3d4e5
Create Date: 2026-12-19 17:10:00.000000+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7e3f1a9b2d4"
down_revision: Union[str, None] = "b8f1a2c3d4e5"
branch_labels: Union[str, Sequence[None], None] = None
depends_on: Union[str, Sequence[None], None] = None


def _column_exists(bind, table: str, name: str) -> bool:
    return any(column["name"] == name for column in sa.inspect(bind).get_columns(table))


def _index_exists(bind, table: str, name: str) -> bool:
    return any(
        index["name"] == name
        for index in sa.inspect(bind).get_indexes(table)
    )


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("scans") as batch_op:
        if not _column_exists(bind, "scans", "uploaded_by_id"):
            batch_op.add_column(
                sa.Column(
                    "uploaded_by_id",
                    sa.UUID(as_uuid=True),
                    nullable=True,
                )
            )
        # Make the patient link nullable to allow independent doctor uploads.
        batch_op.alter_column(
            "patient_id",
            existing_type=sa.UUID(as_uuid=True),
            nullable=True,
        )
        if not _index_exists(bind, "scans", "ix_scans_uploaded_by_id"):
            batch_op.create_index("ix_scans_uploaded_by_id", ["uploaded_by_id"])


def downgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("scans") as batch_op:
        if _index_exists(bind, "scans", "ix_scans_uploaded_by_id"):
            batch_op.drop_index("ix_scans_uploaded_by_id")
        if _column_exists(bind, "scans", "uploaded_by_id"):
            batch_op.drop_column("uploaded_by_id")
        # Restore NOT NULL on patient_id. This is only safe if no independent
        # (patient_id IS NULL) rows exist; guard by leaving nullable if they do.
        has_null = bind.execute(
            sa.text("SELECT COUNT(*) FROM scans WHERE patient_id IS NULL")
        ).scalar()
        if not has_null:
            batch_op.alter_column(
                "patient_id",
                existing_type=sa.UUID(as_uuid=True),
                nullable=False,
            )
