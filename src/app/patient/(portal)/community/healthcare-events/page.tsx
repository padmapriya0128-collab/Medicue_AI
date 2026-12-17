import { CommunityProgramDirectory } from "@/components/patient";

export default function PatientHealthcareEventsPage() {
  return (
    <CommunityProgramDirectory
      programType="healthcare_event"
      pageTitle="Healthcare Events"
      pageDescription="Browse community healthcare events, event schedules, and approved registration options."
      emptyTitle="No Healthcare Events Loaded Yet"
      emptyDescription="Community healthcare events, dates, and registration details will appear here once connected to Saniya's backend."
      backendEndpoint="GET /patient/community/events"
      actionLabel="Register for Event"
    />
  );
}
