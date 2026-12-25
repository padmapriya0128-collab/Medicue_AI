"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiClientError, apiFetch } from "@/lib/api/client";
import { queryKeys } from "./queryKeys";
import type {
  DoctorForgotPasswordInput,
  DoctorLoginInput,
  DoctorRegisterInput,
} from "@/lib/schemas/doctor";

export interface AuthResponse {
  status: string;
  message: string;
}

/**
 * Verifies the doctor session by calling GET /doctor/auth/me.
 * Returns null when unauthenticated (401/403).
 */
export function useDoctorVerifySession() {
  return useQuery<AuthResponse, ApiClientError>({
    queryKey: queryKeys.doctor.all,
    queryFn: async () => {
      return apiFetch<AuthResponse>("/doctor/auth/me");
    },
    retry: false,
    staleTime: 0,
  });
}

export function useDoctorLogin() {
  return useMutation<AuthResponse, ApiClientError, DoctorLoginInput>({
    mutationFn: async (credentials) => {
      return apiFetch<AuthResponse>("/doctor/auth/login", {
        method: "POST",
        body: JSON.stringify(credentials),
      });
    },
  });
}

export function useDoctorRegister() {
  return useMutation<AuthResponse, ApiClientError, DoctorRegisterInput>({
    mutationFn: async (values) => {
      return apiFetch<AuthResponse>("/doctor/auth/register", {
        method: "POST",
        body: JSON.stringify({
          fullName: values.fullName,
          email: values.email,
          specialty: values.specialty,
          registrationNumber: values.registrationNumber,
          password: values.password,
        }),
      });
    },
  });
}

export function useDoctorForgotPassword() {
  return useMutation<
    AuthResponse,
    ApiClientError,
    DoctorForgotPasswordInput
  >({
    mutationFn: async (values) => {
      return apiFetch<AuthResponse>("/doctor/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify(values),
      });
    },
  });
}
