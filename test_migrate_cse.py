"""Tests for migrate_cse.py. Run: python3 -m unittest -v test_migrate_cse"""
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout

import migrate_cse as m

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "tests", "fixture")


def tree_snapshot(root):
    snap = {}
    for dirpath, _, files in os.walk(root):
        for name in files:
            p = os.path.join(dirpath, name)
            with open(p, "rb") as fh:
                snap[os.path.relpath(p, root)] = fh.read()
    return snap


class RewriteTests(unittest.TestCase):
    def test_both_google_hosts_are_rewritten(self):
        self.assertEqual(m.rewrite_text("https://www.googleapis.com/customsearch/v1?q=a"),
                         "https://api.specstream.ai/customsearch/v1?q=a")
        self.assertEqual(m.rewrite_text("https://customsearch.googleapis.com/customsearch/v1"),
                         "https://api.specstream.ai/customsearch/v1")

    def test_siterestrict_path_is_kept(self):
        self.assertEqual(m.rewrite_text("'https://www.googleapis.com/customsearch/v1/siterestrict'"),
                         "'https://api.specstream.ai/customsearch/v1/siterestrict'")

    def test_other_google_apis_are_left_alone(self):
        for s in ("https://www.googleapis.com/youtube/v3/search",
                  "https://www.googleapis.com",
                  "https://www.googleapis.com/customsearch/v10"):
            self.assertEqual(m.rewrite_text(s), s)

    def test_rewrite_is_idempotent(self):
        once = m.rewrite_text("x = 'https://www.googleapis.com/customsearch/v1'")
        self.assertEqual(m.rewrite_text(once), once)

    def test_sdk_calls_are_reported_not_rewritten(self):
        line = 'service = build("customsearch", "v1", developerKey=KEY)'
        kinds = {f["kind"] for f in m.scan_text(line)}
        self.assertIn("python-google-api-client", kinds)
        self.assertEqual(m.rewrite_text(line), line)
        self.assertIn("node-googleapis", {f["kind"] for f in m.scan_text('google.customsearch("v1")')})
        self.assertIn("cse-list-call", {f["kind"] for f in m.scan_text("s.cse().list(q=q).execute()")})


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "repo")
        shutil.copytree(FIXTURE, self.root)
        os.makedirs(os.path.join(self.root, ".git"))
        with open(os.path.join(self.root, ".git", "config.txt"), "w") as fh:
            fh.write("url = https://www.googleapis.com/customsearch/v1\n")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_dry_run_writes_nothing(self):
        before = tree_snapshot(self.root)
        report = m.scan(self.root)
        self.assertEqual(tree_snapshot(self.root), before)
        self.assertFalse(report["applied"])
        self.assertEqual(report["summary"]["files_rewritable"], 3)

    def test_skips_git_and_node_modules(self):
        paths = {f["path"] for f in m.scan(self.root)["files"]}
        self.assertEqual(paths, {".env.example", "src/search.js", "src/search.py"})

    def test_counts(self):
        s = m.scan(self.root)["summary"]
        self.assertEqual(s["endpoints"], 4)
        self.assertEqual(s["sdk_calls"], 3)

    def test_apply_rewrites_then_second_run_changes_nothing(self):
        m.scan(self.root, apply=True)
        with open(os.path.join(self.root, "src", "search.py")) as fh:
            text = fh.read()
        self.assertIn('URL = "https://api.specstream.ai/customsearch/v1"', text)
        self.assertIn("https://api.specstream.ai/customsearch/v1/siterestrict", text)
        self.assertIn("https://www.googleapis.com/youtube/v3/search", text)
        self.assertIn('data["searchInformation"]["totalResults"]', text)
        with open(os.path.join(self.root, "node_modules", "pkg", "index.js")) as fh:
            self.assertIn("www.googleapis.com/customsearch", fh.read())
        after_first = tree_snapshot(self.root)
        second = m.scan(self.root, apply=True)
        self.assertEqual(tree_snapshot(self.root), after_first)
        self.assertEqual(second["summary"]["files_rewritable"], 0)

    def test_cli_dry_run_output(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = m.main([self.root])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("+URL = \"https://api.specstream.ai/customsearch/v1\"", out)
        self.assertIn("Would rewrite 3 file(s).", out)
        self.assertIn("cx is accepted and ignored", out)

    def test_missing_path(self):
        self.assertEqual(m.main([os.path.join(self.tmp, "nope")]), 2)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class NodeParityTests(unittest.TestCase):
    def test_node_and_python_agree(self):
        py = m.scan(FIXTURE)
        out = subprocess.run(["node", os.path.join(HERE, "migrate-cse.mjs"), FIXTURE, "--json"],
                             check=True, capture_output=True, text=True).stdout
        js = json.loads(out)
        strip = lambda r: [{k: v for k, v in f.items() if k != "diff"} for f in r["files"]]
        self.assertEqual(strip(js), strip(py))
        self.assertEqual(js["summary"], py["summary"])

    def test_node_apply_matches_python_apply(self):
        tmp = tempfile.mkdtemp()
        try:
            a, b = os.path.join(tmp, "a"), os.path.join(tmp, "b")
            shutil.copytree(FIXTURE, a)
            shutil.copytree(FIXTURE, b)
            m.scan(a, apply=True)
            subprocess.run(["node", os.path.join(HERE, "migrate-cse.mjs"), b, "--apply"],
                           check=True, capture_output=True)
            self.assertEqual(tree_snapshot(a), tree_snapshot(b))
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
