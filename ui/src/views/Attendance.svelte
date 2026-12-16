<!-- On the Central PC: choose the Semester whose Attendance Rates to read. -->
<script lang="ts">
  import { onMount } from "svelte";

  import { errorText, listSemesters, type Semester } from "../lib/api";
  import { formatDate } from "../lib/dates";
  import { say } from "../lib/notice.svelte";

  type Props = { onOpen: (semester: Semester) => void; onBack: () => void };

  let { onOpen, onBack }: Props = $props();

  let semesters = $state<Semester[]>([]);

  onMount(() => {
    listSemesters()
      .then((list) => (semesters = list))
      .catch((error: unknown) => say(errorText(error), "error"));
  });
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Attendance and Exam Eligibility</h1>
<p class="lede">Choose a Semester to see each Student's Attendance Rate in every Course it runs.</p>

{#if semesters.length === 0}
  <p class="empty">No Semesters yet. Add one under Semesters.</p>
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
