"use client";

import Link from "next/link";
import React, { useState } from "react";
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
import { usePatientDoctors } from "@/lib/queries/usePatientHealthcare";
import { DOCTOR_SPECIALTY_OPTIONS } from "@/lib/schemas/healthcareCommunity";

export default function PatientFindDoctorsPage() {
  const [searchQuery, setSearchQuery] = useState("");
  const [specialty, setSpecialty] = useState("");
  const [location, setLocation] = useState("");

  const {
    data: doctors = [],
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = usePatientDoctors({
    query: searchQuery.trim() || undefined,
    specialty: specialty || undefined,
    location: location.trim() || undefined,
  });

  const hasActiveFilters = Boolean(
    searchQuery.trim() || specialty || location.trim(),
  );

  const handleResetFilters = () => {
    setSearchQuery("");
    setSpecialty("");
    setLocation("");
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
          <Link href={ROUTES.patient.appointments}>
            <Button variant="primary" size="sm">
              My Appointments
            </Button>
          </Link>
        </div>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Find Nearby Doctors
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Search for specialists by medical specialty or location, review doctor
          profiles, and book consultations.
        </p>
      </div>

      {/* Search & Filter Controls */}
      <Card>
        <CardHeader>
          <CardTitle>Search Specialists</CardTitle>
          <CardDescription>
            Filter specialists by specialty, city/location, or doctor name.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Input
              label="Doctor Name or Clinic"
              type="search"
              placeholder="Search by name or clinic..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />

            <Select
              label="Specialty"
              options={DOCTOR_SPECIALTY_OPTIONS}
              value={specialty}
              onChange={(e) => setSpecialty(e.target.value)}
            />

            <Input
              label="Location"
              type="text"
              placeholder="City, area, or postal code..."
              value={location}
              onChange={(e) => setLocation(e.target.value)}
            />
          </div>

          {hasActiveFilters && (
            <div className="flex items-center justify-end">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleResetFilters}
              >
                Reset Filters
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Results Area */}
      {isLoading ? (
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Searching specialists" />
            <span className="font-sans text-sm text-charcoal">
              Searching specialists...
            </span>
          </CardContent>
        </Card>
      ) : isError ? (
        <Alert
          variant="alert"
          title="Unable to Load Doctors"
          action={
            <Button variant="danger" size="sm" onClick={() => refetch()}>
              Retry
            </Button>
          }
        >
          {error.message}
        </Alert>
      ) : doctors.length === 0 ? (
        <EmptyState
          title={
            hasActiveFilters
              ? "No Matching Doctors Found"
              : "No Doctor Profiles Loaded Yet"
          }
          description={
            hasActiveFilters
              ? "No specialists matched your current filters. Try clearing filters or searching another location."
              : "Nearby specialist listings, availability schedules, and booking links will populate here once connected to Saniya's backend."
          }
          backendNote="TODO(backend): Connect GET /patient/doctors via TanStack Query in Phase 12"
          action={
            <div className="flex flex-wrap items-center justify-center gap-2">
              {hasActiveFilters && (
                <Button variant="outline" onClick={handleResetFilters}>
                  Reset Filters
                </Button>
              )}
              <Link href={ROUTES.patient.appointments}>
                <Button variant="primary">Go to Appointments</Button>
              </Link>
            </div>
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {doctors.map((doctor) => (
            <Card key={doctor.id} className="flex flex-col justify-between">
              <CardHeader>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <CardTitle>{doctor.fullName}</CardTitle>
                    <CardDescription>
                      {doctor.specialty} · {doctor.experienceYears} yrs exp
                    </CardDescription>
                  </div>
                  {doctor.rating !== undefined && (
                    <Badge variant="info">★ {doctor.rating.toFixed(1)}</Badge>
                  )}
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                <dl className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 font-medical text-xs">
                  <div>
                    <dt className="text-charcoal/65 uppercase">
                      Qualifications
                    </dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {doctor.qualifications}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-charcoal/65 uppercase">Clinic</dt>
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
                    <dt className="text-charcoal/65 uppercase">Availability</dt>
                    <dd className="text-medical-blue font-medium mt-0.5">
                      {doctor.nextAvailableLabel ?? "Check profile"}
                    </dd>
                  </div>
                </dl>

                <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-navy-grey">
                  <Link href={ROUTES.patient.doctorProfile(doctor.id)}>
                    <Button variant="secondary" size="sm">
                      View Profile
                    </Button>
                  </Link>

                  {doctor.bookingUrl ? (
                    <a
                      href={doctor.bookingUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <Button variant="primary" size="sm">
                        Book Consultation
                      </Button>
                    </a>
                  ) : (
                    <Link href={ROUTES.patient.appointmentsForDoctor(doctor.id)}>
                      <Button variant="primary" size="sm">
                        Book Consultation
                      </Button>
                    </Link>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
