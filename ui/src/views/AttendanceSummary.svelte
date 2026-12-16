<!--
  On the Central PC: a Semester's Attendance Rates and Exam Eligibility, Course by Course,
  counted from the Class Sessions on record so far, imported or typed in from paper.
-->
<script lang="ts">
  import { onMount } from "svelte";

  import SheetDownloads from "../components/SheetDownloads.svelte";
  import {
    errorText,
    getAttendanceSummary,
    getSemesterSummarySheet,
    type AttendanceSummary,
    type CourseAttendance,
    type Semester,
  } from "../lib/api";
  import { correctionText } from "../lib/corrections";
  import { formatDateTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";
  import { eligibilityText, rateText } from "../lib/reports";
  import { timingFlagsText } from "../lib/sessionFiles";

  type Props = { semester: Semester; onFix: () => void; onBack: () => void };

  let { semester, onFix, onBack }: Props = $props();

  let summary = $state<AttendanceSummary | null>(null);

  onMount(() => {
    getAttendanceSummary(semester.id)
      .then((found) => (summary = found))
      .catch((error: unknown) => say(errorText(error), "error"));
  });

  function courseSummaryText(course: CourseAttendance): string {
    const sessions =
      course.class_sessions === 1 ? "1 Class Session" : `${course.class_sessions} Class Sessions`;
    if (course.students.length === 0) return `${sessions} on record.`;
    const short = course.students.filter((s) => s.exam_eligible === false).length;
    return `${sessions} on record. ${short} of ${course.students.length} Students not eligible.`;
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to Attendance</button>
<h1>{semester.name}</h1>
<p class="lede">
  A Student's Attendance Rate counts the Class Sessions on record since the day of their Course
  Registration. Exam Eligibility needs 75%.
</p>
<div class="actions top">
  <button type="button" onclick={onFix}>Correct, void or type in Class Sessions</button>
  <SheetDownloads download={(format) => getSemesterSummarySheet(semester.id, format)} />
</div>

{#snippet courseAttendance(attendance: CourseAttendance, key: string, taughtBy: string | null)}
  <section class="course" aria-labelledby={key}>
    <h2 id={key}>
      {attendance.course.code}
      {attendance.course.title}
    </h2>
    {#if taughtBy}<p class="hint">{taughtBy}</p>{/if}
    <p class="hint">{courseSummaryText(attendance)}</p>
    {#each attendance.flagged_class_sessions as flagged (flagged.id)}
      <p class="flag" role="note">
        Timing flagged, the Class Session of {formatDateTime(flagged.opened_at)}: {timingFlagsText(
          flagged.timing_flags,
        )}
      </p>
    {/each}
    {#each attendance.paper_duplicates as duplicate (duplicate.id)}
      <p class="flag" role="note">
        Paper Duplicate, the Class Session of {formatDateTime(duplicate.opened_at)}: its paper sheet
        was also typed in alone, as the Class Session of {formatDateTime(
          duplicate.paper_class_session.opened_at,
        )}. The lecture counts twice until you void one of them.
      </p>
    {/each}
    {#each attendance.void_class_sessions as voided (voided.id)}
      <p class="void" role="note">
        Void, the Class Session of {formatDateTime(voided.opened_at)}: {voided.reason}. It counts
        for no one.
      </p>
    {/each}
    {#each attendance.paper_class_sessions as paper (paper.id)}
      <p class="paper" role="note">
        On paper, the Class Session of {formatDateTime(paper.opened_at)}: {paper.reason}.
      </p>
    {/each}
    {#if attendance.students.length === 0}
      <p class="empty">No Students registered on {attendance.course.code}.</p>
    {:else}
      <ul class="register">
        {#each attendance.students as row (row.student.id)}
          <li
            class:short={row.exam_eligible === false}
            class:undecided={row.exam_eligible === null}
          >
            <span class="line-name">
              {row.student.name}<span class="line-detail">{row.student.matric_number}</span>
              {#each row.manual_marks as manual (manual.opened_at)}
                <span class="line-detail manual">
                  {manual.paper ? "Manual Mark on paper" : "Manual Mark"}
                  {formatDateTime(manual.opened_at)}: {manual.reason ?? "no reason given"}
                </span>
              {/each}
              {#each row.corrections as correction (correction.corrected_at)}
                <span class="line-detail corrected">
                  Corrected {formatDateTime(correction.opened_at)}, {correctionText(
                    correction,
                  )}{correction.void ? " (Class Session voided since)" : ""}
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
{/snippet}

{#if summary}
  {#if summary.courses.length === 0}
    <p class="empty">This Semester runs no Courses yet. Add them under Semesters.</p>
  {/if}
  {#each summary.courses as attendance (attendance.course.id)}
    {@render courseAttendance(attendance, `course-${attendance.course.id}`, null)}
  {/each}

  {#if summary.taught_by_others.length > 0}
    <h2 class="others-heading">Your Students on other Departments' Courses</h2>
    <p class="hint">
      Courses other Departments teach your Students in Semesters alongside this one. Only your own
      Students show.
    </p>
    {#each summary.taught_by_others as other (`${other.semester.id}-${other.course.id}`)}
      {@render courseAttendance(
        other,
        `taught-${other.semester.id}-${other.course.id}`,
        `Taught by ${other.department.name} in ${other.semester.name}.`,
      )}
    {/each}
  {/if}
{/if}

<style>
  .others-heading {
    margin: 1rem 0 0.25rem;
  }

  .others-heading + .hint {
    margin: 0 0 1.5rem;
  }
  .course {
    display: grid;
    gap: 0.75rem;
    margin: 0 0 2.5rem;
  }

  .course h2,
  .course .hint {
    margin: 0;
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

  .undecided .eligibility {
    color: var(--muted);
    font-weight: 400;
  }

  .manual {
    font-style: italic;
  }

  .corrected {
    color: var(--red-ink);
  }

  .top {
    margin: -1rem 0 2rem;
  }

  .void,
  .paper {
    margin: 0;
    padding: 0.75rem 1rem;
    border-left: 6px solid var(--navy);
    background: var(--sheet);
  }
</style>
