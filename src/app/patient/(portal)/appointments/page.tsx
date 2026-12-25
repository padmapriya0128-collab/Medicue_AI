"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useMemo, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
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
  Textarea,
} from "@/components/ui";
import { API_BASE_URL } from "@/lib/api/client";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useBookPatientAppointment,
  usePatientAppointments,
  usePatientDoctors,
  useDoctorAvailability,
} from "@/lib/queries/usePatientHealthcare";
import {
  usePatientScans,
  useUploadPatientScan,
} from "@/lib/queries/usePatientRecords";
import {
  XRAY_ACCEPTED_MIME_TYPES,
  XRAY_MAX_SIZE_MB,
} from "@/lib/schemas/upload";
import {
  appointmentBookingSchema,
  CONSULTATION_TYPE_OPTIONS,
  type AppointmentBookingValues,
} from "@/lib/schemas/healthcareCommunity";
import type { AppointmentStatus } from "@/types";

type AppointmentFilter = "all" | AppointmentStatus;

function getLocalDateString(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function formatDoctorOptionLabel(fullName: string, specialty: string): string {
  const cleanName = fullName.trim().replace(/\s+/g, " ");
  const cleanSpec = specialty.trim().replace(/\s+/g, " ");
  if (!cleanSpec) return cleanName;
  // Avoid duplicating specialty if it is already appended to the name
  if (cleanName.toLowerCase().includes(cleanSpec.toLowerCase())) {
    return cleanName;
  }
  return `${cleanName} — ${cleanSpec}`;
}

const STATUS_TABS: { value: AppointmentFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "confirmed", label: "Confirmed" },
  { value: "pending", label: "Pending" },
  { value: "cancelled", label: "Cancelled" },
];

function AppointmentsContent() {
  const searchParams = useSearchParams();
  const initialDoctorId = searchParams.get("doctorId") ?? "";
  const initialDate = searchParams.get("date") ?? "";
  const initialSlot = searchParams.get("slot") ?? "";
  const todayLocal = useMemo(() => getLocalDateString(), []);

  const [statusFilter, setStatusFilter] = useState<AppointmentFilter>("all");
  const [attachMode, setAttachMode] = useState<"none" | "existing" | "upload">("none");
  const [newXrayError, setNewXrayError] = useState<string | null>(null);
  const [newXrayProgress, setNewXrayProgress] = useState<number>(0);
  const [uploadedScanMeta, setUploadedScanMeta] = useState<{
    id: string;
    title: string;
    scanCategory: string;
    uploadedAt: string;
    imageUrl?: string;
  } | null>(null);

  const { data: doctors = [], isLoading: isLoadingDoctors } =
    usePatientDoctors();
  const { data: patientScans = [] } = usePatientScans();
  const uploadScanMutation = useUploadPatientScan();
  const {
    data: appointments = [],
    isLoading: isLoadingAppointments,
    isFetching: isFetchingAppointments,
    isError: isAppointmentsError,
    error: appointmentsError,
    refetch: refetchAppointments,
  } = usePatientAppointments();

  const bookMutation = useBookPatientAppointment();

  const {
    register,
    control,
    handleSubmit,
    reset,
    setValue,
    formState: { errors },
  } = useForm<AppointmentBookingValues>({
    resolver: zodResolver(appointmentBookingSchema),
    defaultValues: {
      doctorId: initialDoctorId,
      appointmentDate: initialDate,
      timeSlot: initialSlot,
      consultationType: "in_person",
      reasonForVisit: "",
      attachedScanId: "",
    },
  });

  const selectedDoctorId = useWatch({ control, name: "doctorId" });
  const appointmentDate = useWatch({ control, name: "appointmentDate" });
  const consultationType = useWatch({ control, name: "consultationType" });
  const attachedScanId = useWatch({ control, name: "attachedScanId" }) ?? "";
  const attachedScan = useMemo(() => {
    const fromHistory = patientScans.find((s) => s.id === attachedScanId);
    if (fromHistory) return fromHistory;
    if (uploadedScanMeta && uploadedScanMeta.id === attachedScanId) {
      return uploadedScanMeta;
    }
    return null;
  }, [patientScans, attachedScanId, uploadedScanMeta]);
  const scanOptions = useMemo(() => {
    const options = patientScans.map((scan) => ({
      value: scan.id,
      label: `${scan.title} (${scan.scanCategory || "chest-xray"} · ${scan.uploadedAt.slice(0, 10)})`,
    }));
    if (
      uploadedScanMeta &&
      !options.some((opt) => opt.value === uploadedScanMeta.id)
    ) {
      options.unshift({
        value: uploadedScanMeta.id,
        label: `${uploadedScanMeta.title} (${uploadedScanMeta.scanCategory || "chest-xray"} · ${uploadedScanMeta.uploadedAt.slice(0, 10)})`,
      });
    }
    return options;
  }, [patientScans, uploadedScanMeta]);

  const handleNewXrayUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    setNewXrayError(null);
    if (!file) return;
    if (!XRAY_ACCEPTED_MIME_TYPES.includes(file.type)) {
      setNewXrayError("Unsupported file format. Please select PNG, JPG, JPEG, or DICOM.");
      return;
    }
    if (file.size > XRAY_MAX_SIZE_MB * 1024 * 1024) {
      setNewXrayError(`File exceeds ${XRAY_MAX_SIZE_MB} MB limit.`);
      return;
    }
    setNewXrayProgress(10);
    uploadScanMutation.mutate(
      {
        uploadMode: "xray",
        scanCategory: "chest-xray",
        file,
        onProgress: (pct) => setNewXrayProgress(pct),
      },
      {
        onSuccess: (uploaded) => {
          setUploadedScanMeta({
            id: uploaded.id,
            title: uploaded.title,
            scanCategory: uploaded.scanCategory || "chest-xray",
            uploadedAt: uploaded.uploadedAt,
            imageUrl: uploaded.imageUrl
              ? `${API_BASE_URL}${uploaded.imageUrl}`
              : undefined,
          });
          setValue("attachedScanId", uploaded.id, {
            shouldDirty: true,
            shouldValidate: true,
          });
          setAttachMode("existing");
          setNewXrayProgress(100);
        },
        onError: (err) => {
          setNewXrayProgress(0);
          setNewXrayError(err.message);
        },
      },
    );
  };
  const isPastDate = Boolean(appointmentDate && appointmentDate < todayLocal);

  const {
    data: availabilityData,
    isLoading: isLoadingAvailability,
    isFetching: isFetchingAvailability,
    isError: isAvailabilityError,
    refetch: refetchAvailability,
  } = useDoctorAvailability(
    selectedDoctorId,
    isPastDate ? "" : appointmentDate,
    consultationType,
  );

  const doctorOptions = useMemo(
    () =>
      doctors.map((doc) => ({
        value: doc.id,
        label: formatDoctorOptionLabel(doc.fullName, doc.specialty),
      })),
    [doctors],
  );

  const slotOptions = useMemo(() => {
    const slots = availabilityData?.slots ?? [];
    return slots.map((s) => ({ value: s, label: s }));
  }, [availabilityData]);

  // Reset previously selected timeSlot whenever doctor, date, or consultationType changes
  const prevSelectionRef = React.useRef<{
    doctorId: string;
    date: string;
    consultationType: string;
  }>({
    doctorId: initialDoctorId,
    date: "",
    consultationType: "in_person",
  });
  React.useEffect(() => {
    const prev = prevSelectionRef.current;
    if (
      prev.doctorId !== selectedDoctorId ||
      prev.date !== appointmentDate ||
      prev.consultationType !== consultationType
    ) {
      prevSelectionRef.current = {
        doctorId: selectedDoctorId,
        date: appointmentDate,
        consultationType,
      };
      if (initialSlot && selectedDoctorId === initialDoctorId && !appointmentDate) {
        return;
      }
      setValue("timeSlot", "");
    }
  }, [selectedDoctorId, appointmentDate, consultationType, setValue, initialDoctorId, initialSlot]);

  const hasNoSchedule = Boolean(
    selectedDoctorId &&
      appointmentDate &&
      !isPastDate &&
      !isLoadingAvailability &&
      !isFetchingAvailability &&
      !isAvailabilityError &&
      availabilityData &&
      availabilityData.hasSchedule === false,
  );

  const slotPlaceholder = !selectedDoctorId
    ? "Select a specialist first"
    : !appointmentDate
      ? "Select a preferred date first"
      : isPastDate
        ? "Please select today or a future date"
        : isLoadingAvailability || isFetchingAvailability
          ? "Checking available time slots..."
          : isAvailabilityError
            ? "Unable to load availability"
            : hasNoSchedule
              ? "Doctor has no configured schedule"
              : slotOptions.length > 0
                ? "Select an available time slot"
                : "No available slots for this date. Please select another date.";

  const filteredAppointments = useMemo(
    () =>
      appointments.filter(
        (appt) => statusFilter === "all" || appt.status === statusFilter,
      ),
    [appointments, statusFilter],
  );

  const onSubmit = (values: AppointmentBookingValues) => {
    bookMutation.reset();
    bookMutation.mutate(values);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="info">Healthcare</Badge>
          <Link href={ROUTES.patient.findDoctors}>
            <Button variant="outline" size="sm">
              Find Doctors
            </Button>
          </Link>
        </div>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Appointments &amp; Booking
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Select an available specialist time slot to request a consultation and
          track appointment statuses.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Consultation Booking Form */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Book Consultation</CardTitle>
            <CardDescription>
              Schedule an in-person visit or teleconsultation with a specialist.
            </CardDescription>
          </CardHeader>

          <CardContent>
            <form
              onSubmit={handleSubmit(onSubmit)}
              noValidate
              className="space-y-4"
            >
              <Select
                label="Specialist"
                placeholder={
                  isLoadingDoctors
                    ? "Loading specialists..."
                    : doctorOptions.length > 0
                      ? "Select a doctor"
                      : "No backend doctors loaded"
                }
                required
                disabled={
                  isLoadingDoctors ||
                  doctorOptions.length === 0 ||
                  bookMutation.isPending
                }
                options={doctorOptions}
                error={errors.doctorId?.message}
                {...register("doctorId")}
              />

              <Input
                label="Preferred Date"
                type="date"
                min={todayLocal}
                isMedicalData
                required
                disabled={bookMutation.isPending}
                error={
                  isPastDate
                    ? "Please select today or a future date."
                    : errors.appointmentDate?.message
                }
                {...register("appointmentDate")}
              />

              <Select
                label="Available Time Slot"
                placeholder={slotPlaceholder}
                required
                disabled={
                  slotOptions.length === 0 ||
                  isPastDate ||
                  bookMutation.isPending ||
                  isLoadingAvailability ||
                  isFetchingAvailability ||
                  isAvailabilityError
                }
                options={slotOptions}
                error={errors.timeSlot?.message}
                {...register("timeSlot")}
              />

              {(isLoadingAvailability || isFetchingAvailability) &&
                selectedDoctorId &&
                appointmentDate &&
                !isPastDate && (
                  <div className="flex items-center gap-2 text-xs font-sans text-medical-blue">
                    <Spinner size="sm" label="Checking available time slots" />
                    <span>Checking available time slots...</span>
                  </div>
                )}

              {isAvailabilityError &&
                selectedDoctorId &&
                appointmentDate &&
                !isPastDate && (
                  <Alert
                    variant="alert"
                    title="Unable to Load Availability"
                    action={
                      <Button
                        type="button"
                        variant="danger"
                        size="sm"
                        onClick={() => refetchAvailability()}
                      >
                        Retry
                      </Button>
                    }
                  >
                    Unable to load availability. Please try again.
                  </Alert>
                )}

              {hasNoSchedule && (
                <Alert variant="info" title="No Schedule Configured">
                  {availabilityData?.message ??
                    "This doctor has not configured an availability schedule yet."}
                </Alert>
              )}

              <Select
                label="Consultation Type"
                required
                disabled={bookMutation.isPending}
                options={CONSULTATION_TYPE_OPTIONS}
                error={errors.consultationType?.message}
                {...register("consultationType")}
              />

              <Textarea
                label="Reason for Visit (Optional)"
                rows={3}
                placeholder="Briefly describe your symptoms or reason for consulting..."
                disabled={bookMutation.isPending}
                error={errors.reasonForVisit?.message}
                {...register("reasonForVisit")}
              />

              {/* Optional Pre-Consultation X-Ray Attachment */}
              <div className="space-y-3 rounded-md border border-navy-grey bg-ice-blue/40 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-heading text-xs font-semibold text-charcoal">
                    Attach X-Ray (Optional)
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    <Button
                      type="button"
                      variant={attachMode === "existing" ? "primary" : "outline"}
                      size="sm"
                      onClick={() => setAttachMode("existing")}
                    >
                      Existing Scan
                    </Button>
                    <Button
                      type="button"
                      variant={attachMode === "upload" ? "primary" : "outline"}
                      size="sm"
                      onClick={() => setAttachMode("upload")}
                    >
                      Upload New
                    </Button>
                    {(attachedScanId || attachMode !== "none") && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setValue("attachedScanId", "");
                          setUploadedScanMeta(null);
                          setAttachMode("none");
                          setNewXrayError(null);
                          setNewXrayProgress(0);
                        }}
                      >
                        Remove
                      </Button>
                    )}
                  </div>
                </div>

                {attachMode === "existing" && (
                  <Select
                    label="Select from Scan History"
                    placeholder={
                      scanOptions.length > 0
                        ? "Choose an X-ray scan"
                        : "No uploaded scans available"
                    }
                    disabled={bookMutation.isPending || scanOptions.length === 0}
                    options={scanOptions}
                    value={attachedScanId}
                    onChange={(e) =>
                      setValue("attachedScanId", e.target.value, {
                        shouldDirty: true,
                        shouldValidate: true,
                      })
                    }
                  />
                )}

                {attachMode === "upload" && (
                  <div className="space-y-2">
                    <input
                      type="file"
                      accept=".png,.jpg,.jpeg,.dcm,image/png,image/jpeg,application/dicom"
                      disabled={uploadScanMutation.isPending || bookMutation.isPending}
                      onChange={handleNewXrayUpload}
                      className="block w-full text-xs font-sans text-charcoal file:mr-3 file:rounded-md file:border file:border-navy-grey file:bg-clinical-white file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-charcoal hover:file:bg-ice-blue cursor-pointer"
                    />
                    {(uploadScanMutation.isPending || newXrayProgress > 0) && (
                      <p className="font-medical text-[11px] text-medical-blue">
                        {uploadScanMutation.isPending
                          ? `Uploading X-ray... ${newXrayProgress}%`
                          : "X-ray uploaded and attached."}
                      </p>
                    )}
                    {newXrayError && (
                      <Alert variant="alert" title="X-Ray Upload Failed">
                        {newXrayError}
                      </Alert>
                    )}
                  </div>
                )}

                {attachedScan && (
                  <div className="flex items-center gap-3 rounded border border-navy-grey bg-clinical-white p-2">
                    {attachedScan.imageUrl && (
                      // Authenticated preview image
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={attachedScan.imageUrl}
                        alt={attachedScan.title}
                        className="h-14 w-14 rounded object-cover border border-navy-grey bg-charcoal shrink-0"
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="font-sans text-xs font-medium text-charcoal truncate">
                        {attachedScan.title}
                      </p>
                      <p className="font-medical text-[11px] text-charcoal/70">
                        {attachedScan.scanCategory || "chest-xray"} ·{" "}
                        {attachedScan.uploadedAt.slice(0, 10)}
                      </p>
                    </div>
                  </div>
                )}
              </div>

              {bookMutation.isError && (
                <Alert variant="alert" title="Booking Not Submitted">
                  {bookMutation.error.message}
                </Alert>
              )}

              {bookMutation.isSuccess && (
                <Alert variant="info" title="Booking Confirmed">
                  {bookMutation.data.message}
                </Alert>
              )}

              {doctorOptions.length === 0 && !isLoadingDoctors && (
                <Alert variant="info" title="No Doctors Available">
                  No doctor directory is currently available. Please try again
                  later or contact the clinic for help booking a consultation.
                </Alert>
              )}

              <div className="flex items-center justify-between gap-3 pt-2 border-t border-navy-grey">
                <Button
                  type="button"
                  variant="outline"
                  disabled={bookMutation.isPending}
                  onClick={() => {
                    reset();
                    bookMutation.reset();
                  }}
                >
                  Clear
                </Button>

                <Button
                  type="submit"
                  variant="primary"
                  disabled={uploadScanMutation.isPending}
                  isLoading={bookMutation.isPending}
                  loadingText="Submitting..."
                >
                  Confirm Booking
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Right: Appointments List & Status */}
        <Card className="lg:col-span-7">
          <CardHeader>
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <CardTitle>My Appointments</CardTitle>
                <CardDescription>
                  Track confirmed, pending, and cancelled consultations.
                </CardDescription>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  isLoading={isFetchingAppointments && !isLoadingAppointments}
                  loadingText="Refreshing..."
                  onClick={() => refetchAppointments()}
                >
                  Refresh
                </Button>
              </div>
            </div>

            <div
              role="tablist"
              aria-label="Filter appointments"
              className="mt-3 inline-flex flex-wrap rounded-md border border-navy-grey bg-ice-blue/50 p-1 gap-1"
            >
              {STATUS_TABS.map((tab) => {
                const active = statusFilter === tab.value;
                return (
                  <button
                    key={tab.value}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setStatusFilter(tab.value)}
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
          </CardHeader>

          <CardContent className="space-y-4">
            {isLoadingAppointments ? (
              <div className="py-12 flex items-center justify-center gap-2 text-medical-blue">
                <Spinner size="md" label="Loading appointments" />
                <span className="font-sans text-sm text-charcoal">
                  Loading appointments...
                </span>
              </div>
            ) : isAppointmentsError ? (
              <Alert
                variant="alert"
                title="Unable to Load Appointments"
                action={
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => refetchAppointments()}
                  >
                    Retry
                  </Button>
                }
              >
                {appointmentsError.message}
              </Alert>
            ) : filteredAppointments.length === 0 ? (
              <div className="space-y-4">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Doctor</TableHead>
                      <TableHead>Date &amp; Slot</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>Status</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    <TableRow>
                      <TableCell
                        colSpan={4}
                        className="text-center text-charcoal/65 py-6"
                      >
                        No appointment records available to display.
                      </TableCell>
                    </TableRow>
                  </TableBody>
                </Table>

                <EmptyState
                  title={
                    appointments.length === 0
                      ? "No Appointments Scheduled Yet"
                      : "No Appointments Match This Status"
                  }
                  description={
                    appointments.length === 0
                      ? "You do not have any consultations scheduled yet."
                      : "Try selecting another status filter above."
                  }
                  action={
                    appointments.length === 0 ? (
                      <Link href={ROUTES.patient.findDoctors}>
                        <Button variant="primary">Browse Specialists</Button>
                      </Link>
                    ) : (
                      <Button
                        variant="outline"
                        onClick={() => setStatusFilter("all")}
                      >
                        Show All Appointments
                      </Button>
                    )
                  }
                />
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Doctor</TableHead>
                    <TableHead>Date &amp; Slot</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredAppointments.map((appt) => (
                    <TableRow key={appt.id}>
                      <TableCell>
                        <div className="font-medium text-charcoal">
                          {appt.doctorName}
                        </div>
                        <div className="font-medical text-xs text-charcoal/70">
                          {appt.specialty}
                        </div>
                        {appt.reasonForVisit && (
                          <div className="mt-1 font-sans text-xs text-charcoal/80">
                            <span className="font-medium">Reason:</span>{" "}
                            {appt.reasonForVisit}
                          </div>
                        )}
                        {appt.attachedScanId && (
                          <div className="mt-1">
                            <Link
                              href={ROUTES.patient.xrayAnalysisForScan(
                                appt.attachedScanId,
                              )}
                              className="inline-flex items-center gap-1 rounded border border-medical-blue/30 bg-ice-blue px-2 py-0.5 text-[11px] font-medical text-medical-blue hover:underline"
                            >
                              Attached X-Ray:{" "}
                              {appt.attachedScanTitle || "View Scan"}
                            </Link>
                          </div>
                        )}
                      </TableCell>
                      <TableCell className="font-medical text-xs">
                        {new Date(appt.date).toLocaleDateString("en-IN", {
                          timeZone: "Asia/Kolkata",
                          year: "numeric",
                          month: "short",
                          day: "2-digit",
                        })}{" "}
                        · {appt.timeSlot} IST
                      </TableCell>
                      <TableCell className="font-sans text-xs">
                        {appt.consultationType === "in_person"
                          ? "In-Person"
                          : "Teleconsultation"}
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            appt.status === "confirmed"
                              ? "solid-primary"
                              : appt.status === "cancelled"
                                ? "alert"
                                : "info"
                          }
                        >
                          {appt.status}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export default function PatientAppointmentsPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading appointments" />
            <span className="font-sans text-sm text-charcoal">
              Loading appointments...
            </span>
          </CardContent>
        </Card>
      }
    >
      <AppointmentsContent />
    </Suspense>
  );
}
