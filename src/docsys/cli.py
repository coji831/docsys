"""docsys.cli - the gate over a docs system's SHAPE.

WHY THIS EXISTS
    `docsys.schema.yaml` (revision 1) froze a shape: the five harness parts, the four
    layer jobs, the three categories, the leaf contract, the map's fingerprint rule, the checks'
    meta-rules and the enforcement policy. Until now NOTHING READ IT. A schema that only agrees with
    itself is a document, not a contract - and the survey that produced it found exactly this defect
    in nine repos: rigor without a gate decays, and scope without a budget grows.

    This is the reader. It resolves every severity it applies OUT OF THE SCHEMA rather than
    restating it, so a future revision can move a check between fail and warn without editing this
    file. That is the same move as reading an archetype set out of the spine: ask the original.

WHAT IT DOES NOT DO
    It does not judge prose, and it does not check that a leaf is TRUE. It checks that the shape
    holds - that the frame is complete, that a repo's declaration matches its disk, that the leaves
    carry the contract, that the index still matches what it indexes. Truth is the citation's job
    and the audit's job.

TWO RULES IT OBEYS, BECAUSE THE SCHEMA SAYS SO
    FAIL OPEN ON ABSENCE - a folder, or a repo, that never declared itself is not judged. No
    `docsys.yaml` means this script runs the seven frame checks and says so; it never invents
    a profile. That is what makes it safe to drop into a repo that has not adopted anything.
    FAIL CLOSED ON SHAPE - once a repo declares itself, the declaration is checked against the
    disk, and a gap is a failure, not a note. Warn on parameters, fail on contract.

    A RATCHET IS NOT CHECKED HERE. `settings.dials` are lower-only, but a ratchet needs HISTORY -
    the value it must not rise above is last month's, and this script has one snapshot. Do not add
    a check that compares a cap to the schema's default: the default is the REFERENCE repo's
    number, and an opening cap above it is a real possibility, not a defect. The ratchet is
    enforced by the profile's own recorded value and by review.

USAGE
    docsys                      # the repo in the current directory, against the packaged schema
    docsys --repo path/to/repo  # any repo, same schema
    docsys --write-map          # regenerate the declared map
    docsys --probe              # price retrieval along both paths
    docsys --self-test          # the negative control for every check
    docsys --list               # what this enforces, and why

    `--probe` is a MEASUREMENT and not an index: it writes nothing, builds nothing, and reports what
    the declared leaf costs against what a grep would cost. The rest is a gate.
    Exit 0 = shaped correctly (or nothing declared). Exit 1 = a failure. Warnings never fail the run.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import __version__

SCHEMA_DEFAULT = Path(__file__).resolve().with_name("docsys.schema.yaml")
PROFILE_NAME = "docsys.yaml"

# A leaf starts with a frontmatter block or it is not a leaf. Anchored at the very first byte - a
# `---` further down is a horizontal rule, and treating one as frontmatter is how a checker starts
# reporting leaves that do not exist.
FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.S)
FINGERPRINT = re.compile(r"<!--\s*sources:\s*([0-9a-f]{16})\s*-->")
DATE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")

GROUP_WHY = {
    "frame": "the frame itself - what the schema froze, before anything is measured against it",
    "declaration": "what the repo says about itself, against what is on its disk",
    "leaves": "the units an agent lands in, and whether they declare what the map needs",
    "gate": "whether any of this is wired to something that runs",
    "retrieval": "the retrieval contract, and the probe that prices it",
    "identity": "what a hash is over - and whether anything can rewrite it without you noticing",
}


# ------------------------------------------------------------------------------------------------ model
@dataclass
class Check:
    n: int
    group: str
    title: str
    why: str
    fn: "object"
    severity: str = "fail"
    schema_key: str | None = None
    break_it: "object" = None


@dataclass
class Ctx:
    repo: Path
    schema_root: Path
    schema_path: Path
    schema: dict
    schema_error: str = ""
    profile: dict | None = None
    profile_path: Path | None = None
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


@dataclass
class Result:
    n: int
    title: str
    severity: str
    ok: bool
    detail: str = ""


CHECKS: list[Check] = []


def check_out(n: int, ok: bool, detail: str = "") -> tuple[bool, str]:
    return ok, detail


def register(n, group, title, why, fn=None, severity="fail", schema_key=None, break_it=None):
    """Register one check. `fn` arrives from the decorator, so the registry stays a single list."""

    def deco(f):
        CHECKS.append(Check(n, group, title, why, f, severity, schema_key, break_it))
        return f

    return deco(fn) if fn is not None else deco


# ------------------------------------------------------------------------------------------------ helpers
def load_yaml(path: Path) -> tuple[dict | None, str]:
    if not path.exists():
        return None, f"{path} does not exist"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return None, f"{path} is not valid YAML: {str(exc).splitlines()[0]}"
    if not isinstance(data, dict):
        return None, f"{path} does not parse to a mapping"
    return data, ""


def frontmatter_of(path: Path) -> dict | None:
    """The leaf's frontmatter, or None. A block that does not parse is a defect, so return {}."""
    m = FRONTMATTER.match(path.read_text(encoding="utf-8", errors="replace"))
    if not m:
        return None
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def declared_folders(ctx: Ctx) -> list[dict]:
    folders = (ctx.profile or {}).get("folders") or []
    return [f for f in folders if isinstance(f, dict)]


def excluded(rel: str, patterns: list[str]) -> bool:
    """`*` crosses folders here, so `docs/archive/**` takes everything below it."""
    return any(fnmatch.fnmatch(rel, str(p)) for p in patterns)


def leaf_glob_matches(ctx: Ctx) -> list[Path]:
    """Everything the leaf globs match, MINUS the file the profile declares as its map.

    No fingerprint test here - this is the honest count of "files that look like leaves", which is
    what a warning about an unmapped layer needs. The map is excluded by DECLARATION so that
    regenerating it cannot change the number it is reported against.
    """
    gt = (ctx.profile or {}).get("ground_truth") or {}
    skip = (ctx.repo / str(gt["map"])).resolve() if gt.get("map") else None
    out: list[Path] = []
    for g in gt.get("leaf_globs") or []:
        for p in ctx.repo.glob(str(g)):
            if (p.is_file() and p.resolve() != skip
                    and not excluded(p.relative_to(ctx.repo).as_posix(), gt.get("exclude") or [])):
                out.append(p)
    return sorted(set(out))


def leaf_paths(ctx: Ctx) -> list[Path]:
    """The leaves. THE MAP IS NOT ONE OF THEM, AND IT SAYS SO ITSELF.

    A generated map carries the `<!-- sources: ... -->` fingerprint, and that marker is what this
    reads - not only the profile's `ground_truth.map`. The difference matters: if the leaf set
    depended on the DECLARATION, then setting `map: null` would silently ADD the map file to the
    leaves, and a repo would be told off about a file its own generator wrote. Reading the marker
    keeps the leaf set stable while a declaration changes.
    """
    return [p for p in leaf_glob_matches(ctx)
            if not FINGERPRINT.search(p.read_text(encoding="utf-8", errors="replace"))]
    seen, uniq = set(), []
    for p in sorted(out):
        key = p.resolve()
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    return uniq


def owning_folder(ctx: Ctx, leaf: Path) -> dict | None:
    """The declared folder with the LONGEST prefix match - the innermost declaration wins."""
    rel = leaf.relative_to(ctx.repo).as_posix()
    best: dict | None = None
    for f in declared_folders(ctx):
        p = str(f.get("path", "")).strip("/")
        if p and (rel == p or rel.startswith(p + "/")):
            if best is None or len(p) > len(str(best.get("path", "")).strip("/")):
                best = f
    return best


def dial(ctx: Ctx, folder: dict | None, name: str):
    """A folder's own dial, else the schema's default. The schema is the only place a default lives."""
    if folder:
        own = (folder.get("dials") or {}).get(name)
        if own is not None:
            return own
    for d in (ctx.schema.get("settings") or {}).get("dials") or []:
        if d.get("name") == name:
            return d.get("default")
    return None


def horizon(ctx: Ctx, folder: dict | None):
    """The category's staleness horizon: the folder's override, else the schema's per-category value."""
    if folder:
        own = (folder.get("dials") or {}).get("stale_days")
        if own is not None:
            return own
    cat = (folder or {}).get("category")
    per = ((ctx.schema.get("settings") or {}).get("per_category") or {}).get(cat) or {}
    return per.get("stale_days")


def severity_mapping(ctx: Ctx) -> dict:
    return ((ctx.schema.get("frame") or {}).get("enforcement") or {}).get("severity_mapping") or {}


def resolve_severity(ctx: Ctx, chk: Check) -> tuple[str, str]:
    """(severity, problem). A schema_key the schema does not list is a problem, not a silent default."""
    if not chk.schema_key:
        return chk.severity, ""
    em = severity_mapping(ctx)
    fails, warns = em.get("fail_on") or [], em.get("warn_on") or []
    if chk.schema_key in fails and chk.schema_key in warns:
        return "fail", f"[{chk.n}] {chk.schema_key} is in BOTH lists"
    if chk.schema_key in fails:
        return "fail", ""
    if chk.schema_key in warns:
        return "warn", ""
    return chk.severity, f"[{chk.n}] the schema names no severity for {chk.schema_key!r}"


# --------------------------------------------------------------------------------- group: the frame
@register(1, "frame", "the schema parses, with a revision and a lock date",
          "Without a revision nothing can be reported against a known frame, and a check run "
          "against an unknown frame is not a check.", None,
          break_it=lambda repo: mutate_schema_yaml(repo, lambda s: s.update(locked="yesterday")))
def c1(ctx):
    if ctx.schema_error:
        return False, ctx.schema_error
    rev = ctx.schema.get("revision")
    if not isinstance(rev, int) or rev < 1:
        return False, f"revision is {rev!r}, not an integer >= 1"
    if not DATE.match(str(ctx.schema.get("locked", ""))):
        return False, f"locked is {ctx.schema.get('locked')!r}, not YYYY-MM-DD"
    return True, f"{ctx.schema_path.name} . revision {rev} . locked {ctx.schema['locked']}"


@register(2, "frame", "the five harness parts are present, and there is no sixth",
          "The parts are what makes the frame content-agnostic. A pattern that needs a sixth part "
          "means the FRAME is changing, not the settings - which is a different decision.", None,
          break_it=lambda repo: mutate_schema_yaml(
              repo, lambda s: s["frame"]["harness"]["parts"].update(
                  {f"part{len(s['frame']['harness']['parts'])}": {"fixes": "x", "why": "y"}})))
def c2(ctx):
    want = ["slots", "contract", "addressing", "routing", "instrumentation"]
    have = list(((ctx.schema.get("frame") or {}).get("harness") or {}).get("parts") or {})
    missing = [p for p in want if p not in have]
    extra = [p for p in have if p not in want]
    if missing:
        return False, "missing: " + ", ".join(missing)
    if extra:
        return False, ("extra: " + ", ".join(extra) +
                       "\nA sixth part is a frame change, not a dial move. Bump the revision.")
    return True, f"{len(have)} parts: " + ", ".join(have)


@register(3, "frame", "the four layer jobs are present",
          "The slots are the first harness part. A layer that is not a JOB is a folder wearing "
          "another layer's name, which is the defect no amount of number-checking finds.", None,
          break_it=lambda repo: mutate_schema_yaml(
              repo, lambda s: s["frame"].__setitem__(
                  "layers", [l for l in s["frame"]["layers"] if l.get("job") != "history"])))
def c3(ctx):
    want = ["rules", "working-state", "ground-truth", "history"]
    have = [str(l.get("job")) for l in ((ctx.schema.get("frame") or {}).get("layers") or [])]
    missing = [j for j in want if j not in have]
    return (not missing), ("missing: " + ", ".join(missing)) if missing else ", ".join(have)


@register(4, "frame", "the categories are exactly the three, and the fourth is a procedure",
          "`other` is not a category - it is the derivation procedure. A folder left in an `other` "
          "bucket is an unmade decision, which is the thing the closed set exists to prevent.", None,
          break_it=lambda repo: mutate_schema_yaml(
              repo, lambda s: s["frame"]["categories"].update({"other": {"test": "derive it"}})))
def c4(ctx):
    want = {"coding", "client-engagement", "research-knowledge-base"}
    have = set(((ctx.schema.get("frame") or {}).get("categories") or {}))
    if have != want:
        return False, (f"the set is {sorted(have)}; expected {sorted(want)}"
                       + ("\n`other` is the derivation procedure, not a category."
                          if "other" in have else ""))
    deriv = (((ctx.schema.get("frame") or {}).get("tests") or {}).get("category_derivation") or {})
    if not deriv.get("forbid") or "other" not in str(deriv.get("forbid")).lower():
        return False, "tests.category_derivation does not forbid `other`"
    return True, "three categories, and the derivation procedure forbids a fourth bucket"


@register(5, "frame", "the leaf contract and the map contract are complete",
          "The map is generated FROM the four fields, so a leaf without them is a leaf nobody can "
          "find. `last-verified` is decoration until a check reads it - this is that reading.", None,
          break_it=lambda repo: mutate_schema_yaml(
              repo, lambda s: s["frame"]["leaf_contract"].__setitem__(
                  "fields", [f for f in s["frame"]["leaf_contract"]["fields"]
                             if f.get("name") != "last-verified"])))
def c5(ctx):
    lc = ((ctx.schema.get("frame") or {}).get("leaf_contract") or {})
    names = [f.get("name") for f in lc.get("fields") or []]
    want = ["purpose", "status", "last-verified", "audience"]
    if names != want:
        return False, f"fields are {names}; expected {want} (in that order - the map renders them)"
    bad = [f.get("name") for f in lc["fields"]
           if not f.get("required") or (f.get("type") == "enum" and not f.get("vocabulary"))]
    if bad:
        return False, "these fields are not required, or their vocabulary is empty: " + ", ".join(bad)
    mc = ((ctx.schema.get("frame") or {}).get("map_contract") or {})
    if not (mc.get("generated") and mc.get("hand_edited") is False):
        return False, "map_contract must declare generated: true and hand_edited: false"
    fp = mc.get("fingerprint") or {}
    if not (fp.get("covers") and fp.get("excludes")):
        return False, "map_contract.fingerprint must say what it covers AND what it excludes"
    return True, "four fields, two closed vocabularies, a fingerprint that names its own limits"


@register(6, "frame", "the enforcement policy is complete, and every severity the schema names resolves",
          "The policy is this script's behaviour written as data. A check labelled with a "
          "schema_key that appears in neither list would silently vanish from the gate.", None,
          break_it=lambda repo: mutate_schema_yaml(
              repo, lambda s: s["frame"]["enforcement"]["policy"].pop("contract_violation", None)))
def c6(ctx):
    enf = ((ctx.schema.get("frame") or {}).get("enforcement") or {})
    policy = enf.get("policy") or {}
    want = ["no_profile", "no_declared_folder", "unclassified_folder", "contract_violation",
            "parameter_out_of_range", "folder_claims_a_category_it_is_not",
            "frame_key_edited_without_a_revision_bump"]
    missing = [k for k in want if k not in policy]
    if missing:
        return False, "the policy is missing: " + ", ".join(missing)
    em = severity_mapping(ctx)
    if not em.get("fail_on") or not em.get("warn_on"):
        return False, "enforcement.severity_mapping needs both fail_on and warn_on"
    if not enf.get("asymmetry"):
        return False, "enforcement.asymmetry is missing - fail open on absence, fail closed on shape"
    unresolved = [f"[{c.n}] {c.schema_key}" for c in CHECKS
                  if c.schema_key and resolve_severity(ctx, c)[1]]
    if unresolved:
        return False, "the schema names no severity for: " + "; ".join(unresolved)
    keyed = [c.n for c in CHECKS if c.schema_key]
    return True, (f"{len(want)} policy flags; {len(keyed)} of {len(CHECKS)} checks take their "
                  f"severity from the schema: {', '.join(str(n) for n in keyed)}")


@register(7, "frame", "the schema's guide pointer resolves, both ways",
          "The schema is the authority and the guide is the explanation, so each has to find the "
          "other. A pointer that names a file which is gone is the defect check 34 of the reference "
          "found twice on its first run.", None,
          break_it=lambda repo: mutate_schema_yaml(
              repo, lambda s: s.update(guide="no-such-guide.md")))
def c7(ctx):
    guide_rel = ctx.schema.get("guide")
    if not guide_rel:
        return False, "the schema declares no guide"
    guide = ctx.schema_root / str(guide_rel)
    if not guide.exists():
        return False, f"the schema points at {guide_rel}, which does not exist"
    if ctx.schema_path.name not in guide.read_text(encoding="utf-8", errors="replace"):
        return False, f"{guide_rel} does not name {ctx.schema_path.name} - the pointer is one-way"
    return True, f"{guide_rel} exists and names {ctx.schema_path.name}"


# --------------------------------------------------------------------------- group: the declaration
@register(8, "declaration", "the profile declares a schema_revision that matches the schema",
          "A profile written against revision 1 and checked against revision 4 was never checked. "
          "This is the frame-edited-without-a-revision-bump failure, seen from the repo's side.",
          severity="fail", schema_key="frame-edited-without-revision-bump",
          break_it=lambda repo: mutate_profile_yaml(repo, lambda p: p.update(schema_revision=99)))
def c8(ctx):
    got, want = ctx.profile.get("schema_revision"), ctx.schema.get("revision")
    if got != want:
        return False, (f"the profile says {got!r}; the schema is revision {want}. A frame change "
                       "makes every conforming folder non-conforming at once - re-read the guide.")
    return True, f"revision {want}"


@register(9, "declaration", "the profile invents no key, and omits no required one",
          "A repo that grows its own contract has a second contract, and the two will disagree. "
          "The profile's vocabulary is the schema's, or the schema is not the authority.", None,
          break_it=lambda repo: mutate_profile_yaml(repo, lambda p: p.update(invented_key=1)))
def c9(ctx):
    shape = ((ctx.schema.get("settings") or {}).get("profile_shape") or {})
    required, optional = set(shape.get("required") or {}), set(shape.get("optional") or {})
    known = required | optional
    extra = sorted(set(ctx.profile) - known)
    missing = sorted(required - set(ctx.profile))
    if extra:
        return False, "not in the schema: " + ", ".join(extra)
    if missing:
        return False, "required and absent: " + ", ".join(missing)
    return True, f"{len(required)} required keys present, nothing invented"


@register(10, "declaration", "every declared folder exists",
          "The profile is the record of what the repo holds. A record naming a path that is gone "
          "cannot be audited against the thing it describes.", None,
          break_it=lambda repo: mutate_profile_yaml(
              repo, lambda p: p["folders"][0].update(path="no-such-folder")))
def c10(ctx):
    bad = [str(f.get("path")) for f in declared_folders(ctx)
           if not (ctx.repo / str(f.get("path", ""))).is_dir()]
    return (not bad), ("no such folder: " + ", ".join(bad)) if bad else \
        f"{len(declared_folders(ctx))} declared folders all exist"


@register(11, "declaration", "every declared folder carries a category the schema knows",
          "The category is a parameter set - the test, the citation, the staleness horizon, the "
          "leaf expectation. An unclassified folder gets the wrong parameters silently.",
          severity="warn",
          break_it=lambda repo: mutate_profile_yaml(
              repo, lambda p: p["folders"][0].update(category="misc")))
def c11(ctx):
    cats = set(((ctx.schema.get("frame") or {}).get("categories") or {}))
    bad = [f"missing category on {f.get('path')}" for f in declared_folders(ctx)
           if not f.get("category")]
    bad += [f"{f.get('path')} is {f.get('category')!r}" for f in declared_folders(ctx)
            if f.get("category") and f.get("category") not in cats]
    return (not bad), ("\n".join(bad)) if bad else ", ".join(sorted(cats))


@register(12, "declaration", "the map is declared, and the file is there",
          "The map is the addressing half of the harness. A ground-truth layer without one is "
          "indexed by hand - and a hand-maintained index drifts from what it indexes.", None,
          break_it=lambda repo: mutate_profile_yaml(
              repo, lambda p: p["ground_truth"].update(map=None)))
def c12(ctx):
    gt = ctx.profile.get("ground_truth") or {}
    rel = gt.get("map")
    if not rel:
        return False, ("ground_truth.map is unset. The ground-truth layer has no generated index; "
                       "whatever index exists is hand-maintained. Fix: declare the map, then run "
                       "`--write-map`.")
    if not (ctx.repo / str(rel)).is_file():
        return False, f"the profile declares {rel}, which does not exist"
    return True, str(rel)


@register(13, "declaration", "the map is generated, and it still matches its leaves",
          "Freshness is two checks, never one: the map must match its inputs (the map is honest) "
          "and a human must have re-read the leaf (the leaf is alive). This is the first.",
          severity="fail", schema_key="map-does-not-match-its-inputs",
          break_it=lambda repo: _break_fingerprint_value(repo))
def c13(ctx):
    gt = ctx.profile.get("ground_truth") or {}
    rel = gt.get("map")
    if not rel:
        return True, "no map declared - check 12 already reports that, so this reports nothing twice"
    path = ctx.repo / str(rel)
    if not path.is_file():
        return True, "the map is missing - check 12 owns that"
    gen = gt.get("generator")
    if gen and gen != "builtin":
        proc = subprocess.run(str(gen).split() + ["--check"], cwd=ctx.repo,
                              capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            return False, f"`{gen} --check` exited {proc.returncode}: {proc.stdout.strip()[:400]}"
        return True, f"`{gen} --check` clean"
    text = path.read_text(encoding="utf-8", errors="replace")
    m = FINGERPRINT.search(text)
    if not m:
        return False, (f"{rel} carries no `<!-- sources: ... -->` fingerprint, so nothing can tell "
                       "whether it is current")
    rows = leaf_rows(ctx)
    if not rows:
        return True, f"{rel} has a fingerprint and there are no leaves to compare it against"
    want = fingerprint(rows)
    if m.group(1) != want:
        listed = {r[0] for r in rows}
        named = set(re.findall(r"^\|\s*`([^`]+)`", text, re.M))
        drift = sorted(listed - named)[:5]
        extra = sorted(named - listed)[:5]
        detail = [f"the map records {m.group(1)}; its leaves hash to {want}"]
        if drift:
            detail.append("on disk, not in the map: " + ", ".join(drift))
        if extra:
            detail.append("in the map, not on disk: " + ", ".join(extra))
        detail.append("regenerate with `--write-map` after editing a leaf's fields")
        return False, "\n".join(detail)
    return True, f"{len(rows)} leaves, fingerprint {want}"


@register(14, "declaration", "every declared always-on rule file exists",
          "The load budget is measured over files that must actually be loaded. A declared rule "
          "that is gone is a rule nobody follows and a budget that measures nothing.", None,
          break_it=lambda repo: mutate_profile_yaml(
              repo, lambda p: p["rules"]["always_on"].append(".github/instructions/gone.md")))
def c14(ctx):
    rules = ctx.profile.get("rules") or {}
    bad = [f for f in rules.get("always_on") or [] if not (ctx.repo / f).is_file()]
    return (not bad), ("declared but missing: " + ", ".join(bad)) if bad else \
        f"{len(rules.get('always_on') or [])} always-on file(s)"


@register(15, "declaration", "the always-on rule load is inside its cap",
          "Scope without a budget grows - it is how the counter-example reached 60,083 B of "
          "unconditional rules with no cap, five times the reference.",
          severity="warn", schema_key="load-over-cap",
          break_it=lambda repo: mutate_profile_yaml(repo, lambda p: p["rules"].update(cap_bytes=10)))
def c15(ctx):
    rules = ctx.profile.get("rules") or {}
    files = [ctx.repo / f for f in rules.get("always_on") or []]
    total = sum(f.stat().st_size for f in files if f.is_file())
    cap = rules.get("cap_bytes")
    if cap is None:
        return False, "rules.cap_bytes is unset - an uncapped load is the defect this dial exists for"
    if total > cap:
        return False, (f"{total} B declared, cap {cap} B (over by {total - cap}). The cap is a "
                       "ratchet: lower it when you earn it, never raise it to make room.")
    return True, f"{total} B / {cap} B"


@register(16, "declaration", "the pointers exist, and the question table maps questions to leaves",
          "Two of the three retrieval rules are tables in files, and a rule nobody loads is not a "
          "rule. The write path fires when a fact is LEARNED, which is in the code, not in docs/.",
          None,
          break_it=lambda repo: _break_pointer(repo))
def c16(ctx):
    ptr = ctx.profile.get("pointers") or {}
    tables = list(ptr.get("question_table") or [])
    writes = list(ptr.get("write_path") or [])
    if not tables or not writes:
        return False, "pointers.question_table and pointers.write_path both have to name a file"
    missing = [f for f in tables + writes if not (ctx.repo / f).is_file()]
    if missing:
        return False, "declared but missing: " + ", ".join(missing)
    known = [p.relative_to(ctx.repo).as_posix() for p in leaf_paths(ctx)]
    blind = [f for f in dict.fromkeys(tables + writes)
             if not any(k in (ctx.repo / f).read_text(encoding="utf-8", errors="replace")
                        for k in known)]
    if known and blind:
        return False, ("these name no leaf the profile declares, so they route nowhere: "
                       + ", ".join(blind)
                       + "\nA pointer is a question -> leaf table, and the write path has to name "
                         "the leaf a durable fact goes to. The router otherwise fires only once "
                         "you are already at the destination.")
    # WIDENED AT REVISION 4: naming a leaf is not enough. A TABLE OF PATHS is the anti-pattern the
    # frame names, and it passed this check because the check asked only whether leaf names appeared.
    # A question table answers a QUESTION, so a row has to pair one with a leaf.
    shapeless = []
    for f in dict.fromkeys(tables):
        rows = _question_rows((ctx.repo / f).read_text(encoding="utf-8", errors="replace"))
        if not rows or not any(k in r for r in rows for k in known):
            shapeless.append(f)
    if known and shapeless:
        return False, ("these name leaves but map no QUESTION, so they are a list of paths: "
                       + ", ".join(shapeless)
                       + "\nThe frame's rule is a question -> leaf table. A list of paths is the "
                         "anti-pattern it names, because keyword search fails on overloaded "
                         "vocabulary while a question does not.")
    return True, f"{len(set(tables + writes))} pointer file(s), {len(known)} leaf(es)"


# ---------------------------------------------------------------------------------- group: the leaves
def baseline(ctx: Ctx) -> set[str]:
    """The leaves the profile exempts from the contract because they predate it."""
    raw = (ctx.profile or {}).get("baseline")
    return {str(p) for p in raw} if isinstance(raw, list) else set()


def lacks_metadata(path: Path) -> bool:
    """Neither of the fields only this contract uses. A file with its own `title:` block counts."""
    fm = frontmatter_of(path) or {}
    return "purpose" not in fm and "last-verified" not in fm


def committed_baseline(ctx: Ctx) -> set[str] | None:
    """The list as of HEAD, or None where there is nothing to compare with."""
    try:
        r = subprocess.run(["git", "-C", str(ctx.repo), "show", f"HEAD:./{PROFILE_NAME}"],
                           capture_output=True)
        old = yaml.safe_load(r.stdout.decode("utf-8")) if r.returncode == 0 else None
    except (OSError, UnicodeError, yaml.YAMLError):
        return None
    listed = old.get("baseline") if isinstance(old, dict) else None
    return {str(p) for p in listed} if isinstance(listed, list) else None


@register(17, "leaves", "every leaf carries the contract's fields, with closed-vocabulary values",
          "The map is generated from these four fields, so a leaf without them is invisible to "
          "every reader that starts at the map. The vocabularies are closed - a value outside the "
          "list is a finding, not a new option.",
          severity="fail", schema_key="leaf-frontmatter-missing-or-invalid",
          break_it=lambda repo: regen_map(repo, _strip_frontmatter))
def c17(ctx):
    lc = ((ctx.schema.get("frame") or {}).get("leaf_contract") or {})
    fields = [f for f in lc.get("fields") or []]
    bad: list[str] = []
    exempt, found = baseline(ctx), set()
    for leaf in leaf_paths(ctx):
        rel = leaf.relative_to(ctx.repo).as_posix()
        fm = frontmatter_of(leaf)
        if rel in exempt and lacks_metadata(leaf):
            found.add(rel)
            continue
        if fm is None:
            bad.append(f"{rel}: no frontmatter")
            continue
        for f in fields:
            name = f.get("name")
            if f.get("required") and not fm.get(name):
                bad.append(f"{rel}: {name} is missing or empty")
            elif f.get("type") == "enum" and fm.get(name) not in (f.get("vocabulary") or []):
                bad.append(f"{rel}: {name}={fm.get(name)!r} is not one of {f.get('vocabulary')}")
        lv = str(fm.get("last-verified") or "")
        if lv and not DATE.match(lv):
            bad.append(f"{rel}: last-verified={lv!r} is not YYYY-MM-DD")
    for rel in sorted(exempt - found):
        bad.append(f"{rel}: listed in `baseline` but it has metadata or is gone; remove it from the list "
                   f"(an empty list stays as `baseline: []`)")
    before = committed_baseline(ctx)
    for rel in sorted(exempt - before) if before is not None else []:
        bad.append(f"{rel}: added to `baseline`, which may only shrink; give the file metadata instead")
    if found:
        ctx.notes.append(f"{len(found)} file(s) are in `baseline`: exempt from metadata until someone adds it")
    return (not bad), ("\n".join(bad[:20]) + (f"\n... and {len(bad) - 20} more" if len(bad) > 20 else "")
                       ) if bad else f"{len(leaf_paths(ctx))} leaf(es) carry the contract"


@register(18, "leaves", "every DECLARED folder has a staleness horizon",
          "The horizon is per-category, so a `null` in the schema means the PROFILE must set it. "
          "One horizon across categories nags a knowledge base about correct content, and a check "
          "that nags is a check people silence.", severity="warn",
          break_it=lambda repo: mutate_profile_yaml(
              repo, lambda p: p["folders"][0].pop("dials", None)))
def c18(ctx):
    # WIDENED AT REVISION 4: this used to iterate the categories that OWN LEAVES, so a declared
    # folder with no leaves and nothing resolvable was invisible - which is how `learning` sat in
    # this repo's own profile. A declaration is a promise to carry leaves; the promise is what makes
    # the horizon owed.
    unset = sorted({str(f.get("path")) for f in declared_folders(ctx)
                    if f.get("category") and horizon(ctx, f) is None})
    if unset:
        return False, ("declared, and no staleness horizon resolves - neither a dial on the folder "
                       "nor a value for its category: " + ", ".join(unset)
                       + "\nSet `dials.stale_days` on the folder. This is the one place the schema "
                         "refuses to guess, and a folder that resolves nothing cannot be checked "
                         "for staleness at all.")
    return True, f"{len(declared_folders(ctx))} declared folder(s), all with a horizon"


@register(19, "leaves", "no leaf is past its staleness horizon",
          "This is the reading that makes `last-verified` more than decoration. It does NOT say "
          "the leaf is wrong - it says nobody has looked, and the fix is to look or to move it.",
          severity="warn", schema_key="leaf-past-its-staleness-horizon",
          break_it=lambda repo: regen_map(repo, lambda p: mutate_leaf(
              repo, "docs/alpha.md", lambda fm: fm.update({"last-verified": "2020-01-01"}))))
def c19(ctx):
    today = dt.date.today()
    stale: list[str] = []
    seen = 0
    for leaf in leaf_paths(ctx):
        fm = frontmatter_of(leaf) or {}
        lv = str(fm.get("last-verified") or "")
        if not DATE.match(lv):
            continue                       # check 17 owns a missing or malformed date
        days = horizon(ctx, owning_folder(ctx, leaf))
        if days is None:
            continue                       # check 18 owns a missing horizon
        seen += 1
        age = (today - dt.date.fromisoformat(lv)).days
        if age > int(days):
            stale.append(f"{leaf.relative_to(ctx.repo).as_posix()}: {age} days old (horizon {days})")
    if stale:
        return False, "\n".join(sorted(stale)[:12]) + \
            "\nLook at the leaf or move it to `historical` - a date is not a verification."
    return True, f"{seen} dated leaf(es) inside their horizons"


@register(20, "leaves", "no leaf is over its size expectation",
          "Retrieval cost IS the size of the leaf you land in: a pointer gets you to the file, "
          "then something reads the whole file. A leaf that grows without being split makes the "
          "system slower while every other check stays green.",
          severity="warn", schema_key="leaf-over-its-size-expectation",
          break_it=lambda repo: regen_map(repo, _add_fat_leaf))
def c20(ctx):
    over: list[str] = []
    for leaf in leaf_paths(ctx):
        cap = dial(ctx, owning_folder(ctx, leaf), "leaf_max_bytes")
        if cap is None:
            continue
        size = leaf.stat().st_size
        if size > int(cap):
            over.append(f"{leaf.relative_to(ctx.repo).as_posix()}: {size} B (expectation {cap})")
    if over:
        return False, "\n".join(sorted(over)) + \
            "\nSplit it, or set a per-category `dials.leaf_max_bytes` because this category " \
            "genuinely reads whole - but say which, in writing."
    return True, f"{len(leaf_paths(ctx))} leaf(es) inside their expectation"


# ------------------------------------------------------------------------------------ group: the gate
@register(21, "gate", "the sweep entrypoint exists, and declared wiring exists",
          "Five of the counter-example's six checkers were referenced by nothing - written and "
          "never run. An unwired sweep is a reminder, and a reminder is the ceiling on the system. "
          "Declaring `null` is honest and reported; declaring a file that is gone is a failure.",
          None,
          break_it=lambda repo: mutate_profile_yaml(
              repo, lambda p: p["sweep"].update(entrypoint="scripts/no-such-sweep.py")))
def c21(ctx):
    sweep = ctx.profile.get("sweep") or {}
    entry = sweep.get("entrypoint")
    if not entry:
        return False, "sweep.entrypoint is unset - nothing runs the checks"
    if not (ctx.repo / str(entry)).is_file():
        return False, f"sweep.entrypoint names {entry}, which does not exist"
    for key in ("hook", "ci"):
        val = sweep.get(key)
        if val and not (ctx.repo / str(val)).is_file():
            return False, f"sweep.{key} names {val}, which does not exist"
    unwired = [k for k in ("hook", "ci") if not sweep.get(k)]
    if unwired:
        ctx.notes.append(
            "the sweep is UNGATED on " + " and ".join(unwired) + ": it runs when someone "
            "remembers.")
    return True, f"{entry}" + (" (ungated)" if unwired else "")


@register(22, "gate", "a client-engagement folder declares its boundary",
          "The boundary rule is the one part with no analogue when there is no client: a "
          "description of their code may move into their repo, an assessment of it never does.",
          None,
          break_it=lambda repo: (repo / "client").mkdir(exist_ok=True) or mutate_profile_yaml(
              repo, lambda p: p["folders"].append({"path": "client",
                                                   "category": "client-engagement",
                                                   # A DIAL, so this control moves exactly one label:
                                                   # from revision 4, check 18 holds every declared
                                                   # folder to a resolvable horizon and would fail too.
                                                   "dials": {"stale_days": 30}})))
def c22(ctx):
    engaged = [f for f in declared_folders(ctx) if f.get("category") == "client-engagement"]
    if not engaged:
        return True, "no client-engagement folder declared"
    if not ctx.profile.get("boundary"):
        return False, ("client-engagement folders are declared ("
                       + ", ".join(str(f.get("path")) for f in engaged)
                       + ") and the profile declares no boundary rule. The test: would I be content "
                         "for them to read this line in their own pull request, at a moment I did "
                         "not choose?")
    return True, f"{len(engaged)} engagement folder(s), boundary declared"


# ------------------------------------------------------------------------------ group: retrieval
def _break_revision_log(schema: dict) -> None:
    schema["revisions"][0]["revision"] = 99


def _break_retrieval_contract(schema: dict) -> None:
    schema["frame"]["retrieval"]["query_kinds"].pop("write", None)


@register(23, "retrieval", "the schema declares a revision log whose head matches its revision",
          "The schema obeys its own entry contract: a revision that is not explained is a revision "
          "nobody can audit, and a log disagreeing with the number above it is worse than no log.",
          None, break_it=lambda repo: mutate_schema_yaml(repo, _break_revision_log))
def c23(ctx):
    log = ctx.schema.get("revisions")
    if not isinstance(log, list) or not log:
        return False, ("no `revisions:` log - a frame change makes every conforming folder "
                       "non-conforming at once, so each one has to say what moved and why")
    thin = [str(r.get("revision")) for r in log
            if not str(r.get("change", "")).strip() or not DATE.match(str(r.get("date", "")))]
    if thin:
        return False, "these entries carry no date or no change text: " + ", ".join(thin)
    nums = [r.get("revision") for r in log]
    if len(set(nums)) != len(nums) or nums != sorted(nums, reverse=True):
        return False, f"the log is not newest-first and unique: {nums}"
    if nums[0] != ctx.schema.get("revision"):
        return False, (f"the log's newest entry is revision {nums[0]} and `revision` says "
                       f"{ctx.schema.get('revision')} - one of the two is stale")
    return True, f"{len(log)} revision(s), newest {nums[0]} on {log[0].get('date')}"


@register(24, "retrieval", "the retrieval contract is complete",
          "Retrieval is where the system either pays for itself or merely exists. The ladder is the "
          "checkable half: a rung that does not say what it REQUIRES cannot be built, and one that "
          "does not say when to STOP is how a reader walks past the answer.",
          None, break_it=lambda repo: mutate_schema_yaml(repo, _break_retrieval_contract))
def c24(ctx):
    r = ((ctx.schema.get("frame") or {}).get("retrieval")) or {}
    kinds = r.get("query_kinds") or {}
    missing = sorted({"fact", "state", "history", "write"} - set(kinds))
    if missing:
        return False, ("the question kinds a reader actually arrives with are missing: "
                       + ", ".join(missing))
    blank = [k for k, v in kinds.items()
             if not (v or {}).get("store") or not (v or {}).get("reached_by")]
    if blank:
        return False, "these kinds name no store, or no route to it: " + ", ".join(sorted(blank))
    ladder = r.get("ladder") or []
    if len(ladder) < 2:
        return False, "the ladder needs at least a preferred rung and a fallback"
    thin = [str(x.get("rung")) for x in ladder
            if not x.get("does") or not x.get("requires") or not x.get("stop_when")]
    if thin:
        return False, ("these rungs do not say what they do, what they REQUIRE, or when to STOP: "
                       + ", ".join(thin))
    if not ladder[-1].get("known_failure"):
        return False, ("the last rung is the fallback and has to name its known failure - it is the "
                       "reason every rung above it exists")
    modes = r.get("failure_modes") or []
    if not modes:
        return False, "no failure modes are named, so a reader learns them by being bitten"
    probe = r.get("acceptance_probe") or {}
    if not probe.get("question_count"):
        return False, "the acceptance probe declares no question count, so `pass` cannot be judged"
    return True, (f"{len(kinds)} kinds, {len(ladder)} rungs, {len(modes)} failure modes, "
                  f"probe of {probe['question_count']}")


@register(25, "retrieval", "the profile's probe is declared, and every question resolves",
          "The acceptance test for the whole harness, and it has to be the REPO's own facts: a probe "
          "written by the schema would measure the schema. A probe naming a leaf that moved measures "
          "nothing, and a short probe does not clear the bar it sets.",
          None, break_it=lambda repo: mutate_profile_yaml(repo, lambda p: p.pop("retrieval", None)))
def c25(ctx):
    probe = ((ctx.profile or {}).get("retrieval") or {}).get("probe") or []
    want = probe_wanted(ctx)
    if len(probe) < want:
        return False, (f"{len(probe)} question(s) declared and the schema asks for {want}. The probe "
                       "is the acceptance test for retrieval, so it is the one place where a short"
                       " answer is not good enough.")
    leaves = {p.relative_to(ctx.repo).as_posix() for p in leaf_paths(ctx)}
    bad: list[str] = []
    for q in probe:
        leaf = str(q.get("leaf") or "")
        if not q.get("question"):
            bad.append("a probe entry with no question")
        elif not leaf or not (ctx.repo / leaf).is_file():
            bad.append(f"{leaf or '(no leaf)'} does not exist")
        elif leaf not in leaves:
            bad.append(f"{leaf} is not one of the declared leaves, so nothing would be priced")
    return (not bad), ("\n".join(bad)) if bad else \
        f"{len(probe)} question(s), every one resolving to a declared leaf"


MANIFEST_LINE = re.compile(r"\b([0-9a-f]{64})\b\s+`?([^\s`]+)`?")


def exemption_regex(pattern: str):
    """gitignore-lite, enough for an exemption file: `**/` may match ZERO directories, as git allows.

    Negations are ignored on purpose: an exemption list only ever ADDS protection, so treating a `!`
    line as a pattern would invent a protection git would not honour - and a false positive here
    means telling someone a frozen artefact is unprotected. The rule that survived from the checks'
    own history: narrow until it cannot cry wolf.
    """
    p = str(pattern).strip()
    if not p or p.startswith("#") or p.startswith("!"):
        return None
    p = p.rstrip("/")
    out, i = [], 0
    while i < len(p):
        if p[i:i + 2] == "**":
            out.append("(?:.*/)?" if p[i + 2:i + 3] == "/" else ".*")
            i += 3 if p[i + 2:i + 3] == "/" else 2
            continue
        c = p[i]
        out.append("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def _break_exemption_coverage(repo: Path) -> None:
    """Narrow the exemption list so a frozen unit is no longer covered - the fault as it happened."""
    (repo / ".prettierignore").write_text("_wip/**/*.html\n", encoding="utf-8", newline="\n")


def _break_second_implementation(repo: Path) -> None:
    """A second copy of the rule, in a module nobody declared: the H42 fault, reproduced."""
    (repo / "scripts" / "dup.py").write_text(
        "import hashlib\n\n\ndef h(b):\n    return hashlib.sha256(b).hexdigest()\n",
        encoding="utf-8", newline="\n")


# ------------------------------------------------------------------------------ group: identity
@register(26, "identity", "the frozen set and the formatter's exemption list are the same set",
          "A byte hash over a format-eligible file is an alarm that fires on a reformat as readily as "
          "on a change. This checks the direction that costs something - frozen but reachable - and "
          "says so where the other direction is expected; enumerating everything a pattern exempts "
          "means walking the tree, and 'exempt but not frozen' is noise where this is not.",
          None, break_it=lambda repo: _break_exemption_coverage(repo))
def c26(ctx):
    ident = ((ctx.profile or {}).get("identity")) or {}
    frozen, forms = ident.get("frozen") or {}, ident.get("formatters") or {}
    if not frozen and not forms:
        return True, ("no identity.frozen / identity.formatters is declared, so there is nothing to "
                      "compare (fail open - a repo that has not declared itself is not judged)")
    if not frozen or not forms:
        return False, ("a HALF-DECLARED invariant is worse than none: it reads as checked. Declare "
                       "both `identity.frozen` (what is frozen) and `identity.formatters` (who may "
                       "rewrite, and where the exemption list lives), or neither")
    ex_file = forms.get("exemption_file")
    if not ex_file or not (ctx.repo / str(ex_file)).is_file():
        return False, f"identity.formatters.exemption_file names {ex_file!r}, which is not a file"
    pats = [r for r in (exemption_regex(l) for l in
                        (ctx.repo / str(ex_file)).read_text(encoding="utf-8").splitlines()) if r]
    units: list[str] = [str(u) for u in (frozen.get("units") or [])]
    stale: list[str] = []
    for g in frozen.get("manifests") or []:
        for man in sorted(ctx.repo.glob(str(g))):
            for line in man.read_text(encoding="utf-8", errors="replace").splitlines():
                m = MANIFEST_LINE.search(line)
                if not m:
                    continue
                named = m.group(2)
                for cand in (named, str(man.parent / named),
                             str(man.parent.parent / named)):
                    if (ctx.repo / cand).is_file():
                        units.append(cand.replace("\\", "/"))
                        break
                else:
                    stale.append(f"{man.name} names {named}, which is not on disk")
    if not units:
        ctx.notes.extend(stale[:5])
        return True, ("the declaration names no frozen unit that resolves, so there is nothing to "
                      "compare against the exemption list")
    unprotected = [u for u in sorted(set(units)) if not any(p.match(u) for p in pats)]
    if unprotected:
        return False, (f"{len(unprotected)} frozen unit(s) the exemption list does not cover:\n  "
                       + "\n  ".join(unprotected[:12])
                       + (f"\n  ... and {len(unprotected) - 12} more" if len(unprotected) > 12 else "")
                       + f"\n\nThe list is an INDEX. Derive it from the frozen set, or check the two "
                         f"against each other in the build; a remembered list lags the set it "
                         f"indexes, and it lags silently. Exemption file: {ex_file}")
    if stale:
        ctx.notes.extend(stale[:5])
    return True, (f"{len(set(units))} frozen unit(s), all covered by {len(pats)} pattern(s) in "
                  f"{ex_file}")


@register(27, "identity", "one identity implementation, and every raw exception carries its reason",
          "A rule kept in two places binds only the ends that know about it: measured, a second copy "
          "plus a third reader that did not know it produced 19 phantom moves over a set nothing had "
          "touched - and the damage was not the noise but a bound widened until it could only be "
          "right by accident.", None,
          break_it=lambda repo: _break_second_implementation(repo))
def c27(ctx):
    ident = ((ctx.profile or {}).get("identity")) or {}
    if not ident:
        return True, "no identity block is declared, so there is nothing to check (fail open)"
    impl, pattern, scan = ident.get("implementation"), ident.get("pattern"), ident.get("scan") or []
    if not impl or not pattern or not scan:
        return False, ("identity needs `implementation`, `scan` and `pattern` together. Without the "
                       "scan the one-implementation rule cannot be CHECKED, and an unchecked rule "
                       "binds only the ends that already know it")
    if not (ctx.repo / str(impl)).is_file():
        return False, f"identity.implementation names {impl}, which does not exist"
    try:
        rx = re.compile(str(pattern))
    except re.error as exc:
        return False, f"identity.pattern is not a regular expression: {exc}"
    impl_text = (ctx.repo / str(impl)).read_text(encoding="utf-8", errors="replace")
    if not rx.search(impl_text):
        return False, (f"{impl} does not match identity.pattern, so the declared implementation is "
                       f"not the thing computing an identity")
    exceptions = ident.get("exceptions") or []
    reasons = {str(e.get("path")): str(e.get("why") or "") for e in exceptions}
    bad: list[str] = []
    for e in exceptions:
        p = str(e.get("path") or "")
        if not p or not (ctx.repo / p).is_file():
            bad.append(f"{p or '(no path)'} does not exist")
        elif not str(e.get("why") or "").strip():
            bad.append(f"{p}: listed as a raw exception with no reason - a raw hash is a DECISION, "
                       f"not a habit")
    offenders: list[str] = []
    for g in scan:
        for f in sorted(ctx.repo.glob(str(g))):
            if not f.is_file():
                continue
            rel = f.relative_to(ctx.repo).as_posix()
            if rel == str(impl).replace("\\", "/"):
                continue
            if not rx.search(f.read_text(encoding="utf-8", errors="replace")):
                continue
            if rel in reasons:
                continue
            offenders.append(rel)
    if bad:
        return False, "\n".join(bad)
    if offenders:
        return False, ("these compute an identity without being the declared implementation:\n  "
                       + "\n  ".join(offenders[:10])
                       + "\nEither they import it, or they belong in identity.exceptions WITH the "
                         "reason they are raw.")
    unused = sorted(p for p in reasons
                    if (ctx.repo / p).is_file()
                    and not rx.search((ctx.repo / p).read_text(encoding="utf-8", errors="replace")))
    if unused:
        ctx.notes.append("identity.exceptions lists " + ", ".join(unused)
                         + " - it no longer matches the pattern, so it is a licence nobody is using")
    return True, (f"1 implementation ({impl}), {len(reasons)} declared exception(s), "
                  f"{len(scan)} scan glob(s)")


# ------------------------------------------------------------------------------------------ the run
def leaf_rows(ctx: Ctx) -> list[tuple[str, dict]]:
    rows, exempt = [], baseline(ctx)
    for leaf in leaf_paths(ctx):
        rel = leaf.relative_to(ctx.repo).as_posix()
        fm = frontmatter_of(leaf)
        if fm and not (rel in exempt and lacks_metadata(leaf)):
            rows.append((rel, fm))
    return sorted(rows)


def fingerprint(rows: list[tuple[str, dict]]) -> str:
    """The map's fingerprint: each leaf's PATH AND ITS FOUR FIELDS, and never its body.

    Excluding the body is the whole reason a body-only edit leaves the map-freshness check quiet,
    and the reason a field like file size must never be added to the map: it changes on every edit,
    so the check would warn forever and then be ignored.
    """
    lines = [f"{rel}\t{fm.get('status')}\t{fm.get('last-verified')}\t{fm.get('audience')}"
             f"\t{fm.get('purpose')}" for rel, fm in rows]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def map_text(ctx: Ctx) -> str:
    rows = leaf_rows(ctx)
    rel = ((ctx.profile or {}).get("ground_truth") or {}).get("map") or "docs/README.md"
    out = [f"# Docs map - {rel}", "",
           "> **Generated.** Every row is a leaf's frontmatter, and the fingerprint below is over",
           "> each leaf's path and its four fields, never its body. Do not edit this file;",
           "> regenerate it: `docsys --write-map`", "",
           f"<!-- sources: {fingerprint(rows)} -->", "",
           "| Leaf | Status | Verified | Audience | Purpose |",
           "| --- | --- | --- | --- | --- |"]
    for path, fm in rows:
        purpose = str(fm.get("purpose") or "").replace("|", "\\|").strip()
        out.append(f"| `{path}` | {fm.get('status')} | {fm.get('last-verified')} | "
                   f"{fm.get('audience')} | {purpose} |")
    out.append("")
    return "\n".join(out)


STOPWORDS = frozenset("""the a an and or of to in on for how what which why when where do does did
is are was were be been it its this that these those my me my your our their there here with from by
as at into about over under each every all any some""".split())


def probe_wanted(ctx: Ctx) -> int:
    probe = ((ctx.schema.get("frame") or {}).get("retrieval") or {}).get("acceptance_probe") or {}
    return int(probe.get("question_count") or 1)


def probe_terms(question: str) -> list[str]:
    """The words a grep would have used: no stemming, no synonyms, no scoring - that is the point."""
    return [w for w in re.findall(r"[a-z0-9][a-z0-9._-]{2,}", question.lower())
            if w not in STOPWORDS]


def probe_report(ctx: Ctx) -> int:
    """Price both paths. A MEASUREMENT, not an index: it writes nothing and builds nothing.

    With a pointer a reader opens the declared leaf and stops. Without one they grep and open every
    leaf whose text matches ANY of the question's terms. The naive side is deliberately GENEROUS
    rather than clever, which is what makes the ratio a FLOOR - a real agent also opens the files it
    misjudged, and then the target repo's own docs.
    """
    probe = ((ctx.profile or {}).get("retrieval") or {}).get("probe") or []
    if not probe:
        print("docsys --probe: no `retrieval.probe` is declared.")
        print("  The probe is the repo's OWN facts, and the schema cannot supply them - a probe")
        print("  written by the schema would measure the schema. Declare at least "
              f"{probe_wanted(ctx)} question/leaf pairs in {PROFILE_NAME}.")
        return 2
    leaves = leaf_paths(ctx)
    if not leaves:
        print("docsys --probe: no leaves are declared, so there is nothing to price.")
        return 2
    texts = {p: p.read_text(encoding="utf-8", errors="replace").lower() for p in leaves}
    print(f"docsys --probe: {len(probe)} question(s), {len(leaves)} declared leaf(es)")
    print("=" * 78)
    h_reads = h_bytes = n_reads = n_bytes = 0
    rows: list[tuple[str, int, Path]] = []
    silent: list[str] = []
    for q in probe:
        question = str(q.get("question") or "")
        declared = ctx.repo / str(q.get("leaf") or "")
        terms = probe_terms(question)
        naive = [p for p, t in texts.items() if any(term in t for term in terms)]
        if not naive:
            silent.append(question)
        if declared.is_file():
            h_reads += 1
            h_bytes += declared.stat().st_size
        n_reads += len(naive)
        n_bytes += sum(p.stat().st_size for p in naive)
        rows.append((question, len(naive), declared))
    width = max(len(r[0]) for r in rows)
    for question, count, declared in rows:
        rel = str(declared.relative_to(ctx.repo).as_posix()) if declared.is_file() else "MISSING"
        print(f"  {question:<{width}}  grep {count:>2} read(s)   pointer 1  {rel}")
    print("\n" + "=" * 78)
    print(f"  pointer path   {h_reads} read(s), {h_bytes:,} B   (the declared leaf per question)")
    print(f"  grep path      {n_reads} read(s), {n_bytes:,} B   (every leaf matching any term)")
    if h_bytes and n_bytes:
        print(f"  A FLOOR OF {n_reads / max(h_reads, 1):.1f}x fewer reads and "
              f"{n_bytes / max(h_bytes, 1):.1f}x fewer bytes.")
    ptr = ((ctx.profile or {}).get("pointers") or {}).get("question_table") or []
    if ptr:
        ptr_bytes = sum((ctx.repo / f).stat().st_size for f in ptr if (ctx.repo / f).is_file())
        print(f"  the pointer itself: {len(ptr)} file(s), {ptr_bytes:,} B - loaded by `applyTo` "
              f"whatever the question is, so it is not charged per question")
    gt = (ctx.profile or {}).get("ground_truth") or {}
    if gt.get("map") and (ctx.repo / str(gt["map"])).is_file():
        m = ctx.repo / str(gt["map"])
        print(f"  rung 1: the map answers a STATE question about all {len(leaves)} leaves in "
              f"{m.stat().st_size:,} B, with no body read at all")
    else:
        print("  rung 1: NOT MEASURABLE HERE - no generated map is declared, so a STATE question")
        print("          opens a body to answer what `status` and `last-verified` already say")
    for q in silent:
        print(f"  NOTE  the terms of {q!r} match no leaf, so that question prices nothing - widen its"
              f" wording rather than counting the zero")
    return 0


def evaluate(ctx: Ctx) -> list[Result]:
    """Every check, in label order. The ONLY place severities are decided."""
    # A SCHEMA THAT IS NOT THERE ENDS THE RUN. Without this, a wrong --schema makes every check
    # fail for its own apparent reason - fifteen failures on a temp repo that was fine - and a
    # gate that reports the wrong cause teaches a reader to ignore it. One failure, named.
    if ctx.schema_error:
        return [Result(1, "the schema parses, with a revision and a lock date", "fail", False,
                       ctx.schema_error
                       + "\nNothing can be checked against a schema that is not there, so nothing"
                         " else is reported. The schema TRAVELS WITH THIS SCRIPT - point --schema"
                         " at one, or reinstall the package.")]
    results: list[Result] = []
    policy = (((ctx.schema.get("frame") or {}).get("enforcement") or {}).get("policy") or {})
    # The flags are data, so the script READS them instead of restating them. `skip` is what the
    # schema writes; a schema that says `fail` gets a gate that fails.
    absent = str(policy.get("no_profile", "skip"))
    for chk in sorted(CHECKS, key=lambda c: c.n):
        severity, problem = resolve_severity(ctx, chk)
        if problem:
            results.append(Result(6, "the schema names a severity for every keyed check", "fail",
                                  False, problem))
            continue
        if not ctx.profile and chk.group != "frame":
            if absent == "skip":
                ctx.skipped.append(f"[{chk.n}] {chk.title}")
                continue
            results.append(Result(chk.n, chk.title, "fail", False,
                                  f"no {PROFILE_NAME} in this repo, and the schema's policy says "
                                  f"`{absent}` for that case - so every declaration check fails "
                                  "for the same reason"))
            continue
        try:
            ok, detail = chk.fn(ctx)
        except Exception as exc:                     # a check that cannot run is not a passing check
            ok, detail = False, f"the check raised {type(exc).__name__}: {exc}"
        results.append(Result(chk.n, chk.title, severity, ok, detail))
    return results


def build_context(repo: Path, schema_path: Path) -> Ctx:
    schema, err = load_yaml(schema_path)
    profile_path = repo / PROFILE_NAME
    profile, perr = load_yaml(profile_path)
    ctx = Ctx(repo=repo, schema_root=schema_path.resolve().parent, schema_path=schema_path,
              schema=schema or {}, schema_error=err, profile=profile, profile_path=profile_path)
    if profile is None and perr and profile_path.exists():
        ctx.notes.append(perr)
    return ctx


def report(ctx: Ctx, results: list[Result], verbose: bool = False) -> int:
    print(f"docsys: revision {ctx.schema.get('revision', '?')} of the shape, "
          f"against {ctx.repo}")
    print("=" * 78)
    group = None
    for r in results:
        chk = next(c for c in CHECKS if c.n == r.n)
        if r.ok and not verbose:
            continue
        if chk.group != group:
            group = chk.group
            print(f"\n  {group} - {GROUP_WHY.get(group, '')}")
        mark = "OK  " if r.ok else ("WARN" if r.severity == "warn" else "FAIL")
        print(f"  [{r.n}] {mark}  {r.title}")
        if r.detail:
            for line in r.detail.splitlines():
                print(f"            {line}")
        elif not r.ok:
            print(f"            why this exists: {chk.why}")

    if ctx.profile is None:
        print(f"\n  {len(ctx.skipped)} declaration/leaf/gate check(s) not run - there is no "
              f"{PROFILE_NAME} in this repo.")
        print("  FAIL OPEN ON ABSENCE: a folder that never declared itself is not judged. To be")
        print("  judged, write the profile the schema describes in settings.profile_shape.")
    fails = [r for r in results if not r.ok and r.severity == "fail"]
    warns = [r for r in results if not r.ok and r.severity == "warn"]
    print("\n" + "=" * 78)
    for n in ctx.notes:
        print(f"  NOTE  {n}")
    if ctx.notes:
        print("")
    if fails:
        print(f"FAIL - {len(fails)} of {len(results)} check(s) failed"
              + (f", {len(warns)} warned" if warns else "") + ":")
        for r in fails:
            print(f"  [{r.n}] {r.title}")
        return 1
    tail = f", {len(warns)} warning(s)" if warns else ", 0 failures"
    print(f"PASS - {len(results)} docsys checks{tail}. "
          + ("The declaration matches the disk." if ctx.profile else "The frame is intact."))
    return 0


# ------------------------------------------------------------------------------------ self-test
def mutate_schema_yaml(repo: Path, fn) -> None:
    p = repo / "_shared" / "docsys.schema.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    fn(data)
    p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8",
                 newline="\n")


def mutate_profile_yaml(repo: Path, fn) -> None:
    p = repo / PROFILE_NAME
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    fn(data)
    p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8",
                 newline="\n")


def mutate_leaf(repo: Path, rel: str, fn) -> None:
    p = repo / rel
    text = p.read_text(encoding="utf-8")
    m = FRONTMATTER.match(text)
    fm = yaml.safe_load(m.group(1))
    fn(fm)
    p.write_text("---\n" + yaml.safe_dump(fm, sort_keys=False, allow_unicode=True) + "---\n"
                 + text[m.end():], encoding="utf-8", newline="\n")


# The controls that need more than one edit, or that must not return a truthy value by accident:
# `write_text` returns the byte count, so `write_text(...) or mutate(...)` would silently skip.
def _strip_frontmatter(repo: Path) -> None:
    (repo / "docs" / "alpha.md").write_text("# Alpha\n\nno frontmatter at all\n", encoding="utf-8")


def _add_fat_leaf(repo: Path) -> None:
    (repo / "docs" / "fat.md").write_text(
        "---\npurpose: \"a fat leaf\"\nstatus: current\nlast-verified: "
        + dt.date.today().isoformat() + "\naudience: agent\n---\n\n" + "x" * 33000,
        encoding="utf-8")


def _question_rows(text: str) -> list[str]:
    """The body rows of the first table whose header names a QUESTION column.

    A question table answers something; a list of paths is a list of paths. The HEADER is what tells
    them apart, which is why the header is what this reads."""
    lines = text.splitlines()
    for i, l in enumerate(lines):
        if l.strip().startswith("|") and re.search(r"\bquestion", l, re.I):
            rows = []
            for j in range(i + 2, len(lines)):
                if not lines[j].strip().startswith("|"):
                    break
                rows.append(lines[j])
            return rows
    return []


def _break_pointer(repo: Path) -> None:
    """A pointer that names leaves as a LIST OF PATHS: the file is there and the leaves are named,
    and no QUESTION is mapped to anything. That is the anti-pattern the frame names, and it is the
    shape the pointer in the repo that drove revision 4 actually had."""
    (repo / "notes.md").write_text("# notes\n\nnothing here names a leaf\n", encoding="utf-8")
    (repo / "notes.md").write_text(
        "# Notes\n\n| Doc | Purpose |\n| --- | --- |\n| `docs/alpha.md` | the one leaf |\n",
        encoding="utf-8", newline="\n")
    mutate_profile_yaml(repo, lambda p: p["pointers"].update(question_table=["notes.md"]))


def _break_fingerprint_value(repo: Path) -> None:
    """The marker stays, the VALUE goes wrong.

    Destroying the marker instead would make the map stop identifying itself, so it would be read as
    a leaf and trip the frontmatter check as well - the control would prove nothing about the check
    it targets. Corrupting the value breaks exactly the thing check 13 guards.
    """
    p = repo / "docs" / "README.md"
    p.write_text(re.sub(r"<!-- sources: [0-9a-f]{16} -->", "<!-- sources: 0000000000000000 -->",
                        p.read_text(encoding="utf-8")), encoding="utf-8")


def regen_map(repo: Path, mutate) -> None:
    """A frontmatter edit invalidates the map, so a control that touches fields must regenerate it.

    That is not a convenience: it IS the workflow this system asks for - edit the leaf, regenerate
    the map, then read the checks. Without it the control would trip the freshness check as well and
    prove nothing about the check it targets.
    """
    mutate(repo)
    ctx = build_context(repo, repo / "_shared" / "docsys.schema.yaml")
    (repo / str(ctx.profile["ground_truth"]["map"])).write_text(map_text(ctx), encoding="utf-8",
                                                                newline="\n")


def build_fixture(repo: Path) -> None:
    """A minimal CONFORMING docs system. The self-test's baseline is green, which is the point: a
    control that starts red proves nothing about the check it is meant to exercise."""
    (repo / "docs").mkdir(parents=True, exist_ok=True)
    (repo / ".github" / "instructions").mkdir(parents=True, exist_ok=True)
    (repo / "scripts").mkdir(parents=True, exist_ok=True)
    # Only the schema and the guide it points at: the fixture is about SHAPE, and copying the whole
    # shared layer once per control would make the controls slower than the thing they control.
    (repo / "_shared").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SCHEMA_DEFAULT, repo / "_shared" / SCHEMA_DEFAULT.name)
    guide_rel = str(yaml.safe_load(SCHEMA_DEFAULT.read_text(encoding="utf-8"))["guide"])
    shutil.copy2(SCHEMA_DEFAULT.parent / guide_rel, repo / "_shared" / guide_rel)
    today = dt.date.today().isoformat()
    (repo / "docs" / "alpha.md").write_text(
        f"---\npurpose: \"the one leaf\"\nstatus: current\nlast-verified: {today}\n"
        f"audience: agent\n---\n\n# Alpha\n", encoding="utf-8", newline="\n")
    (repo / ".github" / "instructions" / "rule.instructions.md").write_text(
        "---\ndescription: \"the rule\"\napplyTo: \"**\"\n---\n\n# Rule\n\n"
        "| Question | Read |\n| --- | --- |\n| what is documented here? | `docs/alpha.md` |\n\n"
        "Durable facts go to `docs/alpha.md`; decisions go to the changelog.\n",
        encoding="utf-8", newline="\n")
    (repo / "scripts" / "sweep.py").write_text("# the sweep\n", encoding="utf-8", newline="\n")
    # The identity side: a frozen unit, the manifest that names it, the exemption file that covers it,
    # one declared implementation and one declared raw exception. Without these two, checks 26 and 27
    # would have no subject and the baseline would prove nothing about them.
    (repo / "_wip" / "frozen").mkdir(parents=True, exist_ok=True)
    (repo / "_wip" / "thing.md").write_text("# a frozen unit\n", encoding="utf-8", newline="\n")
    digest = hashlib.sha256((repo / "_wip" / "thing.md").read_bytes()).hexdigest()
    (repo / "_wip" / "frozen" / "thing-r1.manifest.txt").write_text(
        f"sha256\n{digest}  _wip/thing.md\n", encoding="utf-8", newline="\n")
    (repo / ".prettierignore").write_text("_wip/**\n", encoding="utf-8", newline="\n")
    (repo / "scripts" / "identity_impl.py").write_text(
        "import hashlib\n\n\ndef h(b):\n    return hashlib.sha256(b.replace(b\"\\r\\n\", b\"\\n\"))\n",
        encoding="utf-8", newline="\n")
    (repo / "scripts" / "raw_by_design.py").write_text(
        "import hashlib\n\n\ndef h(b):\n    return hashlib.sha256(b)  # raw on purpose\n",
        encoding="utf-8", newline="\n")
    # THE REVISION IS READ, NOT RESTATED. A fixture that hard-codes `schema_revision: 1` breaks the
    # day the schema moves - which is the very defect this whole system is about, committed inside
    # its own test. Same for the probe: the schema supplies the count, the fixture the questions.
    rev = str(yaml.safe_load(SCHEMA_DEFAULT.read_text(encoding="utf-8"))["revision"])
    questions = ["what is documented here?", "where does a durable fact go?",
                 "which leaf holds the design?", "what is the deployment target?",
                 "how are the tests run?"]
    probe_lines = "".join(f"    - question: {q!r}\n      leaf: docs/alpha.md\n" for q in questions)
    (repo / PROFILE_NAME).write_text(
        f"schema_revision: {rev}\n"
        "folders:\n"
        "  - path: docs\n"
        "    category: research-knowledge-base\n"
        "    dials: {stale_days: 30}\n"
        "  - path: .github\n"
        "    category: coding\n"
        "ground_truth:\n"
        "  map: docs/README.md\n"
        "  generator: builtin\n"
        "  leaf_globs: [\"docs/**/*.md\"]\n"
        "rules:\n"
        "  always_on: [.github/instructions/rule.instructions.md]\n"
        "  cap_bytes: 4000\n"
        "pointers:\n"
        "  question_table: [.github/instructions/rule.instructions.md]\n"
        "  write_path: [.github/instructions/rule.instructions.md]\n"
        "sweep:\n"
        "  entrypoint: scripts/sweep.py\n"
        "  hook: null\n"
        "  ci: null\n"
        "retrieval:\n"
        "  probe:\n"
        + probe_lines
        + "identity:\n"
        "  implementation: scripts/identity_impl.py\n"
        "  scan: [\"scripts/**/*.py\"]\n"
        "  pattern: \"hashlib\\\\.sha256\"\n"
        "  exceptions:\n"
        "    - path: scripts/raw_by_design.py\n"
        "      why: \"the instrument is hashed raw on purpose, and the reason is written here\"\n"
        "  frozen:\n"
        "    manifests: [\"_wip/frozen/*.manifest.txt\"]\n"
        "  formatters:\n"
        "    tools: [{name: \"dummy\", version: null}]\n"
        "    exemption_file: .prettierignore\n",
        encoding="utf-8", newline="\n")
    ctx = build_context(repo, repo / "_shared" / "docsys.schema.yaml")
    (repo / "docs" / "README.md").write_text(map_text(ctx), encoding="utf-8", newline="\n")


def self_test() -> int:
    print("docsys --self-test: one negative control per check")
    print("=" * 78)
    print("A check that has never failed has not been shown to check anything. Each control below")
    print("breaks exactly the thing its check guards, in a throwaway repo, and asserts that THIS")
    print("label is the only one that moves.\n")
    failures = 0
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        build_fixture(base)
        ctx = build_context(base, base / "_shared" / "docsys.schema.yaml")
        results = evaluate(ctx)
        broken = [r for r in results if not r.ok]
        if broken:
            print("BASELINE IS NOT GREEN, so no control below can prove anything:")
            for r in broken:
                print(f"  [{r.n}] {r.title}\n       {r.detail}")
            return 1
        print(f"baseline: {len(results)} checks, 0 failures, 0 warnings\n")

    for chk in sorted(CHECKS, key=lambda c: c.n):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            build_fixture(repo)
            chk.break_it(repo)
            ctx = build_context(repo, repo / "_shared" / "docsys.schema.yaml")
            results = evaluate(ctx)
            moved = [r for r in results if not r.ok and r.n == chk.n]
            other = sorted({r.n for r in results if not r.ok and r.n != chk.n})
            ok = bool(moved) and not other
            print(f"  [{chk.n:>2}] NEGATIVE CONTROL  {'OK  ' if ok else 'FAIL'}  {chk.title}")
            if not ok:
                failures += 1
                if not moved:
                    print("            the control did NOT make this check fail - it proves nothing")
                if other:
                    print(f"            the control also moved {other} - the checks overlap, or the")
                    print("            control breaks more than the thing it guards")
    print("\n" + "=" * 78)
    if failures:
        print(f"FAIL - {failures} check(s) have no working negative control.")
        return 1
    print(f"PASS - {len(CHECKS)} checks, every one proven to fail when its subject is broken.")
    return 0


# ------------------------------------------------------------------------------------------ entry
# `check`, `map` and the rest are the same as the flags; `init` and `mcp` have their own modules.
ALIASES = {"check": [], "map": ["--write-map"], "probe": ["--probe"], "self-test": ["--self-test"],
           "list": ["--list"]}


def main() -> int:
    argv = sys.argv[1:]
    command = argv[0] if argv else ""
    if command == "--version":
        print(f"docsys {__version__}")
        return 0
    if command == "check-update":
        from . import update
        return update.main(argv[1:])
    code = _run(argv, command)
    # stderr, so the report on stdout stays as it is. `mcp` puts the notice in its results instead.
    if command not in ("mcp", "self-test", "--self-test"):
        from . import update
        note = update.notice()
        if note:
            sys.stdout.flush()  # so the notice lands after the report when both are piped together
            print(f"\n{note}", file=sys.stderr)
    return code


def _run(argv: list[str], command: str) -> int:
    if command == "init":
        from . import init
        return init.main(argv[1:])
    if command == "mcp":
        from . import mcp
        return mcp.main(argv[1:])
    if command in ALIASES:
        argv = ALIASES[command] + argv[1:]
    ap = argparse.ArgumentParser(prog="docsys", epilog="commands: init, mcp, check, map, probe, self-test, list, check-update; --version",
                                 description="Check a docs system's shape against the schema.")
    ap.add_argument("--repo", default=".", help="the repo to check (default: the current directory)")
    ap.add_argument("--schema", default=str(SCHEMA_DEFAULT), help="the schema to check against")
    ap.add_argument("--write-map", action="store_true", help="regenerate the declared map")
    ap.add_argument("--probe", action="store_true",
                    help="price retrieval along both paths (a measurement, not an index)")
    ap.add_argument("--self-test", action="store_true", help="the negative control for every check")
    ap.add_argument("--list", action="store_true", help="what this enforces, and why")
    ap.add_argument("-v", "--verbose", action="store_true", help="also show the checks that pass")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()

    repo = Path(args.repo).resolve()
    schema_path = Path(args.schema)
    if not schema_path.is_absolute():
        schema_path = schema_path.resolve()

    if args.list:
        ctx = build_context(repo, schema_path)
        print(f"{len(CHECKS)} checks, from the schema's frame and settings. Severities are RESOLVED")
        print("from the schema, so a revision can move one between fail and warn without an edit "
              "here.\n")
        for chk in sorted(CHECKS, key=lambda c: c.n):
            sev = resolve_severity(ctx, chk)[0]
            key = f"  <- schema: {chk.schema_key}" if chk.schema_key else ""
            print(f"  [{chk.n:>2}] {sev:<4} {chk.group:<11} {chk.title}{key}")
            print(f"       {chk.why}")
        return 0

    if not repo.is_dir():
        print(f"docsys: {repo} is not a directory")
        return 2

    ctx = build_context(repo, schema_path)

    if args.probe:
        return probe_report(ctx)

    if args.write_map:
        gt = (ctx.profile or {}).get("ground_truth") or {}
        if not gt.get("map"):
            print("docsys: no ground_truth.map is declared, so there is nowhere to write")
            return 2
        target = repo / str(gt["map"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(map_text(ctx), encoding="utf-8", newline="\n")
        rows = leaf_rows(ctx)
        print(f"wrote {target.relative_to(repo).as_posix()} - "
              f"{len(rows)} leaves, fingerprint {fingerprint(rows)}")
        # AN EMPTY MAP IS NOT A GREEN LIGHT. If the globs matched files and none of them carries
        # frontmatter, the map describes nothing - and checks 12 and 13 would both pass over it,
        # which is the shape of defect this whole system exists to make impossible.
        matched = leaf_glob_matches(ctx)
        matched = [p for p in matched if not (p.relative_to(ctx.repo).as_posix() in baseline(ctx)
                                              and lacks_metadata(p))]
        if len(matched) > len(rows):
            print(f"WARNING  {len(matched)} file(s) match the leaf globs and only {len(rows)} carry "
                  f"frontmatter, so this map describes {len(rows)} of them. The gate's leaf check "
                  f"names the rest - the fields come first, the map is one command after them.")
        return 0

    # The schema forbids restating a value in two places, and the guide is the other place a dial
    # value could come back. A NOTE and not a check: the guide may quote a number as EVIDENCE, and
    # a check that cannot tell evidence from a restatement would cry wolf - which the schema's own
    # rule 2 forbids. Only values of four digits or more are looked for, because `42` and `4` occur
    # in ordinary prose and a note that fires on those teaches a reader to skip notes.
    guide_rel = ctx.schema.get("guide")
    guide = ctx.schema_root / str(guide_rel) if guide_rel else None
    if guide and guide.is_file() and ctx.profile is not None:
        text = guide.read_text(encoding="utf-8", errors="replace")
        echoed = sorted({str(d["default"]) for d in (ctx.schema.get("settings") or {}).get("dials") or []
                         if isinstance(d.get("default"), int) and len(str(d["default"])) >= 4
                         and (str(d["default"]) in text or f"{d['default']:,}" in text)})
        if echoed:
            ctx.notes.append(f"the guide also states {', '.join(echoed)} - one fact, one home: if "
                             f"that is a restatement rather than evidence, it will rot")
    return report(ctx, evaluate(ctx), args.verbose)


if __name__ == "__main__":
    sys.exit(main())
