<script lang="ts">
  import { onMount } from "svelte";

  import { getBackupStatus, type DepartmentRef } from "../lib/api";
  import { backupWarnings } from "../lib/backups";

  export type Section =
    | "semesters"
    | "courses"
    | "lecturers"
    | "students"
    | "devices"
    | "session-files"
    | "attendance"
    | "verification-codes"
    | "backups";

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
    { id: "backups", name: "Backups", note: "USB Backup Drive and Recovery Key" },
  ];

  /** What every HOD is warned about backups, as the Central PC is one record for all. */
  let warnings = $state<string[]>([]);

  onMount(() => {
    getBackupStatus()
      .then((status) => (warnings = backupWarnings(status)))
      .catch(() => (warnings = [])); // the sections still work; Backups says what's wrong
  });
</script>

<h1>{department.name}</h1>
<p class="lede">You're logged in as this Department's HOD.</p>
{#if warnings.length > 0}
  <section class="backup-warning" role="alert" aria-labelledby="backup-warning-title">
    <h2 id="backup-warning-title">Backups need you</h2>
    {#each warnings as warning (warning)}
      <p>{warning}</p>
    {/each}
    <button type="button" onclick={() => onOpen("backups")}>Open Backups</button>
  </section>
{/if}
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

<style>
  .backup-warning {
    display: grid;
    justify-items: start;
    gap: 0.5rem;
    margin: 0 0 1.5rem;
    padding: 0.9rem 1.1rem;
    border-left: 6px solid var(--red);
    background: var(--red-wash);
  }

  .backup-warning h2,
  .backup-warning p {
    margin: 0;
  }
</style>
