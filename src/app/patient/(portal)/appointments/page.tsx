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
import { ROUTES } from "@/lib/navigation/routes";
import {
  useBookPatientAppointment,
  usePatientAppointments,
  usePatientDoctorProfile,
  usePatientDoctors,
} from "@/lib/queries/usePatientHealthcare";
import {
  appointmentBookingSchema,
  CONSULTATION_TYPE_OPTIONS,
  type AppointmentBookingValues,
} from "@/lib/schemas/healthcareCommunity";
import type { AppointmentStatus } from "@/types";

type AppointmentFilter = "all" | AppointmentStatus;

const STATUS_TABS: { value: AppointmentFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "confirmed", label: "Confirmed" },
  { value: "pending", label: "Pending" },
  { value: "cancelled", label: "Cancelled" },
];

function AppointmentsContent() {
  const searchParams = useSearchParams();
  const initialDoctorId = searchParams.get("doctorId") ?? "";
  const initialSlot = searchParams.get("slot") ?? "";

  const [statusFilter, setStatusFilter] = useState<AppointmentFilter>("all");

  const { data: doctors = [], isLoading: isLoadingDoctors } =
    usePatientDoctors();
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
    formState: { errors },
  } = useForm<AppointmentBookingValues>({
    resolver: zodResolver(appointmentBookingSchema),
    defaultValues: {
      doctorId: initialDoctorId,
      appointmentDate: "",
      timeSlot: initialSlot,
      consultationType: "in_person",
      reasonForVisit: "",
    },
  });

  const selectedDoctorId = useWatch({ control, name: "doctorId" });
  const { data: selectedDoctorProfile } =
    usePatientDoctorProfile(selectedDoctorId);

  const doctorOptions = useMemo(
    () =>
      doctors.map((doc) => ({
        value: doc.id,
        label: `${doc.fullName} — ${doc.specialty}`,
      })),
    [doctors],
  );

  const slotOptions = useMemo(() => {
    const slots = selectedDoctorProfile?.availableSlots ?? [];
    if (initialSlot && !slots.includes(initialSlot)) {
      return [
        { value: initialSlot, label: initialSlot },
        ...slots.map((s) => ({ value: s, label: s })),
      ];
    }
    return slots.map((s) => ({ value: s, label: s }));
  }, [selectedDoctorProfile, initialSlot]);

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
                isMedicalData
                required
                disabled={bookMutation.isPending}
                error={errors.appointmentDate?.message}
                {...register("appointmentDate")}
              />

              <Select
                label="Available Time Slot"
                placeholder={
                  slotOptions.length > 0
                    ? "Select an available slot"
                    : "No backend slots available"
                }
                required
                disabled={slotOptions.length === 0 || bookMutation.isPending}
                options={slotOptions}
                error={errors.timeSlot?.message}
                {...register("timeSlot")}
              />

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
                placeholder="Briefly describe your symptoms or attach scan reference..."
                disabled={bookMutation.isPending}
                error={errors.reasonForVisit?.message}
                {...register("reasonForVisit")}
              />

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
                <Alert variant="info" title="Awaiting Doctor Directory">
                  Live doctor and time-slot lists connect to Saniya&apos;s
                  backend in Phase 12 (
                  <code className="font-medical">TODO(backend)</code>).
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
                      ? "Your booked consultations and confirmation statuses will appear here once connected to the backend."
                      : "Try selecting another status filter above."
                  }
                  backendNote={
                    appointments.length === 0
                      ? "TODO(backend): Connect GET /patient/appointments in Phase 12"
                      : undefined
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
                      </TableCell>
                      <TableCell className="font-medical text-xs">
                        {appt.date} · {appt.timeSlot}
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
