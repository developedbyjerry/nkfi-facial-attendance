<script lang="ts">
  import { errorText, setUpCentralPc } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  let { onDone }: { onDone: () => void } = $props();

  let busy = $state(false);

  async function setUp(): Promise<void> {
    busy = true;
    try {
      await setUpCentralPc();
      say("This computer is now the Central PC. Each HOD can now set their PIN.");
      onDone();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }
</script>

<figure class="institute">
  <img src="/nkfi-crest.jpg" alt="" width="396" height="383" />
  <figcaption>
    Nigeria-Korea Friendship Institute of Vocational and Advanced Technology, Lokoja
  </figcaption>
</figure>
<h1>Set up this computer</h1>
<p class="lede">
  The Central PC keeps the master attendance record for every Department. Set it up once, on the
  computer in the HOD's office.
</p>
<button type="button" onclick={setUp} disabled={busy}>Make this the Central PC</button>

<style>
  .institute {
    display: flex;
    align-items: center;
    gap: 1.25rem;
    margin: 0 0 2rem;
  }

  .institute img {
    width: 6.5rem;
    height: auto;
  }

  .institute figcaption {
    max-width: 22rem;
    font-family: var(--display);
    font-size: 1.15rem;
    line-height: 1.35;
    color: var(--navy);
  }
</style>
