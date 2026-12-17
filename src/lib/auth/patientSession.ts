/**
 * Lightweight client session helper for Patient Side navigation before Phase 12
 * backend authentication is connected.
 *
 * TODO(backend): Replace sessionStorage marker with backend-issued auth session /
 * HTTP-only cookies coordinated with Saniya in Phase 12.
 */

const SESSION_KEY = "medicue_patient_session";

export interface PatientSession {
  email: string;
  role: "patient";
  signedInAt: string;
}

export function savePatientSession(email: string): void {
  if (typeof window === "undefined") return;
  const session: PatientSession = {
    email,
    role: "patient",
    signedInAt: new Date().toISOString(),
  };
  window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export function getPatientSession(): PatientSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<PatientSession>;
    if (parsed.role === "patient" && typeof parsed.email === "string") {
      return {
        email: parsed.email,
        role: "patient",
        signedInAt: parsed.signedInAt ?? "",
      };
    }
    return null;
  } catch {
    return null;
  }
}

export function clearPatientSession(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(SESSION_KEY);
}
