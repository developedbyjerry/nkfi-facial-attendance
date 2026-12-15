<!--
  A Semester's Timetable: the week's Lecture Slots as a grid, days across and half hours down,
  like the paper timetable on the notice board. Choose a slot to move or remove it.
-->
<script lang="ts">
  import { onMount } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    addLectureSlot,
    errorText,
    getTimetable,
    moveLectureSlot,
    removeLectureSlot,
    semesterCourses,
    type Day,
    type LectureSlot,
    type Semester,
    type SemesterCourse,
  } from "../lib/api";
  import { formatDate } from "../lib/dates";
  import { say } from "../lib/notice.svelte";
  import { DAYS, dayName, gridDays, gridHours, placement, slotText } from "../lib/timetable";

  let { semester, onBack }: { semester: Semester; onBack: () => void } = $props();

  let slots = $state<LectureSlot[]>([]);
  let courses = $state<SemesterCourse[]>([]);
  let editing = $state<LectureSlot | null>(null);
  let courseId = $state<number | undefined>();
  let day = $state<Day>("monday");
  let startsAt = $state("");
  let endsAt = $state("");
  let busy = $state(false);

  const days = $derived(gridDays(slots));
  const hours = $derived(gridHours(slots));
  const hourRows = $derived(
    Array.from({ length: hours.last - hours.first }, (_, i) => hours.first + i),
  );

  const load = () =>
    Promise.all([getTimetable(semester.id), semesterCourses(semester.id)])
      .then(([timetable, running]) => {
        slots = timetable.lecture_slots;
        courses = running;
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  function choose(slot: LectureSlot): void {
    editing = slot;
    courseId = slot.course.id;
    day = slot.day;
    startsAt = slot.starts_at;
    endsAt = slot.ends_at;
  }

  function clearForm(): void {
    editing = null;
    courseId = undefined;
    startsAt = "";
    endsAt = "";
  }

  async function run(action: () => Promise<string>): Promise<void> {
    busy = true;
    try {
      const done = await action();
      clearForm();
      await load();
      say(done);
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  function save(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const times = { day, starts_at: startsAt, ends_at: endsAt };
    return run(async () => {
      if (editing) {
        const moved = await moveLectureSlot(semester.id, editing.id, times);
        return `${moved.course.code} now runs on ${slotText(moved)}.`;
      }
      if (courseId === undefined) throw new Error("Choose the Course to timetable.");
      const added = await addLectureSlot(semester.id, courseId, times);
      return `${added.course.code} is timetabled on ${slotText(added)}.`;
    });
  }

  const remove = (slot: LectureSlot) =>
    run(async () => {
      await removeLectureSlot(semester.id, slot.id);
      return `${slot.course.code} on ${slotText(slot)} is off the Timetable.`;
    });

  const hourText = (hour: number) => `${String(hour).padStart(2, "0")}:00`;
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to {semester.name}</button>
<h1>Timetable, {semester.name}</h1>
<p class="lede">
  {formatDate(semester.starts_on)} to {formatDate(semester.ends_on)}. Enter each Course's weekly
  lectures before attendance begins. A Lecturer's laptop then chooses the Course timetabled at the
  time, and a lecture at any other time is marked as a make-up.
</p>

<div class="week-scroll">
  <div
    class="week"
    role="table"
    aria-label={`Timetable for ${semester.name}`}
    style:--days={days.length}
    style:--rows={(hours.last - hours.first) * 2}
  >
    <span class="corner" role="columnheader">Time</span>
    {#each days as d, i (d)}
      <span class="day" role="columnheader" style:grid-column={i + 2}>{dayName(d)}</span>
    {/each}
    {#each hourRows as hour, i (hour)}
      <span class="hour" role="rowheader" style:grid-row={`${i * 2 + 2} / span 2`}>
        {hourText(hour)}
      </span>
    {/each}
    {#each slots as slot (slot.id)}
      {@const at = placement(slot, days, hours.first)}
      <button
        type="button"
        class="slot"
        class:chosen={editing?.id === slot.id}
        style:grid-column={at.column}
        style:grid-row={`${at.rowStart} / ${at.rowEnd}`}
        aria-label={`${slot.course.code}, ${slotText(slot)}`}
        onclick={() => choose(slot)}
      >
        <strong>{slot.course.code}</strong>
        <span>{slot.starts_at} to {slot.ends_at}</span>
        <span class="who">{slot.lecturer?.name ?? "No Lecturer yet"}</span>
      </button>
    {/each}
  </div>
</div>
{#if slots.length === 0}
  <p class="empty">Nothing is timetabled yet. Add each Course's lectures below.</p>
{/if}

<form class="entry slot-form" onsubmit={save}>
  <h2>{editing ? `Move or remove ${editing.course.code}` : "Add a lecture"}</h2>
  {#if courses.length === 0}
    <p class="hint">This Semester runs no Courses yet. Add them to the Semester first.</p>
  {:else}
    {#if !editing}
      <SelectField
        id="slot-course"
        label="Course"
        placeholder="Choose a Course"
        options={courses.map((c) => ({
          value: c.id,
          label: `${c.code}, ${c.title}${c.lecturer ? ` (${c.lecturer.name})` : ""}`,
        }))}
        bind:value={courseId}
      />
    {/if}
    <SelectField
      id="slot-day"
      label="Day"
      options={DAYS.map((d) => ({ value: d, label: dayName(d) }))}
      bind:value={day}
    />
    <TextField id="slot-starts" label="Starts" type="time" step="1800" bind:value={startsAt} />
    <TextField id="slot-ends" label="Ends" type="time" step="1800" bind:value={endsAt} />
    <div class="actions">
      {#if editing}
        {@const slot = editing}
        <button type="submit" disabled={busy}>Save changes</button>
        <button type="button" class="quiet" onclick={() => remove(slot)} disabled={busy}>
          Remove from the Timetable
        </button>
        <button type="button" class="quiet" onclick={clearForm} disabled={busy}>Cancel</button>
      {:else}
        <button type="submit" disabled={busy || courseId === undefined}>
          Add to the Timetable
        </button>
      {/if}
    </div>
  {/if}
</form>

<style>
  /* The week is wider than the page's text column: let it use the screen, and scroll on a
     narrow one. */
  .week-scroll {
    width: min(calc(100vw - var(--gutter) - 5rem), 64rem);
    overflow-x: auto;
    margin-bottom: 1.5rem;
  }

  /* The paper timetable: a ruled grid, days across, half-hour rows down. */
  .week {
    display: grid;
    grid-template-columns: 4.5rem repeat(var(--days), minmax(8.5rem, 1fr));
    grid-template-rows: 2.25rem repeat(var(--rows), 1.6rem);
    min-width: 46rem;
    border: 1px solid var(--rule);
    background:
      repeating-linear-gradient(
          to bottom,
          transparent 0 calc(3.2rem - 1px),
          var(--rule) calc(3.2rem - 1px) 3.2rem
        )
        0 2.25rem / 100% calc(100% - 2.25rem) no-repeat,
      var(--sheet);
  }

  .corner,
  .day {
    grid-row: 1;
    align-self: stretch;
    padding: 0.5rem;
    border-bottom: 2px solid var(--navy);
    color: var(--navy);
    font-family: var(--display);
    font-weight: 600;
  }

  .corner {
    grid-column: 1;
    color: var(--muted);
    font-weight: 400;
  }

  .hour {
    grid-column: 1;
    padding: 0.15rem 0.5rem;
    border-right: 2px solid var(--red);
    color: var(--muted);
    font-size: 0.85rem;
  }

  .slot {
    display: grid;
    align-content: start;
    gap: 0.1rem;
    margin: 2px 3px;
    padding: 0.35rem 0.5rem;
    overflow: hidden;
    border: 0;
    border-left: 5px solid var(--navy);
    background: var(--sheet);
    color: var(--ink);
    font-size: 0.85rem;
    text-align: left;
    box-shadow: 0 1px 0 var(--rule);
  }

  .slot:hover,
  .slot.chosen {
    border-left-color: var(--green);
    background: var(--green-wash);
  }

  .slot strong {
    color: var(--navy);
    font-size: 0.95rem;
  }

  .slot .who {
    color: var(--muted);
  }
</style>
