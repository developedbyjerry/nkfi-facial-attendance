<!--
  Boxed PIN entry: one real input, drawn as four character boxes like a printed
  school form. The input sits invisibly on top and takes every click and keypress.
-->
<script lang="ts">
  type Props = {
    id: string;
    label: string;
    value?: string;
  };

  let { id, label, value = $bindable("") }: Props = $props();

  const LENGTH = 4;
  const BOXES = Array.from({ length: LENGTH }, (_, i) => i);
  let input: HTMLInputElement;

  export function focus(): void {
    input.focus();
  }

  function keepDigits(event: Event & { currentTarget: HTMLInputElement }): void {
    value = event.currentTarget.value.replace(/\D/g, "").slice(0, LENGTH);
    event.currentTarget.value = value;
  }
</script>

<label for={id}>{label}</label>
<div class="pin">
  <input
    bind:this={input}
    {id}
    {value}
    oninput={keepDigits}
    class="pin-input"
    type="password"
    inputmode="numeric"
    autocomplete="off"
    pattern={`\\d{${LENGTH}}`}
    maxlength={LENGTH}
    required
  />
  {#each BOXES as i (i)}
    <span
      class="pin-box"
      class:filled={i < value.length}
      class:current={i === Math.min(value.length, LENGTH - 1)}
      aria-hidden="true"
    >
      {i < value.length ? "●" : ""}
    </span>
  {/each}
</div>

<style>
  label {
    display: block;
    margin: 1.5rem 0 0.5rem;
    font-weight: 600;
  }

  label:first-child {
    margin-top: 0;
  }

  .pin {
    position: relative;
    display: inline-grid;
    grid-template-columns: repeat(4, 3.5rem);
    gap: 0.5rem;
  }

  .pin-box {
    display: grid;
    place-items: center;
    height: 4rem;
    border: 2px solid var(--ink);
    background: var(--sheet);
    font-family: var(--display);
    font-size: 2rem;
    font-variant-numeric: tabular-nums;
    transition: background-color 120ms ease-out;
  }

  .pin-box.filled {
    background: var(--green-wash);
  }

  .pin:focus-within .pin-box.current {
    border-color: var(--green);
    box-shadow: inset 0 0 0 2px var(--green);
  }

  .pin-input {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    opacity: 0;
    font-size: 16px;
    cursor: text;
  }

  @media (max-width: 34rem) {
    .pin {
      grid-template-columns: repeat(4, 3rem);
    }
  }
</style>
