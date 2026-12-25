import { apiFetch } from "@/lib/api/client";

/**
 * Doctor session helpers backed by HTTP-only cookie sessions.
 * Session state is verified via GET /doctor/auth/me (TanStack Query).
 * Cookies are HTTP-only and cannot be read directly from JavaScript.
 */

export interface DoctorSession {
  email: string;
  role: "doctor";
}

/**
 * Log out the doctor by calling the backend logout endpoint,
 * which clears the HTTP-only session cookie.
 */
export async function logoutDoctor(): Promise<void> {
  try {
    await apiFetch("/doctor/auth/logout", { method: "POST" });
  } catch {
    // Logout is best-effort; cookie is cleared client-side regardless
  }
}

/**
 * Clear any client-side session markers (none stored; cookies are HTTP-only).
 * Kept for compatibility with shell components.
 */
export function clearDoctorSession(): void {
  // No client-side session storage; cookie is HTTP-only
}
