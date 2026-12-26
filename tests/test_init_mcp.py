import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

SRC = str(Path(__file__).resolve().parents[1] / "src")
sys.path.insert(0, SRC)
from docsys import init  # noqa: E402

ENV = {**os.environ, "PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1"}


def cli(*args, stdin=None):
    return subprocess.run([sys.executable, "-m", "docsys", *args], input=stdin, env=ENV,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)


def rpc(repo, *messages):
    stdin = "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
    out = cli("mcp", "--repo", str(repo), stdin=stdin)
    return [json.loads(line) for line in out.stdout.splitlines()]


def call(repo, name, **arguments):
    reply = rpc(repo, {"id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})[0]
    return reply["result"]["isError"], reply["result"]["content"][0]["text"]


class Tty(io.StringIO):
    def isatty(self):
        return True


class InitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name).resolve()
        self.addCleanup(self.tmp.cleanup)

    def test_a_fresh_folder_passes_right_after_init(self):
        self.assertEqual(cli("init", "--repo", str(self.repo)).returncode, 0)
        out = cli("check", "--repo", str(self.repo))
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertNotIn("WARN", out.stdout)

    def test_existing_files_are_kept(self):
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "README.md").write_text("hand written\n", encoding="utf-8")
        (self.repo / "AGENTS.md").write_text("# mine\n", encoding="utf-8")
        self.assertEqual(cli("init", "--repo", str(self.repo)).returncode, 0)
        self.assertEqual((self.repo / "docs" / "README.md").read_text(encoding="utf-8"), "hand written\n")
        self.assertTrue((self.repo / "AGENTS.md").read_text(encoding="utf-8").startswith("# mine\n"))
        self.assertTrue((self.repo / "docs" / "INDEX.md").is_file())

    def test_a_second_init_changes_nothing(self):
        cli("init", "--repo", str(self.repo))
        before = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        self.assertEqual(cli("init", "--repo", str(self.repo)).returncode, 2)
        self.assertEqual(before, {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()})

    def test_init_enables_the_hook_only_in_a_repo_without_hooks(self):
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        cli("init", "--repo", str(self.repo))
        got = subprocess.run(["git", "-C", str(self.repo), "config", "--get", "core.hooksPath"],
                             capture_output=True, text=True).stdout.strip()
        self.assertEqual(got, ".githooks")

    def hooks_path(self):
        return subprocess.run(["git", "-C", str(self.repo), "config", "--get", "core.hooksPath"],
                              capture_output=True, text=True).stdout.strip()

    def doc(self, name, text):
        (self.repo / "docs").mkdir(exist_ok=True)
        (self.repo / "docs" / name).write_text(text, encoding="utf-8")

    def test_init_does_not_enable_a_hook_that_would_fail(self):
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.doc("half.md", '---\npurpose: "x"\n---\n')
        self.assertIn("not enabled yet", cli("init", "--repo", str(self.repo)).stdout)
        self.assertEqual(self.hooks_path(), "")

    def test_existing_docs_are_baselined_and_the_list_only_shrinks(self):
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.doc("old-deploy.md", "# no metadata\n")
        self.doc("titled.md", "---\ntitle: x\n---\n")
        cli("init", "--repo", str(self.repo))
        self.assertEqual(self.hooks_path(), ".githooks")
        check = lambda: cli("check", "--repo", str(self.repo))
        self.assertEqual(check().returncode, 0, check().stdout)
        found = call(self.repo, "find", question="how is it deployed?")[1]
        self.assertIn("docs/old-deploy.md | no metadata yet", found)
        self.assertNotIn("question table", found)
        for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x", "--no-verify"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

        self.doc("new.md", "# no metadata\n")
        self.assertIn("docs/new.md: no frontmatter", check().stdout)
        profile = self.repo / "docsys.yaml"
        kept = profile.read_text(encoding="utf-8")
        profile.write_text(kept.replace("- docs/titled.md", "- docs/titled.md\n- docs/new.md"), encoding="utf-8")
        self.assertIn("may only shrink", check().stdout)
        profile.write_text(kept, encoding="utf-8")
        (self.repo / "docs" / "new.md").unlink()

        (self.repo / "docs" / "old-deploy.md").unlink()
        self.assertIn("is gone", check().stdout)

    def files(self, *names):
        for name in names:
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text("# x\n", encoding="utf-8")

    def profile(self):
        return yaml.safe_load((self.repo / "docsys.yaml").read_text(encoding="utf-8"))

    def test_dry_run_reports_the_folders_and_writes_nothing(self):
        self.files("docs/a.md", "wiki/b.md", "node_modules/x/docs/c.md", "packages/p/docs/d.md")
        before = sorted(self.repo.rglob("*"))
        out = cli("init", "--repo", str(self.repo), "--dry-run").stdout
        self.assertEqual(before, sorted(self.repo.rglob("*")))
        self.assertIn("--path wiki", out)
        self.assertIn("--path packages/p/docs", out)
        self.assertNotIn("node_modules", out)

    def test_paths_exclude_category_and_strict(self):
        self.files("docs/a.md", "docs/archive/old.md", "wiki/b.md", "package.json")
        out = cli("init", "--repo", str(self.repo), "--path", "docs", "--path", "wiki",
                  "--exclude", "docs/archive/**")
        self.assertEqual(out.returncode, 0, out.stderr)
        got = self.profile()
        self.assertEqual([f["path"] for f in got["folders"]], ["docs", "wiki"])
        self.assertEqual({f["category"] for f in got["folders"]}, {"coding"})
        self.assertEqual(got["baseline"], ["docs/a.md", "wiki/b.md"])
        self.assertEqual(cli("check", "--repo", str(self.repo)).returncode, 0)
        (self.repo / "docsys.yaml").unlink()
        out = cli("init", "--repo", str(self.repo), "--strict").stdout
        self.assertNotIn("baseline", self.profile())
        self.assertIn("does not pass yet", out)

    def test_a_path_outside_the_repo_is_refused(self):
        for bad in ("..", ".", "nowhere"):
            self.assertNotEqual(cli("init", "--repo", str(self.repo), "--path", bad).returncode, 0)
        self.assertFalse((self.repo / "docsys.yaml").exists())

    def test_a_person_is_asked_which_folders_and_about_the_hook(self):
        self.files("docs/a.md", "wiki/b.md")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        answers = iter(["9", "1,2", "n"])
        with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("sys.stdout", new_callable=Tty), \
                mock.patch("builtins.input", lambda _: next(answers)):
            self.assertEqual(init.main(["--repo", str(self.repo)]), 0)
        self.assertEqual([f["path"] for f in self.profile()["folders"]], ["docs", "wiki"])
        self.assertEqual(self.hooks_path(), "")

    def test_a_passing_run_prints_only_the_summary(self):
        cli("init", "--repo", str(self.repo))
        short = cli("check", "--repo", str(self.repo)).stdout
        self.assertNotIn("] OK", short)
        self.assertIn("] OK", cli("check", "-v", "--repo", str(self.repo)).stdout)

    def test_mcp_lists_and_runs_the_tools(self):
        cli("init", "--repo", str(self.repo))
        replies = rpc(self.repo, {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                      {"method": "notifications/initialized"}, {"id": 2, "method": "tools/list"},
                      {"id": 3, "method": "nope"})
        self.assertEqual([r["id"] for r in replies], [1, 2, 3])
        self.assertEqual({t["name"] for t in replies[1]["result"]["tools"]},
                         {"check", "find", "status", "write_map"})
        self.assertEqual(replies[2]["error"]["code"], -32601)
        self.assertTrue(call(self.repo, "check")[1].startswith("PASS"))
        self.assertIn("docs/overview.md", call(self.repo, "find", question="what is this project?")[1])
        self.assertIn("status: current", call(self.repo, "status", path="docs/overview.md")[1])
        self.assertFalse(call(self.repo, "write_map")[0])
        self.assertTrue(call(self.repo, "status", path="../secret.md")[0])

    def test_mcp_says_so_when_the_repo_is_undeclared(self):
        failed, text = call(self.repo, "check")
        self.assertTrue(failed)
        self.assertIn("docsys init", text)


if __name__ == "__main__":
    unittest.main()
