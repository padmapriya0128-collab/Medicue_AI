"use client";

import Link from "next/link";
import React from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Icon,
  type IconName,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";

interface CategoryAction {
  label: string;
  description: string;
  href: string;
  icon: IconName;
}

interface DashboardCategory {
  title: string;
  subtitle: string;
  items: CategoryAction[];
}

const QUICK_ACCESS_ITEMS: {
  label: string;
  subtitle: string;
  href: string;
  icon: IconName;
}[] = [
  {
    label: "My Reports",
    subtitle: "AI & verified reports",
    href: ROUTES.patient.medicalReports,
    icon: "file-text",
  },
  {
    label: "Find Doctors",
    subtitle: "Search nearby specialists",
    href: ROUTES.patient.findDoctors,
    icon: "stethoscope",
  },
  {
    label: "AI Assistant",
    subtitle: "Ask health questions",
    href: ROUTES.patient.aiAssistant,
    icon: "message-circle",
  },
  {
    label: "Medical Camps",
    subtitle: "Upcoming community care",
    href: ROUTES.patient.medicalCamps,
    icon: "camp",
  },
];

const PATIENT_CATEGORIES: DashboardCategory[] = [
  {
    title: "My Health",
    subtitle: "Manage your X-rays, historical scans, and medical reports.",
    items: [
      {
        label: "X-ray Upload",
        description: "Upload a new X-ray image or prior medical report.",
        href: ROUTES.patient.uploadXray,
        icon: "upload",
      },
      {
        label: "Scan History",
        description: "View previously uploaded X-rays and timestamps.",
        href: ROUTES.patient.scanHistory,
        icon: "history",
      },
      {
        label: "Compare Scans",
        description: "Compare previous and current scans side by side.",
        href: ROUTES.patient.compareScans,
        icon: "compare",
      },
      {
        label: "Medical Reports",
        description: "Review AI summaries and doctor-verified reports.",
        href: ROUTES.patient.medicalReports,
        icon: "file-text",
      },
    ],
  },
  {
    title: "AI Assistance",
    subtitle: "Understand imaging findings and medical terminology clearly.",
    items: [
      {
        label: "X-ray Analysis",
        description: "Inspect AI-assisted findings and heatmap overlays.",
        href: ROUTES.patient.xrayAnalysis,
        icon: "scan",
      },
      {
        label: "Report Simplification",
        description: "Read complex medical terms in plain language.",
        href: ROUTES.patient.reportSimplification,
        icon: "sparkles",
      },
      {
        label: "AI Health Assistant",
        description: "Ask questions about your scan or general health guidance.",
        href: ROUTES.patient.aiAssistant,
        icon: "message-circle",
      },
    ],
  },
  {
    title: "Healthcare",
    subtitle: "Connect with specialists and manage consultation scheduling.",
    items: [
      {
        label: "Find Doctors",
        description: "Search nearby specialists relevant to your care.",
        href: ROUTES.patient.findDoctors,
        icon: "stethoscope",
      },
      {
        label: "Doctor Profiles",
        description: "Inspect specialist credentials and availability.",
        href: ROUTES.patient.findDoctors,
        icon: "user-circle",
      },
      {
        label: "Appointments",
        description: "Access approved booking and consultation links.",
        href: ROUTES.patient.appointments,
        icon: "calendar",
      },
    ],
  },
  {
    title: "Community",
    subtitle: "Explore local preventive care programs and health sessions.",
    items: [
      {
        label: "Medical Camps",
        description: "Browse nearby screening camps and health drives.",
        href: ROUTES.patient.medicalCamps,
        icon: "camp",
      },
      {
        label: "Health Workshops",
        description: "View educational sessions led by clinicians.",
        href: ROUTES.patient.healthWorkshops,
        icon: "workshop",
      },
      {
        label: "Healthcare Events",
        description: "Check community event schedules and registration.",
        href: ROUTES.patient.healthcareEvents,
        icon: "event",
      },
    ],
  },
];

export default function PatientDashboardPage() {
  return (
    <div className="space-y-6">
      {/* Greeting & Primary Upload X-Ray Banner matching MEDICUE AI.pdf */}
      <section className="rounded-lg border border-navy-grey bg-clinical-white p-6">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
          <div className="space-y-1.5">
            <p className="font-medical text-xs uppercase tracking-wider text-medical-blue">
              Patient Dashboard
            </p>
            <h1 className="font-heading text-2xl sm:text-3xl font-bold text-charcoal">
              Hello, Patient!
            </h1>
            <p className="font-sans text-sm text-charcoal/80">
              Your health is our priority. Upload an X-ray or medical report to
              get clear AI-assisted insights, or explore your care services
              below.
            </p>
          </div>

          <div className="rounded-lg bg-medical-blue text-clinical-white p-5 sm:min-w-80 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <p className="font-heading text-base font-bold">Upload X-Ray</p>
              <p className="font-sans text-xs text-ice-blue mt-0.5">
                Get AI Insights &amp; Report Explanation
              </p>
            </div>
            <Link href={ROUTES.patient.uploadXray}>
              <Button variant="secondary" size="md">
                Upload Now
              </Button>
            </Link>
          </div>
        </div>
      </section>

      {/* Quick Access Grid */}
      <section aria-labelledby="quick-access-heading" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2
            id="quick-access-heading"
            className="font-heading text-lg font-semibold text-charcoal"
          >
            Quick Access
          </h2>
          <span className="font-medical text-xs text-charcoal/70">
            Core Services
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {QUICK_ACCESS_ITEMS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="group rounded-lg border border-navy-grey bg-clinical-white p-4 flex flex-col justify-between gap-2 hover:bg-ice-blue/60 hover:border-medical-blue active:bg-ice-blue focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue transition-colors duration-150"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-heading text-base font-semibold text-charcoal group-hover:text-medical-blue inline-flex items-center gap-2">
                  <Icon name={item.icon} size={18} className="text-medical-blue" />
                  <span>{item.label}</span>
                </span>
                <span
                  aria-hidden="true"
                  className="font-medical text-xs text-medical-blue"
                >
                  Open →
                </span>
              </div>
              <p className="font-sans text-xs text-charcoal/75">
                {item.subtitle}
              </p>
            </Link>
          ))}
        </div>
      </section>

      {/* Four Approved Information Architecture Categories */}
      <section aria-labelledby="categories-heading" className="space-y-3">
        <h2
          id="categories-heading"
          className="font-heading text-lg font-semibold text-charcoal"
        >
          Patient Services
        </h2>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {PATIENT_CATEGORIES.map((category) => (
            <Card key={category.title}>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle>{category.title}</CardTitle>
                  <Badge variant="info">{category.items.length} Services</Badge>
                </div>
                <CardDescription>{category.subtitle}</CardDescription>
              </CardHeader>

              <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {category.items.map((item) => (
                  <Link
                    key={`${category.title}-${item.label}`}
                    href={item.href}
                    className="rounded-md border border-navy-grey bg-ice-blue/40 p-3.5 hover:bg-ice-blue hover:border-medical-blue active:bg-navy-grey/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue transition-colors duration-150 flex flex-col justify-between gap-1.5"
                  >
                    <span className="font-sans text-sm font-semibold text-medical-blue inline-flex items-center gap-2">
                      <Icon name={item.icon} size={16} />
                      <span>{item.label}</span>
                    </span>
                    <span className="font-sans text-xs text-charcoal/80 leading-relaxed">
                      {item.description}
                    </span>
                  </Link>
                ))}
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      {/* Recent Scans & Reports Status (Empty State until Phase 12 Backend) */}
      <section className="space-y-4">
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Recent Scans &amp; Verified Reports</CardTitle>
                <CardDescription>
                  Track your uploaded X-rays, AI analysis status, and
                  doctor-verified reports.
                </CardDescription>
              </div>
              <Link href={ROUTES.patient.scanHistory}>
                <Button variant="outline" size="sm">
                  View Scan History
                </Button>
              </Link>
            </div>
          </CardHeader>

          <CardContent>
            <EmptyState
              title="No Scans or Reports Loaded Yet"
              description="Once you upload an X-ray or connect your patient record to the backend, your scan status and doctor-verified reports will appear here."
              backendNote="TODO(backend): Connect GET /patient/scans and GET /patient/reports via TanStack Query in Phase 12"
              action={
                <Link href={ROUTES.patient.uploadXray}>
                  <Button variant="primary">Upload Your First X-Ray</Button>
                </Link>
              }
            />
          </CardContent>
        </Card>

        <Alert variant="alert" title="Important Medical Disclaimer">
          AI-assisted X-ray analysis and simplified report explanations are
          intended to help you understand healthcare information and do not
          constitute a confirmed medical diagnosis. Always consult a qualified
          healthcare professional.
        </Alert>
      </section>
    </div>
  );
}
