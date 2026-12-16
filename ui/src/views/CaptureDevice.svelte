<!--
  The Capture Device's own screen: its Device Key, then its Capture Pack, then opening a
  Class Session for one of the Lecturer's Courses running today.
-->
<script lang="ts">
  import { onMount } from "svelte";

  import FileField from "../components/FileField.svelte";
  import PinField from "../components/PinField.svelte";
  import SelectField from "../components/SelectField.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    closedClassSessions,
    errorText,
    getThisDevice,
    installDeviceKey,
    loadCapturePack,
    offeredCourses,
    openClassSession,
    type ClassSession,
    type ClosedClassSession,
    type OfferedCourse,
    type ThisDevice,
  } from "../lib/api";
  import { students } from "../lib/classSessions";
  import { formatDateTime } from "../lib/dates";
  import { toBase64 } from "../lib/devices";
  import { say } from "../lib/notice.svelte";
  import { handoverText, saveSessionFile } from "../lib/sessionFiles";

  let { onOpen }: { onOpen: (session: ClassSession) => void } = $props();

  let device = $state<ThisDevice | null>(null);
  let offered = $state<OfferedCourse[]>([]);
  let chosen = $state<number | undefined>();
  const chosenCourse = $derived(chosen === undefined ? undefined : offered[chosen]);

  /** The Course timetabled now, or the only Course there is. */
  function preselected(courses: OfferedCourse[]): number | undefined {
    const now = courses.findIndex((c) => c.timetabled_now);
    if (now >= 0) return now;
    return courses.length === 1 ? 0 : undefined;
  }
  let pin = $state("");
  let loaded = $state(false);
  let keyFile = $state<File | null>(null);
  let code = $state("");
  let packFile = $state<File | null>(null);
  let busy = $state(false);
  let closed = $state<ClosedClassSession[]>([]);
  /** The Session File saved last, and which Class Session it holds. */
  let saved = $state<{ id: number; name: string } | null>(null);

  const refresh = () =>
    getThisDevice()
      .then(async (d) => {
        device = d;
        loaded = true;
        // On its own: the laptop's details still show if its pack can't be opened.
        offered = d?.capture_pack ? await offeredCourses() : [];
        chosen = preselected(offered);
        closed = d ? await closedClassSessions() : [];
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  async function save(session: ClosedClassSession): Promise<void> {
    busy = true;
    try {
      saved = { id: session.id, name: await saveSessionFile(session.id) };
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  async function open(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const course = chosen === undefined ? undefined : offered[chosen];
    if (!course) return;
    busy = true;
    try {
      const session = await openClassSession(course.semester.id, course.course.id, pin);
      say("");
      onOpen(session);
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      pin = "";
      busy = false;
    }
  }

  onMount(refresh);

  async function run(event: SubmitEvent, action: () => Promise<string>): Promise<void> {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    busy = true;
    try {
      say(await action());
      form.reset();
      keyFile = packFile = null;
      await refresh();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  const install = (event: SubmitEvent) =>
    run(event, async () => {
      if (!keyFile) throw new Error("Choose the Device Key File from the USB stick.");
      const bytes = new Uint8Array(await keyFile.arrayBuffer());
      const { device_name } = await installDeviceKey(toBase64(bytes), code);
      code = "";
      return `Device Key installed: this laptop is ${device_name}. Delete the key file from the USB stick, then load a Capture Pack.`;
    });

  const loadPack = (event: SubmitEvent) =>
    run(event, async () => {
      if (!packFile) throw new Error("Choose the Capture Pack file from the USB stick.");
      const pack = await loadCapturePack(packFile);
      return `Capture Pack ${pack.version} loaded.`;
    });
</script>

{#if !loaded}
  <p class="lede">Opening this laptop's records…</p>
{:else if device === null}
  <h1>Install the Device Key</h1>
  <p class="lede">
    The HOD registers this laptop on the Central PC, which saves a Device Key File and shows a Key
    Code once. The key lets this laptop open its Capture Packs and sign its Session Files.
  </p>
  <form class="entry" onsubmit={install}>
    <FileField id="key-file" label="Device Key File" accept=".nkfikey" bind:file={keyFile} />
    <TextField
      id="key-code"
      label="Key Code"
      placeholder="ABCD-2345"
      autocapitalize="characters"
      spellcheck={false}
      bind:value={code}
    />
    <div class="actions">
      <button type="submit" disabled={busy}>Install Device Key</button>
    </div>
  </form>
{:else}
  {@const pack = device.capture_pack}
  <h1>{device.device_name}</h1>
  <p class="lede">{device.lecturer.name}'s Capture Device.</p>

  {#if pack}
    <form class="open-session" onsubmit={open} autocomplete="off">
      <h2>Open a Class Session</h2>
      {#if pack.courses.length === 0}
        <p class="empty">
          This Capture Pack holds no Courses for {device.lecturer.name}, so there's nothing to open.
          On the Central PC, the HOD gives {device.lecturer.name} a Course in a Semester that hasn't ended,
          registers its Students, then saves a new Capture Pack. Load it below.
        </p>
      {:else if offered.length === 0}
        <p class="empty">
          None of {device.lecturer.name}'s Courses runs today. A Course is offered from its
          Semester's first day to its last.
        </p>
      {:else}
        <p class="hint">Students then step up to the camera one at a time.</p>
        <SelectField
          id="session-course"
          label="Course"
          placeholder="Choose the Course"
          options={offered.map((o, i) => ({
            value: i,
            label:
              `${o.course.code} ${o.course.title}, ${o.semester.name} (${students(o.students)})` +
              (o.timetabled_now ? ", timetabled now" : ""),
          }))}
          bind:value={chosen}
        />
        {#if chosenCourse && chosenCourse.lecture_slots.length > 0 && !chosenCourse.timetabled_now}
          <p class="hint">
            {chosenCourse.course.code} isn't timetabled now, so this opens as a make-up Class Session,
            outside the Timetable.
          </p>
        {/if}
        <PinField id="session-pin" label="Your Lecturer PIN" bind:value={pin} />
        <div class="actions">
          <button type="submit" disabled={busy || chosen === undefined}>Open Class Session</button>
        </div>
      {/if}
    </form>
  {/if}

  {#if closed.length > 0}
    <h2 class="closed-heading">Closed Class Sessions</h2>
    <p class="hint">
      Save each one as a Session File and hand it to the HOD. It counts once it's imported on the
      Central PC.
    </p>
    <ul class="register">
      {#each closed as session (session.id)}
        {@const when = `${session.course.code}, ${formatDateTime(session.opened_at)}`}
        <li class="row">
          <span class="line-name">
            {session.course.code}
            {session.course.title}<span class="line-detail">
              {formatDateTime(session.opened_at)}, {session.present} of {session.expected} Present
            </span>
          </span>
          <button
            type="button"
            disabled={busy}
            aria-label={`Save the Session File of ${when}`}
            onclick={() => save(session)}
          >
            Save Session File
          </button>
        </li>
        {#if saved?.id === session.id}
          <li class="saved"><p class="hint" role="status">{handoverText(saved.name)}</p></li>
        {/if}
      {/each}
    </ul>
  {/if}

  <h2 class="pack-heading">Capture Pack</h2>
  {#if pack}
    <p class="hint">
      Pack {pack.version}, saved on the Central PC {formatDateTime(pack.built_at)}.
      {pack.enrolled} of {pack.students} Students have enrolled faces.
    </p>
    <ul class="register">
      {#each pack.courses as course (`${course.semester} ${course.code}`)}
        <li>
          <span class="line-name">
            {course.code}
            {course.title}<span class="line-detail">{course.semester}</span>
          </span>
          <span class="line-note">{students(course.students)}</span>
        </li>
      {:else}
        <li><span class="line-name">No Courses assigned to {device.lecturer.name}</span></li>
      {/each}
    </ul>
  {:else}
    <p class="empty">No Capture Pack yet. Load the one the HOD saved for this laptop.</p>
  {/if}

  <form class="entry" onsubmit={loadPack}>
    <h2>{pack ? "Load a newer Capture Pack" : "Load the Capture Pack"}</h2>
    <p class="hint">A newer pack replaces the one loaded, with new Students and registrations.</p>
    <FileField id="pack-file" label="Capture Pack file" accept=".nkfipack" bind:file={packFile} />
    <div class="actions"><button type="submit" disabled={busy}>Load Capture Pack</button></div>
  </form>
{/if}

<style>
  /* Stacked like the PIN screens: the Course, then the boxed PIN beneath it. */
  .open-session {
    display: grid;
    gap: 1rem;
    max-width: 36rem;
    margin: 2rem 0 0;
  }

  .open-session .actions {
    margin-top: 0.5rem;
  }

  .pack-heading,
  .closed-heading {
    margin-top: 2.5rem;
  }

  .saved .hint {
    margin: 0;
    padding: 0.5rem 0;
  }
</style>
