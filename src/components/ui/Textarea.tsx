"use client";

import React, { forwardRef, useId } from "react";

export interface TextareaProps
  extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  helperText?: string;
  error?: string;
}

/**
 * Multi-line clinical text area compatible with React Hook Form.
 */
export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  (
    {
      label,
      helperText,
      error,
      id,
      required,
      disabled,
      rows = 4,
      className = "",
      ...props
    },
    ref,
  ) => {
    const generatedId = useId();
    const textareaId = id ?? generatedId;
    const errorId = `${textareaId}-error`;
    const helperId = `${textareaId}-helper`;

    return (
      <div className="w-full space-y-1.5">
        {label && (
          <label
            htmlFor={textareaId}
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

        <textarea
          ref={ref}
          id={textareaId}
          rows={rows}
          required={required}
          disabled={disabled}
          aria-invalid={Boolean(error)}
          aria-describedby={
            error ? errorId : helperText ? helperId : undefined
          }
          className={[
            "w-full px-3 py-2.5 rounded-md border text-sm font-sans text-charcoal bg-clinical-white placeholder:text-charcoal/45 transition-colors duration-150 resize-y",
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

Textarea.displayName = "Textarea";
