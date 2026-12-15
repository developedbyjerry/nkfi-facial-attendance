<script lang="ts">
  import { errorText, setUpMachine, type Role } from "../lib/api";
  import { say } from "../lib/notice.svelte";

  let { onDone }: { onDone: (role: Role) => void } = $props();

  let busy = $state(false);

  const DONE: Record<Role, string> = {
    central_pc: "This computer is now the Central PC. Each HOD can now set their PIN.",
    capture_device:
      "This laptop is now a Capture Device. Install the Device Key the HOD gave you to finish.",
  };

  async function setUp(role: Role): Promise<void> {
    busy = true;
    try {
      await setUpMachine(role);
      say(DONE[role]);
      onDone(role);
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
<p class="lede">Choose this computer's job. It can't be changed later.</p>

<ul class="register roles">
  <li class="row">
    <span class="line-name">
      Central PC<span class="line-detail">
        The computer in the HOD's office. It keeps the master attendance record for every
        Department. Set up only one.
      </span>
    </span>
    <button type="button" onclick={() => setUp("central_pc")} disabled={busy}>
      Make this the Central PC
    </button>
  </li>
  <li class="row">
    <span class="line-name">
      Capture Device<span class="line-detail">
        A Lecturer's laptop. It takes attendance in class, offline, and hands each Class Session
        back to the Central PC.
      </span>
    </span>
    <button type="button" onclick={() => setUp("capture_device")} disabled={busy}>
      Make this a Capture Device
    </button>
  </li>
</ul>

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

  .roles .line-detail {
    max-width: 34rem;
    margin-top: 0.2rem;
  }

  .roles button {
    flex: none;
    min-width: 15.5rem;
  }

  .register.roles li.row button {
    padding: 0.7rem 1.3rem;
    background: var(--green);
    color: #fff;
    font-weight: 600;
  }

  .register.roles li.row button:hover {
    background: var(--green-deep);
  }
</style>
