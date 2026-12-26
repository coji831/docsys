# Changelog

## 0.1.1 (2026-12-26)

- Install lines, the hook and the printed MCP line are pinned to the release. A hook written by 0.1.0 is
  unpinned; add `@v0.1.1` to it by hand.

## 0.1.0 (2026-12-26)

- First standalone version: the checker as a package, schema revision 4 and the guide shipped with it,
  and a self-test with a negative control for each of the 27 checks.
- `init` to set up a repo, and `mcp`, a dependency-free MCP server with four tools.
- A shrink-only `baseline`, so a repo with existing docs can adopt it without editing each one first.
- `init` finds documentation folders, asks which to include, and takes `--path`, `--exclude`, `--category`,
  `--strict`, `--dry-run` and `--yes`.
- A notice in command output and MCP results when a newer release exists, and `check-update`.
