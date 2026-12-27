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
  Modal,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useDeletePatientScan,
  usePatientGeneratedReports,
  usePatientScans,
} from "@/lib/queries/usePatientRecords";
import type { ScanReviewStatus } from "@/types";

type StatusFilter = "all" | ScanReviewStatus;

const STATUS_TABS: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "All Scans" },
  { value: "pending_review", label: "Pending Review" },
  { value: "verified", label: "Doctor Verified" },
];

export default function PatientScanHistoryPage() {
  const { data: scans = [], isLoading, isError, error, refetch } = usePatientScans();
  const {
    data: generatedReports = [],
    isLoading: isGeneratedLoading,
    isError: isGeneratedError,
    error: generatedError,
    refetch: refetchGenerated,
  } = usePatientGeneratedReports();
  const { mutateAsync: deleteScan, isPending: isDeletingScan } = useDeletePatientScan();
  const [scanToDelete, setScanToDelete] = useState<{ id: string; title: string } | null>(
    null,
  );
  const [deleteSuccess, setDeleteSuccess] = useState<{ title: string } | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");

  const filteredScans = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return scans.filter((scan) => {
      const matchesStatus =
        statusFilter === "all" || scan.status === statusFilter;
      const matchesSearch =
        !query ||
        scan.title.toLowerCase().includes(query) ||
        scan.scanCategory.toLowerCase().includes(query) ||
        scan.id.toLowerCase().includes(query);
      return matchesStatus && matchesSearch;
    });
  }, [scans, statusFilter, searchQuery]);

  const handleConfirmDeleteScan = async () => {
    if (!scanToDelete || isDeletingScan) return;
    const target = scanToDelete;
    try {
      await deleteScan(target.id);
      setDeleteSuccess({ title: target.title });
      setDeleteError(null);
      await refetch();
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : "Failed to delete X-ray record.",
      );
      setDeleteSuccess(null);
    } finally {
      setScanToDelete(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <div className="flex items-center gap-2">
          <Link href={ROUTES.patient.compareScans}>
            <Button variant="outline" size="sm">
              Compare Scans
            </Button>
          </Link>
          <Link href={ROUTES.patient.uploadXray}>
            <Button variant="primary" size="sm">
              Upload X-Ray
            </Button>
          </Link>
        </div>
      </div>

      <div className="space-y-1">
        <p className="font-medical text-xs uppercase tracking-wider text-medical-blue">
          My Health
        </p>
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Scan History
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Review all uploaded X-ray scans, analysis statuses, and doctor
          verification records.
        </p>
      </div>

      {/* Summary Cards matching Review History wireframe */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Total Scans
            </p>
            <p className="font-heading text-2xl font-bold text-charcoal mt-1">
              {scans.length}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Pending Review
            </p>
            <p className="font-heading text-2xl font-bold text-medical-blue mt-1">
              {scans.filter((s) => s.status === "pending_review").length}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="font-medical text-xs uppercase text-charcoal/65">
              Verified Scans
            </p>
            <p className="font-heading text-2xl font-bold text-charcoal mt-1">
              {scans.filter((s) => s.status === "verified").length}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <CardTitle>Uploaded X-Ray Records</CardTitle>
              <CardDescription>
                Filter by review status or search by scan category.
              </CardDescription>
            </div>

            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
              <div
                role="tablist"
                aria-label="Filter scan history"
                className="inline-flex rounded-md border border-navy-grey bg-ice-blue/50 p-1 gap-1"
              >
                {STATUS_TABS.map((tab) => {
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
                  placeholder="Search scans..."
                  aria-label="Search scans"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {deleteSuccess && (
            <Alert
              variant="info"
              title="X-ray record deleted"
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setDeleteSuccess(null)}
                >
                  Close
                </Button>
              }
            >
              &quot;{deleteSuccess.title}&quot; has been deleted from your scan
              history.
            </Alert>
          )}

          {deleteError && (
            <Alert
              variant="alert"
              title="Unable to Delete X-Ray Record"
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setDeleteError(null)}
                >
                  Close
                </Button>
              }
            >
              {deleteError}
            </Alert>
          )}

          {isLoading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Loading scan history" />
              <span className="font-sans text-sm text-charcoal">
                Loading scan history...
              </span>
            </div>
          ) : isError ? (
            <Alert
              variant="alert"
              title="Unable to Load Scan History"
              action={
                <Button variant="danger" size="sm" onClick={() => refetch()}>
                  Retry
                </Button>
              }
            >
              {error.message}
            </Alert>
          ) : filteredScans.length === 0 ? (
            <div className="space-y-4">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Scan ID</TableHead>
                    <TableHead>Scan Type</TableHead>
                    <TableHead>Uploaded Date</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Action</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow>
                    <TableCell
                      colSpan={5}
                      className="text-center text-charcoal/65 py-6"
                    >
                      No scan records available to display.
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>

              <EmptyState
                title={
                  scans.length === 0
                    ? "No X-Ray Scans Uploaded Yet"
                    : "No Matching Scans Found"
                }
                description={
                  scans.length === 0
                    ? "Your uploaded X-rays and review progress will appear here once connected to the backend."
                    : "Try clearing your search or switching the status filter."
                }
                backendNote={undefined}
                action={
                  scans.length === 0 ? (
                    <Link href={ROUTES.patient.uploadXray}>
                      <Button variant="primary">Upload X-Ray</Button>
                    </Link>
                  ) : (
                    <Button
                      variant="outline"
                      onClick={() => {
                        setStatusFilter("all");
                        setSearchQuery("");
                      }}
                    >
                      Reset Filters
                    </Button>
                  )
                }
              />
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Scan ID</TableHead>
                  <TableHead>Scan Type</TableHead>
                  <TableHead>Uploaded Date</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredScans.map((scan) => (
                  <TableRow key={scan.id}>
                    <TableCell className="font-medical text-xs">
                      {scan.id}
                    </TableCell>
                    <TableCell className="font-medium">
                      {scan.title}
                    </TableCell>
                    <TableCell className="font-medical text-xs">
                      {scan.uploadedAt}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          scan.status === "verified"
                            ? "solid-primary"
                            : "info"
                        }
                      >
                        {scan.status.replace("_", " ")}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          href={ROUTES.patient.xrayAnalysisForScan(scan.id)}
                        >
                          <Button variant="secondary" size="sm">
                            View Analysis
                          </Button>
                        </Link>
                        <Link
                          href={ROUTES.patient.compareScansWithCurrent(scan.id)}
                        >
                          <Button variant="outline" size="sm">
                            Compare
                          </Button>
                        </Link>
                        <Button
                          variant="danger"
                          size="sm"
                          disabled={isDeletingScan}
                          onClick={() =>
                            setScanToDelete({
                              id: scan.id,
                              title: scan.title,
                            })
                          }
                        >
                          Delete
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Generated Reports</CardTitle>
          <CardDescription>
            All PDF reports generated for your account.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {isGeneratedLoading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Loading generated reports" />
              <span className="font-sans text-sm text-charcoal">
                Loading generated reports...
              </span>
            </div>
          ) : isGeneratedError ? (
            <Alert
              variant="alert"
              title="Unable to Load Generated Reports"
              action={
                <Button
                  variant="danger"
                  size="sm"
                  onClick={() => refetchGenerated()}
                >
                  Retry
                </Button>
              }
            >
              {generatedError.message}
            </Alert>
          ) : generatedReports.length === 0 ? (
            <EmptyState
              title="No Generated Reports Yet"
              description="Generated reports will appear here once created."
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Report Title</TableHead>
                  <TableHead>Report Type</TableHead>
                  <TableHead>Created</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {generatedReports.map((report) => (
                  <TableRow key={report.id}>
                    <TableCell className="font-medium">
                      {report.title}
                    </TableCell>
                    <TableCell className="font-medical text-xs">
                      {report.reportType}
                    </TableCell>
                    <TableCell className="font-medical text-xs">
                      {report.generatedAt}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Modal
        isOpen={scanToDelete !== null}
        onClose={() => {
          if (!isDeletingScan) setScanToDelete(null);
        }}
        title="Delete Uploaded X-Ray Record"
        description="This action permanently removes the uploaded X-ray image and its dependent analysis records."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setScanToDelete(null)}
              disabled={isDeletingScan}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              isLoading={isDeletingScan}
              loadingText="Deleting..."
              onClick={handleConfirmDeleteScan}
              disabled={!scanToDelete}
            >
              Delete
            </Button>
          </>
        }
      >
        <p className="font-sans text-sm text-charcoal">
          Are you sure you want to delete this uploaded X-ray record?
        </p>
        {scanToDelete && (
          <p className="font-medical text-xs text-charcoal/70 mt-2">
            {scanToDelete.title} ({scanToDelete.id})
          </p>
        )}
      </Modal>
    </div>
  );
}
