/// <reference types="vitest/config" />
import { execFileSync } from "node:child_process";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/** The application's own identity: the git commit its source was built from, marked when the app source differs from that commit.
 *  It is separate from the data identities (analysis release, experiments summary, data build), which travel with the data file. */
function appRevision(): string {
  try {
    const git = (args: string[]) => execFileSync("git", args, { cwd: import.meta.dirname, stdio: ["ignore", "pipe", "ignore"] }).toString().trim();
    const commit = git(["rev-parse", "--short=12", "HEAD"]);
    const dirty = git(["status", "--porcelain", "--", "src", "index.html", "package.json", "package-lock.json", "vite.config.ts"]);
    return dirty ? `${commit} with uncommitted app changes` : commit;
  } catch {
    return "unknown (built outside a git checkout)";
  }
}

export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  define: { __APP_REVISION__: JSON.stringify(appRevision()) },
  build: { target: "es2022", sourcemap: false },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"] },
});
