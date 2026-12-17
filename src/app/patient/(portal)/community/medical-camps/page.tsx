import { CommunityProgramDirectory } from "@/components/patient";

export default function PatientMedicalCampsPage() {
  return (
    <CommunityProgramDirectory
      programType="medical_camp"
      pageTitle="Medical Camps"
      pageDescription="Discover live medical screening camps, check locations and dates, and complete camp registration."
      emptyTitle="No Medical Camps Loaded Yet"
      emptyDescription="Upcoming community medical camps, screening services, and registration links will appear here once connected to Saniya's backend."
      backendEndpoint="GET /patient/community/camps"
      actionLabel="Register for Camp"
    />
  );
}
