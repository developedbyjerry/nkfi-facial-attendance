<!--
  On the Central PC: check a Verification Code from an Attendance Sheet that came back, say
  over WhatsApp. The record shows what the sheet should say, for the HOD to compare.
-->
<script lang="ts">
  import TextField from "../components/TextField.svelte";
  import { checkVerificationCode, errorText, type CheckedSheet } from "../lib/api";
  import { formatDateTime } from "../lib/dates";
  import { say } from "../lib/notice.svelte";

  type Props = { onBack: () => void };

  let { onBack }: Props = $props();

  let code = $state("");
  let checked = $state<CheckedSheet | null>(null);
  let busy = $state(false);

  async function check(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    checked = null;
    say("");
    try {
      checked = await checkVerificationCode(code);
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Verification Codes</h1>
<p class="lede">
  Every Attendance Sheet carries a Verification Code. Type the code from a sheet someone sent you to
  see whether it still matches the record.
</p>

<form class="entry" onsubmit={check}>
  <TextField
    id="verification-code"
    label="Verification Code"
    bind:value={code}
    placeholder="ABCDE-12345"
    maxlength={13}
    spellcheck={false}
    autocapitalize="characters"
  />
  <div class="actions">
    <button type="submit" disabled={busy}>Check code</button>
  </div>
</form>

{#if checked}
  {#if checked.matches}
    <p class="verdict matches" role="status">
      {checked.verification_code} matches the record. The sheet was exported {formatDateTime(
        checked.exported_at,
      )}, and the record still says what it said. Compare it line by line with the record below: a
      line that differs was changed after export.
    </p>
  {:else}
    <p class="verdict differs" role="status">
      {checked.verification_code} doesn't match the record. The record has changed since the sheet was
      exported {formatDateTime(checked.exported_at)}{checked.kind === "semester_summary"
        ? ": by a Correction, or simply by more Class Sessions held since"
        : ", by a Correction, say"}. Trust the record below, not the sheet, and export a new one.
    </p>
  {/if}

  <section class="record" aria-labelledby="record-title">
    <h2 id="record-title">{checked.sheet.title}, as the record has it now</h2>
    <dl>
      {#each checked.sheet.details as [label, value] (label)}
        <dt>{label}</dt>
        <dd>{value}</dd>
      {/each}
    </dl>
    {#each checked.sheet.tables as table, t (t)}
      <table>
        <caption>{table.heading}</caption>
        <thead>
          <tr>
            {#each table.columns as column (column)}<th scope="col">{column}</th>{/each}
          </tr>
        </thead>
        <tbody>
          {#each table.rows as row, r (r)}
            <tr>
              {#each row as cell, c (c)}<td>{cell}</td>{/each}
            </tr>
          {/each}
        </tbody>
      </table>
    {/each}
  </section>
{/if}

<style>
  .verdict {
    margin: 2rem 0 0;
    padding: 0.75rem 1rem;
    border-left: 6px solid var(--green);
    background: var(--green-wash);
  }

  .differs {
    border-left-color: var(--red);
    background: var(--red-wash);
    color: var(--red-ink);
  }

  .record {
    display: grid;
    gap: 1.25rem;
    margin: 2rem 0 0;
  }

  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.35rem 1.5rem;
    margin: 0;
  }

  dt {
    font-weight: 600;
  }

  dd {
    margin: 0;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    background: var(--sheet);
  }

  caption {
    padding: 0 0 0.5rem;
    color: var(--navy);
    font-family: var(--display);
    font-size: 1.1rem;
    font-weight: 600;
    text-align: left;
  }

  th,
  td {
    padding: 0.45rem 0.5rem;
    border-bottom: 1px solid var(--rule);
    text-align: left;
    vertical-align: top;
  }

  th {
    border-bottom: 2px solid var(--ink);
  }
</style>
