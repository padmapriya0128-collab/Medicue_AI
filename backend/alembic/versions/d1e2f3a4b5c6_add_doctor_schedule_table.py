"""Add doctor schedules table

Revision ID: d1e2f3a4b5c6
Revises: c7e3f1a9b2d4
Create Date: 2026-12-23 00:00:00.000000+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, None] = "c7e3f1a9b2d4"
branch_labels: Union[str, Sequence[None], None] = None
depends_on: Union[str, Sequence[None], None] = None


def _table_exists(bind, name: str) -> bool:
    return sa.inspect(bind).has_table(name)


def _index_exists(bind, table: str, name: str) -> bool:
    return any(
        index["name"] == name
        for index in sa.inspect(bind).get_indexes(table)
    )


def upgrade() -> None:
    bind = op.get_bind()

    if not _table_exists(bind, "doctor_schedules"):
        op.create_table(
            "doctor_schedules",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "doctor_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("day_of_week", sa.Integer(), nullable=False),
            sa.Column("start_time", sa.Time(), nullable=False),
            sa.Column("end_time", sa.Time(), nullable=False),
            sa.Column(
                "slot_duration_minutes",
                sa.Integer(),
                nullable=False,
                server_default="30",
            ),
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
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
            sa.CheckConstraint(
                "day_of_week >= 0 AND day_of_week <= 6",
                name="ck_doctor_schedules_day_of_week",
            ),
            sa.CheckConstraint(
                "start_time < end_time",
                name="ck_doctor_schedules_time_order",
            ),
            sa.CheckConstraint(
                "slot_duration_minutes > 0 AND slot_duration_minutes <= 480",
                name="ck_doctor_schedules_slot_duration",
            ),
        )

        # Indexes
        if not _index_exists(bind, "doctor_schedules", "ix_doctor_schedules_doctor_id"):
            op.create_index(
                "ix_doctor_schedules_doctor_id",
                "doctor_schedules",
                ["doctor_id"],
            )
        if not _index_exists(bind, "doctor_schedules", "ix_doctor_schedules_day_of_week"):
            op.create_index(
                "ix_doctor_schedules_day_of_week",
                "doctor_schedules",
                ["day_of_week"],
            )
        if not _index_exists(bind, "doctor_schedules", "ix_doctor_schedules_is_active"):
            op.create_index(
                "ix_doctor_schedules_is_active",
                "doctor_schedules",
                ["is_active"],
            )


def downgrade() -> None:
    bind = op.get_bind()

    if _table_exists(bind, "doctor_schedules"):
        op.drop_table("doctor_schedules")
