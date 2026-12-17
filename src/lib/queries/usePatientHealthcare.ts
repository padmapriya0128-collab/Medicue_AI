"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { API_BASE_URL, ApiClientError, apiFetch } from "@/lib/api/client";
import { queryKeys } from "./queryKeys";
import type {
  CommunityProgram,
  CommunityProgramType,
  DoctorProfile,
  DoctorSummary,
  PatientAppointment,
} from "@/types";
import type {
  AppointmentBookingValues,
  CommunityRegistrationValues,
} from "@/lib/schemas/healthcareCommunity";

export interface DoctorSearchFilters {
  specialty?: string;
  location?: string;
  query?: string;
}

/**
 * Fetches nearby doctors and specialists filtered by specialty, location, or query.
 * TODO(backend): Coordinate GET /patient/doctors with Saniya in Phase 12.
 */
export function usePatientDoctors(filters: DoctorSearchFilters = {}) {
  return useQuery<DoctorSummary[], ApiClientError>({
    queryKey: [...queryKeys.patient.doctors(), filters],
    queryFn: async () => {
      if (API_BASE_URL) {
        const params = new URLSearchParams();
        if (filters.specialty) params.set("specialty", filters.specialty);
        if (filters.location) params.set("location", filters.location);
        if (filters.query) params.set("q", filters.query);
        const qs = params.toString();
        return apiFetch<DoctorSummary[]>(
          `/patient/doctors${qs ? `?${qs}` : ""}`,
        );
      }
      return [];
    },
  });
}

/**
 * Fetches an individual doctor profile and available appointment slots.
 * TODO(backend): Coordinate GET /patient/doctors/:id with Saniya in Phase 12.
 */
export function usePatientDoctorProfile(doctorId: string) {
  return useQuery<DoctorProfile | null, ApiClientError>({
    queryKey: queryKeys.patient.doctorProfile(doctorId),
    enabled: Boolean(doctorId),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<DoctorProfile>(
          `/patient/doctors/${encodeURIComponent(doctorId)}`,
        );
      }
      return null;
    },
  });
}

/**
 * Fetches Patient appointments.
 * TODO(backend): Coordinate GET /patient/appointments with Saniya in Phase 12.
 */
export function usePatientAppointments() {
  return useQuery<PatientAppointment[], ApiClientError>({
    queryKey: queryKeys.patient.appointments(),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<PatientAppointment[]>("/patient/appointments");
      }
      return [];
    },
  });
}

export interface AppointmentBookingResponse {
  status: "pending" | "confirmed";
  message: string;
}

/**
 * Submits a Patient consultation appointment booking request.
 * Never returns a false confirmation while backend integration is pending.
 * TODO(backend): Coordinate POST /patient/appointments with Saniya in Phase 12.
 */
export function useBookPatientAppointment() {
  const queryClient = useQueryClient();

  return useMutation<
    AppointmentBookingResponse,
    ApiClientError,
    AppointmentBookingValues
  >({
    mutationFn: async (values) => {
      if (!API_BASE_URL) {
        throw new ApiClientError(
          "Appointment booking cannot be confirmed yet because backend integration is pending (TODO(backend): POST /patient/appointments).",
          503,
        );
      }

      return apiFetch<AppointmentBookingResponse>("/patient/appointments", {
        method: "POST",
        body: JSON.stringify(values),
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.appointments(),
      });
    },
  });
}

const COMMUNITY_ENDPOINT_MAP: Record<CommunityProgramType, string> = {
  medical_camp: "/patient/community/camps",
  health_workshop: "/patient/community/workshops",
  healthcare_event: "/patient/community/events",
};

/**
 * Fetches Community programs (Medical Camps, Health Workshops, or Healthcare Events).
 * TODO(backend): Coordinate GET /patient/community/{camps|workshops|events} in Phase 12.
 */
export function usePatientCommunityPrograms(type: CommunityProgramType) {
  return useQuery<CommunityProgram[], ApiClientError>({
    queryKey: queryKeys.patient.communityPrograms(type),
    queryFn: async () => {
      if (API_BASE_URL) {
        return apiFetch<CommunityProgram[]>(COMMUNITY_ENDPOINT_MAP[type]);
      }
      return [];
    },
  });
}

export interface CommunityRegistrationResponse {
  status: "registered";
  message: string;
}

/**
 * Submits registration for a Medical Camp, Health Workshop, or Healthcare Event.
 * Never returns a false confirmation while backend integration is pending.
 * TODO(backend): Coordinate POST /patient/community/register in Phase 12.
 */
export function useRegisterCommunityProgram() {
  const queryClient = useQueryClient();

  return useMutation<
    CommunityRegistrationResponse,
    ApiClientError,
    CommunityRegistrationValues
  >({
    mutationFn: async (values) => {
      if (!API_BASE_URL) {
        throw new ApiClientError(
          "Event registration cannot be confirmed yet because backend integration is pending (TODO(backend): POST /patient/community/register).",
          503,
        );
      }

      return apiFetch<CommunityRegistrationResponse>(
        "/patient/community/register",
        {
          method: "POST",
          body: JSON.stringify(values),
        },
      );
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.community(),
      });
    },
  });
}
