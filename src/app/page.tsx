"use client";

import { useRouter } from "next/navigation";
import React, { useState } from "react";
import {
  Alert,
  Badge,
  BrandLogo,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import type { UserRole } from "@/types";

/**
 * Welcome and Role Selection screen (START -> Select Role: Patient / Doctor).
 * Patient directs to Patient Authentication; Doctor remains separated and unimplemented
 * in this Patient Side scope.
 */
export default function RoleSelectionPage() {
  const router = useRouter();
  const [selectedRole, setSelectedRole] = useState<UserRole | null>(null);
  const [showDoctorNotice, setShowDoctorNotice] = useState(false);

  const handleSelectPatient = () => {
    setSelectedRole("patient");
    setShowDoctorNotice(false);
    router.push(ROUTES.patient.login);
  };

  const handleSelectDoctor = () => {
    setSelectedRole("doctor");
    setShowDoctorNotice(false);
    router.push(ROUTES.doctor.login);
  };

  return (
    <div className="min-h-screen flex flex-col bg-ice-blue">
      <header className="h-16 bg-medical-blue text-clinical-white border-b border-medical-blue px-4 sm:px-6 flex items-center justify-between gap-4">
        <BrandLogo variant="dark" showTagline />
        <span className="font-medical text-xs bg-clinical-white/10 px-3 py-1 rounded text-ice-blue">
          Select Role
        </span>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-10 sm:px-6">
        <div className="w-full max-w-3xl space-y-6">
          <div className="text-center space-y-2">
            <p className="font-medical text-xs uppercase tracking-wider text-medical-blue">
              AI-Powered Healthcare Assistance Platform
            </p>
            <h1 className="font-heading text-2xl sm:text-3xl font-bold text-charcoal">
              Welcome to MediCue AI
            </h1>
            <p className="font-sans text-sm sm:text-base text-charcoal/80 max-w-xl mx-auto">
              Making healthcare information easier to understand through
              AI-assisted X-ray analysis, simplified medical reports, and
              accessible healthcare services. Select your role to continue.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {/* Patient Role Card */}
            <Card
              className={`flex flex-col justify-between transition-colors duration-150 ${
                selectedRole === "patient" ? "border-medical-blue" : ""
              }`}
            >
              <CardHeader>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div className="h-10 w-10 rounded-md bg-ice-blue border border-navy-grey flex items-center justify-center text-medical-blue">
                    <svg
                      width="20"
                      height="20"
                      viewBox="0 0 24 24"
                      fill="none"
                      aria-hidden="true"
                    >
                      <circle
                        cx="12"
                        cy="8"
                        r="4"
                        stroke="currentColor"
                        strokeWidth="1.8"
                      />
                      <path
                        d="M5 20C5 16.7 8.1 14 12 14C15.9 14 19 16.7 19 20"
                        stroke="currentColor"
                        strokeWidth="1.8"
                        strokeLinecap="round"
                      />
                    </svg>
                  </div>
                  <Badge variant="info">Patient Side</Badge>
                </div>
                <CardTitle>I am a Patient</CardTitle>
                <CardDescription>
                  Upload X-rays and reports, view AI-assisted explanations,
                  compare scan history, find specialists, and explore medical
                  camps.
                </CardDescription>
              </CardHeader>

              <CardContent className="space-y-2.5 pt-4">
                <Button
                  variant="primary"
                  size="lg"
                  fullWidth
                  onClick={handleSelectPatient}
                >
                  Continue to Patient Login
                </Button>
                <Button
                  variant="secondary"
                  size="md"
                  fullWidth
                  onClick={() => router.push(ROUTES.patient.register)}
                >
                  New Patient? Create Account
                </Button>
              </CardContent>
            </Card>

            {/* Doctor Role Card */}
            <Card
              className={`flex flex-col justify-between transition-colors duration-150 ${
                selectedRole === "doctor" ? "border-medical-blue" : ""
              }`}
            >
              <CardHeader>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div className="h-10 w-10 rounded-md bg-ice-blue border border-navy-grey flex items-center justify-center text-medical-blue">
                    <svg
                      width="20"
                      height="20"
                      viewBox="0 0 24 24"
                      fill="none"
                      aria-hidden="true"
                    >
                      <path
                        d="M9 3H15V8H20V14H15V19H9V14H4V8H9V3Z"
                        stroke="currentColor"
                        strokeWidth="1.8"
                        strokeLinejoin="round"
                      />
                    </svg>
                  </div>
                  <Badge variant="neutral">Separate Portal</Badge>
                </div>
                <CardTitle>I am a Doctor</CardTitle>
                <CardDescription>
                  Review pending patient cases, inspect X-ray scans and AI
                  heatmaps, modify clinical notes, and sign verified reports.
                </CardDescription>
              </CardHeader>

              <CardContent className="space-y-2.5 pt-4">
                <Button
                  variant="primary"
                  size="lg"
                  fullWidth
                  onClick={handleSelectDoctor}
                >
                  Continue to Doctor Login
                </Button>
                <Button
                  variant="secondary"
                  size="md"
                  fullWidth
                  onClick={() => router.push(ROUTES.doctor.register)}
                >
                  New Doctor? Register Account
                </Button>
              </CardContent>
            </Card>
          </div>

          {showDoctorNotice && (
            <Alert
              variant="info"
              title="Doctor Side Not Enabled Yet"
              action={
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleSelectPatient}
                >
                  Go to Patient Login
                </Button>
              }
            >
              The Doctor authentication and dashboard workflows are separated
              from Patient Side development and are not implemented in this
              phase.
            </Alert>
          )}
        </div>
      </main>
    </div>
  );
}
