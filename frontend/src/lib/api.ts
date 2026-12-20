export class ApiRequestError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor(status: number, error: { code?: string; message?: string; details?: Record<string, unknown> }) {
    super(error?.message || `Request failed with status ${status}`);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = error?.code || "REQUEST_FAILED";
    this.details = error?.details || {};
  }
}

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export interface FetchOptions {
  method?: string;
  body?: unknown;
  token?: string;
  persona?: string;
  signal?: AbortSignal;
}

export async function apiFetch<T>(path: string, options: FetchOptions = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.persona) headers["X-Demo-Persona"] = options.persona;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: options.method || "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new Error("Could not reach the server. Check your connection and try again.");
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const errObj = (data as { error?: { code?: string; message?: string; details?: Record<string, unknown> } } | null)?.error || {};
    throw new ApiRequestError(response.status, {
      code: errObj.code || `HTTP_${response.status}`,
      message: errObj.message || `Request failed with status ${response.status}.`,
      details: errObj.details,
    });
  }

  return data as T;
}

export function friendlyError(err: unknown): string {
  if (err instanceof ApiRequestError) return err.message;
  if (err instanceof Error) return err.message;
  return "Something went wrong. Please try again.";
}
