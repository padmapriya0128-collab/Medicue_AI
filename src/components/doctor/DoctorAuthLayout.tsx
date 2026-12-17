import Link from "next/link";
import React from "react";
import {
  BrandLogo,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";

interface DoctorAuthLayoutProps {
  title: string;
  description: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

/**
 * Shared authentication shell for Doctor Side login, registration, and password reset.
 */
export function DoctorAuthLayout({
  title,
  description,
  children,
  footer,
}: DoctorAuthLayoutProps) {
  return (
    <div className="min-h-screen flex flex-col bg-ice-blue">
      <header className="h-16 bg-medical-blue text-clinical-white border-b border-medical-blue px-4 sm:px-6 flex items-center justify-between gap-4">
        <Link
          href={ROUTES.home}
          className="inline-flex items-center rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-clinical-white"
        >
          <BrandLogo variant="dark" showTagline />
        </Link>

        <Link
          href={ROUTES.home}
          className="h-9 px-3 rounded-md border border-clinical-white/25 text-xs sm:text-sm font-sans font-medium text-clinical-white inline-flex items-center hover:bg-clinical-white/10 active:bg-clinical-white/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-clinical-white transition-colors duration-150"
        >
          Change Role
        </Link>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-8 sm:px-6">
        <div className="w-full max-w-md">
          <Card>
            <CardHeader>
              <p className="font-medical text-xs uppercase tracking-wider text-medical-blue mb-1">
                Doctor Portal
              </p>
              <CardTitle className="text-xl">{title}</CardTitle>
              <CardDescription>{description}</CardDescription>
            </CardHeader>

            <CardContent className="space-y-5">
              {children}
              {footer && (
                <div className="pt-4 border-t border-navy-grey text-sm font-sans text-charcoal/80">
                  {footer}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </main>
    </div>
  );
}
