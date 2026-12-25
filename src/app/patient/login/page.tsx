"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { useForm } from "react-hook-form";
import { AuthLayout, PasswordField } from "@/components/patient";
import { Alert, Button, Input } from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import { usePatientLogin } from "@/lib/queries/usePatientAuth";
import {
  patientLoginSchema,
  type PatientLoginInput,
} from "@/lib/schemas/auth";

const emptySubscribe = () => () => {};

export default function PatientLoginPage() {
  const router = useRouter();
  const loginMutation = usePatientLogin();
  const isHydrated = React.useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  React.useEffect(() => {
    if (typeof window !== "undefined" && window.location.search) {
      const params = new URLSearchParams(window.location.search);
      if (params.has("password") || params.has("email")) {
        router.replace(ROUTES.patient.login);
      }
    }
  }, [router]);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<PatientLoginInput>({
    resolver: zodResolver(patientLoginSchema),
    defaultValues: {
      email: "",
      password: "",
    },
  });

  const onSubmit = (values: PatientLoginInput) => {
    loginMutation.reset();
    loginMutation.mutate(values, {
      onSuccess: () => {
        router.push(ROUTES.patient.dashboard);
      },
    });
  };

  return (
    <AuthLayout
      title="Patient Sign In"
      description="Access your X-ray uploads, AI-assisted explanations, scan history, and healthcare services."
      footer={
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <span>New to MediCue AI?</span>
          <Link
            href={ROUTES.patient.register}
            className="font-medium text-medical-blue hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue rounded"
          >
            Create Patient Account
          </Link>
        </div>
      }
    >
      <form
        method="post"
        onSubmit={handleSubmit(onSubmit)}
        noValidate
        className="space-y-4"
      >
        <Input
          label="Email Address"
          type="email"
          autoComplete="email"
          placeholder="you@example.com"
          required
          disabled={loginMutation.isPending}
          error={errors.email?.message}
          {...register("email")}
        />

        <div className="space-y-1.5">
          <PasswordField
            label="Password"
            autoComplete="current-password"
            placeholder="Enter your password"
            required
            disabled={loginMutation.isPending}
            error={errors.password?.message}
            {...register("password")}
          />

          <div className="flex justify-end">
            <Link
              href={ROUTES.patient.forgotPassword}
              className="text-xs font-sans font-medium text-medical-blue hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue rounded"
            >
              Forgot Password?
            </Link>
          </div>
        </div>

        {loginMutation.isError && (
          <Alert
            variant="alert"
            title="Sign In Failed"
            action={
              <Link
                href={ROUTES.patient.forgotPassword}
                className="text-xs font-sans font-medium text-medical-red hover:underline whitespace-nowrap"
              >
                Reset Password
              </Link>
            }
          >
            {loginMutation.error.message}
          </Alert>
        )}

        {loginMutation.isSuccess && (
          <Alert variant="info" title="Sign In Successful">
            {loginMutation.data.message}
          </Alert>
        )}

        <Button
          type="submit"
          variant="primary"
          size="lg"
          fullWidth
          disabled={!isHydrated || loginMutation.isPending}
          isLoading={loginMutation.isPending}
          loadingText="Signing in..."
        >
          Sign In
        </Button>
      </form>
    </AuthLayout>
  );
}
