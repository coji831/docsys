import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")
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

    def test_init_does_not_enable_a_hook_that_would_fail(self):
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "old.md").write_text("# no metadata\n", encoding="utf-8")
        self.assertIn("not enabled yet", cli("init", "--repo", str(self.repo)).stdout)
        got = subprocess.run(["git", "-C", str(self.repo), "config", "--get", "core.hooksPath"],
                             capture_output=True, text=True).stdout.strip()
        self.assertEqual(got, "")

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
