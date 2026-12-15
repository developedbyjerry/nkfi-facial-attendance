<script lang="ts">
  import { onMount } from "svelte";

  import TextField from "../components/TextField.svelte";
  import { createSemester, errorText, listSemesters, type Semester } from "../lib/api";
  import { formatDate } from "../lib/dates";
  import { say } from "../lib/notice.svelte";

  type Props = { onOpen: (semester: Semester) => void; onBack: () => void };

  let { onOpen, onBack }: Props = $props();

  let semesters = $state<Semester[]>([]);
  let name = $state("");
  let startsOn = $state("");
  let endsOn = $state("");
  let busy = $state(false);

  const load = () =>
    listSemesters()
      .then((list) => (semesters = list))
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      const semester = await createSemester({ name, starts_on: startsOn, ends_on: endsOn });
      say(`${semester.name} added. Open it to choose Lecturers and register Students.`);
      name = "";
      startsOn = "";
      endsOn = "";
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Semesters</h1>
<p class="lede">Attendance Rates and Exam Eligibility are counted within a Semester's dates.</p>

{#if semesters.length === 0}
  <p class="empty">No Semesters yet. Add the first one below.</p>
{:else}
  <ul class="register">
    {#each semesters as semester (semester.id)}
      <li>
        <button type="button" onclick={() => onOpen(semester)}>
          <span class="line-name">{semester.name}</span>
          <span class="line-note">
            {formatDate(semester.starts_on)} to {formatDate(semester.ends_on)}
          </span>
        </button>
      </li>
    {/each}
  </ul>
{/if}

<form class="entry" onsubmit={add}>
  <h2>Add a Semester</h2>
  <TextField
    id="semester-name"
    label="Name"
    placeholder="2026/2027 First Semester"
    bind:value={name}
  />
  <TextField id="semester-starts" label="Starts on" type="date" bind:value={startsOn} />
  <TextField id="semester-ends" label="Ends on" type="date" bind:value={endsOn} />
  <div class="actions"><button type="submit" disabled={busy}>Add Semester</button></div>
</form>
