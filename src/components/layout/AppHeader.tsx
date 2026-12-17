"use client";

import React from "react";
import { BrandLogo } from "@/components/ui/BrandLogo";

interface AppHeaderProps {
  isSidebarOpen: boolean;
  onToggleSidebar: () => void;
  roleLabel?: string;
  userLabel?: string;
  rightAction?: React.ReactNode;
  hideDefaultUserMeta?: boolean;
}

/**
 * Fixed-height Deep Medical Blue (#123B70) top navigation bar.
 * Provides the menu toggle button, MediCue AI logo, and role/user indicator.
 */
export function AppHeader({
  isSidebarOpen,
  onToggleSidebar,
  roleLabel = "Patient Portal",
  userLabel,
  rightAction,
  hideDefaultUserMeta = false,
}: AppHeaderProps) {
  return (
    <header className="sticky top-0 z-30 h-16 bg-medical-blue text-clinical-white border-b border-medical-blue px-4 sm:px-6 flex items-center justify-between gap-4">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={isSidebarOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={isSidebarOpen}
          className="h-10 w-10 rounded-md inline-flex items-center justify-center text-clinical-white border border-clinical-white/20 hover:bg-clinical-white/10 active:bg-clinical-white/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-clinical-white cursor-pointer transition-colors duration-150 shrink-0"
        >
          {isSidebarOpen ? (
            <svg
              width="20"
              height="20"
              viewBox="0 0 20 20"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M5 5L15 15M15 5L5 15"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </svg>
          ) : (
            <svg
              width="20"
              height="20"
              viewBox="0 0 20 20"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M3 5H17M3 10H17M3 15H17"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </svg>
          )}
        </button>

        <BrandLogo variant="dark" showTagline />
      </div>

      <div className="flex items-center gap-3 shrink-0">
        {rightAction}

        {!hideDefaultUserMeta && (
          <>
            <div className="hidden sm:flex flex-col items-end leading-tight">
              {userLabel && (
                <span className="font-sans text-xs font-medium text-clinical-white">
                  {userLabel}
                </span>
              )}
              <span className="font-medical text-[11px] text-ice-blue">
                {roleLabel}
              </span>
            </div>

            <span className="sm:hidden font-medical text-[11px] bg-clinical-white/10 px-2.5 py-1 rounded text-ice-blue">
              {roleLabel}
            </span>
          </>
        )}
      </div>
    </header>
  );
}
