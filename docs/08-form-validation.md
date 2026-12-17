# 08. Form Validation

All MediCue AI forms use **React Hook Form** paired with **Zod** (`@hookform/resolvers/zod`).

## Implemented Auth, Upload & AI Assistance Schemas

- `src/lib/schemas/auth.ts`: `patientLoginSchema`, `patientRegisterSchema`, `patientForgotPasswordSchema`.
- `src/lib/schemas/upload.ts` & `FileUploadZone.tsx`: `patientUploadSchema`, MIME/extension/size/empty-file checks.
- `src/lib/schemas/aiAssistance.ts`: `doctorReviewRequestSchema`, `reportSimplificationSchema`, `aiAssistantMessageSchema`.

## Implemented Healthcare & Community Schemas (`src/lib/schemas/healthcareCommunity.ts`)

### 1. `appointmentBookingSchema`

| Field | Rules | Validation Messages |
|---|---|---|
| `doctorId` | Required selection | `"Please select a doctor."` |
| `appointmentDate` | Required date string | `"Please select an appointment date."` |
| `timeSlot` | Required time-slot selection | `"Please select an available time slot."` |
| `consultationType` | `"in_person" \| "teleconsultation"` | Enum constrained via `Select` |
| `reasonForVisit` | Optional, max 400 characters | `"Reason for visit must be 400 characters or fewer."` |

### 2. `communityRegistrationSchema`

| Field | Rules | Validation Messages |
|---|---|---|
| `programId` | Required program ID | `"Program identifier is required."` |
| `attendeeName` | Required (`trim`), min 2 characters | `"Full name is required."`, `"Full name must be at least 2 characters."` |
| `attendeePhone` | Required (`trim`), 10–15 digits regex | `"Phone number is required."`, `"Please enter a valid 10 to 15 digit phone number."` |
| `attendeeEmail` | Required (`trim`), valid email | `"Email address is required."`, `"Please enter a valid email address."` |
| `notes` | Optional, max 300 characters | `"Notes must be 300 characters or fewer."` |
