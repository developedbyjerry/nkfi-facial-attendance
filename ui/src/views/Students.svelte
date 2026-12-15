<script lang="ts">
  import { onMount } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    createStudent,
    errorText,
    LEVELS,
    listFaceEnrollments,
    listStudents,
    type DepartmentRef,
    type FaceEnrollment,
    type Level,
    type Student,
  } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  let {
    department,
    onEnroll,
    onBack,
  }: {
    department: DepartmentRef;
    onEnroll: (student: Student, enrollment: FaceEnrollment | null) => void;
    onBack: () => void;
  } = $props();

  const generalStudies = $derived(department.code === "GNS");

  let students = $state<Student[]>([]);
  let enrollments = $state<Map<number, FaceEnrollment>>(new Map());
  let matricNumber = $state("");
  let name = $state("");
  let level = $state<Level>("ND I");
  let busy = $state(false);

  const load = () =>
    Promise.all([listStudents(), listFaceEnrollments()])
      .then(([list, enrolled]) => {
        students = list;
        enrollments = new Map(enrolled.map((e) => [e.student_id, e]));
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      const student = await createStudent({ matric_number: matricNumber, name, level });
      say(`${student.name} (${student.matric_number}) added.`);
      matricNumber = "";
      name = "";
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Students</h1>
<p class="lede">
  {generalStudies
    ? "Every Department's Students, for registering onto General Studies Courses. Each Student's own Department adds them."
    : "Your Department's Students. Enroll each one's face before their first Class Session."}
</p>

{#if students.length === 0}
  <p class="empty">
    {generalStudies
      ? "No Department has added Students yet."
      : "No Students yet. Add the first one below."}
  </p>
{:else}
  <ul class="register">
    {#each students as student (student.id)}
      {@const enrollment = enrollments.get(student.id) ?? null}
      <li class="row">
        <span class="line-name">
          {student.name}<span class="line-detail">
            {student.matric_number}, {generalStudies
              ? `${student.department}, `
              : ""}{student.level}
          </span>
        </span>
        <span class="status">
          <span class="line-note" class:unset={!enrollment}>
            {enrollment ? `Enrolled, ${enrollment.snapshots} snapshots` : "Not enrolled"}
          </span>
          {#if !generalStudies}
            <button
              type="button"
              aria-label={`${enrollment ? "Add snapshots for" : "Enroll the face of"} ${student.name}`}
              onclick={() => onEnroll(student, enrollment)}
            >
              {enrollment ? "Add snapshots" : "Enroll face"}
            </button>
          {/if}
        </span>
      </li>
    {/each}
  </ul>
{/if}

{#if !generalStudies}
  <form class="entry" onsubmit={add}>
    <h2>Add a Student</h2>
    <TextField
      id="student-matric"
      label="Matric Number"
      placeholder="NKFI/ND/2025/Auto/001"
      bind:value={matricNumber}
    />
    <TextField id="student-name" label="Full name" bind:value={name} />
    <SelectField
      id="student-level"
      label="Level"
      options={LEVELS.map((l) => ({ value: l, label: l }))}
      bind:value={level}
    />
    <div class="actions"><button type="submit" disabled={busy}>Add Student</button></div>
  </form>
{/if}

<style>
  .status {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: end;
    gap: 0.25rem 1rem;
  }

  .line-note.unset {
    color: var(--red);
    font-weight: 600;
  }
</style>
