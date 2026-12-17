<!--
  On the Central PC: one Class Session in the master record, to fix. The HOD corrects a mark
  with a reason, finishes a lecture on its paper sheet, or voids a Class Session opened by
  mistake. Every Correction stays in the history below.
-->
<script lang="ts">
  import { onMount } from "svelte";

  import SheetDownloads from "../components/SheetDownloads.svelte";
  import StudentChecklist from "../components/StudentChecklist.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    correctMark,
    errorText,
    finishOnPaper,
    getClassSessionSheet,
    getHeldClassSession,
    voidClassSession,
    type HeldClassSession,
    type MarkStatus,
  } from "../lib/api";
  import { correctionText, statusText } from "../lib/corrections";
  import { formatDateTime, formatTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";
  import { paperDuplicateText, timingFlagText } from "../lib/sessionFiles";

  type Props = { sessionId: number; onBack: () => void };

  let { sessionId, onBack }: Props = $props();

  let session = $state<HeldClassSession | null>(null);
  /** The Student whose mark the HOD is correcting. */
  let correcting = $state<number | null>(null);
  let correctionReason = $state("");
  let paperPresent = $state<number[]>([]);
  let paperReason = $state("");
  let voidReason = $state("");
  let busy = $state(false);

  const absent = $derived(session?.marks.filter((m) => m.status === "absent") ?? []);
  const METHODS = { matched: "scanned", confirmed: "confirmed by the Lecturer", manual: "manual" };

  const load = async () => {
    session = await getHeldClassSession(sessionId);
  };

  onMount(() => {
    load().catch((error: unknown) => say(errorText(error), "error"));
  });

  async function act(work: () => Promise<string>): Promise<void> {
    busy = true;
    try {
      const done = await work();
      await load();
      say(done);
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  function startCorrecting(studentId: number): void {
    correcting = studentId;
    correctionReason = "";
  }

  const correct = (event: SubmitEvent, studentId: number, status: MarkStatus) => {
    event.preventDefault();
    return act(async () => {
      const made = await correctMark(sessionId, studentId, status, correctionReason);
      correcting = null;
      return `${made.student.name} is now ${statusText(made.status)}. The Correction is kept below.`;
    });
  };

  const finish = (event: SubmitEvent) => {
    event.preventDefault();
    return act(async () => {
      await finishOnPaper(sessionId, paperPresent, paperReason);
      const count = paperPresent.length;
      paperPresent = [];
      return `Paper sheet typed in: ${count === 1 ? "1 Student" : `${count} Students`} marked Present by hand.`;
    });
  };

  const cancel = (event: SubmitEvent) => {
    event.preventDefault();
    return act(async () => {
      await voidClassSession(sessionId, voidReason);
      return "Class Session voided. It counts toward no one's Attendance Rate.";
    });
  };
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to Class Sessions</button>
{#if session}
  <h1>{session.course.code} {session.course.title}</h1>
  <p class="lede">
    {session.lecturer.name}{session.capture_device ? ` on ${session.capture_device.name}` : ""},
    {session.semester.name}. Opened {formatDateTime(session.opened_at)}, closed {formatTime(
      session.closed_at,
    )}. {session.present} of {session.expected} Students Present.
  </p>
  <div class="actions sheets">
    <SheetDownloads download={(format) => getClassSessionSheet(sessionId, format)} />
  </div>

  {#if session.void}
    <p class="flag" role="note">
      Void since {formatDateTime(session.void.voided_at)}: {session.void.reason}. It counts toward
      no one's Attendance Rate and takes no changes.
    </p>
  {/if}
  {#if session.outside_timetable}
    <p class="paper" role="note">
      A make-up Class Session, outside the Timetable: the Lecturer opened it at no Lecture Slot of
      {session.course.code}. It counts like any other.
    </p>
  {/if}
  {#if session.paper}
    <p class="paper" role="note">
      A Paper Class Session: {session.paper_reason}. Students marked Present from the sheet are
      Manual Marks.
    </p>
  {/if}
  {#each session.timing_flags as flag (flag)}
    <p class="flag" role="note">Timing flagged: {timingFlagText(flag)}</p>
  {/each}
  {#if session.paper_duplicate_of}
    <p class="flag" role="note">
      Paper Duplicate: {paperDuplicateText(session.paper_duplicate_of)}
    </p>
  {/if}

  <ul class="register">
    {#each session.marks as mark (mark.student.id)}
      <li class="row">
        <span class="line-name">
          {mark.student.name}<span class="line-detail">
            {mark.student.matric_number}{mark.method === "manual" && mark.reason
              ? `, ${mark.on_paper ? "on paper" : "manual"}: ${mark.reason}`
              : ""}
          </span>
        </span>
        <span class="line-note" class:absent={mark.status === "absent"}>
          {#if mark.status === "present"}
            Present{mark.method ? `, ${mark.on_paper ? "on paper" : METHODS[mark.method]}` : ""}
          {:else}
            Absent
          {/if}
        </span>
        {#if !session.void && correcting !== mark.student.id}
          <button type="button" onclick={() => startCorrecting(mark.student.id)}>Correct</button>
        {/if}
        {#if correcting === mark.student.id}
          {@const to = mark.status === "present" ? "absent" : "present"}
          <form class="change" onsubmit={(event) => correct(event, mark.student.id, to)}>
            <TextField
              id="correction-reason"
              label="Reason for the Correction"
              placeholder={to === "present" ? "Signed in late" : "Left after ten minutes"}
              bind:value={correctionReason}
            />
            <div class="change-actions">
              <button type="submit" disabled={busy}>Mark {statusText(to)}</button>
              <button type="button" class="quiet" onclick={() => (correcting = null)}>
                Cancel
              </button>
            </div>
          </form>
        {/if}
      </li>
    {/each}
  </ul>

  <section class="history" aria-labelledby="history-title">
    <h2 id="history-title">Corrections</h2>
    {#if session.corrections.length === 0}
      <p class="empty">No Corrections. Each one made is kept here for good.</p>
    {:else}
      <ul class="register">
        {#each session.corrections as c (c.id)}
          <li>
            <span class="line-name">
              {c.student.name}<span class="line-detail">{correctionText(c)}</span>
            </span>
            <span class="line-note">{formatDateTime(c.corrected_at)}</span>
          </li>
        {/each}
      </ul>
    {/if}
  </section>

  {#if !session.void && !session.paper && session.capture_device && absent.length > 0}
    <form class="entry" aria-labelledby="finish-title" onsubmit={finish}>
      <h2 id="finish-title">Finish on paper</h2>
      <p class="hint">
        If the laptop failed part-way and the Lecturer finished on a paper sheet, tick the Students
        it shows Present. The marks already scanned stay; those ticked become Manual Marks.
      </p>
      <StudentChecklist
        legend="Present on the paper sheet"
        students={absent.map((m) => m.student)}
        bind:chosen={paperPresent}
      />
      <TextField
        id="paper-reason"
        label="Why the laptop stopped"
        placeholder="Battery died mid-lecture"
        bind:value={paperReason}
      />
      <div class="actions">
        <button type="submit" disabled={busy}>Type in paper sheet</button>
      </div>
    </form>
  {/if}

  {#if !session.void}
    <form class="entry" aria-labelledby="void-title" onsubmit={cancel}>
      <h2 id="void-title">Void this Class Session</h2>
      <p class="hint">
        Only for a Class Session opened by mistake. It stays on record but counts toward no one's
        Attendance Rate, and can't be undone.
      </p>
      <TextField
        id="void-reason"
        label="Why it was opened by mistake"
        placeholder="Opened twice for the same lecture"
        bind:value={voidReason}
      />
      <div class="actions">
        <button type="submit" class="danger" disabled={busy}>Void Class Session</button>
      </div>
    </form>
  {/if}
{/if}

<style>
  .sheets {
    margin: 0 0 1.5rem;
  }

  .flag,
  .paper {
    margin: 0 0 1rem;
  }

  .paper {
    padding: 0.75rem 1rem;
    border-left: 6px solid var(--navy);
    background: var(--sheet);
  }

  .register li.row {
    flex-wrap: wrap;
  }

  .row .line-name {
    flex: 1;
  }

  .absent {
    color: var(--red);
  }

  .change {
    display: flex;
    flex-basis: 100%;
    flex-wrap: wrap;
    align-items: end;
    gap: 0.75rem 1rem;
    padding: 0.5rem 0 0.75rem;
  }

  .change :global(.field) {
    flex: 1 1 16rem;
  }

  .change-actions {
    display: flex;
    gap: 0.5rem;
  }

  .register li.row .change-actions button[type="submit"] {
    background: var(--green);
    color: #fff;
  }

  .history {
    margin: 2.5rem 0 0;
  }

  .history h2 {
    margin: 0 0 0.75rem;
  }
</style>
