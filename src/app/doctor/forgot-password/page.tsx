"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import React from "react";
import { useForm } from "react-hook-form";
import { DoctorAuthLayout } from "@/components/doctor";
import { Alert, Button, Input } from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import { useDoctorForgotPassword } from "@/lib/queries/useDoctorAuth";
import {
  doctorForgotPasswordSchema,
  type DoctorForgotPasswordInput,
} from "@/lib/schemas/doctor";

export default function DoctorForgotPasswordPage() {
  const forgotMutation = useDoctorForgotPassword();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<DoctorForgotPasswordInput>({
    resolver: zodResolver(doctorForgotPasswordSchema),
    defaultValues: {
      email: "",
    },
  });

  const onSubmit = (values: DoctorForgotPasswordInput) => {
    forgotMutation.reset();
    forgotMutation.mutate(values);
  };

  return (
    <DoctorAuthLayout
      title="Reset Doctor Password"
      description="Enter the email address linked to your clinician account to receive password reset instructions."
      footer={
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <span>Remembered your password?</span>
          <Link
            href={ROUTES.doctor.login}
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
          placeholder="doctor@hospital.org"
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
            title="Reset Request Ready"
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
    </DoctorAuthLayout>
  );
}
