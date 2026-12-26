import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SRC = str(Path(__file__).resolve().parents[1] / "src")
sys.path.insert(0, SRC)

from docsys import __version__, update  # noqa: E402


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                   capture_output=True)


class UpdateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.releases = self.root / "releases"
        self.releases.mkdir()
        git(self.releases, "init", "-q")
        git(self.releases, "commit", "-q", "--allow-empty", "-m", "x")
        env = {"DOCSYS_UPDATE_URL": self.releases.as_uri(), "DOCSYS_CACHE_DIR": str(self.root / "cache"),
               "CI": "", "DOCSYS_NO_UPDATE_CHECK": "", "PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def tag(self, *names):
        for name in names:
            git(self.releases, "tag", name)

    def cli(self, *args, stdin=None):
        return subprocess.run([sys.executable, "-m", "docsys", *args], input=stdin, capture_output=True,
                              text=True, encoding="utf-8", timeout=60)

    def test_no_release_or_the_same_release_is_silent(self):
        self.assertIsNone(update.notice())
        self.tag(f"v{__version__}", "v0.0.1", "not-a-version")
        self.assertEqual(update.main([]), 0)
        self.assertIsNone(update.notice())

    def test_a_newer_release_is_found_by_number_not_by_text(self):
        self.tag("v0.9.0", "v0.10.0")
        self.assertIn("docsys 0.10.0 is available", update.notice())
        self.assertEqual(update.main([]), 2)

    def test_the_answer_is_cached_for_a_day(self):
        self.assertIsNone(update.notice())
        self.tag("v9.0.0")
        self.assertIsNone(update.notice())
        saved = json.loads(update.cache_file().read_text(encoding="utf-8"))
        update.cache_file().write_text(json.dumps({**saved, "at": saved["at"] - update.EVERY}), encoding="utf-8")
        self.assertIn("9.0.0", update.notice())

    def test_off_in_ci_and_on_request(self):
        self.tag("v9.0.0")
        for name in ("CI", "DOCSYS_NO_UPDATE_CHECK"):
            with mock.patch.dict(os.environ, {name: "1"}):
                self.assertIsNone(update.notice())
        self.assertFalse(update.cache_file().exists())

    def test_an_unreachable_source_is_silent(self):
        with mock.patch.dict(os.environ, {"DOCSYS_UPDATE_URL": (self.root / "gone").as_uri()}):
            self.assertIsNone(update.notice())
            self.assertEqual(update.main([]), 1)

    def test_cli_and_mcp_results_carry_the_notice(self):
        self.tag("v9.0.0")
        repo = self.root / "project"
        repo.mkdir()
        self.assertIn("9.0.0 is available", self.cli("init", "--repo", str(repo)).stderr)
        checked = self.cli("check", "--repo", str(repo))
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertIn("9.0.0 is available", checked.stderr)
        self.assertNotIn("available", checked.stdout)
        for tool in ("check", "nope-such-file"):
            params = ({"name": "check", "arguments": {}} if tool == "check"
                      else {"name": "status", "arguments": {"path": tool}})
            out = self.cli("mcp", "--repo", str(repo), stdin=json.dumps(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}) + "\n")
            content = json.loads(out.stdout)["result"]["content"]
            self.assertIn("9.0.0 is available", content[-1]["text"])
            self.assertEqual(len(content), 2)

    def test_every_install_line_names_this_release(self):
        from docsys import init
        readme = (Path(SRC).parent / "README.md").read_text(encoding="utf-8")
        for text in (readme, init.HOOK, init.MCP_LINE):
            tags = re.findall(r"coji831/docsys(@v[\d.]+\d)?(?=[\s;`])", text)
            self.assertTrue(tags)
            self.assertEqual(set(tags), {f"@v{__version__}"})

    def test_the_hook_does_not_look(self):
        from docsys import init
        self.assertIn("DOCSYS_NO_UPDATE_CHECK=1", init.HOOK)


if __name__ == "__main__":
    unittest.main()
