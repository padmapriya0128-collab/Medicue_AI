"use client";

import Link from "next/link";
import { zodResolver } from "@hookform/resolvers/zod";
import React, { useMemo, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { useRouter } from "next/navigation";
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
  Icon,
  Select,
  Spinner,
  Textarea,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useDoctorAssessment,
  useDoctorScanAnalysis,
  useDoctorScans,
  useRequestDoctorGradCam,
  useSaveDoctorAssessment,
  type DoctorGradCamHeatmapResponse,
} from "@/lib/queries/useDoctorPortal";
import { useDoctorMyScans } from "@/lib/queries/useDoctorUploads";
import {
  doctorPersonalAssessmentSchema,
  type DoctorPersonalAssessmentInput,
} from "@/lib/schemas/doctor";

export default function DoctorMyXrayAnalysisPage() {
  const router = useRouter();
  const { data: scans = [], isLoading, isError, error, refetch } = useDoctorScans();
  const { data: independentScans = [] } = useDoctorMyScans();
  const [selectedScanId, setSelectedScanId] = useState(() => {
    if (typeof window === "undefined") return "";
    return new URLSearchParams(window.location.search).get("scanId") ?? "";
  });
  const [selectedPathology, setSelectedPathology] = useState<string>("");
  const [gradCamCache, setGradCamCache] = useState<
    Record<string, DoctorGradCamHeatmapResponse & { version: number }>
  >({});
  const [showHeatmapOverlay, setShowHeatmapOverlay] = useState(false);

  const allScans = useMemo(
    () => {
      const seen = new Set<string>();
      const merged: typeof scans = [];
      for (const scan of [...independentScans, ...scans]) {
        if (seen.has(scan.id)) continue;
        seen.add(scan.id);
        merged.push({
          id: scan.id,
          title: scan.title,
          scanCategory: scan.scanCategory || "",
          uploadedAt: scan.uploadedAt,
          status: scan.status,
          imageUrl: scan.imageUrl,
          resolution: scan.resolution ?? undefined,
          processingStatus: scan.processingStatus,
        });
      }
      return merged;
    },
    [independentScans, scans],
  );

  const {
    data: analysis,
    isLoading: isLoadingAnalysis,
    isError: isAnalysisError,
    error: analysisError,
    refetch: refetchAnalysis,
  } = useDoctorScanAnalysis(selectedScanId);
  const {
    data: assessment,
    isLoading: isLoadingAssessment,
  } = useDoctorAssessment(selectedScanId);

  const saveMutation = useSaveDoctorAssessment();
  const gradCamMutation = useRequestDoctorGradCam();
  const saveMutationRef = useRef(saveMutation);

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

  const defaultPathology = useMemo(() => {
    if (
      analysis?.predictedClass &&
      pathologyOptions.some((opt) => opt.value === analysis.predictedClass)
    ) {
      return analysis.predictedClass;
    }
    return pathologyOptions[0]?.value ?? "";
  }, [analysis?.predictedClass, pathologyOptions]);

  const effectivePathology =
    selectedPathology &&
    pathologyOptions.some((opt) => opt.value === selectedPathology)
      ? selectedPathology
      : defaultPathology;

  const activeCacheKey =
    selectedScanId && effectivePathology
      ? `${selectedScanId}:${effectivePathology}`
      : "";
  const activeGradCam = activeCacheKey ? gradCamCache[activeCacheKey] : undefined;

  const effectiveHeatmapUrl = useMemo(() => {
    if (activeGradCam) {
      const separator = activeGradCam.heatmapUrl.includes("?") ? "&" : "?";
      return `${activeGradCam.heatmapUrl}${separator}v=${activeGradCam.version}`;
    }
    // Only fall back to the analysis default heatmap when viewing the default pathology
    if (effectivePathology && effectivePathology === defaultPathology) {
      return analysis?.heatmapUrl ?? undefined;
    }
    return undefined;
  }, [activeGradCam, analysis?.heatmapUrl, defaultPathology, effectivePathology]);

  const onGenerateGradCam = () => {
    if (!selectedScanId || !effectivePathology) return;
    gradCamMutation.reset();
    gradCamMutation.mutate(
      { scanId: selectedScanId, pathology: effectivePathology },
      {
        onSuccess: (result) => {
          const cacheKey = `${result.scanId}:${result.pathology}`;
          setGradCamCache((prev) => ({
            ...prev,
            [cacheKey]: { ...result, version: Date.now() },
          }));
          setShowHeatmapOverlay(true);
        },
      },
    );
  };

  const onSaveAssessment = (values: DoctorPersonalAssessmentInput) => {
    if (!selectedScanId) return;
    saveMutation.reset();
    saveMutation.mutate({
      scanId: selectedScanId,
      findings: values.independentFindings,
      observations: values.personalNotes,
      notes: "",
    });
  };

  const selectedScan = allScans.find((scan) => scan.id === selectedScanId);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<DoctorPersonalAssessmentInput>({
    resolver: zodResolver(doctorPersonalAssessmentSchema),
    defaultValues: {
      independentFindings: "",
      personalNotes: "",
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton label="Back to Dashboard" fallbackHref={ROUTES.doctor.dashboard} />
        <div className="flex items-center gap-2">
          <Link href={ROUTES.doctor.uploadXray}>
            <Button variant="primary" size="sm">Upload X-ray</Button>
          </Link>
          <Badge variant="info">Clinical Decision Support</Badge>
        </div>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal inline-flex items-center gap-2.5">
          <Icon name="scan" size={24} className="text-medical-blue" />
          <span>My X-ray Analysis</span>
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Review an authorized patient scan or one of your independent uploads,
          view its AI preliminary analysis (separate from your own assessment),
          and record your clinical findings.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Select Authorized Scan</CardTitle>
          <CardDescription>
            Choose from your authorized patient scans and independent uploads.
            AI analysis is separated from your independent assessment.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {isLoading ? (
            <div className="py-6 flex items-center gap-2 text-medical-blue">
              <Spinner size="sm" label="Loading scans" />
              <span className="font-sans text-sm text-charcoal">Loading authorized scans...</span>
            </div>
          ) : isError ? (
            <Alert variant="alert" title="Unable to Load Authorized Scans" action={<Button variant="danger" size="sm" onClick={() => refetch()}> Retry</Button>}>
              {error.message}
            </Alert>
          ) : allScans.length === 0 ? (
            <EmptyState title="No Authorized Scans" description="You do not have any authorized patient scans or independent uploads yet." />
          ) : (
            <Select
              label="Scan"
              placeholder="Select a scan"
              options={allScans.map((scan) => ({
                value: scan.id,
                label:
                  scan.title +
                  " (" +
                  (scan.scanCategory || "Scan") +
                  " · " +
                  scan.uploadedAt +
                  ")",
              }))}
              value={selectedScanId}
              onChange={(event) => {
                setSelectedScanId(event.target.value);
                setSelectedPathology("");
                setShowHeatmapOverlay(false);
                gradCamMutation.reset();
              }}
            />
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-7 space-y-4">
          <XrayViewer
            title={selectedScan ? ("DOCTOR REVIEW · " + selectedScan.title) : "DOCTOR X-RAY VIEWER"}
            imageUrl={selectedScan?.imageUrl}
            heatmapUrl={effectiveHeatmapUrl}
            showHeatmap={showHeatmapOverlay}
            onShowHeatmapChange={setShowHeatmapOverlay}
            resolution={selectedScan?.resolution}
            hasLocalFile={false}
            uploadRoute={ROUTES.doctor.uploadXray}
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
                      onChange={(e) => {
                        setSelectedPathology(e.target.value);
                        gradCamMutation.reset();
                      }}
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

                {activeGradCam ? (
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
                    toggle on the viewer to show or hide it over the original
                    X-ray.
                  </p>
                ) : (
                  effectivePathology &&
                  effectivePathology !== defaultPathology && (
                    <p className="font-sans text-xs text-charcoal/70">
                      Click <span className="font-semibold">Generate Grad-CAM</span>{" "}
                      to compute the attention heatmap for{" "}
                      <span className="font-semibold">{effectivePathology}</span>.
                    </p>
                  )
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

        <div className="xl:col-span-5 space-y-5">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>AI Preliminary Analysis</CardTitle>
                <Badge variant="alert">Requires Doctor Review</Badge>
              </div>
              <CardDescription>
                AI Preliminary Analysis – Requires Doctor Review. Never replaces your clinical judgment or your saved assessment.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {isLoadingAnalysis ? (
                <div className="py-8 flex items-center justify-center gap-2 text-medical-blue">
                  <Spinner size="md" label="Loading AI analysis" />
                  <span className="font-sans text-sm text-charcoal">Loading AI analysis...</span>
                </div>
              ) : isAnalysisError ? (
                <Alert variant="alert" title="AI Analysis Unavailable" action={<Button variant="danger" size="sm" onClick={() => refetchAnalysis()}> Retry</Button>}>
                  {analysisError.message}
                </Alert>
              ) : analysis?.status === "completed" && analysis.findings ? (
                <div className="space-y-4">
                  {analysis.predictedClass && (
                    <Badge variant="info">
                      AI Result: {analysis.predictedClass}
                      {analysis.confidence != null ? " (" + analysis.confidence.toFixed(2) + ")" : ""}
                    </Badge>
                  )}
                  <p>{analysis.findings}</p>
                  <p className="font-sans text-xs text-charcoal/70">This is AI preliminary output, not the doctor&apos;s assessment. Your independent findings are saved separately.</p>

                  {/* Display all pathology scores from confidenceValues */}
                  {analysis.confidenceValues && Object.keys(analysis.confidenceValues).length > 0 && (
                    <div className="space-y-3 pt-3 border-t border-navy-grey">
                      <h4 className="font-sans text-sm font-semibold text-charcoal">Model Pathology Scores</h4>
                      <div className="grid grid-cols-2 gap-2">
                        {Object.entries(analysis.confidenceValues)
                          .filter(([, score]) => typeof score === "number" && Number.isFinite(score))
                          .sort(([, a], [, b]) => b - a)
                          .map(([label, score]) => (
                            <div
                              key={label}
                              className="flex items-center justify-between px-3 py-2 bg-clinical-white rounded-lg border border-navy-grey/20"
                            >
                              <span className="font-sans text-sm text-charcoal">{label}</span>
                              <span className="font-mono text-sm font-medium text-medical-blue">
                                {(score * 100).toFixed(1)}%
                              </span>
                            </div>
                          ))}
                      </div>
                      <p className="font-sans text-xs text-charcoal/60">
                        Experimental model scores. Not clinical probabilities. Use for research reference only.
                      </p>
                    </div>
                  )}
                </div>
              ) : analysis?.status === "model_unavailable" || analysis?.status === "failed" ? (
                <Alert variant="alert" title="Analysis Not Available" action={<Button variant="danger" size="sm" onClick={() => refetchAnalysis()}> Retry</Button>}>
                  {analysis.errorMessage || "AI analysis is not available for this scan."}
                </Alert>
              ) : (
                <EmptyState title="No AI Analysis Available" description="This scan does not have AI analysis results yet. Your independent assessment can still be saved." />
              )}

              {isLoadingAssessment && (
                <div className="flex items-center gap-2 text-xs text-charcoal/70">
                  <Spinner size="sm" label="Loading assessment" />
                  Loading your saved assessment...
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Doctor&apos;s Independent Assessment</CardTitle>
              <CardDescription>
                Record your own clinical findings and notes separately from AI suggestions. This assessment is saved with your doctor ID, the patient, the scan, and timestamps.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSubmit(onSaveAssessment)} noValidate className="space-y-4">
                <Textarea label="Clinical Findings & Assessment" rows={4} required placeholder="Enter your independent radiographic findings..." disabled={saveMutation.isPending} error={errors.independentFindings?.message} {...register("independentFindings")} />
                <Textarea label="Personal Notes (Optional)" rows={3} placeholder="Add follow-up notes or differential considerations..." disabled={saveMutation.isPending} error={errors.personalNotes?.message} {...register("personalNotes")} />
                {saveMutation.isError && (
                  <Alert variant="alert" title="Save Failed" action={<Button variant="danger" size="sm" onClick={() => saveMutation.reset()}>Reset</Button>}>
                    {saveMutation.error.message}
                  </Alert>
                )}
                {saveMutation.isSuccess && saveMutation.data && (
                  <Alert variant="info" title="Assessment Saved" action={<Button variant="secondary" size="sm" onClick={() => { reset(); saveMutation.reset(); }}>Clear</Button>}>
                    Saved at{" "}{new Date(saveMutation.data.updatedAt).toLocaleString()}. This is your assessment; AI findings remain separate.
                  </Alert>
                )}
                <div className="flex items-center justify-between gap-2 pt-2 border-t border-navy-grey">
                  <Button type="button" variant="outline" disabled={saveMutation.isPending} onClick={() => { reset(); saveMutation.reset(); }}>Clear</Button>
                  <Button type="submit" variant="primary" disabled={!selectedScanId} isLoading={saveMutation.isPending} loadingText="Saving..."><Icon name="check-circle" size={16}/><span>Save Analysis</span></Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
