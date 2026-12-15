<script lang="ts">
  import Camera from "../components/Camera.svelte";
  import {
    addFaceSnapshots,
    checkSnapshot,
    enrollFace,
    errorText,
    lookAlikeOf,
    type FaceEnrollment,
    type LookAlike,
    type Student,
  } from "../lib/api";
  import { stillNeeded } from "../lib/enrollment";
  import { say } from "../lib/notice.svelte";

  let {
    student,
    enrollment,
    onDone,
    onBack,
  }: {
    student: Student;
    enrollment: FaceEnrollment | null;
    onDone: () => void;
    onBack: () => void;
  } = $props();

  const adding = $derived(enrollment !== null);

  let idCardChecked = $state(false);
  let consentGiven = $state(false);
  // Each snapshot gets its own id: two frames from a still camera can be byte-identical.
  let snapshots = $state<{ id: number; jpeg: string }[]>([]);
  let nextId = 0;
  let checking = $state(false);
  let saving = $state(false);
  let lookAlike = $state<LookAlike | null>(null);
  let differentFrom = $state<number[]>([]);

  const needed = $derived(
    adding
      ? stillNeeded({ adding: true, snapshots: snapshots.length })
      : stillNeeded({ idCardChecked, consentGiven, snapshots: snapshots.length }),
  );

  const jpeg = (base64: string) => `data:image/jpeg;base64,${base64}`;

  async function take(snapshot: string): Promise<void> {
    checking = true;
    try {
      const check = await checkSnapshot(snapshot);
      if (check.usable) {
        snapshots = [...snapshots, { id: nextId++, jpeg: snapshot }];
        say(`Snapshot ${snapshots.length} taken.`);
      } else {
        say(`That snapshot can't be used. ${check.problem}.`, "error");
      }
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      checking = false;
    }
  }

  function remove(index: number): void {
    snapshots = snapshots.filter((_, i) => i !== index);
    say(`Snapshot ${index + 1} removed.`);
  }

  async function save(): Promise<void> {
    saving = true;
    try {
      const result = adding
        ? await addFaceSnapshots(student.id, {
            snapshots: snapshots.map((s) => s.jpeg),
            different_from: differentFrom,
          })
        : await enrollFace(student.id, {
            id_card_checked: idCardChecked,
            consent_given: consentGiven,
            snapshots: snapshots.map((s) => s.jpeg),
            different_from: differentFrom,
          });
      say(
        adding
          ? `${snapshots.length} more snapshot${snapshots.length === 1 ? "" : "s"} added for ${student.name}.`
          : `${student.name} is enrolled, with ${result.snapshots} snapshots.`,
      );
      onDone();
    } catch (error) {
      lookAlike = lookAlikeOf(error);
      // A look-alike gets its own panel with both faces; any other refusal goes in the notice.
      say(lookAlike ? "" : errorText(error), "error");
    } finally {
      saving = false;
    }
  }

  function confirmDifferent(): void {
    if (!lookAlike) return;
    differentFrom = [...differentFrom, lookAlike.id];
    lookAlike = null;
    void save();
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to Students</button>
<h1>{adding ? "Add snapshots" : "Face Enrollment"}</h1>
<p class="lede">
  {student.name}, {student.matric_number}, {student.level}.
  {adding
    ? `Enrolled with ${enrollment?.snapshots} snapshots. Add more when their appearance has changed.`
    : "Confirm who they are, then take at least three snapshots of their face."}
</p>

{#if lookAlike}
  <section class="look-alike" aria-labelledby="look-alike-title">
    <h2 id="look-alike-title">Is this the same person?</h2>
    <p>
      This face looks like {lookAlike.name}, who is already enrolled. One person must not be
      enrolled under two Matric Numbers. Compare the faces, and check the school ID card again.
    </p>
    <div class="faces">
      <figure>
        <img src={jpeg(lookAlike.photo)} alt={`Enrollment photo of ${lookAlike.name}`} />
        <figcaption>
          {lookAlike.name}<span>
            {lookAlike.matric_number}, {lookAlike.department}, already enrolled
          </span>
        </figcaption>
      </figure>
      <figure>
        <img src={jpeg(snapshots[0].jpeg)} alt={`First snapshot of ${student.name}`} />
        <figcaption>
          {student.name}<span>{student.matric_number}, being enrolled</span>
        </figcaption>
      </figure>
    </div>
    <div class="actions">
      <button type="button" onclick={confirmDifferent} disabled={saving}>
        They are different people: {adding ? "add the snapshots" : `enroll ${student.name}`}
      </button>
      <button type="button" class="quiet" onclick={onBack}>Stop and check their identity</button>
    </div>
  </section>
{:else}
  {#if !adding}
    <fieldset class="checks">
      <legend>Before you take any snapshot</legend>
      <label>
        <input type="checkbox" bind:checked={idCardChecked} />
        <span>
          I have checked {student.name}'s school ID card, and its Matric Number is
          {student.matric_number}.
        </span>
      </label>
      <label>
        <input type="checkbox" bind:checked={consentGiven} />
        <span>
          {student.name} agrees to their face being used to take attendance at NKFI.
          <span class="hint">
            Ask them. The Nigeria Data Protection Act 2023 needs their consent before Face
            Enrollment. If they say no, stop here.
          </span>
        </span>
      </label>
    </fieldset>
  {/if}

  <section aria-labelledby="camera-title">
    <h2 id="camera-title">Snapshots</h2>
    <p class="hint">
      Seat the Student facing the camera in good light, with their face inside the oval. Take each
      snapshot with the head tilted a little differently, still facing the camera.
    </p>
    <Camera
      onSnapshot={(snapshot) => void take(snapshot)}
      disabled={checking || saving || (!adding && !(idCardChecked && consentGiven))}
      label={checking ? "Checking the snapshot…" : "Take snapshot"}
    />

    {#if snapshots.length > 0}
      <ol class="snapshots">
        {#each snapshots as snapshot, i (snapshot.id)}
          <li>
            <img src={jpeg(snapshot.jpeg)} alt={`Snapshot ${i + 1} of ${student.name}`} />
            <button
              type="button"
              class="quiet"
              aria-label={`Remove snapshot ${i + 1}`}
              onclick={() => remove(i)}
              disabled={saving}
            >
              Remove
            </button>
          </li>
        {/each}
      </ol>
    {/if}
  </section>

  <div class="actions">
    <button type="button" onclick={() => void save()} disabled={saving || needed.length > 0}>
      {saving
        ? "Saving…"
        : adding
          ? snapshots.length === 0
            ? "Add snapshots"
            : `Add ${snapshots.length} snapshot${snapshots.length === 1 ? "" : "s"}`
          : `Enroll ${student.name}`}
    </button>
    {#if needed.length > 0}
      <p class="hint" aria-live="polite">Still to do: {needed.join(", ").toLowerCase()}.</p>
    {/if}
  </div>
{/if}

<style>
  h2 {
    margin-top: 2rem;
  }

  .checks {
    display: grid;
    gap: 1rem;
    margin: 2rem 0 0;
    padding: 1.25rem 0 0;
    border: 0;
    border-top: 2px solid var(--ink);
  }

  /* Floated, so the fieldset's top rule runs unbroken above it like the other entries. */
  .checks legend {
    float: left;
    width: 100%;
    padding: 0 0 0.25rem;
    font-family: var(--display);
    font-size: 1.25rem;
  }

  .checks label {
    clear: both;
    display: flex;
    gap: 0.75rem;
    align-items: start;
    max-width: 44rem;
    cursor: pointer;
  }

  .checks input {
    flex-shrink: 0;
    width: 1.35rem;
    height: 1.35rem;
    margin-top: 0.1rem;
    accent-color: var(--green);
  }

  .checks .hint {
    display: block;
    margin-top: 0.25rem;
  }

  section > .hint {
    margin-bottom: 1rem;
    max-width: 44rem;
  }

  .snapshots {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem;
    margin: 1.5rem 0 0;
    padding: 0;
    list-style: none;
    counter-reset: snapshot;
  }

  .snapshots li {
    display: grid;
    gap: 0.25rem;
    justify-items: start;
    counter-increment: snapshot;
  }

  .snapshots li::before {
    content: "Snapshot " counter(snapshot);
    font-size: 0.9rem;
    color: var(--muted);
  }

  .snapshots img {
    width: 8.5rem;
    aspect-ratio: 4 / 3;
    object-fit: cover;
    border: 1px solid var(--rule);
  }

  .actions .hint {
    align-self: center;
  }

  .look-alike {
    margin-top: 2rem;
    padding: 1.25rem 1.5rem 1.5rem;
    border-left: 4px solid var(--red);
    background: var(--red-wash);
  }

  .look-alike h2 {
    margin-top: 0;
  }

  .look-alike p {
    max-width: 44rem;
  }

  .faces {
    display: flex;
    flex-wrap: wrap;
    gap: 1.5rem;
    margin-top: 1.25rem;
  }

  .faces figure {
    margin: 0;
  }

  .faces img {
    display: block;
    width: 15rem;
    aspect-ratio: 3 / 4;
    object-fit: cover;
    border: 2px solid var(--ink);
    background: var(--sheet);
  }

  .faces figcaption {
    margin-top: 0.5rem;
    font-family: var(--display);
    font-size: 1.15rem;
  }

  .faces figcaption span {
    display: block;
    font-family: var(--body);
    font-size: 0.9rem;
    color: var(--muted);
  }
</style>
