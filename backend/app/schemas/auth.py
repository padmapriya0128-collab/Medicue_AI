from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from typing import Optional
from datetime import datetime
from uuid import UUID
import re


# ---- Patient Login ----

class PatientLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def password_must_contain_letter_and_number(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v):
            raise ValueError("Password must include at least one letter and one number.")
        if not re.search(r"\d", v):
            raise ValueError("Password must include at least one letter and one number.")
        return v


class PatientLoginResponse(BaseModel):
    status: str
    message: str


# ---- Patient Registration ----

class PatientRegisterRequest(BaseModel):
    fullName: str = Field(min_length=2, max_length=100)
    email: EmailStr
    phone: str
    password: str = Field(min_length=8)
    confirmPassword: str

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        pattern = r"^\+?[0-9\s-]{10,15}$"
        if not re.match(pattern, v):
            raise ValueError("Please enter a valid 10 to 15 digit phone number.")
        return v

    @field_validator("password")
    @classmethod
    def password_must_contain_letter_and_number(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v):
            raise ValueError("Password must include at least one letter and one number.")
        if not re.search(r"\d", v):
            raise ValueError("Password must include at least one letter and one number.")
        return v

    @field_validator("confirmPassword")
    @classmethod
    def passwords_must_match(cls, v: str, info) -> str:
        if "password" in info.data and v != info.data["password"]:
            raise ValueError("Passwords do not match.")
        return v


class PatientRegisterResponse(BaseModel):
    status: str
    message: str


# ---- Patient Forgot Password ----

class PatientForgotPasswordRequest(BaseModel):
    email: EmailStr


class PatientForgotPasswordResponse(BaseModel):
    status: str
    message: str


# ---- Error ----

class ErrorResponse(BaseModel):
    detail: str


# ---- Doctor Login ----

class DoctorLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def password_must_contain_letter_and_number(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v):
            raise ValueError("Password must include at least one letter and one number.")
        if not re.search(r"\d", v):
            raise ValueError("Password must include at least one letter and one number.")
        return v


class DoctorLoginResponse(BaseModel):
    status: str
    message: str


# ---- Doctor Registration ----

class DoctorRegisterRequest(BaseModel):
    fullName: str = Field(min_length=2, max_length=100)
    email: EmailStr
    specialty: str = Field(min_length=1, max_length=100)
    registrationNumber: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def password_must_contain_letter_and_number(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v):
            raise ValueError("Password must include at least one letter and one number.")
        if not re.search(r"\d", v):
            raise ValueError("Password must include at least one letter and one number.")
        return v


class DoctorRegisterResponse(BaseModel):
    status: str
    message: str


# ---- Doctor Forgot Password ----

class DoctorForgotPasswordRequest(BaseModel):
    email: EmailStr


class DoctorForgotPasswordResponse(BaseModel):
    status: str
    message: str


# ---- Patient Profile ----

class PatientProfileRequest(BaseModel):
    fullName: str = Field(min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field(pattern=r"^\+?[0-9\s-]{10,15}$")

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        pattern = r"^\+?[0-9\s-]{10,15}$"
        if not re.match(pattern, v):
            raise ValueError("Please enter a valid 10 to 15 digit phone number.")
        return v


class PatientProfileResponse(BaseModel):
    id: str
    fullName: str
    email: str
    phone: str
    role: str = "patient"
    dateOfBirth: Optional[str] = None
    gender: Optional[str] = None
    address: Optional[str] = None


# ---- Doctor Profile ----

class DoctorProfileRequest(BaseModel):
    fullName: str = Field(min_length=2, max_length=100)
    specialty: str = Field(min_length=1, max_length=100)
    qualifications: str = Field(min_length=2, max_length=500)
    experienceYears: int = Field(ge=0, le=70)
    clinicOrHospital: str = Field(min_length=2, max_length=255)
    location: str = Field(min_length=2, max_length=255)
    phone: str = Field(pattern=r"^\+?[0-9\s-]{10,15}$")
    bio: Optional[str] = Field(max_length=600, default=None)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        pattern = r"^\+?[0-9\s-]{10,15}$"
        if not re.match(pattern, v):
            raise ValueError("Please enter a valid 10 to 15 digit phone number.")
        return v


class DoctorProfileResponse(BaseModel):
    id: str
    fullName: str
    email: str
    phone: str
    specialty: str
    qualifications: str
    experienceYears: int
    clinicOrHospital: str
    location: str
    registrationNumber: Optional[str] = None
    bio: Optional[str] = None


# ---- Patient Dashboard ----

class PatientDashboardResponse(BaseModel):
    profile: PatientProfileResponse
    scans: list = []
    reports: list = []
    appointments: list = []


# ---- Doctor Dashboard ----

class DoctorDashboardResponse(BaseModel):
    profile: DoctorProfileResponse
    cases: list = []
    appointments: list = []


# ---- Appointment Booking ----

class AppointmentBookingRequest(BaseModel):
    doctorId: str
    appointmentDate: str
    timeSlot: str
    consultationType: str  # "in_person" | "teleconsultation"
    reasonForVisit: Optional[str] = Field(max_length=400, default=None)
    attachedScanId: Optional[str] = None

    @field_validator("consultationType")
    @classmethod
    def validate_consultation_type(cls, v: str) -> str:
        if v not in ("in_person", "teleconsultation"):
            raise ValueError('Consultation type must be "in_person" or "teleconsultation".')
        return v


class AppointmentBookingResponse(BaseModel):
    status: str  # "pending" | "confirmed"
    message: str


# ---- Appointment (Patient) ----

class PatientAppointmentResponse(BaseModel):
    id: str
    doctorId: str
    doctorName: str
    specialty: str
    date: str
    timeSlot: str
    consultationType: str
    status: str  # "pending" | "confirmed" | "cancelled"
    locationOrLink: Optional[str] = None
    reasonForVisit: Optional[str] = None
    attachedScanId: Optional[str] = None
    attachedScanTitle: Optional[str] = None


# ---- Appointment (Doctor) ----

class DoctorAppointmentItemResponse(BaseModel):
    id: str
    patientName: str
    patientId: str
    date: str
    timeSlot: str
    consultationType: str
    status: str  # "pending" | "confirmed" | "rescheduled" | "cancelled"
    reasonForVisit: Optional[str] = None
    attachedScanId: Optional[str] = None
    attachedScanTitle: Optional[str] = None
    attachedScanCategory: Optional[str] = None
    attachedScanUploadedAt: Optional[str] = None
    attachedScanImageUrl: Optional[str] = None
    attachedScanImageAvailable: Optional[bool] = None
    attachedScanAiStatus: Optional[str] = None
    attachedScanTopFinding: Optional[str] = None
    attachedScanAiConfidence: Optional[float] = None


class DoctorAppointmentActionRequest(BaseModel):
    action: str  # "accept" | "reject" | "reschedule"
    newDate: Optional[str] = None
    newTimeSlot: Optional[str] = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        if v not in ("accept", "reject", "reschedule"):
            raise ValueError('Action must be "accept", "reject", or "reschedule".')
        return v


# ---- Case Management ----

AI_DISCLAIMER = (
    "AI-generated preliminary output for assistive review only. It is not a diagnosis "
    "and is not a substitute for a qualified clinician."
)


class DoctorCaseSummaryResponse(BaseModel):
    id: str
    patientName: str
    patientId: str
    scanTitle: str
    scanCategory: str
    submittedAt: str
    status: str  # "pending_review" | "in_review" | "needs_info" | "verified" | "rejected"
    priority: Optional[str] = None  # "normal" | "urgent"


class DoctorCaseDetailResponse(DoctorCaseSummaryResponse):
    scanId: str
    imageUrl: Optional[str] = None
    heatmapUrl: Optional[str] = None
    imageQuality: Optional[str] = None
    viewType: Optional[str] = None
    exposure: Optional[str] = None
    resolution: Optional[str] = None
    patientNote: Optional[str] = None
    aiFindings: list = []
    previousScans: list = []
    previousReports: list = []
    doctorNotes: Optional[str] = None
    verifiedAt: Optional[str] = None
    digitalSignatureId: Optional[str] = None
    doctorFindings: Optional[str] = None
    doctorObservations: Optional[str] = None
    signedOffById: Optional[str] = None
    signedOffAt: Optional[str] = None


class CaseStatusUpdateRequest(BaseModel):
    status: str  # "pending_review" | "in_review" | "needs_info" | "verified" | "rejected"
    findings: Optional[str] = Field(default=None, max_length=3000)
    observations: Optional[str] = Field(default=None, max_length=2000)
    doctorNotes: Optional[str] = Field(default=None, max_length=1500)
    signaturePinOrPassphrase: Optional[str] = Field(default=None, max_length=100)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        valid = ("pending_review", "in_review", "needs_info", "verified", "rejected")
        if v not in valid:
            raise ValueError(f'Status must be one of: {", ".join(valid)}.')
        return v

    @field_validator("findings", "observations", "doctorNotes", "signaturePinOrPassphrase")
    @classmethod
    def strip_optional_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        return v or None


class DoctorReviewRequestCreateRequest(BaseModel):
    scanId: UUID
    patientNote: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("patientNote")
    @classmethod
    def strip_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        return v or None


class DoctorReviewRequestResponse(BaseModel):
    id: str
    scanId: str
    analysisId: Optional[str] = None
    patientId: str
    status: str
    patientNote: Optional[str] = None
    doctorId: Optional[str] = None
    assignedAt: Optional[str] = None
    reviewedById: Optional[str] = None
    reviewedAt: Optional[str] = None
    findings: Optional[str] = None
    observations: Optional[str] = None
    createdAt: str
    updatedAt: str


class DoctorReviewRequestAcceptRequest(BaseModel):
    pass


class DoctorReviewRequestCompleteRequest(BaseModel):
    findings: str = Field(min_length=10, max_length=3000)
    observations: str = Field(min_length=5, max_length=2000)
    signaturePinOrPassphrase: Optional[str] = Field(default=None, max_length=100)

    @field_validator("findings", "observations", "signaturePinOrPassphrase")
    @classmethod
    def strip_required_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Field must not be blank.")
        return v


class SimplifyReportRequest(BaseModel):
    reportId: Optional[UUID] = None
    reportText: Optional[str] = Field(default=None, min_length=1, max_length=20000)

    @model_validator(mode="after")
    def validate_source(self) -> "SimplifyReportRequest":
        if not self.reportId and not (self.reportText and self.reportText.strip()):
            raise ValueError("Provide reportId or reportText to simplify.")
        return self


class SimplifiedTerm(BaseModel):
    term: str
    simpleMeaning: str
    context: Optional[str] = None


class SimplificationScanSummary(BaseModel):
    scanLabel: str
    scanId: str
    scanTitle: Optional[str] = None
    analysisId: str
    analyzedAt: Optional[str] = None
    modelIdentifier: Optional[str] = None
    modelVersion: Optional[str] = None
    gradCamAvailable: bool = False
    status: str
    highestLabel: Optional[str] = None
    highestScore: Optional[float] = None
    observation: str
    scores: dict[str, Optional[float]] = Field(default_factory=dict)


class SimplificationResult(BaseModel):
    reportId: Optional[str] = None
    reportTitle: Optional[str] = None
    reportDate: Optional[str] = None
    reportSource: Optional[str] = None  # "medical_report" | "generated_report" | "manual_text"
    simplifiedOverview: str
    termBreakdowns: list[SimplifiedTerm] = Field(default_factory=list)
    findingsExplanation: Optional[str] = None
    importantObservations: list[str] = Field(default_factory=list)
    scanSummaries: list[SimplificationScanSummary] = Field(default_factory=list)
    doctorQuestions: list[str] = Field(default_factory=list)
    disclaimer: str = AI_DISCLAIMER


class ScanComparisonScan(BaseModel):
    id: str
    title: str
    scanCategory: Optional[str] = None
    uploadedAt: str
    examinationDate: Optional[str] = None
    dateSource: str = "upload_date"
    dateLabel: str = "Upload date"
    status: str
    imageUrl: Optional[str] = None
    resolution: Optional[str] = None
    viewType: Optional[str] = None
    exposure: Optional[str] = None
    analysisId: Optional[str] = None
    analysisStatus: Optional[str] = None
    modelIdentifier: Optional[str] = None
    modelVersion: Optional[str] = None
    predictedClass: Optional[str] = None
    confidence: Optional[float] = None
    findings: Optional[str] = None


class PathologyComparisonResponse(BaseModel):
    label: str
    baselineScore: Optional[float] = None
    followupScore: Optional[float] = None
    scoreDifference: Optional[float] = None
    baselineDetected: Optional[bool] = None
    followupDetected: Optional[bool] = None
    direction: str  # "increased" | "decreased" | "unchanged" | "unavailable"
    meaningfulChange: bool = False
    category: str
    explanation: str


class ImageComparisonStatusResponse(BaseModel):
    performed: bool = False
    method: str = "side_by_side_visual_only"
    reason: str


class ScanComparisonResponse(BaseModel):
    previousScan: ScanComparisonScan
    currentScan: ScanComparisonScan
    comparisonSummary: str
    timeSpanLabel: Optional[str] = None
    historicalFindings: list[str] = Field(default_factory=list)
    comparisonStatus: str = "insufficient_analysis"
    statusMessage: str = ""
    detectionThreshold: float = 0.5
    meaningfulChangeThreshold: float = 0.05
    modelIdentifier: Optional[str] = None
    modelVersion: Optional[str] = None
    disclaimer: str = AI_DISCLAIMER
    imageComparison: ImageComparisonStatusResponse
    allPathologies: list[PathologyComparisonResponse] = Field(default_factory=list)
    improvedFindings: list[PathologyComparisonResponse] = Field(default_factory=list)
    newFindings: list[PathologyComparisonResponse] = Field(default_factory=list)
    persistentFindings: list[PathologyComparisonResponse] = Field(default_factory=list)
    worsenedFindings: list[PathologyComparisonResponse] = Field(default_factory=list)
    noLongerDetectedFindings: list[PathologyComparisonResponse] = Field(default_factory=list)
    missingPathologies: list[str] = Field(default_factory=list)


class DoctorAssessmentCreateRequest(BaseModel):
    findings: str = Field(min_length=5, max_length=3000)
    observations: Optional[str] = Field(default=None, max_length=2000)
    notes: Optional[str] = Field(default=None, max_length=1500)

    @field_validator("findings", "observations", "notes")
    @classmethod
    def strip_assessment_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Field must not be blank.")
        return v


class DoctorAssessmentResponse(BaseModel):
    id: str
    doctorId: str
    patientId: str
    scanId: str
    findings: str
    observations: Optional[str] = None
    notes: Optional[str] = None
    createdAt: str
    updatedAt: str


# ---- Doctor Schedule ----

class DoctorScheduleCreateRequest(BaseModel):
    dayOfWeek: int = Field(ge=0, le=6, description="0=Monday, 6=Sunday")
    startTime: str = Field(pattern=r"^([01]\d|2[0-3]):([0-5]\d)$", description="HH:MM format")
    endTime: str = Field(pattern=r"^([01]\d|2[0-3]):([0-5]\d)$", description="HH:MM format")
    slotDurationMinutes: int = Field(default=30, ge=15, le=480)
    breakStartTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    breakEndTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    allowInPerson: bool = True
    allowTeleconsultation: bool = True
    isActive: bool = True

    @field_validator("endTime")
    @classmethod
    def end_after_start(cls, v: str, info) -> str:
        if "startTime" in info.data and v <= info.data["startTime"]:
            raise ValueError("endTime must be after startTime")
        return v

    @field_validator("breakEndTime")
    @classmethod
    def validate_break_range(cls, v: Optional[str], info) -> Optional[str]:
        b_start = info.data.get("breakStartTime")
        if (b_start is None) != (v is None):
            raise ValueError("Both breakStartTime and breakEndTime must be provided together.")
        if b_start is not None and v is not None:
            if v <= b_start:
                raise ValueError("breakEndTime must be after breakStartTime.")
            start = info.data.get("startTime")
            end = info.data.get("endTime")
            if start and end and (b_start < start or v > end):
                raise ValueError("Break period must fall within working hours.")
        return v

    @field_validator("allowTeleconsultation")
    @classmethod
    def at_least_one_mode(cls, v: bool, info) -> bool:
        if not v and not info.data.get("allowInPerson", True):
            raise ValueError("At least one consultation type (in-person or teleconsultation) must be enabled.")
        return v


class DoctorScheduleBulkCreateRequest(BaseModel):
    daysOfWeek: list[int] = Field(min_length=1, max_length=7)
    startTime: str = Field(pattern=r"^([01]\d|2[0-3]):([0-5]\d)$", description="HH:MM format")
    endTime: str = Field(pattern=r"^([01]\d|2[0-3]):([0-5]\d)$", description="HH:MM format")
    slotDurationMinutes: int = Field(default=30, ge=15, le=480)
    breakStartTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    breakEndTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    allowInPerson: bool = True
    allowTeleconsultation: bool = True
    isActive: bool = True
    conflictMode: str = Field(default="error", pattern=r"^(error|add|replace)$")

    @field_validator("daysOfWeek")
    @classmethod
    def validate_days(cls, v: list[int]) -> list[int]:
        if not v:
            raise ValueError("Select at least one weekday.")
        unique_days = sorted(set(v))
        for d in unique_days:
            if d < 0 or d > 6:
                raise ValueError("Each dayOfWeek must be between 0 (Monday) and 6 (Sunday).")
        return unique_days

    @field_validator("endTime")
    @classmethod
    def bulk_end_after_start(cls, v: str, info) -> str:
        if "startTime" in info.data and v <= info.data["startTime"]:
            raise ValueError("endTime must be after startTime")
        return v

    @field_validator("breakEndTime")
    @classmethod
    def bulk_validate_break_range(cls, v: Optional[str], info) -> Optional[str]:
        b_start = info.data.get("breakStartTime")
        if (b_start is None) != (v is None):
            raise ValueError("Both breakStartTime and breakEndTime must be provided together.")
        if b_start is not None and v is not None:
            if v <= b_start:
                raise ValueError("breakEndTime must be after breakStartTime.")
            start = info.data.get("startTime")
            end = info.data.get("endTime")
            if start and end and (b_start < start or v > end):
                raise ValueError("Break period must fall within working hours.")
        return v


class DoctorScheduleBulkDayResult(BaseModel):
    dayOfWeek: int
    status: str  # "created" | "replaced" | "conflict"
    message: str
    scheduleId: Optional[str] = None


class DoctorScheduleBulkCreateResponse(BaseModel):
    hasConflicts: bool
    results: list[DoctorScheduleBulkDayResult]
    createdCount: int
    replacedCount: int
    conflictCount: int


class DoctorScheduleUpdateRequest(BaseModel):
    dayOfWeek: Optional[int] = Field(default=None, ge=0, le=6)
    startTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    endTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    slotDurationMinutes: Optional[int] = Field(default=None, ge=15, le=480)
    breakStartTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    breakEndTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    allowInPerson: Optional[bool] = None
    allowTeleconsultation: Optional[bool] = None
    isActive: Optional[bool] = None


class DoctorScheduleResponse(BaseModel):
    id: str
    doctorId: str
    dayOfWeek: int
    startTime: str
    endTime: str
    slotDurationMinutes: int
    breakStartTime: Optional[str] = None
    breakEndTime: Optional[str] = None
    allowInPerson: bool = True
    allowTeleconsultation: bool = True
    isActive: bool
    createdAt: str
    updatedAt: str


class DoctorScheduleExceptionCreateRequest(BaseModel):
    exceptionDate: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    exceptionType: str
    startTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    endTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    slotDurationMinutes: Optional[int] = Field(default=None, ge=15, le=480)
    breakStartTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    breakEndTime: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    allowInPerson: bool = True
    allowTeleconsultation: bool = True
    reason: Optional[str] = Field(default=None, max_length=255)

    @field_validator("exceptionType")
    @classmethod
    def validate_exception_type(cls, v: str) -> str:
        allowed = ("unavailable", "leave", "special_availability")
        if v not in allowed:
            raise ValueError(f"exceptionType must be one of: {', '.join(allowed)}.")
        return v


class DoctorScheduleExceptionResponse(BaseModel):
    id: str
    doctorId: str
    exceptionDate: str
    exceptionType: str
    startTime: Optional[str] = None
    endTime: Optional[str] = None
    slotDurationMinutes: Optional[int] = None
    breakStartTime: Optional[str] = None
    breakEndTime: Optional[str] = None
    allowInPerson: bool = True
    allowTeleconsultation: bool = True
    reason: Optional[str] = None
    createdAt: str
    updatedAt: str


class DoctorAvailabilityResponse(BaseModel):
    slots: list[str]
    hasSchedule: bool = True
    timezone: str = "Asia/Kolkata"
    message: Optional[str] = None


# ---- Medical Records ----

MedicalRecordType = str  # "diagnosis" | "prescription" | "lab_result" | "consultation_note"


class MedicalRecordCreateRequest(BaseModel):
    recordType: MedicalRecordType
    title: str = Field(min_length=2, max_length=255)
    description: str = Field(min_length=1, max_length=10000)
    recordedAt: datetime
    doctorId: Optional[UUID] = None

    @field_validator("recordType")
    @classmethod
    def validate_record_type(cls, v: str) -> str:
        valid = ("diagnosis", "prescription", "lab_result", "consultation_note")
        if v not in valid:
            raise ValueError(f'Record type must be one of: {", ".join(valid)}.')
        return v


class MedicalRecordUpdateRequest(BaseModel):
    recordType: Optional[MedicalRecordType] = None
    title: Optional[str] = Field(default=None, min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, min_length=1, max_length=10000)
    recordedAt: Optional[datetime] = None
    doctorId: Optional[UUID] = None

    @field_validator("recordType")
    @classmethod
    def validate_record_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        valid = ("diagnosis", "prescription", "lab_result", "consultation_note")
        if v not in valid:
            raise ValueError(f'Record type must be one of: {", ".join(valid)}.')
        return v


class MedicalRecordResponse(BaseModel):
    id: str
    recordType: str
    title: str
    description: str
    recordedAt: str
    doctorId: Optional[str] = None
    createdAt: str
    updatedAt: str


class MedicalReportResponse(BaseModel):
    id: str
    title: str
    sourceType: str
    createdAt: str
    status: str
    scanId: Optional[str] = None
    summary: Optional[str] = None
    keyFindings: list[str] = Field(default_factory=list)
    doctorNotes: Optional[str] = None
    verifiedBy: Optional[str] = None
    verifiedAt: Optional[str] = None
    medicalRecordId: Optional[str] = None
    caseId: Optional[str] = None
    downloadUrl: Optional[str] = None
    reportType: Optional[str] = None
    generationStatus: Optional[str] = None
    fileSizeBytes: Optional[int] = None
    pageCount: Optional[int] = None


# ---- Scans ----

class DoctorPatientOption(BaseModel):
    id: str
    fullName: str


class ScanResponse(BaseModel):
    id: str
    title: str
    scanCategory: Optional[str] = None
    uploadedAt: str
    status: str
    imageUrl: Optional[str] = None
    resolution: Optional[str] = None
    processingStatus: str
    uploadedById: Optional[str] = None
    isIndependent: bool = False


class AIAnalysisResponse(BaseModel):
    id: str
    scanId: str
    modelIdentifier: Optional[str] = None
    modelVersion: Optional[str] = None
    status: str
    predictedClass: Optional[str] = None
    confidence: Optional[float] = None
    confidenceValues: Optional[dict[str, float]] = None
    findings: Optional[str] = None
    heatmapUrl: Optional[str] = None
    gradCamAvailable: bool = False
    errorMessage: Optional[str] = None
    identifiedRegion: Optional[str] = None
    identificationSource: Optional[str] = None
    identificationStatus: Optional[str] = None
    identificationMessage: Optional[str] = None
    disclaimer: str = AI_DISCLAIMER
    createdAt: str
    updatedAt: str


# ---- Knowledge Base ----

class KnowledgeDocumentCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    source: str = Field(min_length=1, max_length=500)
    category: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=200000)
    version: int = Field(default=1, ge=1)


class KnowledgeDocumentResponse(BaseModel):
    id: str
    title: str
    source: str
    category: str
    version: int
    isActive: bool
    chunkCount: int
    createdAt: str
    updatedAt: str
    deactivatedAt: Optional[str] = None


class CitationResponse(BaseModel):
    id: str
    documentId: str
    title: str
    source: str
    chunkIndex: int
    relevanceScore: float


# ---- AI Assistant ----

class ConversationCreateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)


class ConversationResponse(BaseModel):
    id: str
    title: str
    messageCount: int
    createdAt: str
    updatedAt: str


class ChatMessageResponse(BaseModel):
    id: str
    conversationId: str
    role: str
    status: str
    content: Optional[str] = None
    citations: list[CitationResponse] = Field(default_factory=list)
    errorMessage: Optional[str] = None
    createdAt: str


class SendMessageRequest(BaseModel):
    content: str

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message content is required.")
        if len(v) > 4000:
            raise ValueError("Message content must be 4000 characters or fewer.")
        return v


class ConversationDetailResponse(ConversationResponse):
    messages: list[ChatMessageResponse] = []


class SendMessageResponse(BaseModel):
    conversationId: str
    userMessage: ChatMessageResponse
    assistantMessage: ChatMessageResponse


# ---- Medical Documents & OCR ----

DocumentType = str  # "lab_report" | "prescription" | "consultation_summary" | "other"


class MedicalDocumentCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    documentType: DocumentType
    category: Optional[str] = Field(default=None, max_length=100)


class MedicalDocumentResponse(BaseModel):
    id: str
    title: str
    documentType: str
    category: Optional[str] = None
    originalFilename: str
    fileFormat: str
    mimeType: str
    fileSizeBytes: int
    pageCount: Optional[int] = None
    processingStatus: str
    uploadedAt: str
    ocrStatus: Optional[str] = None
    ocrAvailable: bool = False


class OcrProcessRequest(BaseModel):
    retry: bool = False


class OcrResultResponse(BaseModel):
    id: str
    documentId: str
    scanId: Optional[str] = None
    status: str
    engine: Optional[str] = None
    engineVersion: Optional[str] = None
    extractedText: Optional[str] = None
    pageCount: Optional[int] = None
    processedAt: Optional[str] = None
    retryCount: int
    errorMessage: Optional[str] = None
    available: bool


# ---- Generated Reports ----

ReportType = str  # "patient_summary" | "medical_records" | "case_review" | "xray_analysis" | "ocr_document"


class ReportGenerateRequest(BaseModel):
    reportType: ReportType
    title: Optional[str] = Field(default=None, max_length=255)
    sourceRecordId: Optional[str] = None
    sourceRecordType: Optional[str] = None


class GeneratedReportResponse(BaseModel):
    id: str
    reportType: str
    title: str
    sourceRecordType: Optional[str] = None
    sourceRecordId: Optional[str] = None
    documentId: Optional[str] = None
    analysisId: Optional[str] = None
    fileSizeBytes: int
    pageCount: Optional[int] = None
    generationStatus: str
    generatedAt: str
    errorMessage: Optional[str] = None
    downloadUrl: Optional[str] = None


# ---- Patient-Facing Doctor Discovery ----

class DoctorSummaryResponse(BaseModel):
    id: str
    fullName: str
    specialty: str
    qualifications: str
    experienceYears: int
    clinicOrHospital: str
    location: str
    rating: Optional[float] = None
    nextAvailableLabel: Optional[str] = None
    bookingUrl: Optional[str] = None


class DoctorProfileDetailResponse(DoctorSummaryResponse):
    bio: Optional[str] = None
    languages: list[str] = Field(default_factory=list)
    consultationFeeLabel: Optional[str] = None
    availableSlots: list[str] = Field(default_factory=list)


# ---- Community Programs ----

class CommunityProgramResponse(BaseModel):
    id: str
    type: str  # medical_camp | health_workshop | healthcare_event
    title: str
    organizer: str
    description: str
    location: str
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = "India"
    venue: Optional[str] = None
    timezoneName: Optional[str] = "Asia/Kolkata"
    deliveryMode: Optional[str] = "offline"
    costStatus: Optional[str] = "unspecified"
    costLabel: Optional[str] = "Fee not specified"
    dateLabel: str
    scheduleLabel: str
    registrationUrl: Optional[str] = None
    officialEventUrl: Optional[str] = None
    sourceUrl: Optional[str] = None
    sourceName: Optional[str] = None
    sourceUrls: list[str] = Field(default_factory=list)
    posterUrl: Optional[str] = None
    trustLevel: Optional[str] = "public_organization"
    trustLabel: Optional[str] = "Source information needs verification"
    lastVerifiedAt: Optional[str] = None
    isDiscovered: bool = False
    seatsInfo: Optional[str] = None
    topics: list[str] = Field(default_factory=list)
    status: str
    startsAt: str
    endsAt: str


class EventSourceResponse(BaseModel):
    id: str
    name: str
    baseUrl: str
    sourceCategory: str
    geographicCoverage: str
    sourceType: str
    collectionMethod: str
    allowedDomains: list[str] = Field(default_factory=list)
    enabled: bool
    trustLevel: str
    robotsStatus: str
    usageRestrictions: Optional[str] = None
    lastCheckedAt: Optional[str] = None
    lastSuccessfulAt: Optional[str] = None
    lastError: Optional[str] = None


class EventCollectionRunResponse(BaseModel):
    id: str
    sourceId: str
    startedAt: str
    finishedAt: Optional[str] = None
    status: str
    eventsFound: int
    eventsCreated: int
    eventsUpdated: int
    eventsSkipped: int
    errorMessage: Optional[str] = None


class CommunityProgramCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    programType: str = Field(min_length=1, max_length=50)
    organizer: str = Field(min_length=2, max_length=255)
    description: str = Field(min_length=2, max_length=4000)
    location: str = Field(min_length=2, max_length=255)
    startsAt: str
    endsAt: str
    registrationUrl: Optional[str] = Field(max_length=500, default=None)
    seatsTotal: Optional[int] = Field(default=None, ge=0)
    topics: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("programType")
    @classmethod
    def validate_program_type(cls, v: str) -> str:
        allowed = ("medical_camp", "health_workshop", "healthcare_event")
        if v not in allowed:
            raise ValueError(f'Program type must be one of: {", ".join(allowed)}.')
        return v


class CommunityProgramUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=255)
    organizer: Optional[str] = Field(default=None, min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, min_length=2, max_length=4000)
    location: Optional[str] = Field(default=None, min_length=2, max_length=255)
    startsAt: Optional[str] = None
    endsAt: Optional[str] = None
    registrationUrl: Optional[str] = Field(default=None, max_length=500)
    seatsTotal: Optional[int] = Field(default=None, ge=0)
    seatsAvailable: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = None
    topics: Optional[list[str]] = Field(default=None, max_length=20)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        allowed = ("active", "cancelled", "inactive", "completed")
        if v not in allowed:
            raise ValueError(f'Status must be one of: {", ".join(allowed)}.')
        return v


class CommunityRegistrationRequest(BaseModel):
    programId: str
    attendeeName: str = Field(min_length=2, max_length=255)
    attendeePhone: str = Field(min_length=1, max_length=50)
    attendeeEmail: EmailStr
    notes: Optional[str] = Field(default=None, max_length=300)

    @field_validator("attendeePhone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        pattern = r"^\+?[0-9\s-]{10,15}$"
        if not re.match(pattern, v):
            raise ValueError("Please enter a valid 10 to 15 digit phone number.")
        return v


class CommunityRegistrationResponse(BaseModel):
    status: str = "registered"
    message: str