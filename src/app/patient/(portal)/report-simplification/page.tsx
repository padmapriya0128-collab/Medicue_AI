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
import { usePatientReports } from "@/lib/queries/usePatientRecords";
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

  const simplifyMutation = useSimplifyMedicalReport();
  const [result, setResult] = useState<ReportSimplificationResult | null>(null);
  const [hasRequested, setHasRequested] = useState(false);
  const [lastSubmitted, setLastSubmitted] =
    useState<ReportSimplificationValues | null>(null);
  const [termFilter, setTermFilter] = useState("");

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ReportSimplificationValues>({
    resolver: zodResolver(reportSimplificationSchema),
    defaultValues: {
      reportId: initialReportId,
      reportText: "",
    },
  });

  const reportOptions = useMemo(
    () =>
      reports.map((report) => ({
        value: report.id,
        label: `${report.title} (${report.createdAt})`,
      })),
    [reports],
  );

  const filteredTerms = useMemo(() => {
    if (!result?.termBreakdowns) return [];
    const q = termFilter.trim().toLowerCase();
    if (!q) return result.termBreakdowns;
    return result.termBreakdowns.filter(
      (item) =>
        item.medicalTerm.toLowerCase().includes(q) ||
        item.plainExplanation.toLowerCase().includes(q),
    );
  }, [result, termFilter]);

  const runSimplification = (values: ReportSimplificationValues) => {
    simplifyMutation.reset();
    setHasRequested(false);
    setLastSubmitted(values);
    simplifyMutation.mutate(values, {
      onSuccess: (data) => {
        setResult(data);
        setHasRequested(true);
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
            {isReportsError && (
              <Alert
                variant="alert"
                title="Unable to Load Stored Reports"
                action={
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => refetchReports()}
                  >
                    Retry
                  </Button>
                }
              >
                {reportsError.message}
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
                  isLoadingReports
                    ? "Loading stored reports..."
                    : reportOptions.length > 0
                      ? "Select a medical report"
                      : "No backend reports loaded"
                }
                disabled={
                  isLoadingReports ||
                  reportOptions.length === 0 ||
                  simplifyMutation.isPending
                }
                options={reportOptions}
                error={errors.reportId?.message}
                {...register("reportId")}
              />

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
              {/* 1. Simplified Summary */}
              <Card>
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle>1. Simplified Summary</CardTitle>
                    <Badge variant="info">Plain Language</Badge>
                  </div>
                </CardHeader>
                <CardContent>
                  <p className="font-sans text-sm text-charcoal leading-relaxed rounded-md border border-navy-grey bg-ice-blue/50 p-4">
                    {result.simplifiedOverview}
                  </p>
                </CardContent>
              </Card>

              {/* 2. Medical Terminology Explanations */}
              <Card>
                <CardHeader>
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div>
                      <CardTitle>2. Medical Terminology Explained</CardTitle>
                      <CardDescription>
                        Plain-language definitions for clinical terms in your
                        report.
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
                      {filteredTerms.map((item) => (
                        <div key={item.medicalTerm} className="p-3.5">
                          <dt className="font-medical text-xs font-medium uppercase text-medical-blue">
                            {item.medicalTerm}
                          </dt>
                          <dd className="font-sans text-sm text-charcoal mt-1 leading-relaxed">
                            {item.plainExplanation}
                          </dd>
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

              {/* 3. Questions to Discuss With Your Doctor */}
              <Card>
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle>
                      3. Questions to Discuss With Your Doctor
                    </CardTitle>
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
                  {result.questionsForDoctor.length > 0 ? (
                    <ol className="list-decimal pl-5 space-y-1.5 font-sans text-sm text-charcoal">
                      {result.questionsForDoctor.map((q, idx) => (
                        <li key={idx} className="leading-relaxed">
                          {q}
                        </li>
                      ))}
                    </ol>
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
                      ? "Your report text passed validation. Simplified summaries, medical terminology definitions, and doctor discussion questions will populate here once connected to Saniya's backend."
                      : "Select a stored report or submit medical report text on the left to view simplified explanations."
                  }
                  backendNote="TODO(backend): Connect POST /patient/reports/simplify in Phase 12"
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
