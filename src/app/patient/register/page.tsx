"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { useForm } from "react-hook-form";
import { AuthLayout, PasswordField } from "@/components/patient";
import { Alert, Button, Input } from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import { usePatientRegister } from "@/lib/queries/usePatientAuth";
import {
  patientRegisterSchema,
  type PatientRegisterInput,
} from "@/lib/schemas/auth";

export default function PatientRegisterPage() {
  const router = useRouter();
  const registerMutation = usePatientRegister();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<PatientRegisterInput>({
    resolver: zodResolver(patientRegisterSchema),
    defaultValues: {
      fullName: "",
      email: "",
      phone: "",
      password: "",
      confirmPassword: "",
    },
  });

  const onSubmit = (values: PatientRegisterInput) => {
    registerMutation.reset();
    registerMutation.mutate(values, {
      onSuccess: () => {
        router.push(ROUTES.patient.login);
      },
    });
  };

  return (
    <AuthLayout
      title="Create Patient Account"
      description="Register as a patient to manage your X-ray scans, reports, and healthcare appointments."
      footer={
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <span>Already have a patient account?</span>
          <Link
            href={ROUTES.patient.login}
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
          placeholder="Enter your full name"
          required
          disabled={registerMutation.isPending}
          error={errors.fullName?.message}
          {...register("fullName")}
        />

        <Input
          label="Email Address"
          type="email"
          autoComplete="email"
          placeholder="you@example.com"
          required
          disabled={registerMutation.isPending}
          error={errors.email?.message}
          {...register("email")}
        />

        <Input
          label="Phone Number"
          type="tel"
          autoComplete="tel"
          placeholder="+91 98765 43210"
          isMedicalData
          required
          disabled={registerMutation.isPending}
          error={errors.phone?.message}
          {...register("phone")}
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
            title="Registration Successful"
            action={
              <Button
                type="button"
                variant="primary"
                size="sm"
                onClick={() => router.push(ROUTES.patient.login)}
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
          Register as Patient
        </Button>
      </form>
    </AuthLayout>
  );
}
