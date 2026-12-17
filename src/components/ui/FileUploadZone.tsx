"use client";

import React, { useId, useRef, useState } from "react";
import { Button } from "./Button";

export interface FileUploadZoneProps {
  label: string;
  helperText?: string;
  accept: string;
  acceptedMimeTypes: string[];
  maxSizeMB?: number;
  selectedFile: File | null;
  error?: string;
  isUploading?: boolean;
  disabled?: boolean;
  onFileSelect: (file: File | null, validationError?: string) => void;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

/**
 * Reusable clinical file upload dropzone with file-type/size validation,
 * loading state, error messaging, and explicit Retry/Clear action.
 */
export function FileUploadZone({
  label,
  helperText,
  accept,
  acceptedMimeTypes,
  maxSizeMB = 10,
  selectedFile,
  error,
  isUploading = false,
  disabled = false,
  onFileSelect,
}: FileUploadZoneProps) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);

  const validateAndEmit = (file: File | undefined) => {
    if (!file) return;

    if (file.size === 0) {
      onFileSelect(null, "The selected file is empty. Please choose a valid file.");
      return;
    }

    const acceptedExtensions = accept
      .split(",")
      .map((ext) => ext.trim().toLowerCase())
      .filter((ext) => ext.startsWith("."));
    const fileNameLower = file.name.toLowerCase();
    const matchesExtension =
      acceptedExtensions.length > 0 &&
      acceptedExtensions.some((ext) => fileNameLower.endsWith(ext));

    const maxBytes = maxSizeMB * 1024 * 1024;
    const matchesMime =
      acceptedMimeTypes.length === 0 || acceptedMimeTypes.includes(file.type);

    if (!matchesMime && !(file.type === "" && matchesExtension)) {
      onFileSelect(
        null,
        `Unsupported file format (${file.type || "unknown"}). Please select a valid supported file.`,
      );
      return;
    }

    if (file.size > maxBytes) {
      onFileSelect(
        null,
        `File exceeds the maximum allowed size of ${maxSizeMB} MB.`,
      );
      return;
    }

    onFileSelect(file, undefined);
  };

  const handleClearOrRetry = () => {
    if (inputRef.current) {
      inputRef.current.value = "";
    }
    onFileSelect(null, undefined);
    inputRef.current?.click();
  };

  return (
    <div className="w-full space-y-2">
      <label
        htmlFor={inputId}
        className="block text-sm font-medium text-charcoal"
      >
        {label}
      </label>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled && !isUploading) setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          if (disabled || isUploading) return;
          validateAndEmit(e.dataTransfer.files?.[0]);
        }}
        className={[
          "rounded-lg border border-dashed p-6 text-center transition-colors duration-150",
          error
            ? "border-medical-red bg-medical-red/5"
            : isDragging
              ? "border-medical-blue bg-ice-blue"
              : "border-navy-grey bg-ice-blue/40 hover:border-medical-blue/60",
          disabled ? "opacity-60 pointer-events-none" : "",
        ]
          .filter(Boolean)
          .join(" ")}
      >
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          accept={accept}
          disabled={disabled || isUploading}
          onChange={(e) => validateAndEmit(e.target.files?.[0])}
          className="sr-only"
        />

        <div className="flex flex-col items-center gap-2">
          <div className="h-10 w-10 rounded-full bg-clinical-white border border-navy-grey flex items-center justify-center text-medical-blue">
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M12 16V4M12 4L7 9M12 4L17 9M4 17V19C4 20.1 4.9 21 6 21H18C19.1 21 20 20.1 20 19V17"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>

          {selectedFile ? (
            <div className="space-y-1">
              <p className="font-sans text-sm font-medium text-charcoal">
                {selectedFile.name}
              </p>
              <p className="font-medical text-xs text-charcoal/70">
                {formatFileSize(selectedFile.size)} ·{" "}
                {selectedFile.type || "Selected file"}
              </p>
            </div>
          ) : (
            <div className="space-y-1">
              <p className="font-sans text-sm text-charcoal">
                Drag and drop file here, or browse from your device
              </p>
              {helperText && (
                <p className="font-medical text-xs text-charcoal/70">
                  {helperText}
                </p>
              )}
            </div>
          )}

          <div className="pt-2 flex flex-wrap items-center justify-center gap-2">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              isLoading={isUploading}
              loadingText="Uploading..."
              disabled={disabled}
              onClick={() => inputRef.current?.click()}
            >
              {selectedFile ? "Replace File" : "Choose File"}
            </Button>

            {selectedFile && !isUploading && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={disabled}
                onClick={() => {
                  if (inputRef.current) inputRef.current.value = "";
                  onFileSelect(null, undefined);
                }}
              >
                Remove
              </Button>
            )}

            {error && !isUploading && (
              <Button
                type="button"
                variant="danger"
                size="sm"
                onClick={handleClearOrRetry}
              >
                Retry
              </Button>
            )}
          </div>
        </div>
      </div>

      {error && (
        <p role="alert" className="text-xs font-sans text-medical-red">
          {error}
        </p>
      )}
    </div>
  );
}
