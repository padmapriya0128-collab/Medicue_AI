# 10. Testing Checklist (Patient Side Frontend)

This checklist covers all implemented Patient Side routes, interactions, validations, and pre-backend states.

## 1. Role Selection & Authentication

- [ ] **`/` (Role Selection)**:
  - [ ] Clicking **Continue to Patient Login** navigates to `/patient/login`.
  - [ ] Clicking **New Patient? Create Account** navigates to `/patient/register`.
  - [ ] Clicking **Continue as Doctor** displays the separated-portal notice without navigating to unimplemented Doctor routes.
- [ ] **`/patient/login`**:
  - [ ] Submitting empty/invalid email or `< 8` char password shows inline Zod errors (`role="alert"`).
  - [ ] **Show / Hide** password toggle works cleanly.
  - [ ] **Test Incorrect Credentials Error** displays `Sign In Failed` alert with **Reset Password** link.
  - [ ] Valid submission saves session and redirects to `/patient/dashboard`.
- [ ] **`/patient/register` & `/patient/forgot-password`**:
  - [ ] Required fields, phone format, password strength, and password match validation work as expected.
  - [ ] **Change Role** in header returns to `/`.

## 2. Patient Shell, Header & Controlled Collapsible Sidebar

- [ ] Sidebar is **closed by default** on initial load across desktop and mobile.
- [ ] Clicking the top-left menu icon opens the sidebar; clicking again, clicking a nav link, clicking Close, pressing `Escape`, or clicking the backdrop closes it.
- [ ] Sidebar displays only approved groups: `Overview`, `My Health`, `AI Assistance`, `Healthcare`, `Community`.
- [ ] Active route is highlighted (`#123B70`); hover states preserve button dimensions.
- [ ] Top-right **Patient Profile** menu opens/closes on click and supports **Patient Dashboard**, **Switch Role** (`/`), and **Sign Out** (`/patient/login`).

## 3. Patient Dashboard (`/patient/dashboard`)

- [ ] `"Hello, Patient!"` greeting and `#123B70` **Upload X-Ray** CTA banner render cleanly (and stack on narrow mobile screens).
- [ ] **Quick Access** cards and all four **Patient Services** categories navigate to their respective routes.
- [ ] **Recent Scans & Verified Reports** renders `EmptyState` (`TODO(backend)`) with zero fabricated records.

## 4. My Health (`/patient/upload-xray`, `scan-history`, `compare-scans`, `reports`, `reports/[id]`)

- [ ] **Upload X-Ray**: Mode tabs switch between X-Ray (`PNG/JPG/JPEG`, max `15 MB`) and Previous Medical Report (`PDF/PNG/JPG/JPEG`, max `10 MB`).
- [ ] Empty (`0 B`), unsupported, and oversized files show inline validation errors and **Retry** / **Remove** controls.
- [ ] Valid image selection displays browser `URL.createObjectURL` preview and `Roboto` metadata.
- [ ] **Test Failure & Retry** displays `Upload Failed` alert with **Retry Upload**.
- [ ] **Scan History**: Filter tabs, search input, `EmptyState`, and links to `View Analysis` / `Compare` work.
- [ ] **Compare Scans**: Baseline/Follow-up selectors prevent identical selection; **Swap**, **Sync Zoom**, **Sync Invert**, **Reset View**, and **Load Local Image** work cleanly.
- [ ] **Medical Reports & Detail (`/patient/reports/[id]`)**: Source filter tabs, **Refresh**, `EmptyState`, `BackButton`, and **Simplify** links work.

## 5. AI Assistance (`/patient/xray-analysis`, `report-simplification`, `ai-assistant`)

- [ ] **X-Ray Analysis**: **Load Local Preview**, **Zoom**, **Contrast**, **Invert**, **AI Overlay**, **Measure** (two-point SVG caliper), **Compare**, and **Reset View** work.
- [ ] Clinical disclaimer (`"AI preliminary finding only..."`) is visible.
- [ ] **Request Doctor Review** transitions status to `Pending Doctor Review`.
- [ ] **Report Simplification**: Empty submit shows Zod validation error; valid text/report displays loading and `EmptyState` (`TODO(backend)`).
- [ ] **AI Health Assistant**: Empty message validation, **Quick Prompt Chips**, **Send**, and **Clear Chat** work.

## 6. Healthcare & Community (`/patient/find-doctors`, `doctors/[id]`, `appointments`, `community/*`)

- [ ] **Find Doctors & Profile (`/patient/doctors/[id]`)**: Specialty/location/search filters, **Reset Filters**, **Refresh**, and `EmptyState` (`TODO(backend)`) render with zero fake doctors.
- [ ] **Appointments**: Required-field Zod validation works; submitting while `NEXT_PUBLIC_API_BASE_URL` is unset shows `Booking Not Submitted` (`503 ApiClientError`) with no false confirmation.
- [ ] **Community (`medical-camps`, `health-workshops`, `healthcare-events`)**: Category tabs, search/location filters, `EmptyState`, and registration modal validation work without false confirmations.

## 7. Build & Quality Verification

- [ ] `npx tsc --noEmit` exits with code `0`.
- [ ] `npm run lint` exits with code `0`.
- [ ] `npm run build` exits with code `0`.
