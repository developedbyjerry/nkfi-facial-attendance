<!--
  Download an Attendance Sheet in Excel or PDF: two buttons, for the screen's own row of
  actions. Each sheet carries a Verification Code, which the HOD is told once it is saved.
-->
<script lang="ts">
  import { errorText, type DownloadedSheet, type SheetFormat } from "../lib/api";
  import { saveFile } from "../lib/devices";
  import { say } from "../lib/notice.svelte";

  type Props = { download: (format: SheetFormat) => Promise<DownloadedSheet> };

  let { download }: Props = $props();

  let busy = $state(false);

  async function save(format: SheetFormat): Promise<void> {
    busy = true;
    try {
      const sheet = await download(format);
      saveFile(sheet.name, sheet.file);
      say(
        `Saved ${sheet.name}. Its Verification Code is ${sheet.code}: check it under Verification Codes whenever a copy comes back to you.`,
      );
    } catch (error) {
      say(errorText(error), "error");
    } finally {
      busy = false;
    }
  }
</script>

<button type="button" disabled={busy} onclick={() => save("xlsx")}>Download Excel sheet</button>
<button type="button" disabled={busy} onclick={() => save("pdf")}>Download PDF sheet</button>
