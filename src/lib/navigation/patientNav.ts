import type { IconName } from "@/components/ui/Icon";
import { ROUTES } from "./routes";

export interface NavItem {
  label: string;
  href: string;
  icon: IconName;
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

/**
 * Approved Patient Side navigation grouped strictly by the Card Sorting
 * and Information Architecture in MEDICUE AI.pdf.
 */
export const PATIENT_NAV_GROUPS: NavGroup[] = [
  {
    title: "Overview",
    items: [
      { label: "Home", href: ROUTES.patient.dashboard, icon: "dashboard" },
    ],
  },
  {
    title: "My Health",
    items: [
      { label: "X-ray Upload", href: ROUTES.patient.uploadXray, icon: "upload" },
      { label: "Scan History", href: ROUTES.patient.scanHistory, icon: "history" },
      { label: "Compare Scans", href: ROUTES.patient.compareScans, icon: "compare" },
      { label: "Medical Reports", href: ROUTES.patient.medicalReports, icon: "file-text" },
    ],
  },
  {
    title: "AI Assistance",
    items: [
      { label: "X-ray Analysis", href: ROUTES.patient.xrayAnalysis, icon: "scan" },
      {
        label: "Report Simplification",
        href: ROUTES.patient.reportSimplification,
        icon: "sparkles",
      },
      {
        label: "AI Health Assistant",
        href: ROUTES.patient.aiAssistant,
        icon: "message-circle",
      },
    ],
  },
  {
    title: "Healthcare",
    items: [
      { label: "Find Doctors", href: ROUTES.patient.findDoctors, icon: "stethoscope" },
      { label: "Appointments", href: ROUTES.patient.appointments, icon: "calendar" },
    ],
  },
  {
    title: "Community",
    items: [
      { label: "Medical Camps", href: ROUTES.patient.medicalCamps, icon: "camp" },
      { label: "Health Workshops", href: ROUTES.patient.healthWorkshops, icon: "workshop" },
      { label: "Healthcare Events", href: ROUTES.patient.healthcareEvents, icon: "event" },
    ],
  },
];
