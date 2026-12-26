"""`docsys mcp`: the gate and the index as MCP tools, over stdio, with no extra dependency.

It reads the repo's declaration and leaves on every call and keeps no index of its own. Messages are
newline-delimited JSON-RPC 2.0; only the tool part of the protocol is implemented.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import sys
from os.path import commonprefix
from pathlib import Path

from . import __version__, cli, update

PROTOCOL = "2025-06-18"


def _tool(name: str, description: str, **props: str) -> dict:
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "additionalProperties": False,
                            "properties": {k: {"type": "string", "description": v} for k, v in props.items()},
                            "required": [k for k in props if k == "question"]}}


TOOLS = [
    _tool("check", "Run the docsys gate on this repo and return the failures and warnings."),
    _tool("find", "Find which documentation file answers a question. Returns paths and their metadata, "
                  "not their text.", question="What you want to know."),
    _tool("status", "Is a documentation file current? Returns purpose, status, last-verified and audience "
                    "without reading the body. With no path, lists every file.", path="Repo-relative path."),
    _tool("write_map", "Regenerate the documentation index from the files' metadata."),
]


def _context(repo: Path) -> cli.Ctx:
    ctx = cli.build_context(repo, cli.SCHEMA_DEFAULT)
    if ctx.profile is None:
        raise ValueError(f"no readable {cli.PROFILE_NAME} in {repo}; run `docsys init` there")
    return ctx


def _row(path: str, fm: dict) -> str:
    return (f"{path} | status: {fm.get('status')} | last-verified: {fm.get('last-verified')} | "
            f"audience: {fm.get('audience')} | {fm.get('purpose')}")


def _unmapped(ctx: cli.Ctx) -> list[str]:
    exempt = cli.baseline(ctx)
    return [rel for p in cli.leaf_paths(ctx)
            if (rel := p.relative_to(ctx.repo).as_posix()) in exempt and cli.lacks_metadata(p)]


def _words(path: str) -> set[str]:
    return set(cli.probe_terms(re.sub(r"[/_.-]+", " ", path.removesuffix(".md"))))


def _overlap(terms: set[str], words: set[str]) -> int:
    """How many terms appear, counting a shared stem of five letters: deployed finds deployment."""
    return sum(any(a == b or len(commonprefix([a, b])) >= 5 for b in words) for a in terms)


def check(repo: Path, args: dict) -> str:
    ctx = _context(repo)
    results = cli.evaluate(ctx)
    bad = [r for r in results if not r.ok]
    if not bad:
        return f"PASS: {len(results)} checks, no failures or warnings."
    lines = [f"{sum(r.severity == 'fail' for r in bad)} failure(s), "
             f"{sum(r.severity == 'warn' for r in bad)} warning(s), of {len(results)} checks."]
    for r in bad:
        lines.append(f"[{r.n}] {r.severity.upper()} {r.title}\n{r.detail}")
    return "\n".join(lines)


def find(repo: Path, args: dict) -> str:
    """The question table first, then word overlap with each file's path and purpose line."""
    question = str(args.get("question") or "").strip()
    if not question:
        raise ValueError("`question` is required")
    ctx = _context(repo)
    terms = set(cli.probe_terms(question))
    lines: list[str] = []
    for name in ((ctx.profile.get("pointers") or {}).get("question_table") or []):
        p = repo / str(name)
        if p.is_file():
            for row in cli._question_rows(p.read_text(encoding="utf-8", errors="replace")):
                # The question cell only: a path in the answer cell would make any row match on a file name.
                score = _overlap(terms, set(cli.probe_terms(row.strip().strip("|").split("|")[0])))
                if score:
                    lines.append((score, f"from the question table in {name}: {row.strip()}"))
    pointed = [text for _, text in sorted(lines, key=lambda x: -x[0])[:3]]
    scored = [(_overlap(terms, _words(path) | set(cli.probe_terms(str(fm.get("purpose"))))), path, fm)
              for path, fm in cli.leaf_rows(ctx)]
    matches = [_row(path, fm) for score, path, fm in sorted(scored, key=lambda x: (-x[0], x[1])) if score][:5]
    named = sorted((-_overlap(terms, _words(p)), p) for p in _unmapped(ctx) if _overlap(terms, _words(p)))
    matches += [f"{p} | no metadata yet, matched by file name" for _, p in named[:5]]
    if not pointed and not matches:
        return "No file's purpose matches that question. Call `status` with no path to list them all."
    return "\n".join(pointed + matches)


def status(repo: Path, args: dict) -> str:
    ctx = _context(repo)
    rows, unmapped = dict(cli.leaf_rows(ctx)), _unmapped(ctx)
    path = str(args.get("path") or "").replace("\\", "/").strip()
    if not path:
        listed = [_row(p, fm) for p, fm in rows.items()] + [f"{p} | no metadata yet" for p in unmapped]
        return "\n".join(listed) or "No documentation files are declared."
    if path in unmapped:
        return f"{path} | no metadata yet, so how current it is is unknown"
    if path not in rows:
        raise ValueError(f"{path!r} is not a documentation file with metadata here")
    return _row(path, rows[path])


def write_map(repo: Path, args: dict) -> str:
    ctx = _context(repo)
    rel = (ctx.profile.get("ground_truth") or {}).get("map")
    if not rel:
        raise ValueError("the profile declares no ground_truth.map")
    target = (repo / str(rel)).resolve()
    if repo not in target.parents:
        raise ValueError("ground_truth.map points outside the repo")
    if target.exists() and not cli.FINGERPRINT.search(target.read_text(encoding="utf-8", errors="replace")):
        raise ValueError(f"{rel} exists and was not generated by docsys, so it was not overwritten")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(cli.map_text(ctx), encoding="utf-8", newline="\n")
    return f"Wrote {rel} with {len(cli.leaf_rows(ctx))} file(s)."


HANDLERS = {"check": check, "find": find, "status": status, "write_map": write_map}


def handle(repo: Path, message: dict) -> dict | None:
    """One request in, one response out. A notification (no id) gets none."""
    if "id" not in message or "method" not in message:
        return None
    method, params = message["method"], message.get("params") or {}
    reply = {"jsonrpc": "2.0", "id": message["id"]}
    if method == "initialize":
        reply["result"] = {"protocolVersion": params.get("protocolVersion") or PROTOCOL,
                           "capabilities": {"tools": {}},
                           "serverInfo": {"name": "docsys", "version": __version__}}
    elif method == "ping":
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": TOOLS}
    elif method == "tools/call" and params.get("name") in HANDLERS:
        try:
            # Anything a helper prints would corrupt the protocol stream.
            with contextlib.redirect_stdout(io.StringIO()):
                text, failed = HANDLERS[params["name"]](repo, params.get("arguments") or {}), False
        except Exception as exc:
            text, failed = f"{type(exc).__name__}: {exc}", True
        content = [{"type": "text", "text": text}]
        note = update.notice()
        if note:
            content.append({"type": "text", "text": note})
        reply["result"] = {"content": content, "isError": failed}
    elif method == "tools/call":
        reply["error"] = {"code": -32602, "message": f"unknown tool {params.get('name')!r}"}
    else:
        reply["error"] = {"code": -32601, "message": f"method not found: {method}"}
    return reply


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="docsys mcp", description="Serve the docsys tools over stdio.")
    ap.add_argument("--repo", default=".", help="the repo to serve (default: the current directory)")
    repo = Path(ap.parse_args(argv).repo).resolve()
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        try:
            message = json.loads(line.decode("utf-8"))
            if not isinstance(message, dict):
                raise ValueError("not an object")
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(repo, message)
        if reply is not None:
            sys.stdout.buffer.write(json.dumps(reply, default=str).encode("utf-8") + b"\n")
            sys.stdout.buffer.flush()
    return 0
