/**
 * Core user roles supported by MediCue AI.
 * Patient and Doctor flows remain strictly separated across routing and navigation.
 */
export type UserRole = "patient" | "doctor";

/**
 * Generic API response envelope type.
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
  downloadUrl?: string;
  reportType?: string;
  generationStatus?: string;
  fileSizeBytes?: number;
  pageCount?: number;
}

export interface PathologyComparisonItem {
  label: string;
  baselineScore: number | null;
  followupScore: number | null;
  scoreDifference: number | null;
  baselineDetected: boolean | null;
  followupDetected: boolean | null;
  direction: "increased" | "decreased" | "unchanged" | "unavailable";
  meaningfulChange: boolean;
  category:
    | "improved"
    | "new"
    | "persistent"
    | "worsened"
    | "no_longer_detected"
    | "not_detected"
    | "unavailable";
  explanation: string;
}

export interface ImageComparisonStatus {
  performed: boolean;
  method: string;
  reason: string;
}

export interface ScanComparisonScanRecord extends PatientScanRecord {
  examinationDate?: string | null;
  dateSource?: string;
  dateLabel?: string;
  analysisId?: string | null;
  analysisStatus?: string | null;
  modelIdentifier?: string | null;
  modelVersion?: string | null;
}

export interface ScanComparisonResult {
  previousScan: ScanComparisonScanRecord;
  currentScan: ScanComparisonScanRecord;
  comparisonSummary?: string;
  timeSpanLabel?: string;
  historicalFindings: string[];
  comparisonStatus?:
    | "complete"
    | "partial"
    | "insufficient_analysis"
    | "incompatible_models"
    | "invalid_pair";
  statusMessage?: string;
  detectionThreshold?: number;
  meaningfulChangeThreshold?: number;
  modelIdentifier?: string | null;
  modelVersion?: string | null;
  disclaimer?: string;
  imageComparison?: ImageComparisonStatus;
  allPathologies: PathologyComparisonItem[];
  improvedFindings: PathologyComparisonItem[];
  newFindings: PathologyComparisonItem[];
  persistentFindings: PathologyComparisonItem[];
  worsenedFindings: PathologyComparisonItem[];
  noLongerDetectedFindings: PathologyComparisonItem[];
  missingPathologies: string[];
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
  confidenceValues?: Record<string, number>;
  gradCamAvailable?: boolean;
  simplifiedSummary?: string;
  doctorReviewStatus: "not_requested" | "pending_review" | "verified";
  verifiedReportId?: string;
  errorMessage?: string;
}

export interface SimplifiedTermItem {
  term: string;
  simpleMeaning: string;
  context?: string;
}

export interface SimplificationScanSummary {
  scanLabel: string;
  scanId: string;
  scanTitle?: string | null;
  analysisId: string;
  analyzedAt?: string | null;
  modelIdentifier?: string | null;
  modelVersion?: string | null;
  gradCamAvailable: boolean;
  status: string;
  highestLabel?: string | null;
  highestScore?: number | null;
  observation: string;
  scores: Record<string, number | null>;
}

export interface ReportSimplificationResult {
  reportId?: string;
  reportTitle?: string;
  reportDate?: string;
  reportSource?: "medical_report" | "generated_report" | "manual_text";
  simplifiedOverview: string;
  termBreakdowns: SimplifiedTermItem[];
  findingsExplanation?: string;
  importantObservations?: string[];
  scanSummaries?: SimplificationScanSummary[];
  doctorQuestions: string[];
  disclaimer?: string;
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
  reasonForVisit?: string | null;
  attachedScanId?: string | null;
  attachedScanTitle?: string | null;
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
  city?: string | null;
  state?: string | null;
  country?: string | null;
  venue?: string | null;
  timezoneName?: string | null;
  deliveryMode?: "online" | "offline" | "hybrid" | string | null;
  costStatus?: "free" | "paid" | "unspecified" | string | null;
  costLabel?: string | null;
  dateLabel: string;
  scheduleLabel: string;
  registrationUrl?: string | null;
  officialEventUrl?: string | null;
  sourceUrl?: string | null;
  sourceName?: string | null;
  sourceUrls?: string[];
  posterUrl?: string | null;
  trustLevel?:
    | "official_government"
    | "institution"
    | "public_organization"
    | "needs_verification"
    | string
    | null;
  trustLabel?: string | null;
  lastVerifiedAt?: string | null;
  isDiscovered?: boolean;
  seatsInfo?: string | null;
  topics?: string[];
  status?: string;
  startsAt?: string | null;
  endsAt?: string | null;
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
  doctorFindings?: string;
  doctorObservations?: string;
  signedOffById?: string;
  signedOffAt?: string;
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
  attachedScanId?: string | null;
  attachedScanTitle?: string | null;
  attachedScanCategory?: string | null;
  attachedScanUploadedAt?: string | null;
  attachedScanImageUrl?: string | null;
  attachedScanImageAvailable?: boolean | null;
  attachedScanAiStatus?: string | null;
  attachedScanTopFinding?: string | null;
  attachedScanAiConfidence?: number | null;
}
