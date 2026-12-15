<!--
  An uncertain match, put to the Lecturer: the enrolled photo of each Student the face might
  be, to compare with the Student at the camera. Nobody is marked until the Lecturer chooses.
-->
<script lang="ts">
  import type { Candidate } from "../lib/api";

  type Props = {
    candidates: Candidate[];
    busy: boolean;
    onChoose: (student: Candidate) => void;
    onNone: () => void;
  };

  let { candidates, busy, onChoose, onNone }: Props = $props();

  const only = $derived(candidates.length === 1 ? candidates[0] : null);
</script>

<section class="confirmation" aria-labelledby="confirmation-heading">
  <h2 id="confirmation-heading">{only ? `Is this ${only.name}?` : "Which Student is this?"}</h2>
  <p class="hint">
    The camera isn't sure. Compare the Student in front of you with the Enrollment Photo before you
    mark them Present.
  </p>
  <ul>
    {#each candidates as student (student.id)}
      <li>
        <img src={student.photo} alt={`Enrollment Photo of ${student.name}`} />
        <span class="who">{student.name}<span class="matric">{student.matric_number}</span></span>
        <button type="button" onclick={() => onChoose(student)} disabled={busy}>
          Yes, this is {student.name}
        </button>
      </li>
    {/each}
  </ul>
  <div class="actions">
    <button type="button" class="quiet" onclick={onNone} disabled={busy}>
      {only ? `No, not ${only.name}` : "None of them"}
    </button>
  </div>
</section>

<style>
  .confirmation {
    padding: 1rem 1.25rem;
    border: 2px solid var(--navy);
    border-left-width: 6px;
    background: var(--sheet);
  }

  h2 {
    margin: 0 0 0.5rem;
  }

  ul {
    display: flex;
    flex-wrap: wrap;
    gap: 1.25rem;
    margin: 1rem 0;
    padding: 0;
    list-style: none;
  }

  li {
    display: grid;
    gap: 0.5rem;
    justify-items: start;
    width: 11rem;
  }

  img {
    width: 11rem;
    height: 13rem;
    object-fit: cover;
    border: 1px solid var(--rule);
    background: var(--paper);
  }

  .who {
    display: grid;
    font-weight: 600;
  }

  .matric {
    color: var(--muted);
    font-weight: 400;
  }
</style>
