"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  API_BASE_URL,
  ApiClientError,
  apiFetch,
} from "@/lib/api/client";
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
 */
export function usePatientDoctors(filters: DoctorSearchFilters = {}) {
  return useQuery<DoctorSummary[], ApiClientError>({
    queryKey: [...queryKeys.patient.doctors(), filters],
    queryFn: async () => {
      if (!API_BASE_URL) {
        return [];
      }
      const params = new URLSearchParams();
      if (filters.specialty) params.set("specialty", filters.specialty);
      if (filters.location) params.set("location", filters.location);
      if (filters.query) params.set("q", filters.query);
      const qs = params.toString();
      return apiFetch<DoctorSummary[]>(
        `/patient/doctors${qs ? `?${qs}` : ""}`,
      );
    },
  });
}

/**
 * Fetches an individual doctor profile.
 */
export function usePatientDoctorProfile(doctorId: string) {
  return useQuery<DoctorProfile | null, ApiClientError>({
    queryKey: queryKeys.patient.doctorProfile(doctorId),
    enabled: Boolean(doctorId),
    queryFn: async () => {
      if (!API_BASE_URL) {
        return null;
      }
      return apiFetch<DoctorProfile>(
        `/patient/doctors/${encodeURIComponent(doctorId)}`,
      );
    },
  });
}

/**
 * Fetches Patient appointments via GET /patient/appointments.
 */
export function usePatientAppointments() {
  return useQuery<PatientAppointment[], ApiClientError>({
    queryKey: queryKeys.patient.appointments(),
    queryFn: async () => {
      return apiFetch<PatientAppointment[]>("/patient/appointments");
    },
  });
}

export interface AppointmentBookingResponse {
  status: "pending" | "confirmed";
  message: string;
}

export interface DoctorAvailabilityResponse {
  slots: string[];
  hasSchedule?: boolean;
  timezone?: string;
  message?: string | null;
}

/**
 * Fetches available time slots for a doctor on a specific date via GET /patient/doctors/{doctorId}/availability.
 */
export function useDoctorAvailability(
  doctorId: string,
  date: string,
  consultationType?: string,
) {
  return useQuery<DoctorAvailabilityResponse, ApiClientError>({
    queryKey: [
      ...queryKeys.patient.doctorAvailability(doctorId, date),
      consultationType ?? "all",
    ],
    enabled: Boolean(doctorId && date),
    queryFn: async () => {
      const params = new URLSearchParams();
      params.set("date", date);
      if (consultationType) {
        params.set("consultationType", consultationType);
      }
      return apiFetch<DoctorAvailabilityResponse>(
        `/patient/doctors/${encodeURIComponent(doctorId)}/availability?${params.toString()}`,
      );
    },
  });
}

/**
 * Submits a Patient consultation appointment booking request via POST /patient/appointments.
 */
export function useBookPatientAppointment() {
  const queryClient = useQueryClient();

  return useMutation<
    AppointmentBookingResponse,
    ApiClientError,
    AppointmentBookingValues
  >({
    mutationFn: async (values) => {
      return apiFetch<AppointmentBookingResponse>("/patient/appointments", {
        method: "POST",
        body: JSON.stringify(values),
      });
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.appointments(),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.patient.doctorAvailability(
          variables.doctorId,
          variables.appointmentDate,
        ),
      });
    },
  });
}

const COMMUNITY_ENDPOINT_MAP: Record<CommunityProgramType, string> = {
  medical_camp: "/patient/community/camps",
  health_workshop: "/patient/community/workshops",
  healthcare_event: "/patient/community/events",
};

export interface CommunityProgramFilters {
  q?: string;
  state?: string;
  city?: string;
  mode?: string;
  cost?: string;
  dateFrom?: string;
  dateTo?: string;
  includeExpired?: boolean;
}

/**
 * Fetches Community programs (Medical Camps, Health Workshops, or Healthcare Events).
 */
export function usePatientCommunityPrograms(
  type: CommunityProgramType,
  filters: CommunityProgramFilters = {},
) {
  return useQuery<CommunityProgram[], ApiClientError>({
    queryKey: [...queryKeys.patient.communityPrograms(type), filters],
    queryFn: async () => {
      if (!API_BASE_URL) {
        return [];
      }
      const params = new URLSearchParams();
      if (filters.q?.trim()) params.set("q", filters.q.trim());
      if (filters.state?.trim()) params.set("state", filters.state.trim());
      if (filters.city?.trim()) params.set("city", filters.city.trim());
      if (filters.mode?.trim()) params.set("mode", filters.mode.trim());
      if (filters.cost?.trim()) params.set("cost", filters.cost.trim());
      if (filters.dateFrom?.trim()) params.set("dateFrom", filters.dateFrom.trim());
      if (filters.dateTo?.trim()) params.set("dateTo", filters.dateTo.trim());
      if (filters.includeExpired) params.set("includeExpired", "true");
      const qs = params.toString();
      return apiFetch<CommunityProgram[]>(
        `${COMMUNITY_ENDPOINT_MAP[type]}${qs ? `?${qs}` : ""}`,
      );
    },
  });
}

export interface CommunityRegistrationResponse {
  status: "registered";
  message: string;
}

/**
 * Submits registration for a Medical Camp, Health Workshop, or Healthcare Event.
 */
export function useRegisterCommunityProgram() {
  const queryClient = useQueryClient();

  return useMutation<
    CommunityRegistrationResponse,
    ApiClientError,
    CommunityRegistrationValues
  >({
    mutationFn: async (values) => {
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
