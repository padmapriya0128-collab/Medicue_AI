"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { BackButton } from "@/components/layout";
import { XrayViewer } from "@/components/patient";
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
  Select,
  Spinner,
  Textarea,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  usePatientXrayAnalysis,
  useRequestDoctorReview,
  useRequestPatientGradCam,
  usePatientReviewRequest,
  type GradCamHeatmapResponse,
} from "@/lib/queries/usePatientAiAssistance";
import { usePatientScans } from "@/lib/queries/usePatientRecords";
import {
  doctorReviewRequestSchema,
  type DoctorReviewRequestValues,
} from "@/lib/schemas/aiAssistance";

function PatientXrayAnalysisContent() {
  const searchParams = useSearchParams();
  const initialScanId = searchParams.get("scanId") ?? "";

  const { data: scans = [] } = usePatientScans();
  const [selectedScanId, setSelectedScanId] = useState(initialScanId);
  const [localFile, setLocalFile] = useState<File | null>(null);
  const [localPreviewUrl, setLocalPreviewUrl] = useState<string | null>(null);
  const [localResolution, setLocalResolution] = useState<string | undefined>(
    undefined,
  );
  const [reviewRequestedLocally, setReviewRequestedLocally] = useState(false);
  const [selectedPathology, setSelectedPathology] = useState<string>("");
  const [activeGradCam, setActiveGradCam] =
    useState<(GradCamHeatmapResponse & { version: number }) | null>(null);
  const [showHeatmapOverlay, setShowHeatmapOverlay] = useState(false);

  const {
    data: analysis,
    isLoading: isLoadingAnalysis,
    isError: isAnalysisError,
    error: analysisError,
    refetch: refetchAnalysis,
  } = usePatientXrayAnalysis(selectedScanId);

  const reviewMutation = useRequestDoctorReview();
  const gradCamMutation = useRequestPatientGradCam();
  const { data: reviewRequest } = usePatientReviewRequest(selectedScanId);

  const effectiveScanId =
    selectedScanId || (localFile ? `local:${localFile.name}` : "");

  const canRequestReview = Boolean(selectedScanId) && !effectiveScanId.startsWith("local:");

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<DoctorReviewRequestValues>({
    resolver: zodResolver(doctorReviewRequestSchema),
    defaultValues: {
      scanId: "",
      patientNote: "",
    },
  });

  useEffect(() => {
    setValue("scanId", effectiveScanId);
  }, [effectiveScanId, setValue]);

  useEffect(() => {
    if (!localFile) return;

    const url = URL.createObjectURL(localFile);
    const img = new window.Image();
    img.onload = () => {
      setLocalPreviewUrl(url);
      setLocalResolution(`${img.naturalWidth} × ${img.naturalHeight}`);
    };
    img.onerror = () => {
      setLocalPreviewUrl(url);
      setLocalResolution("Unavailable");
    };
    img.src = url;

    return () => {
      URL.revokeObjectURL(url);
    };
  }, [localFile]);

  const scanOptions = useMemo(
    () =>
      scans.map((scan) => ({
        value: scan.id,
        label: `${scan.title} (${scan.uploadedAt})`,
      })),
    [scans],
  );

  const pathologyOptions = useMemo(() => {
    const scores = analysis?.confidenceValues;
    if (!scores) return [];
    return Object.entries(scores)
      .filter(([, score]) => typeof score === "number" && Number.isFinite(score))
      .sort((a, b) => b[1] - a[1])
      .map(([label, score]) => ({
        value: label,
        label: `${label} (${(score * 100).toFixed(1)}%)`,
      }));
  }, [analysis?.confidenceValues]);

  const effectivePathology =
    selectedPathology &&
    pathologyOptions.some((opt) => opt.value === selectedPathology)
      ? selectedPathology
      : (pathologyOptions[0]?.value ?? "");

  const effectiveHeatmapUrl = useMemo(() => {
    if (activeGradCam?.scanId === selectedScanId) {
      const separator = activeGradCam.heatmapUrl.includes("?") ? "&" : "?";
      return `${activeGradCam.heatmapUrl}${separator}v=${activeGradCam.version}`;
    }
    return analysis?.heatmapUrl;
  }, [activeGradCam, analysis?.heatmapUrl, selectedScanId]);

  const onGenerateGradCam = () => {
    if (!selectedScanId || !effectivePathology) return;
    gradCamMutation.reset();
    gradCamMutation.mutate(
      { scanId: selectedScanId, pathology: effectivePathology },
      {
        onSuccess: (result) => {
          setActiveGradCam({ ...result, version: Date.now() });
          setShowHeatmapOverlay(true);
        },
      },
    );
  };

  const reviewStatus =
    reviewRequest?.status === "completed"
      ? "verified"
      : reviewRequest?.status === "pending" ||
          reviewRequest?.status === "in_review" ||
          reviewRequestedLocally
        ? "pending_review"
        : "not_requested";

  const onRequestReview = (values: DoctorReviewRequestValues) => {
    reviewMutation.reset();
    reviewMutation.mutate(values, {
      onSuccess: () => {
        setReviewRequestedLocally(true);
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
          <Link href={ROUTES.patient.uploadXray}>
            <Button variant="primary" size="sm">
              + New Scan Upload
            </Button>
          </Link>
        </div>
      </div>

      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-heading text-2xl font-bold text-charcoal">
            AI X-Ray Analysis &amp; Heatmap
          </h1>
          <p className="font-sans text-sm text-charcoal/80">
            Inspect your X-ray scan, toggle AI heatmap overlays when provided,
            and request clinical verification from a doctor.
          </p>
        </div>

        <div className="w-full lg:w-72">
          <Select
            label="Select Uploaded Scan"
            placeholder={
              scanOptions.length > 0
                ? "Choose a scan record"
                : "No backend scans loaded"
            }
            disabled={scanOptions.length === 0}
            options={scanOptions}
            value={selectedScanId}
            onChange={(e) => {
              setSelectedScanId(e.target.value);
              setSelectedPathology("");
              setActiveGradCam(null);
              setShowHeatmapOverlay(false);
              setReviewRequestedLocally(false);
              reviewMutation.reset();
              gradCamMutation.reset();
            }}
          />
        </div>
      </div>

      {/* Main Split Grid matching desktop_screen.png */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left: X-ray Viewer */}
        <div className="xl:col-span-7 space-y-4">
          <XrayViewer
            title={
              analysis?.scanTitle ??
              (localFile ? `LOCAL PREVIEW · ${localFile.name}` : "X-RAY VIEWER")
            }
            imageUrl={analysis?.imageUrl ?? localPreviewUrl}
            heatmapUrl={effectiveHeatmapUrl}
            showHeatmap={showHeatmapOverlay}
            onShowHeatmapChange={setShowHeatmapOverlay}
            imageQuality={analysis?.imageQuality}
            viewType={analysis?.viewType}
            exposure={analysis?.exposure}
            resolution={analysis?.resolution ?? localResolution}
            alertText={
              analysis?.findings.some((f) => f.severity === "alert")
                ? "AI Preliminary Alert: Please review findings with a qualified doctor."
                : undefined
            }
            hasLocalFile={Boolean(localFile)}
            onSelectLocalFile={(file) => {
              setLocalFile(file);
              setReviewRequestedLocally(false);
              reviewMutation.reset();
            }}
            onClearLocalFile={() => {
              setLocalFile(null);
              setLocalPreviewUrl(null);
              setLocalResolution(undefined);
              setReviewRequestedLocally(false);
              reviewMutation.reset();
            }}
          />

          {selectedScanId && pathologyOptions.length > 0 && (
            <Card>
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base">
                    Grad-CAM Pathology Heatmap
                  </CardTitle>
                  <Badge variant="info">AI Explanation Only</Badge>
                </div>
                <CardDescription>
                  Select any of the 18 pathology labels to generate a Grad-CAM
                  attention map from the DenseNet-121 model.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-end gap-3">
                  <div className="flex-1">
                    <Select
                      label="Pathology Label"
                      options={pathologyOptions}
                      value={effectivePathology}
                      onChange={(e) => setSelectedPathology(e.target.value)}
                      disabled={gradCamMutation.isPending}
                    />
                  </div>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={
                      !selectedScanId ||
                      !effectivePathology ||
                      gradCamMutation.isPending
                    }
                    isLoading={gradCamMutation.isPending}
                    loadingText="Generating..."
                    onClick={onGenerateGradCam}
                  >
                    Generate Grad-CAM
                  </Button>
                </div>

                {activeGradCam?.scanId === selectedScanId && (
                  <p className="font-sans text-xs text-charcoal/85">
                    Active heatmap:{" "}
                    <span className="font-semibold">
                      {activeGradCam.pathology}
                    </span>
                    {activeGradCam.score !== null &&
                      ` (${(activeGradCam.score * 100).toFixed(1)}%)`}
                    {activeGradCam.targetLayer
                      ? ` · Layer: ${activeGradCam.targetLayer}`
                      : ""}
                    . Use the <span className="font-semibold">AI Overlay</span>{" "}
                    button on the viewer to toggle it over the original X-ray.
                  </p>
                )}

                {gradCamMutation.isError && (
                  <Alert variant="alert" title="Grad-CAM Unavailable">
                    {gradCamMutation.error.message}
                  </Alert>
                )}

                <p className="font-sans text-[11px] text-charcoal/70 leading-relaxed">
                  AI explanation heatmap only — highlights regions that
                  influenced the model score. Not a clinical diagnosis or proof
                  of disease location.
                </p>
              </CardContent>
            </Card>
          )}
        </div>

        {/* Right: AI Report Summary, Simplified Explanation & Doctor Review */}
        <div className="xl:col-span-5 space-y-5">
          {/* AI Preliminary Findings */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle>AI Report Summary</CardTitle>
                <Badge variant="alert">Preliminary AI</Badge>
              </div>
              <CardDescription>
                AI-assisted insights generated for informational support.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-4">
              <Alert variant="alert" title="Clinical Disclaimer">
                AI preliminary finding only. Always consult a healthcare
                professional for a confirmed medical diagnosis.
              </Alert>

              {isLoadingAnalysis ? (
                <div className="py-8 flex items-center justify-center gap-2 text-medical-blue">
                  <Spinner size="md" label="Loading AI analysis" />
                  <span className="font-sans text-sm text-charcoal">
                    Loading AI analysis...
                  </span>
                </div>
              ) : isAnalysisError ? (
                <Alert
                  variant="alert"
                  title="Unable to Load Analysis"
                  action={
                    <Button
                      variant="danger"
                      size="sm"
                      onClick={() => refetchAnalysis()}
                    >
                      Retry
                    </Button>
                  }
                >
                  {analysisError.message}
                </Alert>
              ) : analysis?.errorMessage ? (
                <Alert variant="alert" title="Analysis Not Available">
                  {analysis.errorMessage}
                </Alert>
              ) : analysis && analysis.findings.length > 0 ? (
                <div className="space-y-4">
                  <ol className="space-y-2.5 list-decimal pl-5 font-sans text-sm text-charcoal">
                    {analysis.findings.map((finding) => (
                      <li key={finding.id} className="leading-relaxed">
                        <span className="font-semibold">{finding.label}: </span>
                        <span>{finding.description}</span>
                      </li>
                    ))}
                  </ol>
                  {analysis.simplifiedSummary && (
                    <div className="rounded-md border border-navy-grey bg-ice-blue/50 p-3 text-xs font-sans text-charcoal/85 leading-relaxed">
                      <span className="font-semibold text-charcoal">
                        Model Summary:{" "}
                      </span>
                      {analysis.simplifiedSummary}
                    </div>
                  )}
                </div>
              ) : (
                <EmptyState
                  title="No AI Findings Loaded"
                  description="Preliminary AI imaging findings and heatmap overlays will appear here once backend analysis data is returned for a selected scan."
                />
              )}

              <div className="pt-2 border-t border-navy-grey flex flex-wrap gap-2">
                <Link href={ROUTES.patient.reportSimplification}>
                  <Button variant="secondary" size="sm">
                    Open Report Simplification
                  </Button>
                </Link>
                <Link
                  href={
                    selectedScanId
                      ? ROUTES.patient.aiAssistantForScan(selectedScanId)
                      : ROUTES.patient.aiAssistant
                  }
                >
                  <Button variant="outline" size="sm">
                    Ask AI Assistant
                  </Button>
                </Link>
              </div>
            </CardContent>
          </Card>

          {/* Doctor Review & Verified Report Separation */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle>Doctor Review &amp; Verified Report</CardTitle>
                <Badge
                  variant={
                    reviewStatus === "verified"
                      ? "solid-primary"
                      : reviewStatus === "pending_review"
                        ? "info"
                        : "neutral"
                  }
                >
                  {reviewStatus === "verified"
                    ? "Verified Report"
                    : reviewStatus === "pending_review"
                      ? "Pending Doctor Review"
                      : "Not Requested"}
                </Badge>
              </div>
              <CardDescription>
                Confirmed medical reports require review and digital approval by
                a doctor.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-4">
              {reviewStatus === "verified" && analysis?.verifiedReportId ? (
                <Alert
                  variant="info"
                  title="Doctor Verified Report Available"
                  action={
                    <Link
                      href={ROUTES.patient.reportDetail(
                        analysis.verifiedReportId,
                      )}
                    >
                      <Button variant="primary" size="sm">
                        Open Verified Report
                      </Button>
                    </Link>
                  }
                >
                  A clinician has reviewed this scan and published a verified
                  report.
                </Alert>
              ) : reviewStatus === "verified" ? (
                <Alert variant="info" title="Doctor Review Completed">
                  <div className="space-y-2">
                    <p>
                      A doctor has completed their review of this scan. Their
                      findings and observations are shown below.
                    </p>
                    {reviewRequest?.findings && (
                      <p>
                        <span className="font-semibold">Findings: </span>
                        {reviewRequest.findings}
                      </p>
                    )}
                    {reviewRequest?.observations && (
                      <p>
                        <span className="font-semibold">Observations: </span>
                        {reviewRequest.observations}
                      </p>
                    )}
                    <p className="text-xs">
                      This is the reviewing doctor&apos;s assessment. A separate
                      verified report is published only when the practice issues
                      one.
                    </p>
                  </div>
                </Alert>
              ) : (
                <form
                  onSubmit={handleSubmit(onRequestReview)}
                  noValidate
                  className="space-y-3"
                >
                  <input type="hidden" {...register("scanId")} />

                  <Textarea
                    label="Questions or Symptoms for the Doctor (Optional)"
                    rows={3}
                    placeholder="Share any symptoms or questions you want the reviewing doctor to consider..."
                    disabled={
                      reviewMutation.isPending ||
                      reviewStatus === "pending_review"
                    }
                    error={
                      errors.scanId?.message || errors.patientNote?.message
                    }
                    {...register("patientNote")}
                  />

                  {reviewMutation.isError && (
                    <Alert variant="alert" title="Request Failed">
                      {reviewMutation.error.message}
                    </Alert>
                  )}

                  {reviewStatus === "pending_review" && (
                    <Alert
                      variant="info"
                      title="Pending Doctor Review"
                      action={
                        <Link href={ROUTES.patient.medicalReports}>
                          <Button variant="secondary" size="sm">
                            My Reports
                          </Button>
                        </Link>
                      }
                    >
                      {reviewRequest?.findings ||
                      reviewRequest?.observations
                        ? "Your scan review is complete. Review findings and observations are shown above."
                        : "Your scan is awaiting clinician review. Verified reports will appear under Medical Reports once approved."}
                    </Alert>
                  )}

                  <Button
                    type="submit"
                    variant="primary"
                    fullWidth
                    disabled={
                      !canRequestReview || reviewStatus === "pending_review"
                    }
                    isLoading={reviewMutation.isPending}
                    loadingText="Submitting review request..."
                  >
                    {reviewStatus === "pending_review"
                      ? "Doctor Review Requested"
                      : !canRequestReview
                        ? "Select a Backend Scan to Request Review"
                        : "Request Doctor Review"}
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

export default function PatientXrayAnalysisPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading X-ray analysis" />
            <span className="font-sans text-sm text-charcoal">
              Loading X-ray analysis...
            </span>
          </CardContent>
        </Card>
      }
    >
      <PatientXrayAnalysisContent />
    </Suspense>
  );
}
