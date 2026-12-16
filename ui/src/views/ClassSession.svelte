<!--
  A running Class Session: the camera scans continuously, with no button to press, and each
  Student recognised is marked Present. An uncertain match pauses scanning until the Lecturer
  says who it is; a Student the camera can't recognise gets a Manual Mark. Closing marks
  everyone else Absent, for good.
-->
<script lang="ts">
  import { onDestroy, onMount } from "svelte";

  import Camera from "../components/Camera.svelte";
  import MatchConfirmation from "../components/MatchConfirmation.svelte";
  import PinField from "../components/PinField.svelte";
  import ScanPrompt from "../components/ScanPrompt.svelte";
  import {
    ApiError,
    closeClassSession,
    confirmMatch,
    errorText,
    getClassSession,
    rejectMatch,
    scanFrame,
    setManualMark,
    type Candidate,
    type ClassSession,
    type MarkedStudent,
  } from "../lib/api";
  import { countText, scanNotice, students, type ScanNotice } from "../lib/classSessions";
  import { formatDateTime, formatTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";
  import { handoverText, saveSessionFile } from "../lib/sessionFiles";

  let { session: start, onDone }: { session: ClassSession; onDone: () => void } = $props();

  // A pause between frames keeps the laptop free for the preview, and the queue still moves.
  // A shorter one during a Liveness Check catches the head at the height of its turn.
  const BETWEEN_FRAMES_MS = 300;
  const DURING_LIVENESS_CHECK_MS = 80;
  const AFTER_ERROR_MS = 2000;

  // svelte-ignore state_referenced_locally
  let session = $state(start);
  let camera = $state<ReturnType<typeof Camera>>();
  let latest = $state<ScanNotice | null>(null);
  let confirming = $state(false);
  let busy = $state(false);
  // An uncertain match waiting for the Lecturer: scanning pauses until they choose.
  // svelte-ignore state_referenced_locally
  let uncertain = $state<Candidate[] | null>(
    start.uncertain_match.length ? start.uncertain_match : null,
  );
  // The Student being given a Manual Mark, with the reason and PIN typed for it.
  let marking = $state<MarkedStudent | null>(null);
  let reason = $state("");
  let pin = $state("");
  let running = true;
  let looping = false; // a scanning loop is going: never start a second

  const isOpen = $derived(session.closed_at === null);
  const unmarked = $derived(session.marks.filter((m) => m.status === null).length);

  const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

  /** Send the camera's picture, wait for the answer, pause, repeat: never two at once. */
  async function scanContinuously(): Promise<void> {
    if (looping) return;
    looping = true;
    try {
      await scanUntilStopped();
    } finally {
      looping = false;
    }
  }

  async function scanUntilStopped(): Promise<void> {
    while (running && session.closed_at === null) {
      if (uncertain) {
        await pause(BETWEEN_FRAMES_MS);
        continue;
      }
      let livenessUnderway = false;
      const frame = await camera?.frame();
      if (frame && running) {
        try {
          const scan = await scanFrame(session.id, frame);
          if (scan.result === "marked") {
            // The register shows the time the laptop recorded, not this browser's.
            session = await getClassSession(session.id);
          }
          session.present = scan.present;
          session.expected = scan.expected;
          latest = scanNotice(scan) ?? latest;
          if (scan.result === "needs_confirmation") uncertain = scan.candidates;
          livenessUnderway = scan.result === "checking_liveness";
        } catch (error) {
          say(errorText(error), "error");
          if (error instanceof ApiError && error.status === 409) return; // closed elsewhere
          await pause(AFTER_ERROR_MS);
        }
      }
      await pause(livenessUnderway ? DURING_LIVENESS_CHECK_MS : BETWEEN_FRAMES_MS);
    }
  }

  onMount(() => void scanContinuously());
  onDestroy(() => (running = false));

  async function choose(student: Candidate): Promise<void> {
    busy = true;
    try {
      const scan = await confirmMatch(session.id, student.id);
      session = await getClassSession(session.id);
      latest = scanNotice(scan) ?? latest;
      uncertain = null;
    } catch (error) {
      say(errorText(error), "error");
      // Nothing to confirm any more (or closed): carry on scanning.
      if (error instanceof ApiError && error.status === 409) uncertain = null;
    } finally {
      busy = false;
    }
  }

  async function none(): Promise<void> {
    busy = true;
    try {
      await rejectMatch(session.id);
      uncertain = null;
      latest = {
        text: "Not marked. Look at the camera again, or see the Lecturer.",
        tone: "problem",
      };
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  function startManualMark(student: MarkedStudent): void {
    marking = student;
    reason = "";
    pin = "";
  }

  async function saveManualMark(event: SubmitEvent, student: MarkedStudent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      session = await setManualMark(session.id, student.id, reason, pin);
      marking = null;
      say(`${student.name} is marked Present by hand.`);
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      pin = "";
      busy = false;
    }
  }

  /** The Session File saved for this Class Session, once saved. */
  let saved = $state<string | null>(null);

  async function save(): Promise<void> {
    busy = true;
    try {
      saved = await saveSessionFile(session.id);
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  async function close(): Promise<void> {
    busy = true;
    try {
      running = false;
      session = await closeClassSession(session.id);
      confirming = false;
      latest = null;
      say(`${session.course.code} is closed: ${countText(session.present, session.expected)}.`);
    } catch (error) {
      say(errorText(error), "error");
      running = true;
      void scanContinuously();
    } finally {
      busy = false;
    }
  }
</script>

<h1>{session.course.code} {session.course.title}</h1>
<p class="lede">
  {session.lecturer.name}, {session.semester.name}. Opened {formatDateTime(session.opened_at)}.
</p>
{#if session.outside_timetable}
  <p class="hint">
    A make-up Class Session, outside the Timetable: the HOD sees it marked so once it reaches the
    Central PC.
  </p>
{/if}
{#if session.closed_at}
  <p class="hint">
    Closed {formatDateTime(session.closed_at)}. It can't be changed on this laptop.
  </p>
{/if}

<p class="count" aria-live="polite">{countText(session.present, session.expected)}</p>

{#if isOpen}
  <div class="scanning">
    <Camera bind:this={camera} />
    <div class="side">
      <p class="hint">
        Students step up one at a time, look at the camera, turn their head to one side and look
        back. That shows the camera a live face, not a photo. Each one is marked as soon as they are
        recognised.
      </p>
      <ScanPrompt
        notice={latest}
        waiting={`Waiting for the ${session.present > 0 ? "next" : "first"} Student.`}
      />
      {#if uncertain}
        <MatchConfirmation candidates={uncertain} {busy} onChoose={choose} onNone={none} />
      {/if}
    </div>
  </div>
{/if}

<h2>Register</h2>
<ul class="register">
  {#each session.marks as mark (mark.student.id)}
    <li class="row">
      <span class="line-name">
        {mark.student.name}<span class="line-detail">{mark.student.matric_number}</span>
      </span>
      <span class="line-note {mark.status ?? 'unmarked'}">
        {#if mark.status === "present"}
          Present{mark.marked_at ? `, ${formatTime(mark.marked_at)}` : ""}
          {#if mark.method === "manual"}
            <span class="how">Manual Mark: {mark.reason}</span>
          {:else if mark.method === "confirmed"}
            <span class="how">confirmed by you</span>
          {/if}
        {:else if mark.status === "absent"}
          Absent
        {:else}
          Not yet
          {#if isOpen && marking?.id !== mark.student.id}
            <button
              type="button"
              class="quiet"
              aria-label={`Mark ${mark.student.name} Present by hand`}
              onclick={() => startManualMark(mark.student)}
              disabled={busy}
            >
              Mark Present by hand
            </button>
          {/if}
        {/if}
      </span>
      {#if isOpen && marking?.id === mark.student.id}
        {@const student = mark.student}
        <form class="manual" onsubmit={(event) => saveManualMark(event, student)}>
          <div class="field">
            <label for="manual-reason">Why {student.name} needs a Manual Mark</label>
            <input
              id="manual-reason"
              bind:value={reason}
              maxlength="200"
              placeholder="The camera didn't recognise them in the dim hall"
              autocomplete="off"
              required
            />
          </div>
          <div class="field">
            <PinField id="manual-pin" label="Your Lecturer PIN" bind:value={pin} />
          </div>
          <div class="actions">
            <button type="submit" disabled={busy || !reason.trim() || pin.length < 4}>
              Mark {student.name} Present
            </button>
            <button type="button" class="quiet" onclick={() => (marking = null)} disabled={busy}>
              Cancel
            </button>
          </div>
        </form>
      {/if}
    </li>
  {:else}
    <li><span class="line-name">No Students are registered on this Course</span></li>
  {/each}
</ul>

<div class="actions">
  {#if !isOpen}
    <button type="button" onclick={save} disabled={busy}>Save Session File</button>
    <button type="button" class="quiet" onclick={onDone}>Back to this laptop</button>
    {#if saved}
      <p class="hint saved" role="status">{handoverText(saved)}</p>
    {/if}
  {:else if confirming}
    <p class="hint confirm">
      Closing marks {students(unmarked)} Absent. A closed Class Session can't be opened again on this
      laptop.
    </p>
    <button type="button" class="danger" onclick={close} disabled={busy}>
      Close and mark {students(unmarked)} Absent
    </button>
    <button type="button" class="quiet" onclick={() => (confirming = false)} disabled={busy}>
      Keep scanning
    </button>
  {:else}
    <button type="button" class="quiet" onclick={() => (confirming = true)}>
      Close Class Session
    </button>
  {/if}
</div>

<style>
  .count {
    margin: 0 0 1.5rem;
    color: var(--navy);
    font-family: var(--display);
    font-size: 1.75rem;
    font-weight: 600;
  }

  .scanning {
    display: grid;
    grid-template-columns: minmax(0, 36rem) minmax(14rem, 1fr);
    gap: 1.5rem;
    align-items: start;
    margin-bottom: 2rem;
  }

  @media (max-width: 52rem) {
    .scanning {
      grid-template-columns: 1fr;
    }
  }

  .side {
    display: grid;
    gap: 1rem;
  }

  .side .hint {
    margin: 0;
  }

  .line-note.present {
    color: var(--green);
    font-weight: 600;
  }

  .row {
    flex-wrap: wrap;
  }

  .how {
    display: block;
    color: var(--muted);
    font-weight: 400;
    font-size: 0.9rem;
  }

  .manual {
    display: grid;
    flex-basis: 100%;
    gap: 1rem;
    padding: 1rem 0 0.5rem;
  }

  .manual .actions {
    margin: 0;
  }

  .line-note.absent {
    color: var(--red);
    font-weight: 600;
  }

  .confirm {
    flex-basis: 100%;
    margin: 0;
  }

  button.danger {
    background: var(--red);
  }

  button.danger:hover {
    background: var(--red-ink);
  }
</style>
