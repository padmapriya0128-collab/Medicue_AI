"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  API_BASE_URL,
  ApiClientError,
  apiDelete,
  apiFetch,
  apiUpload,
} from "@/lib/api/client";
import { queryKeys } from "./queryKeys";
import type {
  PatientMedicalReport,
  PatientScanRecord,
  ScanComparisonResult,
  ScanReviewStatus,
} from "@/types";

export interface UploadScanPayload {
  uploadMode: "xray" | "previous-report";
  scanCategory: string;
  clinicalNotes?: string;
  file: File;
  onProgress?: (percent: number) => void;
}

export interface UploadScanResponse {
  id: string;
  title: string;
  scanCategory: string;
  uploadedAt: string;
  status: string;
  imageUrl?: string;
  resolution?: string;
  processingStatus: string;
}

/**
 * Fetches Patient scan history via GET /patient/scans.
 */
export function usePatientScans() {
  return useQuery<PatientScanRecord[], ApiClientError>({
    queryKey: queryKeys.patient.scans(),
    queryFn: async () => {
      const scans = await apiFetch<PatientScanRecord[]>("/patient/scans");
      return scans.map((s) => ({
        id: s.id,
        title: s.title,
        scanCategory: s.scanCategory || "",
        uploadedAt: s.uploadedAt,
        status: s.status,
        imageUrl: s.imageUrl ? `${API_BASE_URL}${s.imageUrl}` : undefined,
        resolution: s.resolution,
      }));
    },
  });
}

/**
 * Fetches Patient medical reports via GET /patient/reports (medical records router).
 */
export function usePatientReports() {
  return useQuery<PatientMedicalReport[], ApiClientError>({
    queryKey: queryKeys.patient.reports(),
    queryFn: async () => {
      const reports = await apiFetch<PatientMedicalReport[]>("/patient/reports");
      return reports.map((r) => ({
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
      }));
    },
  });
}

/**
 * Fetches single Patient medical report detail by ID via GET /patient/reports/:id.
 */
export function usePatientReportDetail(reportId: string) {
  return useQuery<PatientMedicalReport | null, ApiClientError>({
    queryKey: queryKeys.patient.reportDetail(reportId),
    enabled: Boolean(reportId),
    queryFn: async () => {
      const r = await apiFetch<PatientMedicalReport>(`/patient/reports/${encodeURIComponent(reportId)}`);
      return {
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
        downloadUrl: r.downloadUrl,
        reportType: r.reportType,
        generationStatus: r.generationStatus,
        fileSizeBytes: r.fileSizeBytes,
        pageCount: r.pageCount,
      };
    },
  });
}

/**
 * Uploads an X-ray scan via multipart POST /patient/scans/upload.
 * Backend accepts file and scanCategory form fields.
 */
export function useUploadPatientScan() {
  const queryClient = useQueryClient();

  return useMutation<UploadScanResponse, ApiClientError, UploadScanPayload>({
    mutationFn: async ({ uploadMode: _uploadMode, scanCategory, clinicalNotes, file, onProgress }) => {
      onProgress?.(20);

      const formData = new FormData();
      formData.append("file", file);
      formData.append("scanCategory", scanCategory);
      if (clinicalNotes) {
        formData.append("clinicalNotes", clinicalNotes);
      }

      const result = await apiUpload<UploadScanResponse>(
        "/patient/scans/upload",
        formData,
      );

      onProgress?.(100);
      return result;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.scans(),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.reports(),
      });
    },
  });
}

interface PathologyComparisonBackend {
  label: string;
  baselineScore?: number | null;
  followupScore?: number | null;
  scoreDifference?: number | null;
  baselineDetected?: boolean | null;
  followupDetected?: boolean | null;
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

interface ScanComparisonBackend {
  previousScan: {
    id: string;
    title: string;
    scanCategory?: string | null;
    uploadedAt: string;
    examinationDate?: string | null;
    dateSource?: string;
    dateLabel?: string;
    status: ScanReviewStatus;
    imageUrl?: string | null;
    resolution?: string | null;
    viewType?: string | null;
    analysisId?: string | null;
    analysisStatus?: string | null;
    modelIdentifier?: string | null;
    modelVersion?: string | null;
  };
  currentScan: {
    id: string;
    title: string;
    scanCategory?: string | null;
    uploadedAt: string;
    examinationDate?: string | null;
    dateSource?: string;
    dateLabel?: string;
    status: ScanReviewStatus;
    imageUrl?: string | null;
    resolution?: string | null;
    viewType?: string | null;
    analysisId?: string | null;
    analysisStatus?: string | null;
    modelIdentifier?: string | null;
    modelVersion?: string | null;
  };
  comparisonSummary: string;
  timeSpanLabel?: string | null;
  historicalFindings: string[];
  comparisonStatus?: ScanComparisonResult["comparisonStatus"];
  statusMessage?: string;
  detectionThreshold?: number;
  meaningfulChangeThreshold?: number;
  modelIdentifier?: string | null;
  modelVersion?: string | null;
  disclaimer?: string;
  imageComparison?: {
    performed: boolean;
    method: string;
    reason: string;
  };
  allPathologies?: PathologyComparisonBackend[];
  improvedFindings?: PathologyComparisonBackend[];
  newFindings?: PathologyComparisonBackend[];
  persistentFindings?: PathologyComparisonBackend[];
  worsenedFindings?: PathologyComparisonBackend[];
  noLongerDetectedFindings?: PathologyComparisonBackend[];
  missingPathologies?: string[];
}

function mapPathologyItem(item: PathologyComparisonBackend) {
  return {
    label: item.label,
    baselineScore: item.baselineScore ?? null,
    followupScore: item.followupScore ?? null,
    scoreDifference: item.scoreDifference ?? null,
    baselineDetected: item.baselineDetected ?? null,
    followupDetected: item.followupDetected ?? null,
    direction: item.direction,
    meaningfulChange: item.meaningfulChange,
    category: item.category,
    explanation: item.explanation,
  };
}

/** Fetches scan comparison data via GET /patient/scans/compare. */
export function useComparePatientScans(
  previousScanId: string,
  currentScanId: string,
) {
  return useQuery<ScanComparisonResult | null, ApiClientError>({
    queryKey: queryKeys.patient.scanComparison(previousScanId, currentScanId),
    enabled: Boolean(
      previousScanId && currentScanId && previousScanId !== currentScanId,
    ),
    queryFn: async () => {
      const response = await apiFetch<ScanComparisonBackend>(
        `/patient/scans/compare?baselineId=${encodeURIComponent(
          previousScanId,
        )}&followupId=${encodeURIComponent(currentScanId)}`,
      );
      return {
        previousScan: {
          id: response.previousScan.id,
          title: response.previousScan.title,
          scanCategory: response.previousScan.scanCategory || "",
          uploadedAt: response.previousScan.uploadedAt,
          examinationDate: response.previousScan.examinationDate ?? null,
          dateSource: response.previousScan.dateSource,
          dateLabel: response.previousScan.dateLabel,
          status: response.previousScan.status,
          imageUrl: response.previousScan.imageUrl
            ? `${API_BASE_URL}${response.previousScan.imageUrl}`
            : undefined,
          resolution: response.previousScan.resolution || undefined,
          viewType: response.previousScan.viewType || undefined,
          analysisId: response.previousScan.analysisId ?? null,
          analysisStatus: response.previousScan.analysisStatus ?? null,
          modelIdentifier: response.previousScan.modelIdentifier ?? null,
          modelVersion: response.previousScan.modelVersion ?? null,
        },
        currentScan: {
          id: response.currentScan.id,
          title: response.currentScan.title,
          scanCategory: response.currentScan.scanCategory || "",
          uploadedAt: response.currentScan.uploadedAt,
          examinationDate: response.currentScan.examinationDate ?? null,
          dateSource: response.currentScan.dateSource,
          dateLabel: response.currentScan.dateLabel,
          status: response.currentScan.status,
          imageUrl: response.currentScan.imageUrl
            ? `${API_BASE_URL}${response.currentScan.imageUrl}`
            : undefined,
          resolution: response.currentScan.resolution || undefined,
          viewType: response.currentScan.viewType || undefined,
          analysisId: response.currentScan.analysisId ?? null,
          analysisStatus: response.currentScan.analysisStatus ?? null,
          modelIdentifier: response.currentScan.modelIdentifier ?? null,
          modelVersion: response.currentScan.modelVersion ?? null,
        },
        comparisonSummary: response.comparisonSummary,
        timeSpanLabel: response.timeSpanLabel || undefined,
        historicalFindings: response.historicalFindings,
        comparisonStatus: response.comparisonStatus,
        statusMessage: response.statusMessage,
        detectionThreshold: response.detectionThreshold,
        meaningfulChangeThreshold: response.meaningfulChangeThreshold,
        modelIdentifier: response.modelIdentifier ?? null,
        modelVersion: response.modelVersion ?? null,
        disclaimer: response.disclaimer,
        imageComparison: response.imageComparison,
        allPathologies: (response.allPathologies ?? []).map(mapPathologyItem),
        improvedFindings: (response.improvedFindings ?? []).map(mapPathologyItem),
        newFindings: (response.newFindings ?? []).map(mapPathologyItem),
        persistentFindings: (response.persistentFindings ?? []).map(mapPathologyItem),
        worsenedFindings: (response.worsenedFindings ?? []).map(mapPathologyItem),
        noLongerDetectedFindings: (response.noLongerDetectedFindings ?? []).map(
          mapPathologyItem,
        ),
        missingPathologies: response.missingPathologies ?? [],
      } as ScanComparisonResult;
    },
  });
}

/** Document upload response (matches MedicalDocumentResponse from backend). */
export interface MedicalDocumentItem {
  id: string;
  title: string;
  documentType: string;
  category?: string;
  originalFilename: string;
  fileFormat: string;
  mimeType: string;
  fileSizeBytes: number;
  pageCount?: number;
  processingStatus: string;
  uploadedAt: string;
  ocrStatus?: string;
  ocrAvailable: boolean;
}

/** Upload payload for medical documents. */
export interface UploadDocumentPayload {
  file: File;
  title?: string;
  documentType?: string;
  category?: string;
  onProgress?: (percent: number) => void;
}

/** Uploads a medical document via POST /patient/documents/upload. */
export function useUploadMedicalDocument() {
  const queryClient = useQueryClient();

  return useMutation<MedicalDocumentItem, ApiClientError, UploadDocumentPayload>({
    mutationFn: async ({ file, title, documentType, category, onProgress }) => {
      onProgress?.(20);

      const formData = new FormData();
      formData.append("file", file);
      if (title) formData.append("title", title);
      if (documentType) formData.append("documentType", documentType);
      if (category) formData.append("category", category);

      const result = await apiUpload<MedicalDocumentItem>(
        "/patient/documents/upload",
        formData,
      );

      onProgress?.(100);
      return result;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.all,
      });
    },
  });
}

/** Lists patient medical documents via GET /patient/documents. */
export function usePatientDocuments() {
  return useQuery<MedicalDocumentItem[], ApiClientError>({
    queryKey: [...queryKeys.patient.all, "documents"] as const,
    queryFn: async () => {
      return apiFetch<MedicalDocumentItem[]>("/patient/documents");
    },
  });
}

/** OCR result type from backend. */
export interface OcrResultItem {
  id: string;
  documentId: string;
  scanId?: string;
  status: string;
  engine?: string;
  engineVersion?: string;
  extractedText?: string;
  pageCount?: number;
  processedAt?: string;
  retryCount: number;
  errorMessage?: string;
  available: boolean;
}

/** Requests OCR extraction via POST /patient/documents/{id}/ocr. */
export function useDocumentOCR() {
  const queryClient = useQueryClient();

  return useMutation<OcrResultItem, ApiClientError, { documentId: string; retry?: boolean }>({
    mutationFn: async ({ documentId, retry }) => {
      return apiFetch<OcrResultItem>(
        `/patient/documents/${encodeURIComponent(documentId)}/ocr`,
        {
          method: "POST",
          body: JSON.stringify({ retry: retry ?? false }),
        },
      );
    },
    onSuccess: (_data, _variables) => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.patient.all, "documents"] as const,
      });
    },
  });
}

/** Gets OCR result via GET /patient/documents/{id}/ocr. */
export function useDocumentOCRResult(documentId: string) {
  return useQuery<OcrResultItem | null, ApiClientError>({
    queryKey: [...queryKeys.patient.all, "ocr", documentId] as const,
    enabled: Boolean(documentId),
    queryFn: async () => {
      return apiFetch<OcrResultItem>(
        `/patient/documents/${encodeURIComponent(documentId)}/ocr`,
      );
    },
  });
}

/** OCR engine availability via GET /ocr/engine. */
export interface OcrEngineInfo {
  available: boolean;
  engine?: string;
  version?: string;
  reason?: string;
}

export function useOCREngineStatus() {
  return useQuery<OcrEngineInfo, ApiClientError>({
    queryKey: [...queryKeys.patient.all, "ocr-engine"] as const,
    queryFn: async () => {
      return apiFetch<OcrEngineInfo>("/ocr/engine");
    },
  });
}

/** Generated report type from backend. */
export interface GeneratedReportItem {
  id: string;
  reportType: string;
  title: string;
  sourceRecordType?: string | null;
  sourceRecordId?: string | null;
  documentId?: string | null;
  analysisId?: string | null;
  fileSizeBytes: number;
  pageCount?: number | null;
  generationStatus: string;
  generatedAt: string;
  errorMessage?: string | null;
  downloadUrl?: string | null;
}

/** Report generation request. */
export interface ReportGeneratePayload {
  reportType: string;
  title?: string;
  sourceRecordId?: string;
  sourceRecordType?: string;
}

/** Generates a PDF report via POST /patient/reports/generate. */
export function useGeneratePatientReport() {
  const queryClient = useQueryClient();

  return useMutation<GeneratedReportItem, ApiClientError, ReportGeneratePayload>({
    mutationFn: async (values) => {
      return apiFetch<GeneratedReportItem>("/patient/reports/generate", {
        method: "POST",
        body: JSON.stringify(values),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.reports(),
      });
    },
  });
}

/** Deletes an uploaded X-ray scan via DELETE /patient/scans/:id. */
export function useDeletePatientScan() {
  const queryClient = useQueryClient();

  return useMutation<void, ApiClientError, string>({
    mutationFn: async (scanId: string) => {
      return apiDelete<void>(`/patient/scans/${encodeURIComponent(scanId)}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.scans(),
      });
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.patient.all, "dashboard"] as const,
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.reports(),
      });
    },
  });
}

/** Lists generated reports via GET /patient/generated-reports. */
export function usePatientGeneratedReports() {
  return useQuery<GeneratedReportItem[], ApiClientError>({
    queryKey: [...queryKeys.patient.reports(), "generated"] as const,
    queryFn: async () => {
      return apiFetch<GeneratedReportItem[]>("/patient/generated-reports");
    },
  });
}

/** Deletes a generated report via DELETE /patient/generated-reports/:id. */
export function useDeletePatientReport() {
  const queryClient = useQueryClient();

  return useMutation<void, ApiClientError, string>({
    mutationFn: async (reportId: string) => {
      return apiDelete<void>(
        `/patient/generated-reports/${encodeURIComponent(reportId)}`,
      );
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.reports(),
      });
    },
  });
}

/** Patient dashboard data from GET /patient/dashboard. */
export interface PatientDashboardData {
  profile: {
    id: string;
    fullName: string;
    email: string;
    phone: string;
    role: string;
  };
  scans: Array<{
    id: string;
    title: string;
    scanCategory?: string;
    uploadedAt: string;
    status: string;
    imageUrl?: string;
    resolution?: string;
  }>;
  reports: Array<{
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
  }>;
  appointments: Array<{
    id: string;
    doctorId: string;
    doctorName: string;
    specialty: string;
    date: string;
    timeSlot: string;
    consultationType: string;
    status: string;
    locationOrLink?: string;
  }>;
}

/** Fetches patient dashboard data via GET /patient/dashboard. */
export function usePatientDashboard() {
  return useQuery<PatientDashboardData, ApiClientError>({
    queryKey: [...queryKeys.patient.all, "dashboard"] as const,
    queryFn: async () => {
      return apiFetch<PatientDashboardData>("/patient/dashboard");
    },
  });
}
