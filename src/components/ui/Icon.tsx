import React from "react";

export type IconName =
  | "dashboard"
  | "upload"
  | "history"
  | "compare"
  | "file-text"
  | "scan"
  | "sparkles"
  | "message-circle"
  | "stethoscope"
  | "calendar"
  | "camp"
  | "workshop"
  | "event"
  | "clipboard-list"
  | "user-circle"
  | "log-out"
  | "search"
  | "refresh"
  | "send"
  | "trash"
  | "printer"
  | "mic"
  | "check-circle"
  | "alert-circle";

interface IconProps {
  name: IconName;
  className?: string;
  size?: number;
}

/**
 * Consistent inline SVG icon set for MediCue AI (1.8px stroke, currentColor).
 */
export function Icon({ name, className = "", size = 18 }: IconProps) {
  const props = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true as const,
    className: `shrink-0 ${className}`.trim(),
  };

  switch (name) {
    case "dashboard":
      return (
        <svg {...props}>
          <rect x="3" y="3" width="7" height="9" rx="1" />
          <rect x="14" y="3" width="7" height="5" rx="1" />
          <rect x="14" y="12" width="7" height="9" rx="1" />
          <rect x="3" y="16" width="7" height="5" rx="1" />
        </svg>
      );
    case "upload":
      return (
        <svg {...props}>
          <path d="M12 16V4M12 4L7 9M12 4L17 9" />
          <path d="M4 17V19C4 20.1 4.9 21 6 21H18C19.1 21 20 20.1 20 19V17" />
        </svg>
      );
    case "history":
      return (
        <svg {...props}>
          <path d="M3 12A9 9 0 1 0 6 5.3L3 8" />
          <path d="M3 3V8H8" />
          <path d="M12 7V12L15 14" />
        </svg>
      );
    case "compare":
      return (
        <svg {...props}>
          <rect x="3" y="4" width="7" height="16" rx="1" />
          <rect x="14" y="4" width="7" height="16" rx="1" />
          <path d="M10 12H14" />
        </svg>
      );
    case "file-text":
      return (
        <svg {...props}>
          <path d="M14 2H6C4.9 2 4 2.9 4 4V20C4 21.1 4.9 22 6 22H18C19.1 22 20 21.1 20 20V8L14 2Z" />
          <path d="M14 2V8H20" />
          <path d="M8 13H16M8 17H13" />
        </svg>
      );
    case "scan":
      return (
        <svg {...props}>
          <path d="M3 7V5C3 3.9 3.9 3 5 3H7M17 3H19C20.1 3 21 3.9 21 5V7M21 17V19C21 20.1 20.1 21 19 21H17M7 21H5C3.9 21 3 20.1 3 19V17" />
          <rect x="7" y="7" width="10" height="10" rx="1" />
        </svg>
      );
    case "sparkles":
      return (
        <svg {...props}>
          <path d="M12 3L14.2 8.8L20 11L14.2 13.2L12 19L9.8 13.2L4 11L9.8 8.8L12 3Z" />
        </svg>
      );
    case "message-circle":
      return (
        <svg {...props}>
          <path d="M21 11.5A8.5 8.5 0 0 1 12.5 20A8.4 8.4 0 0 1 8.5 19L3 20L4.3 15.2A8.5 8.5 0 1 1 21 11.5Z" />
        </svg>
      );
    case "stethoscope":
      return (
        <svg {...props}>
          <path d="M4 3V8A4 4 0 0 0 12 8V3" />
          <path d="M8 12V16A4 4 0 0 0 16 16V14" />
          <circle cx="18" cy="12" r="2" />
        </svg>
      );
    case "calendar":
      return (
        <svg {...props}>
          <rect x="3" y="4" width="18" height="18" rx="2" />
          <path d="M16 2V6M8 2V6M3 10H21" />
        </svg>
      );
    case "camp":
      return (
        <svg {...props}>
          <path d="M12 3L3 20H21L12 3Z" />
          <path d="M12 10V16M9 13H15" />
        </svg>
      );
    case "workshop":
      return (
        <svg {...props}>
          <path d="M2 4H10A2 2 0 0 1 12 6V20A1.5 1.5 0 0 0 10.5 18.5H2V4Z" />
          <path d="M22 4H14A2 2 0 0 0 12 6V20A1.5 1.5 0 0 1 13.5 18.5H22V4Z" />
        </svg>
      );
    case "event":
      return (
        <svg {...props}>
          <path d="M17 21V19A4 4 0 0 0 13 15H5A4 4 0 0 0 1 19V21" />
          <circle cx="9" cy="7" r="4" />
          <path d="M23 21V19A4 4 0 0 0 20 15.1M16 3.1A4 4 0 0 1 16 10.9" />
        </svg>
      );
    case "clipboard-list":
      return (
        <svg {...props}>
          <rect x="8" y="2" width="8" height="4" rx="1" />
          <path d="M16 4H18C19.1 4 20 4.9 20 6V20C20 21.1 19.1 22 18 22H6C4.9 22 4 21.1 4 20V6C4 4.9 4.9 4 6 4H8" />
          <path d="M9 12H15M9 16H13" />
        </svg>
      );
    case "user-circle":
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="9" />
          <circle cx="12" cy="10" r="3" />
          <path d="M7 18.5C8.3 16.7 10 16 12 16C14 16 15.7 16.7 17 18.5" />
        </svg>
      );
    case "log-out":
      return (
        <svg {...props}>
          <path d="M9 21H5C3.9 21 3 20.1 3 19V5C3 3.9 3.9 3 5 3H9" />
          <path d="M16 17L21 12L16 7M21 12H9" />
        </svg>
      );
    case "search":
      return (
        <svg {...props}>
          <circle cx="11" cy="11" r="7" />
          <path d="M21 21L16.65 16.65" />
        </svg>
      );
    case "refresh":
      return (
        <svg {...props}>
          <path d="M21 12A9 9 0 0 1 6 18.7L3 16" />
          <path d="M3 12A9 9 0 0 1 18 5.3L21 8" />
          <path d="M21 3V8H16M3 21V16H8" />
        </svg>
      );
    case "send":
      return (
        <svg {...props}>
          <path d="M22 2L11 13" />
          <path d="M22 2L15 22L11 13L2 9L22 2Z" />
        </svg>
      );
    case "trash":
      return (
        <svg {...props}>
          <path d="M3 6H21M8 6V4H16V6M6 6L7 20H17L18 6" />
        </svg>
      );
    case "printer":
      return (
        <svg {...props}>
          <path d="M6 9V2H18V9" />
          <path d="M6 18H4C2.9 18 2 17.1 2 16V11C2 9.9 2.9 9 4 9H20C21.1 9 22 9.9 22 11V16C22 17.1 21.1 18 20 18H18" />
          <rect x="6" y="14" width="12" height="8" />
        </svg>
      );
    case "mic":
      return (
        <svg {...props}>
          <rect x="9" y="2" width="6" height="11" rx="3" />
          <path d="M5 10A7 7 0 0 0 19 10" />
          <path d="M12 17V22M8 22H16" />
        </svg>
      );
    case "check-circle":
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="9" />
          <path d="M8.5 12.5L11 15L15.5 9.5" />
        </svg>
      );
    case "alert-circle":
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="9" />
          <path d="M12 8V12M12 16H12.01" />
        </svg>
      );
  }
}
