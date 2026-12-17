/**
 * Lightweight client session helper for Doctor Side navigation before
 * backend authentication is connected.
 *
 * TODO(backend): Replace sessionStorage marker with backend-issued auth session /
 * HTTP-only cookies coordinated with Saniya.
 */

const DOCTOR_SESSION_KEY = "medicue_doctor_session";

export interface DoctorSession {
  email: string;
  role: "doctor";
  signedInAt: string;
}

export function saveDoctorSession(email: string): void {
  if (typeof window === "undefined") return;
  const session: DoctorSession = {
    email,
    role: "doctor",
    signedInAt: new Date().toISOString(),
  };
  window.sessionStorage.setItem(DOCTOR_SESSION_KEY, JSON.stringify(session));
}

export function getDoctorSession(): DoctorSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(DOCTOR_SESSION_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<DoctorSession>;
    if (parsed.role === "doctor" && typeof parsed.email === "string") {
      return {
        email: parsed.email,
        role: "doctor",
        signedInAt: parsed.signedInAt ?? "",
      };
    }
    return null;
  } catch {
    return null;
  }
}

export function clearDoctorSession(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(DOCTOR_SESSION_KEY);
}
