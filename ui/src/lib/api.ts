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
  /** The Central PC's whole answer, for refusals that carry more than a message. */
  readonly detail: unknown;

  constructor(message: string, status: number, detail: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

type Method = "GET" | "POST" | "PUT" | "DELETE";

/** A file's bytes sent as they are, rather than as JSON, with any headers they need. */
class FileBody {
  constructor(
    readonly data: Blob,
    readonly headers: Record<string, string> = {},
  ) {}
}

/** One request with the HOD's login; a refusal becomes an ApiError. */
async function request(method: Method, path: string, body?: unknown): Promise<Response> {
  const file = body instanceof FileBody;
  const headers: Record<string, string> = {
    "Content-Type": file ? "application/octet-stream" : "application/json",
  };
  if (file) Object.assign(headers, body.headers);
  const token = hodToken.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(path, {
    method,
    headers,
    body: file ? body.data : body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const data: unknown = await res.json().catch(() => null);
    const detail = (data as { detail?: unknown } | null)?.detail ?? null;
    throw new ApiError(errorMessage(data, res.status), res.status, detail);
  }
  return res;
}

async function api<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const res = await request(method, path, body);
  return (res.status === 204 ? null : await res.json().catch(() => null)) as T;
}

type ValidationError = { loc?: (string | number)[]; msg?: string };

const FIELD_HELP: Record<string, string> = {
  pin: "A PIN is exactly 4 digits. Check it and try again.",
  new_pin: "A PIN is exactly 4 digits. Check it and try again.",
  code: "A course code looks like COM 111: letters, then three digits.",
  level: "Choose ND I or ND II.",
  reason: "Give a reason: say in a few words what happened.",
};

function errorMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  const message = (detail as { message?: unknown } | null)?.message;
  if (typeof message === "string") return message;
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

export const getSetup = () => api<{ configured: boolean; role: Role | null }>("GET", "/api/setup");

export type Role = "central_pc" | "capture_device";

export const setUpMachine = (role: Role) => api<{ role: Role }>("POST", "/api/setup", { role });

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
export type Course = {
  id: number;
  department: string;
  code: string;
  title: string;
  level: Level;
  /** The Departments whose Students it is taught to. */
  taught_to: string[];
};
export type Lecturer = { id: number; name: string };
export type LeftReason = "graduated" | "withdrawn" | "expelled";
export const LEFT_REASONS: { value: LeftReason; label: string }[] = [
  { value: "graduated", label: "Graduated" },
  { value: "withdrawn", label: "Withdrew" },
  { value: "expelled", label: "Expelled" },
];
export type Student = {
  id: number;
  matric_number: string;
  name: string;
  department: string;
  level: Level;
  /** Set once they have left NKFI: their face data is gone, their attendance history kept. */
  left: { reason: LeftReason; left_at: string } | null;
};
export type SemesterCourse = Course & { lecturer: Lecturer | null; registered: number };
export type CourseRegistration = Student & { registered_at: string };

export const listSemesters = () => api<Semester[]>("GET", "/api/semesters");

export const createSemester = (semester: Omit<Semester, "id">) =>
  api<Semester>("POST", "/api/semesters", semester);

export const listCourses = () => api<Course[]>("GET", "/api/courses");

export const createCourse = (course: {
  code: string;
  title: string;
  level: Level;
  taught_to?: string[];
}) => api<Course>("POST", "/api/courses", course);

/** Teach a Course to the Students of these Departments. */
export const changeTaughtTo = (courseId: number, taughtTo: string[]) =>
  api<Course>("PUT", `/api/courses/${courseId}/taught-to`, { taught_to: taughtTo });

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

/** Promotion: these ND I Students move to ND II. Those left out stay in ND I. */
export const promoteStudents = (studentIds: number[]) =>
  api<{ promoted: number }>("POST", "/api/promotions", { student_ids: studentIds });

/** The Student has left NKFI: their face data is deleted, their attendance history kept. */
export const recordDeparture = (studentId: number, reason: LeftReason) =>
  api<Student>("PUT", `/api/students/${studentId}/departure`, { reason });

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

/** The Students a Course can register: those of the Departments it is taught to. */
export const registrableStudents = (semesterId: number, courseId: number) =>
  api<Student[]>("GET", `${semesterCoursePath(semesterId, courseId)}/students`);

// --- Timetable (#28) ---------------------------------------------------------------------

export type Day = "monday" | "tuesday" | "wednesday" | "thursday" | "friday" | "saturday";

/** When a Lecture Slot falls each week: a day and local wall-clock times, HH:MM. */
export type SlotTimes = { day: Day; starts_at: string; ends_at: string };

export type LectureSlot = SlotTimes & {
  id: number;
  course: { id: number; code: string; title: string };
  lecturer: Lecturer | null;
};

export const getTimetable = (semesterId: number) =>
  api<{ lecture_slots: LectureSlot[] }>("GET", `/api/semesters/${semesterId}/timetable`);

export const addLectureSlot = (semesterId: number, courseId: number, times: SlotTimes) =>
  api<LectureSlot>("POST", `${semesterCoursePath(semesterId, courseId)}/lecture-slots`, times);

export const moveLectureSlot = (semesterId: number, slotId: number, times: SlotTimes) =>
  api<LectureSlot>("PUT", `/api/semesters/${semesterId}/lecture-slots/${slotId}`, times);

export const removeLectureSlot = (semesterId: number, slotId: number) =>
  api<null>("DELETE", `/api/semesters/${semesterId}/lecture-slots/${slotId}`);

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

// --- Face Enrollment (#7) -----------------------------------------------------------

export type FaceEnrollment = {
  student_id: number;
  snapshots: number;
  model_versions: string[];
  enrolled_at: string;
  enrolled_by: string; // the Department whose HOD enrolled them
  confirmed_different_from: number[]; // Look-alikes the HOD confirmed are other people
};

/** An enrolled Student whose face is too like the one being enrolled. */
export type LookAlike = {
  id: number;
  name: string;
  matric_number: string;
  department: string;
  photo: string; // base64 JPEG
};

/** The look-alike Student behind a refused Face Enrollment, if that's why it was refused. */
export function lookAlikeOf(error: unknown): LookAlike | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null;
  return (error.detail as { look_alike?: LookAlike } | null)?.look_alike ?? null;
}

export const listFaceEnrollments = () => api<FaceEnrollment[]>("GET", "/api/face-enrollments");

/** Snapshots are base64 JPEGs, as the camera takes them. */
export const checkSnapshot = (snapshot: string) =>
  api<{ usable: boolean; problem: string | null }>("POST", "/api/snapshot-checks", { snapshot });

export const enrollFace = (
  studentId: number,
  enrollment: {
    id_card_checked: boolean;
    consent_given: boolean;
    snapshots: string[];
    different_from: number[];
  },
) => api<FaceEnrollment>("PUT", `/api/students/${studentId}/face-enrollment`, enrollment);

export const addFaceSnapshots = (
  studentId: number,
  body: { snapshots: string[]; different_from: number[] },
) => api<FaceEnrollment>("POST", `/api/students/${studentId}/face-snapshots`, body);

// --- Capture Devices and Capture Packs (#8) -----------------------------------------------

export type CaptureDevice = {
  id: number;
  name: string;
  lecturer: Lecturer;
  registered_at: string;
  revoked_at: string | null;
  packs_built: number;
};

/** Shown once, at registration: the Key Code and the Device Key File it opens. */
export type Registration = CaptureDevice & { code: string; key_file: string };

export const listCaptureDevices = () => api<CaptureDevice[]>("GET", "/api/capture-devices");

export const registerCaptureDevice = (lecturerId: number, name: string) =>
  api<Registration>("POST", "/api/capture-devices", { lecturer_id: lecturerId, name });

export const revokeCaptureDevice = (deviceId: number) =>
  api<null>("POST", `/api/capture-devices/${deviceId}/revoke`);

/** A new Capture Pack's file, and how many Courses and Students it holds. */
export type BuiltPack = { file: Blob; courses: number; students: number };

export async function buildCapturePack(deviceId: number): Promise<BuiltPack> {
  const res = await request("POST", `/api/capture-devices/${deviceId}/capture-packs`);
  return {
    file: await res.blob(),
    courses: Number(res.headers.get("X-Capture-Pack-Courses") ?? 0),
    students: Number(res.headers.get("X-Capture-Pack-Students") ?? 0),
  };
}

// On the Capture Device itself.

export type CapturePack = {
  version: number;
  built_at: string;
  loaded_at: string;
  courses: { code: string; title: string; semester: string; students: number }[];
  students: number;
  enrolled: number;
};

export type ThisDevice = {
  device_name: string;
  lecturer: Lecturer;
  department: string;
  capture_pack: CapturePack | null;
};

/** This laptop, or null until its Device Key is installed. */
export const getThisDevice = () => api<ThisDevice | null>("GET", "/api/device");

export const installDeviceKey = (keyFile: string, code: string) =>
  api<{ device_name: string }>("POST", "/api/device-key", { key_file: keyFile, code });

export const loadCapturePack = (pack: Blob) =>
  api<CapturePack>("PUT", "/api/capture-pack", new FileBody(pack));

// --- Class Sessions (#9), on the Capture Device ---------------------------------------------

export type OfferedCourse = {
  semester: { id: number; name: string };
  course: { id: number; code: string; title: string };
  students: number;
  lecture_slots: SlotTimes[];
  /** One of its Lecture Slots is under way, or starts within 15 minutes. */
  timetabled_now: boolean;
};

export type MarkedStudent = { id: number; matric_number: string; name: string };

export type AttendanceMark = {
  student: MarkedStudent;
  /** null until the Student is marked; closing marks the rest Absent. */
  status: "present" | "absent" | null;
  marked_at: string | null;
  /**
   * How a Present mark was made: a confident match, an uncertain one the Lecturer confirmed,
   * or a Manual Mark. Null until marked, and for Absent.
   */
  method: "matched" | "confirmed" | "manual" | null;
  /** The Lecturer's reason, for a Manual Mark. */
  reason: string | null;
};

export type ClassSession = {
  id: number;
  semester: { id: number; name: string };
  course: { id: number; code: string; title: string };
  lecturer: Lecturer;
  opened_at: string;
  closed_at: string | null;
  /** Opened outside every Lecture Slot of its Course: a make-up or extra lecture. */
  outside_timetable: boolean;
  /** An uncertain match waiting for the Lecturer, closest first; empty when none is. */
  uncertain_match: Candidate[];
  present: number;
  expected: number;
  marks: AttendanceMark[];
};

export type ScanResult =
  | "no_face"
  | "several_faces"
  | "checking_liveness"
  | "liveness_failed"
  | "not_recognised"
  | "needs_confirmation"
  | "marked"
  | "already_marked";

/** Where the Liveness Check stands: face the camera, turn the head, face it again. */
export type LivenessStep = "face_camera" | "turn_head" | "face_back";
export type LivenessFailure = "timed_out" | "face_changed";

export type Scan = {
  result: ScanResult;
  student: MarkedStudent | null;
  present: number;
  expected: number;
  /** Set while the Liveness Check is under way, or has just failed and starts again. */
  liveness: { step: LivenessStep; failure: LivenessFailure | null } | null;
  /** For needs_confirmation: who the face might be, closest first. */
  candidates: Candidate[];
};

/** A Student an uncertain match might be, with the path of their Enrollment Photo. */
export type Candidate = MarkedStudent & { photo: string };

/** The Courses this laptop's Lecturer can open a Class Session for today. */
export const offeredCourses = () => api<OfferedCourse[]>("GET", "/api/device/courses");

export const openClassSession = (semesterId: number, courseId: number, pin: string) =>
  api<ClassSession>("POST", "/api/class-sessions", {
    semester_id: semesterId,
    course_id: courseId,
    pin,
  });

/** The Class Session left open on this laptop, say before a restart, or null. */
export const getOpenClassSession = () =>
  api<ClassSession | null>("GET", "/api/class-sessions/open");

export const getClassSession = (sessionId: number) =>
  api<ClassSession>("GET", `/api/class-sessions/${sessionId}`);

/** One camera frame, as a JPEG, for the laptop to look for an expected Student in. */
export const scanFrame = (sessionId: number, frame: Blob) =>
  api<Scan>("POST", `/api/class-sessions/${sessionId}/frames`, new FileBody(frame));

/** The Lecturer says which of the Students shown an uncertain match is. */
export const confirmMatch = (sessionId: number, studentId: number) =>
  api<Scan>("POST", `/api/class-sessions/${sessionId}/confirmation`, { student_id: studentId });

/** The Lecturer says an uncertain match is none of the Students shown. */
export const rejectMatch = (sessionId: number) =>
  api<null>("DELETE", `/api/class-sessions/${sessionId}/confirmation`);

export const setManualMark = (sessionId: number, studentId: number, reason: string, pin: string) =>
  api<ClassSession>("POST", `/api/class-sessions/${sessionId}/manual-marks`, {
    student_id: studentId,
    reason,
    pin,
  });

export const closeClassSession = (sessionId: number) =>
  api<ClassSession>("POST", `/api/class-sessions/${sessionId}/close`);

// --- Session Files (#12) -------------------------------------------------------------------

/** A Class Session closed on this laptop, in brief, ready to save as a Session File. */
export type ClosedClassSession = {
  id: number;
  course: { code: string; title: string };
  opened_at: string;
  closed_at: string;
  present: number;
  expected: number;
};

/** On the Capture Device: its closed Class Sessions, newest first. */
export const closedClassSessions = () =>
  api<ClosedClassSession[]>("GET", "/api/class-sessions/closed");

/** On the Capture Device: a closed Class Session's signed Session File, and its file name. */
export async function getSessionFile(sessionId: number): Promise<{ name: string; file: Blob }> {
  const res = await request("GET", `/api/class-sessions/${sessionId}/session-file`);
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "class-session.nkfisession";
  return { name, file: await res.blob() };
}

/**
 * Suspicious timing, flagged at import rather than refused: the laptop's clock went back
 * (say after a power cut), or the Class Session is dated after it was imported.
 */
export type TimingFlag = "clock_went_back" | "dated_after_import";

/** Why a Class Session was cancelled as opened by mistake, and when. */
export type Void = { reason: string; voided_at: string };

/**
 * The Paper Class Session, typed in alone, of the same lecture as an imported Class Session:
 * same Course and Semester, at overlapping times, neither void. The lecture counts twice
 * until the HOD voids one of them.
 */
export type PaperDuplicate = { id: number; opened_at: string; closed_at: string };

/**
 * A Class Session in the Central PC's master record: imported from a Session File, or typed
 * in from a paper sheet. A Paper Class Session typed in alone has no Capture Device.
 */
export type ImportedClassSession = {
  id: number;
  semester: { id: number; name: string };
  course: { id: number; code: string; title: string };
  lecturer: Lecturer;
  capture_device: { id: number; name: string } | null;
  opened_at: string;
  closed_at: string;
  outside_timetable: boolean;
  imported_at: string;
  present: number;
  expected: number;
  marks: (Omit<AttendanceMark, "status" | "marked_at"> & {
    status: "present" | "absent";
    marked_at: string;
    /** Typed in from a paper sheet: a Manual Mark the Lecturer didn't make on the laptop. */
    on_paper: boolean;
  })[];
  clock_readings: { reading: "opened" | "marked" | "closed" | "saved"; at: string }[];
  timing_flags: TimingFlag[];
  paper: boolean;
  paper_reason: string | null;
  void: Void | null;
  paper_duplicate_of: PaperDuplicate | null;
};

export type ImportResult = { class_session: ImportedClassSession; already_imported: boolean };

export const importSessionFile = (file: Blob) =>
  api<ImportResult>("POST", "/api/session-files", new FileBody(file));

/**
 * A Capture Device not revoked: when a Session File from it was last imported (null if
 * never), and its closed Class Sessions not imported yet, as its Session Files tell.
 */
export type Handover = {
  capture_device: { id: number; name: string };
  lecturer: Lecturer;
  last_imported_at: string | null;
  class_sessions: {
    course: { code: string; title: string };
    opened_at: string;
    closed_at: string;
  }[];
};

export const listHandovers = () => api<Handover[]>("GET", "/api/session-files/handovers");

// --- Attendance Rate and Exam Eligibility (#13) ----------------------------------------

/** A Present mark a Lecturer set by hand, in the Class Session opened at `opened_at`. */
export type ManualMarkNote = { opened_at: string; reason: string | null; paper: boolean };

/** An HOD's change to one of the Student's marks, in the Class Session opened at `opened_at`. */
export type CorrectionNote = {
  opened_at: string;
  status_before: MarkStatus;
  status: MarkStatus;
  reason: string;
  corrected_at: string;
  /** Its Class Session was voided since: kept on record, counted for no one. */
  void: boolean;
};

/**
 * One registered Student's attendance in a Course: the Class Sessions held on or after the
 * date of their Course Registration, and how many they were Present at. The rate and Exam
 * Eligibility are null until a Class Session counts.
 */
export type StudentAttendance = {
  student: { id: number; matric_number: string; name: string; department: string };
  registered_at: string;
  class_sessions: number;
  present: number;
  attendance_rate: number | null;
  exam_eligible: boolean | null;
  manual_marks: ManualMarkNote[];
  corrections: CorrectionNote[];
};

export type CourseAttendance = {
  course: { id: number; code: string; title: string };
  class_sessions: number;
  flagged_class_sessions: { id: number; opened_at: string; timing_flags: TimingFlag[] }[];
  /** Counted in no one's Attendance Rate. */
  void_class_sessions: ({ id: number; opened_at: string } & Void)[];
  paper_class_sessions: { id: number; opened_at: string; reason: string }[];
  /** Imported Class Sessions whose lecture was also typed in alone: each counts twice. */
  paper_duplicates: {
    id: number;
    opened_at: string;
    paper_class_session: { id: number; opened_at: string };
  }[];
  students: StudentAttendance[];
};

/** Another Department's Course, showing only the HOD's own Students on it (ADR-0004). */
export type TaughtByOthers = CourseAttendance & {
  department: DepartmentRef;
  semester: { id: number; name: string };
};

export type AttendanceSummary = {
  semester: { id: number; name: string };
  courses: CourseAttendance[];
  taught_by_others: TaughtByOthers[];
};

export const getAttendanceSummary = (semesterId: number) =>
  api<AttendanceSummary>("GET", `/api/semesters/${semesterId}/attendance-summary`);

// --- Corrections, Void and Paper Class Sessions (#14) ------------------------------------

export type MarkStatus = "present" | "absent";

/** An HOD's change to one Attendance Mark. Kept for good: none is ever changed or removed. */
export type Correction = {
  id: number;
  student: MarkedStudent;
  status_before: MarkStatus;
  status: MarkStatus;
  reason: string;
  corrected_at: string;
};

export type HeldClassSession = ImportedClassSession & { corrections: Correction[] };

/** One line of a Semester's Class Sessions in the master record. */
export type HeldClassSessionLine = {
  id: number;
  course: { id: number; code: string; title: string };
  opened_at: string;
  outside_timetable: boolean;
  present: number;
  expected: number;
  timing_flags: TimingFlag[];
  paper: boolean;
  void: Void | null;
  paper_duplicate_of: PaperDuplicate | null;
  corrections: number;
};

const heldPath = (sessionId: number) => `/api/held-class-sessions/${sessionId}`;

export const listHeldClassSessions = (semesterId: number) =>
  api<HeldClassSessionLine[]>("GET", `/api/semesters/${semesterId}/held-class-sessions`);

/** A past Lecture Slot with no Class Session imported for it. */
export type MissedLecture = {
  lecturer: Lecturer | null;
  course: { id: number; code: string; title: string };
  starts_at: string;
  ends_at: string;
};

export const listMissedLectures = (semesterId: number) =>
  api<MissedLecture[]>("GET", `/api/semesters/${semesterId}/missed-lectures`);

export const getHeldClassSession = (sessionId: number) =>
  api<HeldClassSession>("GET", heldPath(sessionId));

export const correctMark = (
  sessionId: number,
  studentId: number,
  status: MarkStatus,
  reason: string,
) =>
  api<Correction>("POST", `${heldPath(sessionId)}/corrections`, {
    student_id: studentId,
    status,
    reason,
  });

export const voidClassSession = (sessionId: number, reason: string) =>
  api<HeldClassSession>("POST", `${heldPath(sessionId)}/void`, { reason });

/** Type in the paper sheet of a Class Session whose laptop failed part-way. */
export const finishOnPaper = (sessionId: number, presentStudentIds: number[], reason: string) =>
  api<HeldClassSession>("POST", `${heldPath(sessionId)}/paper`, {
    present_student_ids: presentStudentIds,
    reason,
  });

export type PaperSheet = {
  course_id: number;
  /** ISO-8601 instants. */
  opened_at: string;
  closed_at: string;
  present_student_ids: number[];
  reason: string;
};

/** A Paper Class Session typed in alone, when the laptop's marks are lost. */
export const enterPaperClassSession = (semesterId: number, sheet: PaperSheet) =>
  api<HeldClassSession>("POST", `/api/semesters/${semesterId}/paper-class-sessions`, sheet);

// --- Attendance Sheets and Verification Codes (#15) -----------------------------------------

export type SheetFormat = "xlsx" | "pdf";

/** An exported Attendance Sheet: its file, the name to save it under, and its Verification Code. */
export type DownloadedSheet = { name: string; file: Blob; code: string };

async function downloadSheet(path: string, format: SheetFormat): Promise<DownloadedSheet> {
  const res = await request("GET", `${path}/sheet.${format}`);
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const encoded = /filename\*=UTF-8''([^;]+)/.exec(disposition)?.[1];
  const plain = /filename="([^"]+)"/.exec(disposition)?.[1];
  const name = encoded ? decodeURIComponent(encoded) : (plain ?? `attendance.${format}`);
  return { name, file: await res.blob(), code: res.headers.get("X-Verification-Code") ?? "" };
}

/** A Held Class Session's Attendance Sheet, in Excel or PDF. */
export const getClassSessionSheet = (sessionId: number, format: SheetFormat) =>
  downloadSheet(heldPath(sessionId), format);

/** The Semester summary's Attendance Sheet, in Excel or PDF. */
export const getSemesterSummarySheet = (semesterId: number, format: SheetFormat) =>
  downloadSheet(`/api/semesters/${semesterId}/attendance-summary`, format);

/** What an Attendance Sheet says, as the record has it now. */
export type SheetContent = {
  title: string;
  details: [string, string][];
  tables: { heading: string; columns: string[]; rows: string[][] }[];
};

/**
 * A Verification Code checked on the Central PC: the sheet it was exported with, read from
 * the record now, and whether the record still says what that sheet said.
 */
export type CheckedSheet = {
  verification_code: string;
  kind: "class_session" | "semester_summary";
  /** The first time the sheet was exported. */
  exported_at: string;
  matches: boolean;
  sheet: SheetContent;
};

export const checkVerificationCode = (code: string) =>
  api<CheckedSheet>("GET", `/api/attendance-sheets/${encodeURIComponent(code.trim())}`);

// --- Backups (#17) ----------------------------------------------------------------------

export type BackupInterval = "daily" | "weekly" | "fortnightly" | "monthly";

export type BackupWarning =
  "not_set_up" | "drive_missing" | "never_backed_up" | "overdue" | "offsite_failed";

/** Where backups go, how they went lately, and what the HOD should be warned about. */
export type BackupStatus = {
  settings: { folder: string; interval: BackupInterval } | null;
  /** The Off-site Copy's Supabase address and bucket; its key is never sent back. */
  offsite: { url: string; bucket: string } | null;
  drive_present: boolean;
  last_backup: Backup | null;
  /** The newest attempt, when it failed after the last backup was made. */
  last_failure: { attempted_at: string; problem: "drive_missing" | "write_failed" } | null;
  /** The local date the next backup falls due; null until backups are set up. */
  next_due_on: string | null;
  warnings: BackupWarning[];
};

/** A backup on the Backup Drive, and its Off-site Copy: null if none is set up or tried yet. */
export type Backup = {
  made_at: string;
  file_name: string;
  offsite: "copied" | "failed" | null;
};

export const getBackupStatus = () => api<BackupStatus>("GET", "/api/backup");

export const setBackupSettings = (folder: string, interval: BackupInterval) =>
  api<null>("PUT", "/api/backup/settings", { folder, interval });

export const backUpNow = () => api<Backup>("POST", "/api/backups");

export const getRecoveryKey = () =>
  api<{ recovery_key: string }>("GET", "/api/backup/recovery-key");

export const setOffsite = (url: string, bucket: string, key: string) =>
  api<null>("PUT", "/api/backup/offsite", { url, bucket, key });

export const removeOffsite = () => api<null>("DELETE", "/api/backup/offsite");

/** On a fresh machine: make it the Central PC a backup came from. */
export const restoreBackup = (file: Blob, recoveryKey: string) =>
  api<{ role: Role }>(
    "POST",
    "/api/restore",
    new FileBody(file, { "X-Recovery-Key": recoveryKey }),
  );
