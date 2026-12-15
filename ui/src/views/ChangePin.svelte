<script lang="ts">
  import { onMount } from "svelte";

  import PinField from "../components/PinField.svelte";
  import { changePin, errorText, type DepartmentRef } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  type Props = { department: DepartmentRef; onDone: () => void; onCancel: () => void };

  let { department, onDone, onCancel }: Props = $props();

  let currentPin = $state("");
  let newPin = $state("");
  let confirmation = $state("");
  let busy = $state(false);
  let currentField: ReturnType<typeof PinField> | undefined = $state();

  onMount(() => currentField?.focus());

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      if (newPin !== confirmation) throw new Error("The two new PINs don't match.");
      await changePin(department.code, currentPin, newPin);
      say("HOD PIN changed. Any other open logins for this Department have ended.");
      onDone();
    } catch (error) {
      say(errorText(error), "error");
      currentPin = "";
      newPin = "";
      confirmation = "";
      currentField?.focus();
    } finally {
      busy = false;
    }
  }
</script>

<h1>Change your HOD PIN</h1>
<p class="lede">Anyone else logged in to this Department will be logged out.</p>
<form onsubmit={submit} autocomplete="off">
  <PinField id="current-pin" label="Current PIN" bind:value={currentPin} bind:this={currentField} />
  <PinField id="new-pin" label="New PIN" bind:value={newPin} />
  <PinField id="new-pin-confirmation" label="Type the new PIN again" bind:value={confirmation} />
  <div class="actions">
    <button type="submit" disabled={busy}>Change PIN</button>
    <button type="button" class="quiet" onclick={onCancel}>Cancel</button>
  </div>
</form>
