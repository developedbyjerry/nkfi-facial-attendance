<script lang="ts">
  import { onDestroy, onMount } from "svelte";

  /**
   * The live camera: a webcam, or a phone through DroidCam or Iriun, which show up as
   * cameras too. With `onSnapshot`, a button hands each snapshot over as a base64 JPEG;
   * without it, the owner pulls frames itself with `frame()`.
   */
  let {
    onSnapshot,
    disabled = false,
    label = "Take snapshot",
  }: { onSnapshot?: (jpeg: string) => void; disabled?: boolean; label?: string } = $props();

  const MAX_WIDTH = 960; // plenty for a face, and keeps each snapshot well under 3 MB
  const FRAME_WIDTH = 640; // what the detector looks at anyway; small frames keep scanning quick

  let video = $state<HTMLVideoElement>();
  let stream: MediaStream | null = null;
  let cameras = $state<MediaDeviceInfo[]>([]);
  let cameraId = $state("");
  let ready = $state(false);
  let problem = $state("");

  function stop(): void {
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    ready = false;
  }

  async function start(deviceId: string): Promise<void> {
    stop();
    problem = "";
    if (!navigator.mediaDevices?.getUserMedia) {
      problem = "This browser can't use a camera. Open the app in Microsoft Edge or Chrome.";
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: deviceId ? { deviceId: { exact: deviceId } } : { width: { ideal: 1280 } },
        audio: false,
      });
      if (video) {
        video.srcObject = stream;
        await video.play();
      }
      ready = true;
      cameras = (await navigator.mediaDevices.enumerateDevices()).filter(
        (d) => d.kind === "videoinput",
      );
      cameraId = stream.getVideoTracks()[0]?.getSettings().deviceId ?? deviceId;
    } catch (error) {
      const name = error instanceof DOMException ? error.name : "";
      problem =
        name === "NotAllowedError"
          ? "The camera is blocked. Click the camera icon in the address bar, allow it, then reload."
          : name === "NotFoundError"
            ? "No camera found. Plug in a webcam, or start DroidCam or Iriun on the phone."
            : name === "NotReadableError"
              ? "Another program is using the camera. Close it, then choose the camera again."
              : "The camera didn't start. Check it's connected, then choose it again.";
    }
  }

  function draw(maxWidth: number): HTMLCanvasElement | null {
    if (!video || !ready || !video.videoWidth) return null;
    const scale = Math.min(1, maxWidth / video.videoWidth);
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas;
  }

  function snap(): void {
    const canvas = draw(MAX_WIDTH);
    if (canvas) onSnapshot?.(canvas.toDataURL("image/jpeg", 0.9).split(",")[1] ?? "");
  }

  /** The camera's current picture as a JPEG, or null while the camera isn't running. */
  export function frame(): Promise<Blob | null> {
    const canvas = draw(FRAME_WIDTH);
    if (!canvas) return Promise.resolve(null);
    return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
  }

  onMount(() => void start(""));
  onDestroy(stop);
</script>

<div class="camera">
  <div class="viewfinder" class:live={ready}>
    <!-- Mirrored like a mirror, so moving left looks like moving left; snapshots are not. -->
    <video bind:this={video} muted playsinline aria-label="Camera preview"></video>
    {#if ready}<span class="guide" aria-hidden="true"></span>{/if}
    {#if !ready && !problem}<p class="status">Starting the camera…</p>{/if}
    {#if problem}<p class="status problem" role="alert">{problem}</p>{/if}
  </div>

  <div class="controls">
    {#if cameras.length > 1}
      <div class="field">
        <label for="camera-choice">Camera</label>
        <select id="camera-choice" bind:value={cameraId} onchange={() => void start(cameraId)}>
          {#each cameras as camera, i (camera.deviceId)}
            <option value={camera.deviceId}>{camera.label || `Camera ${i + 1}`}</option>
          {/each}
        </select>
      </div>
    {/if}
    {#if problem}
      <button type="button" class="quiet" onclick={() => void start(cameraId)}>
        Try the camera again
      </button>
    {/if}
    {#if onSnapshot}
      <button type="button" onclick={snap} disabled={!ready || disabled}>{label}</button>
    {/if}
  </div>
</div>

<style>
  .camera {
    display: grid;
    gap: 1rem;
  }

  .viewfinder {
    position: relative;
    aspect-ratio: 4 / 3;
    max-width: 36rem;
    overflow: hidden;
    border: 2px solid var(--ink);
    background: var(--navy-deep);
  }

  video {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: cover;
    transform: scaleX(-1);
  }

  /* Where the face should sit: big enough, and straight on. */
  .guide {
    position: absolute;
    inset: 12% 31%;
    border: 2px dashed color-mix(in srgb, var(--sheet) 70%, transparent);
    border-radius: 50%;
    pointer-events: none;
  }

  .status {
    position: absolute;
    inset: auto 0 0;
    margin: 0;
    padding: 0.75rem 1rem;
    background: var(--sheet);
    color: var(--muted);
  }

  .status.problem {
    background: var(--red-wash);
    color: var(--red-ink);
  }

  .controls {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: 0.75rem 1.25rem;
  }

  .controls .field {
    min-width: 14rem;
  }
</style>
