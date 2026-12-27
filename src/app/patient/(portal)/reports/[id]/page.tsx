"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import React, { Suspense } from "react";
import { BackButton } from "@/components/layout";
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
  Spinner,
} from "@/components/ui";
import { API_BASE_URL } from "@/lib/api/client";
import { ROUTES } from "@/lib/navigation/routes";
import { usePatientReportDetail } from "@/lib/queries/usePatientRecords";

function PatientReportDetailContent() {
  const params = useParams<{ id: string }>();
  const reportId = params?.id ?? "";
  const {
    data: report,
    isLoading,
    isError,
    error,
    refetch,
  } = usePatientReportDetail(reportId);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Medical Reports"
          fallbackHref={ROUTES.patient.medicalReports}
        />
        <div className="flex items-center gap-2">
          <Badge variant="info">Report ID: {reportId || "N/A"}</Badge>
          {report && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => window.print()}
            >
              Print Summary
            </Button>
          )}
        </div>
      </div>

      {isLoading ? (
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading report details" />
            <span className="font-sans text-sm text-charcoal">
              Loading medical report...
            </span>
          </CardContent>
        </Card>
      ) : isError ? (
        <Alert
          variant="alert"
          title="Failed to Load Report"
          action={
            <Button variant="danger" size="sm" onClick={() => refetch()}>
              Retry
            </Button>
          }
        >
          {error.message}
        </Alert>
      ) : !report ? (
        <Card>
          <CardHeader>
            <p className="font-medical text-xs uppercase tracking-wider text-medical-blue mb-1">
              My Health · Medical Report Detail
            </p>
            <CardTitle>Report Details Unavailable</CardTitle>
            <CardDescription>
              Requested report record: {reportId || "Unspecified"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <EmptyState
              title="No Report Data Returned"
              description="This report could not be retrieved. It may have been removed or you may not have access to it."
              action={
                <div className="flex flex-wrap items-center justify-center gap-2">
                  <Link href={ROUTES.patient.medicalReports}>
                    <Button variant="primary">Return to Medical Reports</Button>
                  </Link>
                  <Link href={ROUTES.patient.reportSimplification}>
                    <Button variant="secondary">
                      Go to Report Simplification
                    </Button>
                  </Link>
                </div>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-6">
          {report.status !== "verified" && (
            <Alert variant="alert" title="Preliminary / Unverified Report">
              This report has not been verified by a doctor. Consult a qualified
              healthcare professional before making medical decisions.
            </Alert>
          )}

          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="font-medical text-xs uppercase tracking-wider text-medical-blue mb-1">
                    {report.sourceType.replace("_", " ")}
                  </p>
                  <CardTitle>{report.title}</CardTitle>
                  <CardDescription>
                    Created: {report.createdAt}
                    {report.verifiedBy
                      ? ` · Verified by ${report.verifiedBy}`
                      : ""}
                    {report.verifiedAt ? ` (${report.verifiedAt})` : ""}
                  </CardDescription>
                </div>
                <Badge
                  variant={
                    report.status === "verified" ? "solid-primary" : "info"
                  }
                >
                  {report.status === "verified"
                    ? "Doctor Verified"
                    : report.status.replace("_", " ")}
                </Badge>
              </div>
            </CardHeader>

            <CardContent className="space-y-5">
              <div className="space-y-1.5">
                <h3 className="font-heading text-sm font-semibold text-charcoal">
                  Report Summary
                </h3>
                <p className="font-sans text-sm text-charcoal leading-relaxed">
                  {report.summary ??
                    "No written summary provided in this record."}
                </p>
              </div>

              {report.keyFindings && report.keyFindings.length > 0 && (
                <div className="space-y-1.5">
                  <h3 className="font-heading text-sm font-semibold text-charcoal">
                    Key Findings
                  </h3>
                  <ul className="list-disc pl-5 space-y-1 font-sans text-sm text-charcoal">
                    {report.keyFindings.map((finding, idx) => (
                      <li key={idx}>{finding}</li>
                    ))}
                  </ul>
                </div>
              )}

              {report.doctorNotes && (
                <div className="rounded-md border border-navy-grey bg-ice-blue/60 p-4 space-y-1">
                  <p className="font-medical text-xs uppercase text-medical-blue">
                    Doctor Review Notes
                  </p>
                  <p className="font-sans text-sm text-charcoal leading-relaxed">
                    {report.doctorNotes}
                  </p>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3 pt-3 border-t border-navy-grey">
                {report.downloadUrl && (
                  <>
                    <a
                      href={`${API_BASE_URL}${report.downloadUrl}?inline=true`}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <Button variant="primary">View PDF</Button>
                    </a>
                    <a
                      href={`${API_BASE_URL}${report.downloadUrl}`}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <Button variant="secondary">Download PDF</Button>
                    </a>
                  </>
                )}
                <Link
                  href={ROUTES.patient.reportSimplificationForReport(
                    report.id,
                  )}
                >
                  <Button variant={report.downloadUrl ? "outline" : "primary"}>
                    Simplify This Report
                  </Button>
                </Link>
                {report.scanId ? (
                  <>
                    <Link href={ROUTES.patient.xrayAnalysisForScan(report.scanId)}>
                      <Button variant="secondary">View Linked X-Ray</Button>
                    </Link>
                    <Link href={ROUTES.patient.aiAssistantForScan(report.scanId)}>
                      <Button variant="outline">Ask AI Assistant</Button>
                    </Link>
                  </>
                ) : (
                  <Link href={ROUTES.patient.aiAssistant}>
                    <Button variant="outline">Ask AI Assistant</Button>
                  </Link>
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

export default function PatientReportDetailPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading report page" />
            <span className="font-sans text-sm text-charcoal">
              Loading report page...
            </span>
          </CardContent>
        </Card>
      }
    >
      <PatientReportDetailContent />
    </Suspense>
  );
}
