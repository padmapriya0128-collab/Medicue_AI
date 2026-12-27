"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  API_BASE_URL,
  ApiClientError,
  apiFetch,
} from "@/lib/api/client";
import { queryKeys } from "./queryKeys";
import type {
  PatientXrayAnalysis,
  ReportSimplificationResult,
  XrayAnalysisFinding,
} from "@/types";
import type {
  DoctorReviewRequestValues,
  ReportSimplificationValues,
} from "@/lib/schemas/aiAssistance";

/** Raw backend response for GET /patient/scans/:id/analysis. */
interface RawPatientXrayAnalysis {
  id: string;
  scanId: string;
  modelIdentifier?: string;
  modelVersion?: string;
  status: string;
  predictedClass?: string;
  confidence?: number;
  confidenceValues?: Record<string, number>;
  findings?: string;
  heatmapUrl?: string;
  gradCamAvailable: boolean;
  errorMessage?: string;
  createdAt: string;
  updatedAt: string;
}

/**
 * Fetches AI X-ray analysis & heatmap metadata for a given scan ID via GET /patient/scans/:id/analysis.
 * Also fetches scan detail for title and image URL. Backend returns AIAnalysisResponse; maps to PatientXrayAnalysis.
 * Never fabricates findings: only reports findings when backend status is "completed".
 * Handles model_unavailable, pending, failed, and completed statuses honestly.
 */
export function usePatientXrayAnalysis(scanId: string) {
  return useQuery<PatientXrayAnalysis | null, ApiClientError>({
    queryKey: queryKeys.patient.scanAnalysis(scanId),
    enabled: Boolean(scanId),
    queryFn: async () => {
      const [analysis, scanDetail] = await Promise.all([
        apiFetch<RawPatientXrayAnalysis>(
          `/patient/scans/${encodeURIComponent(scanId)}/analysis`,
        ),
        apiFetch<{ id: string; title: string; imageUrl?: string }>(
          `/patient/scans/${encodeURIComponent(scanId)}`,
        ),
      ]);

      const findings: XrayAnalysisFinding[] = [];
      let doctorReviewStatus: "not_requested" | "pending_review" | "verified" =
        "not_requested";

      if (analysis.status === "completed") {
        // Add all confidence values as individual findings
        const confidenceValues = analysis.confidenceValues || {};
        const entries = Object.entries(confidenceValues);

        if (entries.length > 0) {
          entries.forEach(([label, score]) => {
            if (typeof score === "number" && Number.isFinite(score)) {
              findings.push({
                id: `finding-${analysis.id}-${label}`,
                label,
                description: `${(score * 100).toFixed(1)}%`,
                severity: "info",
              });
            }
          });
        }

        // Keep clinical summary/disclaimer separate from the 18 pathology score rows.
        doctorReviewStatus = "not_requested";
      } else if (analysis.status === "model_unavailable") {
        doctorReviewStatus = "not_requested";
      } else if (analysis.status === "failed") {
        doctorReviewStatus = "not_requested";
      }

      return {
        scanId: analysis.scanId,
        scanTitle: scanDetail.title,
        imageUrl: scanDetail.imageUrl
          ? `${API_BASE_URL}${scanDetail.imageUrl}`
          : undefined,
        heatmapUrl: analysis.heatmapUrl
          ? `${API_BASE_URL}${analysis.heatmapUrl}`
          : undefined,
        findings,
        simplifiedSummary:
          analysis.status === "completed" ? analysis.findings : undefined,
        doctorReviewStatus,
        verifiedReportId: undefined,
        modelIdentifier: analysis.modelIdentifier,
        modelVersion: analysis.modelVersion,
        confidence: analysis.confidence,
        confidenceValues: analysis.confidenceValues,
        gradCamAvailable: analysis.gradCamAvailable,
        errorMessage: analysis.errorMessage,
      } as PatientXrayAnalysis;
    },
  });
}

/** Response for a doctor review request. */
export interface DoctorReviewRequestResponse {
  id: string;
  scanId: string;
  analysisId: string | null;
  patientId: string;
  status: "pending" | "in_review" | "completed" | "rejected" | "cancelled";
  patientNote: string | null;
  doctorId: string | null;
  assignedAt: string | null;
  reviewedById: string | null;
  reviewedAt: string | null;
  findings: string | null;
  observations: string | null;
  createdAt: string;
  updatedAt: string;
}

/**
 * Submits a Doctor Review request via POST /patient/review-requests.
 * The backend validates scan ownership, requires an existing AI analysis,
 * and prevents duplicate active requests for the same scan.
 */
export function useRequestDoctorReview() {
  const queryClient = useQueryClient();

  return useMutation<
    DoctorReviewRequestResponse,
    ApiClientError,
    DoctorReviewRequestValues
  >({
    mutationFn: async ({ scanId, patientNote }) => {
      return apiFetch<DoctorReviewRequestResponse>("/patient/review-requests", {
        method: "POST",
        body: JSON.stringify({ scanId, patientNote }),
      });
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.scanAnalysis(variables.scanId),
      });
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.patient.all, "scan-review-request", variables.scanId] as const,
      });
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.patient.all, "review-requests"] as const,
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.scans(),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.reports(),
      });
    },
  });
}

/**
 * Fetches the latest doctor review request for a scan via
 * GET /patient/scans/:id/review-request. Returns null when none exists.
 */
export function usePatientReviewRequest(scanId: string) {
  return useQuery<DoctorReviewRequestResponse | null, ApiClientError>({
    queryKey: [...queryKeys.patient.all, "scan-review-request", scanId] as const,
    enabled: Boolean(scanId),
    retry: (failureCount, error) => {
      if (error instanceof ApiClientError && error.status === 404) {
        return false;
      }
      return failureCount < 2;
    },
    queryFn: async () => {
      try {
        return await apiFetch<DoctorReviewRequestResponse>(
          `/patient/scans/${encodeURIComponent(scanId)}/review-request`,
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

/**
 * Requests plain-language simplification of a stored report or supplied text
 * via POST /patient/reports/simplify. The source report is not modified.
 */
export function useSimplifyMedicalReport() {
  return useMutation<
    ReportSimplificationResult | null,
    ApiClientError,
    ReportSimplificationValues
  >({
    mutationFn: async ({ reportId, reportText }) => {
      const payload: { reportId?: string; reportText?: string } = {};
      if (reportId?.trim()) payload.reportId = reportId.trim();
      if (reportText?.trim()) payload.reportText = reportText.trim();
      return apiFetch<ReportSimplificationResult>("/patient/reports/simplify", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
  });
}

/** Conversation type from backend. */
export interface AssistantConversationItem {
  id: string;
  title: string;
  messageCount: number;
  createdAt: string;
  updatedAt: string;
}

/** Creates a conversation via POST /patient/assistant/conversations. */
export function useCreatePatientConversation() {
  const queryClient = useQueryClient();

  return useMutation<
    AssistantConversationItem,
    ApiClientError,
    { title?: string }
  >({
    mutationFn: async ({ title }) => {
      return apiFetch<AssistantConversationItem>("/patient/assistant/conversations", {
        method: "POST",
        body: JSON.stringify({ title }),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.all,
      });
    },
  });
}

/** Lists patient conversations via GET /patient/assistant/conversations. */
export function usePatientConversations() {
  return useQuery<AssistantConversationItem[], ApiClientError>({
    queryKey: [...queryKeys.patient.all, "assistant-conversations"] as const,
    queryFn: async () => {
      return apiFetch<AssistantConversationItem[]>("/patient/assistant/conversations");
    },
  });
}

/** Gets conversation detail via GET /patient/assistant/conversations/{id}. */
export interface AssistantConversationDetail {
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
    citations: Array<{
      id: string;
      documentId: string;
      title: string;
      source: string;
      chunkIndex: number;
      relevanceScore: number;
    }>;
    errorMessage?: string;
    createdAt: string;
  }>;
}

export function usePatientConversationDetail(conversationId: string) {
  return useQuery<AssistantConversationDetail | null, ApiClientError>({
    queryKey: [...queryKeys.patient.all, "assistant-conversation", conversationId] as const,
    enabled: Boolean(conversationId),
    queryFn: async () => {
      return apiFetch<AssistantConversationDetail>(
        `/patient/assistant/conversations/${encodeURIComponent(conversationId)}`,
      );
    },
  });
}

/** Send message request. */
export interface SendAiMessagePayload {
  conversationId: string;
  message: string;
}

/** Citation referenced in a patient AI assistant message. */
interface AiCitation {
  id: string;
  documentId: string;
  title: string;
  source: string;
  chunkIndex: number;
  relevanceScore: number;
}

/** Individual message in a patient AI assistant conversation. */
interface AiMessageItem {
  id: string;
  conversationId: string;
  role: string;
  status: string;
  content?: string;
  citations: AiCitation[];
  errorMessage?: string;
  createdAt: string;
}

/** Send message response. */
export interface SendAiMessageResponse {
  conversationId: string;
  userMessage: AiMessageItem;
  assistantMessage: AiMessageItem;
}

/**
 * Sends a Patient message to the AI Health Assistant via POST /patient/assistant/conversations/{id}/messages.
 * Displays honest unavailable states when the LLM provider is not configured.
 */
export function useSendAiAssistantMessage() {
  const queryClient = useQueryClient();

  return useMutation<SendAiMessageResponse, ApiClientError, SendAiMessagePayload>({
    mutationFn: async ({ conversationId, message }) => {
      return apiFetch<SendAiMessageResponse>(
        `/patient/assistant/conversations/${encodeURIComponent(conversationId)}/messages`,
        {
          method: "POST",
          body: JSON.stringify({ content: message }),
        },
      );
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.patient.all, "assistant-conversation", variables.conversationId] as const,
      });
    },
  });
}

/** Lists patient AI analyses via GET /patient/ai-analyses. */
export interface PatientAnalysisItem {
  id: string;
  scanId: string;
  modelIdentifier?: string;
  modelVersion?: string;
  status: string;
  predictedClass?: string;
  confidence?: number;
  findings?: string;
  heatmapUrl?: string;
  gradCamAvailable: boolean;
  errorMessage?: string;
  createdAt: string;
  updatedAt: string;
}

export function usePatientAnalyses() {
  return useQuery<PatientAnalysisItem[], ApiClientError>({
    queryKey: [...queryKeys.patient.all, "ai-analyses"] as const,
    queryFn: async () => {
      return apiFetch<PatientAnalysisItem[]>("/patient/ai-analyses");
    },
  });
}

/** Response for POST /patient/scans/:id/analysis/gradcam. */
export interface GradCamHeatmapResponse {
  scanId: string;
  pathology: string;
  score: number | null;
  targetLayer: string | null;
  heatmapUrl: string;
  gradCamAvailable: boolean;
  disclaimer: string;
}

/**
 * Requests a genuine Grad-CAM heatmap for a specific pathology (or the
 * highest-scoring pathology by default) via POST /patient/scans/:id/analysis/gradcam.
 */
export function useRequestPatientGradCam() {
  const queryClient = useQueryClient();

  return useMutation<
    GradCamHeatmapResponse,
    ApiClientError,
    { scanId: string; pathology?: string }
  >({
    mutationFn: async ({ scanId, pathology }) => {
      const payload = pathology ? { pathology } : {};
      const data = await apiFetch<GradCamHeatmapResponse>(
        `/patient/scans/${encodeURIComponent(scanId)}/analysis/gradcam`,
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
        queryKey: queryKeys.patient.scanAnalysis(variables.scanId),
      });
    },
  });
}

/** View analysis heatmap URL for a scan. */
export function getAnalysisHeatmapUrl(scanId: string, pathology?: string) {
  const base = `${API_BASE_URL}/patient/scans/${encodeURIComponent(scanId)}/analysis/heatmap`;
  return pathology ? `${base}?pathology=${encodeURIComponent(pathology)}` : base;
}
