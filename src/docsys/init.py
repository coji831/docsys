"""`docsys init`: declare a docs system in a repo, so that the first check passes.

It creates what is missing and never overwrites a file. The one edit to an existing file is appending
the question table to an entry file that has none.
"""

from __future__ import annotations

import argparse
import datetime as dt
import glob
import os
import subprocess
import sys
from pathlib import Path

import yaml

from . import __version__, cli

# Pinned to this release, so a repo moves to a newer one only when someone edits the tag.
SOURCE = f"git+https://github.com/coji831/docsys@v{__version__}"
MCP_LINE = f"claude mcp add docsys -- uvx --from {SOURCE} docsys mcp"

HOOK = f"""#!/bin/sh
# Blocks a commit when the docsys gate fails. Warnings do not block.
# The hook stays offline: no version check.
export DOCSYS_NO_UPDATE_CHECK=1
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


DOC_DIRS = ("docs", "doc", "documentation", "wiki", "adr")
SKIP_DIRS = {"node_modules", "vendor", "dist", "build", "out", "target", "coverage", "venv", "site-packages",
             "__pycache__"}
CODE_MARKERS = ("package.json", "pyproject.toml", "setup.py", "Cargo.toml", "go.mod", "pom.xml",
                "build.gradle", "composer.json", "Gemfile", "requirements.txt")


def markdown_files(repo: Path) -> list[str]:
    """Every markdown file git does not ignore, outside dependency, build and hidden folders."""
    try:
        r = subprocess.run(["git", "-C", str(repo), "ls-files", "-z", "--cached", "--others",
                            "--exclude-standard"], capture_output=True)
    except OSError:
        r = None
    if r is not None and r.returncode == 0:
        names = r.stdout.decode("utf-8", errors="replace").split("\0")
    else:
        names = []
        for root, dirs, files in os.walk(repo):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            names += [(Path(root) / f).relative_to(repo).as_posix() for f in files]
    return sorted(n for n in names if n.endswith(".md") and (repo / n).is_file()
                  and not any(part in SKIP_DIRS or part.startswith(".") for part in n.split("/")[:-1]))


def find_doc_folders(files: list[str]) -> dict[str, list[str]]:
    """The outermost documentation-named folders and the markdown in each; `docs` first."""
    found: dict[str, list[str]] = {}
    for name in files:
        parts = name.split("/")
        for i, part in enumerate(parts[:-1]):
            if part.lower() in DOC_DIRS:
                found.setdefault("/".join(parts[: i + 1]), []).append(name)
                break
    rank = {name: n for n, name in enumerate(DOC_DIRS)}
    return {f: found[f] for f in sorted(found, key=lambda f: (rank.get(f.lower(), len(rank)), f))}


def ask(question: str, default: str) -> str:
    try:
        return input(question).strip() or default
    except EOFError:
        return default


def pick(folders: dict[str, list[str]], default: str, repo: Path) -> list[str]:
    names = list(folders)
    print("Found markdown in:")
    for n, name in enumerate(names, 1):
        bare = sum(cli.lacks_metadata(repo / f) for f in folders[name])
        mark = "x" if name == default else " "
        print(f"  [{mark}] {n}. {name}/  {len(folders[name])} file(s), {bare} without metadata")
    while True:
        answer = ask(f"Include which? [{names.index(default) + 1}] > ", str(names.index(default) + 1))
        picked = [x.strip() for x in answer.split(",") if x.strip()]
        if picked and all(x.isdigit() and 1 <= int(x) <= len(names) for x in picked):
            return [names[int(x) - 1] for x in dict.fromkeys(picked)]
        print(f"  Enter numbers from 1 to {len(names)}, separated by commas.")


def chosen_folders(repo: Path, paths: list[str]) -> list[str]:
    out = []
    for raw in paths:
        full = (repo / raw).resolve()
        if repo not in full.parents:
            raise SystemExit(f"docsys init: --path {raw} must be a folder inside the repo, not the repo itself")
        rel = full.relative_to(repo).as_posix()
        if not full.is_dir() and rel != "docs":
            raise SystemExit(f"docsys init: --path {raw} is not a folder")
        out.append(rel)
    out = list(dict.fromkeys(out))
    return [p for p in out if not any(p != q and p.startswith(q + "/") for q in out)]


def map_path(repo: Path, folder: str = "docs") -> str:
    """A name that is free, or already holds a generated map. A hand-written index is left alone."""
    for name in (f"{folder}/{n}" for n in ("README.md", "INDEX.md", "docs-map.md", "docsys-map.md")):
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
    ap.add_argument("--path", action="append", default=[], metavar="DIR",
                    help="a documentation folder to include (repeatable); skips the question")
    ap.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                    help="files to leave out, such as docs/archive/** (repeatable)")
    ap.add_argument("--category", choices=["coding", "client-engagement", "research-knowledge-base"],
                    help="what kind of project this is (default: guessed)")
    ap.add_argument("--strict", action="store_true", help="no baseline: every existing doc needs metadata now")
    ap.add_argument("--no-hook", action="store_true", help="write the hook file but do not enable it")
    ap.add_argument("--dry-run", action="store_true", help="show what would happen and change nothing")
    ap.add_argument("--yes", action="store_true", help="accept the defaults without asking")
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"docsys init: {repo} is not a directory")
        return 2
    if (repo / cli.PROFILE_NAME).exists():
        print(f"docsys init: {cli.PROFILE_NAME} already exists, so nothing was changed")
        return 2

    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not (args.yes or args.dry_run)
    folders = find_doc_folders(markdown_files(repo))
    default = next(iter(folders), "docs")
    if args.path:
        selected = chosen_folders(repo, args.path)
    elif interactive and len(folders) > 1:
        selected = pick(folders, default, repo)
    else:
        selected = [default]
    skipped = [f for f in folders if f not in selected
               and not any(f.startswith(s + "/") for s in selected)]
    category = args.category or ("coding" if any(next(repo.glob(g), None) for m in CODE_MARKERS for g in (m, f"*/{m}"))
                                 else "research-knowledge-base")

    target = map_path(repo, selected[0])
    globs = [f"{glob.escape(f)}/**/*.md" for f in selected]
    leaves = sorted({p for f in selected for p in (repo / f).glob("**/*.md")
                     if p.is_file() and p.relative_to(repo).as_posix() != target
                     and not cli.excluded(p.relative_to(repo).as_posix(), args.exclude)
                     and not cli.FINGERPRINT.search(p.read_text(encoding="utf-8", errors="replace"))})
    bare = [p.relative_to(repo).as_posix() for p in leaves if cli.lacks_metadata(p)]

    if args.dry_run:
        print("Would include: " + ", ".join(f + "/" for f in selected))
        for name in skipped:
            print(f"  not included: {name}/ ({len(folders[name])} file(s)); add it with --path {name}")
        print(f"Category: {category}\nIndex: {target}\nDocs: {len(leaves)}, "
              f"{len(bare)} without metadata"
              + (" (each must get it: --strict)" if args.strict else " (would be listed under baseline)"))
        print("Nothing was changed.")
        return 0

    done: list[str] = []
    today = dt.date.today().isoformat()
    if not leaves:
        overview = repo / selected[0] / "overview.md"
        write_new(overview,
                  f'---\npurpose: "What this project is and how to work on it"\nstatus: current\n'
                  f"last-verified: {today}\naudience: both\n---\n\n# Overview\n\nReplace this with the facts "
                  f"someone needs first.\n", done, repo)
        leaves = [overview]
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
        "folders": [{"path": f, "category": category, "dials": {"stale_days": 90}} for f in selected],
        "ground_truth": {"map": target, "generator": "builtin", "leaf_globs": globs},
        "rules": {"always_on": [entry], "cap_bytes": cap},
        "pointers": {"question_table": [entry], "write_path": [entry]},
        "sweep": {"entrypoint": ".githooks/pre-commit", "hook": ".githooks/pre-commit", "ci": None},
        "retrieval": {"probe": [{"question": q, "leaf": first} for q in QUESTIONS]},
    }
    header = ("# Docs system profile. `docsys` checks the repo against it.\n"
              "# The retrieval probe is a placeholder: replace the questions and point each at the file that "
              "answers it.\n")
    if args.exclude:
        profile["ground_truth"]["exclude"] = args.exclude
    if args.strict:
        bare_listed: list[str] = []
    else:
        bare_listed = bare
    if bare_listed:
        profile["baseline"] = bare_listed
    write_new(repo / cli.PROFILE_NAME, header + yaml.safe_dump(profile, sort_keys=False, width=100), done, repo)

    ctx = cli.build_context(repo, cli.SCHEMA_DEFAULT)
    (repo / target).parent.mkdir(parents=True, exist_ok=True)
    (repo / target).write_text(cli.map_text(ctx), encoding="utf-8", newline="\n")
    done.append(f"wrote the index {target}")
    # A hook that fails from the first minute would block every commit, so it waits for a passing check.
    ctx = cli.build_context(repo, cli.SCHEMA_DEFAULT)
    failing = [r for r in cli.evaluate(ctx) if not r.ok and r.severity == "fail"]
    if args.no_hook:
        pass
    elif failing:
        done.append("the hook is not enabled yet; once `docsys` passes, enable it with: "
                    "git config core.hooksPath .githooks")
    elif interactive and not ask("Enable the pre-commit hook? [Y/n] > ", "y").lower().startswith("y"):
        done.append("the hook is not enabled; enable it with: git config core.hooksPath .githooks")
    else:
        done.append(enable_hook(repo))

    for line in done:
        print(f"  {line}")
    print(f"\n  Included: {', '.join(f + '/' for f in selected)}  (category: {category})")
    for name in skipped:
        print(f"  Not included: {name}/ ({len(folders[name])} file(s))")
    if failing:
        print("\n  The check does not pass yet:")
        for r in failing:
            print(f"    [{r.n}] {r.title}")
    if bare_listed:
        print(f"\n  {len(bare_listed)} existing file(s) have no metadata. They are listed under `baseline` in "
              f"{cli.PROFILE_NAME}:\n  exempt for now, and left out of the index. Add metadata to one and "
              f"remove it from the list.\n  New files need metadata; the list may only shrink.")
    print(f"\nRun `docsys` to check. To give an agent the same tools:\n  {MCP_LINE}")
    return 0
