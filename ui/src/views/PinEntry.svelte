<!-- Set a Department's first HOD PIN, or log in with it. -->
<script lang="ts">
  import { onMount } from "svelte";

  import PinField from "../components/PinField.svelte";
  import {
    errorText,
    logIn,
    setInitialPin,
    whoAmI,
    type Department,
    type DepartmentRef,
  } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  type Props = {
    department: Department;
    onLoggedIn: (department: DepartmentRef) => void;
    onBack: () => void;
  };

  let { department, onLoggedIn, onBack }: Props = $props();

  const first = $derived(!department.has_pin);
  let pin = $state("");
  let confirmation = $state("");
  let busy = $state(false);
  let pinField: ReturnType<typeof PinField> | undefined = $state();

  onMount(() => pinField?.focus());

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    try {
      if (first) {
        if (pin !== confirmation) {
          throw new Error("The two PINs don't match. Type the same 4 digits in both.");
        }
        await setInitialPin(department.code, pin);
      }
      await logIn(department.code, pin);
      const { department: loggedIn } = await whoAmI();
      say("");
      onLoggedIn(loggedIn);
    } catch (error) {
      say(errorText(error), "error");
      pin = "";
      confirmation = "";
      pinField?.focus();
    } finally {
      busy = false;
    }
  }
</script>

<h1>{department.name}</h1>
<p class="lede">
  {first
    ? "This Department has no HOD PIN yet. Choose 4 digits that only you, the HOD, will know."
    : "Enter your 4-digit HOD PIN."}
</p>
<form onsubmit={submit} autocomplete="off">
  <PinField id="pin" label="HOD PIN" bind:value={pin} bind:this={pinField} />
  {#if first}
    <PinField id="pin-confirmation" label="Type it again" bind:value={confirmation} />
  {/if}
  <div class="actions">
    <button type="submit" disabled={busy}>{first ? "Set PIN and log in" : "Log in"}</button>
    <button type="button" class="quiet" onclick={onBack}>Choose another Department</button>
  </div>
</form>
