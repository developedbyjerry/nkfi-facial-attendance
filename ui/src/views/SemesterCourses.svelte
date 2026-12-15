<!-- One Semester: who teaches each Course, and how many Students are registered. -->
<script lang="ts">
  import { onMount } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import {
    addCourseToSemester,
    assignLecturer,
    errorText,
    listCourses,
    listLecturers,
    semesterCourses,
    type Course,
    type Lecturer,
    type Semester,
    type SemesterCourse,
  } from "../lib/api";
  import { formatDate } from "../lib/dates";
  import { say } from "../lib/notice.svelte";

  type Props = {
    semester: Semester;
    onOpenCourse: (course: SemesterCourse) => void;
    onOpenTimetable: () => void;
    onBack: () => void;
  };

  let { semester, onOpenCourse, onOpenTimetable, onBack }: Props = $props();

  let courses = $state<SemesterCourse[]>([]);
  let lecturers = $state<Lecturer[]>([]);
  let departmentCourses = $state<Course[]>([]);
  let chosen = $state<number | undefined>();
  let busy = $state(false);

  const notRunning = $derived(
    departmentCourses.filter((c) => !courses.some((running) => running.id === c.id)),
  );

  const load = () =>
    Promise.all([semesterCourses(semester.id), listLecturers(), listCourses()])
      .then(([running, l, all]) => {
        courses = running;
        lecturers = l;
        departmentCourses = all;
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function addCourse(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const course = departmentCourses.find((c) => c.id === chosen);
    if (!course) return;
    busy = true;
    try {
      await addCourseToSemester(semester.id, course.id);
      say(`${course.code} runs this Semester. Choose its Lecturer, then register its Students.`);
      chosen = undefined;
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  async function assign(course: SemesterCourse, value: string): Promise<void> {
    const lecturer = lecturers.find((l) => l.id === Number(value));
    if (!lecturer) return;
    try {
      await assignLecturer(semester.id, course.id, lecturer.id);
      say(`${lecturer.name} takes ${course.code} this Semester.`);
      await load();
    } catch (error) {
      say(errorText(error), "error");
    }
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to Semesters</button>
<h1>{semester.name}</h1>
<p class="lede">
  {formatDate(semester.starts_on)} to {formatDate(semester.ends_on)}. Choose one Lecturer for each
  Course, register its Students, then enter the Timetable.
</p>

<div class="actions timetable">
  <button type="button" onclick={onOpenTimetable} disabled={courses.length === 0}>
    Timetable
  </button>
</div>

{#if courses.length === 0}
  <p class="empty">This Semester runs no Courses yet. Add the first one below.</p>
{:else}
  {#if lecturers.length === 0}
    <p class="hint lecturers-hint">
      Add your Lecturers under Lecturers before choosing who takes each Course.
    </p>
  {/if}
  <ul class="register">
    {#each courses as course (course.id)}
      <li class="row">
        <span class="line-name">
          {course.code}<span class="line-detail">{course.title}, {course.level}</span>
        </span>
        <span class="controls">
          <label class="visually-hidden" for={`lecturer-${course.id}`}>
            Lecturer for {course.code}
          </label>
          <select
            id={`lecturer-${course.id}`}
            value={course.lecturer?.id ?? ""}
            onchange={(event) => assign(course, event.currentTarget.value)}
            disabled={lecturers.length === 0}
          >
            <option value="" disabled>Choose a Lecturer</option>
            {#each lecturers as lecturer (lecturer.id)}
              <option value={lecturer.id}>{lecturer.name}</option>
            {/each}
          </select>
          <button type="button" onclick={() => onOpenCourse(course)}>
            {course.registered}
            {course.registered === 1 ? "Student" : "Students"} registered
          </button>
        </span>
      </li>
    {/each}
  </ul>
{/if}

<form class="entry" onsubmit={addCourse}>
  <h2>Add a Course to this Semester</h2>
  {#if departmentCourses.length === 0}
    <p class="hint">Your Department has no Courses yet. Add them under Courses first.</p>
  {:else}
    <SelectField
      id="semester-course"
      label="Course"
      placeholder={notRunning.length
        ? "Choose a Course"
        : "Every Course already runs this Semester"}
      options={notRunning.map((c) => ({
        value: c.id,
        label: `${c.code}, ${c.title} (${c.level})`,
      }))}
      bind:value={chosen}
    />
    <div class="actions">
      <button type="submit" disabled={busy || chosen === undefined}>Add Course</button>
    </div>
  {/if}
</form>

<style>
  .controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: 0.5rem 1rem;
  }

  select {
    max-width: 16rem;
    padding: 0.45rem 0.5rem;
    border: 0;
    border-bottom: 2px solid var(--ink);
    border-radius: 0;
    background: var(--sheet);
    font: inherit;
  }

  select:focus-visible {
    outline: none;
    border-bottom-color: var(--green);
    box-shadow: 0 2px 0 var(--green);
  }

  .timetable {
    margin-bottom: 1.5rem;
  }

  .lecturers-hint {
    margin-bottom: 1rem;
  }

  .register + .entry,
  .empty + .entry {
    margin-top: 2.5rem;
  }
</style>
