<script lang="ts">
  import type { DepartmentRef } from "../lib/api";

  export type Section =
    | "semesters"
    | "courses"
    | "lecturers"
    | "students"
    | "devices"
    | "session-files"
    | "attendance"
    | "verification-codes";

  type Props = { department: DepartmentRef; onOpen: (section: Section) => void };

  let { department, onOpen }: Props = $props();

  const sections: { id: Section; name: string; note: string }[] = [
    { id: "semesters", name: "Semesters", note: "Dates, Lecturers and registrations" },
    { id: "courses", name: "Courses", note: "Course codes and Levels" },
    { id: "lecturers", name: "Lecturers", note: "Profiles and Lecturer PINs" },
    { id: "students", name: "Students", note: "Matric Numbers and Face Enrollment" },
    { id: "devices", name: "Capture Devices", note: "Lecturers' laptops and Capture Packs" },
    { id: "session-files", name: "Session Files", note: "Class Sessions handed over from laptops" },
    { id: "attendance", name: "Attendance", note: "Attendance Rates and Exam Eligibility" },
    {
      id: "verification-codes",
      name: "Verification Codes",
      note: "Check an Attendance Sheet someone sent you",
    },
  ];
</script>

<h1>{department.name}</h1>
<p class="lede">You're logged in as this Department's HOD.</p>
<ul class="register">
  {#each sections as section (section.id)}
    <li>
      <button type="button" onclick={() => onOpen(section.id)}>
        <span class="line-name">{section.name}</span>
        <span class="line-note">{section.note}</span>
      </button>
    </li>
  {/each}
</ul>
