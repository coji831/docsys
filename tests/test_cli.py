import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docsys import cli  # noqa: E402


def run(*args):
    out, old = io.StringIO(), sys.argv
    sys.argv = ["docsys", *args]
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main()
    finally:
        sys.argv = old
    return code, out.getvalue()


class CliTest(unittest.TestCase):
    def test_every_check_has_a_working_negative_control(self):
        code, out = run("--self-test")
        self.assertEqual(code, 0, out)

    def test_an_undeclared_repo_is_not_judged(self):
        with tempfile.TemporaryDirectory() as td:
            code, out = run("--repo", td)
        self.assertEqual(code, 0, out)
        self.assertIn("not run", out)

    def test_a_conforming_fixture_passes_and_a_broken_leaf_fails(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            cli.build_fixture(repo)
            self.assertEqual(run("--repo", td)[0], 0)
            (repo / "docs" / "alpha.md").write_text("# no frontmatter\n", encoding="utf-8")
            self.assertEqual(run("--repo", td)[0], 1)


if __name__ == "__main__":
    unittest.main()
