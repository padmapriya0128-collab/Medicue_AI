"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect, useState } from "react";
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
  FileUploadZone,
  Icon,
  Textarea,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useAnalyzeDoctorXray,
  useSaveDoctorPersonalAnalysis,
} from "@/lib/queries/useDoctorPortal";
import {
  doctorPersonalAssessmentSchema,
  type DoctorPersonalAssessmentInput,
} from "@/lib/schemas/doctor";
import {
  XRAY_ACCEPTED_MIME_TYPES,
  XRAY_MAX_SIZE_MB,
} from "@/lib/schemas/upload";

export default function DoctorMyXrayAnalysisPage() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | undefined>(undefined);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [resolution, setResolution] = useState<string | undefined>(undefined);

  const analyzeMutation = useAnalyzeDoctorXray();
  const saveMutation = useSaveDoctorPersonalAnalysis();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<DoctorPersonalAssessmentInput>({
    resolver: zodResolver(doctorPersonalAssessmentSchema),
    defaultValues: {
      independentFindings: "",
      personalNotes: "",
    },
  });

  useEffect(() => {
    if (!selectedFile) return;

    const url = URL.createObjectURL(selectedFile);
    const img = new window.Image();
    img.onload = () => {
      setPreviewUrl(url);
      setResolution(`${img.naturalWidth} × ${img.naturalHeight} px`);
    };
    img.onerror = () => {
      setPreviewUrl(url);
      setResolution("Unavailable");
    };
    img.src = url;

    return () => {
      URL.revokeObjectURL(url);
    };
  }, [selectedFile]);

  const handleFileChange = (file: File | null, validationError?: string) => {
    analyzeMutation.reset();
    saveMutation.reset();
    setPreviewUrl(null);
    setResolution(undefined);
    setSelectedFile(file);
    setFileError(validationError);
  };

  const handleRunAnalysis = () => {
    if (!selectedFile) {
      setFileError("Please select an X-ray image before running AI analysis.");
      return;
    }
    analyzeMutation.reset();
    analyzeMutation.mutate(selectedFile);
  };

  const onSaveAssessment = (values: DoctorPersonalAssessmentInput) => {
    if (!selectedFile) {
      setFileError("Please select an X-ray image first.");
      return;
    }
    saveMutation.reset();
    saveMutation.mutate({
      ...values,
      fileName: selectedFile.name,
      analysisId: analyzeMutation.data?.analysisId,
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.doctor.dashboard}
        />
        <Badge variant="info">Clinical Decision Support</Badge>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal inline-flex items-center gap-2.5">
          <Icon name="scan" size={24} className="text-medical-blue" />
          <span>My X-ray Analysis</span>
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Upload an X-ray image for independent review and optional AI
          preliminary decision support.
        </p>
      </div>

      {/* Upload & Trigger Bar */}
      <Card>
        <CardHeader>
          <CardTitle>Upload X-Ray Image</CardTitle>
          <CardDescription>
            Drag and drop or browse a PNG, JPG, or JPEG X-ray scan (Max{" "}
            {XRAY_MAX_SIZE_MB} MB).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <FileUploadZone
            label="Diagnostic X-Ray Image *"
            helperText={`Supported: PNG, JPG, JPEG · Max ${XRAY_MAX_SIZE_MB} MB`}
            accept=".png,.jpg,.jpeg,image/png,image/jpeg"
            acceptedMimeTypes={XRAY_ACCEPTED_MIME_TYPES}
            maxSizeMB={XRAY_MAX_SIZE_MB}
            selectedFile={selectedFile}
            error={fileError}
            isUploading={analyzeMutation.isPending}
            onFileSelect={handleFileChange}
          />

          <div className="flex flex-wrap items-center justify-end gap-3">
            <Button
              type="button"
              variant="primary"
              size="md"
              disabled={!selectedFile}
              isLoading={analyzeMutation.isPending}
              loadingText="Analyzing X-ray..."
              onClick={handleRunAnalysis}
            >
              <Icon name="sparkles" size={16} />
              <span>Analyze X-ray (AI Preliminary)</span>
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Imaging Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-7">
          <XrayViewer
            title={
              selectedFile
                ? `DOCTOR REVIEW · ${selectedFile.name}`
                : "DOCTOR X-RAY VIEWER"
            }
            imageUrl={previewUrl}
            heatmapUrl={analyzeMutation.data?.heatmapUrl}
            resolution={resolution}
            hasLocalFile={Boolean(selectedFile)}
          />
        </div>

        <div className="xl:col-span-5 space-y-5">
          {/* AI Preliminary Observations (Strictly Separated) */}
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>AI Preliminary Analysis</CardTitle>
                <Badge variant="alert">Requires Doctor Review</Badge>
              </div>
              <CardDescription>
                AI Preliminary Analysis – Requires Doctor Review. Never replaces
                your clinical judgment.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-4">
              {analyzeMutation.isError && (
                <Alert variant="alert" title="AI Analysis Pending Backend">
                  {analyzeMutation.error.message}
                </Alert>
              )}

              {analyzeMutation.data ? (
                <div className="space-y-3">
                  {analyzeMutation.data.confidenceLabel && (
                    <Badge variant="info">
                      Confidence: {analyzeMutation.data.confidenceLabel}
                    </Badge>
                  )}
                  <ol className="list-decimal pl-5 space-y-2 text-sm font-sans text-charcoal">
                    {analyzeMutation.data.findings.map((f) => (
                      <li key={f.id}>
                        <span className="font-semibold">{f.label}: </span>
                        {f.description}
                      </li>
                    ))}
                  </ol>
                </div>
              ) : (
                <EmptyState
                  title="No AI Preliminary Findings Yet"
                  description="Upload an X-ray and click Analyze X-ray to retrieve preliminary observations and heatmap overlays from the backend."
                  backendNote="TODO(backend): Connect POST /doctor/xray-analysis"
                />
              )}
            </CardContent>
          </Card>

          {/* Doctor's Independent Assessment */}
          <Card>
            <CardHeader>
              <CardTitle>Doctor&apos;s Independent Assessment</CardTitle>
              <CardDescription>
                Record your own clinical findings and notes separately from AI
                suggestions.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={handleSubmit(onSaveAssessment)}
                noValidate
                className="space-y-4"
              >
                <Textarea
                  label="Clinical Findings & Assessment"
                  rows={4}
                  required
                  placeholder="Enter your independent radiographic findings..."
                  disabled={saveMutation.isPending}
                  error={errors.independentFindings?.message}
                  {...register("independentFindings")}
                />

                <Textarea
                  label="Personal Notes (Optional)"
                  rows={3}
                  placeholder="Add follow-up notes or differential considerations..."
                  disabled={saveMutation.isPending}
                  error={errors.personalNotes?.message}
                  {...register("personalNotes")}
                />

                {saveMutation.isError && (
                  <Alert variant="alert" title="Save Pending Backend">
                    {saveMutation.error.message}
                  </Alert>
                )}

                {saveMutation.isSuccess && (
                  <Alert variant="info" title="Analysis Saved">
                    {saveMutation.data.message}
                  </Alert>
                )}

                <div className="flex items-center justify-between gap-2 pt-2 border-t border-navy-grey">
                  <Button
                    type="button"
                    variant="outline"
                    disabled={saveMutation.isPending}
                    onClick={() => {
                      reset();
                      saveMutation.reset();
                    }}
                  >
                    Clear
                  </Button>
                  <Button
                    type="submit"
                    variant="primary"
                    isLoading={saveMutation.isPending}
                    loadingText="Saving..."
                  >
                    <Icon name="check-circle" size={16} />
                    <span>Save Analysis</span>
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
