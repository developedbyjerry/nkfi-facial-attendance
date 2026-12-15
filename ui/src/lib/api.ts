/**
 * The only module that talks to the Central PC's HTTP API. Screens call these
 * functions; they never call fetch themselves.
 */

export type Department = { code: string; name: string; has_pin: boolean };
export type DepartmentRef = { code: string; name: string };

const TOKEN_KEY = "hodToken";

/** The HOD's login lasts for this browser tab only. */
export const hodToken = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

type Method = "GET" | "POST" | "PUT" | "DELETE";

async function api<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const token = hodToken.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data: unknown = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(errorMessage(data, res.status), res.status);
  return data as T;
}

function errorMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  // FastAPI's validation errors arrive as a list. Every form so far takes PINs.
  if (Array.isArray(detail)) return "A PIN is exactly 4 digits. Check it and try again.";
  return `The Central PC couldn't do that (error ${status}). Try again, and restart the app if it keeps happening.`;
}

/** A message fit to show the user, from anything a screen caught. */
export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

const departmentPath = (code: string) => `/api/departments/${encodeURIComponent(code)}`;

export const getSetup = () =>
  api<{ configured: boolean; role: string | null }>("GET", "/api/setup");

export const setUpCentralPc = () =>
  api<{ role: string }>("POST", "/api/setup", { role: "central_pc" });

export const listDepartments = () => api<Department[]>("GET", "/api/departments");

export const setInitialPin = (code: string, pin: string) =>
  api<null>("PUT", `${departmentPath(code)}/pin`, { pin });

export async function logIn(department: string, pin: string): Promise<void> {
  const { token } = await api<{ token: string }>("POST", "/api/logins", { department, pin });
  hodToken.set(token);
}

export const whoAmI = () => api<{ department: DepartmentRef }>("GET", "/api/me");

export const changePin = (code: string, currentPin: string, newPin: string) =>
  api<null>("POST", `${departmentPath(code)}/pin/change`, {
    current_pin: currentPin,
    new_pin: newPin,
  });

export async function logOut(): Promise<void> {
  try {
    await api<null>("DELETE", "/api/logins");
  } catch {
    // Already logged out on the Central PC: forget the token all the same.
  } finally {
    hodToken.clear();
  }
}
