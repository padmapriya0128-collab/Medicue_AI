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
  Spinner,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import { usePatientDoctorProfile } from "@/lib/queries/usePatientHealthcare";

function DoctorProfileContent() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const doctorId = params?.id ?? "";
  const [selectedSlot, setSelectedSlot] = useState("");

  const {
    data: doctor,
    isLoading,
    isError,
    error,
    refetch,
  } = usePatientDoctorProfile(doctorId);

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
              description="Specialist qualifications, clinical experience, location, and live appointment slots will appear here once connected to Saniya's backend."
              backendNote="TODO(backend): Connect GET /patient/doctors/:id via TanStack Query in Phase 12"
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
              {doctor.availableSlots.length > 0 ? (
                <div className="grid grid-cols-2 gap-2">
                  {doctor.availableSlots.map((slot) => {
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
                  No open time slots published for this specialist right now.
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
                    const slotParam = selectedSlot
                      ? `&slot=${encodeURIComponent(selectedSlot)}`
                      : "";
                    router.push(
                      `${ROUTES.patient.appointmentsForDoctor(doctor.id)}${slotParam}`,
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
