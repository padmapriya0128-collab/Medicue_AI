import { CommunityProgramDirectory } from "@/components/patient";

export default function PatientHealthWorkshopsPage() {
  return (
    <CommunityProgramDirectory
      programType="health_workshop"
      pageTitle="Health Workshops"
      pageDescription="Explore preventive care workshops, session schedules, and patient education registrations."
      emptyTitle="No Health Workshops Loaded Yet"
      emptyDescription="Scheduled health workshops, clinical speakers, and registration links will appear here once connected to Saniya's backend."
      backendEndpoint="GET /patient/community/workshops"
      actionLabel="Register for Workshop"
    />
  );
}
