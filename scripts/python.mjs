import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const python = fileURLToPath(new URL(
  process.platform === "win32" ? "../.venv/Scripts/python.exe" : "../.venv/bin/python",
  import.meta.url
));
if (!existsSync(python)) {
  console.error("Create .venv and install backend requirements before running this command.");
  process.exit(1);
}
const args = process.argv.slice(2);
const isServer = args[0] === "-m" && args[1] === "uvicorn";
// Keep the reloader and server out of the terminal's Ctrl+C process group.
// concurrently also signals the process tree; receiving SIGINT twice makes
// Uvicorn skip graceful shutdown and cancel the application's lifespan.
const isolatedServer = isServer && process.platform !== "win32";
const child = spawn(python, ["-B", ...args], {
  cwd: root,
  stdio: "inherit",
  detached: isolatedServer,
});
let stopping = false;
let shutdownTimer;
child.on("error", () => { console.error("Could not start the project Python environment."); process.exitCode = 1; });
child.on("exit", (code, signal) => {
  clearTimeout(shutdownTimer);
  process.exitCode = code ?? (stopping && ["SIGINT", "SIGTERM"].includes(signal) ? 0 : 1);
});
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => {
  if (stopping) return;
  stopping = true;
  // SIGTERM requests graceful shutdown without Uvicorn's repeated-SIGINT
  // force-exit behavior. The reloader shuts down its worker itself.
  child.kill(isServer ? "SIGTERM" : signal);
  if (isolatedServer) {
    shutdownTimer = setTimeout(() => {
      console.error("Backend did not stop within 10 seconds; terminating its process group.");
      try {
        process.kill(-child.pid, "SIGKILL");
      } catch (error) {
        if (error.code !== "ESRCH") throw error;
      }
    }, 10_000);
    shutdownTimer.unref();
  }
});
