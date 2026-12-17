import React from "react";
import { PatientShell } from "@/components/patient";

export default function PatientPortalLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return <PatientShell>{children}</PatientShell>;
}
