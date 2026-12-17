"use client";

import React, { Suspense, useState } from "react";
import type { NavGroup } from "@/lib/navigation/patientNav";
import { AppHeader } from "./AppHeader";
import { CollapsibleSidebar } from "./CollapsibleSidebar";

interface AppShellProps {
  children: React.ReactNode;
  navGroups: NavGroup[];
  roleLabel: string;
  userLabel?: string;
  headerAction?: React.ReactNode;
  /** Optional overrides used for non-routing component verification in Phase 2. */
  onNavItemClick?: (href: string) => void;
  activeHrefOverride?: string;
}

/**
 * Main authenticated application shell keeping the sidebar collapsed by default.
 */
export function AppShell({
  children,
  navGroups,
  roleLabel,
  userLabel,
  headerAction,
  onNavItemClick,
  activeHrefOverride,
}: AppShellProps) {
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  return (
    <div className="min-h-screen flex flex-col bg-ice-blue">
      <AppHeader
        isSidebarOpen={isSidebarOpen}
        onToggleSidebar={() => setIsSidebarOpen((prev) => !prev)}
        roleLabel={roleLabel}
        userLabel={userLabel}
        rightAction={headerAction}
      />

      <Suspense fallback={null}>
        <CollapsibleSidebar
          isOpen={isSidebarOpen}
          onClose={() => setIsSidebarOpen(false)}
          groups={navGroups}
          roleLabel={roleLabel}
          onItemClick={onNavItemClick}
          activeHrefOverride={activeHrefOverride}
        />
      </Suspense>

      <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {children}
      </main>
    </div>
  );
}
