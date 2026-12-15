<!--
  A running Class Session: the camera scans continuously, with no button to press, and each
  Student recognised is marked Present. Closing marks everyone else Absent, for good.
-->
<script lang="ts">
  import { onDestroy, onMount } from "svelte";

  import Camera from "../components/Camera.svelte";
  import {
    ApiError,
    closeClassSession,
    errorText,
    getClassSession,
    scanFrame,
    type ClassSession,
  } from "../lib/api";
  import { countText, scanNotice, students, type ScanNotice } from "../lib/classSessions";
  import { formatDateTime, formatTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";

  let { session: start, onDone }: { session: ClassSession; onDone: () => void } = $props();

  // A pause between frames keeps the laptop free for the preview, and the queue still moves.
  const BETWEEN_FRAMES_MS = 300;
  const AFTER_ERROR_MS = 2000;

  // svelte-ignore state_referenced_locally
  let session = $state(start);
  let camera = $state<ReturnType<typeof Camera>>();
  let latest = $state<ScanNotice | null>(null);
  let confirming = $state(false);
  let busy = $state(false);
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
        } catch (error) {
          say(errorText(error), "error");
          if (error instanceof ApiError && error.status === 409) return; // closed elsewhere
          await pause(AFTER_ERROR_MS);
        }
      }
      await pause(BETWEEN_FRAMES_MS);
    }
  }

  onMount(() => void scanContinuously());
  onDestroy(() => (running = false));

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
        Students step up one at a time and look at the camera. Each one is marked as soon as they
        are recognised.
      </p>
      <p class="latest {latest?.tone ?? 'waiting'}" role="status">
        {latest?.text ?? `Waiting for the ${session.present > 0 ? "next" : "first"} Student.`}
      </p>
    </div>
  </div>
{/if}

<h2>Register</h2>
<ul class="register">
  {#each session.marks as mark (mark.student.id)}
    <li>
      <span class="line-name">
        {mark.student.name}<span class="line-detail">{mark.student.matric_number}</span>
      </span>
      <span class="line-note {mark.status ?? 'unmarked'}">
        {#if mark.status === "present"}
          Present{mark.marked_at ? `, ${formatTime(mark.marked_at)}` : ""}
        {:else if mark.status === "absent"}
          Absent
        {:else}
          Not yet
        {/if}
      </span>
    </li>
  {:else}
    <li><span class="line-name">No Students are registered on this Course</span></li>
  {/each}
</ul>

<div class="actions">
  {#if !isOpen}
    <button type="button" onclick={onDone}>Back to this laptop</button>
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

  /* What the camera last made of the Student in front of it. */
  .latest {
    margin: 0;
    padding: 1rem 1.25rem;
    border-left: 6px solid var(--rule);
    background: var(--sheet);
    font-family: var(--display);
    font-size: 1.35rem;
  }

  .latest.present {
    border-color: var(--green);
    background: var(--green-wash);
    color: var(--green-deep);
    animation: arrive 0.4s ease-out;
  }

  .latest.info {
    border-color: var(--navy);
  }

  .latest.problem {
    border-color: var(--red);
    background: var(--red-wash);
    color: var(--red-ink);
  }

  .latest.waiting {
    color: var(--muted);
  }

  @keyframes arrive {
    from {
      transform: translateY(-0.25rem);
      opacity: 0.4;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .latest.present {
      animation: none;
    }
  }

  .line-note.present {
    color: var(--green);
    font-weight: 600;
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
