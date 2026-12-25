import { z } from "zod";

export const XRAY_ACCEPTED_MIME_TYPES = [
  "image/png",
  "image/jpeg",
  "application/dicom",
];
export const XRAY_MAX_SIZE_MB = 15;

export const REPORT_ACCEPTED_MIME_TYPES = [
  "application/pdf",
  "image/png",
  "image/jpeg",
];
export const REPORT_MAX_SIZE_MB = 10;

export const SCAN_CATEGORY_OPTIONS = [
  { value: "chest-xray", label: "Chest X-ray" },
  { value: "dental-xray", label: "Dental X-ray" },
  { value: "orthopedic-xray", label: "Orthopedic / Bone X-ray" },
  { value: "other-xray", label: "Other Diagnostic X-ray" },
];

export const patientUploadSchema = z.object({
  uploadMode: z.enum(["xray", "previous-report"]),
  scanCategory: z.string().min(1, "Please select a scan or report category."),
  clinicalNotes: z
    .string()
    .trim()
    .max(500, "Notes must be 500 characters or fewer.")
    .optional(),
});

export type PatientUploadFormValues = z.infer<typeof patientUploadSchema>;
