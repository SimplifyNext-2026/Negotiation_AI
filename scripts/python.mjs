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
const child = spawn(python, ["-B", ...process.argv.slice(2)], { cwd: root, stdio: "inherit" });
child.on("error", () => { console.error("Could not start the project Python environment."); process.exitCode = 1; });
child.on("exit", code => { process.exitCode = code ?? 1; });
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill(signal));
