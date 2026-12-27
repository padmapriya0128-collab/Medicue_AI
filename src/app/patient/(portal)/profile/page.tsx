"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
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
  Input,
  Spinner,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  usePatientProfile,
  useUpdatePatientProfile,
} from "@/lib/queries/usePatientProfile";

const patientProfileSchema = z.object({
  fullName: z
    .string()
    .trim()
    .min(2, "Full name must be at least 2 characters.")
    .max(100, "Full name must be 100 characters or fewer."),
  email: z.string().trim().email("Please enter a valid email address."),
  phone: z
    .string()
    .trim()
    .regex(
      /^\+?[0-9\s-]{10,15}$/,
      "Please enter a valid 10 to 15 digit phone number.",
    ),
});

type PatientProfileFormValues = z.infer<typeof patientProfileSchema>;

export default function PatientProfilePage() {
  const {
    data: profile,
    isLoading,
    isError,
    error,
    refetch,
  } = usePatientProfile();
  const updateMutation = useUpdatePatientProfile();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<PatientProfileFormValues>({
    resolver: zodResolver(patientProfileSchema),
    defaultValues: {
      fullName: "",
      email: "",
      phone: "",
    },
  });

  useEffect(() => {
    if (profile) {
      reset({
        fullName: profile.fullName,
        email: profile.email,
        phone: profile.phone,
      });
    }
  }, [profile, reset]);

  const onSubmit = (values: PatientProfileFormValues) => {
    updateMutation.reset();
    updateMutation.mutate(values);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <Badge variant="info">Account Settings</Badge>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          My Profile
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          View and update your personal contact information associated with your
          MediCue AI patient account.
        </p>
      </div>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>Personal Information</CardTitle>
          <CardDescription>
            Changes are saved directly to your authenticated patient account.
          </CardDescription>
        </CardHeader>

        <CardContent>
          {isLoading ? (
            <div className="py-10 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Loading patient profile" />
              <span className="font-sans text-sm text-charcoal">
                Loading your profile...
              </span>
            </div>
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
            <form
              onSubmit={handleSubmit(onSubmit)}
              noValidate
              className="space-y-4"
            >
              <Input
                label="Full Name"
                type="text"
                autoComplete="name"
                required
                disabled={updateMutation.isPending}
                error={errors.fullName?.message}
                {...register("fullName")}
              />

              <Input
                label="Email Address"
                type="email"
                autoComplete="email"
                required
                disabled={updateMutation.isPending}
                error={errors.email?.message}
                {...register("email")}
              />

              <Input
                label="Phone Number"
                type="tel"
                autoComplete="tel"
                placeholder="e.g. +91 9876543210"
                required
                disabled={updateMutation.isPending}
                error={errors.phone?.message}
                {...register("phone")}
              />

              {updateMutation.isError && (
                <Alert variant="alert" title="Update Failed">
                  {updateMutation.error.message}
                </Alert>
              )}

              {updateMutation.isSuccess && (
                <Alert variant="info" title="Profile Updated">
                  {updateMutation.data.message}
                </Alert>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-navy-grey">
                <Button
                  type="button"
                  variant="outline"
                  disabled={updateMutation.isPending || !profile || !isDirty}
                  onClick={() => {
                    if (profile) {
                      reset({
                        fullName: profile.fullName,
                        email: profile.email,
                        phone: profile.phone,
                      });
                    }
                    updateMutation.reset();
                  }}
                >
                  Reset Changes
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
          )}
        </CardContent>
      </Card>
    </div>
  );
}
