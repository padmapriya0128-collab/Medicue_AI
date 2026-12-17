"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect } from "react";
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
  EmptyState,
  Input,
  Select,
  Spinner,
  Textarea,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useDoctorProfile,
  useUpdateDoctorProfile,
} from "@/lib/queries/useDoctorPortal";
import {
  doctorProfileSchema,
  type DoctorProfileInput,
} from "@/lib/schemas/doctor";
import { DOCTOR_SPECIALTY_OPTIONS } from "@/lib/schemas/healthcareCommunity";

export default function DoctorProfilePage() {
  const {
    data: profile,
    isLoading,
    isError,
    error,
    refetch,
  } = useDoctorProfile();
  const updateMutation = useUpdateDoctorProfile();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(doctorProfileSchema),
    defaultValues: {
      fullName: "",
      specialty: "",
      qualifications: "",
      experienceYears: 0,
      clinicOrHospital: "",
      location: "",
      phone: "",
      bio: "",
    },
  });

  useEffect(() => {
    if (profile) {
      reset({
        fullName: profile.fullName,
        specialty: profile.specialty,
        qualifications: profile.qualifications,
        experienceYears: profile.experienceYears,
        clinicOrHospital: profile.clinicOrHospital,
        location: profile.location,
        phone: profile.phone,
        bio: profile.bio ?? "",
      });
    }
  }, [profile, reset]);

  const onSubmit = (values: DoctorProfileInput) => {
    updateMutation.reset();
    updateMutation.mutate(values);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.doctor.dashboard}
        />
        <Badge variant="info">Doctor Profile</Badge>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Doctor Profile &amp; Credentials
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          View and update your medical specialization, qualifications,
          experience, and clinic details.
        </p>
      </div>

      {isLoading ? (
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading doctor profile" />
            <span className="font-sans text-sm text-charcoal">
              Loading profile...
            </span>
          </CardContent>
        </Card>
      ) : isError ? (
        <Alert
          variant="alert"
          title="Unable to Load Profile"
          action={
            <Button variant="danger" size="sm" onClick={() => refetch()}>
              Retry
            </Button>
          }
        >
          {error.message}
        </Alert>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left: Current Profile Summary */}
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle>Current Clinician Record</CardTitle>
              <CardDescription>
                Information visible to patients in Find Doctors.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {profile ? (
                <dl className="space-y-3 font-medical text-xs">
                  <div>
                    <dt className="text-charcoal/65 uppercase">Full Name</dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {profile.fullName}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-charcoal/65 uppercase">Specialty</dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {profile.specialty}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-charcoal/65 uppercase">
                      Qualifications
                    </dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {profile.qualifications}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-charcoal/65 uppercase">Experience</dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {profile.experienceYears} years
                    </dd>
                  </div>
                  <div>
                    <dt className="text-charcoal/65 uppercase">
                      Clinic / Hospital
                    </dt>
                    <dd className="text-charcoal font-medium mt-0.5">
                      {profile.clinicOrHospital} · {profile.location}
                    </dd>
                  </div>
                </dl>
              ) : (
                <EmptyState
                  title="No Doctor Profile Loaded"
                  description="Your clinician profile details will populate here once connected to Saniya's backend."
                  backendNote="TODO(backend): Connect GET /doctor/profile"
                />
              )}
            </CardContent>
          </Card>

          {/* Right: Profile Edit Form */}
          <Card className="lg:col-span-7">
            <CardHeader>
              <CardTitle>Edit Profile Details</CardTitle>
              <CardDescription>
                Changes are validated with Zod and saved to the backend API.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={handleSubmit(onSubmit)}
                noValidate
                className="space-y-4"
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <Input
                    label="Full Name"
                    required
                    disabled={updateMutation.isPending}
                    error={errors.fullName?.message}
                    {...register("fullName")}
                  />

                  <Select
                    label="Specialty"
                    placeholder="Select specialty"
                    required
                    disabled={updateMutation.isPending}
                    options={DOCTOR_SPECIALTY_OPTIONS.filter(
                      (opt) => opt.value !== "",
                    )}
                    error={errors.specialty?.message}
                    {...register("specialty")}
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <Input
                    label="Qualifications"
                    placeholder="e.g. MBBS, MD (Radiology)"
                    required
                    disabled={updateMutation.isPending}
                    error={errors.qualifications?.message}
                    {...register("qualifications")}
                  />

                  <Input
                    label="Years of Experience"
                    type="number"
                    isMedicalData
                    required
                    disabled={updateMutation.isPending}
                    error={errors.experienceYears?.message}
                    {...register("experienceYears")}
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <Input
                    label="Clinic or Hospital"
                    required
                    disabled={updateMutation.isPending}
                    error={errors.clinicOrHospital?.message}
                    {...register("clinicOrHospital")}
                  />

                  <Input
                    label="Location"
                    required
                    disabled={updateMutation.isPending}
                    error={errors.location?.message}
                    {...register("location")}
                  />
                </div>

                <Input
                  label="Contact Phone"
                  type="tel"
                  isMedicalData
                  required
                  disabled={updateMutation.isPending}
                  error={errors.phone?.message}
                  {...register("phone")}
                />

                <Textarea
                  label="Professional Bio (Optional)"
                  rows={3}
                  disabled={updateMutation.isPending}
                  error={errors.bio?.message}
                  {...register("bio")}
                />

                {updateMutation.isError && (
                  <Alert variant="alert" title="Profile Not Saved">
                    {updateMutation.error.message}
                  </Alert>
                )}

                {updateMutation.isSuccess && (
                  <Alert variant="info" title="Profile Updated">
                    {updateMutation.data.message}
                  </Alert>
                )}

                <div className="flex items-center justify-end gap-3 pt-2 border-t border-navy-grey">
                  <Button
                    type="button"
                    variant="outline"
                    disabled={updateMutation.isPending}
                    onClick={() => {
                      reset();
                      updateMutation.reset();
                    }}
                  >
                    Reset
                  </Button>
                  <Button
                    type="submit"
                    variant="primary"
                    isLoading={updateMutation.isPending}
                    loadingText="Saving..."
                  >
                    Save Profile
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
