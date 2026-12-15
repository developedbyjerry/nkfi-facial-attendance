<script lang="ts">
  import { onMount } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    createStudent,
    errorText,
    LEVELS,
    listStudents,
    type DepartmentRef,
    type Level,
    type Student,
  } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  let { department, onBack }: { department: DepartmentRef; onBack: () => void } = $props();

  const generalStudies = $derived(department.code === "GNS");

  let students = $state<Student[]>([]);
  let matricNumber = $state("");
  let name = $state("");
  let level = $state<Level>("ND I");
  let busy = $state(false);

  const load = () =>
    listStudents()
      .then((list) => (students = list))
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
    : "Your Department's Students. Face Enrollment comes in the next update."}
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
      <li>
        <span class="line-name">
          {student.name}<span class="line-detail">{student.matric_number}</span>
        </span>
        <span class="line-note">
          {generalStudies ? `${student.department}, ` : ""}{student.level}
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
      placeholder="ND/CS/24/004"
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
