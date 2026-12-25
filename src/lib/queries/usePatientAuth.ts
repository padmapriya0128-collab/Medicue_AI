"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiClientError, apiFetch } from "@/lib/api/client";
import { queryKeys } from "./queryKeys";
import type {
  PatientForgotPasswordInput,
  PatientLoginInput,
  PatientRegisterInput,
} from "@/lib/schemas/auth";

export interface AuthResponse {
  status: string;
  message: string;
}

/**
 * Verifies the patient session by calling GET /patient/auth/me.
 * Returns null when unauthenticated (401/403).
 */
export function usePatientVerifySession() {
  return useQuery<AuthResponse, ApiClientError>({
    queryKey: queryKeys.patient.all,
    queryFn: async () => {
      return apiFetch<AuthResponse>("/patient/auth/me");
    },
    retry: false,
    staleTime: 0,
  });
}

export function usePatientLogin() {
  return useMutation<AuthResponse, ApiClientError, PatientLoginInput>({
    mutationFn: async (credentials) => {
      return apiFetch<AuthResponse>("/patient/auth/login", {
        method: "POST",
        body: JSON.stringify(credentials),
      });
    },
  });
}

export function usePatientRegister() {
  return useMutation<AuthResponse, ApiClientError, PatientRegisterInput>({
    mutationFn: async (values) => {
      return apiFetch<AuthResponse>("/patient/auth/register", {
        method: "POST",
        body: JSON.stringify({
          fullName: values.fullName,
          email: values.email,
          phone: values.phone,
          password: values.password,
          confirmPassword: values.confirmPassword,
        }),
      });
    },
  });
}

export function usePatientForgotPassword() {
  return useMutation<
    AuthResponse,
    ApiClientError,
    PatientForgotPasswordInput
  >({
    mutationFn: async (values) => {
      return apiFetch<AuthResponse>("/patient/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify(values),
      });
    },
  });
}
