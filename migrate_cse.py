#!/usr/bin/env python3
"""Find Google Custom Search JSON API calls in a codebase and move them to SpecStream.

Google ends the Custom Search JSON API for existing customers on January 1, 2027.
SpecStream answers the same request at https://api.specstream.ai/customsearch/v1 in
Google's own response shape (items[], searchInformation, queries.nextPage), so only the
host changes.

Usage:
    python3 migrate_cse.py [PATH]            # dry run: report and diff, writes nothing
    python3 migrate_cse.py [PATH] --apply    # rewrite endpoint URLs in place
    python3 migrate_cse.py [PATH] --json     # machine readable report

No dependencies beyond the Python 3.8+ standard library.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys

__version__ = "1.0.0"

NEW_HOST = "https://api.specstream.ai"

# A Google host and the Custom Search path in the same literal. Only these are rewritten.
ENDPOINT_RE = re.compile(
    r"(?P<scheme>https?://)(?P<host>www\.googleapis\.com|customsearch\.googleapis\.com)"
    r"(?P<path>/customsearch/v1(?:/siterestrict)?)\b"
)

# Calls that use Google's client libraries. Reported with the change to make, never rewritten.
SDK_PATTERNS = [
    ("python-google-api-client",
     re.compile(r"""build\(\s*['"]customsearch['"]"""),
     "googleapiclient build('customsearch', ...): call the REST endpoint directly, "
     "GET https://api.specstream.ai/customsearch/v1?key=SPECSTREAM_KEY&q=..., the response "
     "keeps Google's shape (items[], searchInformation, queries.nextPage)."),
    ("node-googleapis",
     re.compile(r"""\bcustomsearch\(\s*(?:['"]v1['"]|\{)"""),
     "googleapis customsearch(...): pass rootUrl 'https://api.specstream.ai/' in the options, "
     "or call GET https://api.specstream.ai/customsearch/v1 directly."),
    ("cse-list-call",
     re.compile(r"\.cse\(\)\s*\.(?:list|siterestrict)\b|\bcse\.(?:list|siterestrict)\("),
     "Custom Search client call: same response fields at https://api.specstream.ai/customsearch/v1."),
]

KEY_NOTE = (
    "Use a SpecStream API key in key= (or X-Goog-Api-Key, or a Bearer token): a Google key "
    "returns 401. cx is accepted and ignored. Get a key with $2 free credit, no card: "
    "https://specstream.ai/tools/google-cse-migrator"
)

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", "__pycache__",
    "dist", "build", ".next", ".nuxt", "target", "vendor", ".tox", ".mypy_cache",
    ".pytest_cache", "site-packages", "bower_components", "coverage",
}
TEXT_EXTS = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rb", ".php", ".java",
    ".kt", ".kts", ".scala", ".cs", ".rs", ".swift", ".dart", ".sh", ".bash", ".zsh",
    ".ps1", ".r", ".R", ".jl", ".lua", ".pl", ".ex", ".exs", ".clj", ".vue", ".svelte",
    ".astro", ".html", ".htm", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".conf", ".env", ".properties", ".md", ".mdx", ".txt", ".ipynb", ".sql", ".tf",
    ".gs", ".c", ".cc", ".cpp", ".h", ".hpp", ".m", ".mm", ".groovy", ".gradle",
}
TEXT_NAMES = {"Dockerfile", "Makefile", ".env", ".env.example", ".env.local", "Procfile"}
MAX_BYTES = 2_000_000


def rewrite_text(text: str) -> str:
    """Swap Google's Custom Search host for SpecStream's. Idempotent."""
    return ENDPOINT_RE.sub(lambda m: NEW_HOST + m.group("path"), text)


def scan_text(text: str) -> list[dict]:
    """Return one finding per matching line: endpoint URLs and client library calls."""
    findings = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in ENDPOINT_RE.finditer(line):
            findings.append({
                "line": lineno, "kind": "endpoint", "match": m.group(0),
                "fix": NEW_HOST + m.group("path"),
            })
        for kind, pattern, advice in SDK_PATTERNS:
            if pattern.search(line):
                findings.append({"line": lineno, "kind": kind, "match": line.strip()[:160], "fix": advice})
    return findings


def is_candidate(path: str) -> bool:
    name = os.path.basename(path)
    if name in TEXT_NAMES or name.startswith(".env"):
        return True
    return os.path.splitext(name)[1] in TEXT_EXTS


def iter_files(root: str):
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            if is_candidate(path):
                yield path


def read_text(path: str):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, "r", encoding="utf-8", newline="") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def scan(root: str, apply: bool = False) -> dict:
    files = []
    for path in iter_files(root):
        text = read_text(path)
        if text is None or ("customsearch" not in text and "cse" not in text):
            continue
        findings = scan_text(text)
        if not findings:
            continue
        new_text = rewrite_text(text)
        rel = os.path.relpath(path, root) if os.path.isdir(root) else os.path.basename(path)
        rel = rel.replace(os.sep, "/")
        diff = "".join(difflib.unified_diff(
            text.splitlines(True), new_text.splitlines(True),
            fromfile="a/" + rel, tofile="b/" + rel,
        ))
        if apply and new_text != text:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(new_text)
        files.append({"path": rel, "findings": findings, "diff": diff, "changed": new_text != text})
    endpoints = sum(1 for f in files for x in f["findings"] if x["kind"] == "endpoint")
    sdk = sum(1 for f in files for x in f["findings"] if x["kind"] != "endpoint")
    return {
        "tool": "google-cse-shutdown-migrator", "version": __version__,
        "applied": apply, "files": files,
        "summary": {"files": len(files), "endpoints": endpoints, "sdk_calls": sdk,
                    "files_rewritable": sum(1 for f in files if f["changed"])},
        "key_note": KEY_NOTE,
    }


def render(report: dict) -> str:
    out = []
    for f in report["files"]:
        out.append(f["path"])
        for x in f["findings"]:
            out.append(f"  L{x['line']} [{x['kind']}] {x['match']}")
            if x["kind"] != "endpoint":
                out.append(f"      -> {x['fix']}")
        if f["diff"]:
            out.append(f["diff"].rstrip("\n"))
        out.append("")
    s = report["summary"]
    verb = "Rewrote" if report["applied"] else "Would rewrite"
    out.append(f"{s['endpoints']} endpoint URL(s), {s['sdk_calls']} client library call(s) in {s['files']} file(s).")
    out.append(f"{verb} {s['files_rewritable']} file(s)." + ("" if report["applied"] else " Run again with --apply to write."))
    if s["files"]:
        out.append(report["key_note"])
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Move Google Custom Search JSON API calls to SpecStream before January 1, 2027.")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--apply", action="store_true", help="rewrite endpoint URLs in place")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)
    if not os.path.exists(a.path):
        print(f"No such path: {a.path}", file=sys.stderr)
        return 2
    report = scan(a.path, apply=a.apply)
    sys.stdout.write(json.dumps(report, indent=2) + "\n" if a.json else render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
