"use client";

import React, { forwardRef, useId } from "react";

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  error?: string;
  /** Uses Roboto font for medical data/identifiers. */
  isMedicalData?: boolean;
}

/**
 * Clinical form input compatible with React Hook Form.
 */
export const Input = forwardRef<HTMLInputElement, InputProps>(
  (
    {
      label,
      helperText,
      error,
      isMedicalData = false,
      id,
      required,
      disabled,
      className = "",
      ...props
    },
    ref,
  ) => {
    const generatedId = useId();
    const inputId = id ?? generatedId;
    const errorId = `${inputId}-error`;
    const helperId = `${inputId}-helper`;

    return (
      <div className="w-full space-y-1.5">
        {label && (
          <label
            htmlFor={inputId}
            className="block text-sm font-medium text-charcoal"
          >
            {label}
            {required && (
              <span className="text-medical-red ml-1" aria-hidden="true">
                *
              </span>
            )}
          </label>
        )}

        <input
          ref={ref}
          id={inputId}
          required={required}
          disabled={disabled}
          aria-invalid={Boolean(error)}
          aria-describedby={
            error ? errorId : helperText ? helperId : undefined
          }
          className={[
            "w-full h-10 px-3 rounded-md border text-sm text-charcoal bg-clinical-white placeholder:text-charcoal/45 transition-colors duration-150",
            isMedicalData ? "font-medical" : "font-sans",
            error
              ? "border-medical-red focus:outline-none focus:border-medical-red focus:ring-2 focus:ring-medical-red/20"
              : "border-navy-grey hover:border-medical-blue/60 focus:outline-none focus:border-medical-blue focus:ring-2 focus:ring-medical-blue/20",
            "disabled:bg-ice-blue disabled:text-charcoal/50 disabled:border-navy-grey disabled:cursor-not-allowed",
            className,
          ]
            .filter(Boolean)
            .join(" ")}
          {...props}
        />

        {error ? (
          <p id={errorId} role="alert" className="text-xs text-medical-red">
            {error}
          </p>
        ) : helperText ? (
          <p id={helperId} className="text-xs text-charcoal/70">
            {helperText}
          </p>
        ) : null}
      </div>
    );
  },
);

Input.displayName = "Input";
