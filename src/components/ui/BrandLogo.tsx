import React from "react";

interface BrandLogoProps {
  /** Use "dark" on the #123B70 top bar and "light" on white/ice-blue surfaces. */
  variant?: "light" | "dark";
  showTagline?: boolean;
  className?: string;
}

/**
 * MediCue AI logo mark and wordmark matching the approved PDF visual identity.
 */
export function BrandLogo({
  variant = "light",
  showTagline = false,
  className = "",
}: BrandLogoProps) {
  const titleColor =
    variant === "dark" ? "text-clinical-white" : "text-medical-blue";
  const taglineColor =
    variant === "dark" ? "text-ice-blue" : "text-charcoal/80";
  const crossFill = variant === "dark" ? "#FFFFFF" : "#123B70";

  return (
    <div className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg
        width="36"
        height="32"
        viewBox="0 0 40 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        {/* Heart outline in Red Alert */}
        <path
          d="M20 32.5C20 32.5 5 23.2 5 12.6C5 7.9 8.7 4.2 13.3 4.2C16.1 4.2 18.6 5.6 20 7.8C21.4 5.6 23.9 4.2 26.7 4.2C31.3 4.2 35 7.9 35 12.6C35 23.2 20 32.5 20 32.5Z"
          stroke="#E74750"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        {/* Medical cross */}
        <path
          d="M17.5 11H22.5V15.5H27V20.5H22.5V25H17.5V20.5H13V15.5H17.5V11Z"
          fill={crossFill}
        />
        {/* ECG pulse line */}
        <path
          d="M9.5 18H14.5L16.5 14.5L19 21.5L21.5 16L23.5 18H30.5"
          stroke="#E74750"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      <div className="flex flex-col leading-none">
        <span
          className={`font-heading text-lg font-bold tracking-tight ${titleColor}`}
        >
          MediCue <span className="text-medical-red">AI</span>
        </span>
        {showTagline && (
          <span className={`font-sans text-[11px] mt-1 ${taglineColor}`}>
            Your Health, Our Priority
          </span>
        )}
      </div>
    </div>
  );
}
