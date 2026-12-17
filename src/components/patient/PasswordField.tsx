"use client";

import React, { forwardRef, useId, useState } from "react";

export interface PasswordFieldProps
  extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "type"> {
  label: string;
  helperText?: string;
  error?: string;
}

/**
 * Accessible password input with show/hide toggle matching clinical Input styling.
 */
export const PasswordField = forwardRef<HTMLInputElement, PasswordFieldProps>(
  (
    {
      label,
      helperText,
      error,
      id,
      required,
      disabled,
      className = "",
      ...props
    },
    ref,
  ) => {
    const [isVisible, setIsVisible] = useState(false);
    const generatedId = useId();
    const inputId = id ?? generatedId;
    const errorId = `${inputId}-error`;
    const helperId = `${inputId}-helper`;

    return (
      <div className="w-full space-y-1.5">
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

        <div className="relative">
          <input
            ref={ref}
            id={inputId}
            type={isVisible ? "text" : "password"}
            required={required}
            disabled={disabled}
            aria-invalid={Boolean(error)}
            aria-describedby={
              error ? errorId : helperText ? helperId : undefined
            }
            className={[
              "w-full h-10 pl-3 pr-11 rounded-md border text-sm font-sans text-charcoal bg-clinical-white placeholder:text-charcoal/45 transition-colors duration-150",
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

          <button
            type="button"
            disabled={disabled}
            onClick={() => setIsVisible((prev) => !prev)}
            aria-label={isVisible ? "Hide password" : "Show password"}
            className="absolute right-1.5 top-1/2 -translate-y-1/2 h-7 px-2 rounded text-xs font-medical text-charcoal/75 hover:bg-ice-blue hover:text-medical-blue active:bg-navy-grey/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue disabled:opacity-50 cursor-pointer transition-colors duration-150"
          >
            {isVisible ? "Hide" : "Show"}
          </button>
        </div>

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

PasswordField.displayName = "PasswordField";
