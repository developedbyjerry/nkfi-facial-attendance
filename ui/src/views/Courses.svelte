<script lang="ts">
  import { levelFromCode } from "../lib/courses";
  import { onMount } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    createCourse,
    errorText,
    LEVELS,
    listCourses,
    listDepartments,
    type Course,
    type DepartmentRef,
    type Level,
  } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  let { department, onBack }: { department: DepartmentRef; onBack: () => void } = $props();

  let courses = $state<Course[]>([]);
  let code = $state("");
  let title = $state("");
  let level = $state<Level>("ND I");
  let departments = $state<DepartmentRef[]>([]);
  let taughtTo = $state<string[]>(defaultAudience());

  const withStudents = $derived(departments.filter((d) => d.code !== "GNS"));
  const nameOf = (code: string) => departments.find((d) => d.code === code)?.name ?? code;

  /** Its own Department's Students, or everyone's for General Studies. */
  function defaultAudience(): string[] {
    return department.code === "GNS" ? withStudents.map((d) => d.code) : [department.code];
  }
  let busy = $state(false);

  // Typing a code chooses its Level; the HOD can still change it.
  $effect(() => {
    const fromCode = levelFromCode(code);
    if (fromCode) level = fromCode;
  });

  const load = () =>
    Promise.all([listCourses(), listDepartments()])
      .then(([list, all]) => {
        courses = list;
        departments = all;
        if (department.code === "GNS" && taughtTo.length === 0) taughtTo = defaultAudience();
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      const course = await createCourse({ code, title, level, taught_to: taughtTo });
      say(`${course.code} added, taught to ${course.taught_to.map(nameOf).join(", ")} Students.`);
      code = "";
      title = "";
      taughtTo = defaultAudience();
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Courses</h1>
<p class="lede">
  Your Department's Courses. Each Semester runs some of them, and you choose who teaches each.
</p>

{#if courses.length === 0}
  <p class="empty">No Courses yet. Add the first one below.</p>
{:else}
  <ul class="register">
    {#each courses as course (course.id)}
      <li>
        <span class="line-name">{course.code}<span class="line-detail">{course.title}</span></span>
        <span class="line-note">
          {course.level}{course.taught_to.join(",") === department.code
            ? ""
            : `, for ${course.taught_to.map(nameOf).join(", ")}`}
        </span>
      </li>
    {/each}
  </ul>
{/if}

<form class="entry" onsubmit={add}>
  <h2>Add a Course</h2>
  <TextField id="course-code" label="Course code" placeholder="COM 111" bind:value={code} />
  <TextField id="course-title" label="Title" bind:value={title} />
  <SelectField
    id="course-level"
    label="Level"
    options={LEVELS.map((l) => ({ value: l, label: l }))}
    bind:value={level}
  />
  <fieldset class="taught-to">
    <legend>Taught to the Students of</legend>
    {#each withStudents as d (d.code)}
      <label><input type="checkbox" value={d.code} bind:group={taughtTo} /> {d.name}</label>
    {/each}
  </fieldset>
  <div class="actions">
    <button type="submit" disabled={busy || taughtTo.length === 0}>Add Course</button>
  </div>
</form>

<style>
  .taught-to {
    grid-column: 1 / -1;
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem 1.25rem;
    margin: 0 0 1rem;
    padding: 0;
    border: 0;
  }

  .taught-to legend {
    margin-bottom: 0.5rem;
    font-weight: 600;
  }

  .taught-to label {
    display: flex;
    align-items: center;
    gap: 0.4rem;
  }
</style>
