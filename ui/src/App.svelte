<!-- Which screen the Central PC shows, and the moves between screens. -->
<script lang="ts">
  import { onMount } from "svelte";

  import Masthead from "./components/Masthead.svelte";
  import Notice from "./components/Notice.svelte";
  import {
    errorText,
    getSetup,
    hodToken,
    logOut,
    whoAmI,
    type Department,
    type DepartmentRef,
  } from "./lib/api";
  import { say } from "./lib/notice.svelte";
  import ChangePin from "./views/ChangePin.svelte";
  import Departments from "./views/Departments.svelte";
  import Home from "./views/Home.svelte";
  import PinEntry from "./views/PinEntry.svelte";
  import Setup from "./views/Setup.svelte";

  type Screen =
    | { name: "loading" }
    | { name: "setup" }
    | { name: "departments" }
    | { name: "pin"; department: Department }
    | { name: "home"; department: DepartmentRef }
    | { name: "change-pin"; department: DepartmentRef };

  let screen = $state<Screen>({ name: "loading" });

  async function start(): Promise<void> {
    const setup = await getSetup();
    if (!setup.configured) {
      screen = { name: "setup" };
      return;
    }
    if (hodToken.get()) {
      try {
        const { department } = await whoAmI();
        screen = { name: "home", department };
        return;
      } catch {
        hodToken.clear(); // the login expired or was ended elsewhere
      }
    }
    screen = { name: "departments" };
  }

  onMount(() => {
    start().catch((error: unknown) => say(errorText(error), "error"));
  });

  function changePin(): void {
    if (screen.name !== "home") return;
    say("");
    screen = { name: "change-pin", department: screen.department };
  }

  async function logOutHod(): Promise<void> {
    await logOut();
    say("You're logged out.");
    screen = { name: "departments" };
  }
</script>

<Masthead
  loggedIn={screen.name === "home" || screen.name === "change-pin"}
  onChangePin={changePin}
  onLogOut={logOutHod}
/>

<main class="page">
  <Notice />
  {#if screen.name === "setup"}
    <Setup onDone={() => (screen = { name: "departments" })} />
  {:else if screen.name === "departments"}
    <Departments
      onChoose={(department) => {
        say("");
        screen = { name: "pin", department };
      }}
    />
  {:else if screen.name === "pin"}
    <PinEntry
      department={screen.department}
      onLoggedIn={(department) => (screen = { name: "home", department })}
      onBack={() => {
        say("");
        screen = { name: "departments" };
      }}
    />
  {:else if screen.name === "home"}
    <Home department={screen.department} />
  {:else if screen.name === "change-pin"}
    {@const department = screen.department}
    <ChangePin
      {department}
      onDone={() => (screen = { name: "home", department })}
      onCancel={() => {
        say("");
        screen = { name: "home", department };
      }}
    />
  {/if}
</main>
