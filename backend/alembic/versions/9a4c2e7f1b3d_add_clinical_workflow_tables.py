"""Add clinical workflow tables and case sign-off columns

Revision ID: 9a4c2e7f1b3d
Revises: e36d8fb9b8ed
Create Date: 2026-12-19 14:35:00.000000+00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9a4c2e7f1b3d"
down_revision: Union[str, None] = "e36d8fb9b8ed"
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

    with op.batch_alter_table("cases") as batch_op:
        if not _column_exists(bind, "cases", "doctor_findings"):
            batch_op.add_column(sa.Column("doctor_findings", sa.Text(), nullable=True))
        if not _column_exists(bind, "cases", "doctor_observations"):
            batch_op.add_column(sa.Column("doctor_observations", sa.Text(), nullable=True))
        if not _column_exists(bind, "cases", "signed_off_by_id"):
            batch_op.add_column(
                sa.Column("signed_off_by_id", sa.UUID(as_uuid=True), nullable=True)
            )
        if not _column_exists(bind, "cases", "signed_off_at"):
            batch_op.add_column(
                sa.Column("signed_off_at", sa.DateTime(timezone=True), nullable=True)
            )
        if not _index_exists(bind, "cases", "ix_cases_signed_off_by_id"):
            batch_op.create_index("ix_cases_signed_off_by_id", ["signed_off_by_id"])

    if not _table_exists(bind, "doctor_review_requests"):
        op.create_table(
            "doctor_review_requests",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "patient_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "scan_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("scans.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "analysis_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("ai_analyses.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "status",
                sa.String(length=30),
                nullable=False,
                server_default="pending",
            ),
            sa.Column("patient_note", sa.Text(), nullable=True),
            sa.Column(
                "doctor_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "reviewed_by_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("findings", sa.Text(), nullable=True),
            sa.Column("observations", sa.Text(), nullable=True),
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
            sa.Index("ix_doctor_review_requests_patient_id", "patient_id"),
            sa.Index("ix_doctor_review_requests_scan_id", "scan_id"),
            sa.Index("ix_doctor_review_requests_status", "status"),
            sa.Index("ix_doctor_review_requests_doctor_id", "doctor_id"),
            sa.Index("ix_doctor_review_requests_reviewed_by_id", "reviewed_by_id"),
        )

    if not _table_exists(bind, "doctor_assessments"):
        op.create_table(
            "doctor_assessments",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "doctor_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "patient_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "scan_id",
                sa.UUID(as_uuid=True),
                sa.ForeignKey("scans.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("findings", sa.Text(), nullable=False),
            sa.Column("observations", sa.Text(), nullable=True),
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
                "doctor_id",
                "scan_id",
                name="uq_doctor_assessment_doctor_scan",
            ),
            sa.Index("ix_doctor_assessments_doctor_id", "doctor_id"),
            sa.Index("ix_doctor_assessments_patient_id", "patient_id"),
            sa.Index("ix_doctor_assessments_scan_id", "scan_id"),
        )


def downgrade() -> None:
    bind = op.get_bind()

    if _table_exists(bind, "doctor_assessments"):
        op.drop_table("doctor_assessments")
    if _table_exists(bind, "doctor_review_requests"):
        op.drop_table("doctor_review_requests")

    with op.batch_alter_table("cases") as batch_op:
        if _index_exists(bind, "cases", "ix_cases_signed_off_by_id"):
            batch_op.drop_index("ix_cases_signed_off_by_id")
        if _column_exists(bind, "cases", "signed_off_at"):
            batch_op.drop_column("signed_off_at")
        if _column_exists(bind, "cases", "signed_off_by_id"):
            batch_op.drop_column("signed_off_by_id")
        if _column_exists(bind, "cases", "doctor_observations"):
            batch_op.drop_column("doctor_observations")
        if _column_exists(bind, "cases", "doctor_findings"):
            batch_op.drop_column("doctor_findings")