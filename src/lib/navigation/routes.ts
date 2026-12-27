/**
 * Approved route constants for MediCue AI.
 * Patient Side and Doctor Side routes remain strictly separated.
 */
export const ROUTES = {
  home: "/",
  patient: {
    login: "/patient/login",
    register: "/patient/register",
    forgotPassword: "/patient/forgot-password",
    dashboard: "/patient/dashboard",
    profile: "/patient/profile",
    uploadXray: "/patient/upload-xray",
    scanHistory: "/patient/scan-history",
    compareScans: "/patient/compare-scans",
    compareScansWithCurrent: (scanId: string) =>
      `/patient/compare-scans?current=${encodeURIComponent(scanId)}`,
    medicalReports: "/patient/reports",
    reportDetail: (id: string) => `/patient/reports/${id}`,
    xrayAnalysis: "/patient/xray-analysis",
    xrayAnalysisForScan: (scanId: string) =>
      `/patient/xray-analysis?scanId=${encodeURIComponent(scanId)}`,
    reportSimplification: "/patient/report-simplification",
    reportSimplificationForReport: (reportId: string) =>
      `/patient/report-simplification?reportId=${encodeURIComponent(reportId)}`,
    aiAssistant: "/patient/ai-assistant",
    aiAssistantForScan: (scanId: string) =>
      `/patient/ai-assistant?scanId=${encodeURIComponent(scanId)}`,
    findDoctors: "/patient/find-doctors",
    doctorProfile: (id: string) => `/patient/doctors/${id}`,
    appointments: "/patient/appointments",
    appointmentsForDoctor: (doctorId: string) =>
      `/patient/appointments?doctorId=${encodeURIComponent(doctorId)}`,
    medicalCamps: "/patient/community/medical-camps",
    healthWorkshops: "/patient/community/health-workshops",
    healthcareEvents: "/patient/community/healthcare-events",
  },
  doctor: {
    login: "/doctor/login",
    register: "/doctor/register",
    forgotPassword: "/doctor/forgot-password",
    dashboard: "/doctor/dashboard",
    pendingCases: "/doctor/pending-cases",
    caseDetail: (id: string) => `/doctor/cases/${id}`,
    myXrayAnalysis: "/doctor/my-xray-analysis",
    uploadXray: "/doctor/upload-xray",
    aiAssistant: "/doctor/ai-assistant",
    availability: "/doctor/availability",
    appointments: "/doctor/appointments",
    profile: "/doctor/profile",
  },
} as const;
