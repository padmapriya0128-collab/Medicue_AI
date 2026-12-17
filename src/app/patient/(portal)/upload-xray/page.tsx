"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import React, { useEffect, useState } from "react";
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
  FileUploadZone,
  Select,
  Textarea,
} from "@/components/ui";
import { API_BASE_URL } from "@/lib/api/client";
import { ROUTES } from "@/lib/navigation/routes";
import { useUploadPatientScan } from "@/lib/queries/usePatientRecords";
import {
  patientUploadSchema,
  REPORT_ACCEPTED_MIME_TYPES,
  REPORT_MAX_SIZE_MB,
  SCAN_CATEGORY_OPTIONS,
  XRAY_ACCEPTED_MIME_TYPES,
  XRAY_MAX_SIZE_MB,
  type PatientUploadFormValues,
} from "@/lib/schemas/upload";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function PatientUploadXrayPage() {
  const uploadMutation = useUploadPatientScan();
  const [uploadMode, setUploadMode] = useState<"xray" | "previous-report">(
    "xray",
  );
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | undefined>(undefined);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [imageDimensions, setImageDimensions] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number>(0);

  const {
    register,
    handleSubmit,
    setValue,
    reset,
    getValues,
    trigger,
    formState: { errors },
  } = useForm<PatientUploadFormValues>({
    resolver: zodResolver(patientUploadSchema),
    defaultValues: {
      uploadMode: "xray",
      scanCategory: "",
      clinicalNotes: "",
    },
  });

  useEffect(() => {
    if (!selectedFile || !selectedFile.type.startsWith("image/")) {
      return;
    }

    const objectUrl = URL.createObjectURL(selectedFile);
    // Defer preview state updates via Image onload / microtask cleanly
    const img = new window.Image();
    img.onload = () => {
      setPreviewUrl(objectUrl);
      setImageDimensions(`${img.naturalWidth} × ${img.naturalHeight} px`);
    };
    img.onerror = () => {
      setPreviewUrl(objectUrl);
      setImageDimensions("Unavailable");
    };
    img.src = objectUrl;

    return () => {
      URL.revokeObjectURL(objectUrl);
    };
  }, [selectedFile]);

  const handleModeSwitch = (mode: "xray" | "previous-report") => {
    if (uploadMutation.isPending) return;
    setUploadMode(mode);
    setValue("uploadMode", mode);
    setSelectedFile(null);
    setFileError(undefined);
    setPreviewUrl(null);
    setImageDimensions(null);
    setUploadProgress(0);
    uploadMutation.reset();
  };

  const handleFileChange = (file: File | null, validationError?: string) => {
    uploadMutation.reset();
    setUploadProgress(0);
    setPreviewUrl(null);
    setImageDimensions(null);
    setSelectedFile(file);
    setFileError(validationError);
  };

  const executeUpload = (
    values: PatientUploadFormValues,
    simulateFailure = false,
  ) => {
    if (!selectedFile) {
      setFileError(
        uploadMode === "xray"
          ? "Please select an X-ray image file before uploading."
          : "Please select a medical report file before uploading.",
      );
      return;
    }

    setUploadProgress(5);
    uploadMutation.reset();
    uploadMutation.mutate(
      {
        uploadMode: values.uploadMode,
        scanCategory: values.scanCategory,
        clinicalNotes: values.clinicalNotes,
        file: selectedFile,
        onProgress: (pct) => setUploadProgress(pct),
        simulateFailure,
      },
      {
        onError: () => {
          setUploadProgress(0);
        },
      },
    );
  };

  const onSubmit = (values: PatientUploadFormValues) => {
    executeUpload(values, false);
  };

  const handleRetry = () => {
    if (!selectedFile) return;
    executeUpload(getValues(), false);
  };

  const handleSimulateFailure = async () => {
    const valid = await trigger();
    if (!valid || !selectedFile) {
      if (!selectedFile) {
        setFileError("Select a valid file first to test upload failure & retry.");
      }
      return;
    }
    executeUpload(getValues(), true);
  };

  const handleResetAll = () => {
    reset({
      uploadMode,
      scanCategory: "",
      clinicalNotes: "",
    });
    setSelectedFile(null);
    setFileError(undefined);
    setPreviewUrl(null);
    setImageDimensions(null);
    setUploadProgress(0);
    uploadMutation.reset();
  };

  const isXrayMode = uploadMode === "xray";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <div className="flex items-center gap-2">
          <Badge variant="info">My Health</Badge>
          <Link href={ROUTES.patient.scanHistory}>
            <Button variant="outline" size="sm">
              Scan History
            </Button>
          </Link>
        </div>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Upload X-Ray &amp; Medical Reports
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Select an X-ray scan for AI-assisted analysis or upload a previous
          medical report to organize your records.
        </p>
      </div>

      {/* Mode Switch Tabs */}
      <div
        role="tablist"
        aria-label="Upload type"
        className="inline-flex rounded-lg border border-navy-grey bg-clinical-white p-1 gap-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={isXrayMode}
          disabled={uploadMutation.isPending}
          onClick={() => handleModeSwitch("xray")}
          className={`h-9 px-4 rounded-md text-sm font-sans font-medium transition-colors duration-150 cursor-pointer disabled:opacity-50 ${
            isXrayMode
              ? "bg-medical-blue text-clinical-white"
              : "text-charcoal hover:bg-ice-blue hover:text-medical-blue"
          }`}
        >
          X-Ray Scan Upload
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={!isXrayMode}
          disabled={uploadMutation.isPending}
          onClick={() => handleModeSwitch("previous-report")}
          className={`h-9 px-4 rounded-md text-sm font-sans font-medium transition-colors duration-150 cursor-pointer disabled:opacity-50 ${
            !isXrayMode
              ? "bg-medical-blue text-clinical-white"
              : "text-charcoal hover:bg-ice-blue hover:text-medical-blue"
          }`}
        >
          Previous Medical Report
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Upload Form */}
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>
              {isXrayMode
                ? "Select X-Ray Image"
                : "Select Previous Medical Report"}
            </CardTitle>
            <CardDescription>
              {isXrayMode
                ? "Supported formats: PNG, JPG, JPEG up to 15 MB."
                : "Supported formats: PDF, PNG, JPG, JPEG up to 10 MB."}
            </CardDescription>
          </CardHeader>

          <CardContent>
            <form
              onSubmit={handleSubmit(onSubmit)}
              noValidate
              className="space-y-5"
            >
              <FileUploadZone
                label={
                  isXrayMode
                    ? "X-Ray Image File *"
                    : "Medical Report Document *"
                }
                helperText={
                  isXrayMode
                    ? "PNG, JPG, or JPEG · Max 15 MB"
                    : "PDF, PNG, JPG, or JPEG · Max 10 MB"
                }
                accept={
                  isXrayMode
                    ? ".png,.jpg,.jpeg,image/png,image/jpeg"
                    : ".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                }
                acceptedMimeTypes={
                  isXrayMode
                    ? XRAY_ACCEPTED_MIME_TYPES
                    : REPORT_ACCEPTED_MIME_TYPES
                }
                maxSizeMB={isXrayMode ? XRAY_MAX_SIZE_MB : REPORT_MAX_SIZE_MB}
                selectedFile={selectedFile}
                error={fileError}
                isUploading={uploadMutation.isPending}
                onFileSelect={handleFileChange}
              />

              <Select
                label={isXrayMode ? "X-Ray Type" : "Related Scan / Report Type"}
                placeholder="Select category"
                required
                disabled={uploadMutation.isPending}
                options={SCAN_CATEGORY_OPTIONS}
                error={errors.scanCategory?.message}
                {...register("scanCategory")}
              />

              <Textarea
                label="Symptoms or Context (Optional)"
                placeholder="Add any relevant symptoms, scan date, or questions for review..."
                disabled={uploadMutation.isPending}
                error={errors.clinicalNotes?.message}
                {...register("clinicalNotes")}
              />

              {/* Upload Progress Bar */}
              {(uploadMutation.isPending || uploadProgress > 0) && (
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between font-medical text-xs text-charcoal">
                    <span>
                      {uploadMutation.isPending
                        ? "Uploading file..."
                        : "Upload complete"}
                    </span>
                    <span>{uploadProgress}%</span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-ice-blue border border-navy-grey overflow-hidden">
                    <div
                      className="h-full bg-medical-blue transition-all duration-150"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                </div>
              )}

              {uploadMutation.isError && (
                <Alert
                  variant="alert"
                  title="Upload Failed"
                  action={
                    <Button
                      type="button"
                      variant="danger"
                      size="sm"
                      onClick={handleRetry}
                    >
                      Retry Upload
                    </Button>
                  }
                >
                  {uploadMutation.error.message}
                </Alert>
              )}

              {uploadMutation.isSuccess && (
                <Alert
                  variant="info"
                  title="File Validated & Ready"
                  action={
                    <Link
                      href={
                        isXrayMode
                          ? ROUTES.patient.xrayAnalysis
                          : ROUTES.patient.medicalReports
                      }
                    >
                      <Button type="button" variant="primary" size="sm">
                        {isXrayMode ? "View Analysis" : "View Reports"}
                      </Button>
                    </Link>
                  }
                >
                  {uploadMutation.data.message}
                </Alert>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-navy-grey">
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    disabled={uploadMutation.isPending}
                    onClick={handleResetAll}
                  >
                    Clear
                  </Button>
                  {!API_BASE_URL && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={uploadMutation.isPending}
                      onClick={handleSimulateFailure}
                    >
                      Test Failure &amp; Retry
                    </Button>
                  )}
                </div>

                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  isLoading={uploadMutation.isPending}
                  loadingText="Uploading..."
                >
                  {isXrayMode ? "Upload X-Ray" : "Upload Report"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Right: Live Selected File Preview & Technical Metadata */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Selected File Preview</CardTitle>
            <CardDescription>
              Verify file clarity and metadata before submitting.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {selectedFile ? (
              <>
                {selectedFile.type.startsWith("image/") && previewUrl ? (
                  <div className="rounded-lg border border-navy-grey bg-charcoal p-3 flex items-center justify-center min-h-64">
                    {/* Local browser Object URL preview */}
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={previewUrl}
                      alt={`Selected scan preview: ${selectedFile.name}`}
                      className="max-h-72 w-auto object-contain rounded"
                    />
                  </div>
                ) : (
                  <div className="rounded-lg border border-navy-grey bg-ice-blue p-6 text-center space-y-2">
                    <p className="font-heading text-sm font-semibold text-charcoal">
                      Document Selected
                    </p>
                    <p className="font-medical text-xs text-medical-blue">
                      {selectedFile.type || "application/pdf"}
                    </p>
                  </div>
                )}

                <dl className="grid grid-cols-2 gap-3 rounded-md border border-navy-grey bg-ice-blue/60 p-4 font-medical text-xs">
                  <div>
                    <dt className="text-charcoal/65 uppercase">File Name</dt>
                    <dd className="text-charcoal font-medium mt-0.5 truncate">
                      {selectedFile.name}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-charcoal/65 uppercase">File Size</dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {formatFileSize(selectedFile.size)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-charcoal/65 uppercase">Format</dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {selectedFile.type || "Detected by extension"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-charcoal/65 uppercase">
                      {imageDimensions ? "Resolution" : "Last Modified"}
                    </dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {imageDimensions ??
                        new Date(selectedFile.lastModified).toLocaleDateString()}
                    </dd>
                  </div>
                </dl>
              </>
            ) : (
              <div className="rounded-lg border border-navy-grey bg-ice-blue/50 p-8 text-center space-y-2">
                <p className="font-heading text-sm font-semibold text-charcoal">
                  No File Selected
                </p>
                <p className="font-sans text-xs text-charcoal/75 leading-relaxed">
                  Choose an X-ray image or medical report on the left to inspect
                  its preview and technical file details here.
                </p>
              </div>
            )}

            <Alert variant="info" title="Backend Integration Note">
              Multipart file upload connects to Saniya&apos;s backend endpoint (
              <code className="font-medical">TODO(backend)</code>) in Phase 12.
            </Alert>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
