import React from "react";
import { PatientShell } from "@/components/patient";

// Authenticated portal shell gates rendering on session verification cookie.
export const instant = false;

export default function PatientPortalLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return <PatientShell>{children}</PatientShell>;
}
