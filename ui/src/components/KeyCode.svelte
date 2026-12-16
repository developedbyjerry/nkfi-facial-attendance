<!--
  A code for the HOD to copy onto paper, such as a Key Code or the Recovery Key, in the boxed
  style of PIN entry. The dash is drawn between the boxes; it never needs typing.
-->
<script lang="ts">
  let { code, label = "Key Code" }: { code: string; label?: string } = $props();

  const groups = $derived(code.split("-"));
</script>

<p class="key-code" aria-label={`${label} ${code.split("").join(" ")}`}>
  {#each groups as group, g (g)}
    <!-- A group never breaks across lines; a long code wraps between groups. -->
    <span class="group">
      {#if g > 0}<span class="dash" aria-hidden="true">–</span>{/if}
      {#each group.split("") as character, i (i)}
        <span class="box" aria-hidden="true">{character}</span>
      {/each}
    </span>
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

  .group {
    display: flex;
    align-items: center;
    gap: 0.4rem;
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
