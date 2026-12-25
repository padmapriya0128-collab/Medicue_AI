"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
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
  Textarea,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import { useSimplifyMedicalReport } from "@/lib/queries/usePatientAiAssistance";
import {
  usePatientGeneratedReports,
  usePatientReports,
} from "@/lib/queries/usePatientRecords";
import {
  reportSimplificationSchema,
  type ReportSimplificationValues,
} from "@/lib/schemas/aiAssistance";
import type { ReportSimplificationResult } from "@/types";

function ReportSimplificationContent() {
  const searchParams = useSearchParams();
  const initialReportId = searchParams.get("reportId") ?? "";

  const {
    data: reports = [],
    isLoading: isLoadingReports,
    isError: isReportsError,
    error: reportsError,
    refetch: refetchReports,
  } = usePatientReports();

  const {
    data: generatedReports = [],
    isLoading: isLoadingGenerated,
    isError: isGeneratedError,
    error: generatedError,
    refetch: refetchGenerated,
  } = usePatientGeneratedReports();

  const simplifyMutation = useSimplifyMedicalReport();
  const [result, setResult] = useState<ReportSimplificationResult | null>(null);
  const [hasRequested, setHasRequested] = useState(false);
  const [lastSubmitted, setLastSubmitted] =
    useState<ReportSimplificationValues | null>(null);
  const [termFilter, setTermFilter] = useState("");
  const [checkedQuestions, setCheckedQuestions] = useState<Record<number, boolean>>({});
  const [successNotice, setSuccessNotice] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors },
  } = useForm<ReportSimplificationValues>({
    resolver: zodResolver(reportSimplificationSchema),
    defaultValues: {
      reportId: initialReportId,
      reportText: "",
    },
  });

  const selectedReportId = watch("reportId");

  const combinedReports = useMemo(() => {
    const items: Array<{
      id: string;
      title: string;
      date: string;
      sourceLabel: string;
    }> = [];
    const seen = new Set<string>();

    for (const r of generatedReports) {
      if (seen.has(r.id)) continue;
      seen.add(r.id);
      items.push({
        id: r.id,
        title: r.title,
        date: r.generatedAt,
        sourceLabel:
          r.reportType === "xray_analysis"
            ? "X-Ray PDF"
            : r.reportType.replace(/_/g, " "),
      });
    }

    for (const r of reports) {
      if (seen.has(r.id)) continue;
      seen.add(r.id);
      items.push({
        id: r.id,
        title: r.title,
        date: r.createdAt,
        sourceLabel: r.sourceType.replace(/_/g, " "),
      });
    }

    return items;
  }, [generatedReports, reports]);

  const reportOptions = useMemo(
    () =>
      combinedReports.map((report) => ({
        value: report.id,
        label: `${report.title} [${report.sourceLabel}] (${report.date.slice(0, 10)})`,
      })),
    [combinedReports],
  );

  const selectedReportMeta = useMemo(
    () => combinedReports.find((r) => r.id === selectedReportId) ?? null,
    [combinedReports, selectedReportId],
  );

  const isLoadingAnyReports = isLoadingReports || isLoadingGenerated;
  const hasAnyReportError = isReportsError || isGeneratedError;

  const filteredTerms = useMemo(() => {
    if (!result?.termBreakdowns) return [];
    const q = termFilter.trim().toLowerCase();
    if (!q) return result.termBreakdowns;
    return result.termBreakdowns.filter(
      (item) =>
        item.term.toLowerCase().includes(q) ||
        item.simpleMeaning.toLowerCase().includes(q) ||
        (item.context?.toLowerCase().includes(q) ?? false),
    );
  }, [result, termFilter]);

  const safeOverviewText = useMemo(() => {
    const raw = result?.simplifiedOverview?.trim() ?? "";
    if (!raw) return "";
    if (raw.startsWith("{") && raw.includes('"simplifiedOverview"')) {
      return "The AI service returned an incomplete structured response that could not be rendered cleanly. Please try clicking Simplify Report again.";
    }
    return raw;
  }, [result]);

  const runSimplification = (values: ReportSimplificationValues) => {
    simplifyMutation.reset();
    setHasRequested(false);
    setSuccessNotice(null);
    setCheckedQuestions({});
    setLastSubmitted(values);
    simplifyMutation.mutate(values, {
      onSuccess: (data) => {
        setResult(data);
        setHasRequested(true);
        setSuccessNotice(
          data?.reportTitle
            ? `Simplified explanation generated for "${data.reportTitle}".`
            : "Simplified explanation generated successfully.",
        );
      },
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="info">AI Assistance</Badge>
          <Link href={ROUTES.patient.medicalReports}>
            <Button variant="outline" size="sm">
              Medical Reports
            </Button>
          </Link>
        </div>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Report Simplification
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Translate technical medical report terminology into clear,
          patient-friendly explanations and prepare questions for your doctor.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Input Form */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Select or Paste Report</CardTitle>
            <CardDescription>
              Choose a stored report or paste medical text you would like
              simplified.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {hasAnyReportError && (
              <Alert
                variant="alert"
                title="Unable to Load Stored Reports"
                action={
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => {
                      void refetchReports();
                      void refetchGenerated();
                    }}
                  >
                    Retry
                  </Button>
                }
              >
                {reportsError?.message || generatedError?.message}
              </Alert>
            )}

            <form
              onSubmit={handleSubmit(runSimplification)}
              noValidate
              className="space-y-4"
            >
              <Select
                label="Stored Medical Report"
                placeholder={
                  isLoadingAnyReports
                    ? "Loading stored reports..."
                    : reportOptions.length > 0
                      ? "Select a medical report"
                      : "No stored reports available yet"
                }
                disabled={
                  isLoadingAnyReports ||
                  reportOptions.length === 0 ||
                  simplifyMutation.isPending
                }
                options={reportOptions}
                error={errors.reportId?.message}
                {...register("reportId")}
              />

              {selectedReportMeta && (
                <div className="rounded-md border border-navy-grey bg-ice-blue/50 px-3 py-2 text-xs">
                  <p className="font-sans font-medium text-charcoal">
                    Selected: {selectedReportMeta.title}
                  </p>
                  <p className="font-medical text-charcoal/70 mt-0.5">
                    {selectedReportMeta.sourceLabel} · {selectedReportMeta.date}
                  </p>
                </div>
              )}

              {successNotice && (
                <Alert
                  variant="info"
                  title="Report Simplified"
                  action={
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => setSuccessNotice(null)}
                    >
                      Close
                    </Button>
                  }
                >
                  {successNotice}
                </Alert>
              )}

              <Textarea
                label="Medical Report Text or Terminology"
                rows={6}
                placeholder="Paste medical terms or report text here..."
                disabled={simplifyMutation.isPending}
                error={errors.reportText?.message}
                {...register("reportText")}
              />

              {simplifyMutation.isError && (
                <Alert
                  variant="alert"
                  title="Simplification Failed"
                  action={
                    lastSubmitted && (
                      <Button
                        type="button"
                        variant="danger"
                        size="sm"
                        onClick={() => runSimplification(lastSubmitted)}
                      >
                        Retry
                      </Button>
                    )
                  }
                >
                  {simplifyMutation.error.message}
                </Alert>
              )}

              <div className="flex items-center justify-between gap-3 pt-2 border-t border-navy-grey">
                <Button
                  type="button"
                  variant="outline"
                  disabled={simplifyMutation.isPending}
                  onClick={() => {
                    reset({ reportId: "", reportText: "" });
                    setResult(null);
                    setHasRequested(false);
                    setLastSubmitted(null);
                    setTermFilter("");
                    setCheckedQuestions({});
                    setSuccessNotice(null);
                    simplifyMutation.reset();
                  }}
                >
                  Clear
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  isLoading={simplifyMutation.isPending}
                  loadingText="Simplifying..."
                >
                  Simplify Report
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Right: Structured 3-Part Simplification Output */}
        <div className="lg:col-span-7 space-y-5">
          <Alert variant="alert" title="Informational Support Only">
            Simplified explanations help you understand medical terms and do not
            replace a confirmed diagnosis from your doctor.
          </Alert>

          {simplifyMutation.isPending ? (
            <Card>
              <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
                <Spinner size="md" label="Simplifying report" />
                <span className="font-sans text-sm text-charcoal">
                  Simplifying medical report terminology...
                </span>
              </CardContent>
            </Card>
          ) : result ? (
            <div className="space-y-5">
              {/* A. Simplified Summary */}
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle>A. Simplified Summary</CardTitle>
                      {result.reportTitle && (
                        <CardDescription>
                          Source: {result.reportTitle}
                          {result.reportDate ? ` (${result.reportDate})` : ""}
                        </CardDescription>
                      )}
                    </div>
                    <Badge variant="info">Plain Language</Badge>
                  </div>
                </CardHeader>
                <CardContent>
                  <p className="font-sans text-sm text-charcoal leading-relaxed rounded-md border border-navy-grey bg-ice-blue/50 p-4">
                    {safeOverviewText || "No simplified summary was returned for this report."}
                  </p>
                </CardContent>
              </Card>

              {/* B. Medical Terms Explained */}
              <Card>
                <CardHeader>
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div>
                      <CardTitle>B. Medical Terms Explained</CardTitle>
                      <CardDescription>
                        Plain-language definitions for clinical and pathology
                        terms in your report.
                      </CardDescription>
                    </div>
                    {result.termBreakdowns.length > 0 && (
                      <div className="w-full sm:w-52">
                        <Input
                          type="search"
                          placeholder="Filter terms..."
                          aria-label="Filter medical terms"
                          value={termFilter}
                          onChange={(e) => setTermFilter(e.target.value)}
                        />
                      </div>
                    )}
                  </div>
                </CardHeader>
                <CardContent>
                  {filteredTerms.length > 0 ? (
                    <dl className="divide-y divide-navy-grey rounded-md border border-navy-grey bg-clinical-white">
                      {filteredTerms.map((item, idx) => (
                        <div key={`${item.term}-${idx}`} className="p-3.5 space-y-1">
                          <dt className="font-medical text-xs font-medium uppercase text-medical-blue">
                            {item.term}
                          </dt>
                          <dd className="font-sans text-sm text-charcoal leading-relaxed">
                            {item.simpleMeaning}
                          </dd>
                          {item.context && (
                            <dd className="font-sans text-xs text-charcoal/75 leading-relaxed">
                              Context: {item.context}
                            </dd>
                          )}
                        </div>
                      ))}
                    </dl>
                  ) : (
                    <p className="font-sans text-sm text-charcoal/75">
                      No matching medical terms found.
                    </p>
                  )}
                </CardContent>
              </Card>

              {/* C. Understanding the Findings */}
              <Card>
                <CardHeader>
                  <CardTitle>C. Understanding the Findings</CardTitle>
                  <CardDescription>
                    Reported doctor or AI analysis findings grouped by
                    individual scan. AI prediction scores are not confirmed
                    findings or diagnoses.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  {result.scanSummaries && result.scanSummaries.length > 0 && (
                    <div className="space-y-3">
                      {result.scanSummaries.map((scan) => {
                        const scoreEntries = Object.entries(scan.scores ?? {});
                        return (
                          <div
                            key={`${scan.scanId}-${scan.analysisId}`}
                            className="rounded-md border border-navy-grey bg-ice-blue/40 p-3.5 space-y-2"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <p className="font-heading text-sm font-semibold text-charcoal">
                                {scan.scanLabel}
                                {scan.scanTitle ? ` – ${scan.scanTitle}` : ""}
                              </p>
                              <Badge
                                variant={
                                  scan.status === "completed" ? "info" : "neutral"
                                }
                              >
                                {scan.status}
                              </Badge>
                            </div>
                            <p className="font-sans text-sm text-charcoal">
                              {scan.highestLabel && scan.highestScore !== null && scan.highestScore !== undefined
                                ? `Highest AI prediction score: ${scan.highestLabel} (${scan.highestScore.toFixed(4)}). This is an AI prediction score, not a confirmed finding.`
                                : scan.observation}
                            </p>
                            {scoreEntries.length > 0 && (
                              <details className="pt-1">
                                <summary className="font-medical text-xs text-medical-blue cursor-pointer select-none">
                                  View all {scoreEntries.length} AI prediction
                                  scores for {scan.scanLabel}
                                </summary>
                                <dl className="mt-2 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-4 gap-y-1.5 rounded border border-navy-grey bg-clinical-white p-3 font-medical text-xs">
                                  {scoreEntries.map(([label, val]) => (
                                    <div
                                      key={label}
                                      className="flex items-center justify-between gap-2"
                                    >
                                      <dt className="text-charcoal/80 truncate">
                                        {label}
                                      </dt>
                                      <dd className="text-charcoal font-medium shrink-0">
                                        {typeof val === "number"
                                          ? val.toFixed(4)
                                          : "Unavailable"}
                                      </dd>
                                    </div>
                                  ))}
                                </dl>
                              </details>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  <p className="font-sans text-sm text-charcoal leading-relaxed">
                    {result.findingsExplanation ??
                      "No separate findings explanation was provided for this report."}
                  </p>
                </CardContent>
              </Card>

              {/* D. Important Observations */}
              <Card>
                <CardHeader>
                  <CardTitle>D. Important Observations</CardTitle>
                  <CardDescription>
                    Patient-friendly observations grouped by scan.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  {result.importantObservations &&
                  result.importantObservations.length > 0 ? (
                    <ul className="list-disc pl-5 space-y-1.5 font-sans text-sm text-charcoal">
                      {result.importantObservations.map((obs, idx) => (
                        <li key={idx} className="leading-relaxed">
                          {obs}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="font-sans text-sm text-charcoal/75">
                      No specific observations were highlighted in the source
                      report.
                    </p>
                  )}

                  {result.scanSummaries && result.scanSummaries.length > 0 && (
                    <details className="rounded-md border border-navy-grey bg-ice-blue/40 p-3.5">
                      <summary className="font-heading text-sm font-semibold text-charcoal cursor-pointer select-none">
                        Technical Analysis Details
                      </summary>
                      <div className="mt-3 space-y-3">
                        {result.scanSummaries.map((scan) => (
                          <dl
                            key={`tech-${scan.scanId}-${scan.analysisId}`}
                            className="grid grid-cols-1 sm:grid-cols-2 gap-2 rounded border border-navy-grey bg-clinical-white p-3 font-medical text-xs"
                          >
                            <div className="sm:col-span-2 font-sans text-xs font-semibold text-medical-blue">
                              {scan.scanLabel}
                              {scan.scanTitle ? ` – ${scan.scanTitle}` : ""}
                            </div>
                            <div>
                              <dt className="text-charcoal/65 uppercase">
                                Scan ID
                              </dt>
                              <dd className="text-charcoal break-all">
                                {scan.scanId}
                              </dd>
                            </div>
                            <div>
                              <dt className="text-charcoal/65 uppercase">
                                Analysis ID
                              </dt>
                              <dd className="text-charcoal break-all">
                                {scan.analysisId}
                              </dd>
                            </div>
                            <div>
                              <dt className="text-charcoal/65 uppercase">
                                Analyzed At
                              </dt>
                              <dd className="text-charcoal">
                                {scan.analyzedAt ?? "Unavailable"}
                              </dd>
                            </div>
                            <div>
                              <dt className="text-charcoal/65 uppercase">
                                Grad-CAM Available
                              </dt>
                              <dd className="text-charcoal">
                                {scan.gradCamAvailable ? "Yes" : "No"}
                              </dd>
                            </div>
                            <div className="sm:col-span-2">
                              <dt className="text-charcoal/65 uppercase">
                                Model Identifier &amp; Version
                              </dt>
                              <dd className="text-charcoal break-all">
                                {scan.modelIdentifier ?? "Unavailable"}
                                {scan.modelVersion
                                  ? ` (v${scan.modelVersion})`
                                  : ""}
                              </dd>
                            </div>
                          </dl>
                        ))}
                      </div>
                    </details>
                  )}
                </CardContent>
              </Card>

              {/* E. Questions to Ask Your Doctor */}
              <Card>
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle>E. Questions to Ask Your Doctor</CardTitle>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => window.print()}
                    >
                      Print Checklist
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  {result.doctorQuestions.length > 0 ? (
                    <ul className="space-y-2 font-sans text-sm text-charcoal">
                      {result.doctorQuestions.map((q, idx) => {
                        const checked = Boolean(checkedQuestions[idx]);
                        return (
                          <li key={idx} className="flex items-start gap-2.5">
                            <input
                              type="checkbox"
                              id={`doctor-q-${idx}`}
                              checked={checked}
                              onChange={() =>
                                setCheckedQuestions((prev) => ({
                                  ...prev,
                                  [idx]: !prev[idx],
                                }))
                              }
                              className="mt-1 h-4 w-4 rounded border-navy-grey text-medical-blue focus:ring-medical-blue cursor-pointer shrink-0"
                            />
                            <label
                              htmlFor={`doctor-q-${idx}`}
                              className={`leading-relaxed cursor-pointer ${
                                checked ? "line-through text-charcoal/55" : ""
                              }`}
                            >
                              {q}
                            </label>
                          </li>
                        );
                      })}
                    </ul>
                  ) : (
                    <p className="font-sans text-sm text-charcoal/75">
                      No discussion prompts included in this report.
                    </p>
                  )}

                  <div className="pt-3 border-t border-navy-grey flex flex-wrap gap-2">
                    <Link href={ROUTES.patient.findDoctors}>
                      <Button variant="primary" size="sm">
                        Find Specialists
                      </Button>
                    </Link>
                    <Link href={ROUTES.patient.aiAssistant}>
                      <Button variant="secondary" size="sm">
                        Ask AI Health Assistant
                      </Button>
                    </Link>
                  </div>
                </CardContent>
              </Card>

              {/* F. Important Disclaimer */}
              <Alert variant="alert" title="F. Important Disclaimer">
                {result.disclaimer ??
                  "This simplification is for educational and informational purposes only. AI model scores are AI predictions and do not establish a diagnosis, disease probability, or treatment plan. All findings must be reviewed by a qualified healthcare professional."}
              </Alert>
            </div>
          ) : (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle>Simplified Explanation &amp; Terms</CardTitle>
                  <Badge variant="neutral">Plain Language</Badge>
                </div>
                <CardDescription>
                  Structured into Simplified Summary, Medical Terminology
                  Explained, and Questions for Your Doctor.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <EmptyState
                  title={
                    hasRequested
                      ? "Simplification Request Validated"
                      : "No Simplified Report Loaded"
                  }
                  description={
                    hasRequested
                      ? "Your report text passed validation. Simplified summaries, medical terminology definitions, and doctor discussion questions will appear here after generation."
                      : "Select a stored report or submit medical report text on the left to view simplified explanations."
                  }
                  action={
                    <div className="flex flex-wrap items-center justify-center gap-2">
                      <Link href={ROUTES.patient.medicalReports}>
                        <Button variant="outline">Browse Medical Reports</Button>
                      </Link>
                      <Link href={ROUTES.patient.aiAssistant}>
                        <Button variant="secondary">
                          Ask AI Health Assistant
                        </Button>
                      </Link>
                    </div>
                  }
                />
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

export default function PatientReportSimplificationPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading report simplification" />
            <span className="font-sans text-sm text-charcoal">
              Loading report simplification...
            </span>
          </CardContent>
        </Card>
      }
    >
      <ReportSimplificationContent />
    </Suspense>
  );
}
