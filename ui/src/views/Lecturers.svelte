<script lang="ts">
  import { onMount } from "svelte";

  import PinField from "../components/PinField.svelte";
  import TextField from "../components/TextField.svelte";
  import { createLecturer, errorText, listLecturers, type Lecturer } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  let { onBack }: { onBack: () => void } = $props();

  let lecturers = $state<Lecturer[]>([]);
  let name = $state("");
  let pin = $state("");
  let confirmation = $state("");
  let busy = $state(false);

  const load = () =>
    listLecturers()
      .then((list) => (lecturers = list))
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      if (pin !== confirmation)
        throw new Error("The two PINs don't match. Type the same 4 digits in both.");
      const lecturer = await createLecturer(name, pin);
      say(`${lecturer.name} added. They can change their Lecturer PIN from the Department list.`);
      name = "";
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      pin = "";
      confirmation = "";
      busy = false;
    }
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Lecturers</h1>
<p class="lede">
  Each Lecturer opens Class Sessions with their own Lecturer PIN, so every mark is tied to them.
</p>

{#if lecturers.length === 0}
  <p class="empty">No Lecturers yet. Add the first one below.</p>
{:else}
  <ul class="register">
    {#each lecturers as lecturer (lecturer.id)}
      <li><span class="line-name">{lecturer.name}</span></li>
    {/each}
  </ul>
{/if}

<form class="entry" onsubmit={add}>
  <h2>Add a Lecturer</h2>
  <p class="hint">Ask the Lecturer to type their own 4-digit PIN. They can change it later.</p>
  <TextField id="lecturer-name" label="Name" placeholder="Mrs Amina Bello" bind:value={name} />
  <div class="pins">
    <PinField id="lecturer-pin" label="Lecturer PIN" bind:value={pin} />
    <PinField id="lecturer-pin-confirmation" label="Type it again" bind:value={confirmation} />
  </div>
  <div class="actions"><button type="submit" disabled={busy}>Add Lecturer</button></div>
</form>

<style>
  .pins {
    grid-column: 1 / -1;
  }
</style>
