#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import process from "node:process";

const repoRoot = process.cwd();
const [originalProjectRoot, projectJsonl, fileHistoryRoot] = process.argv.slice(2);
if (!originalProjectRoot || !projectJsonl || !fileHistoryRoot) {
  throw new Error(
    "Usage: node tools/restore-from-claude-file-history.mjs " +
      "<original-project-path> <project-jsonl> <file-history-dir>",
  );
}
const normalizedProjectRoot = originalProjectRoot
  .replaceAll("\\", "/")
  .replace(/^\/+/, "")
  .replace(/\/+$/, "");

const skipPrefixes = [
  ".venv/",
  "__pycache__/",
  "build/",
  "dist/",
  "temp/",
  "debrief/temp/",
  "tools/test_reports/",
];

const skipFiles = new Set([
  "config.json",
]);

function toRelativeProjectPath(rawPath) {
  if (!rawPath || typeof rawPath !== "string") {
    return null;
  }
  let normalized = rawPath.replaceAll("\\", "/").replace(/^\/+/, "");
  const lower = normalized.toLowerCase();
  const marker = normalizedProjectRoot.toLowerCase();
  if (!lower.startsWith(`${marker}/`)) {
    return null;
  }
  let rel = normalized.slice(normalizedProjectRoot.length + 1).replace(/^\/+/, "");
  if (!rel || rel.includes("..")) {
    return null;
  }
  if (skipFiles.has(rel)) {
    return null;
  }
  if (skipPrefixes.some((prefix) => rel.startsWith(prefix))) {
    return null;
  }
  return rel;
}

function readLatestSnapshot() {
  const body = fs.readFileSync(projectJsonl, "utf8");
  let latest = null;
  for (const line of body.split(/\r?\n/)) {
    if (!line.trim()) {
      continue;
    }
    let record;
    try {
      record = JSON.parse(line);
    } catch {
      continue;
    }
    if (record.type === "file-history-snapshot" && record.snapshot?.trackedFileBackups) {
      latest = record.snapshot.trackedFileBackups;
    }
  }
  if (!latest) {
    throw new Error(`No file-history-snapshot found in ${projectJsonl}`);
  }
  return latest;
}

function ensureParent(filePath) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
}

const snapshot = readLatestSnapshot();
let restored = 0;
let skippedMissing = 0;

for (const [rawPath, meta] of Object.entries(snapshot)) {
  const rel = toRelativeProjectPath(rawPath);
  if (!rel || !meta?.backupFileName) {
    continue;
  }

  const backupPath = path.join(fileHistoryRoot, meta.backupFileName);
  if (!fs.existsSync(backupPath)) {
    skippedMissing += 1;
    continue;
  }

  const target = path.join(repoRoot, rel);
  ensureParent(target);
  fs.copyFileSync(backupPath, target);
  restored += 1;
}

console.log(`Restored ${restored} files from ${fileHistoryRoot}`);
if (skippedMissing) {
  console.log(`Skipped ${skippedMissing} snapshot entries with missing backup files`);
}
