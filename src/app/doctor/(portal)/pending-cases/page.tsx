"use client";

import Link from "next/link";
import React, { useMemo, useState } from "react";
import { BackButton } from "@/components/layout";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import { useDoctorCases } from "@/lib/queries/useDoctorPortal";
import type { DoctorCaseStatus } from "@/types";

type CaseFilter = "all" | DoctorCaseStatus;

const CASE_TABS: { value: CaseFilter; label: string }[] = [
  { value: "all", label: "All Cases" },
  { value: "pending_review", label: "Pending Review" },
  { value: "in_review", label: "In Review" },
  { value: "needs_info", label: "Needs Info" },
  { value: "verified", label: "Verified" },
];

export default function DoctorPendingCasesPage() {
  const {
    data: cases = [],
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useDoctorCases();

  const [statusFilter, setStatusFilter] = useState<CaseFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");

  const filteredCases = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return cases.filter((c) => {
      const matchesStatus = statusFilter === "all" || c.status === statusFilter;
      const matchesQuery =
        !q ||
        c.patientName.toLowerCase().includes(q) ||
        c.scanTitle.toLowerCase().includes(q) ||
        c.id.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [cases, statusFilter, searchQuery]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.doctor.dashboard}
        />
        <div className="flex items-center gap-2">
          <Badge variant="info">Clinical Review</Badge>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            isLoading={isFetching && !isLoading}
            loadingText="Refreshing..."
            onClick={() => refetch()}
          >
            Refresh
          </Button>
        </div>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Pending Patient Cases
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Select a patient case to inspect the uploaded X-ray, review AI
          preliminary findings, compare prior scans, and sign the verified
          report.
        </p>
      </div>

      <Card>
        <CardHeader>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <CardTitle>Case Queue</CardTitle>
              <CardDescription>
                Filter by review status or search by patient name or case ID.
              </CardDescription>
            </div>

            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
              <div
                role="tablist"
                aria-label="Filter patient cases"
                className="inline-flex flex-wrap rounded-md border border-navy-grey bg-ice-blue/50 p-1 gap-1"
              >
                {CASE_TABS.map((tab) => {
                  const active = statusFilter === tab.value;
                  return (
                    <button
                      key={tab.value}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setStatusFilter(tab.value)}
                      className={`h-8 px-3 rounded text-xs font-sans font-medium transition-colors duration-150 cursor-pointer ${
                        active
                          ? "bg-medical-blue text-clinical-white"
                          : "text-charcoal hover:bg-clinical-white"
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              <div className="w-full sm:w-56">
                <Input
                  type="search"
                  placeholder="Search cases..."
                  aria-label="Search patient cases"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {isLoading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Loading pending cases" />
              <span className="font-sans text-sm text-charcoal">
                Loading patient cases...
              </span>
            </div>
          ) : isError ? (
            <Alert
              variant="alert"
              title="Unable to Load Cases"
              action={
                <Button variant="danger" size="sm" onClick={() => refetch()}>
                  Retry
                </Button>
              }
            >
              {error.message}
            </Alert>
          ) : filteredCases.length === 0 ? (
            <EmptyState
              title={
                cases.length === 0
                  ? "No Pending Patient Cases"
                  : "No Matching Cases Found"
              }
              description={
                cases.length === 0
                  ? "Patient X-ray review requests will appear here once connected to Saniya's backend."
                  : "Try clearing your search or switching the status filter."
              }
              backendNote={
                cases.length === 0
                  ? "TODO(backend): Connect GET /doctor/cases via TanStack Query"
                  : undefined
              }
              action={
                cases.length > 0 ? (
                  <Button
                    variant="outline"
                    onClick={() => {
                      setStatusFilter("all");
                      setSearchQuery("");
                    }}
                  >
                    Reset Filters
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Case ID</TableHead>
                  <TableHead>Patient</TableHead>
                  <TableHead>Scan</TableHead>
                  <TableHead>Submitted</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredCases.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell className="font-medical text-xs">
                      {c.id}
                    </TableCell>
                    <TableCell className="font-medium">{c.patientName}</TableCell>
                    <TableCell>{c.scanTitle}</TableCell>
                    <TableCell className="font-medical text-xs">
                      {c.submittedAt}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          c.status === "verified"
                            ? "solid-primary"
                            : c.status === "rejected"
                              ? "alert"
                              : "info"
                        }
                      >
                        {c.status.replace("_", " ")}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <Link href={ROUTES.doctor.caseDetail(c.id)}>
                        <Button variant="primary" size="sm">
                          Open Case
                        </Button>
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
