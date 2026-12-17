# 04. Patient-Side Specifications

This document records all Patient-Side pages and components implemented across Phases 1–11.

## 1. Entry & Authentication (Phases 3–4)

- **Welcome / Role Selection (`/`)**: Separates Patient (`/patient/login`, `/patient/register`) and Doctor (deferred informational notice).
- **Patient Auth (`/patient/login`, `/patient/register`, `/patient/forgot-password`)**: Shared [AuthLayout.tsx](file:///c:/Users/Asus/OneDrive/Desktop/MedicueAI_frontend/src/components/patient/AuthLayout.tsx) and [PasswordField.tsx](file:///c:/Users/Asus/OneDrive/Desktop/MedicueAI_frontend/src/components/patient/PasswordField.tsx), validating via React Hook Form + Zod and redirecting login to `/patient/dashboard`.
- **Authenticated Patient Shell ([PatientShell.tsx](file:///c:/Users/Asus/OneDrive/Desktop/MedicueAI_frontend/src/components/patient/PatientShell.tsx))**: `#123B70` top header, interactive profile/logout dropdown, and controlled `CollapsibleSidebar` (closed by default).

## 2. Patient Dashboard (`src/app/patient/(portal)/dashboard/page.tsx`)

- Greeting, `#123B70` **Upload X-Ray** CTA banner, **Quick Access** cards, four **Patient Services** categories (`My Health`, `AI Assistance`, `Healthcare`, `Community`), `EmptyState` for recent records, and clinical disclaimer.

## 3. My Health (`upload-xray`, `scan-history`, `compare-scans`, `reports`, `reports/[id]`)

- **X-Ray & Report Upload (`/patient/upload-xray`)**: Dual-mode upload, file validation, `URL.createObjectURL` preview, `Roboto` metadata, progress bar, retry/remove states.
- **Scan History (`/patient/scan-history`)**: Summary metrics, status filter tabs, search, deep links to X-ray Analysis and Compare Scans, `EmptyState`.
- **Compare Scans (`/patient/compare-scans`)**: Baseline vs. Follow-up selection, swap control, synchronized zoom/invert, local preview support, comparison metadata & historical findings panel.
- **Medical Reports (`/patient/reports` & `/patient/reports/[id]`)**: Summary cards, **Refresh**, source filters, verification separation, **Print Summary**, and deep links to Report Simplification and X-Ray Analysis.

## 4. AI Assistance (`xray-analysis`, `report-simplification`, `ai-assistant`)

- **X-Ray Analysis (`/patient/xray-analysis`)**: [XrayViewer.tsx](file:///c:/Users/Asus/OneDrive/Desktop/MedicueAI_frontend/src/components/patient/XrayViewer.tsx) (`Zoom`, `Contrast`, `AI Overlay`, `Invert`, `Measure`, `Compare`, `Load Local Preview`), `Roboto` technical metadata, clinical disclaimer, `EmptyState`, and **Request Doctor Review** workflow.
- **Report Simplification (`/patient/report-simplification`)**: `?reportId=` preselection, pasted report text input, **1. Simplified Summary**, **2. Medical Terminology Explained** (searchable), and **3. Questions to Discuss With Your Doctor**.
- **AI Health Assistant (`/patient/ai-assistant`)**: `#123B70` chat shell with `?scanId=` context, message bubbles, clinical disclaimer, quick-prompt chips, and validated input bar.

## 5. Healthcare (`find-doctors`, `doctors/[id]`, `appointments`)

- **Find Doctors (`/patient/find-doctors`)**:
  - Search by doctor name/clinic, **Specialty** `Select` (`DOCTOR_SPECIALTY_OPTIONS`), and **Location** filter, with **Reset Filters** and **Refresh**.
  - Doctor cards display specialty, experience, qualifications, clinic, location, rating, availability, **View Profile** (`/patient/doctors/[id]`), and **Book Consultation** (external `bookingUrl` or `/patient/appointments?doctorId=`).
  - Uses `Spinner`, `Alert` + **Retry**, and `EmptyState` (`TODO(backend)`).
- **Doctor Profile (`/patient/doctors/[id]`)**:
  - Displays specialist bio, qualifications, experience, hospital/clinic, location, languages, consultation fee label, interactive **Available Time Slots** selection, and **Book Consultation** / external booking link navigation.
- **Appointments (`/patient/appointments`)**:
  - **Book Consultation** form (`appointmentBookingSchema`): specialist selector (`?doctorId=` prefill), preferred date, available time slot (`?slot=` prefill), consultation type (`In-Person Visit` / `Teleconsultation`), optional reason for visit, loading/error/confirmation states.
  - **My Appointments** table with status filter tabs (`All`, `Confirmed`, `Pending`, `Cancelled`), **Refresh**, loading/error/retry, and `EmptyState` (`TODO(backend)`).

## 6. Community (`medical-camps`, `health-workshops`, `healthcare-events`)

- Powered by shared [CommunityProgramDirectory.tsx](file:///c:/Users/Asus/OneDrive/Desktop/MedicueAI_frontend/src/components/patient/CommunityProgramDirectory.tsx):
  - Cross-navigation tabs between **Medical Camps**, **Health Workshops**, and **Healthcare Events**.
  - Search by title/organizer and location filters, **Refresh**, and **Reset Filters**.
  - Program cards displaying organizer, seats info, date, schedule, location, topics, and registration action (external `registrationUrl` or controlled **Registration Modal** validated with `communityRegistrationSchema`).
  - Clean `EmptyState` (`TODO(backend)`) until live community data is connected in Phase 12.
