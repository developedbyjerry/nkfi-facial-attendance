<!--
  On the Central PC: where backups go and how often, backing up now, the Recovery Key that
  opens them, and the optional Off-site Copy to Supabase. Backups are for the whole Central PC,
  so every HOD sees the same settings.
-->
<script lang="ts">
  import { onMount } from "svelte";

  import KeyCode from "../components/KeyCode.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    backUpNow,
    errorText,
    getBackupStatus,
    getRecoveryKey,
    removeOffsite,
    setBackupSettings,
    setOffsite,
    type BackupInterval,
    type BackupStatus,
  } from "../lib/api";
  import { INTERVALS, backupWarnings, lastBackupText } from "../lib/backups";
  import { formatDateTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";

  let { onBack }: { onBack: () => void } = $props();

  let status = $state<BackupStatus | null>(null);
  const warnings = $derived(status ? backupWarnings(status) : []);
  let folder = $state("");
  let interval = $state<BackupInterval>("daily");
  let recoveryKey = $state<string | null>(null);
  let supabaseUrl = $state("");
  let bucket = $state("");
  let supabaseKey = $state("");
  let busy = $state(false);

  async function load(): Promise<void> {
    status = await getBackupStatus();
    folder = status.settings?.folder ?? folder;
    interval = status.settings?.interval ?? interval;
  }

  onMount(() => {
    load().catch((error: unknown) => say(errorText(error), "error"));
  });

  /** Run one action with the buttons disabled, then show the status again. */
  async function act(action: () => Promise<string>): Promise<void> {
    busy = true;
    try {
      say(await action());
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  function save(event: SubmitEvent): void {
    event.preventDefault();
    void act(async () => {
      await setBackupSettings(folder, interval);
      return "Saved. A backup is made whenever one is due, as long as the app is running and the drive is plugged in.";
    });
  }

  const backUp = () =>
    act(async () => {
      const backup = await backUpNow();
      return `Backed up to ${backup.file_name}.`;
    });

  async function showKey(): Promise<void> {
    try {
      recoveryKey = (await getRecoveryKey()).recovery_key;
    } catch (error) {
      say(errorText(error), "error");
    }
  }

  function saveOffsite(event: SubmitEvent): void {
    event.preventDefault();
    void act(async () => {
      await setOffsite(supabaseUrl, bucket, supabaseKey);
      supabaseKey = "";
      return "Off-site Copy set up. Each backup is also uploaded, encrypted, when this PC has internet.";
    });
  }

  const stopOffsite = () =>
    act(async () => {
      await removeOffsite();
      return "Off-site Copy turned off. Backups go to the USB drive only.";
    });
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Backups</h1>
<p class="lede">
  The Central PC copies the whole attendance record to a USB drive, the Backup Drive. If this PC
  breaks, the newest backup and the Recovery Key set up a replacement with every record.
</p>

{#each warnings as warning (warning)}
  <p class="warning" role="alert">{warning}</p>
{/each}

{#if status?.settings}
  <ul class="register">
    <li>
      <span class="line-name folder">
        {status.settings.folder}<span class="line-detail">
          {status.drive_present ? "Backup Drive plugged in" : "Backup Drive not found"}
        </span>
      </span>
      <span class="line-note">{lastBackupText(status)}</span>
    </li>
  </ul>
  <div class="actions">
    <button type="button" onclick={backUp} disabled={busy}>Back up now</button>
  </div>
{/if}

<form class="entry" onsubmit={save}>
  <h2>Backup Drive and Backup Interval</h2>
  <p class="hint">
    There's no set hour: the app backs up when it starts and every few minutes while it runs, once
    the interval has passed. A backup missed in a power cut is made as soon as the PC is back on.
    The newest 5 backups are kept on the drive.
  </p>
  <TextField
    id="backup-folder"
    label="Folder on the USB drive"
    placeholder="E:\NKFI backups"
    bind:value={folder}
  />
  <div class="field">
    <label for="backup-interval">How often</label>
    <select id="backup-interval" bind:value={interval}>
      {#each INTERVALS as choice (choice.value)}
        <option value={choice.value}>{choice.label}</option>
      {/each}
    </select>
  </div>
  <div class="actions"><button type="submit" disabled={busy}>Save backup settings</button></div>
</form>

<section class="entry" aria-labelledby="recovery-key-title">
  <h2 id="recovery-key-title">Recovery Key</h2>
  <p class="hint">
    Every backup is encrypted, so a lost USB drive gives away no names or faces. Restoring one needs
    this key. Write it on paper and keep it locked away, apart from the USB drive.
  </p>
  {#if recoveryKey}
    <div class="recovery-key"><KeyCode code={recoveryKey} label="Recovery Key" /></div>
  {:else}
    <div class="actions">
      <button type="button" class="quiet" onclick={showKey}>Show the Recovery Key</button>
    </div>
  {/if}
</section>

<form class="entry" onsubmit={saveOffsite}>
  <h2>Off-site Copy (optional)</h2>
  <p class="hint">
    {#if status?.offsite}
      Each backup is also uploaded to the {status.offsite.bucket} bucket at {status.offsite.url}
      when this PC has internet.
      {#if status.last_attempt?.offsite === "copied"}
        Last copied {formatDateTime(status.last_attempt.attempted_at)}.
      {/if}
      Saving again replaces these settings.
    {:else}
      A second copy in a Supabase Storage bucket, for a fire or theft that takes the USB drive too.
      Only the encrypted backup leaves this PC. Everything works without it.
    {/if}
  </p>
  <TextField
    id="supabase-url"
    label="Supabase address"
    placeholder="https://abcd.supabase.co"
    bind:value={supabaseUrl}
  />
  <TextField id="supabase-bucket" label="Bucket" placeholder="backups" bind:value={bucket} />
  <TextField id="supabase-key" label="Service key" type="password" bind:value={supabaseKey} />
  <div class="actions">
    <button type="submit" disabled={busy}>Save Off-site Copy</button>
    {#if status?.offsite}
      <button type="button" class="quiet" onclick={stopOffsite} disabled={busy}>
        Turn off the Off-site Copy
      </button>
    {/if}
  </div>
</form>

<style>
  .warning {
    margin: 0 0 1rem;
    padding: 0.75rem 1rem;
    border-left: 6px solid var(--red);
    background: var(--red-wash);
  }

  .entry {
    margin-top: 2rem;
  }

  /* A folder path has no spaces to break at. */
  .folder {
    min-width: 0;
    overflow-wrap: anywhere;
  }

  .recovery-key {
    grid-column: 1 / -1;
  }
</style>
