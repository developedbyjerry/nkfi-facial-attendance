<!-- A paper sheet's ticks: one box per Student, the ticked ones' ids bound in `chosen`. -->
<script lang="ts">
  type Props = {
    legend: string;
    students: { id: number; matric_number: string; name: string }[];
    chosen?: number[];
  };

  let { legend, students, chosen = $bindable([]) }: Props = $props();
</script>

<fieldset class="checklist">
  <legend>{legend}</legend>
  {#each students as student (student.id)}
    <label>
      <input type="checkbox" value={student.id} bind:group={chosen} />
      {student.name}<span class="matric">{student.matric_number}</span>
    </label>
  {/each}
</fieldset>

<style>
  .checklist {
    grid-column: 1 / -1;
    display: grid;
    gap: 0;
    margin: 0;
    padding: 0;
    border: 0;
    border-top: 1px solid var(--rule);
  }

  legend {
    margin-bottom: 0.5rem;
    font-weight: 600;
  }

  label {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    min-height: 2.75rem;
    padding: 0.25rem;
    border-bottom: 1px solid var(--rule);
  }

  input {
    width: 1.2rem;
    height: 1.2rem;
    accent-color: var(--green);
  }

  .matric {
    margin-left: auto;
    color: var(--muted);
    font-size: 0.95rem;
  }
</style>
