"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  API_BASE_URL,
  ApiClientError,
  apiFetch,
  apiPatch,
} from "@/lib/api/client";
import { queryKeys } from "./queryKeys";
import type {
  DoctorAppointmentItem,
  DoctorCaseDetail,
  DoctorProfileData,
  XrayAnalysisFinding,
} from "@/types";
import type { DoctorProfileInput } from "@/lib/schemas/doctor";

/** Doctor case summary from backend. */
export interface DoctorCaseItem {
  id: string;
  patientName: string;
  patientId: string;
  scanTitle: string;
  scanCategory: string;
  submittedAt: string;
  status: string;
  priority?: string;
}

/** Raw backend response for a doctor case detail. */
interface RawDoctorCaseFinding {
  label?: string;
  description?: string;
  findings?: string;
  severity?: "info" | "alert";
}

/** Raw backend response for a previous scan in a case. */
interface RawDoctorCaseScan {
  id: string;
  title: string;
  scanCategory: string;
  uploadedAt: string;
  status: string;
  imageUrl?: string;
  resolution?: string;
  viewType?: string;
}

/** Raw backend response for a previous report in a case. */
interface RawDoctorCaseReport {
  id: string;
  title: string;
  sourceType: string;
  createdAt: string;
  status: string;
  scanId?: string;
  summary?: string;
  keyFindings?: string[];
  doctorNotes?: string;
  verifiedBy?: string;
  verifiedAt?: string;
}

/** Raw backend response for GET /doctor/cases/:id. */
interface RawDoctorCaseDetail {
  id: string;
  patientName: string;
  patientId: string;
  scanTitle: string;
  scanCategory: string;
  submittedAt: string;
  status: string;
  priority?: string;
  scanId?: string;
  imageUrl?: string;
  heatmapUrl?: string;
  imageQuality?: string;
  viewType?: string;
  exposure?: string;
  resolution?: string;
  patientNote?: string;
  aiFindings?: RawDoctorCaseFinding[];
  previousScans?: RawDoctorCaseScan[];
  previousReports?: RawDoctorCaseReport[];
  doctorNotes?: string;
  verifiedAt?: string;
  digitalSignatureId?: string;
  doctorFindings?: string;
  doctorObservations?: string;
  signedOffById?: string;
  signedOffAt?: string;
}

/** Fetches Doctor pending & reviewed patient cases via GET /doctor/cases. */
export function useDoctorCases() {
  return useQuery<DoctorCaseItem[], ApiClientError>({
    queryKey: queryKeys.doctor.pendingCases(),
    queryFn: async () => {
      return apiFetch<DoctorCaseItem[]>("/doctor/cases");
    },
  });
}

/** Fetches single patient case details for doctor review via GET /doctor/cases/:id. */
export function useDoctorCaseDetail(caseId: string) {
  return useQuery<DoctorCaseDetail | null, ApiClientError>({
    queryKey: queryKeys.doctor.caseDetail(caseId),
    enabled: Boolean(caseId),
    queryFn: async () => {
      const c = await apiFetch<RawDoctorCaseDetail>(`/doctor/cases/${encodeURIComponent(caseId)}`);

      const aiFindings: XrayAnalysisFinding[] = (c.aiFindings || []).map((f: RawDoctorCaseFinding, i: number) => ({
        id: `finding-${i}`,
        label: f.label || "AI Finding",
        description: f.description || f.findings || "",
        severity: f.severity,
      }));

      return {
        id: c.id,
        patientName: c.patientName,
        patientId: c.patientId,
        scanTitle: c.scanTitle,
        scanCategory: c.scanCategory,
        submittedAt: c.submittedAt,
        status: c.status,
        priority: c.priority,
        scanId: c.scanId,
        imageUrl: c.imageUrl,
        heatmapUrl: c.heatmapUrl,
        imageQuality: c.imageQuality,
        viewType: c.viewType,
        exposure: c.exposure,
        resolution: c.resolution,
        patientNote: c.patientNote,
        aiFindings,
        previousScans: (c.previousScans || []).map((s: RawDoctorCaseScan) => ({
          id: s.id,
          title: s.title,
          scanCategory: s.scanCategory,
          uploadedAt: s.uploadedAt,
          status: s.status,
          imageUrl: s.imageUrl,
          resolution: s.resolution,
          viewType: s.viewType,
        })),
        previousReports: (c.previousReports || []).map((r: RawDoctorCaseReport) => ({
          id: r.id,
          title: r.title,
          sourceType: r.sourceType,
          createdAt: r.createdAt,
          status: r.status,
          scanId: r.scanId,
          summary: r.summary,
          keyFindings: r.keyFindings,
          doctorNotes: r.doctorNotes,
          verifiedBy: r.verifiedBy,
          verifiedAt: r.verifiedAt,
        })),
        doctorNotes: c.doctorNotes,
        verifiedAt: c.verifiedAt,
        digitalSignatureId: c.digitalSignatureId,
        doctorFindings: c.doctorFindings,
        doctorObservations: c.doctorObservations,
        signedOffById: c.signedOffById,
        signedOffAt: c.signedOffAt,
      } as DoctorCaseDetail;
    },
  });
}

/** Case status update payload. */
export interface CaseStatusPayload {
  caseId: string;
  status: "pending_review" | "in_review" | "needs_info" | "verified" | "rejected";
  findings?: string;
  observations?: string;
  doctorNotes?: string;
  signaturePinOrPassphrase?: string;
}

/** Updates case status via PATCH /doctor/cases/{id}. */
export function useUpdateCaseStatus() {
  const queryClient = useQueryClient();

  return useMutation<
    { message: string },
    ApiClientError,
    CaseStatusPayload
  >({
    mutationFn: async ({ caseId, status, findings, observations, doctorNotes, signaturePinOrPassphrase }) => {
      return apiPatch<{ message: string }>(
        `/doctor/cases/${encodeURIComponent(caseId)}`,
        {
          status,
          findings,
          observations,
          doctorNotes,
          signaturePinOrPassphrase,
        },
      );
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.doctor.caseDetail(variables.caseId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.doctor.pendingCases(),
      });
    },
  });
}

/** Fetches Doctor profile via GET /doctor/profile. */
export function useDoctorProfile() {
  return useQuery<DoctorProfileData | null, ApiClientError>({
    queryKey: queryKeys.doctor.profile(),
    queryFn: async () => {
      const p = await apiFetch<DoctorProfileData>("/doctor/profile");
      return {
        id: p.id,
        fullName: p.fullName,
        email: p.email,
        phone: p.phone,
        specialty: p.specialty,
        qualifications: p.qualifications,
        experienceYears: p.experienceYears,
        clinicOrHospital: p.clinicOrHospital,
        location: p.location,
        registrationNumber: p.registrationNumber,
        bio: p.bio,
      } as DoctorProfileData;
    },
  });
}

/** Updates Doctor profile via PUT /doctor/profile. */
export function useUpdateDoctorProfile() {
  const queryClient = useQueryClient();

  return useMutation<
    { message: string },
    ApiClientError,
    DoctorProfileInput
  >({
    mutationFn: async (values) => {
      return apiFetch<{ message: string }>("/doctor/profile", {
        method: "PUT",
        body: JSON.stringify(values),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.doctor.profile(),
      });
    },
  });
}

/** Fetches Doctor appointments via GET /doctor/appointments. */
export function useDoctorAppointments() {
  return useQuery<DoctorAppointmentItem[], ApiClientError>({
    queryKey: queryKeys.doctor.appointments(),
    queryFn: async () => {
      return apiFetch<DoctorAppointmentItem[]>("/doctor/appointments");
    },
  });
}

/** Appointment action payload. */
export interface DoctorAppointmentActionPayload {
  appointmentId: string;
  action: "accept" | "reject" | "reschedule";
  newDate?: string;
  newTimeSlot?: string;
}

/** Updates appointment status via PATCH /doctor/appointments/{id}. */
export function useUpdateDoctorAppointment() {
  const queryClient = useQueryClient();

  return useMutation<
    { message: string },
    ApiClientError,
    DoctorAppointmentActionPayload
  >({
    mutationFn: async ({ appointmentId, ...body }) => {
      return apiFetch<{ message: string }>(
        `/doctor/appointments/${encodeURIComponent(appointmentId)}`,
        {
          method: "PATCH",
          body: JSON.stringify(body),
        },
      );
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.doctor.appointments(),
      });
    },
  });
}

/** Doctor conversation type from backend. */
export interface DoctorConversationItem {
  id: string;
  title: string;
  messageCount: number;
  createdAt: string;
  updatedAt: string;
}

/** Citation referenced in a doctor AI assistant message. */
export interface DoctorCitation {
  id: string;
  documentId: string;
  title: string;
  source: string;
  chunkIndex: number;
  relevanceScore: number;
}

/** Individual message in a doctor conversation. */
export interface DoctorMessageItem {
  id: string;
  conversationId: string;
  role: string;
  status: string;
  content?: string;
  citations: DoctorCitation[];
  errorMessage?: string;
  createdAt: string;
}

/** Creates a doctor conversation via POST /doctor/assistant/conversations. */
export function useCreateDoctorConversation() {
  const queryClient = useQueryClient();

  return useMutation<
    DoctorConversationItem,
    ApiClientError,
    { title?: string }
  >({
    mutationFn: async ({ title }) => {
      return apiFetch<DoctorConversationItem>("/doctor/assistant/conversations", {
        method: "POST",
        body: JSON.stringify({ title }),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.doctor.all,
      });
    },
  });
}

/** Lists doctor conversations via GET /doctor/assistant/conversations. */
export function useDoctorConversations() {
  return useQuery<DoctorConversationItem[], ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "assistant-conversations"] as const,
    queryFn: async () => {
      return apiFetch<DoctorConversationItem[]>("/doctor/assistant/conversations");
    },
  });
}

/** Doctor conversation detail. */
export interface DoctorConversationDetail {
  id: string;
  title: string;
  messageCount: number;
  createdAt: string;
  updatedAt: string;
  messages: Array<{
    id: string;
    conversationId: string;
    role: string;
    status: string;
    content?: string;
    citations: DoctorCitation[];
    errorMessage?: string;
    createdAt: string;
  }>;
}

export function useDoctorConversationDetail(conversationId: string) {
  return useQuery<DoctorConversationDetail | null, ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "assistant-conversation", conversationId] as const,
    enabled: Boolean(conversationId),
    queryFn: async () => {
      return apiFetch<DoctorConversationDetail>(
        `/doctor/assistant/conversations/${encodeURIComponent(conversationId)}`,
      );
    },
  });
}

/** Send doctor message payload. */
export interface SendDoctorMessagePayload {
  conversationId: string;
  message: string;
  caseId?: string;
}

/** Send doctor message response. */
export interface SendDoctorMessageResponse {
  conversationId: string;
  userMessage: DoctorMessageItem;
  assistantMessage: DoctorMessageItem;
}

/**
 * Sends a Doctor message to the AI Assistant via POST /doctor/assistant/conversations/{id}/messages.
 * Displays honest unavailable states when the LLM provider is not configured.
 */
export function useSendDoctorAiMessage() {
  const queryClient = useQueryClient();

  return useMutation<SendDoctorMessageResponse, ApiClientError, SendDoctorMessagePayload>({
    mutationFn: async ({ conversationId, message }) => {
      return apiFetch<SendDoctorMessageResponse>(
        `/doctor/assistant/conversations/${encodeURIComponent(conversationId)}/messages`,
        {
          method: "POST",
          body: JSON.stringify({ content: message }),
        },
      );
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "assistant-conversation", variables.conversationId] as const,
      });
    },
  });
}

/** Authorized scan list from GET /doctor/scans. */
export interface DoctorScanItem {
  id: string;
  title: string;
  scanCategory: string;
  uploadedAt: string;
  status: string;
  imageUrl: string;
  resolution?: string;
  processingStatus: string;
}

export function useDoctorScans() {
  return useQuery<DoctorScanItem[], ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "scans"] as const,
    queryFn: async () => {
      const scans = await apiFetch<DoctorScanItem[]>("/doctor/scans");
      return scans.map((scan) => ({
        ...scan,
        imageUrl: scan.imageUrl
          ? `${API_BASE_URL}${scan.imageUrl}`
          : scan.imageUrl,
      }));
    },
  });
}

/** Raw AI analysis for a doctor's authorized scan. */
interface RawDoctorScanAnalysis {
  id: string;
  scanId: string;
  status: string;
  predictedClass?: string | null;
  confidence?: number | null;
  confidenceValues?: Record<string, number> | null;
  findings?: string | null;
  heatmapUrl?: string | null;
  errorMessage?: string | null;
  gradCamAvailable: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface DoctorScanAnalysis {
  id: string;
  scanId: string;
  status: string;
  predictedClass?: string | null;
  confidence?: number | null;
  confidenceValues?: Record<string, number> | null;
  findings?: string | null;
  heatmapUrl?: string | null;
  errorMessage?: string | null;
  gradCamAvailable: boolean;
  createdAt: string;
  updatedAt: string;
}

/** Fetches existing AI analysis for an authorized scan via GET /doctor/scans/:id/analysis. */
export function useDoctorScanAnalysis(scanId: string) {
  return useQuery<DoctorScanAnalysis | null, ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "scan-analysis", scanId] as const,
    enabled: Boolean(scanId),
    retry: (failureCount, error) => {
      if (error instanceof ApiClientError && error.status === 404) {
        return false;
      }
      return failureCount < 2;
    },
    queryFn: async () => {
      try {
        const analysis = await apiFetch<RawDoctorScanAnalysis>(
          `/doctor/scans/${encodeURIComponent(scanId)}/analysis`,
        );
        return {
          ...analysis,
          heatmapUrl: analysis.heatmapUrl
            ? `${API_BASE_URL}${analysis.heatmapUrl}`
            : analysis.heatmapUrl,
        };
      } catch (error) {
        if (error instanceof ApiClientError && error.status === 404) {
          return null;
        }
        throw error;
      }
    },
  });
}

/** Response for POST /doctor/scans/:id/analysis/gradcam. */
export interface DoctorGradCamHeatmapResponse {
  scanId: string;
  pathology: string;
  score: number | null;
  targetLayer: string | null;
  heatmapUrl: string;
  gradCamAvailable: boolean;
  disclaimer: string;
}

/**
 * Requests a genuine Grad-CAM heatmap for an authorized scan and pathology
 * (or the highest-scoring pathology by default) via POST /doctor/scans/:id/analysis/gradcam.
 */
export function useRequestDoctorGradCam() {
  const queryClient = useQueryClient();

  return useMutation<
    DoctorGradCamHeatmapResponse,
    ApiClientError,
    { scanId: string; pathology?: string }
  >({
    mutationFn: async ({ scanId, pathology }) => {
      const payload = pathology ? { pathology } : {};
      const data = await apiFetch<DoctorGradCamHeatmapResponse>(
        `/doctor/scans/${encodeURIComponent(scanId)}/analysis/gradcam`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      );
      return {
        ...data,
        heatmapUrl: data.heatmapUrl.startsWith("http")
          ? data.heatmapUrl
          : `${API_BASE_URL}${data.heatmapUrl}`,
      };
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "scan-analysis", variables.scanId] as const,
      });
    },
  });
}

/** The authenticated doctor's saved assessment for a scan. */
export interface DoctorAssessment {
  id: string;
  doctorId: string;
  patientId: string;
  scanId: string;
  findings: string;
  observations?: string | null;
  notes?: string | null;
  createdAt: string;
  updatedAt: string;
}

/** Fetches the doctor's assessment via GET /doctor/scans/:id/assessment. */
export function useDoctorAssessment(scanId: string) {
  return useQuery<DoctorAssessment | null, ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "scan-assessment", scanId] as const,
    enabled: Boolean(scanId),
    retry: (failureCount, error) => {
      if (error instanceof ApiClientError && error.status === 404) {
        return false;
      }
      return failureCount < 2;
    },
    queryFn: async () => {
      try {
        return await apiFetch<DoctorAssessment>(
          `/doctor/scans/${encodeURIComponent(scanId)}/assessment`,
        );
      } catch (error) {
        if (error instanceof ApiClientError && error.status === 404) {
          return null;
        }
        throw error;
      }
    },
  });
}

/** Save doctor assessment payload. */
export interface SaveDoctorAssessmentPayload {
  scanId: string;
  findings: string;
  observations?: string;
  notes?: string;
}

/** Saves the doctor's own assessment via PUT /doctor/scans/:id/assessment. */
export function useSaveDoctorAssessment() {
  const queryClient = useQueryClient();

  return useMutation<
    DoctorAssessment,
    ApiClientError,
    SaveDoctorAssessmentPayload
  >({
    mutationFn: async ({ scanId, findings, observations, notes }) => {
      return apiFetch<DoctorAssessment>(
        `/doctor/scans/${encodeURIComponent(scanId)}/assessment`,
        {
          method: "PUT",
          body: JSON.stringify({ findings, observations, notes }),
        },
      );
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "scan-assessment", variables.scanId] as const,
      });
    },
  });
}

// ---- Doctor Availability & Schedule Management ----

export interface DoctorScheduleItem {
  id: string;
  doctorId: string;
  dayOfWeek: number;
  startTime: string;
  endTime: string;
  slotDurationMinutes: number;
  breakStartTime?: string | null;
  breakEndTime?: string | null;
  allowInPerson: boolean;
  allowTeleconsultation: boolean;
  isActive: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface DoctorScheduleCreateInput {
  dayOfWeek: number;
  startTime: string;
  endTime: string;
  slotDurationMinutes: number;
  breakStartTime?: string | null;
  breakEndTime?: string | null;
  allowInPerson: boolean;
  allowTeleconsultation: boolean;
  isActive?: boolean;
}

export interface DoctorScheduleUpdateInput {
  id: string;
  dayOfWeek?: number;
  startTime?: string;
  endTime?: string;
  slotDurationMinutes?: number;
  breakStartTime?: string | null;
  breakEndTime?: string | null;
  allowInPerson?: boolean;
  allowTeleconsultation?: boolean;
  isActive?: boolean;
}

export interface DoctorScheduleExceptionItem {
  id: string;
  doctorId: string;
  exceptionDate: string;
  exceptionType: "unavailable" | "leave" | "special_availability";
  startTime?: string | null;
  endTime?: string | null;
  slotDurationMinutes?: number | null;
  breakStartTime?: string | null;
  breakEndTime?: string | null;
  allowInPerson: boolean;
  allowTeleconsultation: boolean;
  reason?: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface DoctorScheduleExceptionCreateInput {
  exceptionDate: string;
  exceptionType: "unavailable" | "leave" | "special_availability";
  startTime?: string | null;
  endTime?: string | null;
  slotDurationMinutes?: number | null;
  breakStartTime?: string | null;
  breakEndTime?: string | null;
  allowInPerson?: boolean;
  allowTeleconsultation?: boolean;
  reason?: string | null;
}

export function useDoctorSchedule() {
  return useQuery<DoctorScheduleItem[], ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "schedule"] as const,
    queryFn: async () => apiFetch<DoctorScheduleItem[]>("/doctor/schedule"),
  });
}

export function useCreateDoctorSchedule() {
  const queryClient = useQueryClient();
  return useMutation<DoctorScheduleItem, ApiClientError, DoctorScheduleCreateInput>({
    mutationFn: async (body) =>
      apiFetch<DoctorScheduleItem>("/doctor/schedule", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "schedule"] as const,
      });
    },
  });
}

export function useUpdateDoctorSchedule() {
  const queryClient = useQueryClient();
  return useMutation<DoctorScheduleItem, ApiClientError, DoctorScheduleUpdateInput>({
    mutationFn: async ({ id, ...body }) =>
      apiPatch<DoctorScheduleItem>(`/doctor/schedule/${encodeURIComponent(id)}`, body),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "schedule"] as const,
      });
    },
  });
}

export interface DoctorScheduleBulkCreateInput {
  daysOfWeek: number[];
  startTime: string;
  endTime: string;
  slotDurationMinutes: number;
  breakStartTime?: string | null;
  breakEndTime?: string | null;
  allowInPerson: boolean;
  allowTeleconsultation: boolean;
  isActive?: boolean;
  conflictMode?: "error" | "add" | "replace";
}

export interface DoctorScheduleBulkDayResult {
  dayOfWeek: number;
  status: "created" | "replaced" | "conflict";
  message: string;
  scheduleId?: string | null;
}

export interface DoctorScheduleBulkCreateResponse {
  hasConflicts: boolean;
  results: DoctorScheduleBulkDayResult[];
  createdCount: number;
  replacedCount: number;
  conflictCount: number;
}

export function useBulkCreateDoctorSchedule() {
  const queryClient = useQueryClient();
  return useMutation<
    DoctorScheduleBulkCreateResponse,
    ApiClientError,
    DoctorScheduleBulkCreateInput
  >({
    mutationFn: async (body) =>
      apiFetch<DoctorScheduleBulkCreateResponse>("/doctor/schedule/bulk", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "schedule"] as const,
      });
    },
  });
}

export function useDeleteDoctorSchedule() {
  const queryClient = useQueryClient();
  return useMutation<{ message: string }, ApiClientError, string>({
    mutationFn: async (id) =>
      apiFetch<{ message: string }>(`/doctor/schedule/${encodeURIComponent(id)}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "schedule"] as const,
      });
    },
  });
}

export function useDoctorScheduleExceptions() {
  return useQuery<DoctorScheduleExceptionItem[], ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "schedule-exceptions"] as const,
    queryFn: async () =>
      apiFetch<DoctorScheduleExceptionItem[]>("/doctor/schedule/exceptions"),
  });
}

export function useCreateDoctorScheduleException() {
  const queryClient = useQueryClient();
  return useMutation<
    DoctorScheduleExceptionItem,
    ApiClientError,
    DoctorScheduleExceptionCreateInput
  >({
    mutationFn: async (body) =>
      apiFetch<DoctorScheduleExceptionItem>("/doctor/schedule/exceptions", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "schedule-exceptions"] as const,
      });
    },
  });
}

export function useDeleteDoctorScheduleException() {
  const queryClient = useQueryClient();
  return useMutation<{ message: string }, ApiClientError, string>({
    mutationFn: async (id) =>
      apiFetch<{ message: string }>(
        `/doctor/schedule/exceptions/${encodeURIComponent(id)}`,
        { method: "DELETE" },
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "schedule-exceptions"] as const,
      });
    },
  });
}
