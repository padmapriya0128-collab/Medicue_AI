"""initial baseline schema before identification columns

Revision ID: 000000000000
Revises:
Create Date: 2026-12-19 00:00:00.000000+00:00

Creates only missing base tables so existing populated databases remain
unchanged while empty databases can execute the full Alembic migration chain
via `python -m alembic upgrade head`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "000000000000"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if not _has_table("users"):
        op.create_table(
            "users",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("email", sa.String(255), nullable=False, unique=True),
            sa.Column("password_hash", sa.Text(), nullable=False),
            sa.Column("role", sa.String(20), nullable=False),
            sa.Column("full_name", sa.String(255), nullable=False),
            sa.Column("phone", sa.String(50), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_users_email", "users", ["email"])

    if not _has_table("patient_profiles"):
        op.create_table(
            "patient_profiles",
            sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("date_of_birth", sa.String(20), nullable=True),
            sa.Column("gender", sa.String(20), nullable=True),
            sa.Column("address", sa.Text(), nullable=True),
            sa.Column("emergency_contact_name", sa.String(255), nullable=True),
            sa.Column("emergency_contact_phone", sa.String(50), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )

    if not _has_table("doctor_profiles"):
        op.create_table(
            "doctor_profiles",
            sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("specialty", sa.String(100), nullable=False),
            sa.Column("registration_number", sa.String(100), nullable=False, unique=True),
            sa.Column("qualifications", sa.Text(), nullable=True),
            sa.Column("experience_years", sa.String(10), nullable=True),
            sa.Column("clinic_or_hospital", sa.String(255), nullable=True),
            sa.Column("location", sa.String(255), nullable=True),
            sa.Column("languages", sa.Text(), nullable=True),
            sa.Column("consultation_fee_label", sa.String(100), nullable=True),
            sa.Column("bio", sa.Text(), nullable=True),
            sa.Column("next_available_label", sa.String(100), nullable=True),
            sa.Column("booking_url", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )

    if not _has_table("sessions"):
        op.create_table(
            "sessions",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(255), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
        op.create_index("ix_sessions_token_hash", "sessions", ["token_hash"])

    if not _has_table("appointments"):
        op.create_table(
            "appointments",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("doctor_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("appointment_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column("time_slot", sa.String(50), nullable=False),
            sa.Column("consultation_type", sa.String(20), nullable=False),
            sa.Column("reason_for_visit", sa.Text(), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_appointments_patient_id", "appointments", ["patient_id"])
        op.create_index("ix_appointments_doctor_id", "appointments", ["doctor_id"])

    if not _has_table("cases"):
        op.create_table(
            "cases",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("doctor_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("scan_title", sa.String(255), nullable=False),
            sa.Column("scan_category", sa.String(50), nullable=False),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending_review"),
            sa.Column("priority", sa.String(20), nullable=False, server_default="normal"),
            sa.Column("scan_id", sa.String(100), nullable=True),
            sa.Column("image_url", sa.String(500), nullable=True),
            sa.Column("heatmap_url", sa.String(500), nullable=True),
            sa.Column("patient_note", sa.Text(), nullable=True),
            sa.Column("doctor_notes", sa.Text(), nullable=True),
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("digital_signature_id", sa.String(100), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_cases_patient_id", "cases", ["patient_id"])
        op.create_index("ix_cases_doctor_id", "cases", ["doctor_id"])

    if not _has_table("medical_records"):
        op.create_table(
            "medical_records",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("doctor_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("record_type", sa.String(50), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_medical_records_patient_id", "medical_records", ["patient_id"])
        op.create_index("ix_medical_records_doctor_id", "medical_records", ["doctor_id"])
        op.create_index("ix_medical_records_record_type", "medical_records", ["record_type"])

    if not _has_table("medical_reports"):
        op.create_table(
            "medical_reports",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("doctor_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("case_id", sa.UUID(as_uuid=True), sa.ForeignKey("cases.id", ondelete="SET NULL"), nullable=True, unique=True),
            sa.Column("source_type", sa.String(30), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("findings", sa.Text(), nullable=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending_review"),
            sa.Column("file_reference", sa.String(500), nullable=True),
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_medical_reports_patient_id", "medical_reports", ["patient_id"])
        op.create_index("ix_medical_reports_doctor_id", "medical_reports", ["doctor_id"])
        op.create_index("ix_medical_reports_source_type", "medical_reports", ["source_type"])

    if not _has_table("scans"):
        op.create_table(
            "scans",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("scan_category", sa.String(50), nullable=False),
            sa.Column("original_filename", sa.String(255), nullable=False),
            sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
            sa.Column("processed_storage_key", sa.String(500), nullable=True),
            sa.Column("file_format", sa.String(20), nullable=False),
            sa.Column("mime_type", sa.String(100), nullable=False),
            sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
            sa.Column("width", sa.Integer(), nullable=True),
            sa.Column("height", sa.Integer(), nullable=True),
            sa.Column("processing_status", sa.String(30), nullable=False, server_default="uploaded"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_scans_patient_id", "scans", ["patient_id"])

    if not _has_table("ai_analyses"):
        op.create_table(
            "ai_analyses",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("scan_id", sa.UUID(as_uuid=True), sa.ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("model_identifier", sa.String(255), nullable=True),
            sa.Column("model_version", sa.String(100), nullable=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("predicted_class", sa.String(100), nullable=True),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("confidence_values", sa.JSON(), nullable=True),
            sa.Column("findings", sa.Text(), nullable=True),
            sa.Column("heatmap_storage_key", sa.String(500), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_ai_analyses_scan_id", "ai_analyses", ["scan_id"])
        op.create_index("ix_ai_analyses_patient_id", "ai_analyses", ["patient_id"])

    if not _has_table("knowledge_documents"):
        op.create_table(
            "knowledge_documents",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("source", sa.String(255), nullable=False),
            sa.Column("document_type", sa.String(50), nullable=False, server_default="guideline"),
            sa.Column("audience", sa.String(20), nullable=False, server_default="both"),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("content_hash", sa.String(64), nullable=False, unique=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )

    if not _has_table("knowledge_chunks"):
        op.create_table(
            "knowledge_chunks",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("document_id", sa.UUID(as_uuid=True), sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False),
            sa.Column("chunk_index", sa.Integer(), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("token_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("document_id", "chunk_index", name="uq_knowledge_chunk_document_index"),
        )
        op.create_index("ix_knowledge_chunks_document_id", "knowledge_chunks", ["document_id"])

    if not _has_table("assistant_conversations"):
        op.create_table(
            "assistant_conversations",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(20), nullable=False),
            sa.Column("title", sa.String(255), nullable=False, server_default="New conversation"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_assistant_conversations_user_id", "assistant_conversations", ["user_id"])

    if not _has_table("chat_messages"):
        op.create_table(
            "chat_messages",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("conversation_id", sa.UUID(as_uuid=True), sa.ForeignKey("assistant_conversations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(20), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="completed"),
            sa.Column("content", sa.Text(), nullable=True),
            sa.Column("citations", sa.JSON(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"])

    if not _has_table("medical_documents"):
        op.create_table(
            "medical_documents",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("uploaded_by_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("original_filename", sa.String(255), nullable=False),
            sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
            sa.Column("file_format", sa.String(20), nullable=False),
            sa.Column("mime_type", sa.String(100), nullable=False),
            sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
            sa.Column("width", sa.Integer(), nullable=True),
            sa.Column("height", sa.Integer(), nullable=True),
            sa.Column("page_count", sa.Integer(), nullable=True),
            sa.Column("processing_status", sa.String(30), nullable=False, server_default="uploaded"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_medical_documents_patient_id", "medical_documents", ["patient_id"])
        op.create_index("ix_medical_documents_uploaded_by_id", "medical_documents", ["uploaded_by_id"])

    if not _has_table("ocr_results"):
        op.create_table(
            "ocr_results",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("document_id", sa.UUID(as_uuid=True), sa.ForeignKey("medical_documents.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("extracted_text", sa.Text(), nullable=True),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("language", sa.String(30), nullable=True),
            sa.Column("engine", sa.String(50), nullable=True),
            sa.Column("page_count", sa.Integer(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_ocr_results_document_id", "ocr_results", ["document_id"])
        op.create_index("ix_ocr_results_patient_id", "ocr_results", ["patient_id"])

    if not _has_table("generated_reports"):
        op.create_table(
            "generated_reports",
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("patient_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("report_type", sa.String(50), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("source_record_type", sa.String(50), nullable=True),
            sa.Column("source_record_id", sa.UUID(as_uuid=True), nullable=True),
            sa.Column("document_id", sa.UUID(as_uuid=True), sa.ForeignKey("medical_documents.id", ondelete="SET NULL"), nullable=True),
            sa.Column("analysis_id", sa.UUID(as_uuid=True), sa.ForeignKey("ai_analyses.id", ondelete="SET NULL"), nullable=True),
            sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
            sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
            sa.Column("page_count", sa.Integer(), nullable=True),
            sa.Column("generation_status", sa.String(30), nullable=False, server_default="completed"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_generated_reports_patient_id", "generated_reports", ["patient_id"])
        op.create_index("ix_generated_reports_report_type", "generated_reports", ["report_type"])
        op.create_index("ix_generated_reports_document_id", "generated_reports", ["document_id"])
        op.create_index("ix_generated_reports_analysis_id", "generated_reports", ["analysis_id"])
        op.create_index("ix_generated_reports_source_record_id", "generated_reports", ["source_record_id"])


def downgrade() -> None:
    # Baseline tables are intentionally not dropped on downgrade.
    pass
