<script lang="ts">
  import { onMount, tick } from "svelte";

  import SelectField from "../components/SelectField.svelte";
  import StudentChecklist from "../components/StudentChecklist.svelte";
  import TextField from "../components/TextField.svelte";
  import {
    createStudent,
    errorText,
    LEFT_REASONS,
    LEVELS,
    listFaceEnrollments,
    listStudents,
    promoteStudents,
    recordDeparture,
    type DepartmentRef,
    type FaceEnrollment,
    type LeftReason,
    type Level,
    type Student,
  } from "../lib/api";
  import { formatDayOf } from "../lib/dates";
  import { say } from "../lib/notice.svelte";

  let {
    department,
    onEnroll,
    onBack,
  }: {
    department: DepartmentRef;
    onEnroll: (student: Student, enrollment: FaceEnrollment | null) => void;
    onBack: () => void;
  } = $props();

  const generalStudies = $derived(department.code === "GNS");

  let students = $state<Student[]>([]);
  let enrollments = $state<Map<number, FaceEnrollment>>(new Map());
  let matricNumber = $state("");
  let name = $state("");
  let level = $state<Level>("ND I");
  let busy = $state(false);
  /** The ND I Students ticked for Promotion: all of them until the HOD unticks exceptions. */
  let promoting = $state<number[]>([]);
  /** The Student being marked as left, and why. */
  let leaving = $state<Student | null>(null);
  let leftReason = $state<LeftReason | undefined>(undefined);

  const current = $derived(students.filter((s) => !s.left));
  const departed = $derived(students.filter((s) => s.left));
  const inNdI = $derived(current.filter((s) => s.level === "ND I"));

  const load = () =>
    Promise.all([listStudents(), listFaceEnrollments()])
      .then(([list, enrolled]) => {
        students = list;
        enrollments = new Map(enrolled.map((e) => [e.student_id, e]));
        promoting = list.filter((s) => !s.left && s.level === "ND I").map((s) => s.id);
      })
      .catch((error: unknown) => say(errorText(error), "error"));

  onMount(load);

  const plural = (n: number) => `${n} Student${n === 1 ? "" : "s"}`;

  /** "Graduated on 11 Jan 2027". */
  function leftNote(student: Student): string {
    if (!student.left) return "";
    const reason = LEFT_REASONS.find((r) => r.value === student.left?.reason)?.label;
    return `${reason} on ${formatDayOf(student.left.left_at)}`;
  }

  async function act(work: () => Promise<string>): Promise<void> {
    busy = true;
    try {
      say(await work());
      await load();
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }

  function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    return act(async () => {
      const student = await createStudent({ matric_number: matricNumber, name, level });
      matricNumber = "";
      name = "";
      return `${student.name} (${student.matric_number}) added.`;
    });
  }

  function promote(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    return act(async () => {
      const { promoted } = await promoteStudents(promoting);
      return `${plural(promoted)} promoted to ND II.`;
    });
  }

  async function startLeaving(student: Student): Promise<void> {
    leaving = student;
    leftReason = undefined;
    await tick();
    document.getElementById("left-reason")?.focus();
  }

  function markLeft(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const student = leaving;
    const reason = leftReason;
    if (!student) return Promise.resolve();
    if (!reason) {
      say("Choose why they left: graduated, withdrew or expelled.", "error");
      return Promise.resolve();
    }
    return act(async () => {
      await recordDeparture(student.id, reason);
      leaving = null;
      return `${student.name} has left NKFI. Their face data is deleted; their attendance stays under ${student.matric_number}.`;
    });
  }
</script>

<button type="button" class="quiet back" onclick={onBack}>Back to your Department</button>
<h1>Students</h1>
<p class="lede">
  {generalStudies
    ? "Every Department's Students, for registering onto General Studies Courses. Each Student's own Department adds them."
    : "Your Department's Students. Enroll each one's face before their first Class Session."}
</p>

{#if current.length === 0}
  <p class="empty">
    {generalStudies
      ? "No Department has added Students yet."
      : "No Students yet. Add the first one below."}
  </p>
{:else}
  <ul class="register">
    {#each current as student (student.id)}
      {@const enrollment = enrollments.get(student.id) ?? null}
      <li class="row">
        <span class="line-name">
          {student.name}<span class="line-detail">
            {student.matric_number}, {generalStudies
              ? `${student.department}, `
              : ""}{student.level}
          </span>
        </span>
        <span class="status">
          <span class="line-note" class:unset={!enrollment}>
            {enrollment ? `Enrolled, ${enrollment.snapshots} snapshots` : "Not enrolled"}
          </span>
          {#if !generalStudies}
            <button
              type="button"
              aria-label={`${enrollment ? "Add snapshots for" : "Enroll the face of"} ${student.name}`}
              onclick={() => onEnroll(student, enrollment)}
            >
              {enrollment ? "Add snapshots" : "Enroll face"}
            </button>
            <button
              type="button"
              class="quiet"
              aria-label={`Mark ${student.name} as left`}
              onclick={() => startLeaving(student)}
            >
              Mark as left
            </button>
          {/if}
        </span>
      </li>
    {/each}
  </ul>
{/if}

{#if leaving}
  <form class="entry" aria-labelledby="leaving-title" onsubmit={markLeft}>
    <h2 id="leaving-title">Mark {leaving.name} as left</h2>
    <p class="hint">
      Their face data and Enrollment Photo are deleted, and can't be recovered. Their attendance
      history stays under {leaving.matric_number}.
    </p>
    <SelectField
      id="left-reason"
      label="Why they left"
      placeholder="Choose one"
      options={LEFT_REASONS}
      bind:value={leftReason}
    />
    <div class="actions">
      <button type="submit" class="danger" disabled={busy}>
        Mark as left and delete face data
      </button>
      <button type="button" class="quiet" onclick={() => (leaving = null)}>Cancel</button>
    </div>
  </form>
{/if}

{#if !generalStudies && inNdI.length > 0}
  <form class="entry" aria-labelledby="promotion-title" onsubmit={promote}>
    <h2 id="promotion-title">Promote to ND II</h2>
    <p class="hint">
      At the start of the academic year. Untick anyone repeating ND I: they stay where they are.
      Face Enrollments are kept.
    </p>
    <StudentChecklist legend="ND I Students to promote" students={inNdI} bind:chosen={promoting} />
    <div class="actions">
      <button type="submit" disabled={busy || promoting.length === 0}>
        Promote {plural(promoting.length)} to ND II
      </button>
    </div>
  </form>
{/if}

{#if !generalStudies}
  <form class="entry" onsubmit={add}>
    <h2>Add a Student</h2>
    <TextField
      id="student-matric"
      label="Matric Number"
      placeholder="NKFI/ND/2025/Auto/001"
      bind:value={matricNumber}
    />
    <TextField id="student-name" label="Full name" bind:value={name} />
    <SelectField
      id="student-level"
      label="Level"
      options={LEVELS.map((l) => ({ value: l, label: l }))}
      bind:value={level}
    />
    <div class="actions"><button type="submit" disabled={busy}>Add Student</button></div>
  </form>
{/if}

{#if departed.length > 0}
  <section class="departed">
    <h2>Left NKFI</h2>
    <p class="hint">Kept for their attendance history. Their face data has been deleted.</p>
    <ul class="register" aria-label="Students who have left NKFI">
      {#each departed as student (student.id)}
        <li>
          <span class="line-name">
            {student.name}<span class="line-detail">
              {student.matric_number}, {generalStudies
                ? `${student.department}, `
                : ""}{student.level}
            </span>
          </span>
          <span class="line-note">{leftNote(student)}</span>
        </li>
      {/each}
    </ul>
  </section>
{/if}

<style>
  .status {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: end;
    gap: 0.25rem 1rem;
  }

  .line-note.unset {
    color: var(--red);
    font-weight: 600;
  }

  .departed {
    margin-top: 2.5rem;
  }

  .departed h2 {
    margin: 0 0 0.25rem;
  }

  .departed .hint {
    margin-bottom: 0.75rem;
  }

  .danger {
    background: var(--red);
  }

  .danger:hover {
    background: var(--red);
    filter: brightness(0.9);
  }
</style>
