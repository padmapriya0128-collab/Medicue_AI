"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import React from "react";
import { useForm } from "react-hook-form";
import { AuthLayout } from "@/components/patient";
import { Alert, Button, Input } from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import { usePatientForgotPassword } from "@/lib/queries/usePatientAuth";
import {
  patientForgotPasswordSchema,
  type PatientForgotPasswordInput,
} from "@/lib/schemas/auth";

export default function PatientForgotPasswordPage() {
  const forgotMutation = usePatientForgotPassword();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<PatientForgotPasswordInput>({
    resolver: zodResolver(patientForgotPasswordSchema),
    defaultValues: {
      email: "",
    },
  });

  const onSubmit = (values: PatientForgotPasswordInput) => {
    forgotMutation.reset();
    forgotMutation.mutate(values);
  };

  return (
    <AuthLayout
      title="Reset Patient Password"
      description="Enter the email address linked to your patient account to receive password reset instructions."
      footer={
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <span>Remembered your password?</span>
          <Link
            href={ROUTES.patient.login}
            className="font-medium text-medical-blue hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue rounded"
          >
            Back to Sign In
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
          label="Registered Email Address"
          type="email"
          autoComplete="email"
          placeholder="you@example.com"
          required
          disabled={forgotMutation.isPending}
          error={errors.email?.message}
          {...register("email")}
        />

        {forgotMutation.isError && (
          <Alert variant="alert" title="Request Failed">
            {forgotMutation.error.message}
          </Alert>
        )}

        {forgotMutation.isSuccess && (
          <Alert
            variant="info"
            title="Reset Request Received"
            action={
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => {
                  forgotMutation.reset();
                  reset();
                }}
              >
                Retry
              </Button>
            }
          >
            {forgotMutation.data.message}
          </Alert>
        )}

        <Button
          type="submit"
          variant="primary"
          size="lg"
          fullWidth
          isLoading={forgotMutation.isPending}
          loadingText="Sending instructions..."
        >
          Send Reset Instructions
        </Button>
      </form>
    </AuthLayout>
  );
}
