"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import React, { Suspense, useState } from "react";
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
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useDoctorAvailability,
  usePatientDoctorProfile,
} from "@/lib/queries/usePatientHealthcare";
import { CONSULTATION_TYPE_OPTIONS } from "@/lib/schemas/healthcareCommunity";

function getTodayLocalDate(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function DoctorProfileContent() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const doctorId = params?.id ?? "";
  const todayLocal = React.useMemo(() => getTodayLocalDate(), []);
  const [selectedDate, setSelectedDate] = useState(todayLocal);
  const [consultationType, setConsultationType] = useState<
    "in_person" | "teleconsultation"
  >("in_person");
  const [selectedSlot, setSelectedSlot] = useState("");

  const {
    data: doctor,
    isLoading,
    isError,
    error,
    refetch,
  } = usePatientDoctorProfile(doctorId);

  const isPastDate = Boolean(selectedDate && selectedDate < todayLocal);
  const {
    data: availability,
    isLoading: isLoadingAvailability,
    isFetching: isFetchingAvailability,
    isError: isAvailabilityError,
    refetch: refetchAvailability,
  } = useDoctorAvailability(
    doctorId,
    isPastDate ? "" : selectedDate,
    consultationType,
  );

  const liveSlots = availability?.slots ?? [];
  const hasNoSchedule =
    Boolean(selectedDate) &&
    !isPastDate &&
    !isLoadingAvailability &&
    !isFetchingAvailability &&
    !isAvailabilityError &&
    availability?.hasSchedule === false;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Find Doctors"
          fallbackHref={ROUTES.patient.findDoctors}
        />
        <Badge variant="info">Doctor Profile</Badge>
      </div>

      {isLoading ? (
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading doctor profile" />
            <span className="font-sans text-sm text-charcoal">
              Loading doctor profile...
            </span>
          </CardContent>
        </Card>
      ) : isError ? (
        <Alert
          variant="alert"
          title="Unable to Load Doctor Profile"
          action={
            <Button variant="danger" size="sm" onClick={() => refetch()}>
              Retry
            </Button>
          }
        >
          {error.message}
        </Alert>
      ) : !doctor ? (
        <Card>
          <CardHeader>
            <p className="font-medical text-xs uppercase tracking-wider text-medical-blue mb-1">
              Healthcare · Specialist Profile
            </p>
            <CardTitle>Doctor Profile Unavailable</CardTitle>
            <CardDescription>
              Requested specialist ID: {doctorId || "Unspecified"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <EmptyState
              title="No Doctor Profile Data Returned"
              description="The requested specialist profile could not be retrieved. It may no longer be available."
              action={
                <div className="flex flex-wrap items-center justify-center gap-2">
                  <Link href={ROUTES.patient.findDoctors}>
                    <Button variant="primary">Return to Find Doctors</Button>
                  </Link>
                  <Link href={ROUTES.patient.appointments}>
                    <Button variant="secondary">Go to Appointments</Button>
                  </Link>
                </div>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left: Doctor Details */}
          <Card className="lg:col-span-7">
            <CardHeader>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-medical text-xs uppercase tracking-wider text-medical-blue mb-1">
                    {doctor.specialty}
                  </p>
                  <CardTitle className="text-xl">{doctor.fullName}</CardTitle>
                  <CardDescription>
                    {doctor.qualifications} · {doctor.experienceYears} years
                    experience
                  </CardDescription>
                </div>
                {doctor.rating !== undefined && (
                  <Badge variant="solid-primary">
                    ★ {doctor.rating.toFixed(1)}
                  </Badge>
                )}
              </div>
            </CardHeader>

            <CardContent className="space-y-5">
              {doctor.bio && (
                <p className="font-sans text-sm text-charcoal leading-relaxed">
                  {doctor.bio}
                </p>
              )}

              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-md border border-navy-grey bg-ice-blue/50 p-4 font-medical text-xs">
                <div>
                  <dt className="text-charcoal/65 uppercase">
                    Hospital / Clinic
                  </dt>
                  <dd className="text-charcoal font-medium mt-0.5">
                    {doctor.clinicOrHospital}
                  </dd>
                </div>
                <div>
                  <dt className="text-charcoal/65 uppercase">Location</dt>
                  <dd className="text-charcoal font-medium mt-0.5">
                    {doctor.location}
                  </dd>
                </div>
                <div>
                  <dt className="text-charcoal/65 uppercase">Languages</dt>
                  <dd className="text-charcoal font-medium mt-0.5">
                    {doctor.languages?.join(", ") || "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-charcoal/65 uppercase">
                    Consultation Fee
                  </dt>
                  <dd className="text-charcoal font-medium mt-0.5">
                    {doctor.consultationFeeLabel ?? "Confirmed at booking"}
                  </dd>
                </div>
              </dl>
            </CardContent>
          </Card>

          {/* Right: Availability & Booking Navigation */}
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle>Available Time Slots</CardTitle>
              <CardDescription>
                Select an available consultation time or open the booking link.
              </CardDescription>
            </CardHeader>

            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Input
                  label="Preferred Date"
                  type="date"
                  min={todayLocal}
                  value={selectedDate}
                  onChange={(e) => {
                    setSelectedDate(e.target.value);
                    setSelectedSlot("");
                  }}
                />
                <Select
                  label="Consultation Type"
                  options={CONSULTATION_TYPE_OPTIONS}
                  value={consultationType}
                  onChange={(e) => {
                    setConsultationType(
                      e.target.value === "teleconsultation"
                        ? "teleconsultation"
                        : "in_person",
                    );
                    setSelectedSlot("");
                  }}
                />
              </div>

              {isPastDate ? (
                <Alert variant="alert" title="Invalid Date">
                  Please select today or a future date to check availability.
                </Alert>
              ) : isLoadingAvailability || isFetchingAvailability ? (
                <div className="py-4 flex items-center gap-2 text-medical-blue">
                  <Spinner size="sm" label="Checking available time slots" />
                  <span className="font-sans text-xs text-charcoal">
                    Checking available time slots...
                  </span>
                </div>
              ) : isAvailabilityError ? (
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
              ) : hasNoSchedule ? (
                <Alert variant="info" title="No Schedule Configured">
                  {availability?.message ??
                    "This doctor has not configured an availability schedule yet. Please check back later."}
                </Alert>
              ) : liveSlots.length > 0 ? (
                <div className="grid grid-cols-2 gap-2">
                  {liveSlots.map((slot) => {
                    const isSelected = selectedSlot === slot;
                    return (
                      <button
                        key={slot}
                        type="button"
                        onClick={() => setSelectedSlot(slot)}
                        className={`h-10 px-3 rounded-md border text-xs font-medical transition-colors duration-150 cursor-pointer ${
                          isSelected
                            ? "bg-medical-blue text-clinical-white border-medical-blue"
                            : "bg-clinical-white text-charcoal border-navy-grey hover:bg-ice-blue hover:border-medical-blue"
                        }`}
                      >
                        {slot}
                      </button>
                    );
                  })}
                </div>
              ) : (
                <p className="font-sans text-sm text-charcoal/75">
                  No available slots for this date. Please select another date.
                </p>
              )}

              {doctor.bookingUrl ? (
                <a
                  href={doctor.bookingUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block"
                >
                  <Button variant="primary" size="lg" fullWidth>
                    Proceed to External Booking Link
                  </Button>
                </a>
              ) : (
                <Button
                  type="button"
                  variant="primary"
                  size="lg"
                  fullWidth
                  onClick={() => {
                    const dateParam = selectedDate
                      ? `&date=${encodeURIComponent(selectedDate)}`
                      : "";
                    const slotParam = selectedSlot
                      ? `&slot=${encodeURIComponent(selectedSlot)}`
                      : "";
                    router.push(
                      `${ROUTES.patient.appointmentsForDoctor(doctor.id)}${dateParam}${slotParam}`,
                    );
                  }}
                >
                  Book Consultation
                </Button>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

export default function PatientDoctorProfilePage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading doctor profile" />
            <span className="font-sans text-sm text-charcoal">
              Loading doctor profile...
            </span>
          </CardContent>
        </Card>
      }
    >
      <DoctorProfileContent />
    </Suspense>
  );
}
