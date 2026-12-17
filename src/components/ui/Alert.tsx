import React from "react";

export type AlertVariant = "info" | "alert" | "neutral";

interface AlertProps {
  variant?: AlertVariant;
  title?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}

const ALERT_CLASSES: Record<AlertVariant, string> = {
  info: "bg-ice-blue border-medical-blue/30 text-charcoal",
  alert: "bg-medical-red/10 border-medical-red/40 text-charcoal",
  neutral: "bg-clinical-white border-navy-grey text-charcoal",
};

const ICON_COLOR: Record<AlertVariant, string> = {
  info: "text-medical-blue",
  alert: "text-medical-red",
  neutral: "text-charcoal",
};

/**
 * Clinical notification and disclaimer banner.
 */
export function Alert({
  variant = "info",
  title,
  children,
  action,
  className = "",
}: AlertProps) {
  return (
    <div
      role={variant === "alert" ? "alert" : "status"}
      className={`rounded-md border px-4 py-3 flex items-start justify-between gap-3 ${ALERT_CLASSES[variant]} ${className}`.trim()}
    >
      <div className="flex items-start gap-2.5">
        <svg
          width="18"
          height="18"
          viewBox="0 0 20 20"
          fill="none"
          aria-hidden="true"
          className={`shrink-0 mt-0.5 ${ICON_COLOR[variant]}`}
        >
          <circle
            cx="10"
            cy="10"
            r="8"
            stroke="currentColor"
            strokeWidth="1.8"
          />
          <path
            d="M10 6.5V10.5M10 13.5H10.01"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        </svg>
        <div className="text-sm leading-relaxed">
          {title && (
            <p className="font-heading font-semibold text-charcoal mb-0.5">
              {title}
            </p>
          )}
          <div className="font-sans text-charcoal/85">{children}</div>
        </div>
      </div>

      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
