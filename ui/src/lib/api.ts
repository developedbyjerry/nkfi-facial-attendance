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

type ValidationError = { loc?: (string | number)[]; msg?: string };

const FIELD_HELP: Record<string, string> = {
  pin: "A PIN is exactly 4 digits. Check it and try again.",
  new_pin: "A PIN is exactly 4 digits. Check it and try again.",
  code: "A course code looks like COM 111: letters, then three digits.",
  level: "Choose ND I or ND II.",
};

function errorMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  // FastAPI's validation errors arrive as a list: explain the first one.
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as ValidationError;
    const field = String(first.loc?.at(-1) ?? "");
    if (field in FIELD_HELP) return FIELD_HELP[field];
    if (first.msg?.startsWith("Value error, ")) return first.msg.slice("Value error, ".length);
    return "Something in the form isn't valid. Check each box and try again.";
  }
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

// --- Directory (#6) ---------------------------------------------------------------

export type Level = "ND I" | "ND II";
export const LEVELS: Level[] = ["ND I", "ND II"];

export type Semester = { id: number; name: string; starts_on: string; ends_on: string };
export type Course = { id: number; department: string; code: string; title: string; level: Level };
export type Lecturer = { id: number; name: string };
export type Student = {
  id: number;
  matric_number: string;
  name: string;
  department: string;
  level: Level;
};
export type SemesterCourse = Course & { lecturer: Lecturer | null; registered: number };
export type CourseRegistration = Student & { registered_at: string };

export const listSemesters = () => api<Semester[]>("GET", "/api/semesters");

export const createSemester = (semester: Omit<Semester, "id">) =>
  api<Semester>("POST", "/api/semesters", semester);

export const listCourses = () => api<Course[]>("GET", "/api/courses");

export const createCourse = (course: { code: string; title: string; level: Level }) =>
  api<Course>("POST", "/api/courses", course);

export const listLecturers = () => api<Lecturer[]>("GET", "/api/lecturers");

export const createLecturer = (name: string, pin: string) =>
  api<Lecturer>("POST", "/api/lecturers", { name, pin });

export const lecturersOf = (department: string) =>
  api<Lecturer[]>("GET", `${departmentPath(department)}/lecturers`);

export const changeLecturerPin = (lecturerId: number, currentPin: string, newPin: string) =>
  api<null>("POST", `/api/lecturers/${lecturerId}/pin/change`, {
    current_pin: currentPin,
    new_pin: newPin,
  });

export const listStudents = () => api<Student[]>("GET", "/api/students");

export const createStudent = (student: { matric_number: string; name: string; level: Level }) =>
  api<Student>("POST", "/api/students", student);

const semesterCoursePath = (semesterId: number, courseId: number) =>
  `/api/semesters/${semesterId}/courses/${courseId}`;

export const semesterCourses = (semesterId: number) =>
  api<SemesterCourse[]>("GET", `/api/semesters/${semesterId}/courses`);

export const addCourseToSemester = (semesterId: number, courseId: number) =>
  api<null>("PUT", semesterCoursePath(semesterId, courseId));

export const assignLecturer = (semesterId: number, courseId: number, lecturerId: number) =>
  api<null>("PUT", `${semesterCoursePath(semesterId, courseId)}/lecturer`, {
    lecturer_id: lecturerId,
  });

export const listCourseRegistrations = (semesterId: number, courseId: number) =>
  api<CourseRegistration[]>("GET", `${semesterCoursePath(semesterId, courseId)}/registrations`);

export const prefillCourseRegistrations = (semesterId: number, courseId: number) =>
  api<{ added: number }>(
    "POST",
    `${semesterCoursePath(semesterId, courseId)}/registrations/prefill`,
  );

export const addCourseRegistration = (semesterId: number, courseId: number, studentId: number) =>
  api<null>("PUT", `${semesterCoursePath(semesterId, courseId)}/registrations/${studentId}`);

export const removeCourseRegistration = (semesterId: number, courseId: number, studentId: number) =>
  api<null>("DELETE", `${semesterCoursePath(semesterId, courseId)}/registrations/${studentId}`);
