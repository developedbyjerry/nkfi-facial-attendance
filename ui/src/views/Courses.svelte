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
    type Course,
    type Level,
  } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  let { onBack }: { onBack: () => void } = $props();

  let courses = $state<Course[]>([]);
  let code = $state("");
  let title = $state("");
  let level = $state<Level>("ND I");
  let busy = $state(false);

  // Typing a code chooses its Level; the HOD can still change it.
  $effect(() => {
    const fromCode = levelFromCode(code);
    if (fromCode) level = fromCode;
  });

  const load = () =>
    listCourses()
      .then((list) => (courses = list))
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      const course = await createCourse({ code, title, level });
      say(`${course.code} added.`);
      code = "";
      title = "";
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
        <span class="line-note">{course.level}</span>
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
  <div class="actions"><button type="submit" disabled={busy}>Add Course</button></div>
</form>
