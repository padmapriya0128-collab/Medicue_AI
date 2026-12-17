import React from "react";

export type BadgeVariant =
  | "info"
  | "alert"
  | "neutral"
  | "solid-primary"
  | "solid-alert";

interface BadgeProps {
  variant?: BadgeVariant;
  children: React.ReactNode;
  className?: string;
}

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  info: "bg-ice-blue text-medical-blue border-navy-grey",
  alert: "bg-medical-red/10 text-medical-red border-medical-red/30",
  neutral: "bg-clinical-white text-charcoal border-navy-grey",
  "solid-primary": "bg-medical-blue text-clinical-white border-medical-blue",
  "solid-alert": "bg-medical-red text-clinical-white border-medical-red",
};

/**
 * Status and clinical metadata label rendered in Roboto.
 */
export function Badge({
  variant = "neutral",
  children,
  className = "",
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded border font-medical text-xs font-medium leading-5 whitespace-nowrap ${BADGE_CLASSES[variant]} ${className}`.trim()}
    >
      {children}
    </span>
  );
}
