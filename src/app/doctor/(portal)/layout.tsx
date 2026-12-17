import React from "react";
import { DoctorShell } from "@/components/doctor";

export default function DoctorPortalLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return <DoctorShell>{children}</DoctorShell>;
}
