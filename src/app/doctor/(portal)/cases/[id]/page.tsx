"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useParams } from "next/navigation";
import React, { Suspense, useEffect, useState } from "react";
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
  Input,
  Modal,
  Spinner,
  Textarea,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useDoctorCaseDetail,
  useSubmitDoctorCaseAction,
} from "@/lib/queries/useDoctorPortal";
import {
  doctorReportSchema,
  type DoctorReportInput,
} from "@/lib/schemas/doctor";

function DoctorCaseDetailContent() {
  const params = useParams<{ id: string }>();
  const caseId = params?.id ?? "";

  const {
    data: caseDetail,
    isLoading,
    isError,
    error,
    refetch,
  } = useDoctorCaseDetail(caseId);

  const actionMutation = useSubmitDoctorCaseAction();
  const [confirmAction, setConfirmAction] = useState<
    "approve_and_sign" | "reject" | null
  >(null);
  const [pendingReportValues, setPendingReportValues] =
    useState<DoctorReportInput | null>(null);

  const {
    register,
    handleSubmit,
    getValues,
    reset,
    trigger,
    formState: { errors },
  } = useForm<DoctorReportInput>({
    resolver: zodResolver(doctorReportSchema),
    defaultValues: {
      findings: "",
      observations: "",
      doctorNotes: "",
      signaturePinOrPassphrase: "",
    },
  });

  useEffect(() => {
    if (caseDetail?.doctorNotes) {
      reset((prev) => ({
        ...prev,
        doctorNotes: caseDetail.doctorNotes ?? "",
      }));
    }
  }, [caseDetail, reset]);

  const handleSaveDraftOrRequestInfo = async (
    action: "save_draft" | "request_info",
  ) => {
    const valid = await trigger(["findings", "observations"]);
    if (!valid) return;
    actionMutation.reset();
    actionMutation.mutate({
      caseId,
      action,
      report: getValues(),
    });
  };

  const handleOpenConfirm = (action: "approve_and_sign" | "reject") => {
    handleSubmit((values) => {
      setPendingReportValues(values);
      setConfirmAction(action);
    })();
  };

  const executeConfirmedAction = () => {
    if (!confirmAction || !pendingReportValues) return;
    actionMutation.reset();
    actionMutation.mutate({
      caseId,
      action: confirmAction,
      report: pendingReportValues,
    });
    setConfirmAction(null);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Pending Cases"
          fallbackHref={ROUTES.doctor.pendingCases}
        />
        <Badge variant="info">Case #{caseId || "N/A"}</Badge>
      </div>

      {isLoading ? (
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading case details" />
            <span className="font-sans text-sm text-charcoal">
              Loading patient case...
            </span>
          </CardContent>
        </Card>
      ) : isError ? (
        <Alert
          variant="alert"
          title="Unable to Load Case"
          action={
            <Button variant="danger" size="sm" onClick={() => refetch()}>
              Retry
            </Button>
          }
        >
          {error.message}
        </Alert>
      ) : !caseDetail ? (
        <Card>
          <CardHeader>
            <CardTitle>Patient Case Unavailable</CardTitle>
            <CardDescription>
              Requested Case ID: {caseId || "Unspecified"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <EmptyState
              title="No Case Data Returned"
              description="Uploaded patient X-rays, AI preliminary findings, prior scan history, and report verification controls will load once connected to Saniya's backend."
              backendNote="TODO(backend): Connect GET /doctor/cases/:id and POST /doctor/cases/:id/review"
              action={
                <Link href={ROUTES.doctor.pendingCases}>
                  <Button variant="primary">Return to Pending Cases</Button>
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-6">
          {/* Case Header Summary */}
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-medical text-xs uppercase tracking-wider text-medical-blue mb-1">
                    Patient: {caseDetail.patientName} ({caseDetail.patientId})
                  </p>
                  <CardTitle className="text-xl">
                    {caseDetail.scanTitle}
                  </CardTitle>
                  <CardDescription>
                    Submitted: {caseDetail.submittedAt}
                    {caseDetail.patientNote
                      ? ` · Patient Note: "${caseDetail.patientNote}"`
                      : ""}
                  </CardDescription>
                </div>
                <Badge
                  variant={
                    caseDetail.status === "verified" ? "solid-primary" : "info"
                  }
                >
                  {caseDetail.status === "verified"
                    ? "Doctor Verified"
                    : caseDetail.status.replace("_", " ")}
                </Badge>
              </div>
            </CardHeader>
          </Card>

          <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
            {/* Left: X-ray Viewer + AI Preliminary Findings */}
            <div className="xl:col-span-7 space-y-6">
              <XrayViewer
                title={`CASE #${caseDetail.id} · ${caseDetail.scanTitle}`}
                imageUrl={caseDetail.imageUrl}
                heatmapUrl={caseDetail.heatmapUrl}
                imageQuality={caseDetail.imageQuality}
                viewType={caseDetail.viewType}
                exposure={caseDetail.exposure}
                resolution={caseDetail.resolution}
              />

              <Card>
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle>AI-Generated Preliminary Findings</CardTitle>
                    <Badge variant="alert">AI Suggestion Only</Badge>
                  </div>
                  <CardDescription>
                    Displayed separately from your verified clinical assessment.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <Alert variant="alert" title="Clinical Disclaimer">
                    AI findings are preliminary suggestions and do not
                    constitute a confirmed diagnosis.
                  </Alert>

                  {caseDetail.aiFindings.length > 0 ? (
                    <ol className="list-decimal pl-5 space-y-2 text-sm font-sans text-charcoal">
                      {caseDetail.aiFindings.map((f) => (
                        <li key={f.id}>
                          <span className="font-semibold">{f.label}: </span>
                          {f.description}
                        </li>
                      ))}
                    </ol>
                  ) : (
                    <p className="font-sans text-sm text-charcoal/75">
                      No AI preliminary findings attached to this case.
                    </p>
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Right: Doctor Report Preparation & Approval Workflow */}
            <div className="xl:col-span-5 space-y-6">
              <Card>
                <CardHeader>
                  <CardTitle>Doctor Report Preparation &amp; Sign-Off</CardTitle>
                  <CardDescription>
                    Enter your verified clinical findings, save a draft, or
                    approve and digitally sign.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <form noValidate className="space-y-4">
                    <Textarea
                      label="Clinical Findings"
                      rows={4}
                      required
                      disabled={actionMutation.isPending}
                      error={errors.findings?.message}
                      {...register("findings")}
                    />

                    <Textarea
                      label="Observations & Recommendations"
                      rows={3}
                      required
                      disabled={actionMutation.isPending}
                      error={errors.observations?.message}
                      {...register("observations")}
                    />

                    <Textarea
                      label="Additional Doctor Notes (Optional)"
                      rows={2}
                      disabled={actionMutation.isPending}
                      error={errors.doctorNotes?.message}
                      {...register("doctorNotes")}
                    />

                    <Input
                      label="Digital Signature Reference (Placeholder)"
                      placeholder="Clinician signature token / PIN (TODO(backend))"
                      isMedicalData
                      disabled={actionMutation.isPending}
                      error={errors.signaturePinOrPassphrase?.message}
                      {...register("signaturePinOrPassphrase")}
                    />

                    {actionMutation.isError && (
                      <Alert variant="alert" title="Action Not Completed">
                        {actionMutation.error.message}
                      </Alert>
                    )}

                    {actionMutation.isSuccess && (
                      <Alert variant="info" title="Review Action Recorded">
                        {actionMutation.data.message}
                      </Alert>
                    )}

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2 border-t border-navy-grey">
                      <Button
                        type="button"
                        variant="outline"
                        disabled={actionMutation.isPending}
                        onClick={() => handleSaveDraftOrRequestInfo("save_draft")}
                      >
                        Save Draft
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        disabled={actionMutation.isPending}
                        onClick={() =>
                          handleSaveDraftOrRequestInfo("request_info")
                        }
                      >
                        Request More Info
                      </Button>
                      <Button
                        type="button"
                        variant="danger"
                        disabled={actionMutation.isPending}
                        onClick={() => handleOpenConfirm("reject")}
                      >
                        Reject Case
                      </Button>
                      <Button
                        type="button"
                        variant="primary"
                        isLoading={actionMutation.isPending}
                        onClick={() => handleOpenConfirm("approve_and_sign")}
                      >
                        Approve &amp; Sign
                      </Button>
                    </div>
                  </form>
                </CardContent>
              </Card>
            </div>
          </div>
        </div>
      )}

      <Modal
        isOpen={Boolean(confirmAction)}
        onClose={() => setConfirmAction(null)}
        title={
          confirmAction === "approve_and_sign"
            ? "Confirm Report Approval & Signature"
            : "Confirm Case Rejection"
        }
        description="This action updates the patient's report status once confirmed by the backend."
        footer={
          <>
            <Button variant="outline" onClick={() => setConfirmAction(null)}>
              Cancel
            </Button>
            <Button
              variant={
                confirmAction === "approve_and_sign" ? "primary" : "danger"
              }
              onClick={executeConfirmedAction}
            >
              {confirmAction === "approve_and_sign"
                ? "Confirm Approve & Sign"
                : "Confirm Reject"}
            </Button>
          </>
        }
      >
        <p className="text-sm text-charcoal/85">
          {confirmAction === "approve_and_sign"
            ? "The verified report will only be marked as doctor-signed after the backend confirms the operation."
            : "Are you sure you want to reject this case?"}
        </p>
      </Modal>
    </div>
  );
}

export default function DoctorCaseDetailPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading case" />
            <span className="font-sans text-sm text-charcoal">
              Loading case...
            </span>
          </CardContent>
        </Card>
      }
    >
      <DoctorCaseDetailContent />
    </Suspense>
  );
}
