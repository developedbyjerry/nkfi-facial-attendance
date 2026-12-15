<script lang="ts">
  import { onMount } from "svelte";

  import KeyCode from "../components/KeyCode.svelte";
  import SelectField from "../components/SelectField.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    buildCapturePack,
    errorText,
    listCaptureDevices,
    listLecturers,
    registerCaptureDevice,
    revokeCaptureDevice,
    type CaptureDevice,
    type Lecturer,
    type Registration,
  } from "../lib/api";
  import { formatDateTime } from "../lib/dates";
  import { fileFor, fromBase64, packSavedMessage, saveFile } from "../lib/devices";
  import { say } from "../lib/notice.svelte";

  let { onBack }: { onBack: () => void } = $props();

  let devices = $state<CaptureDevice[]>([]);
  let lecturers = $state<Lecturer[]>([]);
  let lecturerId = $state<number>();
  let name = $state("");
  let busy = $state(false);
  /** The registration just made: its Key Code is shown this once. */
  let registered = $state<Registration | null>(null);
  let revoking = $state<CaptureDevice | null>(null);

  const load = () =>
    Promise.all([listCaptureDevices(), listLecturers()])
      .then(([d, l]) => {
        devices = d;
        lecturers = l;
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function run(action: () => Promise<void>): Promise<void> {
    busy = true;
    try {
      await action();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  const register = (event: SubmitEvent) => {
    event.preventDefault();
    return run(async () => {
      if (lecturerId === undefined) throw new Error("Choose the Lecturer whose laptop this is.");
      registered = await registerCaptureDevice(lecturerId, name);
      saveKeyFile(registered);
      say("");
      name = "";
      lecturerId = undefined;
      await load();
    });
  };

  function saveKeyFile(registration: Registration): void {
    const bytes = fromBase64(registration.key_file);
    saveFile(fileFor(registration.name, "key"), new Blob([bytes.slice().buffer]));
  }

  const savePack = (device: CaptureDevice) =>
    run(async () => {
      const pack = await buildCapturePack(device.id);
      saveFile(fileFor(device.name, "pack"), pack.file);
      const message = packSavedMessage({
        name: device.name,
        lecturer: device.lecturer.name,
        version: device.packs_built + 1,
        courses: pack.courses,
        students: pack.students,
      });
      say(message.text, message.kind);
      await load();
    });

  const revoke = (device: CaptureDevice) =>
    run(async () => {
      await revokeCaptureDevice(device.id);
      revoking = null;
      say(`${device.name} is revoked. It gets no more Capture Packs.`);
      await load();
    });
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Capture Devices</h1>
<p class="lede">
  The Lecturers' laptops that take attendance in class. Each holds a Capture Pack with only its
  Lecturer's Courses and Students, encrypted so a lost laptop leaks no faces.
</p>

{#if registered}
  <section class="handover" aria-labelledby="handover-title">
    <h2 id="handover-title">Write down this Key Code for {registered.name}</h2>
    <KeyCode code={registered.code} />
    <ol class="steps">
      <li>
        Your browser saved <strong>{fileFor(registered.name, "key")}</strong>. Copy it to a USB
        stick.
      </li>
      <li>On the laptop, choose the file and type this Key Code to install the Device Key.</li>
      <li>Then delete the file from the USB stick.</li>
    </ol>
    <p class="hint">
      The Key Code is shown only now. If it's lost, revoke the laptop and register it again.
    </p>
    <div class="actions">
      <button type="button" onclick={() => registered && saveKeyFile(registered)}>
        Save the Device Key File again
      </button>
      <button type="button" class="quiet" onclick={() => (registered = null)}>
        I've written the code down
      </button>
    </div>
  </section>
{/if}

{#if devices.length === 0}
  <p class="empty">No Capture Devices yet. Register the first Lecturer's laptop below.</p>
{:else}
  <ul class="register">
    {#each devices as device (device.id)}
      <li class="row" class:revoked={device.revoked_at}>
        <span class="line-name">
          {device.name}<span class="line-detail">
            {device.lecturer.name}, {device.revoked_at
              ? `revoked ${formatDateTime(device.revoked_at)}`
              : device.packs_built === 0
                ? "no Capture Pack yet"
                : `Capture Pack ${device.packs_built} saved`}
          </span>
        </span>
        {#if !device.revoked_at}
          {#if revoking?.id === device.id}
            <span class="confirm" role="group" aria-label={`Revoke ${device.name}?`}>
              <span class="line-note unset">Revoke for good?</span>
              <button type="button" class="danger" disabled={busy} onclick={() => revoke(device)}>
                Revoke {device.name}
              </button>
              <button type="button" onclick={() => (revoking = null)}>Keep it</button>
            </span>
          {:else}
            <span class="status">
              <button
                type="button"
                disabled={busy}
                aria-label={`Save a Capture Pack for ${device.name}`}
                onclick={() => savePack(device)}
              >
                Save Capture Pack
              </button>
              <button
                type="button"
                class="quiet-danger"
                aria-label={`Revoke ${device.name}`}
                onclick={() => (revoking = device)}
              >
                Revoke
              </button>
            </span>
          {/if}
        {/if}
      </li>
    {/each}
  </ul>
{/if}

<form class="entry" onsubmit={register}>
  <h2>Register a Lecturer's laptop</h2>
  <p class="hint">
    Set the laptop up as a Capture Device first. Registering saves its Device Key File and shows a
    Key Code once.
  </p>
  <SelectField
    id="device-lecturer"
    label="Lecturer"
    placeholder="Choose a Lecturer"
    options={lecturers.map((l) => ({ value: l.id, label: l.name }))}
    bind:value={lecturerId}
  />
  <TextField
    id="device-name"
    label="Laptop name"
    placeholder="Dr Okafor's HP laptop"
    bind:value={name}
  />
  <div class="actions">
    <button type="submit" disabled={busy}>Register laptop and save its key</button>
  </div>
</form>

<style>
  .handover {
    display: grid;
    gap: 1rem;
    margin: 0 0 2rem;
    padding: 1.25rem 1.5rem;
    border: 2px solid var(--ink);
    border-left: 6px solid var(--green);
    background: var(--sheet);
  }

  .handover .actions {
    margin-top: 0;
  }

  .steps {
    margin: 0;
    padding-left: 1.25rem;
    line-height: 1.6;
  }

  .status,
  .confirm {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: end;
    gap: 0.25rem 0.5rem;
  }

  .revoked .line-name {
    color: var(--muted);
    text-decoration: line-through;
    text-decoration-color: var(--red);
  }

  .revoked .line-detail {
    text-decoration: none;
  }

  .register li.row button.quiet-danger {
    color: var(--red);
  }

  .register li.row button.quiet-danger:hover {
    background: var(--red-wash);
  }

  .register li.row button.danger {
    background: var(--red);
    color: #fff;
  }

  .register li.row button.danger:hover {
    background: var(--red-ink);
  }
</style>
