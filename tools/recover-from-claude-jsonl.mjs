#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import process from "node:process";

const repoRoot = process.cwd();
const sourceDirs = process.argv.slice(2);
const originalProjectRoot = process.env.DEBRIEF_RECOVERY_PROJECT_ROOT;
if (!originalProjectRoot || sourceDirs.length === 0) {
  throw new Error(
    "Usage: DEBRIEF_RECOVERY_PROJECT_ROOT=<original-project-path> " +
      "node tools/recover-from-claude-jsonl.mjs <claude-project-dir> [...]",
  );
}
const roots = sourceDirs;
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
];

const skipFiles = new Set([
  "config.json",
]);

const textToolNames = new Set(["Write", "Edit", "MultiEdit"]);
const seenToolUseIds = new Set();
const operations = [];

function listJsonlFiles(dir) {
  if (!fs.existsSync(dir)) {
    return [];
  }
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === "memory" || entry.name === "workflows") {
        continue;
      }
      out.push(...listJsonlFiles(full));
    } else if (entry.isFile() && entry.name.endsWith(".jsonl")) {
      out.push(full);
    }
  }
  return out;
}

function toRelativeProjectPath(rawPath) {
  if (!rawPath || typeof rawPath !== "string") {
    return null;
  }

  let normalized = rawPath.replaceAll("\\", "/");
  normalized = normalized.replace(/^\/+/, "");

  const lower = normalized.toLowerCase();
  const marker = normalizedProjectRoot.toLowerCase();
  if (!lower.startsWith(`${marker}/`)) {
    return null;
  }
  let rel = normalized.slice(normalizedProjectRoot.length + 1);

  if (!rel || rel.includes("..")) {
    return null;
  }

  rel = rel.replace(/^\/+/, "");
  if (!rel) {
    return null;
  }

  if (skipFiles.has(rel)) {
    return null;
  }

  for (const prefix of skipPrefixes) {
    if (rel.startsWith(prefix)) {
      return null;
    }
  }

  return rel;
}

function readJsonl(file) {
  const body = fs.readFileSync(file, "utf8");
  const lines = body.split(/\r?\n/);
  lines.forEach((line, index) => {
    if (!line.trim()) {
      return;
    }

    let record;
    try {
      record = JSON.parse(line);
    } catch {
      return;
    }

    const chunks = record?.message?.content;
    if (!Array.isArray(chunks)) {
      return;
    }

    for (const chunk of chunks) {
      if (chunk?.type !== "tool_use" || !textToolNames.has(chunk.name)) {
        continue;
      }
      if (chunk.id && seenToolUseIds.has(chunk.id)) {
        continue;
      }
      if (chunk.id) {
        seenToolUseIds.add(chunk.id);
      }

      const rel = toRelativeProjectPath(chunk.input?.file_path);
      if (!rel) {
        continue;
      }

      operations.push({
        name: chunk.name,
        rel,
        input: chunk.input ?? {},
        timestamp: record.timestamp ?? "",
        source: file,
        line: index + 1,
      });
    }
  });
}

function ensureParent(filePath) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
}

function applySingleEdit(content, oldString, newString, replaceAll, op) {
  if (typeof oldString !== "string" || typeof newString !== "string") {
    throw new Error(`Malformed Edit in ${op.rel}:${op.line}`);
  }

  if (oldString === "") {
    return newString + content;
  }

  if (!content.includes(oldString)) {
    if (content.includes(newString)) {
      return content;
    }
    throw new Error(`old_string not found for ${op.name} ${op.rel} from ${op.source}:${op.line}`);
  }

  if (replaceAll) {
    return content.split(oldString).join(newString);
  }
  return content.replace(oldString, newString);
}

function applyOperation(op, state, stats, warnings) {
  if (op.name === "Write") {
    if (typeof op.input.content !== "string") {
      warnings.push(`Skipped Write without text content: ${op.rel}`);
      return;
    }
    state.set(op.rel, op.input.content);
    stats.write += 1;
    return;
  }

  if (!state.has(op.rel)) {
    warnings.push(`Skipped ${op.name} before file existed: ${op.rel} (${op.source}:${op.line})`);
    return;
  }

  let content = state.get(op.rel);
  try {
    if (op.name === "Edit") {
      content = applySingleEdit(
        content,
        op.input.old_string,
        op.input.new_string,
        Boolean(op.input.replace_all),
        op,
      );
      stats.edit += 1;
    } else if (op.name === "MultiEdit") {
      const edits = op.input.edits;
      if (!Array.isArray(edits)) {
        throw new Error(`Malformed MultiEdit in ${op.rel}:${op.line}`);
      }
      for (const edit of edits) {
        content = applySingleEdit(
          content,
          edit.old_string,
          edit.new_string,
          Boolean(edit.replace_all),
          op,
        );
      }
      stats.multiEdit += 1;
    }
    state.set(op.rel, content);
  } catch (error) {
    warnings.push(error.message);
  }
}

for (const root of roots) {
  for (const file of listJsonlFiles(root)) {
    readJsonl(file);
  }
}

operations.sort((a, b) => {
  const byTime = a.timestamp.localeCompare(b.timestamp);
  if (byTime !== 0) {
    return byTime;
  }
  return a.source.localeCompare(b.source) || a.line - b.line;
});

const state = new Map();
const stats = { write: 0, edit: 0, multiEdit: 0 };
const warnings = [];

for (const op of operations) {
  applyOperation(op, state, stats, warnings);
}

for (const [rel, content] of state.entries()) {
  const target = path.join(repoRoot, rel);
  ensureParent(target);
  fs.writeFileSync(target, content, "utf8");
}

console.log(`Recovered ${state.size} files into ${repoRoot}`);
console.log(`Applied ${stats.write} Write, ${stats.edit} Edit, ${stats.multiEdit} MultiEdit operations`);
if (warnings.length) {
  console.log(`Warnings (${warnings.length}):`);
  for (const warning of warnings.slice(0, 80)) {
    console.log(`- ${warning}`);
  }
  if (warnings.length > 80) {
    console.log(`- ... ${warnings.length - 80} more`);
  }
}
