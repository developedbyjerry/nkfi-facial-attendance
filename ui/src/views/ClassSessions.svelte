<!--
  On the Central PC: a Semester's Class Sessions in the master record, to open one and fix it,
  and the form to type in a Paper Class Session whose laptop marks are lost.
-->
<script lang="ts">
  import { onMount } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import StudentChecklist from "../components/StudentChecklist.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    enterPaperClassSession,
    errorText,
    listCourseRegistrations,
    listHeldClassSessions,
    listMissedLectures,
    semesterCourses,
    type CourseRegistration,
    type HeldClassSessionLine,
    type MissedLecture,
    type Semester,
    type SemesterCourse,
  } from "../lib/api";
  import { heldLineNote, sheetTimes } from "../lib/corrections";
  import { formatDateTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";
  import { byLecturer, missedLectureText } from "../lib/timetable";

  type Props = { semester: Semester; onOpen: (sessionId: number) => void; onBack: () => void };

  let { semester, onOpen, onBack }: Props = $props();

  let lines = $state<HeldClassSessionLine[]>([]);
  let missed = $state<MissedLecture[]>([]);
  let courses = $state<SemesterCourse[]>([]);
  let courseId = $state<number | undefined>(undefined);
  let registered = $state<CourseRegistration[]>([]);
  let present = $state<number[]>([]);
  let date = $state("");
  let startsAt = $state("");
  let endsAt = $state("");
  let reason = $state("");
  let busy = $state(false);

  const load = () =>
    Promise.all([listHeldClassSessions(semester.id), listMissedLectures(semester.id)])
      .then(([held, notHeld]) => {
        lines = held;
        missed = notHeld;
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(() => {
    load();
    semesterCourses(semester.id)
      .then((found) => (courses = found))
      .catch((error: unknown) => say(errorText(error), "error"));
  });

  async function chooseCourse(id: number): Promise<void> {
    present = [];
    registered = [];
    try {
      registered = await listCourseRegistrations(semester.id, id);
    } catch (error) {
      say(errorText(error), "error");
    }
  }

  async function enter(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      if (courseId === undefined) throw new Error("Choose the Course on the paper sheet.");
      const entered = await enterPaperClassSession(semester.id, {
        course_id: courseId,
        ...sheetTimes(date, startsAt, endsAt),
        present_student_ids: present,
        reason,
      });
      say(
        `Paper Class Session of ${entered.course.code} typed in: ${entered.present} of ${entered.expected} Students Present.`,
      );
      onOpen(entered.id);
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to the summary</button>
<h1>Class Sessions of {semester.name}</h1>
<p class="lede">
  Open a Class Session to correct a mark, void it if it was opened by mistake, or type in the paper
  sheet of a lecture the laptop didn't finish.
</p>
{#if lines.some((line) => line.paper_duplicate_of)}
  <p class="flag" role="note">
    A Class Session marked "counted twice" was imported after its lecture's paper sheet was typed in
    alone. Void one of the two. To keep the laptop's scans, void the paper one, then open the
    imported one and finish it on paper.
  </p>
{/if}

{#if lines.length === 0}
  <p class="empty">No Class Sessions yet. Import Session Files, or type in a paper sheet below.</p>
{:else}
  <ul class="register">
    {#each lines as line (line.id)}
      <li class:void={line.void} class:duplicate={line.paper_duplicate_of}>
        <button type="button" onclick={() => onOpen(line.id)}>
          <span class="line-name">
            {line.course.code}<span class="line-detail">{formatDateTime(line.opened_at)}</span>
          </span>
          <span class="line-note">{heldLineNote(line)}</span>
        </button>
      </li>
    {/each}
  </ul>
{/if}

<section class="missed" aria-labelledby="missed-title">
  <h2 id="missed-title">Missed lectures</h2>
  <p class="hint">
    Past Lecture Slots with no Class Session on this PC yet. A Session File still on a laptop clears
    its lecture once imported. Missed lectures count against no Student's Attendance Rate.
  </p>
  {#if missed.length === 0}
    <p class="empty">Every Lecture Slot so far has a Class Session.</p>
  {:else}
    {#each byLecturer(missed) as group, i (i)}
      <h3 id={`missed-${i}`}>{group.lecturer}</h3>
      <ul class="register" aria-labelledby={`missed-${i}`}>
        {#each group.lectures as lecture (`${lecture.course.id} ${lecture.starts_at}`)}
          <li>
            <span class="line-name">
              {lecture.course.code}<span class="line-detail">{lecture.course.title}</span>
            </span>
            <span class="line-note">{missedLectureText(lecture)}</span>
          </li>
        {/each}
      </ul>
    {/each}
  {/if}
</section>

<form class="entry" aria-labelledby="paper-title" onsubmit={enter}>
  <h2 id="paper-title">Type in a Paper Class Session</h2>
  <p class="hint">
    When a laptop failed and none of its marks reached this PC. If the laptop handed over part of
    the lecture, open that Class Session above and finish it on paper instead, to keep its scans.
    Every Student ticked becomes a Manual Mark; the rest are Absent.
  </p>
  <SelectField
    id="paper-course"
    label="Course"
    placeholder="Choose a Course"
    options={courses.map((c) => ({ value: c.id, label: `${c.code} ${c.title}` }))}
    bind:value={courseId}
    onchange={chooseCourse}
  />
  <TextField id="paper-date" label="Date" type="date" bind:value={date} />
  <TextField id="paper-opened" label="Opened at" type="time" bind:value={startsAt} />
  <TextField id="paper-closed" label="Closed at" type="time" bind:value={endsAt} />
  <TextField
    id="paper-reason"
    label="Why the laptop wasn't used"
    placeholder="The laptop wouldn't start"
    bind:value={reason}
  />
  {#if courseId !== undefined}
    {#if registered.length === 0}
      <p class="hint">No Students are registered on this Course.</p>
    {:else}
      <StudentChecklist
        legend="Present on the paper sheet"
        students={registered}
        bind:chosen={present}
      />
    {/if}
  {/if}
  <div class="actions">
    <button type="submit" disabled={busy}>Type in Paper Class Session</button>
  </div>
</form>

<style>
  .flag {
    margin: 0 0 1.5rem;
  }

  /* Counted twice until the HOD voids one of the two. */
  .duplicate .line-note {
    color: var(--red);
  }

  .void .line-name {
    color: var(--muted);
    text-decoration: line-through;
  }
</style>
