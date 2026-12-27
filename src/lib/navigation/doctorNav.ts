import type { NavGroup } from "./patientNav";
import { ROUTES } from "./routes";

/**
 * Approved Doctor Side navigation separated from Patient Side.
 */
export const DOCTOR_NAV_GROUPS: NavGroup[] = [
  {
    title: "Overview",
    items: [
      { label: "Dashboard", href: ROUTES.doctor.dashboard, icon: "dashboard" },
    ],
  },
  {
    title: "Clinical Review",
    items: [
      {
        label: "Pending Cases",
        href: ROUTES.doctor.pendingCases,
        icon: "clipboard-list",
      },
      {
        label: "My X-ray Analysis",
        href: ROUTES.doctor.myXrayAnalysis,
        icon: "scan",
      },
      {
        label: "AI Assistant",
        href: ROUTES.doctor.aiAssistant,
        icon: "message-circle",
      },
    ],
  },
  {
    title: "Schedule & Profile",
    items: [
      {
        label: "Manage Availability",
        href: ROUTES.doctor.availability,
        icon: "calendar",
      },
      {
        label: "Appointments",
        href: ROUTES.doctor.appointments,
        icon: "calendar",
      },
      {
        label: "Doctor Profile",
        href: ROUTES.doctor.profile,
        icon: "user-circle",
      },
    ],
  },
];
