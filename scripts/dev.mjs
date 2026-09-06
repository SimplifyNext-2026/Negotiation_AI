import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

if (process.platform === "win32") {
  // Windows console signals do not use POSIX process groups.
  const { default: concurrently } = await import("concurrently");
  const { result } = concurrently([
    { name: "backend", command: "npm run dev:backend", prefixColor: "cyan" },
    { name: "frontend", command: "npm run dev:frontend", prefixColor: "green" },
  ]);
  await result.catch(() => { process.exitCode = 1; });
} else {
  startPosixServers();
}

function startPosixServers() {
  const require = createRequire(import.meta.url);
  const packagePath = require.resolve("concurrently/package.json");
  const cli = join(dirname(packagePath), require(packagePath).bin.concurrently);

  // Only this launcher receives terminal Ctrl+C. concurrently forwards SIGTERM
  // to its commands instead of sending additional SIGINTs to Uvicorn's worker.
  const child = spawn(process.execPath, [
    cli, "-n", "backend,frontend", "-c", "cyan,green",
    "npm run dev:backend", "npm run dev:frontend",
  ], { stdio: "inherit", detached: true });

  let stopping = false;
  let shutdownTimer;
  child.on("error", error => {
    console.error(`Could not start dev servers: ${error.message}`);
    process.exitCode = 1;
  });
  child.on("exit", code => {
    clearTimeout(shutdownTimer);
    process.exitCode = stopping ? 0 : code ?? 1;
  });
  for (const signal of ["SIGINT", "SIGTERM"]) {
    process.on(signal, () => {
      if (stopping) return;
      stopping = true;
      child.kill("SIGTERM");
      shutdownTimer = setTimeout(() => {
        console.error("Dev servers did not stop within 15 seconds; terminating their process group.");
        try {
          process.kill(-child.pid, "SIGKILL");
        } catch (error) {
          if (error.code !== "ESRCH") throw error;
        }
      }, 15_000);
      shutdownTimer.unref();
    });
  }
}
