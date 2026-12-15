<script lang="ts">
  import type { Role } from "../lib/api";

  type Props = {
    /** This machine's job, once it is set up. */
    role: Role | null;
    /** Show the HOD's own controls, once a HOD is logged in. */
    loggedIn: boolean;
    onChangePin: () => void;
    onLogOut: () => void;
  };

  let { role, loggedIn, onChangePin, onLogOut }: Props = $props();

  const ROLE_NAMES: Record<Role, string> = {
    central_pc: "Central PC",
    capture_device: "Capture Device",
  };
</script>

<header class="masthead">
  <img class="crest" src="/nkfi-crest.jpg" alt="NKFI crest" width="396" height="383" />
  <div class="wordmark">
    <span class="wordmark-mark">NKFI</span>
    <span class="wordmark-name">Attendance register</span>
    <span class="wordmark-ko" lang="ko">출석부</span>
  </div>
  {#if role}
    <p class="machine-role">{ROLE_NAMES[role]}</p>
  {/if}
  {#if loggedIn}
    <nav class="hod-nav" aria-label="HOD">
      <button type="button" class="quiet" onclick={onChangePin}>Change PIN</button>
      <button type="button" class="quiet" onclick={onLogOut}>Log out</button>
    </nav>
  {/if}
</header>

<style>
  .masthead {
    position: relative;
    display: flex;
    align-items: baseline;
    gap: 1.5rem;
    padding: 1.25rem var(--gutter) 1.6rem;
    background: var(--navy);
    color: #fff;
  }

  /*
    The friendship band: Nigeria's green-white-green meets Korea's taegeuk
    red over blue, as the two flags sit side by side on the NKFI crest.
  */
  .masthead::after {
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 8px;
    background:
      linear-gradient(90deg, var(--green) 0 33.33%, #fff 33.33% 66.66%, var(--green) 66.66%) left /
        50% 100% no-repeat,
      linear-gradient(180deg, var(--red) 0 50%, var(--blue) 50%) right / 50% 100% no-repeat;
  }

  /* The crest sits on a white seal, as on the Institute's own signage. */
  .crest {
    align-self: center;
    width: 3.25rem;
    height: 3.25rem;
    padding: 0.2rem;
    object-fit: contain;
    border-radius: 50%;
    background: #fff;
    margin-right: -0.5rem;
  }

  .wordmark {
    display: flex;
    align-items: baseline;
    gap: 0.6rem;
    font-family: var(--display);
  }

  .wordmark-mark {
    font-size: 1.6rem;
    font-weight: 700;
    font-stretch: condensed;
    letter-spacing: 0.04em;
  }

  .wordmark-name {
    font-size: 1.15rem;
    font-weight: 300;
  }

  .wordmark-ko {
    font-family: var(--hangul);
    font-size: 0.95rem;
    color: var(--on-navy-muted);
  }

  .machine-role {
    margin: 0;
    font-size: 0.9rem;
    color: var(--on-navy-muted);
  }

  .hod-nav {
    display: flex;
    gap: 0.25rem;
    margin-left: auto;
  }

  .hod-nav button {
    color: #fff;
    white-space: nowrap;
  }

  .hod-nav button:hover {
    background: var(--navy-deep);
  }

  .hod-nav button:focus-visible {
    outline-color: #fff;
  }

  @media (max-width: 34rem) {
    .masthead {
      flex-wrap: wrap;
      gap: 0.25rem 1rem;
    }

    .hod-nav {
      margin-left: -0.75rem;
      width: 100%;
    }
  }
</style>
