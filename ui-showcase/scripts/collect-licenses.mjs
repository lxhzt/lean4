import { copyFile, mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";

const nodeModules = path.resolve("node_modules");
const outputRoot = path.resolve("licenses", "dependencies");
const candidates = [
  "LICENSE", "LICENSE.md", "LICENSE.txt",
  "LICENCE", "LICENCE.md", "LICENCE.txt",
  "NOTICE", "NOTICE.md", "NOTICE.txt",
  "COPYING", "COPYING.txt"
];

await rm(outputRoot, { recursive: true, force: true });
await mkdir(outputRoot, { recursive: true });

let packageCount = 0;
let copiedFileCount = 0;

function safeName(value) {
  return String(value).replace(/[^a-zA-Z0-9._@+-]/g, "_").replaceAll("/", "_");
}

async function visit(directory) {
  let entries;
  try {
    entries = await readdir(directory, { withFileTypes: true });
  } catch {
    return;
  }

  const packageJson = path.join(directory, "package.json");
  try {
    const metadata = JSON.parse(await readFile(packageJson, "utf8"));
    if (metadata.name) {
      const id = safeName(metadata.name + "@" + (metadata.version || "unknown"));
      const destination = path.join(outputRoot, id);
      await mkdir(destination, { recursive: true });
      const license = typeof metadata.license === "string"
        ? metadata.license
        : JSON.stringify(metadata.license || "UNSPECIFIED");
      await writeFile(
        path.join(destination, "PACKAGE.txt"),
        [
          metadata.name + "@" + (metadata.version || "unknown"),
          "License: " + license,
          "Repository: " + (metadata.repository?.url || "not specified"),
          ""
        ].join("\n"),
        "utf8"
      );
      packageCount += 1;

      for (const filename of candidates) {
        try {
          await copyFile(
            path.join(directory, filename),
            path.join(destination, filename)
          );
          copiedFileCount += 1;
        } catch {
          // A package may not ship a separate license/notice file.
        }
      }
    }
  } catch {
    // Not every directory in node_modules is a package.
  }

  for (const entry of entries) {
    if (entry.isDirectory() && entry.name !== ".bin") {
      await visit(path.join(directory, entry.name));
    }
  }
}

await visit(nodeModules);
console.log(
  "Collected license metadata for " + packageCount +
  " packages and copied " + copiedFileCount + " license/notice files."
);
