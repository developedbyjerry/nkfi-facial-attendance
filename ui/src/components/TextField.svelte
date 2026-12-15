<script lang="ts">
  import type { HTMLInputAttributes } from "svelte/elements";

  type Props = Omit<HTMLInputAttributes, "value"> & {
    id: string;
    label: string;
    value?: string;
  };

  let { id, label, value = $bindable(""), type = "text", ...rest }: Props = $props();
</script>

<div class="field">
  <label for={id}>{label}</label>
  <input {id} {type} bind:value autocomplete="off" required {...rest} />
</div>
