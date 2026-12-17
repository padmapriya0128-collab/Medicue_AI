"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { useForm } from "react-hook-form";
import { DoctorAuthLayout } from "@/components/doctor";
import { PasswordField } from "@/components/patient";
import { Alert, Button, Input } from "@/components/ui";
import { API_BASE_URL } from "@/lib/api/client";
import { saveDoctorSession } from "@/lib/auth/doctorSession";
import { ROUTES } from "@/lib/navigation/routes";
import { useDoctorLogin } from "@/lib/queries/useDoctorAuth";
import {
  doctorLoginSchema,
  type DoctorLoginInput,
} from "@/lib/schemas/doctor";

export default function DoctorLoginPage() {
  const router = useRouter();
  const loginMutation = useDoctorLogin();

  const {
    register,
    handleSubmit,
    getValues,
    trigger,
    formState: { errors },
  } = useForm<DoctorLoginInput>({
    resolver: zodResolver(doctorLoginSchema),
    defaultValues: {
      email: "",
      password: "",
    },
  });

  const onSubmit = (values: DoctorLoginInput) => {
    loginMutation.reset();
    loginMutation.mutate(values, {
      onSuccess: () => {
        saveDoctorSession(values.email);
        router.push(ROUTES.doctor.dashboard);
      },
    });
  };

  const handleTestInvalidCredentials = async () => {
    const isValid = await trigger();
    if (!isValid) return;

    loginMutation.reset();
    loginMutation.mutate({
      ...getValues(),
      simulateInvalidCredentials: true,
    });
  };

  return (
    <DoctorAuthLayout
      title="Doctor Sign In"
      description="Access pending patient cases, X-ray and AI heatmap reviews, report verification, and appointments."
      footer={
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <span>New clinician on MediCue AI?</span>
          <Link
            href={ROUTES.doctor.register}
            className="font-medium text-medical-blue hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue rounded"
          >
            Register Doctor Account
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
          label="Email Address"
          type="email"
          autoComplete="email"
          placeholder="doctor@hospital.org"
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
              href={ROUTES.doctor.forgotPassword}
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
                href={ROUTES.doctor.forgotPassword}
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
          <Alert variant="info" title="Credentials Validated">
            {loginMutation.data.message}
          </Alert>
        )}

        <Button
          type="submit"
          variant="primary"
          size="lg"
          fullWidth
          isLoading={loginMutation.isPending}
          loadingText="Signing in..."
        >
          Sign In to Doctor Portal
        </Button>

        {!API_BASE_URL && (
          <div className="pt-2 border-t border-navy-grey space-y-2">
            <p className="font-medical text-[11px] text-charcoal/70">
              TODO(backend): Backend authentication connects with Saniya. You
              can test invalid credential handling below after entering valid
              format inputs.
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              fullWidth
              disabled={loginMutation.isPending}
              onClick={handleTestInvalidCredentials}
            >
              Test Incorrect Credentials Error
            </Button>
          </div>
        )}
      </form>
    </DoctorAuthLayout>
  );
}
