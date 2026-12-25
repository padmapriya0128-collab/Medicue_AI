"use client";

import Link from "next/link";
import React, { useRef, useState } from "react";
import { Button } from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";

interface MeasurePoint {
  x: number;
  y: number;
}

export interface XrayViewerProps {
  title: string;
  imageUrl?: string | null;
  heatmapUrl?: string | null;
  showHeatmap?: boolean;
  onShowHeatmapChange?: (next: boolean) => void;
  imageQuality?: string;
  viewType?: string;
  exposure?: string;
  resolution?: string;
  alertText?: string;
  onSelectLocalFile?: (file: File) => void;
  onClearLocalFile?: () => void;
  hasLocalFile?: boolean;
  uploadRoute?: string;
}

const ZOOM_STEPS = [1, 1.25, 1.5, 2] as const;
const CONTRAST_STEPS = [1, 1.25, 1.5] as const;

/**
 * Interactive X-ray viewer matching MEDICUE AI.pdf visual design with
 * Zoom, Contrast, AI Overlay Toggle, Invert, Measure, and Compare controls.
 */
export function XrayViewer({
  title,
  imageUrl,
  heatmapUrl,
  showHeatmap: controlledShowHeatmap,
  onShowHeatmapChange,
  imageQuality,
  viewType,
  exposure,
  resolution,
  alertText,
  onSelectLocalFile,
  onClearLocalFile,
  hasLocalFile = false,
  uploadRoute,
}: XrayViewerProps) {
  const [zoomIndex, setZoomIndex] = useState(0);
  const [contrastIndex, setContrastIndex] = useState(0);
  const [isInverted, setIsInverted] = useState(false);
  const [internalShowHeatmap, setInternalShowHeatmap] = useState(false);
  const [isMeasureMode, setIsMeasureMode] = useState(false);
  const [measurePoints, setMeasurePoints] = useState<MeasurePoint[]>([]);
  // Track which URL failed to load so we clear automatically when the source changes.
  const [imageErrorUrl, setImageErrorUrl] = useState<string | null>(null);
  const [heatmapErrorUrl, setHeatmapErrorUrl] = useState<string | null>(null);

  const showHeatmap =
    controlledShowHeatmap !== undefined
      ? controlledShowHeatmap
      : internalShowHeatmap;

  const setShowHeatmap = (next: boolean) => {
    if (controlledShowHeatmap === undefined) {
      setInternalShowHeatmap(next);
    }
    onShowHeatmapChange?.(next);
  };

  const toggleHeatmap = () => setShowHeatmap(!showHeatmap);

  const stageRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const zoom = ZOOM_STEPS[zoomIndex];
  const contrast = CONTRAST_STEPS[contrastIndex];
  const hasImage = Boolean(imageUrl);
  const imageError = imageUrl != null && imageErrorUrl === imageUrl;
  const heatmapError = heatmapUrl != null && heatmapErrorUrl === heatmapUrl;
  const hasDisplayableImage = hasImage && !imageError;

  const isModified =
    zoomIndex !== 0 ||
    contrastIndex !== 0 ||
    isInverted ||
    showHeatmap ||
    measurePoints.length > 0;

  const handleStageClick = (event: React.MouseEvent<HTMLDivElement>) => {
    if (!isMeasureMode || !hasImage || !stageRef.current) return;

    const rect = stageRef.current.getBoundingClientRect();
    const x = Math.round(event.clientX - rect.left);
    const y = Math.round(event.clientY - rect.top);

    setMeasurePoints((prev) => {
      if (prev.length >= 2) return [{ x, y }];
      return [...prev, { x, y }];
    });
  };

  const measuredPx =
    measurePoints.length === 2
      ? Math.round(
          Math.hypot(
            measurePoints[1].x - measurePoints[0].x,
            measurePoints[1].y - measurePoints[0].y,
          ),
        )
      : null;

  const handleResetView = () => {
    setZoomIndex(0);
    setContrastIndex(0);
    setIsInverted(false);
    setShowHeatmap(false);
    setIsMeasureMode(false);
    setMeasurePoints([]);
  };

  return (
    <div className="rounded-lg border border-navy-grey bg-clinical-white overflow-hidden">
      {/* Header Bar */}
      <div className="px-5 py-3.5 border-b border-navy-grey flex flex-wrap items-center justify-between gap-2">
        <p className="font-medical text-xs font-medium uppercase tracking-wider text-charcoal">
          {title}
        </p>

        <div className="flex flex-wrap items-center gap-2">
          {onSelectLocalFile && (
            <>
              <input
                ref={fileInputRef}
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
                onClick={() => fileInputRef.current?.click()}
              >
                {hasLocalFile ? "Change Local Image" : "Load Local Preview"}
              </Button>
            </>
          )}

          {hasLocalFile && onClearLocalFile && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                if (fileInputRef.current) fileInputRef.current.value = "";
                handleResetView();
                onClearLocalFile();
              }}
            >
              Remove Preview
            </Button>
          )}

          {isModified && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleResetView}
            >
              Reset View
            </Button>
          )}
        </div>
      </div>

      {/* Main Viewer Canvas + Tool Rail */}
      <div className="p-4 flex flex-col sm:flex-row gap-3">
        <div className="flex-1 min-w-0 flex flex-col rounded-md border border-navy-grey bg-charcoal overflow-hidden">
          <div
            ref={stageRef}
            onClick={handleStageClick}
            className={`relative min-h-80 sm:min-h-96 overflow-auto flex items-center justify-center p-4 ${
              isMeasureMode && hasDisplayableImage ? "cursor-crosshair" : ""
            }`}
          >
            {/* Corner Framing Guides matching MEDICUE AI.pdf */}
            <span
              aria-hidden="true"
              className="pointer-events-none absolute top-3 left-3 h-5 w-5 border-t-2 border-l-2 border-ice-blue/50"
            />
            <span
              aria-hidden="true"
              className="pointer-events-none absolute top-3 right-3 h-5 w-5 border-t-2 border-r-2 border-ice-blue/50"
            />
            <span
              aria-hidden="true"
              className="pointer-events-none absolute bottom-3 left-3 h-5 w-5 border-b-2 border-l-2 border-ice-blue/50"
            />
            <span
              aria-hidden="true"
              className="pointer-events-none absolute bottom-3 right-3 h-5 w-5 border-b-2 border-r-2 border-ice-blue/50"
            />

            {hasImage && imageUrl && !imageError ? (
              <div className="relative inline-flex items-center justify-center">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={imageUrl}
                  alt={title}
                  crossOrigin="use-credentials"
                  onError={() => setImageErrorUrl(imageUrl)}
                  style={{
                    transform: `scale(${zoom})`,
                    filter: `contrast(${contrast}) invert(${isInverted ? 1 : 0})`,
                  }}
                  className="max-h-80 w-auto object-contain transition-transform duration-150 select-none"
                />

                {showHeatmap && heatmapUrl && !heatmapError && (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img
                    src={heatmapUrl}
                    alt="AI attention heatmap overlay"
                    crossOrigin="use-credentials"
                    onError={() => setHeatmapErrorUrl(heatmapUrl)}
                    style={{ transform: `scale(${zoom})` }}
                    className="absolute inset-0 h-full w-full object-contain opacity-60 pointer-events-none"
                  />
                )}
              </div>
            ) : hasImage && imageUrl ? (
              <div className="text-center max-w-sm space-y-3 py-8">
                <p className="font-heading text-base font-semibold text-clinical-white">
                  Image Could Not Be Loaded
                </p>
                <p className="font-sans text-xs text-ice-blue/80 leading-relaxed">
                  The image is unavailable or failed to load. No image is being
                  displayed. Check the scan status or try again later.
                </p>
              </div>
            ) : (
              <div className="text-center max-w-sm space-y-3 py-8">
                <p className="font-heading text-base font-semibold text-clinical-white">
                  No X-Ray Image Loaded
                </p>
                <p className="font-sans text-xs text-ice-blue/80 leading-relaxed">
                  Load a local PNG/JPG X-ray from your device to test Zoom,
                  Contrast, Invert, and Measure controls.
                </p>
                <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                  {onSelectLocalFile && (
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      Load Local X-Ray
                    </Button>
                  )}
                  <Link href={uploadRoute ?? ROUTES.patient.uploadXray}>
                    <Button type="button" variant="outline" size="sm">
                      Go to Upload Page
                    </Button>
                  </Link>
                </div>
              </div>
            )}

            {/* Measure Mode SVG Overlay */}
            {isMeasureMode && measurePoints.length > 0 && (
              <svg
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 h-full w-full"
              >
                {measurePoints.map((pt, idx) => (
                  <circle
                    key={idx}
                    cx={pt.x}
                    cy={pt.y}
                    r="5"
                    fill="#E74750"
                    stroke="#FFFFFF"
                    strokeWidth="1.5"
                  />
                ))}
                {measurePoints.length === 2 && (
                  <line
                    x1={measurePoints[0].x}
                    y1={measurePoints[0].y}
                    x2={measurePoints[1].x}
                    y2={measurePoints[1].y}
                    stroke="#E74750"
                    strokeWidth="2"
                    strokeDasharray="4 2"
                  />
                )}
              </svg>
            )}

            {/* Status pills for active viewer modes */}
            <div className="pointer-events-none absolute top-3 left-1/2 -translate-x-1/2 flex flex-wrap items-center justify-center gap-2">
              {showHeatmap && !heatmapUrl && (
                <span className="font-medical text-[11px] bg-medical-blue text-clinical-white px-2.5 py-1 rounded border border-clinical-white/25">
                  AI Overlay On · No heatmap available for this scan
                </span>
              )}
              {showHeatmap && heatmapUrl && heatmapError && (
                <span className="font-medical text-[11px] bg-medical-red text-clinical-white px-2.5 py-1 rounded border border-clinical-white/25">
                  AI Overlay On · Heatmap image failed to load
                </span>
              )}
              {isMeasureMode && (
                <span className="font-medical text-[11px] bg-charcoal/90 text-clinical-white px-2.5 py-1 rounded border border-ice-blue/40">
                  {measuredPx !== null
                    ? `Measured: ${measuredPx} px (viewport)`
                    : hasDisplayableImage
                      ? "Measure Mode: Click two points on the scan"
                      : "Measure Mode: Load an image first"}
                </span>
              )}
            </div>
          </div>

          {/* Bottom Viewer Alert Strip */}
          {alertText ? (
            <div className="bg-medical-red text-clinical-white px-4 py-2 text-center font-medical text-xs font-medium">
              {alertText}
            </div>
          ) : (
            <div className="bg-charcoal border-t border-ice-blue/15 px-4 py-2 flex flex-wrap items-center justify-between gap-2 font-medical text-[11px] text-ice-blue/85">
              <span>
                Zoom: {Math.round(zoom * 100)}% · Contrast:{" "}
                {Math.round(contrast * 100)}%
                {isInverted ? " · Inverted" : ""}
              </span>
              <button
                type="button"
                aria-pressed={showHeatmap}
                onClick={toggleHeatmap}
                className="cursor-pointer rounded px-1.5 py-0.5 transition-colors hover:bg-ice-blue/15 hover:text-clinical-white focus:outline-none focus:ring-1 focus:ring-ice-blue/50"
              >
                {showHeatmap ? "AI Overlay: On" : "AI Overlay: Off"}
              </button>
            </div>
          )}
        </div>

        {/* Viewer Tool Rail matching desktop_screen.png */}
        <div
          role="toolbar"
          aria-label="X-ray viewer tools"
          className="grid grid-cols-3 sm:grid-cols-1 gap-2 sm:w-22 shrink-0"
        >
          <button
            type="button"
            disabled={!hasDisplayableImage}
            onClick={() =>
              setZoomIndex((prev) => (prev + 1) % ZOOM_STEPS.length)
            }
            className={`px-2 py-2.5 rounded-md border text-center flex flex-col items-center justify-center gap-1 transition-colors duration-150 cursor-pointer disabled:opacity-45 disabled:pointer-events-none ${
              zoomIndex > 0
                ? "bg-medical-blue text-clinical-white border-medical-blue"
                : "bg-clinical-white text-charcoal border-navy-grey hover:bg-ice-blue hover:border-medical-blue/60"
            }`}
          >
            <span className="font-medical text-[11px] font-medium">Zoom</span>
            <span className="font-medical text-[10px] opacity-80">
              {Math.round(zoom * 100)}%
            </span>
          </button>

          <button
            type="button"
            disabled={!hasDisplayableImage}
            onClick={() =>
              setContrastIndex((prev) => (prev + 1) % CONTRAST_STEPS.length)
            }
            className={`px-2 py-2.5 rounded-md border text-center flex flex-col items-center justify-center gap-1 transition-colors duration-150 cursor-pointer disabled:opacity-45 disabled:pointer-events-none ${
              contrastIndex > 0
                ? "bg-medical-blue text-clinical-white border-medical-blue"
                : "bg-clinical-white text-charcoal border-navy-grey hover:bg-ice-blue hover:border-medical-blue/60"
            }`}
          >
            <span className="font-medical text-[11px] font-medium">
              Contrast
            </span>
            <span className="font-medical text-[10px] opacity-80">
              {Math.round(contrast * 100)}%
            </span>
          </button>

          <button
            type="button"
            aria-pressed={showHeatmap}
            onClick={toggleHeatmap}
            className={`px-2 py-2.5 rounded-md border text-center flex flex-col items-center justify-center gap-1 transition-colors duration-150 cursor-pointer ${
              showHeatmap
                ? "bg-medical-blue text-clinical-white border-medical-blue"
                : "bg-clinical-white text-charcoal border-navy-grey hover:bg-ice-blue hover:border-medical-blue/60"
            }`}
          >
            <span className="font-medical text-[11px] font-medium leading-tight">
              AI Overlay
            </span>
            <span className="font-medical text-[10px] opacity-80">
              {showHeatmap ? "On" : "Off"}
            </span>
          </button>

          <button
            type="button"
            disabled={!hasDisplayableImage}
            aria-pressed={isInverted}
            onClick={() => setIsInverted((prev) => !prev)}
            className={`px-2 py-2.5 rounded-md border text-center flex flex-col items-center justify-center gap-1 transition-colors duration-150 cursor-pointer disabled:opacity-45 disabled:pointer-events-none ${
              isInverted
                ? "bg-medical-blue text-clinical-white border-medical-blue"
                : "bg-clinical-white text-charcoal border-navy-grey hover:bg-ice-blue hover:border-medical-blue/60"
            }`}
          >
            <span className="font-medical text-[11px] font-medium">Invert</span>
            <span className="font-medical text-[10px] opacity-80">
              {isInverted ? "On" : "Off"}
            </span>
          </button>

          <button
            type="button"
            disabled={!hasDisplayableImage}
            aria-pressed={isMeasureMode}
            onClick={() => {
              setIsMeasureMode((prev) => !prev);
              setMeasurePoints([]);
            }}
            className={`px-2 py-2.5 rounded-md border text-center flex flex-col items-center justify-center gap-1 transition-colors duration-150 cursor-pointer disabled:opacity-45 disabled:pointer-events-none ${
              isMeasureMode
                ? "bg-medical-blue text-clinical-white border-medical-blue"
                : "bg-clinical-white text-charcoal border-navy-grey hover:bg-ice-blue hover:border-medical-blue/60"
            }`}
          >
            <span className="font-medical text-[11px] font-medium">
              Measure
            </span>
            <span className="font-medical text-[10px] opacity-80">
              {isMeasureMode ? "Active" : "Off"}
            </span>
          </button>

          <Link
            href={ROUTES.patient.compareScans}
            className="px-2 py-2.5 rounded-md border border-navy-grey bg-clinical-white text-charcoal text-center flex flex-col items-center justify-center gap-1 hover:bg-ice-blue hover:border-medical-blue/60 transition-colors duration-150"
          >
            <span className="font-medical text-[11px] font-medium">
              Compare
            </span>
            <span className="font-medical text-[10px] opacity-80">Scans</span>
          </Link>
        </div>
      </div>

      {/* Technical Scan Metadata Footer in Roboto matching desktop_screen.png */}
      <dl className="px-5 py-3.5 border-t border-navy-grey bg-ice-blue/40 grid grid-cols-2 sm:grid-cols-4 gap-3 font-medical text-xs">
        <div>
          <dt className="text-charcoal/65">Image Quality:</dt>
          <dd className="text-charcoal font-medium mt-0.5">
            {imageQuality ?? (hasLocalFile ? "Local Preview" : "—")}
          </dd>
        </div>
        <div>
          <dt className="text-charcoal/65">Type:</dt>
          <dd className="text-charcoal font-medium mt-0.5">
            {viewType ?? "—"}
          </dd>
        </div>
        <div>
          <dt className="text-charcoal/65">Exposure:</dt>
          <dd className="text-charcoal font-medium mt-0.5">
            {exposure ?? "—"}
          </dd>
        </div>
        <div>
          <dt className="text-charcoal/65">Resolution:</dt>
          <dd className="text-charcoal font-medium mt-0.5">
            {resolution ?? "—"}
          </dd>
        </div>
      </dl>
    </div>
  );
}
