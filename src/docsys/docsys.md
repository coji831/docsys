# Docs System

> **How a project's agent-facing documentation is shaped and guarded.** Use it to scaffold a new
> folder, or to audit and improve an existing one.

**On a new folder:** classify it first (section 1a), then sections 1-10 and the scaffold in section 10.
**On an existing one:** the checklist in section 9.
**The parameters are NOT in this file.** They live in `docsys.schema.yaml`, which is the authority
and is what the validator reads. This document explains the harness; that file fixes it.

---

## 0. The harness

**This document describes a harness, not a system, and the distinction is the whole point.** A
harness is a frame you drop content into: it knows nothing about what the content _says_, and it makes
whatever it holds addressable, trustable and growable at a bounded cost. **A coding repo, a client
engagement and a research knowledge base share nothing in their contents and everything in these five
parts.**

| Part                | What it fixes                                                                    | Why it is content-agnostic                         |
| ------------------- | -------------------------------------------------------------------------------- | -------------------------------------------------- |
| **Slots**           | where each job lives - rules, working state, ground truth, history               | it names _jobs_, not subjects                      |
| **Contract**        | what every unit must declare about itself                                        | four fields, any subject                           |
| **Addressing**      | every unit has a stable path, and one generated index lists them all             | it indexes _addresses_, not meanings               |
| **Routing**         | how a fact is found, and where a new one goes                                    | it routes by _job_, not by topic                   |
| **Instrumentation** | numbered checks, each with a negative control, plus budgets that ratchet one way | it measures _shape, size and freshness_, not prose |

**Why that makes any content efficient: it bounds three costs, and only three.**

| Cost         | Without the harness                                                         | With it                                                                                                   |
| ------------ | --------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| **Finding**  | grep and hope - measured at **18 candidate reads for five facts**           | the loaded rule names the unit - **5 reads**                                                              |
| **Trusting** | read it and judge                                                           | `status` plus `last-verified` plus a citation say whether it is alive and checkable, _without reading it_ |
| **Adding**   | "where does this go?" - so it is not written, or written in the wrong layer | one routing table, loaded **at the moment the fact is learned**                                           |

**A category is then a parameter set, not a different system** (section 1a). It supplies five things
and nothing else - the test, the citation vocabulary, the staleness constant, which slots exist, and
**what an identity is over** - and the harness runs identically for all of them. **That is what makes
this applicable to most cases: you change five parameters, not the machinery.**

**The shape is locked, and the lock is a file.** `docsys.schema.yaml` holds the frame: the five
parts, the four layer jobs, the three categories, the four leaf fields with their closed vocabularies,
the map's fingerprint rule, the identity rule, the retrieval contract, the checks' meta-rules and the
enforcement policy. **The frame is frozen; the settings are not.** A change to the shape makes every
conforming folder non-conforming at once, so it is a new revision with a log entry, not an edit.

Every key in the frame is **enforced** (a numbered check reads it), **rationale** (named in
`rationale_blocks`), or **absent** (it is explanation, and belongs to this document).

---

## 1. The four layers, and the test that separates them

| Layer      | Job                                         | Lifetime        | Reached by                                    |
| ---------- | ------------------------------------------- | --------------- | --------------------------------------------- |
| `.github/` | hard rules - what to do and not do          | permanent       | **scope** (`applyTo`, or a skill on the task) |
| `context/` | working state across sessions               | short, unstable | always or as needed                           |
| `docs/`    | ground truth about the code or the business | long, stable    | **link**, from a rule or the map              |
| `records/` | work items, evidence, hours, changes        | append-only     | as needed                                     |

**The test, and it is the whole design:**

> **If this value is wrong, does someone ship something wrong?**
> If **yes** it is `docs/` - it carries a citation and a `last-verified:` date.
> If it merely becomes **useless**, it is `context/`.

That single question resolves almost every "where does this go" argument, and it is the reason the
two layers can both hold prose without competing. The corollary is checkable too: a `docs/` leaf
carries a citation or says `not verified`; a `context/` leaf carries neither a citation nor a
quoted contract term.

**Never copy content between layers - point at it.** Every two-copy fact rots. Measured on the
reference implementation: three references broke in one move, and a `docs/` fact restated in
`context/` went stale within a day.

### 1a. The categories - and why this is not one system

**The harness is invariant; a category is a parameter set for it.** The slots below are jobs, and
every category has the same four jobs - what changes is which folder carries them, what the test is,
what a citation looks like, how long a unit may go un-re-read, and **what an identity is over**.
**Five parameters, and the machinery does not move.**

**Agnostic to subject, opinionated about purpose.** Nothing here cares what a folder is _about_ -
the frame names no topic, and it works for a repo of code, contracts, recipes or field notes. What it
cannot avoid caring about is **who consumes the folder and what "wrong" means there**, because that
is the only thing that decides the horizon, the citation and the write rules. A reader who takes
these rows for a subject taxonomy has misread the table; a reader who takes them for style advice has
misread the harness.

**The four jobs above are universal. The folders that carry them are not, and neither is what
"ground truth" means.** A docs system for code, for a client engagement, and for a research
knowledge base are three different systems that happen to share four jobs. **And the category is a
property of the _folder_, not of the repo** - one repo routinely mixes them, which is why "what is
this folder for?" is the first question and not an assumption.

| Category                                            | Example folders                        | Consumed by                                         | Ground truth is                                  | The test to apply                                                         | Citation form                                            | Staleness horizon                                                   |
| --------------------------------------------------- | -------------------------------------- | --------------------------------------------------- | ------------------------------------------------ | ------------------------------------------------------------------------- | -------------------------------------------------------- | ------------------------------------------------------------------- |
| **Coding** (mostly AI-read)                         | a cloned repo; a product's `docs/`     | an agent editing that code                          | the code, distilled                              | _would someone ship something wrong?_                                     | `path:line` **+ the commit it was read at**              | **short** - the code moves, so the _pin_ matters more than the date |
| **Client engagement**                               | `docs/engagement/`, `docs/client/`     | us, and agents acting for us - **never the client** | the contract, the mails, the client's own briefs | _would we lose money, break the NDA, or promise what we cannot deliver?_  | sender **+ date**, or a clause reference                 | long, but **triggers** matter more than age                         |
| **Research / knowledge base**                       | a master repo's `_shared/`, `context/` | us, across every project                            | sources and measurements                         | _would this make me decide wrongly, or lose research I cannot re-derive?_ | source **+ date**, or a measurement **+ its conditions** | **long - old is a feature here, not rot**                           |
| **Other** (harness, portfolio rules, side projects) | an installer; a shared rule layer      | derive it from the consumer                         | derive it                                        | derive it from the consumer's failure mode                                | derive it                                                | derive it                                                           |

**`other` is not a fourth row** - it is the derivation procedure (`frame.tests.category_derivation`,
section 12): check the five parameters first, ask whether a new slot is needed, and only then derive
from the consumer's failure mode. A folder left in an `other` bucket is an unmade decision, which is
the thing a closed set exists to prevent. The row stays in this table only to be ruled out.

**Which folders each category actually uses:**

| Job           | Coding                      | Client engagement                                     | Research / knowledge base |
| ------------- | --------------------------- | ----------------------------------------------------- | ------------------------- |
| rules         | `.github/`                  | `.github/`                                            | `.github/`                |
| working state | - (the branch is the state) | `context/`                                            | `context/` + `_wip/`      |
| ground truth  | `docs/`                     | `docs/`                                               | `_shared/` or `docs/`     |
| what happened | the git log                 | **`records/`** - work items, evidence, hours, changes | `_archive/` + a changelog |

**So the four-layer arrangement is the _engagement_ shape.** A coding repo usually has no records
layer at all - git is the record. A knowledge base usually has no `records/` either and treats the
archive as the history. **Do not scaffold four folders onto a repo that only needs two.**

**What changes with the category, and what does not:**

|                        |                                                                                                                                                                                                                                  |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Universal**          | the four jobs; the two load mechanisms; frontmatter on every ground-truth leaf; a generated map with a fingerprint; numbered checks with a negative control each; budgets that ratchet one way; the pointer and write-path rules |
| **Category-dependent** | the test; the citation form; the **staleness horizon**; the leaf-size expectation; which checks carry the weight; whether a records layer exists at all                                                                          |
| **Only one category**  | the **boundary rule** (section 8) - assessments and commercials staying out of a client's repo has no analogue when there is no client                                                                                           |

**A concrete consequence, because this is where a single-system model goes wrong:** a 42-day
staleness warning is right for coding leaves and **wrong for a knowledge base**, where a six-year-old
research note is doing its job. Setting the same dial across categories produces a check that nags
about correct content - which is how a check becomes a thing people silence.

---

## 2. The two load mechanisms, and nothing else

| Mechanism                                          | Trigger                     | Use it for                                         |
| -------------------------------------------------- | --------------------------- | -------------------------------------------------- |
| **`applyTo`** in an instruction file's frontmatter | a **path** you are touching | "when I edit this kind of file, these rules apply" |
| **a skill's `description`**                        | the **task** you are doing  | "when I am about to do this kind of thing"         |

**Consequences worth internalising:**

- **A rule that is not about a path must be a skill.** "I am about to run `git commit`" is not a
  path, so no `applyTo` can scope it. That is the whole argument for skills.
- **A path prefix beats a glob.** `repos/**` loads one file for every repo; `**/*.tsx` loads a
  large file for every component you touch. Prefer prefixes.
- **`docs/` has no automatic trigger at all.** Nothing loads it by path or by task. So it must be
  **pointed at**, deliberately, from a file that _is_ loaded - or from the map.
- **An instruction nobody indexes is an instruction nobody loads.** Keep one index file
  (`AGENTS.md`) listing every rule file, agent, prompt and skill, with what each is for.

---

## 3. The contract per layer

### 3.1 `.github/` - hard rules

- **Thin, and scoped.** One always-on entry file for the project's law; everything else scoped.
- **The always-on load is a measured budget with a ratchet.** Compute it from the files, never
  from a list, so a new unconditional file is counted the day it lands. Measured on the reference:
  **58,268 B -> 28,116 B** by splitting one 38 KB file into scoped files plus a skill. The cap may
  only be **lowered, in the commit that earns it** - never raised to fit a new paragraph.
- **Do not restate what a scoped file already says.** A fact with a home has one home.

### 3.2 `context/` - working state

- Small, newest-first, explicitly disposable. Frontmatter is **exempt here on purpose** - a check
  that fights a scratch file gets waived.
- Keep one small index of one-line facts, and nothing else that wants to be durable.
- **Anything that turns out to matter is promoted to `docs/`**, not grown in place.

### 3.3 `docs/` - ground truth

- **One file per subject**, `kebab-case.md`. If a leaf outgrows its subject, **split it rather
  than grow a diary** - and see the size ratchet in section 7, because this is enforced.
- **Every leaf carries frontmatter** (section 4), and the map is generated from it.
- **Cite the source.** A code fact carries `path:line` **and the commit it was read at**, because
  the clone moves. A mail fact carries sender and date. See section 7 for the check that does this.
- Organise by **subject**, not by document type: `docs/<subject>/`, not `docs/notes/`.

### 3.4 `records/` - the write layers

- Separates **time**, **changes**, **arrivals**, **work items** and **evidence** into distinct
  files, each with one job. Do not let one become the other.
- **A changelog entry has a fixed, validated shape** - on the reference, six keys: `date`,
  `section`, `severity`, `change`, `affected_files`, `required_action`. `severity` is
  `block` / `warn` / `info`, where `warn` means an old path or output no longer works.
- **The log rolls.** The newest N stay live and the rest move to an archive, one file per month.
  The reference keeps **20 live**. Without a mechanic the log reached 65 entries and 141 KB in two
  days - the rule existed as a sentence and nothing ran it.
- **Generated views stay out of history**; records go in. A view is regenerated often and would
  churn every commit.

---

## 4. The docs leaf contract

```yaml
---
purpose: "one sentence - it becomes the row in the generated map"
status: current | historical | parked | proposal
last-verified: YYYY-MM-DD
audience: agent | human | both
---
```

| Field           | Why it exists                                                                                                                                  |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `purpose`       | the map's only prose; it is how a reader picks a leaf without opening it                                                                       |
| `status`        | `current` / `historical` / `parked` / `proposal` - a **closed vocabulary**, so "is this live?" is answerable without reading                   |
| `last-verified` | the input to the staleness check. Without a check it is **decoration**: a leaf verified in August reads exactly like one verified this morning |
| `audience`      | whether an agent should quote it to a human as-is                                                                                              |

**The map is generated from these four fields, so a leaf without them is a leaf nobody can find.**
Failing a leaf that has no block is the check's job, not a human's.

**A leaf is text, and the frontier is declared rather than assumed.** The contract needs its block at
byte 0, so what _can_ be a leaf is narrower than "a file":

| Kind                        | What it is                                                                                                                             | What it gets                                                  |
| --------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| **Leaf**                    | UTF-8 text with a frontmatter block at byte 0 - `md`, `mdx`, `markdown`, or YAML (a metadata-only leaf)                                | the four fields, and a row in the index                       |
| **Artefact**                | everything else: `pdf`, `docx`, `png`, `woff2`, `html`, an unannotated notebook                                                        | an **identity**, never a purpose line (section 5a)            |
| **Needs a declared reader** | `.ipynb` (the fields belong in its own metadata block), `.html` (frontmatter in a comment), `.rst` / `.adoc` (no standard frontmatter) | the four fields, read by something that knows where they live |

**And declare the encoding.** The checks read UTF-8, and a leaf in any other encoding fails _quietly_,
because unreadable bytes are replaced rather than reported. If a leaf has to be UTF-16, say so in the
attributes file rather than leaving every reader to guess.

---

## 5. The generated map

**One file, generated from the leaves, never hand-edited** - the _index of record_; this document calls
it the map, and section 12 maps the two names onto each other. On the reference: `docs/README.md`,
3.7 KB, one table per subject folder, columns `Leaf | Status | Verified | Audience | Purpose`, plus
a **sources fingerprint**.

**What the fingerprint covers, and what it does not - this matters:**

- It hashes **what the map renders**: each leaf's **path and its four frontmatter fields**.
- It does **not** cover leaf bodies. So a body-only edit correctly leaves the map-freshness check
  quiet. **Do not add a field like file size to the map** - it changes on every edit and would make
  the fingerprint volatile, so the check would warn forever and be ignored.
- **Therefore freshness has two checks, not one:** the map matches its inputs (**the map is honest**),
  and a human re-read the leaf recently (**the leaf is alive**). Neither checks that the body is
  still _true_ - that is what citations and the audit are for.

**A wider map is the next step, not this step.** The counter-example generates a 45 KB, 461-line
map covering seven layers of the whole repo - the docs, the `.github/` rules, and the code-adjacent
docs - plus a status vocabulary, a role picker ("you are... -> start here"), a coverage scoreboard
and a flags section. That is richer than the reference map. It is also the reason the reference
still has three lists that can disagree: the map covers `docs/`, the rules index covers `.github/`,
and the reading order lives in a third table. **If you build one thing, build one map.**

**Depth is free; width is not.** The tree may be as deep as the subject matter needs - the leaf globs
recurse, a category belongs to a folder, and no check here assumes a level. What is _not_ depth-aware
is the index and the pointer, and that is the only place a wide or deep tree costs anything:

- **The pointer is one hop per level, bounded at two.** It names a _branch_; the branch's own card
  names the leaf. From the loaded pointer, any leaf is at most two hops away.
- **A branch leads with a purpose sentence, exactly as a leaf does.** Same idea, one level up; without
  it a parent table has nothing to render and the reader scans instead of choosing. _Prose-level for
  now_: a branch purpose is a convention the generator can render, not yet a schema field.
- **Beyond roughly forty leaves the index splits by branch** - the parent lists branches, each branch
  gets its own table. **Never two flat lists of the same units**: that is the counter-example's defect,
  and it is the reason this paragraph exists.
- **A folder earns a card when it holds more than one leaf.** One leaf in a folder is a directory.

### 5a. What an identity is over

**The map's fingerprint is not a special case. It is the general rule, found on one artefact first**,
and `frame.identity` states it for every unit - because a hash is only an identity once you say what
it is over.

> **A unit is FROZEN - a byte identity, and nothing may rewrite it - or GENERATED - an identity over
> declared fields, and it may be rewritten freely. There is no third state.**

That is a biconditional, and that is what makes it checkable: **the frozen set and the formatter's
exemption list must be the same set.** Drift in either direction is a defect, and both directions have
been paid for.

|               | Identity                                                                   | Protection                       | Why                                                                                                                      |
| ------------- | -------------------------------------------------------------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| **Frozen**    | a hash over **normalised** bytes, and raw only where the content is binary | the exemption list must cover it | a hash over a format-eligible file is not an identity, it is an alarm that fires on a reformat as readily as on a change |
| **Generated** | a **projection** over declared fields, never the body                      | none needed                      | being rewritten freely is what generated _means_                                                                         |

**Strictness is assigned per unit, not chosen once for the repo, and that is deliberate.** Three
independent designs of this harness each picked a _single_ rule for everything - two hashed every file
and demoted it on any write, one hashed nothing but the declared fields. Ours assigns the state by
unit: a frozen artefact gets a byte identity and may not be rewritten at all; a leaf a formatter is
allowed to reflow gets a projection over its declared fields. **The measurement behind the choice:** a
formatter silently rewrote this document twice inside one session. Under a repo-wide byte hash every
leaf would sit demoted after every pass, and the demotion would carry one bit - "a tool ran under it" -
which is not what `last-verified` means. **Do not "fix" this to strictness.**

**Four things follow, each with a measurement behind it:**

- **An identity has one implementation, imported.** The measured price of a second copy: a rule kept
  in two places, a third reader that did not know it, and **19 phantom moves** over a set nothing had
  touched - and the damage was not the noise but a downstream bound silently widened until it could
  only be right by accident.
- **Normalisation absorbs line endings and nothing else.** A formatter's content edit can be
  byte-for-byte the same length - emphasis markers, table padding, quote style - so "we normalise
  before hashing" is **not** a defence for a format-eligible file. Only exemption, a proven no-op, or
  a projection is.
- **The exemption list is an index, and it drifts like one.** Three incidents in one repo, all of
  them the list lagging the set it indexed: a pass that rewrote a frozen instrument until it stopped
  executing; a depth-one glob that protected nothing at depth three; and sixteen hashed files nobody
  had excluded. **Derive the list, or check the two against each other** - remembering it is not a
  mechanism.
- **A text identity describes the revision, not the checkout.** Line endings belong to the checkout,
  and the mechanism already exists: git normalises to LF in the index per the **declared** attributes,
  and `git hash-object --path=<f>` applies those filters where `--no-filters` deliberately does not.
  Do not invent a normaliser where the VCS has one; say who owns normalisation.

**And when a byte does change, ask which of three did it** - me, a formatter, or a checkout. Any of
the three means the identity was the wrong kind. A save is not evidence: **a clean `git status` after
a write is not proof of the bytes**, and a formatter pass that is real work gets its own labelled
commit rather than being folded into the next one.

---

## 6. The sweep, and the rules for adding a check

**One script, numbered checks, one command.** One implementation ran 34 numbered checks over 28 functions, by hand before every commit.

Checks are grouped by concern, so a failure tells you where to look:

| Group                                                               | Reference labels        |
| ------------------------------------------------------------------- | ----------------------- |
| Chain and evidence integrity                                        | 1-4, 15-17              |
| Work flow - queue, tasks, closure, gates                            | 5-10, 13, 18, 19, 21-23 |
| Records hygiene - tables, hours                                     | 11, 14                  |
| Generated views match their sources                                 | 12, 18, 30              |
| Claims and references                                               | 27-29                   |
| The rules themselves - load budget, leaf size, freshness, citations | 31-34                   |
| External state - the clone's position                               | 26                      |

**Six rules for adding one, all of them learned the hard way:**

1. **A new check gets a negative control.** Break the thing it guards, watch it fail, restore, and
   **verify the restore is byte-identical**. Five checks in this system were proven that way and one
   of them found a real defect the first time it ran. A check that has never failed has not been
   shown to check anything.
2. **Narrow it until it has zero false positives.** A first version of the citation check reported
   12 "pinned revisions" of which **five were not** - two GitHub numeric user ids and two fields of
   one UUID. The rule that survived: **a marker inside a backticked code span is a QUOTATION, not a
   path and not a citation.** A check that cries wolf is a check nobody reads.
3. **Prefer a warn when the honest answers differ.** "Fetch the clone" and "say in the leaf that
   this is gone" are both correct responses, so that one warns. A check that would force the wrong
   fix is worse than a warning.
4. **A budget is a ratchet.** If a check enforces a cap, the cap is set where the project is today
   and may only be **lowered**. Never raise it to make room; that is how the original problem got in.
5. **Every check reads the working tree.** So a green sweep says nothing about what is committed.
   **`git status` must be clean after a commit**, and read a blob out of the commit
   (`git show HEAD:<path>`) when it matters.
6. **Label numbers stay gapless**, and a check's docstring says why it exists - not what it does.
   The why is the part that stops someone deleting it.

---

## 7. The dials

**The values are not repeated here.** `settings.dials` in `docsys.schema.yaml` holds
each one with its default, its scope and its ratchet. This table says what each dial is _for_, and
names the key to read.

| Dial               | Schema key                | What it controls                                        | Set it by                                                        |
| ------------------ | ------------------------- | ------------------------------------------------------- | ---------------------------------------------------------------- |
| `ALWAYS_ON_CAP`    | `always_on_cap_bytes`     | the unconditional rule load, every dispatch, every role | measure the current load and set the cap just above it           |
| `LEAF_MAX`         | `leaf_max_bytes`          | the largest single docs leaf                            | the largest leaf you have when you write it                      |
| `STALE_DAYS`       | `stale_days`              | how long a leaf may go un-re-read                       | the rhythm you actually review at - 6 weeks is a working default |
| changelog `KEEP`   | `changelog_live_entries`  | how many stay live before rolling                       | the size at which the log stops being readable                   |
| changelog keys     | `changelog_keys`          | the validated entry shape                               | fix it once, then never negotiate per entry                      |
| frontmatter fields | `leaf_frontmatter_fields` | what the map can render                                 | do not add a volatile field                                      |

**Two of these dials are per-category, not per-repo** (section 1a): the **staleness horizon**
(short for coding, long for a knowledge base, trigger-driven for an engagement) and the **leaf-size
expectation** (retrieval cost dominates in coding, where a leaf is read whole to answer a question;
in a knowledge base breadth across many leaves matters more than the size of any one). Set them per
folder category, and expect two folders in the same repo to carry different numbers.

**Why `LEAF_MAX` exists at all:** **retrieval cost IS the size of the leaf you land in.** A pointer
only gets you to the right file; then you read the whole file. So a leaf that grows without being
split quietly makes the system slower while every check stays green. See section 8 for the
measurement.

---

## 8. Retrieval: how an agent actually finds and files a fact

This is the part that is invisible until you measure it, and it is the part that decides whether
the system helps or just exists.

### The contract lives in the schema, and is not repeated here

`frame.retrieval` in `docsys.schema.yaml` holds four **query kinds** (the question
decides the store: a fact, a state, a history, a destination), a five-rung **ladder** where every
rung names what it REQUIRES and when to STOP, five **failure modes** each with the guard that
prevents it, and an **acceptance probe** that the _profile_ declares. What follows is the
measurement that says whether any of it paid, and the three rules that make it work in practice.

**And it is measurable rather than assertive.** `docsys --probe` prices both paths on whatever
repo it is pointed at. **A ratio is a property of the corpus, not a score for the system** - which is
why the probe is declared per repo and measured, not quoted.

### The measurement

Five facts an agent needs in a repo - auth flow, deploy target, status transitions, test commands,
env vars. Grep for each over the leaves, read every file that answers:

|                                              | Candidate reads | Bytes read  |
| -------------------------------------------- | --------------- | ----------- |
| Without a pointer from the loaded rule       | 18              | **343,172** |
| With the rule naming which leaf answers what | 5               | **133,422** |

**2.6x less to read - and that is the floor, not the size of it.** The reader modelled here is
thorough rather than clever, it counts only the project's own leaves, and a lost agent does not stop
there: it falls through to the target repo's own briefs and docs (measured on the reference:
**219,589 B + 397,265 B**) before giving up.

**The ambiguity is the real cost, not the bytes.** A grep for _auth_ matched four of five leaves.
It was not thin documentation - the home leaf stated the auth design plainly. The other matches were
a **GitHub login** in the delivery leaf and a **login test** in the runtime leaf. **Keyword search
fails on overloaded vocabulary, and no index quality fixes that.** Write the pointer as a
_question -> leaf_ mapping, not as a list of paths.

### The three rules that make retrieval work

| Rule           | Where it must live                                | What it says                                                                                                                     |
| -------------- | ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| **Pointer**    | the file that **loads where the question arises** | which leaf answers _what_, as a table of questions                                                                               |
| **Write path** | the file that **loads when the fact is learned**  | durable fact -> this leaf; a decision + its reason -> the changelog; in-flight -> `context/`; nothing durable -> do not write it |
| **Boundary**   | both                                              | what may leave for a third party's repo, and what may never                                                                      |

**The write path is the one everyone forgets.** The layer router is normally scoped to the docs
folders, so it fires **when you are already at the destination** - which is the wrong moment. The
moment you learn a fact is while you are in the code. **Repeat the routing decision in the file
that loads there.** One table, roughly 300 bytes of scoped load.

**The boundary rule, because the obvious version is wrong.** When project docs eventually move into
a code repo, the line is **not** "project facts vs engagement facts":

- **A description of the code may move.** How the state machine works, what the deploy target is,
  which command runs the tests. Their repo is the right home - it is their IP, in their repository.
- **An assessment of their work, or anything commercial, never moves.** Not a review of the
  codebase, not a judgement about who built it, not a rate, a scope, an ask.
- **The test:** _would I be content for them to read this line, in their own pull request, at a
  moment I did not choose?_ If not, it stays outside - whatever leaf it is about.

### A derived store is a READER of the index, never one itself

A vector store, a search index, an MCP server: all three consume addressing, and none of them needs a
new part of the harness. Three rules keep one honest:

1. **It is GENERATED, and it is never the index of record** (section 5a). The map is. A store that
   keeps its own idea of what exists is the counter-example's three-lists defect with a vector in it.
2. **Every chunk inherits its leaf's address and its four fields.** A chunk without an address is a
   pipeline bug, not a low score - and it is the reason a retrieval hit usually cannot be cited, or
   judged alive, by the agent that received it.
3. **Chunks never cross a leaf.** One address and one status per chunk, because a chunk spanning two
   units can be filtered by neither.

The closed vocabularies then become filters rather than judgements - `parked` is retrievable but
labelled, `audience: agent` means quotable as-is - and the per-category staleness horizon carries into
ranking, instead of one freshness policy nagging a knowledge base.

**The probe applies to a store too, read differently:** the five facts still have to resolve, and now
**every hit has to name its unit**.

**An MCP surface is the smallest version of this:** four resources - the schema, the index, the
profile, and a leaf with its metadata - and two tools: a question that returns an address with its
citation, and a status lookup that returns the four fields **without reading a body**. The rule that
stops it becoming a fourth list: **it reads the index; it does not keep one.**

---

## 9. Audit an existing system - score it against this

**Step 0 - classify the folder before you measure it.** Which category is it (section 1a), and which
does it _claim_ to be? A folder that is one category wearing another's shape is the most common
defect, and no amount of number-checking finds it: an engagement's rules on a coding repo, four
layers on a repo that needs two, a knowledge base judged by a coding repo's staleness.

Answer each line with a number or a yes/no. The ones in **bold** are the ones that were wrong on a
real project.

**Layers and load**

- [ ] Are the layers distinguishable, or is stable content mixed with in-flight content? **Can a
      stranger tell which is ground truth?**
- [ ] What is the **unconditional** rule load, in bytes? (Sum every always-loaded file. Do not
      estimate.) Is it under ~30 KB?
- [ ] Is there any **scope at all**, or does everything load for every task?
- [ ] **Is the docs tree reachable from the surface that loads when you are working?** Name the
      file that loads in the code, and count how many of the relevant leaves it names. **Zero is
      common and it is the biggest single defect.**

**Docs shape**

- [ ] How many docs files, and how many bytes?
- [ ] **What share carry frontmatter?** (Reference: 100%. Counter-example: 23%.)
- [ ] **Is the index generated or hand-maintained?** A hand-maintained index is a drift risk with a
      maintenance cost that compounds.
- [ ] Is there a **status vocabulary**, or does "is this live?" require reading the file?
- [ ] **Is staleness visible?** Are there dates, and does anything surface them?

**Rigor**

- [ ] Are there checks - and **do they guard the docs**, or only the code?
- [ ] **Are they run by anything?** (Counter-example: 6 checkers written, 5 referenced by no
      workflow and no hook.)
- [ ] Does anything check the **rules** themselves (load budget, leaf size, freshness, citations),
      or only the content?
- [ ] Is there a **coverage view** - what is documented versus not?

**Practice**

- [ ] Is there a change log with a validated shape, and does it roll?
- [ ] **Does anything assert that a fact is still true, or only that a file exists?**

**The counter-example is worth internalising**, because it is the more common failure: a mature,
well-built system with a 45 KB generated map, a coverage scoreboard, a role picker, JSON registries
and six checkers - **and 60,083 B of always-on rules with no cap, 23% frontmatter, and five of six
checkers wired to nothing.** The lesson is not "that system is bad". It is that **rigor without a
gate decays, and scope without a budget grows.**

---

## 10. Scaffold it on a new folder

Build in this order. Each step leaves the project better than the last, and none needs the next.

| #   | Step                                    | Deliverable                                                                           | Why first                                                         |
| --- | --------------------------------------- | ------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| 1   | **Write the thin always-on rule**       | one instruction file, `applyTo: "**"`, project law only                               | it is what every task loads; keep it small from day one           |
| 2   | **Write the layer rule**                | the `context/` vs `docs/` test, the frontmatter schema, the naming and citation rules | it is the router, and it is the rule most likely to be used wrong |
| 3   | **Create the leaf skeleton**            | `docs/<subject>/` with a `README.md` card per subject                                 | establishes shape before volume                                   |
| 4   | **Write the map generator**             | ~150 lines: read frontmatter -> render tables -> write the fingerprint -> `--check`   | then the map can never drift                                      |
| 5   | **Write the sweep**                     | one script, numbered checks, started with **3-5 checks that already pass**            | a sweep that starts red gets ignored                              |
| 6   | **Add the load budget**                 | measure the unconditional load, set the cap just above it, ratchet down               | stops the first file becoming 38 KB                               |
| 7   | **Add the freshness and size checks**   | `last-verified` age, largest leaf                                                     | cheap, and both found real debt on day one                        |
| 8   | **Wire the pointer and the write path** | into whichever rule loads where the work happens                                      | the retrieval win, measured in section 8                          |
| 9   | **Add the changelog and its roll**      | six keys, validated; N live then archive                                              | without the mechanic the log doubles in two days                  |
| 10  | **Index everything once**               | one file listing every rule, skill, agent and prompt                                  | discovery, or nothing else gets loaded                            |

**Then, and only then, wire a gate.** The single most valuable thing after the checks exist is
something that runs them: a pre-commit hook, or one workflow step. Both real implementations rely on
someone remembering, and that is the ceiling on both.

**Copy nothing from here verbatim.** The reference's checks are 92 KB because they guard one
engagement's records; a new project's first five checks should cover its own highest-risk claims,
which you will know and this document will not.

---

## 11. Lessons that cost something

Each one was paid for.

**About evidence**

- **A count asserted in a record must be measured.** An entry claimed "14 entries to 9"; the truth
  was 19 to 11. The first attempt to verify it compared the wrong revisions - the "before" was
  already the "after" - and that failure **looked clean**, which is the dangerous kind.
- **Read the leaf before raising a question the record already answers.**
- **A search that finds nothing is not evidence until you know the pattern could have matched.**
  Check the scope before believing the silence.

**About structure**

- **A relative path must be re-resolved after any move.** A file moved one level deeper had three
  references that resolved to paths that never existed - and they were inside code spans, so
  nothing checked them.
- **A rename plus a heavy edit is stored as a delete and an add.** "The history follows" is only
  true for near-identical moves; check `git status` if follow-ability matters.

**About the sweep**

- **A check that has never failed has not been shown to check anything.**
- **Narrow until zero false positives**, and remember the backtick rule: **a marker in a code span
  is a quotation.**
- **A warning is not a failure.** Let the sweep report debt without blocking on it.

**About git, in a repo with a nested clone**

- **`git commit` commits the index, not your intent.** Print the staged list is not enough - **assert
  it equal to your intended list, in the same command that commits.** One commit here carried 32
  files nobody meant to include, and another carried a second writer's in-flight work.
- **Three scopes, and commands behave differently in each:** the project folder, the nested clone,
  and any sandbox. Know which one you are in before running anything.
- **A formatter pass is its own commit.** Formatter edits survive `-w` (they substitute characters,
  not whitespace), so they look like content changes; commit them labelled, not folded in.
- **Write files with an explicit UTF-8 encoding**, always.

---

## 12. Glossary - our term, the standard term

**Why this exists: two vocabularies are two interfaces.** Every word below has a standard counterpart
in an ecosystem a reader already knows, and a stranger - or an agent meeting an unfamiliar repo - needs
the mapping before they can use any of this. The rule for a new term: **if a standard word exists, use
it and alias ours once.** Never invent a second name for something that already has one.

| Our term                                                  | The standard term                                 | The difference, where there is one                                                                                                                                                     |
| --------------------------------------------------------- | ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **the map**                                               | **the index**                                     | none. One object, two names: this document says _map_ because the file is one, the trade says _index_. The word collides with `Map` and with sitemap, which is why the alias is stated |
| **leaf**                                                  | leaf / leaf node                                  | none - tree terminology used as-is; ours is a file                                                                                                                                     |
| **branch**                                                | folder / section                                  | ours is the grouping level a pointer routes to (section 5)                                                                                                                             |
| **contract**                                              | front matter / metadata schema                    | four fields with closed vocabularies, and the index is generated from them                                                                                                             |
| **frontmatter**                                           | front matter (Jekyll, Hugo, Astro)                | none, spelling aside                                                                                                                                                                   |
| **addressing**                                            | stable identifiers + an index                     | none                                                                                                                                                                                   |
| **fingerprint**                                           | digest / checksum / content hash                  | ours is a deliberate **projection** - paths and fields, never bodies                                                                                                                   |
| **identity**                                              | **canonicalisation** + **content addressing**     | our addition is the biconditional (frozen or generated); classic content addressing never says which files are allowed to move                                                         |
| **frozen**                                                | **immutable** (reproducible builds: _source_)     | ours pairs it with "nothing may rewrite it", which is the testable half                                                                                                                |
| **generated**                                             | **derived** / build output / artifact             | ours carries a projection identity rather than none at all                                                                                                                             |
| **exemption list**                                        | **ignore file** (`.gitignore`, `.prettierignore`) | identical mechanism; ours says _why_ a path is on it, because every entry was paid for                                                                                                 |
| **sweep**                                                 | **lint** / audit / check suite                    | ours is one script with numbered labels, so a failure can be cited by number                                                                                                           |
| **dial**                                                  | threshold / knob / tolerance                      | ours may only ratchet one way                                                                                                                                                          |
| **slot**                                                  | layer / store / role                              | we say slot because the _folder_ is not fixed - which is the assumption the standard names make                                                                                        |
| **gate**                                                  | quality gate / CI check                           | none                                                                                                                                                                                   |
| **probe**                                                 | probe / smoke test / acceptance test              | ours is a declared and PRICED measurement: reads and bytes along both paths                                                                                                            |
| **ratchet**, **negative control**, **fail open / closed** | same - in versioning, in science, in security     | none; adopted verbatim                                                                                                                                                                 |
| **`status` vocabulary**                                   | `draft / active / deprecated / archived`          | ours is sharper; the mapping is `proposal`~draft, `current`~active, `parked`~deprecated-but-revivable, `historical`~archived                                                           |
| **`purpose`**                                             | description / summary                             | ours is one sentence, and it is what the index renders                                                                                                                                 |
| **`last-verified`**                                       | last-reviewed / last-modified                     | ours names the _act_, not the edit: a touch is not a review                                                                                                                            |
| **`audience`**                                            | audience / readership                             | ours gates whether an agent may quote the leaf to a human as-is                                                                                                                        |
| **`schema`** (the file)                                   | **contract manifest**                             | a caveat, not an alias: it is NOT a JSON Schema and nothing validates against it as one                                                                                                |

**Two things are deliberately not standardised, and conflating them is the usual sharing mistake.**
The three **categories** are not a document taxonomy: Diátaxis classifies what a document is _for_
(tutorial, how-to, reference, explanation) and ours classify _who consumes it and what "true" means_ -
they are orthogonal, and a leaf can be a how-to inside the coding category. And the four **layer jobs**
are not an information architecture: one repo may carry all four in two folders or in six, which is why
the parameter that moves is _which folder_, never _which layer_.

---
