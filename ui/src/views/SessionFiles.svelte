<!--
  On the Central PC: import the Session Files Lecturers bring from their laptops, and see which
  closed Class Sessions are still to come.
-->
<script lang="ts">
  import { onMount } from "svelte";

  import FileField from "../components/FileField.svelte";
  import {
    awaitedSessionFiles,
    errorText,
    importSessionFile,
    type AwaitedHandover,
    type ImportedClassSession,
  } from "../lib/api";
  import { formatDateTime, formatTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";
  import { importedMessage, timingFlagText } from "../lib/sessionFiles";

  let { onBack }: { onBack: () => void } = $props();

  let awaited = $state<AwaitedHandover[]>([]);
  let file = $state<File | null>(null);
  let busy = $state(false);
  /** The Class Session the last Session File held. */
  let last = $state<ImportedClassSession | null>(null);

  const load = () =>
    awaitedSessionFiles()
      .then((a) => (awaited = a))
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function importFile(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    busy = true;
    try {
      if (!file) throw new Error("Choose the Session File the Lecturer brought.");
      const result = await importSessionFile(file);
      last = result.class_session;
      const message = importedMessage(result);
      say(message.text, message.kind);
      form.reset();
      file = null;
      await load();
    } catch (error) {
      last = null;
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  const METHODS = { matched: "scanned", confirmed: "confirmed by the Lecturer", manual: "manual" };
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Session Files</h1>
<p class="lede">
  Each Class Session closed on a Lecturer's laptop comes here as a Session File, by USB stick or
  WhatsApp Desktop. Only once it's imported does it count.
</p>

<form class="entry" onsubmit={importFile}>
  <h2>Import a Session File</h2>
  <p class="hint">Importing the same file twice changes nothing.</p>
  <FileField id="session-file" label="Session File" accept=".nkfisession" bind:file />
  <div class="actions">
    <button type="submit" disabled={busy}>Import Session File</button>
  </div>
</form>

{#if last}
  <section class="imported" aria-labelledby="imported-title">
    <h2 id="imported-title">
      {last.course.code}
      {last.course.title}
    </h2>
    <p class="hint">
      {last.lecturer.name} on {last.capture_device.name}, {last.semester.name}. Opened {formatDateTime(
        last.opened_at,
      )}, closed {formatTime(last.closed_at)}. {last.present} of {last.expected} Students Present.
      {#if last.outside_timetable}A make-up Class Session, outside the Timetable.{/if}
    </p>
    {#each last.timing_flags as flag (flag)}
      <p class="flag" role="note">Timing flagged: {timingFlagText(flag)}</p>
    {/each}
    <ul class="register">
      {#each last.marks as mark (mark.student.id)}
        <li>
          <span class="line-name">
            {mark.student.name}<span class="line-detail">
              {mark.student.matric_number}{mark.method === "manual" && mark.reason
                ? `, manual: ${mark.reason}`
                : ""}
            </span>
          </span>
          <span class="line-note" class:absent={mark.status === "absent"}>
            {#if mark.status === "present"}
              Present {formatTime(mark.marked_at)}{mark.method && mark.method !== "matched"
                ? `, ${METHODS[mark.method]}`
                : ""}
            {:else}
              Absent
            {/if}
          </span>
        </li>
      {/each}
    </ul>
  </section>
{/if}

<h2 class="awaited-heading">Not handed over yet</h2>
<p class="hint">
  Each Session File also lists the Class Sessions closed before it on the same laptop, so the ones
  still to come show here once a later one is imported.
</p>
{#if awaited.length === 0}
  <p class="empty">Every Class Session the laptops have told us about is imported.</p>
{:else}
  <ul class="register">
    {#each awaited as handover (handover.capture_device.id)}
      {#each handover.class_sessions as session (session.opened_at)}
        <li>
          <span class="line-name">
            {session.course.code}
            {session.course.title}<span class="line-detail">
              {handover.lecturer.name} on {handover.capture_device.name}
            </span>
          </span>
          <span class="line-note">Closed {formatDateTime(session.closed_at)}</span>
        </li>
      {/each}
    {/each}
  </ul>
{/if}

<style>
  .imported {
    display: grid;
    gap: 0.75rem;
    margin: 2rem 0 0;
  }

  .imported h2,
  .imported .hint {
    margin: 0;
  }

  .flag {
    margin: 0;
    padding: 0.75rem 1rem;
    border-left: 6px solid var(--red);
    background: var(--red-wash);
  }

  .absent {
    color: var(--red);
  }

  .awaited-heading {
    margin-top: 2.5rem;
  }
</style>
