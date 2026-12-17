# 09. Backend Integration

## Frontend / Backend Responsibility Split

- **Frontend**: UI components, routing, React Hook Form + Zod validation, interactive X-ray viewer controls, TanStack Query state management, cache invalidation, and clinical empty states.
- **Backend (Saniya)**: Authentication, persistent records, file storage, AI X-ray analysis & heatmap images, report simplification, AI assistant responses, doctor directory/appointments, and community program APIs.

## API Client & Environment Configuration

- **Environment Variable**: `NEXT_PUBLIC_API_BASE_URL` (template provided in `.env.example`).
- **JSON Requests (`apiFetch` in `src/lib/api/client.ts`)**:
  - Uses native `fetch` with `credentials: "include"` and `Content-Type: application/json`.
  - Parses JSON error payloads (`message`, `detail`, or `error`) into `ApiClientError(message, status)`.
- **Multipart File Uploads (`apiUpload` in `src/lib/api/client.ts`)**:
  - Uses native `fetch` with `credentials: "include"` and `FormData` (browser sets multipart boundary automatically).
- **Query Keys & Cache Invalidation (`src/lib/queries/queryKeys.ts`)**:
  - Isolated `queryKeys.patient` namespace; mutations (`useUploadPatientScan`, `useRequestDoctorReview`, `useBookPatientAppointment`, `useRegisterCommunityProgram`) invalidate their corresponding TanStack Query caches on success.

## Complete Patient-Side `TODO(backend)` Integration Points

| Hook | Method & Placeholder Path | Purpose |
|---|---|---|
| `usePatientLogin` | `POST /patient/auth/login` | Patient credential verification |
| `usePatientRegister` | `POST /patient/auth/register` | Patient account creation |
| `usePatientForgotPassword` | `POST /patient/auth/forgot-password` | Password reset request |
| `usePatientScans` | `GET /patient/scans` | Fetch `PatientScanRecord[]` |
| `usePatientReports` | `GET /patient/reports` | Fetch `PatientMedicalReport[]` |
| `usePatientReportDetail` | `GET /patient/reports/:id` | Fetch `PatientMedicalReport` detail |
| `useComparePatientScans` | `GET /patient/scans/compare?previous=&current=` | Fetch `ScanComparisonResult` |
| `useUploadPatientScan` | `POST /patient/scans/upload` | `FormData` upload for X-rays & reports |
| `usePatientXrayAnalysis` | `GET /patient/scans/:id/analysis` | Fetch `PatientXrayAnalysis` |
| `useRequestDoctorReview` | `POST /patient/scans/:id/request-review` | Submit scan for doctor verification |
| `useSimplifyMedicalReport` | `POST /patient/reports/simplify` | Fetch `ReportSimplificationResult` |
| `useSendAiAssistantMessage` | `POST /patient/assistant/chat` | Send chat message & receive reply |
| `usePatientDoctors` | `GET /patient/doctors?specialty=&location=&q=` | Search nearby specialists |
| `usePatientDoctorProfile` | `GET /patient/doctors/:id` | Fetch `DoctorProfile` & time slots |
| `usePatientAppointments` | `GET /patient/appointments` | Fetch `PatientAppointment[]` |
| `useBookPatientAppointment` | `POST /patient/appointments` | Submit consultation booking request |
| `usePatientCommunityPrograms` | `GET /patient/community/{camps\|workshops\|events}` | Fetch `CommunityProgram[]` |
| `useRegisterCommunityProgram` | `POST /patient/community/register` | Submit event/camp/workshop registration |

## Complete Doctor-Side `TODO(backend)` Integration Points

| Hook | Method & Placeholder Path | Purpose |
|---|---|---|
| `useDoctorLogin` | `POST /doctor/auth/login` | Doctor credential verification |
| `useDoctorRegister` | `POST /doctor/auth/register` | Doctor account creation |
| `useDoctorForgotPassword` | `POST /doctor/auth/forgot-password` | Doctor password reset request |
| `useDoctorCases` | `GET /doctor/cases` | Fetch `DoctorCaseSummary[]` |
| `useDoctorCaseDetail` | `GET /doctor/cases/:id` | Fetch `DoctorCaseDetail` (scan, AI findings, history) |
| `useSubmitDoctorCaseAction` | `POST /doctor/cases/:id/review` | Save draft, request info, reject, or approve & sign |
| `useDoctorProfile` | `GET /doctor/profile` | Fetch `DoctorProfileData` |
| `useUpdateDoctorProfile` | `PUT /doctor/profile` | Update clinician profile |
| `useDoctorAppointments` | `GET /doctor/appointments` | Fetch `DoctorAppointmentItem[]` |
| `useUpdateDoctorAppointment` | `PATCH /doctor/appointments/:id` | Accept, reject, or reschedule appointment |

## Pre-Backend Behaviour

When `NEXT_PUBLIC_API_BASE_URL` is unset, list and detail queries return `[]` or `null` (rendering `EmptyState` components with zero fabricated medical/doctor/event records), and appointment booking (`useBookPatientAppointment`) and community registration (`useRegisterCommunityProgram`) raise a clear `503 ApiClientError` instead of displaying false confirmation messages.
