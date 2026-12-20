"""Add community programs and registrations tables

Revision ID: b8f1a2c3d4e5
Revises: 9a4c2e7f1b3d
Create Date: 2026-12-19 15:45:00.000000+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8f1a2c3d4e5"
down_revision: Union[str, None] = "9a4c2e7f1b3d"
branch_labels: Union[str, Sequence[None], None] = None
depends_on: Union[str, Sequence[None], None] = None


def _table_exists(bind, name: str) -> bool:
    return sa.inspect(bind).has_table(name)


def _column_exists(bind, table: str, name: str) -> bool:
    return any(column["name"] == name for column in sa.inspect(bind).get_columns(table))


def _index_exists(bind, table: str, name: str) -> bool:
    return any(
        index["name"] == name
        for index in sa.inspect(bind).get_indexes(table)
    )


def upgrade() -> None:
    bind = op.get_bind()

    if not _table_exists(bind, "community_programs"):
        op.create_table(
            "community_programs",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column(
                "program_type",
                sa.String(length=50),
                nullable=False,
            ),
            sa.Column("organizer", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("location", sa.String(length=255), nullable=False),
            sa.Column(
                "starts_at",
                sa.DateTime(timezone=True),
                nullable=False,
            ),
            sa.Column(
                "ends_at",
                sa.DateTime(timezone=True),
                nullable=False,
            ),
            sa.Column("registration_url", sa.String(length=500), nullable=True),
            sa.Column("seats_total", sa.Integer(), nullable=True),
            sa.Column("seats_available", sa.Integer(), nullable=True),
            sa.Column(
                "status",
                sa.String(length=30),
                nullable=False,
                server_default="active",
            ),
            sa.Column("topics", sa.JSON(), nullable=True),
            sa.Column(
                "created_by_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.UniqueConstraint(
                "title",
                "starts_at",
                name="uq_community_program_title_starts_at",
            ),
            sa.Index("ix_community_programs_program_type", "program_type"),
            sa.Index("ix_community_programs_status", "status"),
            sa.Index("ix_community_programs_created_by_id", "created_by_id"),
        )

    if not _table_exists(bind, "community_registrations"):
        op.create_table(
            "community_registrations",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "program_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("community_programs.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "patient_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("attendee_name", sa.String(length=255), nullable=False),
            sa.Column("attendee_phone", sa.String(length=50), nullable=False),
            sa.Column("attendee_email", sa.String(length=255), nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.UniqueConstraint(
                "program_id",
                "patient_id",
                name="uq_community_registration_program_patient",
            ),
            sa.Index("ix_community_registrations_program_id", "program_id"),
            sa.Index("ix_community_registrations_patient_id", "patient_id"),
        )


def downgrade() -> None:
    bind = op.get_bind()

    if _table_exists(bind, "community_registrations"):
        op.drop_table("community_registrations")
    if _table_exists(bind, "community_programs"):
        op.drop_table("community_programs")
