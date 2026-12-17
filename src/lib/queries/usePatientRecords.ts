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
  PatientMedicalReport,
  PatientScanRecord,
  ScanComparisonResult,
} from "@/types";

export interface UploadScanPayload {
  uploadMode: "xray" | "previous-report";
  scanCategory: string;
  clinicalNotes?: string;
  file: File;
  onProgress?: (percent: number) => void;
  /** Pre-backend verification helper to test failed upload & retry UI states. */
  simulateFailure?: boolean;
}

export interface UploadScanResponse {
  status: "ready-for-backend" | "uploaded";
  message: string;
  fileName: string;
  uploadMode: "xray" | "previous-report";
}

/**
 * Fetches Patient scan history.
 * TODO(backend): Coordinate GET /patient/scans with Saniya.
 */
export function usePatientScans() {
  return useQuery<PatientScanRecord[], ApiClientError>({
    queryKey: queryKeys.patient.scans(),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<PatientScanRecord[]>("/patient/scans");
      }
      return [];
    },
  });
}

/**
 * Fetches Patient medical reports.
 * TODO(backend): Coordinate GET /patient/reports with Saniya.
 */
export function usePatientReports() {
  return useQuery<PatientMedicalReport[], ApiClientError>({
    queryKey: queryKeys.patient.reports(),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<PatientMedicalReport[]>("/patient/reports");
      }
      return [];
    },
  });
}

/**
 * Fetches single Patient medical report detail by ID.
 * TODO(backend): Coordinate GET /patient/reports/:id with Saniya.
 */
export function usePatientReportDetail(reportId: string) {
  return useQuery<PatientMedicalReport | null, ApiClientError>({
    queryKey: queryKeys.patient.reportDetail(reportId),
    enabled: Boolean(reportId),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<PatientMedicalReport>(
          `/patient/reports/${encodeURIComponent(reportId)}`,
        );
      }
      return null;
    },
  });
}

/**
 * Fetches scan comparison data when previous and current scan IDs are selected.
 * TODO(backend): Coordinate GET /patient/scans/compare with Saniya.
 */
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
      if (API_BASE_URL) {
        return apiFetch<ScanComparisonResult>(
          `/patient/scans/compare?previous=${encodeURIComponent(previousScanId)}&current=${encodeURIComponent(currentScanId)}`,
        );
      }
      return null;
    },
  });
}

/**
 * Uploads an X-ray scan or previous medical report.
 * TODO(backend): Coordinate multipart/form-data POST /patient/scans/upload with Saniya.
 */
export function useUploadPatientScan() {
  const queryClient = useQueryClient();

  return useMutation<UploadScanResponse, ApiClientError, UploadScanPayload>({
    mutationFn: async ({
      uploadMode,
      scanCategory,
      clinicalNotes,
      file,
      onProgress,
      simulateFailure,
    }) => {
      onProgress?.(20);
      await new Promise((resolve) => setTimeout(resolve, 200));
      onProgress?.(55);
      await new Promise((resolve) => setTimeout(resolve, 200));

      if (simulateFailure) {
        throw new ApiClientError(
          "Upload interrupted before completion. Please verify the file and retry.",
          500,
        );
      }

      if (API_BASE_URL) {
        const formData = new FormData();
        formData.append("file", file);
        formData.append("uploadMode", uploadMode);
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
      }

      onProgress?.(100);
      await new Promise((resolve) => setTimeout(resolve, 150));

      return {
        status: "ready-for-backend",
        fileName: file.name,
        uploadMode,
        message:
          uploadMode === "xray"
            ? `X-ray "${file.name}" validated cleanly. Multipart upload and AI analysis will connect to Saniya's backend (TODO(backend)).`
            : `Medical report "${file.name}" validated cleanly. Document processing will connect to Saniya's backend (TODO(backend)).`,
      };
    },
    onSuccess: () => {
      if (API_BASE_URL) {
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
