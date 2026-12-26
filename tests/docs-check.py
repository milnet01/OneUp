#!/usr/bin/env python3
"""Documentation gate — the rules of docs/standards/documentation.md a script can settle.

It reports and never repairs (workflow.md §6.1): it names the file, the line and the rule,
and the author decides what the right text is. A gate that edited prose would quietly
rewrite a claim it does not understand.

Stdlib only, no network, no writes. Exit 0 = green, 1 = a rule was broken.

    python3 tests/docs-check.py          # or via ./local-CI.sh
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Specs written before 2026-07-26, when §3's header block became prescriptive. They are
# brought to shape the next time each is edited for another reason, not in a sweep (§3).
GRANDFATHERED = {"ONEUP-0018", "ONEUP-0022", "ONEUP-0025", "ONEUP-0028"}

# Markers the engine emits that the engine suite does not assert on. Each needs a roadmap
# id, so the exemption reads as a known gap rather than an oversight. Empty since DISK
# gained its scenario (ONEUP-0069).
KNOWN_UNTESTED_MARKERS: set[str] = set()

STATUS_RE = re.compile(r"^\*\*Status:\*\* (Draft|Reviewed|Implemented|Superseded by \S+)"
                       r"(?: — cold-eyes in progress)?$")
# §6a's durable-citation ban. The prose form ("~line 786") is deliberately not caught —
# see the "What checks this" table in docs/standards/documentation.md.
LINENO_RE = re.compile(r"\b[\w./-]+\.(?:md|py|sh|yml|yaml|xml|toml|json|spec):\d+")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)#]+?)(?:#[^)]*)?\)")
PATH_RE = re.compile(r"`([\w.-]+(?:/[\w.<>-]+)+\.(?:md|py|sh|yml|yaml|xml|toml|json|spec))`")
MARKER_RE = re.compile(r"(?<![\w`])(TODO|FIXME|TBD|XXX)(?![\w`])")
# `findings` is here beside the four severities because the review gate dropped the
# severity scale: under its four questions every surviving finding changes what gets
# built, so a grade decided nothing. A row written in the current form states a plain
# total instead ("7 findings — **7 verified, 0 dismissed**"), and without this word
# such a row reports 0 findings against its own outcomes and can never balance.
SEVERITY_RE = re.compile(r"(\d+)\s+(critical|high|medium|low|info|findings?)\b", re.I)
DISPOSITION_RE = re.compile(r"(\d+)\s+(verified|dismissed|info)\b", re.I)
# The four-question gate counts findings per question (`Q1 2 · Q3 1`), with no severity.
Q_TALLY_RE = re.compile(r"\bQ[1-4]\s+(\d+)\b")
VERIFIED_RE = re.compile(r"(\d+)\s+verified\b", re.I)
# §6b: a count taken from the tree, stated as standing fact. A number within three words of
# a counting unit. A roadmap id's digits (`0069`) are not a count.
COUNT_UNITS = (r"(?:lines?|tests?|assertions?|scenarios?|call[- ]sites?|markers?|errors?|"
               r"warnings?|calls?|files?|modules?|citations?|functions?|findings?|prompts?|"
               r"tracebacks?)")
COUNT_RE = re.compile(r"(?<![\w.#§/·-])(\*\*)?(?!0\d{3}\b)(\d[\d,]*)(\*\*)?\s+"
                      r"(?:[\w`'()-]+\s+){0,3}?" + COUNT_UNITS +
                      r"\b(?!\s+(?:per|an?|each)\b)", re.I)
# A limit or a rate is a rule, not a count: "600 lines per module", "60 calls an hour",
# "no module crossed 600 lines".
COUNT_LIMIT_RE = re.compile(r"\b(?:crossed|over|under|above|below|exceeds?|than|at most|"
                            r"at least|within|ceiling|limit|per)\s+(?:\*\*)?$", re.I)
# §6b.4's escape: a commit, a date or a past-tense verb anywhere in the paragraph makes the
# figure a measurement of something that happened.
COUNT_PAST_RE = re.compile(r"`[0-9a-f]{7,40}`|\b20\d\d-\d\d-\d\d\b|"
                           r"\b(?:measured|was|were|had|once|reported|found|counted)\b", re.I)
# A quoted example of the breach, which §6b itself has to show.
COUNT_QUOTE_RE = re.compile(r'\*"[^"]*"\*|"[^"]*"')

failures: list[str] = []
checked = 0


def check(cond: bool, path: Path, line: int, rule: str, msg: str) -> None:
    global checked
    checked += 1
    if not cond:
        where = f"{path.relative_to(ROOT)}:{line}" if line else str(path.relative_to(ROOT))
        failures.append(f"{where}  [{rule}]  {msg}")


def docs(*subdirs: str) -> list[Path]:
    # A missing directory makes glob() return nothing, which reads exactly like "every
    # document here passes": the rules keyed to it stop checking and the run still goes
    # green, only with a smaller tally nobody reads. Fail loudly instead.
    for d in subdirs:
        check((ROOT / d).is_dir(), ROOT / d, 0, "harness",
              "documentation directory is missing; every rule keyed to it checked nothing")
    return sorted(p for d in subdirs for p in (ROOT / d).glob("*.md"))


def grandfathered(path: Path) -> bool:
    return any(path.name.startswith(g) for g in GRANDFATHERED)


# The engine suite's assertions that something IS there. A marker counts as tested only on
# a line one of them starts, a case arm's included.
ASSERTIONS = ("check", "check_eq", "check_re")
CHANGELOG_BASE_RE = r"^\[Unreleased\]: \S+/compare/v(\d+\.\d+\.\d+)\.\.\.HEAD"


def is_loop_log_heading(line: str) -> bool:
    """A heading that opens a review's loop log; every rule that treats the log apart
    decides it here."""
    return line.startswith("#") and "Cold-eyes loop log" in line


# --- §3: the header block ---------------------------------------------------
def check_headers() -> None:
    fields = ["**Status:**", "**Kind:**", "**Roadmap:**", "**Branch:**", "**Verified at:**"]
    for path in docs("docs/standards", "docs/reference", "docs/design", "docs/specs"):
        if grandfathered(path):
            continue
        head = path.read_text().split("\n")[:30]
        for field in fields:
            check(any(ln.startswith(field) for ln in head), path, 0, "§3",
                  f"header block is missing {field}")
        for i, ln in enumerate(head, 1):
            if ln.startswith("**Status:**"):
                check(bool(STATUS_RE.match(ln)), path, i, "§3",
                      f"Status must be one of the four values and carry no history: {ln!r}")


# --- §4 and §8.2: the sections every standard carries -----------------------
def check_sections() -> None:
    for path in docs("docs/standards", "docs/reference"):
        text = path.read_text()
        check("**In one sentence:**" in text, path, 0, "§8.2",
              "no '**In one sentence:**' opener")
        # A heading, as below: documentation.md quotes these words in prose (ONEUP-0627).
        check(any(ln.startswith("## ") and ln.endswith("What checks this")
                  for ln in text.split("\n")), path, 0, "§4",
              "no '## What checks this' section")
        # A heading, not the phrase: a sentence naming the log would otherwise pass for
        # the section, and check_log_pointer below would then find no section to check.
        check(any(is_loop_log_heading(ln) for ln in text.split("\n")), path, 0, "§4",
              "no 'Cold-eyes loop log' section")
        check_log_pointer(path, text)


def check_log_pointer(path: Path, text: str) -> None:
    """A loop-log section with no rows of its own must point at the record that holds them
    (§4). Without this, moving the rows out leaves a heading over nothing, and the tally
    check below balances an empty table."""
    lines = text.split("\n")
    start = next((i for i, ln in enumerate(lines) if is_loop_log_heading(ln)), None)
    if start is None:
        return
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
               len(lines))
    body = lines[start + 1:end]
    if has_loop_row(body):
        return
    targets = [path.parent / t for ln in body for t in LINK_RE.findall(ln)
               if t.endswith("-loop-log.md")]
    check(any(t.resolve().parent == ROOT / "docs" / "reviews" and t.is_file()
              and is_loop_record(t.read_text().split("\n")) for t in targets),
          path, start + 1, "§4",
          "the loop-log section holds no rows and no link to a docs/reviews/*-loop-log.md "
          "record that has a loop-log heading and rows")


def has_loop_row(lines: list[str]) -> bool:
    """A table row numbering a review. A header and its rule are not one (ONEUP-0627)."""
    return any(ln.startswith("|") and ln.strip("| ").split("|")[0].strip().isdigit()
               for ln in lines)


def is_loop_record(lines: list[str]) -> bool:
    return any(map(is_loop_log_heading, lines)) and has_loop_row(lines)


# --- §7: a loop-log tally must balance --------------------------------------
def check_loop_tallies() -> None:
    # docs/reviews/ holds the records a loop-log section may point at (§4); a ledger or a
    # run-state note there has no loop-log heading, so nothing in it is read as a row.
    for path in docs("docs/standards", "docs/reference", "docs/design", "docs/specs",
                     "docs/plans", "docs/reviews"):
        in_log = False
        for i, ln in enumerate(path.read_text().split("\n"), 1):
            if ln.startswith("#"):
                in_log = is_loop_log_heading(ln)
                continue
            if not in_log or not ln.startswith("|"):
                continue
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) < 3 or not cells[0].isdigit():
                continue
            findings = cells[2]
            q = [int(n) for n in Q_TALLY_RE.findall(findings)]
            if q:
                # A four-question row has no severities, so balance its question counts
                # instead. They sum to the VERIFIED number, never verified + dismissed: a
                # dismissed finding is given no question. Measured 2026-09-27 on every such
                # row in docs/, 47 of 47 (ONEUP-0100). Bold or not, the row is checked.
                verified = VERIFIED_RE.findall(findings.replace("**", ""))
                if verified:
                    check(sum(q) == int(verified[0]), path, i, "§7",
                          f"loop {cells[0]} tally does not balance: the questions count "
                          f"{sum(q)} ({'+'.join(map(str, q))}) against "
                          f"{verified[0]} verified")
                continue
            # The disposition clause is bolded, and sits in either the Findings cell or the
            # Outcome one — authors have used both, and a check that saw only the first
            # would skip the second in silence.
            bold = re.findall(r"\*\*(.+?)\*\*", " ".join(cells[2:]))
            # Match each bold span on its own. Joining them first lets a number ending one
            # span pair with a disposition word starting the next: a bolded "**0.069**"
            # followed by "**Dismissed: two**" reads as "69 dismissed" and fails a row that
            # balances perfectly. That is the second of this check's two recorded failure
            # modes (the first being that a dismissed finding still needs a severity).
            counts = [int(n) for span in bold for n, _ in DISPOSITION_RE.findall(span)]
            if not counts:
                continue  # no numeric disposition clause — nothing to balance
            raw = [int(n) for n, _ in SEVERITY_RE.findall(findings.split("**")[0])]
            check(sum(raw) == sum(counts), path, i, "§7",
                  f"loop {cells[0]} tally does not balance: {sum(raw)} findings "
                  f"({'+'.join(map(str, raw))}) against {sum(counts)} outcomes "
                  f"({'+'.join(map(str, counts))})")


# --- §6a: cite by name, never by line number --------------------------------
def check_line_citations() -> None:
    # docs/specs/ and docs/plans/ are not read: older ones still cite by line number.
    # Widen this to specs when ONEUP-0065 ships, and to plans with ONEUP-0129.
    for path in docs("docs/standards", "docs/reference", "docs/design"):
        ignore = False
        for i, ln in enumerate(path.read_text().split("\n"), 1):
            if ln.startswith("#"):
                ignore = False
            if "docs-check: ignore-line-numbers" in ln:
                ignore = True
            if ignore:
                continue
            hit = LINENO_RE.search(ln)
            check(hit is None, path, i, "§6a",
                  f"line-number citation {hit.group(0)!r} — cite the symbol instead"
                  if hit else "")


# --- §6b: a count from the tree is a measurement, not a standing fact ---------
# `1 x · 2 y`: a list of numbered sections. Any other line with a middle dot is prose.
SECTION_LIST_RE = re.compile(r"^\s*\d+[a-z]?\s[^·.]*(?:·\s*\d+[a-z]?\s[^·.]*)+·?\s*$")
def prose_paragraphs(path: Path):
    """Yield (first line, text) for each prose paragraph. Headings, tables, fences, the
    one-line section lists (`1 x · 2 y`) and everything under a loop-log heading are not
    prose: a loop log is a dated record, which is §6b.4's form already."""
    fence = in_log = False
    buf: list[str] = []
    start = 0
    sections = False
    for i, ln in enumerate(path.read_text().split("\n"), 1):
        if ln.startswith("```"):
            fence = not fence
        if ln.startswith("#"):
            in_log = is_loop_log_heading(ln)
        # The section list wraps over several lines, and ends at a blank one.
        sections = ln.startswith("**Sections:**") or (sections and bool(ln.strip()))
        if (fence or sections or ln.startswith(("```", "#", "|")) or not ln.strip()
                or SECTION_LIST_RE.match(ln) or in_log):
            if buf:
                yield start, " ".join(buf)
                buf = []
            continue
        if not buf:
            start = i
        buf.append(ln.strip())
    if buf:
        yield start, " ".join(buf)


def check_counts() -> None:
    # ONEUP-0104. An approximation, so it scans only the documents §6a's check scans: specs
    # and plans number their steps and stages, which reads as a count ("stage 2 step 12b")
    # and would bury the real hits. A false positive's remedy is §6b.4's form — date it —
    # never a suppression comment.
    for path in docs("docs/standards", "docs/reference", "docs/design"):
        for i, para in prose_paragraphs(path):
            if COUNT_PAST_RE.search(para):
                continue
            bare = COUNT_QUOTE_RE.sub("", para)
            hit = next((m for m in COUNT_RE.finditer(bare)
                        if int(m.group(2).replace(",", "")) >= 2
                        and not COUNT_LIMIT_RE.search(bare[:m.start()])
                        and " per " not in m.group(0)), None)
            check(hit is None, path, i, "§6b",
                  f"present-tense count {hit.group(0)!r} — drop it, write the shape, name "
                  f"the command, or date it as a measurement" if hit else "")


# --- §9: one figure, one value ----------------------------------------------
def check_figures_agree() -> None:
    # ONEUP-0105. A present-tense count that §6b lets stand — or that sits where
    # check_counts does not look — is keyed by each backticked name in its sentence and its
    # unit, and every document stating that key must state the same number. Catches the
    # figure fixed in one sentence and left stale in another, in one document or across
    # two. Dated measurements are skipped: two of them may differ because time passed.
    files = docs("docs/standards", "docs/reference", "docs/design", "docs/specs")
    files += [ROOT / "CLAUDE.md", ROOT / "README.md"]
    seen: dict[tuple[str, str], tuple[int, Path, int]] = {}
    for path in files:
        for i, para in prose_paragraphs(path):
            if COUNT_PAST_RE.search(para):
                continue
            for sent in re.split(r"(?<=[.!?])\s+", COUNT_QUOTE_RE.sub("", para)):
                for m in COUNT_RE.finditer(sent):
                    n = int(m.group(2).replace(",", ""))
                    if n < 2 or COUNT_LIMIT_RE.search(sent[:m.start()]):
                        continue
                    unit = re.search(COUNT_UNITS + r"\b", m.group(0), re.I).group(0)
                    for name in set(re.findall(r"`([^`\s]+)`", sent)):
                        key = (name, unit.lower().rstrip("s"))
                        first = seen.setdefault(key, (n, path, i))
                        check(first[0] == n, path, i, "§9",
                              f"{n} {unit} of `{name}` here, {first[0]} at "
                              f"{first[1].relative_to(ROOT)}:{first[2]} — one fact, one "
                              f"value" if first[0] != n else "")


# --- §9: a pointer resolves -------------------------------------------------
def check_pointers() -> None:
    # Only the documents that describe the tree as it is today. A spec, a design document
    # and a plan all legitimately name files they are going to create (§2), so a dangling
    # path in one of those is a forward reference, not a stale pointer.
    # A loop-log row is a review record: it describes the tree as it was, so a path it
    # names may since have been deleted — the same ground that keeps specs out (ONEUP-0072).
    for path in [*docs("docs/standards", "docs/reference"), ROOT / "CLAUDE.md",
                 ROOT / "README.md"]:
        in_log = False
        for i, ln in enumerate(path.read_text().split("\n"), 1):
            if is_loop_log_heading(ln):
                in_log = True
            elif ln.startswith("## "):
                in_log = False
            if in_log:
                continue
            # A markdown link is relative to the document; a backticked path is a command
            # or a repo path, so it is relative to the root and may carry a leading "./".
            for target in LINK_RE.findall(ln):
                if not target.startswith(("http", "mailto")):
                    check((path.parent / target).exists(), path, i, "§9",
                          f"pointer does not resolve: {target}")
            for target in PATH_RE.findall(ln):
                head = target.split("/")[0]
                if "<" in target or head.isupper():  # `$HERE/…` and friends are templates
                    continue
                check((ROOT / target.removeprefix("./")).exists(), path, i, "§9",
                      f"pointer does not resolve: {target}")


# --- §6: no unfinished markers ----------------------------------------------
def check_markers() -> None:
    for path in docs("docs/standards", "docs/reference", "docs/design", "docs/specs",
                     "docs/plans"):
        for i, ln in enumerate(path.read_text().split("\n"), 1):
            hit = MARKER_RE.search(ln)
            check(hit is None, path, i, "§6",
                  f"unfinished marker {hit.group(0)!r} in a document meant to be "
                  f"implementable" if hit else "")


# --- the marker contract matches the engine ---------------------------------
def asserted_markers(suite: str) -> set[str]:
    """The markers the engine suite asserts. A comment, an `echo`, a `check_absent`, a
    filter and a mock's own output name a marker without showing the engine produces it."""
    found: set[str] = set()
    for line in suite.replace("\\\n", " ").split("\n"):
        words = line.split()
        if words[1:] and words[0].endswith(")"):        # a case arm
            words = words[1:]
        if words and words[0] in ASSERTIONS:
            found |= set(re.findall(r"@@([A-Z_]+)@@", line))
    return found


def check_marker_table() -> None:
    """docs/reference/ outranks both halves of the app (§1.1), so a marker the engine emits
    and the table omits makes the *contract* wrong, not the code. Compared against the engine
    only: the GUI dispatches on the parsed name, so it has no comparable token list."""
    doc = ROOT / "docs/reference/marker-protocol.md"
    table = set(re.findall(r"^\| `@@([A-Z_]+)@@", doc.read_text(), re.M))
    # Compare against the `marker NAME "payload"` CALL SITES, which is where a marker is
    # actually emitted (`marker()` does the printf). Matching `@@NAME@@` literals instead
    # would compare the table against the engine's header comment — and §7 of that same
    # document records inaccuracies in it, so the check would be validating one
    # stale list against another and calling it agreement.
    engine = set(re.findall(r"\bmarker ([A-Z_]+)",
                            (ROOT / "update_system.sh").read_text()))
    # The Python engine emits through `markers.marker("NAME", ...)`, so its call sites
    # read differently from the Bash `marker NAME`. Scanned while both engines are in
    # the tree; the directory is absent on the branch that has only the Bash engine,
    # and then this half simply contributes nothing (ONEUP-0151).
    py_dir = ROOT / "oneup/engine"
    py_files = sorted(py_dir.glob("*.py")) if py_dir.is_dir() else []
    py_engine = set()
    for src in py_files:
        py_engine |= set(re.findall(r"\bmarker\(\s*\"([A-Z_]+)\"", src.read_text()))
    emitted = engine | py_engine
    check(not emitted - table, doc, 0, "§3",
          f"the engine emits markers this table omits: {sorted(emitted - table)}")
    check(not table - emitted, doc, 0, "§3",
          f"this table names markers the engine never emits: {sorted(table - emitted)}")
    # Two engines must emit the same marker names. Nothing else compares them now the
    # G2 differential is retired (ONEUP-0072 §7): their payloads differ by design, so
    # the frozen Bash engine is held to its marker set and no more.
    if py_files:
        check(not engine - py_engine, doc, 0, "§3",
              f"markers the Bash engine emits that the Python engine does not: "
              f"{sorted(engine - py_engine)}")
        # Named, never a blanket pass: a marker added under marker-protocol.md §5.1's
        # second exception, which the frozen `update_system.sh` deliberately never
        # learns (ONEUP-0259 §8). Anything else the Bash engine lacks still fails.
        python_only = {"PKG"}
        check(not py_engine - engine - python_only, doc, 0, "§3",
              f"markers the Python engine emits that the Bash engine does not: "
              f"{sorted(py_engine - engine - python_only)}")
    # The engine suite is what proves each marker is really produced. A marker nothing
    # asserts on is a row in the contract with no evidence behind it. Keyed on the
    # Python emitters wherever they exist — the engine the window runs since
    # ONEUP-0054 stage 9 — so a marker only the Python engine emits cannot go
    # untested unnoticed; the Bash set stands in on a branch without the package.
    tested = asserted_markers((ROOT / "tests/run-tests.sh").read_text())
    sample = ('check "a" "@@A@@|x" "$out"\n  # @@B@@\ncheck_absent "c" \\\n    "@@C@@" "$out"\n'
              'echo "  FAIL - @@D@@"\nf() { grep -v "^@@E@@"; }\nmirror.write("@@F@@|x")\n'
              'full) check "g" "@@G@@" "$out" ;;\n')
    check(asserted_markers(sample) == {"A", "G"}, doc, 0, "harness",
          "a line that asserts nothing counted as a marker's assertion, or an arm's did not")
    untested = (py_engine if py_files else engine) - tested - KNOWN_UNTESTED_MARKERS
    check(not untested, doc, 0, "§3",
          f"markers the engine emits that no engine-suite scenario asserts on: "
          f"{sorted(untested)}")


# --- the CHANGELOG's own links agree with its newest heading ---------------
def check_changelog_links() -> None:
    """`bump.py` writes three things into CHANGELOG.md — the heading, the release link and
    the [Unreleased] compare base. `local-CI.sh`'s lockstep gate reads only the heading, and
    `tests/bump-test.py` proves bump.py's behaviour against a synthetic fixture, so nothing
    checked the real file. A stale compare base is ONEUP-0033, a bug this project shipped."""
    path = ROOT / "CHANGELOG.md"
    text = path.read_text()
    newest = re.search(r"^## \[(\d+\.\d+\.\d+)\]", text, re.M)
    check(newest is not None, path, 0, "workflow §5.1",
          "no `## [x.y.z]` release heading found" if not newest else "")
    if not newest:
        return
    ver = newest.group(1)
    # The label alone would pass a link pointing at another release (ONEUP-0627).
    check(re.search(rf"^\[{re.escape(ver)}\]: \S+/v{re.escape(ver)}$", text, re.M) is not None,
          path, 0, "workflow §5.1",
          f"newest heading is {ver} but no `[{ver}]:` link reference ending in v{ver} exists "
          f"at the foot")
    base = re.search(CHANGELOG_BASE_RE, text, re.M)
    check(base is not None and base.group(1) == ver, path, 0, "workflow §5.1",
          f"[Unreleased] compare base is "
          f"{'absent' if not base else 'v' + base.group(1)}, not v{ver} (ONEUP-0033)")


def check_patterns() -> None:
    """Each rule's pattern against a bad line: one that matches nothing passes every
    document (ONEUP-0627)."""
    samples = [("STATUS", STATUS_RE.match("**Status:** Draft"), True),
               ("STATUS", STATUS_RE.match("**Status:** Done, after two loops"), False),
               ("LINENO", LINENO_RE.search("see `documentation.md:45`"), True),
               ("LINENO", LINENO_RE.search("see updater.py:12"), True),
               ("LINK", LINK_RE.findall("[a](b.md#c)") == ["b.md"], True),
               ("PATH", PATH_RE.findall("in `tests/x.py`") == ["tests/x.py"], True),
               ("MARKER", MARKER_RE.search("TODO: say why"), True),
               ("SEVERITY", SEVERITY_RE.findall("2 high, 1 low") == [("2", "high"), ("1", "low")],
                True),
               ("DISPOSITION", DISPOSITION_RE.findall("2 verified, 1 dismissed")
                == [("2", "verified"), ("1", "dismissed")], True),
               ("Q_TALLY", Q_TALLY_RE.findall("Q1 2 · Q3 1") == ["2", "1"], True),
               ("VERIFIED", VERIFIED_RE.findall("3 verified") == ["3"], True),
               ("COUNT", COUNT_RE.search("the suite has 40 tests"), True),
               ("SECTION_LIST", SECTION_LIST_RE.match("5 focus · 6 dialogs · 7 themes ·"), True),
               ("SECTION_LIST", SECTION_LIST_RE.match("The suite has 40 tests · and more."), False),
               ("CHANGELOG_BASE", re.search(CHANGELOG_BASE_RE,
                                            "[Unreleased]: u/compare/v1.2.3...HEAD"), True)]
    for name, found, wanted in samples:
        check(bool(found) == wanted, Path(__file__).resolve(), 0, "harness",
              f"{name}_RE no longer {'takes' if wanted else 'spares'} its sample line")
    head = ["## 1. Cold-eyes loop log", "", "| Loop | Date |", "| --- | --- |"]
    check(not is_loop_record(head) and is_loop_record([*head, "| 1 | x |"]),
          Path(__file__).resolve(), 0, "harness", "a table with no review rows counts as a record")


def main() -> int:
    check(is_loop_log_heading("## 9. Cold-eyes loop log")
          and not is_loop_log_heading("see the Cold-eyes loop log")
          and not is_loop_log_heading("## Loop logic"), Path(__file__).resolve(), 0, "harness",
          "the loop-log heading test takes the wrong lines")
    for fn in (check_patterns, check_headers, check_sections, check_loop_tallies,
               check_line_citations, check_counts, check_figures_agree, check_pointers,
               check_markers, check_marker_table, check_changelog_links):
        fn()
    for line in failures:
        print(f"  FAIL {line}")
    print(f"\n  Checked: {checked}   Failed: {len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
