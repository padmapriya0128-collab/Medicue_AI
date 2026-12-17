# 05. Doctor-Side Specifications (Implemented Frontend)

Doctor Side frontend modules are implemented in a separate portal namespace (`/doctor/*`, `DoctorShell`, `DOCTOR_NAV_GROUPS`, `queryKeys.doctor`) isolated from Patient Side navigation and state.

## 1. Doctor Authentication (`/doctor/login`, `/doctor/register`, `/doctor/forgot-password`)

- Shared [DoctorAuthLayout.tsx](file:///c:/Users/Asus/OneDrive/Desktop/MedicueAI_frontend/src/components/doctor/DoctorAuthLayout.tsx) with `#123B70` header and **Change Role** link to `/`.
- **Doctor Login (`/doctor/login`)**: Validates email and password (`doctorLoginSchema`), supports error/loading states, `Test Incorrect Credentials Error` helper, and redirects validated sessions to `/doctor/dashboard`.
- **Doctor Registration (`/doctor/register`)**: Validates Full Name, Email, Specialty, Medical Registration/License Number, Password, and Confirm Password (`doctorRegisterSchema`).
- **Doctor Forgot Password (`/doctor/forgot-password`)**: Validates email (`doctorForgotPasswordSchema`) with loading, success, and **Retry** states.

## 2. Authenticated Doctor Shell ([DoctorShell.tsx](file:///c:/Users/Asus/OneDrive/Desktop/MedicueAI_frontend/src/components/doctor/DoctorShell.tsx))

- `#123B70` `AppHeader` with menu toggle, `BrandLogo`, and interactive Doctor profile/logout dropdown (`Doctor Dashboard`, `Doctor Profile`, `Switch Role`, `Sign Out`).
- Controlled `CollapsibleSidebar` closed by default, displaying only `DOCTOR_NAV_GROUPS` (`Dashboard`, `Pending Cases`, `Appointments`, `Doctor Profile`).

## 3. Doctor Dashboard (`src/app/doctor/(portal)/dashboard/page.tsx`)

- Clinical Review Workspace banner with **Open Queue** CTA (`/doctor/pending-cases`).
- Summary metrics (`Pending Cases`, `Verified Reports`, `Appointment Requests`) derived strictly from backend arrays (`0` when empty).
- Quick navigation cards and **Recent Patient Cases** `EmptyState` (`TODO(backend)` `GET /doctor/cases`).

## 4. Doctor Profile (`src/app/doctor/(portal)/profile/page.tsx`)

- Displays current clinician record (`EmptyState` until backend returns data) and an edit form (`doctorProfileSchema`) for Full Name, Specialty, Qualifications, Years of Experience, Clinic/Hospital, Location, Phone, and Bio (`PUT /doctor/profile`).

## 5. Pending Patient Cases & Case Review (`/doctor/pending-cases`, `/doctor/cases/[id]`)

- **Pending Cases (`/doctor/pending-cases`)**: Status filter tabs (`All Cases`, `Pending Review`, `In Review`, `Needs Info`, `Verified`), search input, **Refresh**, loading/error/retry, and `EmptyState`.
- **Case Detail (`/doctor/cases/[id]`)**:
  - Interactive `XrayViewer` (`Zoom`, `Contrast`, `AI Overlay`, `Invert`, `Measure`, `Compare`).
  - **AI-Generated Preliminary Findings** card with explicit clinical disclaimer, visually separated from **Doctor Report Preparation & Sign-Off**.
  - **Report Preparation & Approval Workflow** (`doctorReportSchema`): `Clinical Findings`, `Observations & Recommendations`, `Additional Doctor Notes`, `Digital Signature Reference (Placeholder)`, **Save Draft**, **Request More Info**, **Reject Case**, and **Approve & Sign** with confirmation `Modal`.
  - Never marks a report as doctor-verified unless confirmed by a real backend response.

## 6. Doctor Appointments (`src/app/doctor/(portal)/appointments/page.tsx`)

- Status filter tabs (`All`, `Pending Requests`, `Confirmed`, `Rescheduled`, `Cancelled`), **Refresh**, `EmptyState`, and **Accept**, **Reschedule** (via `Modal`), and **Reject** actions (`PATCH /doctor/appointments/:id`).
