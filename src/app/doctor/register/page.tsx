"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { useForm } from "react-hook-form";
import { DoctorAuthLayout } from "@/components/doctor";
import { PasswordField } from "@/components/patient";
import { Alert, Button, Input, Select } from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import { useDoctorRegister } from "@/lib/queries/useDoctorAuth";
import {
  doctorRegisterSchema,
  type DoctorRegisterInput,
} from "@/lib/schemas/doctor";
import { DOCTOR_SPECIALTY_OPTIONS } from "@/lib/schemas/healthcareCommunity";

export default function DoctorRegisterPage() {
  const router = useRouter();
  const registerMutation = useDoctorRegister();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<DoctorRegisterInput>({
    resolver: zodResolver(doctorRegisterSchema),
    defaultValues: {
      fullName: "",
      email: "",
      specialty: "",
      registrationNumber: "",
      password: "",
      confirmPassword: "",
    },
  });

  const onSubmit = (values: DoctorRegisterInput) => {
    registerMutation.reset();
    registerMutation.mutate(values, {
      onSuccess: () => {
        router.push(ROUTES.doctor.login);
      },
    });
  };

  return (
    <DoctorAuthLayout
      title="Doctor Registration"
      description="Create a clinician account to review patient X-ray scans and verify medical reports."
      footer={
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <span>Already registered as a doctor?</span>
          <Link
            href={ROUTES.doctor.login}
            className="font-medium text-medical-blue hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue rounded"
          >
            Sign In
          </Link>
        </div>
      }
    >
      <form
        onSubmit={handleSubmit(onSubmit)}
        noValidate
        className="space-y-4"
      >
        <Input
          label="Full Name"
          type="text"
          autoComplete="name"
          placeholder="Dr. Full Name"
          required
          disabled={registerMutation.isPending}
          error={errors.fullName?.message}
          {...register("fullName")}
        />

        <Input
          label="Email Address"
          type="email"
          autoComplete="email"
          placeholder="doctor@hospital.org"
          required
          disabled={registerMutation.isPending}
          error={errors.email?.message}
          {...register("email")}
        />

        <Select
          label="Medical Specialty"
          placeholder="Select specialty"
          required
          disabled={registerMutation.isPending}
          options={DOCTOR_SPECIALTY_OPTIONS.filter((opt) => opt.value !== "")}
          error={errors.specialty?.message}
          {...register("specialty")}
        />

        <Input
          label="Medical Registration / License Number"
          type="text"
          isMedicalData
          placeholder="e.g. MCI-123456"
          required
          disabled={registerMutation.isPending}
          error={errors.registrationNumber?.message}
          {...register("registrationNumber")}
        />

        <PasswordField
          label="Password"
          autoComplete="new-password"
          placeholder="Create a password"
          helperText="Minimum 8 characters with at least one letter and one number."
          required
          disabled={registerMutation.isPending}
          error={errors.password?.message}
          {...register("password")}
        />

        <PasswordField
          label="Confirm Password"
          autoComplete="new-password"
          placeholder="Re-enter your password"
          required
          disabled={registerMutation.isPending}
          error={errors.confirmPassword?.message}
          {...register("confirmPassword")}
        />

        {registerMutation.isError && (
          <Alert variant="alert" title="Registration Failed">
            {registerMutation.error.message}
          </Alert>
        )}

        {registerMutation.isSuccess && (
          <Alert
            variant="info"
            title="Registration Validated"
            action={
              <Button
                type="button"
                variant="primary"
                size="sm"
                onClick={() => router.push(ROUTES.doctor.login)}
              >
                Go to Login
              </Button>
            }
          >
            {registerMutation.data.message}
          </Alert>
        )}

        <Button
          type="submit"
          variant="primary"
          size="lg"
          fullWidth
          isLoading={registerMutation.isPending}
          loadingText="Creating account..."
        >
          Register as Doctor
        </Button>
      </form>
    </DoctorAuthLayout>
  );
}
