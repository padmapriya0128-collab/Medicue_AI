"use client";

import React, { forwardRef, useId } from "react";

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectProps
  extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  helperText?: string;
  error?: string;
  placeholder?: string;
  options: SelectOption[];
}

/**
 * Accessible clinical select control compatible with React Hook Form.
 */
export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  (
    {
      label,
      helperText,
      error,
      placeholder,
      options,
      id,
      required,
      disabled,
      className = "",
      ...props
    },
    ref,
  ) => {
    const generatedId = useId();
    const selectId = id ?? generatedId;
    const errorId = `${selectId}-error`;
    const helperId = `${selectId}-helper`;

    return (
      <div className="w-full space-y-1.5">
        {label && (
          <label
            htmlFor={selectId}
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

        <div className="relative">
          <select
            ref={ref}
            id={selectId}
            required={required}
            disabled={disabled}
            aria-invalid={Boolean(error)}
            aria-describedby={
              error ? errorId : helperText ? helperId : undefined
            }
            className={[
              "w-full h-10 pl-3 pr-9 rounded-md border text-sm font-sans text-charcoal bg-clinical-white appearance-none transition-colors duration-150 cursor-pointer",
              error
                ? "border-medical-red focus:outline-none focus:border-medical-red focus:ring-2 focus:ring-medical-red/20"
                : "border-navy-grey hover:border-medical-blue/60 focus:outline-none focus:border-medical-blue focus:ring-2 focus:ring-medical-blue/20",
              "disabled:bg-ice-blue disabled:text-charcoal/50 disabled:border-navy-grey disabled:cursor-not-allowed",
              className,
            ]
              .filter(Boolean)
              .join(" ")}
            {...props}
          >
            {placeholder && (
              <option value="" disabled>
                {placeholder}
              </option>
            )}
            {options.map((opt) => (
              <option key={opt.value} value={opt.value} disabled={opt.disabled}>
                {opt.label}
              </option>
            ))}
          </select>

          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
            className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-charcoal/70"
          >
            <path
              d="M4 6L8 10L12 6"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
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

Select.displayName = "Select";
