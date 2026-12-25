"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import React, { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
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
  Select,
  Spinner,
  Textarea,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  usePatientCommunityPrograms,
  useRegisterCommunityProgram,
} from "@/lib/queries/usePatientHealthcare";
import {
  communityRegistrationSchema,
  type CommunityRegistrationValues,
} from "@/lib/schemas/healthcareCommunity";
import type { CommunityProgram, CommunityProgramType } from "@/types";

interface CommunityProgramDirectoryProps {
  programType: CommunityProgramType;
  pageTitle: string;
  pageDescription: string;
  emptyTitle: string;
  emptyDescription: string;
  actionLabel: string;
}

const COMMUNITY_TABS: {
  type: CommunityProgramType;
  label: string;
  href: string;
}[] = [
  {
    type: "medical_camp",
    label: "Medical Camps",
    href: ROUTES.patient.medicalCamps,
  },
  {
    type: "health_workshop",
    label: "Health Workshops",
    href: ROUTES.patient.healthWorkshops,
  },
  {
    type: "healthcare_event",
    label: "Healthcare Events",
    href: ROUTES.patient.healthcareEvents,
  },
];

function trustBadgeMeta(
  trustLevel?: string | null,
  trustLabel?: string | null,
): { label: string; variant: "solid-primary" | "info" | "neutral" | "alert" } {
  switch (trustLevel) {
    case "official_government":
      return {
        label: trustLabel || "Listed by official government source",
        variant: "solid-primary",
      };
    case "hospital":
      return {
        label: trustLabel || "Published by hospital",
        variant: "info",
      };
    case "university":
      return {
        label: trustLabel || "Published by university",
        variant: "info",
      };
    case "ngo":
      return {
        label: trustLabel || "Published by NGO",
        variant: "info",
      };
    case "institution":
      return {
        label: trustLabel || "Published by medical institution",
        variant: "info",
      };
    default:
      return {
        label: trustLabel || "Source information needs verification",
        variant: "alert",
      };
  }
}

function safeHref(url?: string | null): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

const STATE_OPTIONS = [
  { value: "Tamil Nadu", label: "Tamil Nadu" },
  { value: "Karnataka", label: "Karnataka" },
  { value: "Kerala", label: "Kerala" },
  { value: "Telangana", label: "Telangana" },
  { value: "Andhra Pradesh", label: "Andhra Pradesh" },
  { value: "Maharashtra", label: "Maharashtra" },
  { value: "Delhi", label: "Delhi" },
  { value: "Rajasthan", label: "Rajasthan" },
  { value: "West Bengal", label: "West Bengal" },
  { value: "Gujarat", label: "Gujarat" },
  { value: "Uttar Pradesh", label: "Uttar Pradesh" },
  { value: "Odisha", label: "Odisha" },
];

const MODE_OPTIONS = [
  { value: "online", label: "Online" },
  { value: "offline", label: "Offline / In-Person" },
  { value: "hybrid", label: "Hybrid" },
];

const COST_OPTIONS = [
  { value: "free", label: "Free Events" },
  { value: "unspecified", label: "Fee Not Specified" },
  { value: "paid", label: "Paid" },
];

/**
 * Shared directory component for Medical Camps, Health Workshops, and Healthcare Events.
 */
export function CommunityProgramDirectory({
  programType,
  pageTitle,
  pageDescription,
  emptyTitle,
  emptyDescription,
  actionLabel,
}: CommunityProgramDirectoryProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [locationQuery, setLocationQuery] = useState("");
  const [modeFilter, setModeFilter] = useState("");
  const [costFilter, setCostFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [includeExpired, setIncludeExpired] = useState(false);
  const [detailProgram, setDetailProgram] = useState<CommunityProgram | null>(
    null,
  );
  const [activeProgram, setActiveProgram] = useState<CommunityProgram | null>(
    null,
  );

  const {
    data: programs = [],
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = usePatientCommunityPrograms(programType, {
    q: searchQuery || undefined,
    state: stateFilter || undefined,
    city: locationQuery || undefined,
    mode: modeFilter || undefined,
    cost: costFilter || undefined,
    dateFrom: dateFrom || undefined,
    dateTo: dateTo || undefined,
    includeExpired,
  });

  const registerMutation = useRegisterCommunityProgram();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<CommunityRegistrationValues>({
    resolver: zodResolver(communityRegistrationSchema),
    defaultValues: {
      programId: "",
      attendeeName: "",
      attendeePhone: "",
      attendeeEmail: "",
      notes: "",
    },
  });

  const filteredPrograms = programs;

  const hasActiveFilters = Boolean(
    searchQuery.trim() ||
      stateFilter ||
      locationQuery.trim() ||
      modeFilter ||
      costFilter ||
      dateFrom ||
      dateTo ||
      includeExpired,
  );

  // Check if historical records exist when default upcoming list is empty
  const { data: archiveCheckPrograms } = usePatientCommunityPrograms(
    programType,
    { includeExpired: true },
  );
  const hasHistoricalEvents =
    !includeExpired &&
    Array.isArray(archiveCheckPrograms) &&
    archiveCheckPrograms.length > 0;

  const resetFilters = () => {
    setSearchQuery("");
    setStateFilter("");
    setLocationQuery("");
    setModeFilter("");
    setCostFilter("");
    setDateFrom("");
    setDateTo("");
    setIncludeExpired(false);
  };

  const latestUpdated = useMemo(() => {
    const timestamps = programs
      .map((p) => p.lastVerifiedAt)
      .filter((v): v is string => Boolean(v))
      .sort();
    return timestamps.length > 0 ? timestamps[timestamps.length - 1] : null;
  }, [programs]);

  const openRegistrationModal = (program: CommunityProgram) => {
    registerMutation.reset();
    reset({
      programId: program.id,
      attendeeName: "",
      attendeePhone: "",
      attendeeEmail: "",
      notes: "",
    });
    setActiveProgram(program);
  };

  const onSubmitRegistration = (values: CommunityRegistrationValues) => {
    registerMutation.reset();
    registerMutation.mutate(values);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="info">Community</Badge>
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

      {/* Category Navigation Tabs */}
      <div className="flex flex-wrap items-center gap-2">
        {COMMUNITY_TABS.map((tab) => {
          const isCurrent = tab.type === programType;
          return (
            <Link key={tab.type} href={tab.href}>
              <Button variant={isCurrent ? "primary" : "outline"} size="sm">
                {tab.label}
              </Button>
            </Link>
          );
        })}
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          {pageTitle}
        </h1>
        <p className="font-sans text-sm text-charcoal/80">{pageDescription}</p>
        <p className="font-medical text-[11px] text-charcoal/65">
          Priority order: Coimbatore → Tamil Nadu → Other Indian states → Online
          events.
          {latestUpdated
            ? ` · Last updated: ${latestUpdated.slice(0, 10)}`
            : ""}
        </p>
      </div>

      <Alert variant="info">
        Discovered events are published by external healthcare organisations,
        research institutions, and government bodies. MediCue AI does not
        organise, endorse, or guarantee these events. Always verify details and
        register on the official organiser page.
      </Alert>

      {/* Filter Card */}
      <Card>
        <CardContent className="p-4 sm:p-6 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <Input
              label="Search by Title or Organizer"
              type="search"
              placeholder={`Search ${pageTitle.toLowerCase()}...`}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <Select
              label="State (All India)"
              placeholder="All India"
              options={STATE_OPTIONS}
              value={stateFilter}
              onChange={(e) => setStateFilter(e.target.value)}
            />
            <Input
              label="City / Location"
              type="text"
              placeholder="e.g. Coimbatore, Chennai..."
              value={locationQuery}
              onChange={(e) => setLocationQuery(e.target.value)}
            />
            <Select
              label="Mode"
              placeholder="All Modes"
              options={MODE_OPTIONS}
              value={modeFilter}
              onChange={(e) => setModeFilter(e.target.value)}
            />
            <Select
              label="Cost"
              placeholder="All Costs"
              options={COST_OPTIONS}
              value={costFilter}
              onChange={(e) => setCostFilter(e.target.value)}
            />
            <Input
              label="From Date"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
            />
            <Input
              label="To Date"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
            />
            <div className="flex items-end pb-2">
              <label className="inline-flex items-center gap-2 text-xs font-sans text-charcoal cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeExpired}
                  onChange={(e) => setIncludeExpired(e.target.checked)}
                  className="h-4 w-4 rounded border-navy-grey text-medical-blue focus:ring-medical-blue"
                />
                <span>Include past / archived events</span>
              </label>
            </div>
          </div>

          {hasActiveFilters && (
            <div className="flex justify-end">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={resetFilters}
              >
                Reset Filters
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Listings */}
      {isLoading ? (
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label={`Loading ${pageTitle}`} />
            <span className="font-sans text-sm text-charcoal">
              Loading {pageTitle.toLowerCase()}...
            </span>
          </CardContent>
        </Card>
      ) : isError ? (
        <Alert
          variant="alert"
          title={`Unable to Load ${pageTitle}`}
          action={
            <Button variant="danger" size="sm" onClick={() => refetch()}>
              Retry
            </Button>
          }
        >
          {error.message}
        </Alert>
      ) : filteredPrograms.length === 0 ? (
        <EmptyState
          title={
            hasActiveFilters
              ? `No Matching ${pageTitle}`
              : hasHistoricalEvents
                ? `No Upcoming ${pageTitle} Found`
                : emptyTitle || `No ${pageTitle} Collected Yet`
          }
          description={
            hasActiveFilters
              ? "No listings matched your current filters. Clear the search filters to view available programs."
              : hasHistoricalEvents
                ? `No upcoming ${pageTitle.toLowerCase()} are currently scheduled from enabled verified sources, but historical records are available.`
                : `${emptyDescription} No verified ${pageTitle.toLowerCase()} have been collected from enabled public sources yet.`
          }
          action={
            hasActiveFilters ? (
              <Button variant="outline" onClick={resetFilters}>
                Reset Filters
              </Button>
            ) : hasHistoricalEvents ? (
              <Button
                variant="primary"
                onClick={() => setIncludeExpired(true)}
              >
                Show Past &amp; Completed Events
              </Button>
            ) : (
              <Link href={ROUTES.patient.dashboard}>
                <Button variant="primary">Return to Patient Dashboard</Button>
              </Link>
            )
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {filteredPrograms.map((program) => {
            const trust = trustBadgeMeta(program.trustLevel, program.trustLabel);
            const regHref = safeHref(program.registrationUrl);
            const sourceHref = safeHref(
              program.sourceUrl || program.officialEventUrl,
            );
            const costLabel =
              program.costStatus === "free"
                ? "FREE"
                : program.costLabel || "Fee not specified";
            return (
              <Card key={program.id} className="flex flex-col justify-between">
                <CardHeader>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1">
                      <CardTitle>{program.title}</CardTitle>
                      <CardDescription>{program.organizer}</CardDescription>
                    </div>
                    <Badge variant={trust.variant}>{trust.label}</Badge>
                  </div>
                  <div className="flex flex-wrap gap-1.5 pt-2">
                    <Badge variant="neutral">
                      {(program.deliveryMode || "offline").replace("_", " ")}
                    </Badge>
                    <Badge
                      variant={
                        program.costStatus === "free"
                          ? "solid-primary"
                          : "neutral"
                      }
                    >
                      {costLabel}
                    </Badge>
                    {program.seatsInfo && (
                      <Badge variant="info">{program.seatsInfo}</Badge>
                    )}
                  </div>
                </CardHeader>

                <CardContent className="space-y-4">
                  <p className="font-sans text-sm text-charcoal/85 leading-relaxed line-clamp-3">
                    {program.description}
                  </p>

                  <dl className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 rounded-md border border-navy-grey bg-ice-blue/50 p-3.5 font-medical text-xs">
                    <div>
                      <dt className="text-charcoal/65 uppercase">Date</dt>
                      <dd className="text-charcoal font-medium mt-0.5">
                        {program.dateLabel}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-charcoal/65 uppercase">Schedule</dt>
                      <dd className="text-charcoal font-medium mt-0.5">
                        {program.scheduleLabel}
                      </dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-charcoal/65 uppercase">Location</dt>
                      <dd className="text-charcoal font-medium mt-0.5">
                        {program.location}
                      </dd>
                    </div>
                  </dl>

                  {program.topics && program.topics.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {program.topics.map((topic) => (
                        <Badge key={topic} variant="neutral">
                          {topic}
                        </Badge>
                      ))}
                    </div>
                  )}

                  <div className="pt-2 border-t border-navy-grey flex flex-wrap items-center justify-end gap-2">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setDetailProgram(program)}
                    >
                      View Details
                    </Button>
                    {sourceHref && (
                      <a
                        href={sourceHref}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <Button variant="outline" size="sm">
                          Original Source
                        </Button>
                      </a>
                    )}
                    {regHref ? (
                      <a
                        href={regHref}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <Button variant="primary" size="sm">
                          {actionLabel}
                        </Button>
                      </a>
                    ) : !program.isDiscovered ? (
                      <Button
                        type="button"
                        variant="primary"
                        size="sm"
                        onClick={() => openRegistrationModal(program)}
                      >
                        {actionLabel}
                      </Button>
                    ) : null}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* Event Details Modal */}
      <Modal
        isOpen={Boolean(detailProgram)}
        onClose={() => setDetailProgram(null)}
        title={detailProgram?.title ?? ""}
        description={
          detailProgram
            ? `${detailProgram.organizer} · ${detailProgram.dateLabel}`
            : undefined
        }
        footer={
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => setDetailProgram(null)}
          >
            Close
          </Button>
        }
      >
        {detailProgram && (
          <div className="space-y-3 text-sm">
            <p className="text-charcoal leading-relaxed">
              {detailProgram.description}
            </p>
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-2 rounded-md border border-navy-grey bg-ice-blue/40 p-3 font-medical text-xs">
              <div>
                <dt className="text-charcoal/65 uppercase">Location</dt>
                <dd className="text-charcoal mt-0.5">{detailProgram.location}</dd>
              </div>
              <div>
                <dt className="text-charcoal/65 uppercase">Mode</dt>
                <dd className="text-charcoal mt-0.5 capitalize">
                  {detailProgram.deliveryMode || "offline"}
                </dd>
              </div>
              <div>
                <dt className="text-charcoal/65 uppercase">Cost</dt>
                <dd className="text-charcoal mt-0.5">
                  {detailProgram.costStatus === "free"
                    ? "FREE"
                    : detailProgram.costLabel || "Fee not specified"}
                </dd>
              </div>
              <div>
                <dt className="text-charcoal/65 uppercase">Timezone</dt>
                <dd className="text-charcoal mt-0.5">
                  {detailProgram.timezoneName || "Asia/Kolkata"}
                </dd>
              </div>
            </dl>
            {detailProgram.sourceUrls && detailProgram.sourceUrls.length > 0 && (
              <div className="space-y-1">
                <p className="font-medical text-xs uppercase text-charcoal/70">
                  Source Attribution
                </p>
                <ul className="list-disc pl-5 space-y-1 text-xs">
                  {detailProgram.sourceUrls.map((url) => (
                    <li key={url}>
                      <a
                        href={url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-medical-blue underline break-all"
                      >
                        {url}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Controlled Registration Modal */}
      <Modal
        isOpen={Boolean(activeProgram)}
        onClose={() => setActiveProgram(null)}
        title={activeProgram ? `${actionLabel}: ${activeProgram.title}` : ""}
        description={
          activeProgram
            ? `${activeProgram.dateLabel} · ${activeProgram.location}`
            : undefined
        }
      >
        <form
          onSubmit={handleSubmit(onSubmitRegistration)}
          noValidate
          className="space-y-4"
        >
          <input type="hidden" {...register("programId")} />

          <Input
            label="Full Name"
            required
            disabled={registerMutation.isPending}
            error={errors.attendeeName?.message}
            {...register("attendeeName")}
          />

          <Input
            label="Phone Number"
            type="tel"
            isMedicalData
            required
            disabled={registerMutation.isPending}
            error={errors.attendeePhone?.message}
            {...register("attendeePhone")}
          />

          <Input
            label="Email Address"
            type="email"
            required
            disabled={registerMutation.isPending}
            error={errors.attendeeEmail?.message}
            {...register("attendeeEmail")}
          />

          <Textarea
            label="Notes (Optional)"
            rows={2}
            disabled={registerMutation.isPending}
            error={errors.notes?.message}
            {...register("notes")}
          />

          {registerMutation.isError && (
            <Alert variant="alert" title="Registration Not Submitted">
              {registerMutation.error.message}
            </Alert>
          )}

          {registerMutation.isSuccess && (
            <Alert variant="info" title="Registration Confirmed">
              {registerMutation.data.message}
            </Alert>
          )}

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-navy-grey">
            <Button
              type="button"
              variant="outline"
              disabled={registerMutation.isPending}
              onClick={() => setActiveProgram(null)}
            >
              Close
            </Button>
            <Button
              type="submit"
              variant="primary"
              isLoading={registerMutation.isPending}
              loadingText="Registering..."
            >
              Confirm Registration
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
