"use client";

import Link from "next/link";
import React, { useMemo, useState } from "react";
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
  Input,
  Select,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui";
import { API_BASE_URL } from "@/lib/api/client";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useGeneratePatientReport,
  usePatientGeneratedReports,
  usePatientReports,
  usePatientScans,
} from "@/lib/queries/usePatientRecords";
import type { ReportSourceType } from "@/types";

type ReportFilter = "all" | ReportSourceType;

const REPORT_TABS: { value: ReportFilter; label: string }[] = [
  { value: "all", label: "All Reports" },
  { value: "doctor_verified", label: "Doctor Verified" },
  { value: "ai_summary", label: "AI Summaries" },
  { value: "uploaded_report", label: "Uploaded Reports" },
];

export default function PatientMedicalReportsPage() {
  const {
    data: reports = [],
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = usePatientReports();
  const {
    data: generatedReports = [],
    isLoading: isGeneratedLoading,
    isError: isGeneratedError,
    error: generatedError,
    refetch: refetchGenerated,
  } = usePatientGeneratedReports();
  const { data: scans = [] } = usePatientScans();
  const {
    mutateAsync: generateReport,
    isPending: isGenerating,
  } = useGeneratePatientReport();
  const [selectedScanId, setSelectedScanId] = useState("");
  const [generateMessage, setGenerateMessage] = useState<string | null>(null);
  const [generateError, setGenerateError] = useState<string | null>(null);
  const [filter, setFilter] = useState<ReportFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");

  const handleGenerateReport = async () => {
    setGenerateMessage(null);
    setGenerateError(null);
    try {
      const created = await generateReport({
        reportType: "xray_analysis",
        sourceRecordId: selectedScanId || undefined,
      });
      setGenerateMessage(`Generated report "${created.title}".`);
      await refetchGenerated();
    } catch (err) {
      setGenerateError(
        err instanceof Error ? err.message : "Failed to generate report.",
      );
    }
  };

  const filteredReports = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return reports.filter((report) => {
      const matchesSource = filter === "all" || report.sourceType === filter;
      const matchesQuery =
        !query ||
        report.title.toLowerCase().includes(query) ||
        report.id.toLowerCase().includes(query) ||
        (report.verifiedBy?.toLowerCase().includes(query) ?? false);
      return matchesSource && matchesQuery;
    });
  }, [reports, filter, searchQuery]);

  const verifiedCount = reports.filter((r) => r.status === "verified").length;
  const aiSummaryCount = reports.filter(
    (r) => r.sourceType === "ai_summary",
  ).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            isLoading={isFetching && !isLoading}
            loadingText="Refreshing..."
            onClick={() => refetch()}
          >
            Refresh
          </Button>
          <Link href={ROUTES.patient.reportSimplification}>
            <Button variant="outline" size="sm">
              Report Simplification
            </Button>
          </Link>
          <Link href={ROUTES.patient.uploadXray}>
            <Button variant="primary" size="sm">
              Upload Report / X-Ray
            </Button>
          </Link>
        </div>
      </div>

      <div className="space-y-1">
        <p className="font-medical text-xs uppercase tracking-wider text-medical-blue">
          My Health
        </p>
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Medical Reports
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Access uploaded medical documents, AI-assisted summaries, and
          doctor-verified diagnostic reports.
        </p>
      </div>

      {/* Summary Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Total Reports
            </p>
            <p className="font-heading text-2xl font-bold text-charcoal mt-1">
              {reports.length + generatedReports.length}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Doctor Verified
            </p>
            <p className="font-heading text-2xl font-bold text-medical-blue mt-1">
              {verifiedCount}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Generated PDFs / AI
            </p>
            <p className="font-heading text-2xl font-bold text-charcoal mt-1">
              {generatedReports.length + aiSummaryCount}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Generated PDF Reports (ReportLab / X-Ray Analysis Reports) */}
      <Card>
        <CardHeader>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <CardTitle>Generated PDF Reports</CardTitle>
              <CardDescription>
                Structured PDF reports generated from your actual patient
                profile, scan metadata, and stored 18-pathology AI scores.
              </CardDescription>
            </div>
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
              <div className="w-full sm:w-56">
                <Select
                  aria-label="Select scan for report generation"
                  placeholder="All X-ray analyses"
                  options={scans.map((scan) => ({
                    value: scan.id,
                    label: scan.title,
                  }))}
                  value={selectedScanId}
                  onChange={(e) => setSelectedScanId(e.target.value)}
                />
              </div>
              <Button
                type="button"
                variant="primary"
                size="sm"
                isLoading={isGenerating}
                loadingText="Generating..."
                onClick={handleGenerateReport}
              >
                Generate X-Ray Report
              </Button>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {generateMessage && (
            <Alert
              variant="info"
              title="Report Generated"
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setGenerateMessage(null)}
                >
                  Close
                </Button>
              }
            >
              {generateMessage}
            </Alert>
          )}

          {generateError && (
            <Alert
              variant="alert"
              title="Unable to Generate Report"
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setGenerateError(null)}
                >
                  Close
                </Button>
              }
            >
              {generateError}
            </Alert>
          )}

          {isGeneratedLoading ? (
            <div className="py-10 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Loading generated reports" />
              <span className="font-sans text-sm text-charcoal">
                Loading generated PDF reports...
              </span>
            </div>
          ) : isGeneratedError ? (
            <Alert
              variant="alert"
              title="Unable to Load Generated Reports"
              action={
                <Button
                  variant="danger"
                  size="sm"
                  onClick={() => refetchGenerated()}
                >
                  Retry
                </Button>
              }
            >
              {generatedError.message}
            </Alert>
          ) : generatedReports.length === 0 ? (
            <EmptyState
              title="No Generated PDF Reports Yet"
              description="Reports are automatically created when an X-ray AI analysis completes, or you can generate one using the button above."
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Report Title</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {generatedReports.map((report) => {
                  const viewHref = report.downloadUrl
                    ? `${API_BASE_URL}${report.downloadUrl}?inline=true`
                    : null;
                  const downloadHref = report.downloadUrl
                    ? `${API_BASE_URL}${report.downloadUrl}`
                    : null;
                  return (
                    <TableRow key={report.id}>
                      <TableCell className="font-medium">
                        {report.title}
                      </TableCell>
                      <TableCell className="font-medical text-xs">
                        {report.reportType.replace(/_/g, " ")}
                      </TableCell>
                      <TableCell className="font-medical text-xs">
                        {report.generatedAt}
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            report.generationStatus === "completed"
                              ? "solid-primary"
                              : "info"
                          }
                        >
                          {report.generationStatus}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-wrap items-center gap-2">
                          {viewHref && (
                            <a
                              href={viewHref}
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              <Button variant="secondary" size="sm">
                                View PDF
                              </Button>
                            </a>
                          )}
                          {downloadHref && (
                            <a href={downloadHref} download>
                              <Button variant="outline" size="sm">
                                Download PDF
                              </Button>
                            </a>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <CardTitle>Report History</CardTitle>
              <CardDescription>
                Filter by report source or open an individual report for full
                details and simplification.
              </CardDescription>
            </div>

            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
              <div
                role="tablist"
                aria-label="Filter medical reports"
                className="inline-flex flex-wrap rounded-md border border-navy-grey bg-ice-blue/50 p-1 gap-1"
              >
                {REPORT_TABS.map((tab) => {
                  const active = filter === tab.value;
                  return (
                    <button
                      key={tab.value}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setFilter(tab.value)}
                      className={`h-8 px-3 rounded text-xs font-sans font-medium transition-colors duration-150 cursor-pointer ${
                        active
                          ? "bg-medical-blue text-clinical-white"
                          : "text-charcoal hover:bg-clinical-white"
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              <div className="w-full sm:w-56">
                <Input
                  type="search"
                  placeholder="Search reports..."
                  aria-label="Search medical reports"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {isLoading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Loading medical reports" />
              <span className="font-sans text-sm text-charcoal">
                Loading medical reports...
              </span>
            </div>
          ) : isError ? (
            <Alert
              variant="alert"
              title="Unable to Load Medical Reports"
              action={
                <Button variant="danger" size="sm" onClick={() => refetch()}>
                  Retry
                </Button>
              }
            >
              {error.message}
            </Alert>
          ) : filteredReports.length === 0 ? (
            <div className="space-y-4">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Report ID</TableHead>
                    <TableHead>Document Title</TableHead>
                    <TableHead>Source</TableHead>
                    <TableHead>Date</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Action</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow>
                    <TableCell
                      colSpan={6}
                      className="text-center text-charcoal/65 py-6"
                    >
                      No medical reports available to display.
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>

              <EmptyState
                title={
                  reports.length === 0
                    ? "No Medical Reports Available Yet"
                    : "No Matching Reports Found"
                }
                description={
                  reports.length === 0
                    ? "You do not have any medical reports available yet."
                    : "Try clearing your search or switching the source filter."
                }
                action={
                  reports.length === 0 ? (
                    <Link href={ROUTES.patient.uploadXray}>
                      <Button variant="primary">Upload Report or X-Ray</Button>
                    </Link>
                  ) : (
                    <Button
                      variant="outline"
                      onClick={() => {
                        setFilter("all");
                        setSearchQuery("");
                      }}
                    >
                      Reset Filters
                    </Button>
                  )
                }
              />
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Report ID</TableHead>
                  <TableHead>Document Title</TableHead>
                  <TableHead>Source</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredReports.map((report) => (
                  <TableRow key={report.id}>
                    <TableCell className="font-medical text-xs">
                      {report.id}
                    </TableCell>
                    <TableCell className="font-medium">
                      {report.title}
                    </TableCell>
                    <TableCell className="font-medical text-xs">
                      {report.sourceType.replace("_", " ")}
                    </TableCell>
                    <TableCell className="font-medical text-xs">
                      {report.createdAt}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          report.status === "verified"
                            ? "solid-primary"
                            : "info"
                        }
                      >
                        {report.status.replace("_", " ")}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap items-center gap-2">
                        <Link href={ROUTES.patient.reportDetail(report.id)}>
                          <Button variant="secondary" size="sm">
                            Open Report
                          </Button>
                        </Link>
                        <Link
                          href={ROUTES.patient.reportSimplificationForReport(
                            report.id,
                          )}
                        >
                          <Button variant="outline" size="sm">
                            Simplify
                          </Button>
                        </Link>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
