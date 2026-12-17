"use client";

import { useMutation } from "@tanstack/react-query";
import { API_BASE_URL, ApiClientError, apiFetch } from "@/lib/api/client";
import type {
  DoctorForgotPasswordInput,
  DoctorLoginInput,
  DoctorRegisterInput,
} from "@/lib/schemas/doctor";

export interface DoctorAuthResult {
  status: "ready-for-backend" | "authenticated";
  message: string;
}

export interface DoctorLoginPayload extends DoctorLoginInput {
  simulateInvalidCredentials?: boolean;
}

/**
 * Doctor authentication TanStack Query mutations.
 * TODO(backend): Coordinate /doctor/auth/* endpoints with Saniya.
 */
export function useDoctorLogin() {
  return useMutation<DoctorAuthResult, ApiClientError, DoctorLoginPayload>({
    mutationFn: async ({ simulateInvalidCredentials, ...credentials }) => {
      if (simulateInvalidCredentials) {
        await new Promise((resolve) => setTimeout(resolve, 350));
        throw new ApiClientError(
          "Incorrect doctor credentials. Please verify your email and password.",
          401,
        );
      }

      if (API_BASE_URL) {
        return apiFetch<DoctorAuthResult>("/doctor/auth/login", {
          method: "POST",
          body: JSON.stringify(credentials),
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        status: "ready-for-backend",
        message:
          "Doctor credentials validated. Redirecting to Doctor Dashboard (backend authentication pending).",
      };
    },
  });
}

export function useDoctorRegister() {
  return useMutation<DoctorAuthResult, ApiClientError, DoctorRegisterInput>({
    mutationFn: async (values) => {
      if (API_BASE_URL) {
        return apiFetch<DoctorAuthResult>("/doctor/auth/register", {
          method: "POST",
          body: JSON.stringify({
            fullName: values.fullName,
            email: values.email,
            specialty: values.specialty,
            registrationNumber: values.registrationNumber,
            password: values.password,
          }),
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        status: "ready-for-backend",
        message:
          "Doctor registration validated. Account creation will connect to Saniya's backend (TODO(backend)).",
      };
    },
  });
}

export function useDoctorForgotPassword() {
  return useMutation<
    DoctorAuthResult,
    ApiClientError,
    DoctorForgotPasswordInput
  >({
    mutationFn: async (values) => {
      if (API_BASE_URL) {
        return apiFetch<DoctorAuthResult>("/doctor/auth/forgot-password", {
          method: "POST",
          body: JSON.stringify(values),
        });
      }

      await new Promise((resolve) => setTimeout(resolve, 350));
      return {
        status: "ready-for-backend",
        message: `Password reset request validated for ${values.email}. Delivery connects to Saniya's backend (TODO(backend)).`,
      };
    },
  });
}
