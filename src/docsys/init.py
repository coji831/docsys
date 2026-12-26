"""`docsys init`: declare a docs system in a repo, so that the first check passes.

It creates what is missing and never overwrites a file. The one edit to an existing file is appending
the question table to an entry file that has none.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
from pathlib import Path

import yaml

from . import cli

SOURCE = "git+https://github.com/coji831/docsys"
MCP_LINE = f"claude mcp add docsys -- uvx --from {SOURCE} docsys mcp"

HOOK = f"""#!/bin/sh
# Blocks a commit when the docsys gate fails. Warnings do not block.
run() {{
  if command -v docsys >/dev/null 2>&1; then docsys
  else uvx --from {SOURCE} docsys; fi
}}
# A machine with neither command cannot run the gate: say so, and let the commit through.
if ! command -v docsys >/dev/null 2>&1 && ! command -v uvx >/dev/null 2>&1; then
  echo "docsys gate skipped: install docsys or uv" >&2
  exit 0
fi
out=$(run 2>&1) || {{ echo "$out"; echo "docsys gate failed; fix it, or commit with --no-verify"; exit 1; }}
"""

QUESTIONS = ["what is this project, and who is it for?", "how is it deployed?", "how are the tests run?",
             "which environment variables are needed?", "where are the design decisions?"]


def write_new(path: Path, text: str, done: list[str], repo: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    done.append(f"created {path.relative_to(repo).as_posix()}")


def map_path(repo: Path) -> str:
    """A name that is free, or already holds a generated map. A hand-written index is left alone."""
    for name in ("docs/README.md", "docs/INDEX.md", "docs/docs-map.md", "docs/docsys-map.md"):
        p = repo / name
        if not p.exists() or cli.FINGERPRINT.search(p.read_text(encoding="utf-8", errors="replace")):
            return name
    raise SystemExit("docsys init: every candidate name for the generated map is taken")


def git(repo: Path, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    except OSError:
        return 1, ""
    return r.returncode, r.stdout.strip()


def enable_hook(repo: Path) -> str:
    """Point git at the hook, unless that would switch off hooks the repo already has."""
    manual = "enable it with: git config core.hooksPath .githooks"
    code, top = git(repo, "rev-parse", "--show-toplevel")
    if code != 0 or Path(top).resolve() != repo:
        return f"the hook is not enabled (this folder is not the root of a git repo); {manual}"
    if git(repo, "config", "--get", "core.hooksPath")[1] not in ("", ".githooks"):
        return "the hook is not enabled: core.hooksPath already points elsewhere; call the hook from there"
    hooks = repo / ".git" / "hooks"
    if hooks.is_dir() and any(not p.name.endswith(".sample") for p in hooks.iterdir()):
        return f"the hook is not enabled: .git/hooks already holds hooks, which this would turn off; {manual}"
    if git(repo, "config", "core.hooksPath", ".githooks")[0] != 0:
        return f"the hook is not enabled; {manual}"
    return "set git config core.hooksPath .githooks"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="docsys init", description="Declare a docs system in a repo.")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--no-hook", action="store_true", help="write the hook file but do not enable it")
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"docsys init: {repo} is not a directory")
        return 2
    if (repo / cli.PROFILE_NAME).exists():
        print(f"docsys init: {cli.PROFILE_NAME} already exists, so nothing was changed")
        return 2

    done: list[str] = []
    today = dt.date.today().isoformat()
    target = map_path(repo)
    leaves = [p for p in sorted(repo.glob("docs/**/*.md")) if p.relative_to(repo).as_posix() != target]
    if not leaves:
        write_new(repo / "docs" / "overview.md",
                  f'---\npurpose: "What this project is and how to work on it"\nstatus: current\n'
                  f"last-verified: {today}\naudience: both\n---\n\n# Overview\n\nReplace this with the facts "
                  f"someone needs first.\n", done, repo)
        leaves = [repo / "docs" / "overview.md"]
    first = leaves[0].relative_to(repo).as_posix()

    entry = next((n for n in ("AGENTS.md", "CLAUDE.md") if (repo / n).is_file()), "AGENTS.md")
    section = (f"## Which doc answers what\n\n| Question | Read |\n| --- | --- |\n"
               f"| {QUESTIONS[0]} | `{first}` |\n\nA durable fact goes to the file above that answers it; a "
               f"decision and its reason to the changelog; anything not durable is not written.\n")
    if not (repo / entry).exists():
        write_new(repo / entry, f"# Project guide\n\n{section}", done, repo)
    else:
        text = (repo / entry).read_text(encoding="utf-8", errors="replace")
        if not cli._question_rows(text):
            with (repo / entry).open("a", encoding="utf-8", newline="\n") as f:
                f.write("\n" + section)
            done.append(f"appended the question table to {entry}")

    write_new(repo / ".githooks" / "pre-commit", HOOK, done, repo)
    # A checkout that converts to CRLF would break the script's first line.
    write_new(repo / ".githooks" / ".gitattributes", "* text eol=lf\n", done, repo)
    (repo / ".githooks" / "pre-commit").chmod(0o755)

    schema = yaml.safe_load(cli.SCHEMA_DEFAULT.read_text(encoding="utf-8"))
    cap = (len((repo / entry).read_bytes()) // 1000 + 2) * 1000
    profile = {
        "schema_revision": schema["revision"],
        "folders": [{"path": "docs", "category": "research-knowledge-base", "dials": {"stale_days": 90}}],
        "ground_truth": {"map": target, "generator": "builtin", "leaf_globs": ["docs/**/*.md"]},
        "rules": {"always_on": [entry], "cap_bytes": cap},
        "pointers": {"question_table": [entry], "write_path": [entry]},
        "sweep": {"entrypoint": ".githooks/pre-commit", "hook": ".githooks/pre-commit", "ci": None},
        "retrieval": {"probe": [{"question": q, "leaf": first} for q in QUESTIONS]},
    }
    header = ("# Docs system profile. `docsys` checks the repo against it.\n"
              "# The retrieval probe is a placeholder: replace the questions and point each at the file that "
              "answers it.\n")
    bare = [p.relative_to(repo).as_posix() for p in leaves if cli.lacks_metadata(p)]
    if bare:
        profile["baseline"] = bare
    write_new(repo / cli.PROFILE_NAME, header + yaml.safe_dump(profile, sort_keys=False, width=100), done, repo)

    ctx = cli.build_context(repo, cli.SCHEMA_DEFAULT)
    (repo / target).parent.mkdir(parents=True, exist_ok=True)
    (repo / target).write_text(cli.map_text(ctx), encoding="utf-8", newline="\n")
    done.append(f"wrote the index {target}")
    # A hook that fails from the first minute would block every commit, so it waits for a passing check.
    ctx = cli.build_context(repo, cli.SCHEMA_DEFAULT)
    failing = [r for r in cli.evaluate(ctx) if not r.ok and r.severity == "fail"]
    if failing and not args.no_hook:
        done.append("the hook is not enabled yet; once `docsys` passes, enable it with: "
                    "git config core.hooksPath .githooks")
    elif not args.no_hook:
        done.append(enable_hook(repo))

    for line in done:
        print(f"  {line}")
    if bare:
        print(f"\n  {len(bare)} existing file(s) have no metadata. They are listed under `baseline` in "
              f"{cli.PROFILE_NAME}:\n  exempt for now, and left out of the index. Add metadata to one and "
              f"remove it from the list.\n  New files need metadata; the list may only shrink.")
    print(f"\nRun `docsys` to check. To give an agent the same tools:\n  {MCP_LINE}")
    return 0
