"use client";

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
  EmptyState,
  Input,
  Modal,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useDoctorAppointments,
  useUpdateDoctorAppointment,
} from "@/lib/queries/useDoctorPortal";
import type { DoctorAppointmentItem } from "@/types";

type StatusFilter = "all" | DoctorAppointmentItem["status"];

const STATUS_TABS: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "pending", label: "Pending Requests" },
  { value: "confirmed", label: "Confirmed" },
  { value: "rescheduled", label: "Rescheduled" },
  { value: "cancelled", label: "Cancelled" },
];

export default function DoctorAppointmentsPage() {
  const {
    data: appointments = [],
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useDoctorAppointments();

  const actionMutation = useUpdateDoctorAppointment();

  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [rescheduleTarget, setRescheduleTarget] =
    useState<DoctorAppointmentItem | null>(null);
  const [newDate, setNewDate] = useState("");
  const [newTimeSlot, setNewTimeSlot] = useState("");

  const filteredAppointments = useMemo(
    () =>
      appointments.filter(
        (appt) => statusFilter === "all" || appt.status === statusFilter,
      ),
    [appointments, statusFilter],
  );

  const handleAction = (
    appointmentId: string,
    action: "accept" | "reject" | "reschedule",
  ) => {
    actionMutation.reset();
    actionMutation.mutate({
      appointmentId,
      action,
      newDate: action === "reschedule" ? newDate : undefined,
      newTimeSlot: action === "reschedule" ? newTimeSlot : undefined,
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.doctor.dashboard}
        />
        <div className="flex items-center gap-2">
          <Badge variant="info">Schedule</Badge>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            isLoading={isFetching && !isLoading}
            loadingText="Refreshing..."
            onClick={() => refetch()}
          >
            Refresh
          </Button>
        </div>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Doctor Appointments
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Review patient consultation requests and accept, reject, or
          reschedule appointments.
        </p>
      </div>

      {actionMutation.isError && (
        <Alert variant="alert" title="Appointment Action Not Completed">
          {actionMutation.error.message}
        </Alert>
      )}

      {actionMutation.isSuccess && (
        <Alert variant="info" title="Appointment Updated">
          {actionMutation.data.message}
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Consultation Requests &amp; Schedule</CardTitle>
          <CardDescription>
            Filter appointments by current status.
          </CardDescription>

          <div
            role="tablist"
            aria-label="Filter doctor appointments"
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
          {isLoading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Loading appointments" />
              <span className="font-sans text-sm text-charcoal">
                Loading appointments...
              </span>
            </div>
          ) : isError ? (
            <Alert
              variant="alert"
              title="Unable to Load Appointments"
              action={
                <Button variant="danger" size="sm" onClick={() => refetch()}>
                  Retry
                </Button>
              }
            >
              {error.message}
            </Alert>
          ) : filteredAppointments.length === 0 ? (
            <EmptyState
              title="No Appointments Loaded Yet"
              description="Incoming patient appointment requests and confirmed consultations will appear here once connected to Saniya's backend."
              backendNote="TODO(backend): Connect GET /doctor/appointments and PATCH /doctor/appointments/:id"
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Patient</TableHead>
                  <TableHead>Date &amp; Slot</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredAppointments.map((appt) => (
                  <TableRow key={appt.id}>
                    <TableCell>
                      <div className="font-medium text-charcoal">
                        {appt.patientName}
                      </div>
                      <div className="font-medical text-xs text-charcoal/70">
                        {appt.reasonForVisit ?? `ID: ${appt.patientId}`}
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
                    <TableCell>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={actionMutation.isPending}
                          onClick={() => handleAction(appt.id, "accept")}
                        >
                          Accept
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={actionMutation.isPending}
                          onClick={() => {
                            setRescheduleTarget(appt);
                            setNewDate(appt.date);
                            setNewTimeSlot(appt.timeSlot);
                          }}
                        >
                          Reschedule
                        </Button>
                        <Button
                          variant="danger"
                          size="sm"
                          disabled={actionMutation.isPending}
                          onClick={() => handleAction(appt.id, "reject")}
                        >
                          Reject
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Modal
        isOpen={Boolean(rescheduleTarget)}
        onClose={() => setRescheduleTarget(null)}
        title="Reschedule Appointment"
        description={
          rescheduleTarget
            ? `Patient: ${rescheduleTarget.patientName}`
            : undefined
        }
        footer={
          <>
            <Button
              variant="outline"
              onClick={() => setRescheduleTarget(null)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!newDate || !newTimeSlot || actionMutation.isPending}
              isLoading={actionMutation.isPending}
              onClick={() => {
                if (rescheduleTarget) {
                  handleAction(rescheduleTarget.id, "reschedule");
                  setRescheduleTarget(null);
                }
              }}
            >
              Confirm Reschedule
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Input
            label="New Date"
            type="date"
            isMedicalData
            value={newDate}
            onChange={(e) => setNewDate(e.target.value)}
          />
          <Input
            label="New Time Slot"
            placeholder="e.g. 11:30 AM"
            isMedicalData
            value={newTimeSlot}
            onChange={(e) => setNewTimeSlot(e.target.value)}
          />
        </div>
      </Modal>
    </div>
  );
}
