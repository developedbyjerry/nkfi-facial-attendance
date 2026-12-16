<!--
  On the Central PC: a Semester's Attendance Rates and Exam Eligibility, Course by Course,
  counted from the Class Sessions imported so far.
-->
<script lang="ts">
  import { onMount } from "svelte";

  import {
    errorText,
    getAttendanceSummary,
    type AttendanceSummary,
    type CourseAttendance,
    type Semester,
  } from "../lib/api";
  import { formatDateTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";
  import { eligibilityText, rateText } from "../lib/reports";
  import { timingFlagText } from "../lib/sessionFiles";

  type Props = { semester: Semester; onBack: () => void };

  let { semester, onBack }: Props = $props();

  let summary = $state<AttendanceSummary | null>(null);

  onMount(() => {
    getAttendanceSummary(semester.id)
      .then((found) => (summary = found))
      .catch((error: unknown) => say(errorText(error), "error"));
  });

  function countText(course: CourseAttendance): string {
    const sessions =
      course.class_sessions === 1 ? "1 Class Session" : `${course.class_sessions} Class Sessions`;
    if (course.students.length === 0) return `${sessions} imported.`;
    const short = course.students.filter((s) => s.exam_eligible === false).length;
    return `${sessions} imported. ${short} of ${course.students.length} Students not eligible.`;
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to Attendance</button>
<h1>{semester.name}</h1>
<p class="lede">
  A Student's Attendance Rate counts the Class Sessions imported since the day of their Course
  Registration. Exam Eligibility needs 75%.
</p>

{#if summary}
  {#if summary.courses.length === 0}
    <p class="empty">This Semester runs no Courses yet. Add them under Semesters.</p>
  {/if}
  {#each summary.courses as course (course.course.id)}
    <section class="course" aria-labelledby="course-{course.course.id}">
      <h2 id="course-{course.course.id}">
        {course.course.code}
        {course.course.title}
      </h2>
      <p class="hint">{countText(course)}</p>
      {#each course.flagged_class_sessions as flagged (flagged.id)}
        <p class="flag" role="note">
          Timing flagged, the Class Session of {formatDateTime(flagged.opened_at)}: {flagged.timing_flags
            .map(timingFlagText)
            .join(" Also, ")}
        </p>
      {/each}
      {#if course.students.length === 0}
        <p class="empty">No Students registered on {course.course.code}.</p>
      {:else}
        <ul class="register">
          {#each course.students as row (row.student.id)}
            <li class:short={row.exam_eligible === false}>
              <span class="line-name">
                {row.student.name}<span class="line-detail">{row.student.matric_number}</span>
                {#each row.manual_marks as manual (manual.opened_at)}
                  <span class="line-detail manual">
                    Manual Mark {formatDateTime(manual.opened_at)}: {manual.reason ??
                      "no reason given"}
                  </span>
                {/each}
              </span>
              <span class="line-note">
                <span>{rateText(row)}</span>
                <span class="eligibility">{eligibilityText(row.exam_eligible)}</span>
              </span>
            </li>
          {/each}
        </ul>
      {/if}
    </section>
  {/each}
{/if}

<style>
  .course {
    display: grid;
    gap: 0.75rem;
    margin: 0 0 2.5rem;
  }

  .course h2,
  .course .hint {
    margin: 0;
  }

  .flag {
    margin: 0;
    padding: 0.75rem 1rem;
    border-left: 6px solid var(--red);
    background: var(--red-wash);
  }

  .line-note {
    display: grid;
    justify-items: end;
    text-align: right;
  }

  .eligibility {
    color: var(--green);
    font-weight: 600;
  }

  .short .eligibility {
    color: var(--red);
  }

  .manual {
    font-style: italic;
  }
</style>
