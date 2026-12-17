/**
 * Core user roles supported by MediCue AI.
 * Patient and Doctor flows remain strictly separated across routing and navigation.
 */
export type UserRole = "patient" | "doctor";

/**
 * Standard placeholder structure for backend integration points.
 * Concrete endpoint contracts will be finalized during Phase 12 with backend.
 */
export interface ApiResponse<T> {
  data: T;
  message?: string;
}

export type ScanReviewStatus =
  | "uploaded"
  | "analyzing"
  | "pending_review"
  | "verified";

export interface PatientScanRecord {
  id: string;
  title: string;
  scanCategory: string;
  uploadedAt: string;
  status: ScanReviewStatus;
  imageUrl?: string;
  resolution?: string;
  viewType?: string;
}

export type ReportSourceType =
  | "ai_summary"
  | "doctor_verified"
  | "uploaded_report";

export interface PatientMedicalReport {
  id: string;
  title: string;
  sourceType: ReportSourceType;
  createdAt: string;
  status: "preliminary" | "pending_review" | "verified";
  scanId?: string;
  summary?: string;
  keyFindings?: string[];
  doctorNotes?: string;
  verifiedBy?: string;
  verifiedAt?: string;
}

export interface ScanComparisonResult {
  previousScan: PatientScanRecord;
  currentScan: PatientScanRecord;
  comparisonSummary?: string;
  timeSpanLabel?: string;
  historicalFindings: string[];
}

export interface XrayAnalysisFinding {
  id: string;
  label: string;
  description: string;
  severity?: "info" | "alert";
}

export interface PatientXrayAnalysis {
  scanId: string;
  scanTitle: string;
  imageUrl?: string;
  heatmapUrl?: string;
  imageQuality?: string;
  viewType?: string;
  exposure?: string;
  resolution?: string;
  findings: XrayAnalysisFinding[];
  simplifiedSummary?: string;
  doctorReviewStatus: "not_requested" | "pending_review" | "verified";
  verifiedReportId?: string;
}

export interface SimplifiedTermItem {
  medicalTerm: string;
  plainExplanation: string;
}

export interface ReportSimplificationResult {
  reportId?: string;
  simplifiedOverview: string;
  termBreakdowns: SimplifiedTermItem[];
  questionsForDoctor: string[];
}

export interface AiChatMessage {
  id: string;
  sender: "patient" | "assistant";
  content: string;
  timestamp: string;
  isPlaceholderNotice?: boolean;
}

export interface DoctorSummary {
  id: string;
  fullName: string;
  specialty: string;
  qualifications: string;
  experienceYears: number;
  clinicOrHospital: string;
  location: string;
  rating?: number;
  nextAvailableLabel?: string;
  bookingUrl?: string;
}

export interface DoctorProfile extends DoctorSummary {
  bio?: string;
  languages?: string[];
  consultationFeeLabel?: string;
  availableSlots: string[];
}

export type AppointmentStatus = "pending" | "confirmed" | "cancelled";

export interface PatientAppointment {
  id: string;
  doctorId: string;
  doctorName: string;
  specialty: string;
  date: string;
  timeSlot: string;
  consultationType: "in_person" | "teleconsultation";
  status: AppointmentStatus;
  locationOrLink?: string;
}

export type CommunityProgramType =
  | "medical_camp"
  | "health_workshop"
  | "healthcare_event";

export interface CommunityProgram {
  id: string;
  type: CommunityProgramType;
  title: string;
  organizer: string;
  description: string;
  location: string;
  dateLabel: string;
  scheduleLabel: string;
  registrationUrl?: string;
  seatsInfo?: string;
  topics?: string[];
}

export type DoctorCaseStatus =
  | "pending_review"
  | "in_review"
  | "needs_info"
  | "verified"
  | "rejected";

export interface DoctorCaseSummary {
  id: string;
  patientName: string;
  patientId: string;
  scanTitle: string;
  scanCategory: string;
  submittedAt: string;
  status: DoctorCaseStatus;
  priority?: "normal" | "urgent";
}

export interface DoctorCaseDetail extends DoctorCaseSummary {
  scanId: string;
  imageUrl?: string;
  heatmapUrl?: string;
  imageQuality?: string;
  viewType?: string;
  exposure?: string;
  resolution?: string;
  patientNote?: string;
  aiFindings: XrayAnalysisFinding[];
  previousScans: PatientScanRecord[];
  previousReports: PatientMedicalReport[];
  doctorNotes?: string;
  verifiedAt?: string;
  digitalSignatureId?: string;
}

export interface DoctorProfileData {
  id: string;
  fullName: string;
  email: string;
  phone: string;
  specialty: string;
  qualifications: string;
  experienceYears: number;
  clinicOrHospital: string;
  location: string;
  registrationNumber?: string;
  bio?: string;
}

export interface DoctorAppointmentItem {
  id: string;
  patientName: string;
  patientId: string;
  date: string;
  timeSlot: string;
  consultationType: "in_person" | "teleconsultation";
  status: "pending" | "confirmed" | "rescheduled" | "cancelled";
  reasonForVisit?: string;
}
