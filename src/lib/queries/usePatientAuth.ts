"use client";

import { useMutation } from "@tanstack/react-query";
import { API_BASE_URL, ApiClientError, apiFetch } from "@/lib/api/client";
import type {
  PatientForgotPasswordInput,
  PatientLoginInput,
  PatientRegisterInput,
} from "@/lib/schemas/auth";

export interface AuthMutationResult {
  status: "ready-for-backend" | "authenticated";
  message: string;
}

export interface LoginPayload extends PatientLoginInput {
  /** Optional Phase 3 preview flag to verify incorrect-credential UI handling before Phase 12. */
  simulateInvalidCredentials?: boolean;
}

/**
 * Patient authentication TanStack Query mutations.
 *
 * TODO(backend): Replace placeholder branches once Saniya finalizes
 * the authentication endpoints during Phase 12.
 */
export function usePatientLogin() {
  return useMutation<AuthMutationResult, ApiClientError, LoginPayload>({
    mutationFn: async ({ simulateInvalidCredentials, ...credentials }) => {
      if (simulateInvalidCredentials) {
        await new Promise((resolve) => setTimeout(resolve, 350));
        throw new ApiClientError(
          "Incorrect email or password. Please verify your credentials or reset your password.",
          401,
        );
      }

      if (API_BASE_URL) {
        return apiFetch<AuthMutationResult>("/patient/auth/login", {
          method: "POST",
          body: JSON.stringify(credentials),
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        status: "ready-for-backend",
        message:
          "Credentials validated. Redirecting to Patient Dashboard (backend authentication connects in Phase 12).",
      };
    },
  });
}

export function usePatientRegister() {
  return useMutation<AuthMutationResult, ApiClientError, PatientRegisterInput>({
    mutationFn: async (values) => {
      if (API_BASE_URL) {
        return apiFetch<AuthMutationResult>("/patient/auth/register", {
          method: "POST",
          body: JSON.stringify({
            fullName: values.fullName,
            email: values.email,
            phone: values.phone,
            password: values.password,
          }),
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        status: "ready-for-backend",
        message:
          "Registration form validated. Account creation will connect to Saniya's backend in Phase 12.",
      };
    },
  });
}

export function usePatientForgotPassword() {
  return useMutation<
    AuthMutationResult,
    ApiClientError,
    PatientForgotPasswordInput
  >({
    mutationFn: async (values) => {
      if (API_BASE_URL) {
        return apiFetch<AuthMutationResult>("/patient/auth/forgot-password", {
          method: "POST",
          body: JSON.stringify(values),
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        status: "ready-for-backend",
        message: `Password reset request validated for ${values.email}. Delivery will connect to Saniya's backend in Phase 12.`,
      };
    },
  });
}
