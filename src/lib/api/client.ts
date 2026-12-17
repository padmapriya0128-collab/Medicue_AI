/**
 * Central API client boundary for MediCue AI using native browser fetch.
 *
 * TODO(backend): Coordinate base URL (NEXT_PUBLIC_API_BASE_URL), authentication
 * mechanism (HTTP-only cookies or Bearer token header), and JSON error shape
 * with Saniya before connecting live endpoints.
 */

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
export const isBackendConfigured = Boolean(API_BASE_URL);

export class ApiClientError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
  }
}

async function extractErrorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as {
      message?: string;
      detail?: string;
      error?: string;
    };
    if (typeof data?.message === "string" && data.message.trim()) {
      return data.message;
    }
    if (typeof data?.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
    if (typeof data?.error === "string" && data.error.trim()) {
      return data.error;
    }
  } catch {
    // Response body is not JSON; fall back to status text
  }

  return `Request failed with status ${response.status}`;
}

/**
 * Standard JSON fetch wrapper for Saniya's backend APIs.
 */
export async function apiFetch<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  if (!API_BASE_URL) {
    throw new ApiClientError(
      "Backend API base URL is not configured yet (TODO(backend)).",
      503,
    );
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "include",
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  if (!response.ok) {
    const errorMessage = await extractErrorMessage(response);
    throw new ApiClientError(errorMessage, response.status);
  }

  return (await response.json()) as T;
}

/**
 * Multipart FormData upload wrapper (omits JSON Content-Type so the browser
 * generates the multipart boundary automatically).
 */
export async function apiUpload<T>(
  path: string,
  formData: FormData,
  options?: Omit<RequestInit, "body" | "method">,
): Promise<T> {
  if (!API_BASE_URL) {
    throw new ApiClientError(
      "Backend API base URL is not configured yet (TODO(backend)).",
      503,
    );
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    credentials: "include",
    ...options,
    body: formData,
  });

  if (!response.ok) {
    const errorMessage = await extractErrorMessage(response);
    throw new ApiClientError(errorMessage, response.status);
  }

  return (await response.json()) as T;
}
