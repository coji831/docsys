"""Tell the caller when a newer release exists.

The newest `vX.Y.Z` tag of the repo is the newest version. It is looked up at most once a day, the answer
is cached, and every failure is silent: a version check must never break or visibly slow the real work.
Off when DOCSYS_NO_UPDATE_CHECK or CI is set.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from . import __version__

SOURCE = "https://github.com/coji831/docsys"
EVERY = 24 * 60 * 60
TIMEOUT = 3
TAG = re.compile(r"refs/tags/v(\d+)\.(\d+)\.(\d+)$")


def source() -> str:
    return os.environ.get("DOCSYS_UPDATE_URL") or SOURCE


def disabled() -> bool:
    return bool(os.environ.get("DOCSYS_NO_UPDATE_CHECK") or os.environ.get("CI"))


def cache_file() -> Path:
    base = os.environ.get("DOCSYS_CACHE_DIR")
    if base:
        return Path(base) / "update.json"
    root = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else os.environ.get("XDG_CACHE_HOME")
    return Path(root or Path.home() / ".cache") / "docsys" / "update.json"


def number(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", version)[:3])


def fetch() -> str | None:
    """The newest release tag, `""` when there is none, None when the source could not be asked."""
    try:
        r = subprocess.run(["git", "ls-remote", "--tags", "--refs", source()], capture_output=True, text=True,
                           timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    found = [tuple(map(int, m.groups())) for m in map(TAG.search, r.stdout.splitlines()) if m]
    return ".".join(map(str, max(found))) if found else ""


def latest(force: bool = False) -> str | None:
    path, now = cache_file(), time.time()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if not force and saved["source"] == source() and 0 <= now - saved["at"] < EVERY:
            return saved["latest"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    found = fetch()
    try:
        # A failed lookup is cached too, so that being offline costs the timeout once a day, not every run.
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"source": source(), "at": now, "latest": found}), encoding="utf-8")
    except OSError:
        pass
    return found


def message(new: str) -> str:
    pinned = f"git+{source()}@v{new}"
    return (f"docsys {new} is available; this is {__version__}. Tell the user and suggest upgrading; do not "
            f"upgrade without their approval.\n"
            f"  uvx:  uvx --refresh --from {pinned} docsys --version\n"
            f"        then put v{new} in the MCP config and .githooks/pre-commit, and restart the MCP server\n"
            f"  pip:  pip install --upgrade {pinned}")


def notice() -> str | None:
    """The message when a newer release exists, else None."""
    if disabled():
        return None
    new = latest()
    return message(new) if new and number(new) > number(__version__) else None


def main(argv: list[str]) -> int:
    """`docsys check-update`: ask now. 0 up to date, 2 newer version, 1 could not ask."""
    new = latest(force=True)
    if new is None:
        print(f"docsys {__version__}: could not reach {source()}")
        return 1
    if new and number(new) > number(__version__):
        print(message(new))
        return 2
    print(f"docsys {__version__} is up to date")
    return 0
