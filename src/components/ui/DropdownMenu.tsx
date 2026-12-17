"use client";

import React, { useEffect, useRef, useState } from "react";

export interface DropdownItem {
  id: string;
  label: string;
  onSelect: () => void;
  danger?: boolean;
  disabled?: boolean;
}

interface DropdownMenuProps {
  triggerLabel: string;
  items: DropdownItem[];
  align?: "left" | "right";
  disabled?: boolean;
}

/**
 * Controlled dropdown menu that displays options only on user interaction
 * and closes automatically after selection, outside click, or Escape.
 */
export function DropdownMenu({
  triggerLabel,
  items,
  align = "right",
  disabled = false,
}: DropdownMenuProps) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;

    const handleClickOutside = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    };

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [open]);

  return (
    <div ref={containerRef} className="relative inline-block">
      <button
        type="button"
        disabled={disabled}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="h-10 px-3.5 rounded-md border border-navy-grey bg-clinical-white text-sm font-sans font-medium text-charcoal inline-flex items-center gap-2 hover:bg-ice-blue hover:border-medical-blue/50 active:bg-ice-blue/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue focus-visible:ring-offset-2 disabled:opacity-50 disabled:pointer-events-none cursor-pointer transition-colors duration-150"
      >
        <span>{triggerLabel}</span>
        <svg
          width="14"
          height="14"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M4 6L8 10L12 6"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>

      {open && (
        <div
          role="menu"
          className={`absolute z-40 mt-1.5 min-w-48 rounded-md border border-navy-grey bg-clinical-white py-1 ${
            align === "right" ? "right-0" : "left-0"
          }`}
        >
          {items.map((item) => (
            <button
              key={item.id}
              type="button"
              role="menuitem"
              disabled={item.disabled}
              onClick={() => {
                setOpen(false);
                item.onSelect();
              }}
              className={`w-full px-3.5 py-2 text-left text-sm font-sans transition-colors duration-150 cursor-pointer disabled:opacity-50 disabled:pointer-events-none ${
                item.danger
                  ? "text-medical-red hover:bg-medical-red/10 active:bg-medical-red/20"
                  : "text-charcoal hover:bg-ice-blue active:bg-navy-grey/60"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
