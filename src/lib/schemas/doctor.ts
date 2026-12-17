import { z } from "zod";

export const doctorLoginSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, "Email address is required.")
    .email("Please enter a valid email address."),
  password: z
    .string()
    .min(1, "Password is required.")
    .min(8, "Password must be at least 8 characters."),
});

export const doctorRegisterSchema = z
  .object({
    fullName: z
      .string()
      .trim()
      .min(1, "Full name is required.")
      .min(2, "Full name must be at least 2 characters."),
    email: z
      .string()
      .trim()
      .min(1, "Email address is required.")
      .email("Please enter a valid email address."),
    specialty: z.string().trim().min(1, "Specialty is required."),
    registrationNumber: z
      .string()
      .trim()
      .min(1, "Medical registration number is required."),
    password: z
      .string()
      .min(1, "Password is required.")
      .min(8, "Password must be at least 8 characters.")
      .regex(
        /^(?=.*[A-Za-z])(?=.*\d).+$/,
        "Password must include at least one letter and one number.",
      ),
    confirmPassword: z.string().min(1, "Please confirm your password."),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match.",
    path: ["confirmPassword"],
  });

export const doctorForgotPasswordSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, "Email address is required.")
    .email("Please enter a valid email address."),
});

export const doctorProfileSchema = z.object({
  fullName: z.string().trim().min(2, "Full name is required."),
  specialty: z.string().trim().min(1, "Specialty is required."),
  qualifications: z.string().trim().min(2, "Qualifications are required."),
  experienceYears: z.coerce
    .number()
    .min(0, "Experience must be 0 or more years.")
    .max(70, "Please enter a valid experience value."),
  clinicOrHospital: z
    .string()
    .trim()
    .min(2, "Clinic or hospital name is required."),
  location: z.string().trim().min(2, "Location is required."),
  phone: z
    .string()
    .trim()
    .regex(
      /^\+?[0-9\s-]{10,15}$/,
      "Please enter a valid 10 to 15 digit phone number.",
    ),
  bio: z
    .string()
    .trim()
    .max(600, "Bio must be 600 characters or fewer.")
    .optional(),
});

export const doctorReportSchema = z.object({
  findings: z
    .string()
    .trim()
    .min(10, "Please enter clinical findings (at least 10 characters).")
    .max(3000, "Findings must be 3000 characters or fewer."),
  observations: z
    .string()
    .trim()
    .min(5, "Please enter clinical observations or recommendations.")
    .max(2000, "Observations must be 2000 characters or fewer."),
  doctorNotes: z
    .string()
    .trim()
    .max(1500, "Notes must be 1500 characters or fewer.")
    .optional(),
  signaturePinOrPassphrase: z
    .string()
    .trim()
    .max(100, "Signature reference must be 100 characters or fewer.")
    .optional(),
});

export const doctorPersonalAssessmentSchema = z.object({
  independentFindings: z
    .string()
    .trim()
    .min(5, "Please enter your independent clinical assessment.")
    .max(3000, "Assessment must be 3000 characters or fewer."),
  personalNotes: z
    .string()
    .trim()
    .max(1500, "Notes must be 1500 characters or fewer.")
    .optional(),
});

export type DoctorLoginInput = z.infer<typeof doctorLoginSchema>;
export type DoctorRegisterInput = z.infer<typeof doctorRegisterSchema>;
export type DoctorForgotPasswordInput = z.infer<
  typeof doctorForgotPasswordSchema
>;
export type DoctorProfileInput = z.infer<typeof doctorProfileSchema>;
export type DoctorReportInput = z.infer<typeof doctorReportSchema>;
export type DoctorPersonalAssessmentInput = z.infer<
  typeof doctorPersonalAssessmentSchema
>;
