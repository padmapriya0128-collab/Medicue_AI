"use client";

import { useRouter } from "next/navigation";
import React, {
  Suspense,
  useEffect,
  useRef,
  useState,
} from "react";
import { AppHeader, CollapsibleSidebar } from "@/components/layout";
import { Icon, Spinner } from "@/components/ui";
import { logoutPatient } from "@/lib/auth/patientSession";
import { PATIENT_NAV_GROUPS } from "@/lib/navigation/patientNav";
import { ROUTES } from "@/lib/navigation/routes";
import { usePatientVerifySession } from "@/lib/queries/usePatientAuth";

interface PatientShellProps {
  children: React.ReactNode;
}

/**
 * Authenticated Patient Side shell:
 * - Verifies session via HTTP-only cookie (GET /patient/auth/me)
 * - Redirects to login when session is expired or invalid
 * - #123B70 top header with menu icon, MediCue AI logo, and interactive profile/logout menu
 * - Controlled collapsible sidebar closed by default, displaying only approved Patient categories
 */
export function PatientShell({ children }: PatientShellProps) {
  const router = useRouter();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const profileMenuRef = useRef<HTMLDivElement>(null);

  const { data: session, isLoading, isError } = usePatientVerifySession();

  useEffect(() => {
    if (isLoading) return;
    if (isError || !session) {
      router.replace(ROUTES.patient.login);
    }
  }, [isLoading, isError, session, router]);

  useEffect(() => {
    if (!isProfileOpen) return;

    const handleClickOutside = (event: MouseEvent) => {
      if (
        profileMenuRef.current &&
        !profileMenuRef.current.contains(event.target as Node)
      ) {
        setIsProfileOpen(false);
      }
    };

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsProfileOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [isProfileOpen]);

  const handleLogout = async () => {
    setIsProfileOpen(false);
    await logoutPatient();
    router.push(ROUTES.patient.login);
  };

  if (isLoading || isError || !session) {
    return (
      <div className="min-h-screen flex flex-col bg-ice-blue">
        <div className="h-16 bg-medical-blue border-b border-clinical-white/15 px-4 sm:px-6 flex items-center">
          <span className="font-heading text-base font-semibold text-clinical-white">
            MediCue AI
          </span>
        </div>
        <main className="flex-1 flex items-center justify-center px-4 py-12">
          <div className="flex items-center gap-3 text-medical-blue">
            <Spinner
              size="md"
              label={
                isLoading
                  ? "Checking your session"
                  : "Redirecting to sign in"
              }
            />
            <span className="font-sans text-sm text-charcoal">
              {isLoading
                ? "Checking your session..."
                : "Redirecting to sign in..."}
            </span>
          </div>
        </main>
      </div>
    );
  }

  const patientEmail = session?.message.match(/for (.+)\./)?.[1] ?? "Patient Account";

  return (
    <div className="min-h-screen flex flex-col bg-ice-blue">
      <AppHeader
        isSidebarOpen={isSidebarOpen}
        onToggleSidebar={() => setIsSidebarOpen((prev) => !prev)}
        roleLabel="Patient Portal"
        hideDefaultUserMeta
        rightAction={
          <div ref={profileMenuRef} className="relative">
            <button
              type="button"
              onClick={() => setIsProfileOpen((prev) => !prev)}
              aria-haspopup="menu"
              aria-expanded={isProfileOpen}
              className="h-10 px-3 rounded-md border border-clinical-white/25 bg-clinical-white/10 text-clinical-white inline-flex items-center gap-2.5 hover:bg-clinical-white/20 active:bg-clinical-white/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-clinical-white cursor-pointer transition-colors duration-150"
            >
              <span className="h-6 w-6 rounded-full bg-clinical-white text-medical-blue flex items-center justify-center shrink-0">
                <svg
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  aria-hidden="true"
                >
                  <circle
                    cx="12"
                    cy="8"
                    r="4"
                    stroke="currentColor"
                    strokeWidth="2"
                  />
                  <path
                    d="M5 20C5 16.7 8.1 14 12 14C15.9 14 19 16.7 19 20"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                  />
                </svg>
              </span>

              <span className="hidden sm:flex flex-col items-start leading-tight text-left">
                <span className="font-sans text-xs font-medium text-clinical-white max-w-40 truncate">
                  {patientEmail}
                </span>
                <span className="font-medical text-[10px] text-ice-blue">
                  Patient Role
                </span>
              </span>

              <span className="sm:hidden font-medical text-xs text-clinical-white">
                Patient
              </span>

              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                aria-hidden="true"
                className="text-ice-blue shrink-0"
              >
                <path
                  d="M4 6L8 10L12 6"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>

            {isProfileOpen && (
              <div
                role="menu"
                aria-label="Patient account menu"
                className="absolute right-0 mt-1.5 w-60 rounded-md border border-navy-grey bg-clinical-white py-1.5 z-50"
              >
                <div className="px-3.5 py-2 border-b border-navy-grey">
                  <p className="font-sans text-xs font-semibold text-charcoal truncate">
                    {patientEmail}
                  </p>
                  <p className="font-medical text-[11px] text-medical-blue mt-0.5">
                    Patient Portal
                  </p>
                </div>

                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setIsProfileOpen(false);
                    router.push(ROUTES.patient.profile);
                  }}
                  className="w-full px-3.5 py-2 text-left text-sm font-sans text-charcoal hover:bg-ice-blue hover:text-medical-blue active:bg-navy-grey/60 cursor-pointer transition-colors duration-150 flex items-center gap-2.5"
                >
                  <Icon name="user-circle" size={16} />
                  <span>My Profile</span>
                </button>

                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setIsProfileOpen(false);
                    router.push(ROUTES.patient.dashboard);
                  }}
                  className="w-full px-3.5 py-2 text-left text-sm font-sans text-charcoal hover:bg-ice-blue hover:text-medical-blue active:bg-navy-grey/60 cursor-pointer transition-colors duration-150 flex items-center gap-2.5"
                >
                  <Icon name="dashboard" size={16} />
                  <span>Patient Dashboard</span>
                </button>

                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setIsProfileOpen(false);
                    router.push(ROUTES.home);
                  }}
                  className="w-full px-3.5 py-2 text-left text-sm font-sans text-charcoal hover:bg-ice-blue hover:text-medical-blue active:bg-navy-grey/60 cursor-pointer transition-colors duration-150 flex items-center gap-2.5"
                >
                  <Icon name="refresh" size={16} />
                  <span>Switch Role</span>
                </button>

                <div className="my-1 border-t border-navy-grey" />

                <button
                  type="button"
                  role="menuitem"
                  onClick={handleLogout}
                  className="w-full px-3.5 py-2 text-left text-sm font-sans font-medium text-medical-red hover:bg-medical-red/10 active:bg-medical-red/20 cursor-pointer transition-colors duration-150 flex items-center gap-2.5"
                >
                  <Icon name="log-out" size={16} />
                  <span>Sign Out</span>
                </button>
              </div>
            )}
          </div>
        }
      />

      <Suspense fallback={null}>
        <CollapsibleSidebar
          isOpen={isSidebarOpen}
          onClose={() => setIsSidebarOpen(false)}
          groups={PATIENT_NAV_GROUPS}
          roleLabel="Patient Side"
        />
      </Suspense>

      <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {children}
      </main>
    </div>
  );
}
