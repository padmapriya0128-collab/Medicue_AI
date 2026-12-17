"use client";

import { useRouter } from "next/navigation";
import React from "react";

interface BackButtonProps {
  label?: string;
  fallbackHref?: string;
}

/**
 * Consistent back navigation control returning to the previous screen or fallback route.
 */
export function BackButton({
  label = "Back",
  fallbackHref,
}: BackButtonProps) {
  const router = useRouter();

  const handleBack = () => {
    if (typeof window !== "undefined" && window.history.length > 1) {
      router.back();
      return;
    }
    if (fallbackHref) {
      router.push(fallbackHref);
    }
  };

  return (
    <button
      type="button"
      onClick={handleBack}
      className="h-9 px-3 rounded-md border border-navy-grey bg-clinical-white text-sm font-sans font-medium text-charcoal inline-flex items-center gap-1.5 hover:bg-ice-blue hover:border-medical-blue/50 active:bg-navy-grey/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue cursor-pointer transition-colors duration-150"
    >
      <svg
        width="16"
        height="16"
        viewBox="0 0 16 16"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M10 3.5L5.5 8L10 12.5"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span>{label}</span>
    </button>
  );
}
