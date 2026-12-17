"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  API_BASE_URL,
  ApiClientError,
  apiFetch,
  apiUpload,
} from "@/lib/api/client";
import { queryKeys } from "./queryKeys";
import type {
  AiChatMessage,
  DoctorAppointmentItem,
  DoctorCaseDetail,
  DoctorCaseSummary,
  DoctorProfileData,
  XrayAnalysisFinding,
} from "@/types";
import type {
  DoctorPersonalAssessmentInput,
  DoctorProfileInput,
  DoctorReportInput,
} from "@/lib/schemas/doctor";

/**
 * Fetches Doctor pending & reviewed patient cases.
 * TODO(backend): Coordinate GET /doctor/cases with Saniya.
 */
export function useDoctorCases() {
  return useQuery<DoctorCaseSummary[], ApiClientError>({
    queryKey: queryKeys.doctor.pendingCases(),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<DoctorCaseSummary[]>("/doctor/cases");
      }
      return [];
    },
  });
}

/**
 * Fetches single patient case details for doctor review.
 * TODO(backend): Coordinate GET /doctor/cases/:id with Saniya.
 */
export function useDoctorCaseDetail(caseId: string) {
  return useQuery<DoctorCaseDetail | null, ApiClientError>({
    queryKey: queryKeys.doctor.caseDetail(caseId),
    enabled: Boolean(caseId),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<DoctorCaseDetail>(
          `/doctor/cases/${encodeURIComponent(caseId)}`,
        );
      }
      return null;
    },
  });
}

export interface DoctorReportActionPayload {
  caseId: string;
  action: "save_draft" | "approve_and_sign" | "request_info" | "reject";
  report: DoctorReportInput;
}

export interface DoctorReportActionResponse {
  status: "draft_saved" | "verified" | "needs_info" | "rejected";
  message: string;
  verifiedAt?: string;
  digitalSignatureId?: string;
}

/**
 * Saves draft or submits doctor approval/signature/rejection for a patient case.
 * Never returns a false "verified" confirmation when backend integration is pending.
 * TODO(backend): Coordinate POST /doctor/cases/:id/review with Saniya.
 */
export function useSubmitDoctorCaseAction() {
  const queryClient = useQueryClient();

  return useMutation<
    DoctorReportActionResponse,
    ApiClientError,
    DoctorReportActionPayload
  >({
    mutationFn: async ({ caseId, action, report }) => {
      if (!API_BASE_URL) {
        throw new ApiClientError(
          `Cannot complete "${action.replace("_", " ")}" yet because backend integration is pending (TODO(backend): POST /doctor/cases/${caseId}/review).`,
          503,
        );
      }

      return apiFetch<DoctorReportActionResponse>(
        `/doctor/cases/${encodeURIComponent(caseId)}/review`,
        {
          method: "POST",
          body: JSON.stringify({ action, ...report }),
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

/**
 * Fetches Doctor profile.
 * TODO(backend): Coordinate GET /doctor/profile with Saniya.
 */
export function useDoctorProfile() {
  return useQuery<DoctorProfileData | null, ApiClientError>({
    queryKey: queryKeys.doctor.profile(),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<DoctorProfileData>("/doctor/profile");
      }
      return null;
    },
  });
}

/**
 * Updates Doctor profile.
 * TODO(backend): Coordinate PUT /doctor/profile with Saniya.
 */
export function useUpdateDoctorProfile() {
  const queryClient = useQueryClient();

  return useMutation<
    { message: string },
    ApiClientError,
    DoctorProfileInput
  >({
    mutationFn: async (values) => {
      if (!API_BASE_URL) {
        throw new ApiClientError(
          "Doctor profile changes cannot be saved yet because backend integration is pending (TODO(backend): PUT /doctor/profile).",
          503,
        );
      }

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

/**
 * Fetches Doctor appointments & patient appointment requests.
 * TODO(backend): Coordinate GET /doctor/appointments with Saniya.
 */
export function useDoctorAppointments() {
  return useQuery<DoctorAppointmentItem[], ApiClientError>({
    queryKey: queryKeys.doctor.appointments(),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<DoctorAppointmentItem[]>("/doctor/appointments");
      }
      return [];
    },
  });
}

export interface DoctorAppointmentActionPayload {
  appointmentId: string;
  action: "accept" | "reject" | "reschedule";
  newDate?: string;
  newTimeSlot?: string;
}

/**
 * Updates a patient appointment status (accept, reject, reschedule).
 * TODO(backend): Coordinate PATCH /doctor/appointments/:id with Saniya.
 */
export function useUpdateDoctorAppointment() {
  const queryClient = useQueryClient();

  return useMutation<
    { message: string },
    ApiClientError,
    DoctorAppointmentActionPayload
  >({
    mutationFn: async ({ appointmentId, ...body }) => {
      if (!API_BASE_URL) {
        throw new ApiClientError(
          `Appointment "${body.action}" cannot be confirmed yet because backend integration is pending (TODO(backend): PATCH /doctor/appointments/${appointmentId}).`,
          503,
        );
      }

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

export interface DoctorPersonalAnalysisResponse {
  analysisId: string;
  findings: XrayAnalysisFinding[];
  confidenceLabel?: string;
  heatmapUrl?: string;
}

/**
 * Uploads a doctor's own X-ray for AI preliminary decision support.
 * Never fabricates AI findings or confidence scores when backend is unavailable.
 * TODO(backend): Coordinate POST /doctor/xray-analysis with Saniya.
 */
export function useAnalyzeDoctorXray() {
  return useMutation<DoctorPersonalAnalysisResponse, ApiClientError, File>({
    mutationFn: async (file) => {
      if (!API_BASE_URL) {
        throw new ApiClientError(
          "AI X-ray analysis cannot run yet because backend integration is pending (TODO(backend): POST /doctor/xray-analysis).",
          503,
        );
      }

      const formData = new FormData();
      formData.append("file", file);
      return apiUpload<DoctorPersonalAnalysisResponse>(
        "/doctor/xray-analysis",
        formData,
      );
    },
  });
}

/**
 * Saves the doctor's independent assessment and notes.
 * TODO(backend): Coordinate POST /doctor/xray-analysis/save with Saniya.
 */
export function useSaveDoctorPersonalAnalysis() {
  return useMutation<
    { message: string },
    ApiClientError,
    DoctorPersonalAssessmentInput & { fileName: string; analysisId?: string }
  >({
    mutationFn: async (payload) => {
      if (!API_BASE_URL) {
        throw new ApiClientError(
          "Analysis cannot be saved yet because backend integration is pending (TODO(backend): POST /doctor/xray-analysis/save).",
          503,
        );
      }

      return apiFetch<{ message: string }>("/doctor/xray-analysis/save", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
  });
}

export interface DoctorChatReply {
  assistantMessage: AiChatMessage;
}

/**
 * Sends a Doctor message to the Doctor AI Assistant.
 * TODO(backend): Coordinate POST /doctor/assistant/chat with Saniya.
 */
export function useSendDoctorAiMessage() {
  return useMutation<
    DoctorChatReply,
    ApiClientError,
    { message: string; caseId?: string }
  >({
    mutationFn: async (values) => {
      if (API_BASE_URL) {
        return apiFetch<DoctorChatReply>("/doctor/assistant/chat", {
          method: "POST",
          body: JSON.stringify(values),
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        assistantMessage: {
          id: `doc-assistant-${Date.now()}`,
          sender: "assistant",
          timestamp: new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          }),
          isPlaceholderNotice: true,
          content:
            "Certainly. I have noted your clinical query. Live case-specific summaries and terminology organization will connect to Saniya's backend (TODO(backend): POST /doctor/assistant/chat). Your independent clinical assessment remains the basis for the final report.",
        },
      };
    },
  });
}
