<script lang="ts">
  import { inWords, levelFromCode } from "../lib/courses";
  import { onMount } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    changeTaughtTo,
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
  let taughtTo = $state<string[]>(defaultTaughtTo());

  const withStudents = $derived(departments.filter((d) => d.code !== "GNS"));
  const nameOf = (code: string) => departments.find((d) => d.code === code)?.name ?? code;

  /** Its own Department's Students, or everyone's for General Studies. */
  function defaultTaughtTo(): string[] {
    return department.code === "GNS" ? withStudents.map((d) => d.code) : [department.code];
  }
  let busy = $state(false);
  // The Course whose "taught to" is being changed, and the Departments ticked for it.
  let changing = $state<Course | null>(null);
  let changedTo = $state<string[]>([]);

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
        if (department.code === "GNS" && taughtTo.length === 0) taughtTo = defaultTaughtTo();
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      const course = await createCourse({ code, title, level, taught_to: taughtTo });
      say(`${course.code} added, taught to ${inWords(course.taught_to.map(nameOf))} Students.`);
      code = "";
      title = "";
      taughtTo = defaultTaughtTo();
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  function startChanging(course: Course): void {
    changing = course;
    changedTo = [...course.taught_to];
  }

  async function saveTaughtTo(event: SubmitEvent, course: Course): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      const changed = await changeTaughtTo(course.id, changedTo);
      say(`${changed.code} is now taught to ${inWords(changed.taught_to.map(nameOf))} Students.`);
      changing = null;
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
      <li class="row">
        <span class="line-name">{course.code}<span class="line-detail">{course.title}</span></span>
        <span class="line-note">
          {course.level}{course.taught_to.join(",") === department.code
            ? ""
            : `, for ${inWords(course.taught_to.map(nameOf))}`}
          <button
            type="button"
            class="quiet"
            aria-label={`Change who ${course.code} is taught to`}
            onclick={() => startChanging(course)}
            disabled={busy}
          >
            Taught to…
          </button>
        </span>
        {#if changing?.id === course.id}
          <form class="change" onsubmit={(event) => saveTaughtTo(event, course)}>
            <fieldset class="taught-to">
              <legend>{course.code} is taught to the Students of</legend>
              {#each withStudents as d (d.code)}
                <label for={`taught-${course.id}-${d.code}`}>
                  <input
                    id={`taught-${course.id}-${d.code}`}
                    type="checkbox"
                    value={d.code}
                    bind:group={changedTo}
                  />
                  {d.name}
                </label>
              {/each}
            </fieldset>
            <div class="actions">
              <button
                type="submit"
                aria-label={`Save who ${course.code} is taught to`}
                disabled={busy || changedTo.length === 0}
              >
                Save
              </button>
              <button type="button" class="quiet" onclick={() => (changing = null)} disabled={busy}>
                Cancel
              </button>
            </div>
          </form>
        {/if}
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

  .row {
    flex-wrap: wrap;
  }

  .change {
    flex-basis: 100%;
    padding: 0.75rem 0 0.25rem;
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
