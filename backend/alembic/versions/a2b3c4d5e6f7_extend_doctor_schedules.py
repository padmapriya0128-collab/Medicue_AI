"""extend doctor schedules with breaks, modes, and date exceptions

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
Create Date: 2026-12-25 12:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a2b3c4d5e6f7"
down_revision: Union[str, Sequence[str], None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    existing_ds_cols = {c["name"] for c in inspector.get_columns("doctor_schedules")}

    for col in (
        sa.Column("break_start_time", sa.Time(), nullable=True),
        sa.Column("break_end_time", sa.Time(), nullable=True),
        sa.Column("allow_in_person", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("allow_teleconsultation", sa.Boolean(), nullable=False, server_default=sa.true()),
    ):
        if col.name not in existing_ds_cols:
            op.add_column("doctor_schedules", col)

    if "doctor_schedule_exceptions" not in existing_tables:
        op.create_table(
            "doctor_schedule_exceptions",
            sa.Column("id", sa.UUID(), primary_key=True),
            sa.Column(
                "doctor_id",
                sa.UUID(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("exception_date", sa.Date(), nullable=False),
            sa.Column("exception_type", sa.String(30), nullable=False),
            sa.Column("start_time", sa.Time(), nullable=True),
            sa.Column("end_time", sa.Time(), nullable=True),
            sa.Column("slot_duration_minutes", sa.Integer(), nullable=True),
            sa.Column("break_start_time", sa.Time(), nullable=True),
            sa.Column("break_end_time", sa.Time(), nullable=True),
            sa.Column("allow_in_person", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("allow_teleconsultation", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("reason", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index(
            "ix_doctor_schedule_exceptions_doctor_id",
            "doctor_schedule_exceptions",
            ["doctor_id"],
        )
        op.create_index(
            "ix_doctor_schedule_exceptions_exception_date",
            "doctor_schedule_exceptions",
            ["exception_date"],
        )


def downgrade() -> None:
    op.drop_table("doctor_schedule_exceptions")
    for col in (
        "allow_teleconsultation",
        "allow_in_person",
        "break_end_time",
        "break_start_time",
    ):
        op.drop_column("doctor_schedules", col)
