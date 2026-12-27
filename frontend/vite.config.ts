import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // The backend's CORS settings expect this exact port.
  server: { port: 5173, strictPort: true },
  test: { environment: "jsdom", setupFiles: "./src/test/setup.ts" },
});
