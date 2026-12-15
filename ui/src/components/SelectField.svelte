<script lang="ts" generics="T extends string | number">
  type Props = {
    id: string;
    label: string;
    options: { value: T; label: string }[];
    value?: T | undefined;
    /** Shown first, selectable only while nothing is chosen. */
    placeholder?: string;
    onchange?: (value: T) => void;
  };

  let { id, label, options, value = $bindable(), placeholder, onchange }: Props = $props();
</script>

<div class="field">
  <label for={id}>{label}</label>
  <select {id} bind:value required onchange={() => value !== undefined && onchange?.(value)}>
    {#if placeholder}
      <option value={undefined} disabled>{placeholder}</option>
    {/if}
    {#each options as option (option.value)}
      <option value={option.value}>{option.label}</option>
    {/each}
  </select>
</div>
