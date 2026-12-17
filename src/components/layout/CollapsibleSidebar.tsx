"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import React, { useEffect } from "react";
import type { NavGroup } from "@/lib/navigation/patientNav";
import { BrandLogo } from "@/components/ui/BrandLogo";
import { Icon } from "@/components/ui/Icon";

interface CollapsibleSidebarProps {
  isOpen: boolean;
  onClose: () => void;
  groups: NavGroup[];
  roleLabel: string;
  /** Optional click handler for preview/non-navigation items (e.g., Phase 2 showcase). */
  onItemClick?: (href: string) => void;
  activeHrefOverride?: string;
}

/**
 * Controlled collapsible sidebar drawer.
 * Closed by default; opens on menu toggle and closes on second menu click,
 * navigation selection, Escape key, or backdrop click.
 */
export function CollapsibleSidebar({
  isOpen,
  onClose,
  groups,
  roleLabel,
  onItemClick,
  activeHrefOverride,
}: CollapsibleSidebarProps) {
  const pathname = usePathname();
  const currentPath = activeHrefOverride ?? pathname;

  useEffect(() => {
    if (!isOpen) return;

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };

    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-40 flex">
      {/* Backdrop */}
      <div
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 bg-charcoal/45"
      />

      {/* Drawer panel */}
      <aside
        aria-label={`${roleLabel} navigation`}
        className="relative z-50 w-72 max-w-[85vw] h-full bg-clinical-white border-r border-navy-grey flex flex-col"
      >
        <div className="h-16 px-4 border-b border-navy-grey flex items-center justify-between gap-2 shrink-0">
          <BrandLogo variant="light" />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation panel"
            className="h-9 w-9 rounded-md inline-flex items-center justify-center text-charcoal hover:bg-ice-blue hover:text-medical-blue active:bg-navy-grey/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue cursor-pointer transition-colors duration-150"
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 18 18"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M4.5 4.5L13.5 13.5M13.5 4.5L4.5 13.5"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          {groups.map((group) => (
            <div key={group.title} className="space-y-1">
              <p className="px-3 font-medical text-[11px] font-medium uppercase tracking-wider text-charcoal/60">
                {group.title}
              </p>
              <ul className="space-y-1">
                {group.items.map((item) => {
                  const isActive =
                    currentPath === item.href ||
                    (item.href !== "/" && currentPath.startsWith(`${item.href}/`));

                  const itemClasses = [
                    "w-full h-10 px-3 rounded-md flex items-center gap-2.5 text-sm font-sans font-medium transition-colors duration-150",
                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue",
                    isActive
                      ? "bg-medical-blue text-clinical-white"
                      : "text-charcoal hover:bg-ice-blue hover:text-medical-blue active:bg-navy-grey/60",
                  ].join(" ");

                  return (
                    <li key={item.href}>
                      {onItemClick ? (
                        <button
                          type="button"
                          onClick={() => {
                            onItemClick(item.href);
                            onClose();
                          }}
                          aria-current={isActive ? "page" : undefined}
                          className={`${itemClasses} text-left cursor-pointer`}
                        >
                          <Icon name={item.icon} size={17} />
                          <span>{item.label}</span>
                        </button>
                      ) : (
                        <Link
                          href={item.href}
                          onClick={onClose}
                          aria-current={isActive ? "page" : undefined}
                          className={itemClasses}
                        >
                          <Icon name={item.icon} size={17} />
                          <span>{item.label}</span>
                        </Link>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        <div className="px-4 py-3 border-t border-navy-grey bg-ice-blue/50">
          <p className="font-medical text-xs text-charcoal/75">{roleLabel}</p>
        </div>
      </aside>
    </div>
  );
}
