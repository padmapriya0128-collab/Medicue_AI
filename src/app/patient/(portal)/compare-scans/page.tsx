"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useEffect, useMemo, useRef, useState } from "react";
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
  Select,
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
  useComparePatientScans,
  usePatientScans,
} from "@/lib/queries/usePatientRecords";
import type { PathologyComparisonItem, PatientScanRecord } from "@/types";

const COMPARISON_DISCLAIMER =
  "AI-generated comparison for research and informational purposes only. Changes in model prediction scores do not establish clinical improvement, disease progression, or diagnosis. All findings must be reviewed by a qualified radiologist or healthcare professional.";

function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "Unavailable";
  }
  return value.toFixed(4);
}

function formatDiff(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(4)}`;
}

function categoryBadgeVariant(
  category: PathologyComparisonItem["category"],
): "solid-primary" | "info" | "alert" | "neutral" {
  switch (category) {
    case "worsened":
    case "new":
      return "alert";
    case "improved":
    case "no_longer_detected":
      return "solid-primary";
    case "persistent":
      return "info";
    default:
      return "neutral";
  }
}

function categoryLabel(category: PathologyComparisonItem["category"]): string {
  switch (category) {
    case "improved":
      return "Decreased score";
    case "new":
      return "Newly detected";
    case "persistent":
      return "Persistent";
    case "worsened":
      return "Increased score";
    case "no_longer_detected":
      return "No longer detected";
    case "not_detected":
      return "Below threshold";
    default:
      return "Unavailable";
  }
}

interface FindingCategoryCardProps {
  title: string;
  description: string;
  emptyText: string;
  items: PathologyComparisonItem[];
  badgeVariant: "solid-primary" | "info" | "alert" | "neutral";
  deltaLabel: string;
}

function FindingCategoryCard({
  title,
  description,
  emptyText,
  items,
  badgeVariant,
  deltaLabel,
}: FindingCategoryCardProps) {
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>{title}</CardTitle>
            <CardDescription>{description}</CardDescription>
          </div>
          <Badge variant={items.length > 0 ? badgeVariant : "neutral"}>
            {items.length}
          </Badge>
        </div>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="font-sans text-sm text-charcoal/70">{emptyText}</p>
        ) : (
          <div className="space-y-3">
            {items.map((item) => (
              <div
                key={item.label}
                className="rounded-md border border-navy-grey bg-ice-blue/40 p-3.5 space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-heading text-sm font-semibold text-charcoal">
                    {item.label}
                  </p>
                  <Badge variant={badgeVariant}>
                    {deltaLabel}: {formatDiff(item.scoreDifference)}
                  </Badge>
                </div>
                <div className="grid grid-cols-3 gap-2 font-medical text-xs">
                  <div>
                    <span className="text-charcoal/65 block">Baseline</span>
                    <span className="text-charcoal font-medium">
                      {formatScore(item.baselineScore)}
                    </span>
                  </div>
                  <div>
                    <span className="text-charcoal/65 block">Follow-up</span>
                    <span className="text-charcoal font-medium">
                      {formatScore(item.followupScore)}
                    </span>
                  </div>
                  <div>
                    <span className="text-charcoal/65 block">Direction</span>
                    <span className="text-charcoal font-medium capitalize">
                      {item.direction}
                    </span>
                  </div>
                </div>
                <p className="font-sans text-xs text-charcoal/80 leading-relaxed">
                  {item.explanation}
                </p>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

interface LocalPreviewSlot {
  file: File;
  url: string;
  resolution: string;
}

const COMPARE_ZOOM_STEPS = [1, 1.25, 1.5] as const;

interface ScanComparisonSlotProps {
  slotTitle: string;
  badgeLabel: string;
  badgeVariant: "neutral" | "info";
  backendScan?: PatientScanRecord;
  localSlot: LocalPreviewSlot | null;
  zoom: number;
  isInverted: boolean;
  onSelectLocalFile: (file: File) => void;
  onClearLocalFile: () => void;
}

function ScanComparisonSlot({
  slotTitle,
  badgeLabel,
  badgeVariant,
  backendScan,
  localSlot,
  zoom,
  isInverted,
  onSelectLocalFile,
  onClearLocalFile,
}: ScanComparisonSlotProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const imageUrl = backendScan?.imageUrl ?? localSlot?.url ?? null;
  const displayTitle = backendScan?.title ?? localSlot?.file.name ?? null;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <CardTitle>{slotTitle}</CardTitle>
            <Badge variant={badgeVariant}>{badgeLabel}</Badge>
          </div>

          <div className="flex items-center gap-2">
            <input
              ref={inputRef}
              type="file"
              accept=".png,.jpg,.jpeg,image/png,image/jpeg"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onSelectLocalFile(file);
              }}
              className="sr-only"
            />
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => inputRef.current?.click()}
            >
              {localSlot ? "Replace Local" : "Load Local Image"}
            </Button>
            {localSlot && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  if (inputRef.current) inputRef.current.value = "";
                  onClearLocalFile();
                }}
              >
                Remove
              </Button>
            )}
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {imageUrl ? (
          <div className="rounded-lg border border-navy-grey bg-charcoal min-h-72 overflow-auto flex items-center justify-center p-4">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={imageUrl}
              alt={`${slotTitle}: ${displayTitle ?? "X-ray scan"}`}
              style={{
                transform: `scale(${zoom})`,
                filter: `invert(${isInverted ? 1 : 0})`,
              }}
              className="max-h-64 w-auto object-contain transition-transform duration-150 select-none"
            />
          </div>
        ) : (
          <div className="rounded-lg border border-navy-grey bg-ice-blue/50 min-h-64 flex flex-col items-center justify-center p-6 text-center space-y-2">
            <p className="font-heading text-sm font-semibold text-charcoal">
              {backendScan ? backendScan.title : `${slotTitle} Slot`}
            </p>
            <p className="font-sans text-xs text-charcoal/75 max-w-xs">
              Select a scan from the dropdown above or load a local PNG/JPG
              X-ray image to inspect side-by-side.
            </p>
          </div>
        )}

        <dl className="grid grid-cols-2 gap-3 rounded-md border border-navy-grey bg-ice-blue/40 p-3.5 font-medical text-xs">
          <div>
            <dt className="text-charcoal/65 uppercase">Scan / File</dt>
            <dd className="text-charcoal font-medium mt-0.5 truncate">
              {displayTitle ?? "—"}
            </dd>
          </div>
          <div>
            <dt className="text-charcoal/65 uppercase">Date</dt>
            <dd className="text-charcoal font-medium mt-0.5">
              {backendScan?.uploadedAt ??
                (localSlot
                  ? new Date(localSlot.file.lastModified).toLocaleDateString()
                  : "—")}
            </dd>
          </div>
          <div>
            <dt className="text-charcoal/65 uppercase">View / Category</dt>
            <dd className="text-charcoal font-medium mt-0.5">
              {backendScan?.viewType ??
                backendScan?.scanCategory ??
                (localSlot ? "Local Preview" : "—")}
            </dd>
          </div>
          <div>
            <dt className="text-charcoal/65 uppercase">Resolution</dt>
            <dd className="text-charcoal font-medium mt-0.5">
              {backendScan?.resolution ?? localSlot?.resolution ?? "—"}
            </dd>
          </div>
        </dl>
      </CardContent>
    </Card>
  );
}

function CompareScansContent() {
  const searchParams = useSearchParams();
  const initialCurrent = searchParams.get("current") ?? "";

  const {
    data: scans = [],
    isLoading: isLoadingScans,
    isError: isScansError,
    error: scansError,
    refetch: refetchScans,
  } = usePatientScans();

  const [previousScanId, setPreviousScanId] = useState("");
  const [currentScanId, setCurrentScanId] = useState(initialCurrent);
  const [previousLocal, setPreviousLocal] = useState<LocalPreviewSlot | null>(
    null,
  );
  const [currentLocal, setCurrentLocal] = useState<LocalPreviewSlot | null>(
    null,
  );
  const [zoomIndex, setZoomIndex] = useState(0);
  const [isInverted, setIsInverted] = useState(false);

  const zoom = COMPARE_ZOOM_STEPS[zoomIndex];

  useEffect(() => {
    return () => {
      if (previousLocal) URL.revokeObjectURL(previousLocal.url);
    };
  }, [previousLocal]);

  useEffect(() => {
    return () => {
      if (currentLocal) URL.revokeObjectURL(currentLocal.url);
    };
  }, [currentLocal]);

  const loadLocalIntoSlot = (
    file: File,
    setter: React.Dispatch<React.SetStateAction<LocalPreviewSlot | null>>,
  ) => {
    const url = URL.createObjectURL(file);
    const img = new window.Image();
    img.onload = () => {
      setter({
        file,
        url,
        resolution: `${img.naturalWidth} × ${img.naturalHeight} px`,
      });
    };
    img.onerror = () => {
      setter({ file, url, resolution: "Unavailable" });
    };
    img.src = url;
  };

  const {
    data: comparison,
    isLoading: isComparing,
    isError: isCompareError,
    error: compareError,
    refetch: refetchComparison,
  } = useComparePatientScans(previousScanId, currentScanId);

  const scanOptions = useMemo(
    () =>
      scans.map((scan) => ({
        value: scan.id,
        label: `${scan.title} (${scan.uploadedAt})`,
      })),
    [scans],
  );

  const selectedPreviousRecord =
    comparison?.previousScan ?? scans.find((s) => s.id === previousScanId);
  const selectedCurrentRecord =
    comparison?.currentScan ?? scans.find((s) => s.id === currentScanId);

  const hasSameSelection =
    Boolean(previousScanId) &&
    Boolean(currentScanId) &&
    previousScanId === currentScanId;

  const canSwap = Boolean(
    previousScanId || currentScanId || previousLocal || currentLocal,
  );

  const handleSwapScans = () => {
    setPreviousScanId(currentScanId);
    setCurrentScanId(previousScanId);
    setPreviousLocal(currentLocal);
    setCurrentLocal(previousLocal);
  };

  const hasAnyImage = Boolean(
    selectedPreviousRecord?.imageUrl ||
      selectedCurrentRecord?.imageUrl ||
      previousLocal ||
      currentLocal,
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Link href={ROUTES.patient.scanHistory}>
            <Button variant="outline" size="sm">
              Scan History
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
          Compare Scans
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Select a previous baseline X-ray and a current follow-up X-ray to
          inspect side-by-side changes and historical findings.
        </p>
      </div>

      {/* Scan Selection & Synchronized View Controls */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Scan Selection &amp; Viewer Sync</CardTitle>
              <CardDescription>
                Choose two distinct scans or load local X-ray previews below.
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={!canSwap}
                onClick={handleSwapScans}
              >
                Swap Baseline ↔ Current
              </Button>
              <Button
                type="button"
                variant={zoomIndex > 0 ? "primary" : "secondary"}
                size="sm"
                disabled={!hasAnyImage}
                onClick={() =>
                  setZoomIndex((prev) => (prev + 1) % COMPARE_ZOOM_STEPS.length)
                }
              >
                Sync Zoom ({Math.round(zoom * 100)}%)
              </Button>
              <Button
                type="button"
                variant={isInverted ? "primary" : "secondary"}
                size="sm"
                disabled={!hasAnyImage}
                onClick={() => setIsInverted((prev) => !prev)}
              >
                Sync Invert {isInverted ? "(On)" : "(Off)"}
              </Button>
              {(zoomIndex > 0 || isInverted) && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setZoomIndex(0);
                    setIsInverted(false);
                  }}
                >
                  Reset View
                </Button>
              )}
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {isLoadingScans ? (
            <div className="py-6 flex items-center gap-2 text-medical-blue">
              <Spinner size="sm" label="Loading scans" />
              <span className="font-sans text-sm text-charcoal">
                Loading available scans...
              </span>
            </div>
          ) : isScansError ? (
            <Alert
              variant="alert"
              title="Unable to Load Scan List"
              action={
                <Button
                  variant="danger"
                  size="sm"
                  onClick={() => refetchScans()}
                >
                  Retry
                </Button>
              }
            >
              {scansError.message}
            </Alert>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Select
                label="Previous Scan (Baseline)"
                placeholder={
                  scanOptions.length > 0
                    ? "Select previous scan"
                    : "No backend scans loaded"
                }
                disabled={scanOptions.length === 0}
                options={scanOptions.map((opt) => ({
                  ...opt,
                  disabled: opt.value === currentScanId,
                }))}
                value={previousScanId}
                onChange={(e) => setPreviousScanId(e.target.value)}
              />
              <Select
                label="Current Scan (Follow-up)"
                placeholder={
                  scanOptions.length > 0
                    ? "Select current scan"
                    : "No backend scans loaded"
                }
                disabled={scanOptions.length === 0}
                options={scanOptions.map((opt) => ({
                  ...opt,
                  disabled: opt.value === previousScanId,
                }))}
                value={currentScanId}
                onChange={(e) => setCurrentScanId(e.target.value)}
              />
            </div>
          )}

          {hasSameSelection && (
            <Alert variant="alert" title="Select Two Different Scans">
              Previous Scan and Current Scan cannot be the same record. Please
              choose two distinct scans.
            </Alert>
          )}
        </CardContent>
      </Card>

      {/* Side-by-Side Comparison Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ScanComparisonSlot
          slotTitle="Previous Scan"
          badgeLabel="Baseline"
          badgeVariant="neutral"
          backendScan={selectedPreviousRecord}
          localSlot={previousLocal}
          zoom={zoom}
          isInverted={isInverted}
          onSelectLocalFile={(file) =>
            loadLocalIntoSlot(file, setPreviousLocal)
          }
          onClearLocalFile={() => setPreviousLocal(null)}
        />

        <ScanComparisonSlot
          slotTitle="Current Scan"
          badgeLabel="Follow-up"
          badgeVariant="info"
          backendScan={selectedCurrentRecord}
          localSlot={currentLocal}
          zoom={zoom}
          isInverted={isInverted}
          onSelectLocalFile={(file) => loadLocalIntoSlot(file, setCurrentLocal)}
          onClearLocalFile={() => setCurrentLocal(null)}
        />
      </div>

      {/* Comparison Overview, Categories & Complete 18-Pathology Table */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Comparison Overview</CardTitle>
              <CardDescription>
                Structured 18-pathology follow-up comparison using stored model
                scores.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {comparison?.comparisonStatus && (
                <Badge
                  variant={
                    comparison.comparisonStatus === "complete"
                      ? "solid-primary"
                      : comparison.comparisonStatus === "partial"
                        ? "info"
                        : "alert"
                  }
                >
                  Status: {comparison.comparisonStatus.replace(/_/g, " ")}
                </Badge>
              )}
              {comparison?.timeSpanLabel && (
                <Badge variant="info">
                  Interval: {comparison.timeSpanLabel}
                </Badge>
              )}
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          <Alert variant="alert" title="Medical Safety Disclaimer">
            {comparison?.disclaimer ?? COMPARISON_DISCLAIMER}
          </Alert>

          {isComparing ? (
            <div className="py-8 flex items-center justify-center gap-2 text-medical-blue">
              <Spinner size="md" label="Comparing scans" />
              <span className="font-sans text-sm text-charcoal">
                Comparing selected scans...
              </span>
            </div>
          ) : isCompareError ? (
            <Alert
              variant="alert"
              title="Comparison Failed"
              action={
                <Button
                  variant="danger"
                  size="sm"
                  onClick={() => refetchComparison()}
                >
                  Retry
                </Button>
              }
            >
              {compareError.message}
            </Alert>
          ) : comparison ? (
            <div className="space-y-4">
              <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 rounded-md border border-navy-grey bg-ice-blue/40 p-4 font-medical text-xs">
                <div>
                  <dt className="text-charcoal/65 uppercase">
                    Baseline ({comparison.previousScan.dateLabel ?? "Upload date"})
                  </dt>
                  <dd className="text-charcoal font-medium mt-0.5">
                    {comparison.previousScan.examinationDate ??
                      comparison.previousScan.uploadedAt}
                  </dd>
                </div>
                <div>
                  <dt className="text-charcoal/65 uppercase">
                    Follow-up ({comparison.currentScan.dateLabel ?? "Upload date"})
                  </dt>
                  <dd className="text-charcoal font-medium mt-0.5">
                    {comparison.currentScan.examinationDate ??
                      comparison.currentScan.uploadedAt}
                  </dd>
                </div>
                <div>
                  <dt className="text-charcoal/65 uppercase">Model</dt>
                  <dd className="text-charcoal font-medium mt-0.5 truncate">
                    {comparison.modelIdentifier
                      ? `${comparison.modelIdentifier}${comparison.modelVersion ? ` (${comparison.modelVersion})` : ""}`
                      : "Unavailable / mismatch"}
                  </dd>
                </div>
                <div>
                  <dt className="text-charcoal/65 uppercase">Thresholds</dt>
                  <dd className="text-charcoal font-medium mt-0.5">
                    Detect ≥ {(comparison.detectionThreshold ?? 0.5).toFixed(2)} ·
                    Change ≥ {(comparison.meaningfulChangeThreshold ?? 0.05).toFixed(2)}
                  </dd>
                </div>
              </dl>

              {comparison.statusMessage && (
                <p className="font-sans text-xs text-charcoal/75">
                  {comparison.statusMessage}
                </p>
              )}

              {comparison.comparisonSummary && (
                <div className="rounded-md border border-navy-grey bg-ice-blue/50 p-4">
                  <p className="font-medical text-xs uppercase text-medical-blue mb-1">
                    Comparison Summary
                  </p>
                  <p className="font-sans text-sm text-charcoal leading-relaxed">
                    {comparison.comparisonSummary}
                  </p>
                </div>
              )}

              {comparison.imageComparison && (
                <div className="rounded-md border border-navy-grey bg-clinical-white p-3.5">
                  <p className="font-medical text-xs uppercase text-charcoal/70 mb-1">
                    Image Comparison Status:{" "}
                    {comparison.imageComparison.performed
                      ? "Performed"
                      : "AI prediction scores only"}
                  </p>
                  <p className="font-sans text-xs text-charcoal/80 leading-relaxed">
                    {comparison.imageComparison.reason}
                  </p>
                </div>
              )}

              {comparison.historicalFindings.length > 0 && (
                <ul className="list-disc pl-5 space-y-1.5 font-sans text-xs text-charcoal/80">
                  {comparison.historicalFindings.map((finding, idx) => (
                    <li key={idx}>{finding}</li>
                  ))}
                </ul>
              )}
            </div>
          ) : (
            <EmptyState
              title="No Comparison Data Loaded Yet"
              description="Select a Baseline and a Follow-up scan to load all 18 pathology scores, categorized changes, and interval metadata."
              action={
                <Link href={ROUTES.patient.uploadXray}>
                  <Button variant="primary">Upload X-Ray Scan</Button>
                </Link>
              }
            />
          )}
        </CardContent>
      </Card>

      {comparison &&
        (comparison.comparisonStatus === "complete" ||
          comparison.comparisonStatus === "partial") && (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <FindingCategoryCard
                title="Improved Findings"
                description="Baseline-detected findings with a meaningful decrease in model score (not confirmed clinical recovery)."
                emptyText="No baseline-detected findings had a meaningful decrease in model score."
                items={comparison.improvedFindings}
                badgeVariant="solid-primary"
                deltaLabel="Score reduction"
              />

              <FindingCategoryCard
                title="Newly Detected Findings"
                description="Findings moving from below to at/above the detection threshold (does not confirm a new disease)."
                emptyText="No findings crossed above the detection threshold in the follow-up scan."
                items={comparison.newFindings}
                badgeVariant="alert"
                deltaLabel="Score increase"
              />

              <FindingCategoryCard
                title="Persistent Findings"
                description="Findings detected in both scans, showing direction of model score change."
                emptyText="No findings were detected in both scans."
                items={comparison.persistentFindings}
                badgeVariant="info"
                deltaLabel="Score change"
              />

              <FindingCategoryCard
                title="Potentially Worsened Findings"
                description="Findings detected in both scans with a meaningful increase in model score (not confirmed disease progression)."
                emptyText="No persistent findings had a meaningful increase in model score."
                items={comparison.worsenedFindings}
                badgeVariant="alert"
                deltaLabel="Score increase"
              />
            </div>

            {comparison.noLongerDetectedFindings.length > 0 && (
              <FindingCategoryCard
                title="No Longer Detected by the Model"
                description="Findings above the detection threshold in the baseline scan that fell below threshold in follow-up (not medically resolved)."
                emptyText="No findings dropped below the detection threshold."
                items={comparison.noLongerDetectedFindings}
                badgeVariant="solid-primary"
                deltaLabel="Score change"
              />
            )}
          </>
        )}

      {comparison && comparison.allPathologies.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Complete 18-Pathology Comparison</CardTitle>
            <CardDescription>
              Side-by-side stored model prediction scores for all 18
              TorchXRayVision labels. Missing or invalid scores are never
              treated as zero.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Pathology</TableHead>
                  <TableHead>Baseline Score</TableHead>
                  <TableHead>Follow-up Score</TableHead>
                  <TableHead>Difference (F − B)</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {comparison.allPathologies.map((row) => (
                  <TableRow key={row.label}>
                    <TableCell className="font-medium">{row.label}</TableCell>
                    <TableCell className="font-medical text-xs">
                      {formatScore(row.baselineScore)}
                    </TableCell>
                    <TableCell className="font-medical text-xs">
                      {formatScore(row.followupScore)}
                    </TableCell>
                    <TableCell className="font-medical text-xs">
                      {formatDiff(row.scoreDifference)}
                    </TableCell>
                    <TableCell>
                      <Badge variant={categoryBadgeVariant(row.category)}>
                        {categoryLabel(row.category)}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export default function PatientCompareScansPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading scan comparison" />
            <span className="font-sans text-sm text-charcoal">
              Loading scan comparison...
            </span>
          </CardContent>
        </Card>
      }
    >
      <CompareScansContent />
    </Suspense>
  );
}
