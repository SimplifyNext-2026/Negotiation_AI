import { readdir, readFile } from "node:fs/promises";
import { extname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const frontendRoot = fileURLToPath(new URL("../", import.meta.url));
const sourceDirectories = ["app", "components", "services"];
const sourceExtensions = new Set([".css", ".ts", ".tsx"]);
const decoder = new TextDecoder("utf-8", { fatal: true });
const suspiciousCodePoints = new Map([
  [0xfffd, "Unicode replacement character"],
  [0x00c2, "stray Latin-1 marker"],
  [0x00c3, "stray Latin-1 marker"],
  [0x00e2, "common smart-punctuation mojibake marker"],
  [0x00f0, "common emoji mojibake marker"]
]);

const failures = [];

for (const directory of sourceDirectories) {
  for (const filePath of await sourceFiles(join(frontendRoot, directory))) {
    const bytes = await readFile(filePath);
    const displayPath = relative(frontendRoot, filePath);
    let text;

    try {
      text = decoder.decode(bytes);
    } catch {
      failures.push(`${displayPath}: invalid UTF-8`);
      continue;
    }

    if (bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf) {
      failures.push(`${displayPath}: unexpected UTF-8 byte-order mark`);
    }

    for (const [index, character] of Array.from(text).entries()) {
      const codePoint = character.codePointAt(0);
      if (codePoint >= 0x80 && codePoint <= 0x9f) {
        failures.push(`${displayPath}: C1 control character at character ${index + 1}`);
      } else if (suspiciousCodePoints.has(codePoint)) {
        failures.push(`${displayPath}: ${suspiciousCodePoints.get(codePoint)} at character ${index + 1}`);
      }
    }
  }
}

if (failures.length > 0) {
  console.error("Frontend encoding check failed:\n" + failures.map((failure) => `- ${failure}`).join("\n"));
  process.exitCode = 1;
} else {
  console.log("Frontend source is valid UTF-8 with no known mojibake markers.");
}

async function sourceFiles(directoryPath) {
  const files = [];
  for (const entry of await readdir(directoryPath, { withFileTypes: true })) {
    const entryPath = join(directoryPath, entry.name);
    if (entry.isDirectory()) {
      files.push(...await sourceFiles(entryPath));
    } else if (entry.isFile() && sourceExtensions.has(extname(entry.name))) {
      files.push(entryPath);
    }
  }
  return files;
}
