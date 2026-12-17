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
  backendEndpoint: string;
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

/**
 * Shared directory component for Medical Camps, Health Workshops, and Healthcare Events.
 */
export function CommunityProgramDirectory({
  programType,
  pageTitle,
  pageDescription,
  emptyTitle,
  emptyDescription,
  backendEndpoint,
  actionLabel,
}: CommunityProgramDirectoryProps) {
  const {
    data: programs = [],
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = usePatientCommunityPrograms(programType);

  const registerMutation = useRegisterCommunityProgram();

  const [searchQuery, setSearchQuery] = useState("");
  const [locationQuery, setLocationQuery] = useState("");
  const [activeProgram, setActiveProgram] = useState<CommunityProgram | null>(
    null,
  );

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

  const filteredPrograms = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const loc = locationQuery.trim().toLowerCase();
    return programs.filter((program) => {
      const matchesQ =
        !q ||
        program.title.toLowerCase().includes(q) ||
        program.organizer.toLowerCase().includes(q) ||
        program.description.toLowerCase().includes(q);
      const matchesLoc =
        !loc || program.location.toLowerCase().includes(loc);
      return matchesQ && matchesLoc;
    });
  }, [programs, searchQuery, locationQuery]);

  const hasActiveFilters = Boolean(searchQuery.trim() || locationQuery.trim());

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
      </div>

      {/* Filter Card */}
      <Card>
        <CardContent className="p-4 sm:p-6 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              label="Search by Title or Organizer"
              type="search"
              placeholder={`Search ${pageTitle.toLowerCase()}...`}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <Input
              label="Location"
              type="text"
              placeholder="Filter by city, hospital, or venue..."
              value={locationQuery}
              onChange={(e) => setLocationQuery(e.target.value)}
            />
          </div>

          {hasActiveFilters && (
            <div className="flex justify-end">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setSearchQuery("");
                  setLocationQuery("");
                }}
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
          title={hasActiveFilters ? `No Matching ${pageTitle}` : emptyTitle}
          description={
            hasActiveFilters
              ? "No listings matched your current filters. Clear the search filters to view available programs."
              : emptyDescription
          }
          backendNote={`TODO(backend): Connect ${backendEndpoint} via TanStack Query in Phase 12`}
          action={
            hasActiveFilters ? (
              <Button
                variant="outline"
                onClick={() => {
                  setSearchQuery("");
                  setLocationQuery("");
                }}
              >
                Reset Filters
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
          {filteredPrograms.map((program) => (
            <Card key={program.id} className="flex flex-col justify-between">
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <CardTitle>{program.title}</CardTitle>
                    <CardDescription>{program.organizer}</CardDescription>
                  </div>
                  {program.seatsInfo && (
                    <Badge variant="info">{program.seatsInfo}</Badge>
                  )}
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                <p className="font-sans text-sm text-charcoal/85 leading-relaxed">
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

                <div className="pt-2 border-t border-navy-grey flex items-center justify-end gap-2">
                  {program.registrationUrl ? (
                    <a
                      href={program.registrationUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <Button variant="primary" size="sm">
                        {actionLabel}
                      </Button>
                    </a>
                  ) : (
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      onClick={() => openRegistrationModal(program)}
                    >
                      {actionLabel}
                    </Button>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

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
