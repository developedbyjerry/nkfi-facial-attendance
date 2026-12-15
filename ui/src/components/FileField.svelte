<script lang="ts">
  type Props = {
    id: string;
    label: string;
    /** File extensions offered first in the file picker, such as ".nkfipack". */
    accept: string;
    file?: File | null;
  };

  let { id, label, accept, file = $bindable(null) }: Props = $props();
</script>

<div class="field file">
  <label for={id}>{label}</label>
  <input
    {id}
    type="file"
    {accept}
    required
    onchange={(event) => (file = event.currentTarget.files?.[0] ?? null)}
  />
</div>

<style>
  /* A file name is long: the field takes two columns of the entry form. */
  .file {
    grid-column: span 2;
  }

  input[type="file"] {
    border-bottom-style: dashed;
  }
</style>
