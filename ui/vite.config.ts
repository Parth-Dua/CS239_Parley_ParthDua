import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Traces are read from ../traces at build time (import.meta.glob), so allow serving the repo root.
export default defineConfig({
  plugins: [react()],
  // Bind IPv4 explicitly and never silently move to another port (5173 is also used by other course tools).
  server: { host: "127.0.0.1", port: 5173, strictPort: true, fs: { allow: [".."] } },
  build: { chunkSizeWarningLimit: 2000 }, // the bundled traces dominate the bundle size
});
