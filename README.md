# docsys

A shape gate for the documentation an agent reads. It checks that every ground-truth file declares what
it is, that a generated index matches those files, that always-loaded rules stay under a byte budget and
that the rules point to the right file. It does not judge whether the text is true.

The commands below need [uv](https://docs.astral.sh/uv/) and Git. From a local checkout, `pip install .`
gives the same `docsys` command.

## Set up a repo

```bash
uvx --from git+https://github.com/coji831/docsys@v0.1.1 docsys init
```

`init` writes `docsys.yaml`, a starter doc and index, a question table in `AGENTS.md` and a
pre-commit hook. It overwrites nothing.

It looks for `docs/`, `doc/`, `documentation/`, `wiki/` and `adr/` folders, and asks which to include when
there is more than one.

| Flag | Does |
| --- | --- |
| `--path DIR` | include this folder without asking (repeatable) |
| `--exclude GLOB` | leave files out, such as `docs/archive/**` (repeatable) |
| `--category` | `coding`, `client-engagement` or `research-knowledge-base`; guessed if not given |
| `--strict` | no baseline: every existing doc needs metadata now |
| `--no-hook` | write the hook but do not enable it |
| `--dry-run` | show what would happen and change nothing |
| `--yes` | accept the defaults without asking |

These are saved in `docsys.yaml`, so every later run and the hook check the same files. An agent can run
`--dry-run`, ask you which folders, then pass `--path`.

**Already have docs?** Files in the included folders without metadata are listed under `baseline` in `docsys.yaml`.
They are exempt and left out of the index; new files need the metadata shown below. Add metadata to an old
file and remove it from the list. The list may only shrink, compared with the last commit.

## Give an agent access (MCP)

```bash
claude mcp add docsys -- uvx --from git+https://github.com/coji831/docsys@v0.1.1 docsys mcp
```

Tools: `check`, `find` (which file answers a question), `status` (is a file current) and `write_map`.
Other MCP clients use the same command: `uvx`, with the arguments after it.

## New versions

When a newer release exists, the command prints a notice on stderr, and each MCP tool result carries it as
an extra text block that asks the agent to suggest upgrading. Nothing upgrades by itself.

- `docsys check-update` asks now: exit 0 up to date, 2 newer version, 1 could not reach the repo.
- The notice looks up this repo's release tags with `git ls-remote`, at most once a day. It sends nothing else.
- The pre-commit hook never looks. Set `DOCSYS_NO_UPDATE_CHECK=1` to turn it off everywhere; it is also off
  when `CI` is set.

The install lines above are pinned to a release, and so are the hook and MCP line that `init` prints. To
upgrade, change the tag in your MCP config and `.githooks/pre-commit`.

## Use

`init` writes `docsys.yaml` for you. A repo without one is not judged. This is what it can hold:

```yaml
schema_revision: 4
folders:
  - path: docs
    category: research-knowledge-base   # or: coding, client-engagement
    dials: {stale_days: 90}
ground_truth:
  map: docs/README.md
  generator: builtin
  leaf_globs: ["docs/**/*.md"]
rules:
  always_on: [AGENTS.md]
  cap_bytes: 8000
pointers:
  question_table: [AGENTS.md]   # holds a | Question | Read | table
  write_path: [AGENTS.md]       # says where a new fact goes
sweep:
  entrypoint: scripts/check.sh  # the file that runs the gate
  hook: null
  ci: null
retrieval:
  probe:                        # five facts someone needs here, and the file that answers each
    - {question: "what are we building, and for whom?", leaf: docs/a.md}
    - {question: "how is it deployed?", leaf: docs/a.md}
    - {question: "how are the tests run?", leaf: docs/a.md}
    - {question: "which environment variables are needed?", leaf: docs/a.md}
    - {question: "how does sign-in work?", leaf: docs/a.md}
```

Each file under `docs/` starts with:

```yaml
---
purpose: "one sentence; it becomes the row in the index"
status: current          # current | historical | parked | proposal
last-verified: 2026-01-01
audience: agent          # agent | human | both
---
```

| Command | What it does |
| --- | --- |
| `docsys init` | declare a docs system in this repo |
| `docsys mcp` | serve the tools to an agent over stdio |
| `docsys` | run the 27 checks and print what failed (`-v` shows all); exit 1 on a failure |
| `docsys --write-map` | regenerate the index |
| `docsys --list` | what each check enforces, and why |
| `docsys --probe` | compare the cost of finding a fact with and without pointers |
| `docsys --self-test` | prove every check fails when its subject is broken |

The shape is defined in [`docsys.schema.yaml`](src/docsys/docsys.schema.yaml) and explained
in [the guide](src/docsys/docsys.md). Licensed MIT.
