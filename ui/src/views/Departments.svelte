<script lang="ts">
  import { onMount } from "svelte";

  import { errorText, listDepartments, type Department } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  type Props = { onChoose: (department: Department) => void; onLecturerPin: () => void };

  let { onChoose, onLecturerPin }: Props = $props();

  let departments = $state<Department[]>([]);

  onMount(() => {
    listDepartments()
      .then((list) => (departments = list))
      .catch((error: unknown) => say(errorText(error), "error"));
  });
</script>

<h1>Which Department are you?</h1>
<ul class="register">
  {#each departments as department (department.code)}
    <li>
      <button type="button" onclick={() => onChoose(department)}>
        <span class="line-name">{department.name}</span>
        {#if department.has_pin}
          <span class="line-note action">Log in</span>
        {:else}
          <span class="line-note unset">Set HOD PIN</span>
        {/if}
      </button>
    </li>
  {/each}
</ul>

<p class="lecturer">
  Are you a Lecturer?
  <button type="button" class="quiet" onclick={onLecturerPin}>Change your Lecturer PIN</button>
</p>

<style>
  .lecturer {
    margin: 2rem 0 0;
    color: var(--muted);
  }
</style>
