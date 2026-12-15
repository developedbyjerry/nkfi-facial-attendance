<!-- The Course Registrations of one Course in one Semester. -->
<script lang="ts">
  import { onMount } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import {
    errorText,
    addCourseRegistration,
    listCourseRegistrations,
    listDepartments,
    registrableStudents,
    prefillCourseRegistrations,
    removeCourseRegistration,
    type Course,
    type DepartmentRef,
    type CourseRegistration,
    type Semester,
    type Student,
  } from "../lib/api";
  import { prefillText } from "../lib/courses";
  import { say } from "../lib/notice.svelte";

  type Props = {
    semester: Semester;
    course: Course;
    onBack: () => void;
  };

  let { semester, course, onBack }: Props = $props();

  let registrations = $state<CourseRegistration[]>([]);
  let students = $state<Student[]>([]);
  let departments = $state<DepartmentRef[]>([]);
  let chosen = $state<number | undefined>();
  let busy = $state(false);

  const unregistered = $derived(students.filter((s) => !registrations.some((r) => r.id === s.id)));

  const load = () =>
    Promise.all([
      listCourseRegistrations(semester.id, course.id),
      registrableStudents(semester.id, course.id),
      listDepartments(),
    ])
      .then(([r, s, d]) => {
        registrations = r;
        students = s;
        departments = d;
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function act(action: () => Promise<string>): Promise<void> {
    busy = true;
    try {
      say(await action());
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  const prefill = () =>
    act(async () => {
      const { added } = await prefillCourseRegistrations(semester.id, course.id);
      return added === 0
        ? "Every matching Student was already registered."
        : `${added} ${added === 1 ? "Student" : "Students"} registered.`;
    });

  const add = (event: SubmitEvent) => {
    event.preventDefault();
    const student = students.find((s) => s.id === chosen);
    if (!student) return;
    return act(async () => {
      await addCourseRegistration(semester.id, course.id, student.id);
      chosen = undefined;
      return `${student.name} registered for ${course.code}.`;
    });
  };

  const remove = (student: CourseRegistration) =>
    act(async () => {
      await removeCourseRegistration(semester.id, course.id, student.id);
      return `${student.name} is no longer registered for ${course.code}.`;
    });
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to {semester.name}</button>
<h1>{course.code} registrations</h1>
<p class="lede">
  {course.title}, {course.level}, {semester.name}. Registered Students are the ones expected at each
  Class Session.
</p>

<div class="actions prefill">
  <button type="button" onclick={prefill} disabled={busy}>
    {prefillText(course, departments)}
  </button>
</div>

{#if registrations.length === 0}
  <p class="empty">No Students registered yet.</p>
{:else}
  <ul class="register">
    {#each registrations as student (student.id)}
      <li class="row">
        <span class="line-name">
          {student.name}<span class="line-detail">
            {student.matric_number}, {student.department}
            {student.level}
          </span>
        </span>
        <button
          type="button"
          aria-label={`Remove ${student.name}`}
          onclick={() => remove(student)}
          disabled={busy}
        >
          Remove
        </button>
      </li>
    {/each}
  </ul>
{/if}

<form class="entry" onsubmit={add}>
  <h2>Register one more Student</h2>
  <p class="hint">For Carryover Students and other exceptions.</p>
  <SelectField
    id="registration-student"
    label="Student"
    placeholder={unregistered.length ? "Choose a Student" : "Everyone is already registered"}
    options={unregistered.map((s) => ({
      value: s.id,
      label: `${s.name}, ${s.matric_number} (${s.level})`,
    }))}
    bind:value={chosen}
  />
  <div class="actions">
    <button type="submit" disabled={busy || chosen === undefined}>Register Student</button>
  </div>
</form>

<style>
  .prefill {
    margin: 0 0 1.5rem;
  }
</style>
