"use client";

import React, { useEffect, useId } from "react";

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

/**
 * Accessible clinical dialog for workflow-required confirmations and details.
 */
export function Modal({
  isOpen,
  onClose,
  title,
  description,
  children,
  footer,
}: ModalProps) {
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-charcoal/50"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-lg border border-navy-grey bg-clinical-white"
      >
        <div className="px-6 py-4 border-b border-navy-grey flex items-start justify-between gap-4">
          <div>
            <h2
              id={titleId}
              className="font-heading text-lg font-semibold text-charcoal"
            >
              {title}
            </h2>
            {description && (
              <p
                id={descriptionId}
                className="font-sans text-sm text-charcoal/75 mt-1"
              >
                {description}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="h-8 w-8 rounded-md inline-flex items-center justify-center text-charcoal/70 hover:bg-ice-blue hover:text-medical-blue active:bg-navy-grey/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue cursor-pointer shrink-0"
          >
            <svg
              width="16"
              height="16"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M4 4L12 12M12 4L4 12"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>

        <div className="p-6 font-sans text-sm text-charcoal">{children}</div>

        {footer && (
          <div className="px-6 py-4 border-t border-navy-grey bg-ice-blue/40 flex items-center justify-end gap-3">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
