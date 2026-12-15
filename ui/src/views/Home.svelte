<script lang="ts">
  import type { DepartmentRef } from "../lib/api";

  export type Section = "semesters" | "courses" | "lecturers" | "students" | "devices";

  type Props = { department: DepartmentRef; onOpen: (section: Section) => void };

  let { department, onOpen }: Props = $props();

  const sections: { id: Section; name: string; note: string }[] = [
    { id: "semesters", name: "Semesters", note: "Dates, Lecturers and registrations" },
    { id: "courses", name: "Courses", note: "Course codes and Levels" },
    { id: "lecturers", name: "Lecturers", note: "Profiles and Lecturer PINs" },
    { id: "students", name: "Students", note: "Matric Numbers and Face Enrollment" },
    { id: "devices", name: "Capture Devices", note: "Lecturers' laptops and Capture Packs" },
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

<h2 class="coming">Coming next</h2>
<ul class="register upcoming" aria-label="Coming next">
  <li>
    <span class="line-name">Class Sessions and Session Files</span><span class="line-note">
      Next update
    </span>
  </li>
  <li>
    <span class="line-name">Attendance and Exam Eligibility</span><span class="line-note">
      Later
    </span>
  </li>
</ul>

<style>
  .coming {
    margin: 2.5rem 0 0.5rem;
    font-size: 1.1rem;
    color: var(--muted);
  }
</style>
