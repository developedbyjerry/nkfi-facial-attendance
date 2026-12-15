<!--
  A Key Code shown once, in the boxed style of PIN entry, for the HOD to copy onto paper.
  The dash is drawn between the boxes; it never needs typing.
-->
<script lang="ts">
  let { code }: { code: string } = $props();

  const groups = $derived(code.split("-"));
</script>

<p class="key-code" aria-label={`Key Code ${code.split("").join(" ")}`}>
  {#each groups as group, g (g)}
    {#if g > 0}<span class="dash" aria-hidden="true">–</span>{/if}
    {#each group.split("") as character, i (i)}
      <span class="box" aria-hidden="true">{character}</span>
    {/each}
  {/each}
</p>

<style>
  .key-code {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
    margin: 0;
  }

  .box {
    display: grid;
    place-items: center;
    width: 2.75rem;
    height: 3.5rem;
    border: 2px solid var(--ink);
    background: var(--sheet);
    font-family: var(--display);
    font-size: 1.9rem;
  }

  .dash {
    padding: 0 0.2rem;
    font-size: 1.5rem;
    color: var(--muted);
  }
</style>
