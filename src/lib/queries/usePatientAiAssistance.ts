"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { API_BASE_URL, ApiClientError, apiFetch } from "@/lib/api/client";
import { queryKeys } from "./queryKeys";
import type {
  AiChatMessage,
  PatientXrayAnalysis,
  ReportSimplificationResult,
} from "@/types";
import type {
  AiAssistantMessageValues,
  DoctorReviewRequestValues,
  ReportSimplificationValues,
} from "@/lib/schemas/aiAssistance";

/**
 * Fetches AI X-ray analysis & heatmap metadata for a given scan ID.
 * TODO(backend): Coordinate GET /patient/scans/:id/analysis with Saniya in Phase 12.
 */
export function usePatientXrayAnalysis(scanId: string) {
  return useQuery<PatientXrayAnalysis | null, ApiClientError>({
    queryKey: queryKeys.patient.scanAnalysis(scanId),
    enabled: Boolean(scanId),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<PatientXrayAnalysis>(
          `/patient/scans/${encodeURIComponent(scanId)}/analysis`,
        );
      }
      return null;
    },
  });
}

export interface DoctorReviewResponse {
  status: "pending_review" | "ready-for-backend";
  message: string;
}

/**
 * Submits a Doctor Review request for an uploaded/analyzed X-ray scan.
 * TODO(backend): Coordinate POST /patient/scans/:id/request-review in Phase 12.
 */
export function useRequestDoctorReview() {
  const queryClient = useQueryClient();

  return useMutation<
    DoctorReviewResponse,
    ApiClientError,
    DoctorReviewRequestValues
  >({
    mutationFn: async (values) => {
      if (API_BASE_URL) {
        return apiFetch<DoctorReviewResponse>(
          `/patient/scans/${encodeURIComponent(values.scanId)}/request-review`,
          {
            method: "POST",
            body: JSON.stringify({ patientNote: values.patientNote }),
          },
        );
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        status: "pending_review",
        message:
          "Doctor review request state recorded locally. Live submission to a clinician queue will connect to Saniya's backend (TODO(backend)).",
      };
    },
    onSuccess: (_data, variables) => {
      if (API_BASE_URL) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.patient.scanAnalysis(variables.scanId),
        });
        void queryClient.invalidateQueries({
          queryKey: queryKeys.patient.scans(),
        });
        void queryClient.invalidateQueries({
          queryKey: queryKeys.patient.reports(),
        });
      }
    },
  });
}

/**
 * Requests plain-language simplification of medical terminology or a stored report.
 * TODO(backend): Coordinate POST /patient/reports/simplify in Phase 12.
 */
export function useSimplifyMedicalReport() {
  return useMutation<
    ReportSimplificationResult | null,
    ApiClientError,
    ReportSimplificationValues
  >({
    mutationFn: async (values) => {
      if (API_BASE_URL) {
        return apiFetch<ReportSimplificationResult>(
          "/patient/reports/simplify",
          {
            method: "POST",
            body: JSON.stringify(values),
          },
        );
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return null;
    },
  });
}

export interface AiChatReply {
  assistantMessage: AiChatMessage;
}

/**
 * Sends a Patient message to the AI Health Assistant.
 * TODO(backend): Coordinate POST /patient/assistant/chat in Phase 12.
 */
export function useSendAiAssistantMessage() {
  return useMutation<AiChatReply, ApiClientError, AiAssistantMessageValues>({
    mutationFn: async (values) => {
      if (API_BASE_URL) {
        return apiFetch<AiChatReply>("/patient/assistant/chat", {
          method: "POST",
          body: JSON.stringify(values),
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        assistantMessage: {
          id: `assistant-${Date.now()}`,
          sender: "assistant",
          timestamp: new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          }),
          isPlaceholderNotice: true,
          content:
            "Your question was received. Live AI Health Assistant responses based on your actual scan and medical report will connect to Saniya's backend in Phase 12 (TODO(backend)). For clinical symptoms or medical advice, please consult a healthcare professional.",
        },
      };
    },
  });
}
