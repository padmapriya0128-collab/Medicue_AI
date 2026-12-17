# 06. User Workflow

## 1. Initial Role Selection & Authentication (Phases 3–4)

```text
START (/) → Select Patient → Login (/patient/login) → Patient Dashboard (/patient/dashboard)
```

## 2. X-Ray Upload, Comparison & AI Assistance Flow (Phases 6, 8, 9)

```text
Patient Dashboard
  ├── Upload X-Ray (/patient/upload-xray) → X-Ray Analysis (/patient/xray-analysis)
  │     ├── Request Doctor Review → Pending Doctor Review → Verified Report (/patient/reports/[id])
  │     ├── Report Simplification (/patient/report-simplification) → Find Specialists (/patient/find-doctors)
  │     └── AI Health Assistant (/patient/ai-assistant)
  ├── Scan History (/patient/scan-history) → Compare Scans (/patient/compare-scans)
  └── Medical Reports (/patient/reports) → Report Detail (/patient/reports/[id])
```

## 3. Doctor Discovery & Appointments Flow (Phase 11)

```text
Find Doctors (/patient/find-doctors)
  ├── Filter by Specialty / Location / Query
  ├── View Profile (/patient/doctors/[id]) → Select Time Slot
  └── Book Consultation (/patient/appointments?doctorId=...&slot=... or external bookingUrl)
        └── Submit Appointment Request → Track Status (All | Confirmed | Pending | Cancelled)
```

## 4. Community Camps, Workshops & Events Flow (Phase 11)

```text
Community Navigation (Medical Camps | Health Workshops | Healthcare Events)
  ├── Search by Title / Organizer / Location
  └── Register → External Registration Link OR In-App Registration Modal (Validated & Confirmed)
```

## 5. Doctor Workflow (Deferred)

Doctor workflows remain separated and deferred until explicitly approved.
