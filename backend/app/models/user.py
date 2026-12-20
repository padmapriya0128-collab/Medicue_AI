import uuid
from sqlalchemy import Column, DateTime, String, Boolean, Text, ForeignKey, UUID, JSON, Integer, BigInteger, Float, UniqueConstraint
from sqlalchemy.orm import relationship

from app.models.base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(Text, nullable=False)
    role = Column(String(20), nullable=False)  # "patient" or "doctor"
    full_name = Column(String(255), nullable=False)
    phone = Column(String(50))
    is_active = Column(Boolean, default=True, nullable=False)
    email_verified = Column(Boolean, default=False, nullable=False)

    patient_profile = relationship(
        "PatientProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    doctor_profile = relationship(
        "DoctorProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    appointments = relationship("Appointment", back_populates="patient", foreign_keys="Appointment.patient_id", cascade="all, delete-orphan")
    cases = relationship("Case", back_populates="patient", foreign_keys="Case.patient_id", cascade="all, delete-orphan")
    medical_records = relationship("MedicalRecord", back_populates="patient", foreign_keys="MedicalRecord.patient_id", cascade="all, delete-orphan")
    reports = relationship("MedicalReport", back_populates="patient", foreign_keys="MedicalReport.patient_id", cascade="all, delete-orphan")


class PatientProfile(Base, TimestampMixin):
    __tablename__ = "patient_profiles"

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    date_of_birth = Column(DateTime(timezone=True))
    gender = Column(String(20))
    address = Column(Text)

    user = relationship("User", back_populates="patient_profile")


class DoctorProfile(Base, TimestampMixin):
    __tablename__ = "doctor_profiles"

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    specialty = Column(String(100), nullable=False)
    registration_number = Column(String(100), unique=True, nullable=False, index=True)
    qualifications = Column(String(500))
    experience_years = Column(String(500))
    clinic_or_hospital = Column(String(255))
    location = Column(String(255))
    languages = Column(Text)  # comma-separated
    consultation_fee_label = Column(String(100))
    bio = Column(Text)
    next_available_label = Column(String(100))
    booking_url = Column(String(500))

    user = relationship("User", back_populates="doctor_profile")


class Session(Base, TimestampMixin):
    __tablename__ = "sessions"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash = Column(Text, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)

    user = relationship("User", back_populates="sessions")


class Appointment(Base, TimestampMixin):
    __tablename__ = "appointments"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    doctor_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    appointment_date = Column(DateTime(timezone=True), nullable=False)
    time_slot = Column(String(50), nullable=False)
    consultation_type = Column(String(20), nullable=False)  # "in_person" | "teleconsultation"
    reason_for_visit = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="pending")  # "pending" | "confirmed" | "cancelled" | "rescheduled" | "completed"

    patient = relationship("User", foreign_keys=[patient_id])
    doctor = relationship("User", foreign_keys=[doctor_id])


class Case(Base, TimestampMixin):
    __tablename__ = "cases"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    doctor_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    scan_title = Column(String(255), nullable=False)
    scan_category = Column(String(100), nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(30), nullable=False, default="pending_review")  # "pending_review" | "in_review" | "needs_info" | "verified" | "rejected"
    priority = Column(String(20), nullable=True)  # "normal" | "urgent"
    scan_id = Column(String(255), nullable=True)
    image_url = Column(String(500), nullable=True)
    heatmap_url = Column(String(500), nullable=True)
    patient_note = Column(Text, nullable=True)
    ai_findings = Column(Text, nullable=True)  # JSON string
    doctor_notes = Column(Text, nullable=True)
    doctor_findings = Column(Text, nullable=True)
    doctor_observations = Column(Text, nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    signed_off_by_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    signed_off_at = Column(DateTime(timezone=True), nullable=True)
    digital_signature_id = Column(String(255), nullable=True)

    patient = relationship("User", foreign_keys=[patient_id])
    doctor = relationship("User", foreign_keys=[doctor_id])
    signed_off_by = relationship("User", foreign_keys=[signed_off_by_id])


class DoctorReviewRequest(Base, TimestampMixin):
    __tablename__ = "doctor_review_requests"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    analysis_id = Column(
        UUID(as_uuid=True),
        ForeignKey("ai_analyses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status = Column(
        String(30),
        nullable=False,
        default="pending",  # pending | in_review | completed | rejected | cancelled
        index=True,
    )
    patient_note = Column(Text, nullable=True)
    doctor_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assigned_at = Column(DateTime(timezone=True), nullable=True)
    reviewed_by_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    findings = Column(Text, nullable=True)
    observations = Column(Text, nullable=True)

    patient = relationship("User", foreign_keys=[patient_id])
    scan = relationship("Scan")
    analysis = relationship("AIAnalysis")
    doctor = relationship("User", foreign_keys=[doctor_id])
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_id])


class DoctorAssessment(Base, TimestampMixin):
    __tablename__ = "doctor_assessments"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    doctor_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    findings = Column(Text, nullable=False)
    observations = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)

    doctor = relationship("User", foreign_keys=[doctor_id])
    patient = relationship("User", foreign_keys=[patient_id])
    scan = relationship("Scan")

    __table_args__ = (
        UniqueConstraint(
            "doctor_id",
            "scan_id",
            name="uq_doctor_assessment_doctor_scan",
        ),
    )


class CommunityProgram(Base, TimestampMixin):
    __tablename__ = "community_programs"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    title = Column(String(255), nullable=False)
    program_type = Column(String(50), nullable=False, index=True)  # medical_camp | health_workshop | healthcare_event
    organizer = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    location = Column(String(255), nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False, index=True)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    registration_url = Column(String(500), nullable=True)
    seats_total = Column(Integer, nullable=True)
    seats_available = Column(Integer, nullable=True)
    status = Column(String(30), nullable=False, default="active", index=True)  # active | cancelled | inactive | completed
    topics = Column(JSON, nullable=True)  # list of strings
    created_by_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_by = relationship("User", foreign_keys=[created_by_id])

    __table_args__ = (
        UniqueConstraint("title", "starts_at", name="uq_community_program_title_starts_at"),
    )


class CommunityRegistration(Base, TimestampMixin):
    __tablename__ = "community_registrations"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    program_id = Column(
        UUID(as_uuid=True),
        ForeignKey("community_programs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attendee_name = Column(String(255), nullable=False)
    attendee_phone = Column(String(50), nullable=False)
    attendee_email = Column(String(255), nullable=False)
    notes = Column(Text, nullable=True)

    program = relationship("CommunityProgram")
    patient = relationship("User", foreign_keys=[patient_id])

    __table_args__ = (
        UniqueConstraint(
            "program_id",
            "patient_id",
            name="uq_community_registration_program_patient",
        ),
    )


class MedicalRecord(Base, TimestampMixin):
    __tablename__ = "medical_records"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    doctor_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    record_type = Column(String(50), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    recorded_at = Column(DateTime(timezone=True), nullable=False, index=True)

    patient = relationship("User", foreign_keys=[patient_id])
    doctor = relationship("User", foreign_keys=[doctor_id])
    reports = relationship(
        "MedicalReport",
        back_populates="medical_record",
        cascade="all, delete-orphan",
    )


class MedicalReport(Base, TimestampMixin):
    __tablename__ = "medical_reports"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    medical_record_id = Column(
        UUID(as_uuid=True),
        ForeignKey("medical_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    case_id = Column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    scan_id = Column(String(255), nullable=True)
    title = Column(String(255), nullable=False)
    source_type = Column(String(30), nullable=False, index=True)
    status = Column(String(30), nullable=False, default="preliminary")
    summary = Column(Text, nullable=True)
    key_findings = Column(JSON, nullable=True)
    doctor_notes = Column(Text, nullable=True)
    verified_by_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    verified_at = Column(DateTime(timezone=True), nullable=True)

    patient = relationship("User", foreign_keys=[patient_id])
    medical_record = relationship("MedicalRecord", back_populates="reports")
    case = relationship("Case", foreign_keys=[case_id])
    verified_by = relationship("User", foreign_keys=[verified_by_id])


class Scan(Base, TimestampMixin):
    __tablename__ = "scans"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    uploaded_by_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title = Column(String(255), nullable=False)
    scan_category = Column(String(100), nullable=True)
    original_filename = Column(String(255), nullable=False)
    storage_key = Column(String(500), nullable=False, unique=True, index=True)
    processed_storage_key = Column(String(500), nullable=True)
    file_format = Column(String(20), nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size_bytes = Column(BigInteger, nullable=False)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    processing_status = Column(String(30), nullable=False, default="processed")

    patient = relationship("User", foreign_keys=[patient_id])
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])


class AIAnalysis(Base, TimestampMixin):
    __tablename__ = "ai_analyses"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_identifier = Column(String(255), nullable=True)
    model_version = Column(String(100), nullable=True)
    status = Column(String(30), nullable=False, default="pending")
    predicted_class = Column(String(100), nullable=True)
    confidence = Column(Float, nullable=True)
    confidence_values = Column(JSON, nullable=True)
    findings = Column(Text, nullable=True)
    heatmap_storage_key = Column(String(500), nullable=True)
    error_message = Column(Text, nullable=True)
    identified_region = Column(String(100), nullable=True)
    identification_source = Column(String(50), nullable=True)
    identification_status = Column(String(50), nullable=True)
    identification_message = Column(Text, nullable=True)

    scan = relationship("Scan")
    patient = relationship("User", foreign_keys=[patient_id])


class KnowledgeDocument(Base, TimestampMixin):
    __tablename__ = "knowledge_documents"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    title = Column(String(255), nullable=False)
    source = Column(String(500), nullable=False)
    category = Column(String(100), nullable=False)
    content = Column(Text, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    content_hash = Column(String(64), nullable=False, unique=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    deactivated_at = Column(DateTime(timezone=True), nullable=True)
    chunk_count = Column(Integer, nullable=False, default=0)

    chunks = relationship(
        "KnowledgeChunk",
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="KnowledgeChunk.chunk_index",
    )


class KnowledgeChunk(Base, TimestampMixin):
    __tablename__ = "knowledge_chunks"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    char_start = Column(Integer, nullable=False)
    char_end = Column(Integer, nullable=False)
    token_count = Column(Integer, nullable=False, default=0)
    chunk_metadata = Column(JSON, nullable=True)

    document = relationship("KnowledgeDocument", back_populates="chunks")

    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_knowledge_chunk_position"),
    )


class AssistantConversation(Base, TimestampMixin):
    __tablename__ = "assistant_conversations"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = Column(String(255), nullable=False, default="New conversation")

    messages = relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base, TimestampMixin):
    __tablename__ = "chat_messages"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("assistant_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(20), nullable=False)  # "user" | "assistant"
    status = Column(String(30), nullable=False, default="completed")
    content = Column(Text, nullable=True)
    citations = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)

    conversation = relationship("AssistantConversation", back_populates="messages")


class MedicalDocument(Base, TimestampMixin):
    __tablename__ = "medical_documents"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = Column(String(255), nullable=False)
    document_type = Column(String(50), nullable=False, index=True)
    category = Column(String(100), nullable=True)
    original_filename = Column(String(255), nullable=False)
    storage_key = Column(String(500), nullable=False, unique=True, index=True)
    file_format = Column(String(20), nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size_bytes = Column(BigInteger, nullable=False)
    page_count = Column(Integer, nullable=True)
    processing_status = Column(String(30), nullable=False, default="pending")

    patient = relationship("User", foreign_keys=[patient_id])
    ocr_results = relationship(
        "OcrResult",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    generated_reports = relationship(
        "GeneratedReport",
        back_populates="source_document",
        cascade="all, delete-orphan",
    )


class OcrResult(Base, TimestampMixin):
    __tablename__ = "ocr_results"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("medical_documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status = Column(String(30), nullable=False, default="pending")  # pending, completed, failed, ocr_unavailable
    engine = Column(String(100), nullable=True)
    engine_version = Column(String(100), nullable=True)
    extracted_text = Column(Text, nullable=True)
    page_count = Column(Integer, nullable=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    retry_count = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)

    patient = relationship("User", foreign_keys=[patient_id])
    document = relationship("MedicalDocument", back_populates="ocr_results")


class GeneratedReport(Base, TimestampMixin):
    __tablename__ = "generated_reports"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    report_type = Column(String(50), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    source_record_type = Column(String(50), nullable=True)
    source_record_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("medical_documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    analysis_id = Column(
        UUID(as_uuid=True),
        ForeignKey("ai_analyses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    storage_key = Column(String(500), nullable=False, unique=True, index=True)
    file_size_bytes = Column(BigInteger, nullable=False)
    page_count = Column(Integer, nullable=True)
    generation_status = Column(String(30), nullable=False, default="completed")
    error_message = Column(Text, nullable=True)

    patient = relationship("User", foreign_keys=[patient_id])
    source_document = relationship("MedicalDocument", back_populates="generated_reports")