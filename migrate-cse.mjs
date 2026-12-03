#!/usr/bin/env node
// Find Google Custom Search JSON API calls in a codebase and move them to SpecStream.
//
// Google ends the Custom Search JSON API for existing customers on January 1, 2027.
// SpecStream answers the same request at https://api.specstream.ai/customsearch/v1 in
// Google's own response shape (items[], searchInformation, queries.nextPage), so only the
// host changes.
//
//   node migrate-cse.mjs [PATH]            dry run: report and diff, writes nothing
//   node migrate-cse.mjs [PATH] --apply    rewrite endpoint URLs in place
//   node migrate-cse.mjs [PATH] --json     machine readable report
//
// No dependencies beyond Node.js 18+.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const VERSION = "1.0.0";
export const NEW_HOST = "https://api.specstream.ai";

const ENDPOINT_SRC =
  "(?<scheme>https?://)(?<host>www\\.googleapis\\.com|customsearch\\.googleapis\\.com)" +
  "(?<path>/customsearch/v1(?:/siterestrict)?)\\b";

const SDK_PATTERNS = [
  ["python-google-api-client", /build\(\s*['"]customsearch['"]/,
    "googleapiclient build('customsearch', ...): call the REST endpoint directly, " +
    "GET https://api.specstream.ai/customsearch/v1?key=SPECSTREAM_KEY&q=..., the response " +
    "keeps Google's shape (items[], searchInformation, queries.nextPage)."],
  ["node-googleapis", /\bcustomsearch\(\s*(?:['"]v1['"]|\{)/,
    "googleapis customsearch(...): pass rootUrl 'https://api.specstream.ai/' in the options, " +
    "or call GET https://api.specstream.ai/customsearch/v1 directly."],
  ["cse-list-call", /\.cse\(\)\s*\.(?:list|siterestrict)\b|\bcse\.(?:list|siterestrict)\(/,
    "Custom Search client call: same response fields at https://api.specstream.ai/customsearch/v1."],
];

export const KEY_NOTE =
  "Use a SpecStream API key in key= (or X-Goog-Api-Key, or a Bearer token): a Google key " +
  "returns 401. cx is accepted and ignored. Get a key with $2 free credit, no card: " +
  "https://specstream.ai/tools/google-cse-migrator";

const SKIP_DIRS = new Set([".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env",
  "__pycache__", "dist", "build", ".next", ".nuxt", "target", "vendor", ".tox", ".mypy_cache",
  ".pytest_cache", "site-packages", "bower_components", "coverage"]);
const TEXT_EXTS = new Set([".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rb",
  ".php", ".java", ".kt", ".kts", ".scala", ".cs", ".rs", ".swift", ".dart", ".sh", ".bash",
  ".zsh", ".ps1", ".r", ".R", ".jl", ".lua", ".pl", ".ex", ".exs", ".clj", ".vue", ".svelte",
  ".astro", ".html", ".htm", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
  ".env", ".properties", ".md", ".mdx", ".txt", ".ipynb", ".sql", ".tf", ".gs", ".c", ".cc",
  ".cpp", ".h", ".hpp", ".m", ".mm", ".groovy", ".gradle"]);
const TEXT_NAMES = new Set(["Dockerfile", "Makefile", ".env", ".env.example", ".env.local", "Procfile"]);
const MAX_BYTES = 2_000_000;

export function rewriteText(text) {
  return text.replace(new RegExp(ENDPOINT_SRC, "g"), (...args) => NEW_HOST + args.at(-1).path);
}

export function scanText(text) {
  const findings = [];
  text.split(/\r\n|\r|\n/).forEach((line, i) => {
    for (const m of line.matchAll(new RegExp(ENDPOINT_SRC, "g"))) {
      findings.push({ line: i + 1, kind: "endpoint", match: m[0], fix: NEW_HOST + m.groups.path });
    }
    for (const [kind, re, advice] of SDK_PATTERNS) {
      if (re.test(line)) findings.push({ line: i + 1, kind, match: line.trim().slice(0, 160), fix: advice });
    }
  });
  return findings;
}

function isCandidate(p) {
  const name = path.basename(p);
  if (TEXT_NAMES.has(name) || name.startsWith(".env")) return true;
  return TEXT_EXTS.has(path.extname(name));
}

function* iterFiles(root) {
  if (fs.statSync(root).isFile()) { yield root; return; }
  const entries = fs.readdirSync(root, { withFileTypes: true });
  const dirs = entries.filter((e) => e.isDirectory() && !SKIP_DIRS.has(e.name)).map((e) => e.name).sort();
  const files = entries.filter((e) => e.isFile()).map((e) => e.name).sort();
  for (const f of files) { const p = path.join(root, f); if (isCandidate(p)) yield p; }
  for (const d of dirs) yield* iterFiles(path.join(root, d));
}

function readText(p) {
  try {
    if (fs.statSync(p).size > MAX_BYTES) return null;
    const buf = fs.readFileSync(p);
    const text = new TextDecoder("utf-8", { fatal: true }).decode(buf);
    return text;
  } catch { return null; }
}

function simpleDiff(rel, a, b) {
  const al = a.split("\n"), bl = b.split("\n");
  if (a === b) return "";
  const out = [`--- a/${rel}`, `+++ b/${rel}`];
  for (let i = 0; i < al.length; i++) {
    if (al[i] !== bl[i]) out.push(`@@ line ${i + 1} @@`, `-${al[i]}`, `+${bl[i]}`);
  }
  return out.join("\n") + "\n";
}

export function scan(root, apply = false) {
  const isDir = fs.statSync(root).isDirectory();
  const files = [];
  for (const p of iterFiles(root)) {
    const text = readText(p);
    if (text === null || (!text.includes("customsearch") && !text.includes("cse"))) continue;
    const findings = scanText(text);
    if (!findings.length) continue;
    const newText = rewriteText(text);
    const rel = (isDir ? path.relative(root, p) : path.basename(p)).split(path.sep).join("/");
    if (apply && newText !== text) fs.writeFileSync(p, newText, "utf-8");
    files.push({ path: rel, findings, diff: simpleDiff(rel, text, newText), changed: newText !== text });
  }
  const endpoints = files.flatMap((f) => f.findings).filter((x) => x.kind === "endpoint").length;
  const sdk = files.flatMap((f) => f.findings).filter((x) => x.kind !== "endpoint").length;
  return {
    tool: "google-cse-shutdown-migrator", version: VERSION, applied: apply, files,
    summary: { files: files.length, endpoints, sdk_calls: sdk, files_rewritable: files.filter((f) => f.changed).length },
    key_note: KEY_NOTE,
  };
}

export function render(report) {
  const out = [];
  for (const f of report.files) {
    out.push(f.path);
    for (const x of f.findings) {
      out.push(`  L${x.line} [${x.kind}] ${x.match}`);
      if (x.kind !== "endpoint") out.push(`      -> ${x.fix}`);
    }
    if (f.diff) out.push(f.diff.replace(/\n$/, ""));
    out.push("");
  }
  const s = report.summary;
  out.push(`${s.endpoints} endpoint URL(s), ${s.sdk_calls} client library call(s) in ${s.files} file(s).`);
  out.push(`${report.applied ? "Rewrote" : "Would rewrite"} ${s.files_rewritable} file(s).` + (report.applied ? "" : " Run again with --apply to write."));
  if (s.files) out.push(report.key_note);
  return out.join("\n") + "\n";
}

function main(argv) {
  const args = argv.filter((a) => !a.startsWith("--"));
  const flags = new Set(argv.filter((a) => a.startsWith("--")));
  if (flags.has("--version")) { console.log(VERSION); return 0; }
  if (flags.has("--help")) { console.log("usage: migrate-cse.mjs [PATH] [--apply] [--json]"); return 0; }
  const root = args[0] || ".";
  if (!fs.existsSync(root)) { console.error(`No such path: ${root}`); return 2; }
  const report = scan(root, flags.has("--apply"));
  process.stdout.write(flags.has("--json") ? JSON.stringify(report, null, 2) + "\n" : render(report));
  return 0;
}

if (process.argv[1] && fs.realpathSync(path.resolve(process.argv[1])) === fs.realpathSync(fileURLToPath(import.meta.url))) {
  process.exitCode = main(process.argv.slice(2));
}
