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
  Spinner,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useDoctorAppointments,
  useDoctorCases,
} from "@/lib/queries/useDoctorPortal";

export default function DoctorDashboardPage() {
  const {
    data: cases = [],
    isLoading: isLoadingCases,
    isError: isCasesError,
    error: casesError,
    refetch: refetchCases,
  } = useDoctorCases();

  const { data: appointments = [], isLoading: isLoadingAppointments } =
    useDoctorAppointments();

  const pendingCount = cases.filter(
    (c) => c.status === "pending_review" || c.status === "in_review",
  ).length;
  const verifiedCount = cases.filter((c) => c.status === "verified").length;
  const pendingAppointments = appointments.filter(
    (a) => a.status === "pending",
  ).length;

  return (
    <div className="space-y-6">
      {/* Doctor Greeting & Primary Case Queue Banner */}
      <section className="rounded-lg border border-navy-grey bg-clinical-white p-6">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
          <div className="space-y-1.5">
            <p className="font-medical text-xs uppercase tracking-wider text-medical-blue">
              Doctor Dashboard
            </p>
            <h1 className="font-heading text-2xl sm:text-3xl font-bold text-charcoal">
              Clinical Review Workspace
            </h1>
            <p className="font-sans text-sm text-charcoal/80">
              Review patient-submitted X-ray scans, inspect AI-assisted
              preliminary findings, prepare verified reports, and manage
              consultation requests.
            </p>
          </div>

          <div className="rounded-lg bg-medical-blue text-clinical-white p-5 sm:min-w-80 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <p className="font-heading text-base font-bold">
                Pending Patient Cases
              </p>
              <p className="font-sans text-xs text-ice-blue mt-0.5">
                Inspect X-Rays, AI Heatmaps &amp; Verify Reports
              </p>
            </div>
            <Link href={ROUTES.doctor.pendingCases}>
              <Button variant="secondary" size="md">
                Open Queue
              </Button>
            </Link>
          </div>
        </div>
      </section>

      {/* Summary Metrics (strictly derived from backend arrays; 0 when empty) */}
      <section className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Pending Cases
            </p>
            <p className="font-heading text-2xl font-bold text-medical-blue mt-1">
              {isLoadingCases ? "—" : pendingCount}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Verified Reports
            </p>
            <p className="font-heading text-2xl font-bold text-charcoal mt-1">
              {isLoadingCases ? "—" : verifiedCount}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Appointment Requests
            </p>
            <p className="font-heading text-2xl font-bold text-charcoal mt-1">
              {isLoadingAppointments ? "—" : pendingAppointments}
            </p>
          </CardContent>
        </Card>
      </section>

      {/* Quick Navigation */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <Link
          href={ROUTES.doctor.pendingCases}
          className="group rounded-lg border border-navy-grey bg-clinical-white p-5 hover:bg-ice-blue/60 hover:border-medical-blue transition-colors duration-150"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-heading text-base font-semibold text-charcoal group-hover:text-medical-blue inline-flex items-center gap-2">
              <Icon name="clipboard-list" size={18} className="text-medical-blue" />
              <span>Pending Cases</span>
            </h2>
            <Badge variant="info">Queue</Badge>
          </div>
          <p className="font-sans text-xs text-charcoal/75 mt-1.5">
            Review uploaded X-rays, compare historical scans, and sign verified
            reports.
          </p>
        </Link>

        <Link
          href={ROUTES.doctor.myXrayAnalysis}
          className="group rounded-lg border border-navy-grey bg-clinical-white p-5 hover:bg-ice-blue/60 hover:border-medical-blue transition-colors duration-150"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-heading text-base font-semibold text-charcoal group-hover:text-medical-blue inline-flex items-center gap-2">
              <Icon name="scan" size={18} className="text-medical-blue" />
              <span>My X-ray Analysis</span>
            </h2>
            <Badge variant="info">Upload</Badge>
          </div>
          <p className="font-sans text-xs text-charcoal/75 mt-1.5">
            Upload your own X-ray scan for AI preliminary decision support and
            notes.
          </p>
        </Link>

        <Link
          href={ROUTES.doctor.aiAssistant}
          className="group rounded-lg border border-navy-grey bg-clinical-white p-5 hover:bg-ice-blue/60 hover:border-medical-blue transition-colors duration-150"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-heading text-base font-semibold text-charcoal group-hover:text-medical-blue inline-flex items-center gap-2">
              <Icon name="message-circle" size={18} className="text-medical-blue" />
              <span>AI Assistant</span>
            </h2>
            <Badge variant="info">Companion</Badge>
          </div>
          <p className="font-sans text-xs text-charcoal/75 mt-1.5">
            Organize clinical notes, summarize preliminary findings, and review
            terms.
          </p>
        </Link>

        <Link
          href={ROUTES.doctor.availability}
          className="group rounded-lg border border-navy-grey bg-clinical-white p-5 hover:bg-ice-blue/60 hover:border-medical-blue transition-colors duration-150"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-heading text-base font-semibold text-charcoal group-hover:text-medical-blue inline-flex items-center gap-2">
              <Icon name="calendar" size={18} className="text-medical-blue" />
              <span>Manage Availability</span>
            </h2>
            <Badge variant="info">Hours</Badge>
          </div>
          <p className="font-sans text-xs text-charcoal/75 mt-1.5">
            Configure weekly working hours, breaks, consultation modes, and
            unavailable dates.
          </p>
        </Link>

        <Link
          href={ROUTES.doctor.appointments}
          className="group rounded-lg border border-navy-grey bg-clinical-white p-5 hover:bg-ice-blue/60 hover:border-medical-blue transition-colors duration-150"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-heading text-base font-semibold text-charcoal group-hover:text-medical-blue inline-flex items-center gap-2">
              <Icon name="calendar" size={18} className="text-medical-blue" />
              <span>Appointments</span>
            </h2>
            <Badge variant="info">Schedule</Badge>
          </div>
          <p className="font-sans text-xs text-charcoal/75 mt-1.5">
            Accept, reject, or reschedule incoming patient consultation
            requests.
          </p>
        </Link>
      </section>

      {/* Pending Cases Preview */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Recent Patient Cases</CardTitle>
              <CardDescription>
                Patient-submitted X-ray scans awaiting clinical review.
              </CardDescription>
            </div>
            <Link href={ROUTES.doctor.pendingCases}>
              <Button variant="outline" size="sm">
                View All Cases
              </Button>
            </Link>
          </div>
        </CardHeader>

        <CardContent>
          {isLoadingCases ? (
            <div className="py-10 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Loading cases" />
              <span className="font-sans text-sm text-charcoal">
                Loading cases...
              </span>
            </div>
          ) : isCasesError ? (
            <Alert
              variant="alert"
              title="Unable to Load Cases"
              action={
                <Button variant="danger" size="sm" onClick={() => refetchCases()}>
                  Retry
                </Button>
              }
            >
              {casesError.message}
            </Alert>
          ) : cases.length === 0 ? (
            <EmptyState
              title="No Patient Cases Loaded Yet"
              description="There are no patient cases assigned to you or available in your queue right now."
              action={
                <Link href={ROUTES.doctor.pendingCases}>
                  <Button variant="primary">Go to Pending Cases</Button>
                </Link>
              }
            />
          ) : (
            <div className="space-y-3">
              {cases.slice(0, 5).map((c) => (
                <div
                  key={c.id}
                  className="rounded-md border border-navy-grey bg-ice-blue/40 p-4 flex flex-wrap items-center justify-between gap-3"
                >
                  <div>
                    <p className="font-sans text-sm font-semibold text-charcoal">
                      {c.scanTitle} · {c.patientName}
                    </p>
                    <p className="font-medical text-xs text-charcoal/70 mt-0.5">
                      Case #{c.id} · Submitted {c.submittedAt}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        c.status === "verified" ? "solid-primary" : "info"
                      }
                    >
                      {c.status.replace("_", " ")}
                    </Badge>
                    <Link href={ROUTES.doctor.caseDetail(c.id)}>
                      <Button variant="primary" size="sm">
                        Review Case
                      </Button>
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
