"use client";

import Link from "next/link";
import React, { useState } from "react";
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
  useBulkCreateDoctorSchedule,
  useCreateDoctorScheduleException,
  useDeleteDoctorSchedule,
  useDeleteDoctorScheduleException,
  useDoctorSchedule,
  useDoctorScheduleExceptions,
  useUpdateDoctorSchedule,
  type DoctorScheduleBulkDayResult,
  type DoctorScheduleItem,
} from "@/lib/queries/useDoctorPortal";

const DAYS = [
  { value: 0, label: "Monday" },
  { value: 1, label: "Tuesday" },
  { value: 2, label: "Wednesday" },
  { value: 3, label: "Thursday" },
  { value: 4, label: "Friday" },
  { value: 5, label: "Saturday" },
  { value: 6, label: "Sunday" },
];

const DURATION_OPTIONS = [
  { value: "15", label: "15 minutes" },
  { value: "20", label: "20 minutes" },
  { value: "30", label: "30 minutes" },
  { value: "45", label: "45 minutes" },
  { value: "60", label: "60 minutes" },
];

const EXCEPTION_TYPE_OPTIONS = [
  { value: "unavailable", label: "Unavailable" },
  { value: "leave", label: "Leave / Holiday" },
  { value: "special_availability", label: "Special Availability" },
];

function dayLabel(dayOfWeek: number): string {
  return DAYS.find((d) => d.value === dayOfWeek)?.label ?? `Day ${dayOfWeek}`;
}

export default function DoctorAvailabilityPage() {
  const {
    data: schedules = [],
    isLoading,
    isError,
    error,
    refetch,
  } = useDoctorSchedule();
  const {
    data: exceptions = [],
    isLoading: isLoadingExceptions,
  } = useDoctorScheduleExceptions();

  const bulkCreateSchedule = useBulkCreateDoctorSchedule();
  const updateSchedule = useUpdateDoctorSchedule();
  const deleteSchedule = useDeleteDoctorSchedule();
  const createException = useCreateDoctorScheduleException();
  const deleteException = useDeleteDoctorScheduleException();

  // Weekly period form state
  const [selectedDays, setSelectedDays] = useState<number[]>([0]);
  const [dayOfWeek, setDayOfWeek] = useState("0");
  const [startTime, setStartTime] = useState("09:00");
  const [endTime, setEndTime] = useState("13:00");
  const [slotDuration, setSlotDuration] = useState("30");
  const [breakStartTime, setBreakStartTime] = useState("");
  const [breakEndTime, setBreakEndTime] = useState("");
  const [allowInPerson, setAllowInPerson] = useState(true);
  const [allowTeleconsultation, setAllowTeleconsultation] = useState(true);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "info" | "alert"; message: string } | null>(null);
  const [pendingConflicts, setPendingConflicts] = useState<DoctorScheduleBulkDayResult[] | null>(null);
  const [bulkResults, setBulkResults] = useState<DoctorScheduleBulkDayResult[] | null>(null);

  const toggleSelectedDay = (day: number) => {
    setPendingConflicts(null);
    setBulkResults(null);
    setSelectedDays((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day].sort((a, b) => a - b),
    );
  };

  const schedulesByDay = React.useMemo(() => {
    const map = new Map<number, DoctorScheduleItem[]>();
    for (const d of DAYS) map.set(d.value, []);
    for (const item of schedules) {
      const list = map.get(item.dayOfWeek) ?? [];
      list.push(item);
      map.set(item.dayOfWeek, list);
    }
    return map;
  }, [schedules]);

  // Exception form state
  const [exceptionDate, setExceptionDate] = useState("");
  const [exceptionType, setExceptionType] = useState<"unavailable" | "leave" | "special_availability">("unavailable");
  const [excStartTime, setExcStartTime] = useState("09:00");
  const [excEndTime, setExcEndTime] = useState("12:00");
  const [excDuration, setExcDuration] = useState("30");
  const [excReason, setExcReason] = useState("");

  const resetForm = () => {
    setEditingId(null);
    setSelectedDays([0]);
    setDayOfWeek("0");
    setStartTime("09:00");
    setEndTime("13:00");
    setSlotDuration("30");
    setBreakStartTime("");
    setBreakEndTime("");
    setAllowInPerson(true);
    setAllowTeleconsultation(true);
    setPendingConflicts(null);
    setBulkResults(null);
  };

  const handleEditRow = (item: DoctorScheduleItem) => {
    setFeedback(null);
    setPendingConflicts(null);
    setBulkResults(null);
    setEditingId(item.id);
    setDayOfWeek(String(item.dayOfWeek));
    setSelectedDays([item.dayOfWeek]);
    setStartTime(item.startTime);
    setEndTime(item.endTime);
    setSlotDuration(String(item.slotDurationMinutes));
    setBreakStartTime(item.breakStartTime ?? "");
    setBreakEndTime(item.breakEndTime ?? "");
    setAllowInPerson(item.allowInPerson);
    setAllowTeleconsultation(item.allowTeleconsultation);
  };

  const submitBulkSchedule = (conflictMode: "error" | "add" | "replace") => {
    setFeedback(null);
    setBulkResults(null);
    bulkCreateSchedule.mutate(
      {
        daysOfWeek: selectedDays,
        startTime,
        endTime,
        slotDurationMinutes: Number(slotDuration),
        breakStartTime: breakStartTime || null,
        breakEndTime: breakEndTime || null,
        allowInPerson,
        allowTeleconsultation,
        isActive: true,
        conflictMode,
      },
      {
        onSuccess: (res) => {
          if (conflictMode === "error" && res.hasConflicts) {
            setPendingConflicts(res.results.filter((r) => r.status === "conflict"));
            return;
          }
          setPendingConflicts(null);
          setBulkResults(res.results);
          const summaryParts: string[] = [];
          if (res.createdCount > 0) summaryParts.push(`${res.createdCount} created`);
          if (res.replacedCount > 0) summaryParts.push(`${res.replacedCount} replaced`);
          if (res.conflictCount > 0) summaryParts.push(`${res.conflictCount} skipped due to overlap`);
          setFeedback({
            type: res.conflictCount > 0 ? "alert" : "info",
            message: `Bulk schedule processed: ${summaryParts.join(", ") || "no changes"}.`,
          });
        },
        onError: (err) => {
          setPendingConflicts(null);
          setFeedback({ type: "alert", message: err.message });
        },
      },
    );
  };

  const handleSavePeriod = (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    setPendingConflicts(null);
    setBulkResults(null);

    if (!editingId && selectedDays.length === 0) {
      setFeedback({ type: "alert", message: "Select at least one weekday before applying the schedule." });
      return;
    }
    if (!allowInPerson && !allowTeleconsultation) {
      setFeedback({ type: "alert", message: "Enable at least one consultation type (In-Person or Teleconsultation)." });
      return;
    }
    if (endTime <= startTime) {
      setFeedback({ type: "alert", message: "End time must be after start time." });
      return;
    }
    if ((breakStartTime && !breakEndTime) || (!breakStartTime && breakEndTime)) {
      setFeedback({ type: "alert", message: "Provide both break start and break end times, or leave both empty." });
      return;
    }
    if (breakStartTime && breakEndTime && (breakEndTime <= breakStartTime || breakStartTime < startTime || breakEndTime > endTime)) {
      setFeedback({ type: "alert", message: "Break period must fall within start and end times." });
      return;
    }

    if (editingId) {
      updateSchedule.mutate(
        {
          id: editingId,
          dayOfWeek: Number(dayOfWeek),
          startTime,
          endTime,
          slotDurationMinutes: Number(slotDuration),
          breakStartTime: breakStartTime || null,
          breakEndTime: breakEndTime || null,
          allowInPerson,
          allowTeleconsultation,
        },
        {
          onSuccess: () => {
            setFeedback({ type: "info", message: "Availability period updated successfully." });
            resetForm();
          },
          onError: (err) => setFeedback({ type: "alert", message: err.message }),
        },
      );
    } else {
      submitBulkSchedule("error");
    }
  };

  const handleToggleDay = (item: DoctorScheduleItem) => {
    setFeedback(null);
    updateSchedule.mutate(
      { id: item.id, isActive: !item.isActive },
      {
        onSuccess: () =>
          setFeedback({
            type: "info",
            message: `${dayLabel(item.dayOfWeek)} (${item.startTime}–${item.endTime}) ${item.isActive ? "disabled" : "enabled"}.`,
          }),
        onError: (err) => setFeedback({ type: "alert", message: err.message }),
      },
    );
  };

  const handleDeleteSchedule = (item: DoctorScheduleItem) => {
    setFeedback(null);
    deleteSchedule.mutate(item.id, {
      onSuccess: () => setFeedback({ type: "info", message: "Schedule period removed." }),
      onError: (err) => setFeedback({ type: "alert", message: err.message }),
    });
  };

  const handleSaveException = (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    if (!exceptionDate) {
      setFeedback({ type: "alert", message: "Please select a date for the exception." });
      return;
    }

    createException.mutate(
      {
        exceptionDate,
        exceptionType,
        startTime: exceptionType === "special_availability" ? excStartTime : null,
        endTime: exceptionType === "special_availability" ? excEndTime : null,
        slotDurationMinutes: exceptionType === "special_availability" ? Number(excDuration) : null,
        allowInPerson: true,
        allowTeleconsultation: true,
        reason: excReason.trim() || null,
      },
      {
        onSuccess: () => {
          setFeedback({ type: "info", message: "Date-specific exception saved." });
          setExceptionDate("");
          setExcReason("");
        },
        onError: (err) => setFeedback({ type: "alert", message: err.message }),
      },
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton label="Back to Dashboard" fallbackHref={ROUTES.doctor.dashboard} />
        <div className="flex items-center gap-2">
          <Badge variant="info">Asia/Kolkata (IST)</Badge>
          <Link href={ROUTES.doctor.appointments}>
            <Button variant="outline" size="sm">View Appointments</Button>
          </Link>
        </div>
      </div>

      <div className="space-y-1">
        <h1 className="font-heading text-2xl font-bold text-charcoal">
          Manage Availability
        </h1>
        <p className="font-sans text-sm text-charcoal/80">
          Configure your weekly consultation timings, breaks, appointment duration,
          consultation modes, and date-specific exceptions. Patients can only book
          real slots generated from this schedule (Asia/Kolkata time).
        </p>
      </div>

      {feedback && (
        <Alert
          variant={feedback.type}
          title={feedback.type === "info" ? "Schedule Updated" : "Unable to Update Schedule"}
        >
          {feedback.message}
        </Alert>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>{editingId ? "Edit Working Period" : "Add Weekly Availability"}</CardTitle>
            <CardDescription>
              Multiple non-overlapping periods per day are supported.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSavePeriod} className="space-y-4">
              {editingId ? (
                <Select
                  label="Day of Week"
                  required
                  options={DAYS.map((d) => ({ value: String(d.value), label: d.label }))}
                  value={dayOfWeek}
                  onChange={(e) => setDayOfWeek(e.target.value)}
                />
              ) : (
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-sans text-xs font-medium text-charcoal">
                      Working Days <span className="text-medical-red">*</span>
                    </p>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setPendingConflicts(null);
                          setBulkResults(null);
                          setSelectedDays(DAYS.map((d) => d.value));
                        }}
                        className="font-sans text-[11px] font-medium text-medical-blue hover:underline cursor-pointer"
                      >
                        Select All
                      </button>
                      <span className="text-charcoal/30 text-[11px]">|</span>
                      <button
                        type="button"
                        onClick={() => {
                          setPendingConflicts(null);
                          setBulkResults(null);
                          setSelectedDays([]);
                        }}
                        className="font-sans text-[11px] font-medium text-charcoal/70 hover:underline cursor-pointer"
                      >
                        Clear Selection
                      </button>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {DAYS.map((day) => {
                      const isSelected = selectedDays.includes(day.value);
                      return (
                        <button
                          key={day.value}
                          type="button"
                          aria-pressed={isSelected}
                          onClick={() => toggleSelectedDay(day.value)}
                          className={`h-9 px-2.5 rounded-md border text-xs font-sans font-medium transition-colors duration-150 cursor-pointer ${
                            isSelected
                              ? "bg-medical-blue text-clinical-white border-medical-blue"
                              : "bg-clinical-white text-charcoal border-navy-grey hover:bg-ice-blue hover:border-medical-blue"
                          }`}
                        >
                          {day.label}
                        </button>
                      );
                    })}
                  </div>
                  <p className="font-medical text-[11px] text-charcoal/65">
                    {selectedDays.length === 0
                      ? "No weekdays selected."
                      : `Selected: ${selectedDays.map((d) => dayLabel(d)).join(", ")}`}
                  </p>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <Input
                  label="Start Time"
                  type="time"
                  required
                  value={startTime}
                  onChange={(e) => setStartTime(e.target.value)}
                />
                <Input
                  label="End Time"
                  type="time"
                  required
                  value={endTime}
                  onChange={(e) => setEndTime(e.target.value)}
                />
              </div>

              <Select
                label="Appointment Duration"
                required
                options={DURATION_OPTIONS}
                value={slotDuration}
                onChange={(e) => setSlotDuration(e.target.value)}
              />

              <div className="grid grid-cols-2 gap-3">
                <Input
                  label="Break Start (Optional)"
                  type="time"
                  value={breakStartTime}
                  onChange={(e) => setBreakStartTime(e.target.value)}
                />
                <Input
                  label="Break End (Optional)"
                  type="time"
                  value={breakEndTime}
                  onChange={(e) => setBreakEndTime(e.target.value)}
                />
              </div>

              <div className="space-y-2 pt-1">
                <p className="font-sans text-xs font-medium text-charcoal">
                  Consultation Types Allowed
                </p>
                <div className="flex flex-wrap gap-4 text-sm font-sans text-charcoal">
                  <label className="inline-flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={allowInPerson}
                      onChange={(e) => setAllowInPerson(e.target.checked)}
                    />
                    <span>In-Person Visit</span>
                  </label>
                  <label className="inline-flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={allowTeleconsultation}
                      onChange={(e) => setAllowTeleconsultation(e.target.checked)}
                    />
                    <span>Teleconsultation</span>
                  </label>
                </div>
              </div>

              {pendingConflicts && pendingConflicts.length > 0 && (
                <Alert variant="alert" title="Existing Schedules Detected">
                  <div className="space-y-2.5">
                    <ul className="list-disc pl-4 space-y-0.5 text-xs">
                      {pendingConflicts.map((c) => (
                        <li key={c.dayOfWeek}>{c.message}</li>
                      ))}
                    </ul>
                    <p className="text-xs">
                      Choose how to proceed without silently overwriting your existing availability:
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={bulkCreateSchedule.isPending}
                        onClick={() => submitBulkSchedule("add")}
                      >
                        Add Non-Overlapping Period
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="danger"
                        disabled={bulkCreateSchedule.isPending}
                        onClick={() => submitBulkSchedule("replace")}
                      >
                        Replace Existing for Selected Days
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={bulkCreateSchedule.isPending}
                        onClick={() => setPendingConflicts(null)}
                      >
                        Cancel
                      </Button>
                    </div>
                  </div>
                </Alert>
              )}

              {bulkResults && bulkResults.length > 0 && (
                <div className="rounded-md border border-navy-grey bg-ice-blue/50 p-3 space-y-1">
                  <p className="font-medical text-[11px] font-semibold uppercase text-charcoal">
                    Per-Day Results
                  </p>
                  <ul className="space-y-1 text-xs font-sans">
                    {bulkResults.map((res) => (
                      <li
                        key={res.dayOfWeek}
                        className={
                          res.status === "conflict"
                            ? "text-medical-red"
                            : "text-charcoal"
                        }
                      >
                        {res.message}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex items-center justify-between gap-2 pt-2 border-t border-navy-grey">
                <Button type="button" variant="outline" onClick={resetForm}>
                  {editingId ? "Cancel Edit" : "Reset"}
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  isLoading={bulkCreateSchedule.isPending || updateSchedule.isPending}
                  loadingText="Saving..."
                >
                  {editingId ? "Update Schedule" : "Apply Schedule to Selected Days"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div>
                <CardTitle>Current Weekly Schedule</CardTitle>
                <CardDescription>
                  Toggle individual periods on/off or remove them anytime.
                </CardDescription>
              </div>
              <Button variant="ghost" size="sm" onClick={() => refetch()}>
                Refresh
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <div className="py-10 flex items-center justify-center gap-2 text-medical-blue">
                <Spinner size="md" label="Loading schedule" />
                <span className="font-sans text-sm text-charcoal">Loading your schedule...</span>
              </div>
            ) : isError ? (
              <Alert variant="alert" title="Unable to Load Schedule">
                {error.message}
              </Alert>
            ) : schedules.length === 0 ? (
              <EmptyState
                title="No Weekly Schedule Configured"
                description="Add your working hours on the left so patients can see real available time slots."
              />
            ) : (
              <div className="space-y-3">
                {DAYS.map((day) => {
                  const dayItems = schedulesByDay.get(day.value) ?? [];
                  return (
                    <div
                      key={day.value}
                      className="rounded-md border border-navy-grey bg-clinical-white overflow-hidden"
                    >
                      <div className="px-4 py-2 bg-ice-blue/60 border-b border-navy-grey flex items-center justify-between">
                        <span className="font-heading text-sm font-semibold text-charcoal">
                          {day.label}
                        </span>
                        <Badge variant={dayItems.some((i) => i.isActive) ? "solid-primary" : "neutral"}>
                          {dayItems.length === 0
                            ? "Unavailable"
                            : `${dayItems.length} period${dayItems.length > 1 ? "s" : ""}`}
                        </Badge>
                      </div>
                      {dayItems.length === 0 ? (
                        <p className="px-4 py-2.5 text-xs font-sans text-charcoal/65">
                          No working hours configured for {day.label}.
                        </p>
                      ) : (
                        <div className="divide-y divide-navy-grey/60">
                          {dayItems.map((item) => (
                            <div
                              key={item.id}
                              className="px-4 py-2.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
                            >
                              <div className="space-y-0.5">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="font-medical text-xs font-semibold text-charcoal">
                                    {item.startTime}–{item.endTime} IST ({item.slotDurationMinutes} min)
                                  </span>
                                  <Badge variant={item.isActive ? "info" : "neutral"}>
                                    {item.isActive ? "Active" : "Disabled"}
                                  </Badge>
                                </div>
                                <p className="font-sans text-[11px] text-charcoal/75">
                                  Break:{" "}
                                  {item.breakStartTime && item.breakEndTime
                                    ? `${item.breakStartTime}–${item.breakEndTime}`
                                    : "None"}
                                  {" · "}
                                  Modes:{" "}
                                  {[
                                    item.allowInPerson ? "In-Person" : null,
                                    item.allowTeleconsultation ? "Teleconsultation" : null,
                                  ]
                                    .filter(Boolean)
                                    .join(", ")}
                                </p>
                              </div>
                              <div className="flex flex-wrap gap-1.5">
                                <Button size="sm" variant="outline" onClick={() => handleEditRow(item)}>
                                  Edit
                                </Button>
                                <Button size="sm" variant="secondary" onClick={() => handleToggleDay(item)}>
                                  {item.isActive ? "Disable" : "Enable"}
                                </Button>
                                <Button size="sm" variant="danger" onClick={() => handleDeleteSchedule(item)}>
                                  Delete
                                </Button>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Date-specific exceptions */}
      <Card>
        <CardHeader>
          <CardTitle>Date-Specific Exceptions</CardTitle>
          <CardDescription>
            Mark specific dates as unavailable, leave/holiday, or special availability overrides.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <form onSubmit={handleSaveException} className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
            <div className="md:col-span-3">
              <Input
                label="Date"
                type="date"
                required
                value={exceptionDate}
                onChange={(e) => setExceptionDate(e.target.value)}
              />
            </div>
            <div className="md:col-span-3">
              <Select
                label="Exception Type"
                options={EXCEPTION_TYPE_OPTIONS}
                value={exceptionType}
                onChange={(e) =>
                  setExceptionType(e.target.value as "unavailable" | "leave" | "special_availability")
                }
              />
            </div>
            {exceptionType === "special_availability" ? (
              <>
                <div className="md:col-span-2">
                  <Input
                    label="Start"
                    type="time"
                    value={excStartTime}
                    onChange={(e) => setExcStartTime(e.target.value)}
                  />
                </div>
                <div className="md:col-span-2">
                  <Input
                    label="End"
                    type="time"
                    value={excEndTime}
                    onChange={(e) => setExcEndTime(e.target.value)}
                  />
                </div>
                <div className="md:col-span-2">
                  <Select
                    label="Duration"
                    options={DURATION_OPTIONS}
                    value={excDuration}
                    onChange={(e) => setExcDuration(e.target.value)}
                  />
                </div>
              </>
            ) : (
              <div className="md:col-span-4">
                <Input
                  label="Reason (Optional)"
                  placeholder="e.g. Conference, holiday, leave..."
                  value={excReason}
                  onChange={(e) => setExcReason(e.target.value)}
                />
              </div>
            )}
            <div className="md:col-span-2">
              <Button
                type="submit"
                variant="primary"
                isLoading={createException.isPending}
                loadingText="Saving..."
                className="w-full"
              >
                Add Exception
              </Button>
            </div>
          </form>

          {isLoadingExceptions ? (
            <div className="flex items-center gap-2 text-sm text-charcoal/70">
              <Spinner size="sm" label="Loading exceptions" />
              Loading exceptions...
            </div>
          ) : exceptions.length === 0 ? (
            <p className="font-sans text-sm text-charcoal/70">
              No date-specific exceptions configured.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Hours / Reason</TableHead>
                  <TableHead>Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {exceptions.map((exc) => (
                  <TableRow key={exc.id}>
                    <TableCell className="font-medical text-xs">{exc.exceptionDate}</TableCell>
                    <TableCell>
                      <Badge variant={exc.exceptionType === "special_availability" ? "info" : "alert"}>
                        {exc.exceptionType.replace("_", " ")}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs">
                      {exc.exceptionType === "special_availability" && exc.startTime && exc.endTime
                        ? `${exc.startTime}–${exc.endTime} (${exc.slotDurationMinutes ?? 30}m)`
                        : exc.reason || "—"}
                    </TableCell>
                    <TableCell>
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => deleteException.mutate(exc.id)}
                      >
                        Remove
                      </Button>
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
