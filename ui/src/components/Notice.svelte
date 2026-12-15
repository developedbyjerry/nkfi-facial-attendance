<script lang="ts">
  import { notice } from "../lib/notice.svelte";
</script>

<!-- Always in the page, so screen readers announce each new message. -->
<p class="notice" class:error={notice.kind === "error"} role="status" hidden={!notice.text}>
  {notice.text}
</p>

<style>
  .notice {
    margin: 0 0 1.5rem;
    padding: 0.6rem 0.9rem;
    border-left: 4px solid var(--green);
    background: var(--green-wash);
  }

  .notice.error {
    border-left-color: var(--red);
    background: var(--red-wash);
    color: var(--red-ink);
  }
</style>
