<!-- A Lecturer changes their own Lecturer PIN. No HOD login: the current PIN is the proof. -->
<script lang="ts">
  import { onMount } from "svelte";

  import PinField from "../components/PinField.svelte";
  import SelectField from "../components/SelectField.svelte";
  import {
    changeLecturerPin,
    errorText,
    lecturersOf,
    listDepartments,
    type Department,
    type Lecturer,
  } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  let { onDone }: { onDone: () => void } = $props();

  let departments = $state<Department[]>([]);
  let lecturers = $state<Lecturer[]>([]);
  let department = $state<string | undefined>();
  let lecturer = $state<number | undefined>();
  let currentPin = $state("");
  let newPin = $state("");
  let confirmation = $state("");
  let busy = $state(false);

  onMount(() => {
    listDepartments()
      .then((list) => (departments = list))
      .catch((error: unknown) => say(errorText(error), "error"));
  });

  async function chooseDepartment(code: string): Promise<void> {
    lecturer = undefined;
    try {
      lecturers = await lecturersOf(code);
    } catch (error) {
      say(errorText(error), "error");
    }
  }

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (lecturer === undefined) return;
    busy = true;
    try {
      if (newPin !== confirmation) throw new Error("The two new PINs don't match.");
      await changeLecturerPin(lecturer, currentPin, newPin);
      say("Lecturer PIN changed. Use the new PIN to open your next Class Session.");
      onDone();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      currentPin = "";
      newPin = "";
      confirmation = "";
      busy = false;
    }
  }
</script>

<h1>Change your Lecturer PIN</h1>
<p class="lede">Find your name, then type your current PIN and the new one.</p>
<form onsubmit={submit} autocomplete="off">
  <div class="who">
    <SelectField
      id="lp-department"
      label="Your Department"
      placeholder="Choose your Department"
      options={departments.map((d) => ({ value: d.code, label: d.name }))}
      bind:value={department}
      onchange={chooseDepartment}
    />
    <SelectField
      id="lp-lecturer"
      label="Your name"
      placeholder={department && lecturers.length === 0
        ? "No Lecturers in this Department yet"
        : "Choose your name"}
      options={lecturers.map((l) => ({ value: l.id, label: l.name }))}
      bind:value={lecturer}
    />
  </div>
  <PinField id="lp-current" label="Current Lecturer PIN" bind:value={currentPin} />
  <PinField id="lp-new" label="New Lecturer PIN" bind:value={newPin} />
  <PinField id="lp-confirmation" label="Type the new PIN again" bind:value={confirmation} />
  <div class="actions">
    <button type="submit" disabled={busy || lecturer === undefined}>Change Lecturer PIN</button>
    <button type="button" class="quiet" onclick={onDone}>Cancel</button>
  </div>
</form>

<style>
  .who {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
    gap: 1rem 1.25rem;
    margin-bottom: 1.5rem;
  }
</style>
