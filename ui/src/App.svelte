<!-- Which screen this machine shows, and the moves between screens. -->
<script lang="ts">
  import { onMount } from "svelte";

  import Masthead from "./components/Masthead.svelte";
  import Notice from "./components/Notice.svelte";
  import {
    ApiError,
    errorText,
    getOpenClassSession,
    getSetup,
    hodToken,
    logOut,
    whoAmI,
    type ClassSession,
    type Course,
    type Department,
    type DepartmentRef,
    type FaceEnrollment,
    type Role,
    type Semester,
    type Student,
  } from "./lib/api";
  import { say } from "./lib/notice.svelte";
  import Attendance from "./views/Attendance.svelte";
  import AttendanceSummary from "./views/AttendanceSummary.svelte";
  import Backups from "./views/Backups.svelte";
  import CaptureDevice from "./views/CaptureDevice.svelte";
  import CaptureDevices from "./views/CaptureDevices.svelte";
  import ClassSessionView from "./views/ClassSession.svelte";
  import ClassSessions from "./views/ClassSessions.svelte";
  import ChangePin from "./views/ChangePin.svelte";
  import Departments from "./views/Departments.svelte";
  import Courses from "./views/Courses.svelte";
  import Home, { type Section } from "./views/Home.svelte";
  import LecturerPin from "./views/LecturerPin.svelte";
  import HeldClassSession from "./views/HeldClassSession.svelte";
  import Lecturers from "./views/Lecturers.svelte";
  import Registrations from "./views/Registrations.svelte";
  import SemesterCourses from "./views/SemesterCourses.svelte";
  import Semesters from "./views/Semesters.svelte";
  import Timetable from "./views/Timetable.svelte";
  import VerificationCodes from "./views/VerificationCodes.svelte";
  import FaceEnrollmentView from "./views/FaceEnrollment.svelte";
  import Students from "./views/Students.svelte";
  import PinEntry from "./views/PinEntry.svelte";
  import SessionFiles from "./views/SessionFiles.svelte";
  import Setup from "./views/Setup.svelte";

  type Screen =
    | { name: "loading" }
    | { name: "setup" }
    | { name: "capture-device" } // a Lecturer's laptop: its key, pack and Courses
    | { name: "class-session"; session: ClassSession }
    | { name: "departments" }
    | { name: "pin"; chosen: Department } // chosen, not logged in yet
    | { name: "lecturer-pin" }
    | { name: "home"; department: DepartmentRef }
    | { name: "change-pin"; department: DepartmentRef }
    | { name: Section; department: DepartmentRef }
    | { name: "semester"; department: DepartmentRef; semester: Semester }
    | { name: "registrations"; department: DepartmentRef; semester: Semester; course: Course }
    | { name: "timetable"; department: DepartmentRef; semester: Semester }
    | { name: "attendance-summary"; department: DepartmentRef; semester: Semester }
    | { name: "class-sessions"; department: DepartmentRef; semester: Semester }
    | {
        name: "held-class-session";
        department: DepartmentRef;
        semester: Semester;
        sessionId: number;
      }
    | {
        name: "face-enrollment";
        department: DepartmentRef;
        student: Student;
        enrollment: FaceEnrollment | null;
      };

  let screen = $state<Screen>({ name: "loading" });
  let role = $state<Role | null>(null);
  /** Every screen that has a department in it belongs to a logged-in HOD. */
  const loggedIn = $derived("department" in screen);

  async function start(): Promise<void> {
    const setup = await getSetup();
    role = setup.role;
    if (!setup.configured) {
      screen = { name: "setup" };
      return;
    }
    if (role === "capture_device") {
      // Carry on with a Class Session left open, say by a restart mid-lecture.
      // A laptop without its Device Key or Capture Pack is refused (409): it has none open.
      const session = await getOpenClassSession().catch((error: unknown) => {
        if (!(error instanceof ApiError && error.status === 409)) say(errorText(error), "error");
        return null;
      });
      screen = session ? { name: "class-session", session } : { name: "capture-device" };
      return;
    }
    if (hodToken.get()) {
      try {
        const { department } = await whoAmI();
        screen = { name: "home", department };
        return;
      } catch {
        hodToken.clear(); // the login expired or was ended elsewhere
      }
    }
    screen = { name: "departments" };
  }

  onMount(() => {
    start().catch((error: unknown) => say(errorText(error), "error"));
  });

  /** Move to another screen, clearing the last screen's message. */
  function go(next: Screen): void {
    say("");
    screen = next;
  }

  function changePin(): void {
    if ("department" in screen) go({ name: "change-pin", department: screen.department });
  }

  async function logOutHod(): Promise<void> {
    await logOut();
    say("You're logged out.");
    screen = { name: "departments" };
  }
</script>

<Masthead {role} {loggedIn} onChangePin={changePin} onLogOut={logOutHod} />

<main class="page">
  <Notice />
  {#if screen.name === "setup"}
    <Setup
      onDone={(chosen) => {
        role = chosen;
        screen = chosen === "capture_device" ? { name: "capture-device" } : { name: "departments" };
      }}
    />
  {:else if screen.name === "capture-device"}
    <CaptureDevice onOpen={(session) => (screen = { name: "class-session", session })} />
  {:else if screen.name === "class-session"}
    <ClassSessionView session={screen.session} onDone={() => go({ name: "capture-device" })} />
  {:else if screen.name === "departments"}
    <Departments
      onChoose={(chosen) => go({ name: "pin", chosen })}
      onLecturerPin={() => go({ name: "lecturer-pin" })}
    />
  {:else if screen.name === "lecturer-pin"}
    <LecturerPin onDone={() => (screen = { name: "departments" })} />
  {:else if screen.name === "pin"}
    <PinEntry
      department={screen.chosen}
      onLoggedIn={(department) => (screen = { name: "home", department })}
      onBack={() => go({ name: "departments" })}
    />
  {:else if "department" in screen}
    {@const department = screen.department}
    {@const home = () => go({ name: "home", department })}
    {#if screen.name === "home"}
      <Home {department} onOpen={(section) => go({ name: section, department })} />
    {:else if screen.name === "change-pin"}
      <ChangePin
        {department}
        onDone={() => (screen = { name: "home", department })}
        onCancel={home}
      />
    {:else if screen.name === "courses"}
      <Courses {department} onBack={home} />
    {:else if screen.name === "devices"}
      <CaptureDevices onBack={home} />
    {:else if screen.name === "session-files"}
      <SessionFiles onBack={home} />
    {:else if screen.name === "attendance"}
      <Attendance
        onOpen={(semester) => go({ name: "attendance-summary", department, semester })}
        onBack={home}
      />
    {:else if screen.name === "attendance-summary"}
      {@const semester = screen.semester}
      <AttendanceSummary
        {semester}
        onFix={() => go({ name: "class-sessions", department, semester })}
        onBack={() => go({ name: "attendance", department })}
      />
    {:else if screen.name === "class-sessions"}
      {@const semester = screen.semester}
      <ClassSessions
        {semester}
        onOpen={(sessionId) => go({ name: "held-class-session", department, semester, sessionId })}
        onBack={() => go({ name: "attendance-summary", department, semester })}
      />
    {:else if screen.name === "held-class-session"}
      {@const semester = screen.semester}
      <HeldClassSession
        sessionId={screen.sessionId}
        onBack={() => go({ name: "class-sessions", department, semester })}
      />
    {:else if screen.name === "verification-codes"}
      <VerificationCodes onBack={home} />
    {:else if screen.name === "backups"}
      <Backups onBack={home} />
    {:else if screen.name === "lecturers"}
      <Lecturers onBack={home} />
    {:else if screen.name === "students"}
      <Students
        {department}
        onEnroll={(student, enrollment) =>
          go({ name: "face-enrollment", department, student, enrollment })}
        onBack={home}
      />
    {:else if screen.name === "face-enrollment"}
      <FaceEnrollmentView
        student={screen.student}
        enrollment={screen.enrollment}
        onDone={() => (screen = { name: "students", department })}
        onBack={() => go({ name: "students", department })}
      />
    {:else if screen.name === "semesters"}
      <Semesters
        onOpen={(semester) => go({ name: "semester", department, semester })}
        onBack={home}
      />
    {:else if screen.name === "semester"}
      {@const semester = screen.semester}
      <SemesterCourses
        {semester}
        onOpenCourse={(course) => go({ name: "registrations", department, semester, course })}
        onOpenTimetable={() => go({ name: "timetable", department, semester })}
        onBack={() => go({ name: "semesters", department })}
      />
    {:else if screen.name === "timetable"}
      {@const semester = screen.semester}
      <Timetable {semester} onBack={() => go({ name: "semester", department, semester })} />
    {:else if screen.name === "registrations"}
      {@const semester = screen.semester}
      <Registrations
        {semester}
        course={screen.course}
        onBack={() => go({ name: "semester", department, semester })}
      />
    {/if}
  {/if}
</main>
