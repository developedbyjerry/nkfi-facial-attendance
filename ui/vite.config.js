import { svelte } from "@sveltejs/vite-plugin-svelte";
import { svelteTesting } from "@testing-library/svelte/vite";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [svelte(), svelteTesting()],
  build: {
    // FastAPI serves this folder at "/". It is git-ignored: CI and the release build it.
    outDir: "../nkfi_attendance/static/app",
    emptyOutDir: true,
  },
  server: {
    // `npm run dev` hot-reloads the UI and sends API calls to the app on its usual port.
    proxy: { "/api": "http://127.0.0.1:8765" },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts"],
  },
});
