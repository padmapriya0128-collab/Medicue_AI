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
  FileUploadZone,
  Select,
  Spinner,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useDoctorMyScans,
  useDoctorUploadPatients,
  useDoctorUploadScan,
} from "@/lib/queries/useDoctorUploads";
import {
  SCAN_CATEGORY_OPTIONS,
  XRAY_ACCEPTED_MIME_TYPES,
  XRAY_MAX_SIZE_MB,
} from "@/lib/schemas/upload";

type UploadMode = "patient" | "independent";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function DoctorUploadXrayPage() {
  const [mode, setMode] = useState<UploadMode>("patient");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | undefined>(undefined);
  const [scanCategory, setScanCategory] = useState("chest-xray");
  const [patientId, setPatientId] = useState("");
  const [progress, setProgress] = useState(0);

  const patientsQuery = useDoctorUploadPatients();
  const myScansQuery = useDoctorMyScans();
  const uploadMutation = useDoctorUploadScan();

  const patientOptions = useMemo(
    () => (patientsQuery.data ?? []).map((p) => ({ value: p.id, label: p.fullName })),
    [patientsQuery.data],
  );

  const handleFileSelect = (file: File | null, validationError?: string) => {
    uploadMutation.reset();
    setProgress(0);
    setSelectedFile(file);
    setFileError(validationError);
  };

  const executeUpload = () => {
    if (!selectedFile) {
      setFileError("Please select an X-ray file before uploading.");
      return;
    }
    if (mode === "patient" && !patientId) {
      setFileError("Please select an existing patient for this upload.");
      return;
    }
    setFileError(undefined);
    uploadMutation.mutate(
      {
        file: selectedFile,
        scanCategory,
        patientId: mode === "patient" ? patientId : undefined,
        onProgress: setProgress,
      },
      {
        onSuccess: () => {
          setSelectedFile(null);
          setProgress(0);
        },
        onError: () => {
          setProgress(0);
        },
      },
    );
  };

  const uploading = uploadMutation.isPending;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to My X-ray Analysis"
          fallbackHref={ROUTES.doctor.myXrayAnalysis}
        />
        <Badge variant="info">Doctor Portal</Badge>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal inline-flex items-center gap-2.5">
          <span className="text-medical-blue">+</span>
          <span>Upload X-ray</span>
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Upload a scan for an existing patient, or add an independent
          doctor-only scan. Upload success is separate from AI analysis.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <button
          type="button"
          onClick={() => setMode("patient")}
          className={`rounded-lg border p-4 text-left transition-colors ${
            mode === "patient"
              ? "border-medical-blue bg-ice-blue/60"
              : "border-navy-grey bg-clinical-white hover:border-medical-blue/60"
          }`}
        >
          <p className="font-heading text-sm font-semibold text-charcoal">
            Option A — Upload for an existing patient
          </p>
          <p className="font-sans text-xs text-charcoal/70 mt-1">
            Select a patient you are authorized to treat, then upload.
          </p>
        </button>
        <button
          type="button"
          onClick={() => setMode("independent")}
          className={`rounded-lg border p-4 text-left transition-colors ${
            mode === "independent"
              ? "border-medical-blue bg-ice-blue/60"
              : "border-navy-grey bg-clinical-white hover:border-medical-blue/60"
          }`}
        >
          <p className="font-heading text-sm font-semibold text-charcoal">
            Option B — Independent doctor upload
          </p>
          <p className="font-sans text-xs text-charcoal/70 mt-1">
            Upload without a patient. Stored in your private workspace.
          </p>
        </button>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-7 space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>
                {mode === "patient"
                  ? "Upload for existing patient"
                  : "Independent doctor upload"}
              </CardTitle>
              <CardDescription>
                {mode === "patient"
                  ? "The scan will be linked to the selected patient and visible to them and to you."
                  : "The scan will not be linked to any patient and is visible only to you."}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {mode === "patient" && (
                <Select
                  label="Patient"
                  placeholder={
                    patientsQuery.isLoading
                      ? "Loading patients..."
                      : "Select a patient"
                  }
                  options={patientOptions}
                  value={patientId}
                  onChange={(event) => setPatientId(event.target.value)}
                  disabled={patientsQuery.isLoading || uploading}
                  error={
                    patientsQuery.isError
                      ? patientsQuery.error.message
                      : !patientId
                        ? undefined
                        : undefined
                  }
                />
              )}

              <Select
                label="Scan category"
                options={SCAN_CATEGORY_OPTIONS}
                value={scanCategory}
                onChange={(event) => setScanCategory(event.target.value)}
                disabled={uploading}
              />

              <FileUploadZone
                label="X-ray file"
                helperText="PNG, JPG, JPEG or DICOM. Max 15 MB."
                accept=".png,.jpg,.jpeg,.dcm"
                acceptedMimeTypes={XRAY_ACCEPTED_MIME_TYPES}
                maxSizeMB={XRAY_MAX_SIZE_MB}
                selectedFile={selectedFile}
                error={fileError}
                isUploading={uploading}
                disabled={uploading}
                onFileSelect={handleFileSelect}
              />

              <div className="flex flex-wrap items-center gap-3">
                <Button
                  type="button"
                  variant="primary"
                  isLoading={uploading}
                  loadingText="Uploading..."
                  disabled={!selectedFile || (mode === "patient" && !patientId)}
                  onClick={executeUpload}
                >
                  Upload X-ray
                </Button>
                {selectedFile && (
                  <span className="font-sans text-xs text-charcoal/70">
                    {selectedFile.name} · {formatFileSize(selectedFile.size)}
                  </span>
                )}
                {uploading && (
                  <span className="flex items-center gap-2 font-sans text-xs text-medical-blue">
                    <Spinner size="sm" label="Uploading" />
                    {progress}%
                  </span>
                )}
              </div>

              {uploadMutation.isError && (
                <Alert variant="alert" title="Upload Failed">
                  {uploadMutation.error.message}
                </Alert>
              )}
              {uploadMutation.isSuccess && (
                <Alert variant="info" title="Upload Successful">
                  Your scan was uploaded securely. AI preliminary analysis runs
                  on demand when you open this scan in My X-ray Analysis (while
                  the hosted inference service is enabled and online).
                </Alert>
              )}
            </CardContent>
          </Card>

          {patientsQuery.isError && mode === "patient" && (
            <Alert
              variant="alert"
              title="Unable to Load Patients"
              action={
                <Button variant="danger" size="sm" onClick={() => patientsQuery.refetch()}>
                  Retry
                </Button>
              }
            >
              {patientsQuery.error.message}
            </Alert>
          )}
        </div>

        <div className="xl:col-span-5">
          <Card>
            <CardHeader>
              <CardTitle>My independent uploads</CardTitle>
              <CardDescription>
                Doctor-only scans not linked to any patient.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {myScansQuery.isLoading ? (
                <div className="flex items-center gap-2 text-medical-blue">
                  <Spinner size="sm" label="Loading uploads" />
                  <span className="font-sans text-sm text-charcoal">
                    Loading your uploads...
                  </span>
                </div>
              ) : myScansQuery.isError ? (
                <Alert
                  variant="alert"
                  title="Unable to Load Uploads"
                  action={
                    <Button variant="danger" size="sm" onClick={() => myScansQuery.refetch()}>
                      Retry
                    </Button>
                  }
                >
                  {myScansQuery.error.message}
                </Alert>
              ) : myScansQuery.data && myScansQuery.data.length === 0 ? (
                <p className="font-sans text-sm text-charcoal/70">
                  You have no independent uploads yet.
                </p>
              ) : (
                <ul className="divide-y divide-navy-grey">
                  {(myScansQuery.data ?? []).map((scan) => (
                    <li key={scan.id} className="py-2 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <p className="font-sans text-sm font-medium text-charcoal truncate">
                          {scan.title}
                        </p>
                        <p className="font-medical text-xs text-charcoal/70">
                          {scan.scanCategory || "Scan"} · {scan.uploadedAt}
                        </p>
                      </div>
                      <Link href={`/doctor/my-xray-analysis?scanId=${scan.id}`}>
                        <Button variant="outline" size="sm">
                          View
                        </Button>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
