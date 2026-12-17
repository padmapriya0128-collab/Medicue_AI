# 07. Frontend Architecture

## Project Structure (Phase 11 Update)

```text
MedicueAI_frontend/
├── docs/
│   ├── 01-project-overview.md
│   ├── 02-technology-stack.md
│   ├── 03-ui-design-system.md
│   ├── 04-patient-side-specifications.md
│   ├── 06-user-workflow.md
│   ├── 07-frontend-architecture.md
│   ├── 08-form-validation.md
│   └── 09-backend-integration.md
├── src/
│   ├── app/
│   │   ├── page.tsx                                  # Role Selection
│   │   └── patient/
│   │       ├── login/page.tsx
│   │       ├── register/page.tsx
│   │       ├── forgot-password/page.tsx
│   │       └── (portal)/
│   │           ├── layout.tsx                        # PatientShell
│   │           ├── dashboard/page.tsx
│   │           ├── upload-xray/page.tsx
│   │           ├── scan-history/page.tsx
│   │           ├── compare-scans/page.tsx
│   │           ├── reports/
│   │           │   ├── page.tsx
│   │           │   └── [id]/page.tsx
│   │           ├── xray-analysis/page.tsx
│   │           ├── report-simplification/page.tsx
│   │           ├── ai-assistant/page.tsx
│   │           ├── find-doctors/page.tsx             # Phase 11 Doctor Search
│   │           ├── doctors/[id]/page.tsx             # Phase 11 Doctor Profile
│   │           ├── appointments/page.tsx             # Phase 11 Booking & Status
│   │           └── community/
│   │               ├── medical-camps/page.tsx        # Phase 11 Medical Camps
│   │               ├── health-workshops/page.tsx     # Phase 11 Health Workshops
│   │               └── healthcare-events/page.tsx    # Phase 11 Healthcare Events
│   ├── components/
│   │   ├── ui/                                       # Reusable clinical primitives
│   │   ├── layout/                                   # AppHeader, CollapsibleSidebar, BackButton
│   │   ├── patient/
│   │   │   ├── AuthLayout.tsx
│   │   │   ├── CommunityProgramDirectory.tsx         # Phase 11 shared Community directory
│   │   │   ├── PasswordField.tsx
│   │   │   ├── PatientShell.tsx
│   │   │   ├── XrayViewer.tsx
│   │   │   └── index.ts
│   │   └── doctor/                                   # Reserved (unimplemented)
│   ├── lib/
│   │   ├── api/client.ts
│   │   ├── auth/patientSession.ts
│   │   ├── queries/
│   │   │   ├── queryKeys.ts
│   │   │   ├── usePatientAuth.ts
│   │   │   ├── usePatientRecords.ts
│   │   │   ├── usePatientAiAssistance.ts
│   │   │   └── usePatientHealthcare.ts               # Phase 11 Healthcare & Community hooks
│   │   ├── schemas/
│   │   │   ├── index.ts
│   │   │   ├── auth.ts
│   │   │   ├── upload.ts
│   │   │   ├── aiAssistance.ts
│   │   │   └── healthcareCommunity.ts                # Phase 11 Booking & Registration schemas
│   │   └── navigation/
│   │       ├── routes.ts
│   │       └── patientNav.ts
│   └── types/index.ts
```
