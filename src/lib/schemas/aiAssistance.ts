import { z } from "zod";

export const doctorReviewRequestSchema = z.object({
  scanId: z.string().trim().min(1, "Please select a scan or load a case first."),
  patientNote: z
    .string()
    .trim()
    .max(500, "Note must be 500 characters or fewer.")
    .optional(),
});

export const reportSimplificationSchema = z.object({
  reportId: z.string().optional(),
  reportText: z
    .string()
    .trim()
    .max(4000, "Report text must be 4000 characters or fewer.")
    .optional(),
}).refine(
  (data) => Boolean(data.reportId?.trim() || data.reportText?.trim()),
  {
    message: "Select an existing report or paste medical report text to simplify.",
    path: ["reportText"],
  },
);

export const aiAssistantMessageSchema = z.object({
  message: z
    .string()
    .trim()
    .min(1, "Please enter a question or message.")
    .max(1000, "Message must be 1000 characters or fewer."),
  scanId: z.string().optional(),
});

export type DoctorReviewRequestValues = z.infer<
  typeof doctorReviewRequestSchema
>;
export type ReportSimplificationValues = z.infer<
  typeof reportSimplificationSchema
>;
export type AiAssistantMessageValues = z.infer<
  typeof aiAssistantMessageSchema
>;
