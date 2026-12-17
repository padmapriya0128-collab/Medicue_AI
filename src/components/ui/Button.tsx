"use client";

import React, { forwardRef } from "react";
import { Spinner } from "./Spinner";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "outline"
  | "danger"
  | "ghost";

export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  isLoading?: boolean;
  loadingText?: string;
  fullWidth?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-medical-blue text-clinical-white border border-medical-blue hover:bg-medical-blue/90 active:bg-medical-blue/80 focus-visible:ring-medical-blue",
  secondary:
    "bg-ice-blue text-medical-blue border border-navy-grey hover:bg-navy-grey/60 active:bg-navy-grey focus-visible:ring-medical-blue",
  outline:
    "bg-clinical-white text-charcoal border border-navy-grey hover:bg-ice-blue hover:border-medical-blue/50 active:bg-ice-blue/80 focus-visible:ring-medical-blue",
  danger:
    "bg-medical-red text-clinical-white border border-medical-red hover:bg-medical-red/90 active:bg-medical-red/80 focus-visible:ring-medical-red",
  ghost:
    "bg-transparent text-charcoal border border-transparent hover:bg-ice-blue active:bg-navy-grey/50 focus-visible:ring-medical-blue",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-9 px-3 text-xs",
  md: "h-10 px-4 text-sm",
  lg: "h-11 px-6 text-sm",
};

/**
 * Standard MediCue AI button with consistent dimensions and explicit
 * default, hover, active, focus, disabled, and loading states.
 */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = "primary",
      size = "md",
      isLoading = false,
      loadingText,
      fullWidth = false,
      disabled,
      type = "button",
      className = "",
      children,
      ...props
    },
    ref,
  ) => {
    const isDisabled = Boolean(disabled || isLoading);

    return (
      <button
        ref={ref}
        type={type}
        disabled={isDisabled}
        aria-busy={isLoading || undefined}
        className={[
          "inline-flex items-center justify-center gap-2 rounded-md font-sans font-medium whitespace-nowrap transition-colors duration-150",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-clinical-white",
          "disabled:opacity-50 disabled:pointer-events-none cursor-pointer",
          VARIANT_CLASSES[variant],
          SIZE_CLASSES[size],
          fullWidth ? "w-full" : "",
          className,
        ]
          .filter(Boolean)
          .join(" ")}
        {...props}
      >
        {isLoading && <Spinner size="sm" label={loadingText ?? "Loading"} />}
        <span>{isLoading && loadingText ? loadingText : children}</span>
      </button>
    );
  },
);

Button.displayName = "Button";
