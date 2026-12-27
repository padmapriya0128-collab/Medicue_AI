import { z } from "zod";

export const DOCTOR_SPECIALTY_OPTIONS = [
  { value: "", label: "All Specialties" },
  { value: "pulmonology", label: "Pulmonology" },
  { value: "radiology", label: "Radiology" },
  { value: "general_medicine", label: "General Medicine" },
  { value: "orthopedics", label: "Orthopedics" },
  { value: "dentistry", label: "Dentistry" },
  { value: "cardiology", label: "Cardiology" },
];

export const CONSULTATION_TYPE_OPTIONS = [
  { value: "in_person", label: "In-Person Visit" },
  { value: "teleconsultation", label: "Teleconsultation" },
];

export const appointmentBookingSchema = z.object({
  doctorId: z.string().trim().min(1, "Please select a doctor."),
  appointmentDate: z
    .string()
    .trim()
    .min(1, "Please select an appointment date."),
  timeSlot: z.string().trim().min(1, "Please select an available time slot."),
  consultationType: z.enum(["in_person", "teleconsultation"]),
  reasonForVisit: z
    .string()
    .trim()
    .max(400, "Reason for visit must be 400 characters or fewer.")
    .optional(),
  attachedScanId: z.string().trim().optional(),
});

export const communityRegistrationSchema = z.object({
  programId: z.string().trim().min(1, "Program identifier is required."),
  attendeeName: z
    .string()
    .trim()
    .min(1, "Full name is required.")
    .min(2, "Full name must be at least 2 characters."),
  attendeePhone: z
    .string()
    .trim()
    .min(1, "Phone number is required.")
    .regex(
      /^\+?[0-9\s-]{10,15}$/,
      "Please enter a valid 10 to 15 digit phone number.",
    ),
  attendeeEmail: z
    .string()
    .trim()
    .min(1, "Email address is required.")
    .email("Please enter a valid email address."),
  notes: z
    .string()
    .trim()
    .max(300, "Notes must be 300 characters or fewer.")
    .optional(),
});

export type AppointmentBookingValues = z.infer<
  typeof appointmentBookingSchema
>;
export type CommunityRegistrationValues = z.infer<
  typeof communityRegistrationSchema
>;
