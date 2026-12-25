import { apiFetch } from "@/lib/api/client";

/**
 * Patient session helpers backed by HTTP-only cookie sessions.
 * Session state is verified via GET /patient/auth/me (TanStack Query).
 * Cookies are HTTP-only and cannot be read directly from JavaScript.
 */

export interface PatientSession {
  email: string;
  role: "patient";
}

/**
 * Log out the patient by calling the backend logout endpoint,
 * which clears the HTTP-only session cookie.
 */
export async function logoutPatient(): Promise<void> {
  try {
    await apiFetch("/patient/auth/logout", { method: "POST" });
  } catch {
    // Logout is best-effort; cookie is cleared client-side regardless
  }
}

/**
 * Clear any client-side session markers (none stored; cookies are HTTP-only).
 * Kept for compatibility with shell components.
 */
export function clearPatientSession(): void {
  // No client-side session storage; cookie is HTTP-only
}
