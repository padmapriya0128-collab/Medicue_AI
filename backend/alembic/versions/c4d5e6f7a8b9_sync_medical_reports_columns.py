"""sync missing medical_reports columns from baseline schema

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-12-26 20:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4d5e6f7a8b9"
down_revision: Union[str, Sequence[str], None] = "b3c4d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_names(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {col["name"] for col in inspector.get_columns(table)}


def _index_names(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table)}


def _fk_names(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {fk["name"] for fk in inspector.get_foreign_keys(table) if fk.get("name")}


def upgrade() -> None:
    """Add missing nullable MedicalReport columns safely without altering existing rows."""
    existing_cols = _column_names("medical_reports")
    if not existing_cols:
        return

    existing_indexes = _index_names("medical_reports")
    existing_fks = _fk_names("medical_reports")

    with op.batch_alter_table("medical_reports", schema=None) as batch_op:
        if "medical_record_id" not in existing_cols:
            batch_op.add_column(
                sa.Column("medical_record_id", sa.UUID(as_uuid=True), nullable=True)
            )
        if "scan_id" not in existing_cols:
            batch_op.add_column(sa.Column("scan_id", sa.String(255), nullable=True))
        if "key_findings" not in existing_cols:
            batch_op.add_column(sa.Column("key_findings", sa.JSON(), nullable=True))
        if "doctor_notes" not in existing_cols:
            batch_op.add_column(sa.Column("doctor_notes", sa.Text(), nullable=True))
        if "verified_by_id" not in existing_cols:
            batch_op.add_column(
                sa.Column("verified_by_id", sa.UUID(as_uuid=True), nullable=True)
            )

        if "ix_medical_reports_medical_record_id" not in existing_indexes:
            batch_op.create_index(
                "ix_medical_reports_medical_record_id",
                ["medical_record_id"],
                unique=False,
            )
        if "ix_medical_reports_verified_by_id" not in existing_indexes:
            batch_op.create_index(
                "ix_medical_reports_verified_by_id",
                ["verified_by_id"],
                unique=False,
            )

        if "fk_medical_reports_medical_record_id_medical_records" not in existing_fks:
            batch_op.create_foreign_key(
                "fk_medical_reports_medical_record_id_medical_records",
                "medical_records",
                ["medical_record_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "fk_medical_reports_verified_by_id_users" not in existing_fks:
            batch_op.create_foreign_key(
                "fk_medical_reports_verified_by_id_users",
                "users",
                ["verified_by_id"],
                ["id"],
                ondelete="SET NULL",
            )


def downgrade() -> None:
    """Remove only the columns added by this migration if present."""
    existing_cols = _column_names("medical_reports")
    if not existing_cols:
        return

    existing_indexes = _index_names("medical_reports")
    existing_fks = _fk_names("medical_reports")

    with op.batch_alter_table("medical_reports", schema=None) as batch_op:
        if "fk_medical_reports_verified_by_id_users" in existing_fks:
            batch_op.drop_constraint(
                "fk_medical_reports_verified_by_id_users", type_="foreignkey"
            )
        if "fk_medical_reports_medical_record_id_medical_records" in existing_fks:
            batch_op.drop_constraint(
                "fk_medical_reports_medical_record_id_medical_records",
                type_="foreignkey",
            )
        if "ix_medical_reports_verified_by_id" in existing_indexes:
            batch_op.drop_index("ix_medical_reports_verified_by_id")
        if "ix_medical_reports_medical_record_id" in existing_indexes:
            batch_op.drop_index("ix_medical_reports_medical_record_id")
        for col in (
            "verified_by_id",
            "doctor_notes",
            "key_findings",
            "scan_id",
            "medical_record_id",
        ):
            if col in existing_cols:
                batch_op.drop_column(col)
