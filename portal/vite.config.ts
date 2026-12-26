import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const flask = "http://127.0.0.1:5000";

export default defineConfig(({ command }) => ({
  plugins: [react()],
  // Flask serves the built files from its own static folder.
  base: command === "build" ? "/static/portal/" : "/business/",
  build: { outDir: "../app/static/portal", emptyOutDir: true },
  server: {
    proxy: Object.fromEntries(
      [
        "/api",
        "/dashboard",
        "/login",
        "/logout",
        "/static/css",
        "/static/images",
      ].map((path) => [path, flask]),
    ),
  },
  test: { environment: "jsdom", setupFiles: "./src/testing/setup.ts" },
}));
