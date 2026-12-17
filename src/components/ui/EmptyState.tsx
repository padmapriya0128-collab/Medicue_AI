import React from "react";

interface EmptyStateProps {
  title: string;
  description: string;
  action?: React.ReactNode;
  backendNote?: string;
  className?: string;
}

/**
 * Clean placeholder state for backend-driven lists before live API integration.
 */
export function EmptyState({
  title,
  description,
  action,
  backendNote,
  className = "",
}: EmptyStateProps) {
  return (
    <div
      className={`rounded-lg border border-navy-grey bg-ice-blue/60 px-6 py-10 text-center flex flex-col items-center justify-center ${className}`.trim()}
    >
      <div className="h-11 w-11 rounded-full bg-clinical-white border border-navy-grey flex items-center justify-center text-medical-blue mb-3">
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M9 12H15M9 16H13M7 4H14L19 9V20H7C5.9 20 5 19.1 5 18V6C5 4.9 5.9 4 7 4Z"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>
      <h3 className="font-heading text-base font-semibold text-charcoal">
        {title}
      </h3>
      <p className="font-sans text-sm text-charcoal/75 max-w-md mt-1.5 leading-relaxed">
        {description}
      </p>
      {backendNote && (
        <p className="font-medical text-xs text-medical-blue bg-clinical-white border border-navy-grey rounded px-2.5 py-1 mt-3">
          {backendNote}
        </p>
      )}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
