"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiClientError, apiFetch } from "@/lib/api/client";
import { queryKeys } from "./queryKeys";

export interface PatientProfileData {
  id: string;
  fullName: string;
  email: string;
  phone: string;
  role: string;
}

export interface PatientProfileUpdatePayload {
  fullName: string;
  email: string;
  phone: string;
}

/**
 * Fetches the authenticated patient's profile via GET /patient/profile.
 */
export function usePatientProfile() {
  return useQuery<PatientProfileData, ApiClientError>({
    queryKey: [...queryKeys.patient.all, "profile"] as const,
    queryFn: async () => {
      return apiFetch<PatientProfileData>("/patient/profile");
    },
  });
}

/**
 * Updates the authenticated patient's profile via PUT /patient/profile.
 */
export function useUpdatePatientProfile() {
  const queryClient = useQueryClient();

  return useMutation<
    { message: string },
    ApiClientError,
    PatientProfileUpdatePayload
  >({
    mutationFn: async (values) => {
      return apiFetch<{ message: string }>("/patient/profile", {
        method: "PUT",
        body: JSON.stringify(values),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.patient.all, "profile"] as const,
      });
      void queryClient.invalidateQueries({
        queryKey: [...queryKeys.patient.all, "dashboard"] as const,
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.all,
      });
    },
  });
}
