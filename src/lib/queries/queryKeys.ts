/**
 * Centralized TanStack Query key registry.
 * Separate namespaces keep Patient and Doctor server-state caches isolated.
 */
export const queryKeys = {
  patient: {
    all: ["patient"] as const,
    scans: () => [...queryKeys.patient.all, "scans"] as const,
    scanAnalysis: (scanId: string) =>
      [...queryKeys.patient.scans(), "analysis", scanId] as const,
    scanComparison: (previousScanId: string, currentScanId: string) =>
      [
        ...queryKeys.patient.scans(),
        "compare",
        previousScanId,
        currentScanId,
      ] as const,
    reports: () => [...queryKeys.patient.all, "reports"] as const,
    reportDetail: (reportId: string) =>
      [...queryKeys.patient.reports(), reportId] as const,
    doctors: () => [...queryKeys.patient.all, "doctors"] as const,
    doctorProfile: (doctorId: string) =>
      [...queryKeys.patient.doctors(), doctorId] as const,
    appointments: () => [...queryKeys.patient.all, "appointments"] as const,
    doctorAvailability: (doctorId: string, date: string) =>
      [...queryKeys.patient.doctors(), doctorId, "availability", date] as const,
    community: () => [...queryKeys.patient.all, "community"] as const,
    communityPrograms: (type: string) =>
      [...queryKeys.patient.community(), type] as const,
  },
  doctor: {
    all: ["doctor"] as const,
    profile: () => [...queryKeys.doctor.all, "profile"] as const,
    pendingCases: () => [...queryKeys.doctor.all, "pending-cases"] as const,
    caseDetail: (caseId: string) =>
      [...queryKeys.doctor.pendingCases(), caseId] as const,
    appointments: () => [...queryKeys.doctor.all, "appointments"] as const,
    verifiedReports: () =>
      [...queryKeys.doctor.all, "verified-reports"] as const,
  },
} as const;
