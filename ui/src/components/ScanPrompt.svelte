<!--
  What the camera last made of the Student in front of it, large enough to read from the
  camera: a Liveness Check step with its progress, a mark, or a problem.
-->
<script lang="ts">
  import { LIVENESS_STEPS, type ScanNotice } from "../lib/classSessions";

  let { notice, waiting }: { notice: ScanNotice | null; waiting: string } = $props();
</script>

<div class="prompt {notice?.tone ?? 'waiting'}">
  <p role="status">{notice?.text ?? waiting}</p>
  {#if notice?.step}
    <div
      class="steps"
      style:--steps={LIVENESS_STEPS}
      role="progressbar"
      aria-label="Liveness Check"
      aria-valuemin="1"
      aria-valuemax={LIVENESS_STEPS}
      aria-valuenow={notice.step}
    >
      {#each Array.from({ length: LIVENESS_STEPS }, (_, i) => i + 1) as step (step)}
        <span class:done={step < notice.step} class:current={step === notice.step}></span>
      {/each}
    </div>
    <p class="step-count">Step {notice.step} of {LIVENESS_STEPS}</p>
  {/if}
</div>

<style>
  .prompt {
    padding: 1rem 1.25rem;
    border-left: 6px solid var(--rule);
    background: var(--sheet);
  }

  [role="status"] {
    margin: 0;
    font-family: var(--display);
    font-size: 1.35rem;
  }

  .present {
    border-color: var(--green);
    background: var(--green-wash);
    color: var(--green-deep);
    animation: arrive 0.4s ease-out;
  }

  .info {
    border-color: var(--navy);
  }

  .problem {
    border-color: var(--red);
    background: var(--red-wash);
    color: var(--red-ink);
  }

  .waiting {
    color: var(--muted);
  }

  .steps {
    display: grid;
    grid-template-columns: repeat(var(--steps), 1fr);
    gap: 0.35rem;
    margin-top: 0.85rem;
  }

  .steps span {
    height: 0.5rem;
    background: var(--rule);
  }

  .steps span.done {
    background: var(--navy);
  }

  .steps span.current {
    background: var(--navy);
    animation: pulse 1s ease-in-out infinite alternate;
  }

  .step-count {
    margin: 0.35rem 0 0;
    color: var(--muted);
    font-size: 0.9rem;
  }

  @keyframes arrive {
    from {
      transform: translateY(-0.25rem);
      opacity: 0.4;
    }
  }

  @keyframes pulse {
    to {
      opacity: 0.45;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .present,
    .steps span.current {
      animation: none;
    }
  }
</style>
