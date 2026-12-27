"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { API_BASE_URL, apiFetch, apiUpload, ApiClientError } from "@/lib/api/client";
import { queryKeys } from "@/lib/queries/queryKeys";

export interface DoctorUploadPatient {
  id: string;
  fullName: string;
}

export interface DoctorUploadScanResult {
  id: string;
  title: string;
  scanCategory: string | null;
  uploadedAt: string;
  status: string;
  imageUrl: string;
  resolution: string | null;
  processingStatus: string;
  uploadedById: string | null;
  isIndependent: boolean;
}

/**
 * Lists patients the authenticated doctor is authorized to treat (for Option A).
 */
export function useDoctorUploadPatients() {
  return useQuery<DoctorUploadPatient[], ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "upload-patients"] as const,
    queryFn: async () =>
      apiFetch<DoctorUploadPatient[]>("/doctor/upload-patients"),
  });
}

/** Uploads a doctor-side X-ray via POST /doctor/scans/upload. */
export function useDoctorUploadScan() {
  const queryClient = useQueryClient();

  return useMutation<
    DoctorUploadScanResult,
    ApiClientError,
    { file: File; scanCategory: string; patientId?: string; onProgress?: (p: number) => void }
  >({
    mutationFn: async ({ file, scanCategory, patientId, onProgress }) => {
      onProgress?.(20);
      const formData = new FormData();
      formData.append("file", file);
      formData.append("scanCategory", scanCategory);
      if (patientId) {
        formData.append("patientId", patientId);
      }
      const result = await apiUpload<DoctorUploadScanResult>(
        "/doctor/scans/upload",
        formData,
      );
      onProgress?.(100);
      return result;
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "my-scans"] as const,
      });
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.doctor.all, "scans"] as const,
      });
      if (variables.patientId) {
        void queryClient.invalidateQueries({
          queryKey: [...queryKeys.patient.all, "scans"] as const,
        });
      }
    },
  });
}

/** Lists the doctor's independent (no-patient) uploads via GET /doctor/my-scans. */
export function useDoctorMyScans() {
  return useQuery<DoctorUploadScanResult[], ApiClientError>({
    queryKey: [...queryKeys.doctor.all, "my-scans"] as const,
    queryFn: async () => {
      const scans = await apiFetch<DoctorUploadScanResult[]>("/doctor/my-scans");
      return scans.map((scan) => ({
        ...scan,
        imageUrl: scan.imageUrl ? `${API_BASE_URL}${scan.imageUrl}` : scan.imageUrl,
      }));
    },
  });
}
