#!/usr/bin/env python3
"""Functional test for bump.py — runs a real bump inside a throwaway copy of the
repo and asserts every version site advanced, with particular attention to the
CHANGELOG `[Unreleased]` compare-link base (the ONEUP-0033 regression: the base
was left pointing at the *previous* tag after a release).

No dependencies beyond the stdlib. Exit 0 on success, non-zero on any failure —
same contract as tests/gui-smoke.py, so local-CI.sh and GitHub CI invoke it the
same way. bump.py and the four version files other than CHANGELOG are copied
verbatim from the real checkout (so the test also guards that bump.py's regexes
still match their real formats); the CHANGELOG is a small synthetic fixture so
the assertions don't depend on the mutable real changelog. Every site is read
back after the bump — an exit code alone proves only that the regexes matched,
not that they wrote the right value.

It also checks that every other reader of the APP_VERSION line still reads the real one,
and packaging/appimage/hash-requirements.py, the other release script that
rewrites a pinned file, with PyPI replaced.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

import harness
from harness import check

ROOT = Path(__file__).resolve().parent.parent

# bump.py itself is copied only so the subprocess's ROOT resolves to the temp tree — it
# never edits itself. The other four are the real version-bearing files it rewrites
# (steps 1-5), copied verbatim so their real formats are exercised.
REAL_FILES = [
    "bump.py",
    "oneup/__init__.py",
    "packaging/rpm/oneup.spec",
    "packaging/obs/_service",
    "data/za.co.antsprojectshub.OneUp.metainfo.xml",
]

# A minimal but valid CHANGELOG: a non-empty [Unreleased] section (bump refuses
# an empty one) and a footer whose [Unreleased] compare base points at v1.2.0.
CHANGELOG_FIXTURE = """\
# Changelog

## [Unreleased]
### Added
- **A brand-new widget.**
- **Downloads finish in 50% of the time.**
- **Fixes A & <B>.**
- **A lead that wraps
  onto a second line.**

## [1.2.0] - 2026-07-22
### Added
- **Something already shipped.**

[1] A footnote — a line that starts with "[" and a digit but is not a link.

[Unreleased]: https://github.com/milnet01/OneUp/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/milnet01/OneUp/releases/tag/v1.2.0
"""

# Deliberately a version no real file already contains. bump.py PREPENDS to the RPM
# %changelog and the AppStream <releases> list, so a target that collides with a version
# already in the shipped history (1.3.0 did) makes those two read-backs match the old
# entry and pass no matter what bump.py wrote — two assertions that could never fail.
NEW = "9.9.9"


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for rel in REAL_FILES:
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, dst)
        (tmp / "CHANGELOG.md").write_text(CHANGELOG_FIXTURE)
        # An unusual mode, so a rewrite that swaps in a fresh file and drops it shows.
        (tmp / "CHANGELOG.md").chmod(0o640)

        # bump.py resolves ROOT from its own location, so running the copy makes
        # it edit the temp tree, never the real checkout.
        proc = subprocess.run(  # noqa: S603 — fixed argv, temp-tree paths.
            [sys.executable, str(tmp / "bump.py"), NEW],
            capture_output=True, text=True,
        )
        check(f"bump.py {NEW} exits 0 (stderr: {proc.stderr.strip()!r})",
              proc.returncode == 0)

        chg = (tmp / "CHANGELOG.md").read_text()
        check("a rewritten file keeps its permissions",
              (tmp / "CHANGELOG.md").stat().st_mode & 0o777 == 0o640)
        check("no temporary file is left behind",
              not list(tmp.rglob("*.bump-tmp")))
        check(f"[Unreleased] heading promoted to ## [{NEW}]",
              f"## [{NEW}] - " in chg)
        # Not just that the heading exists — that the section under it is EMPTY. A bug that
        # left the old bullets in place instead of moving them under the promoted version
        # would still satisfy a bare substring test.
        reopened = re.search(r"## \[Unreleased\]\n(.*?)(?=\n## \[)", chg, re.S)
        check("fresh EMPTY ## [Unreleased] section left for the next cycle",
              reopened is not None and not reopened.group(1).strip())
        check(f"release link [{NEW}] added",
              f"[{NEW}]: https://github.com/milnet01/OneUp/releases/tag/v{NEW}" in chg)
        # Among the link definitions, not before the first line anywhere that opens with
        # "[" and a digit — the footnote above is the trap (ONEUP-0186).
        check(f"release link [{NEW}] sits directly above the [1.2.0] link",
              f"[{NEW}]: https://github.com/milnet01/OneUp/releases/tag/v{NEW}\n"
              "[1.2.0]: https://github.com/milnet01/OneUp/releases/tag/v1.2.0" in chg)
        # The ONEUP-0033 fix: the compare base must advance to the released tag.
        check(f"[Unreleased] compare base advanced to v{NEW}",
              f"[Unreleased]: https://github.com/milnet01/OneUp/compare/v{NEW}...HEAD" in chg)
        check("stale compare base v1.2.0 no longer present",
              "compare/v1.2.0...HEAD" not in chg)

        # The other five sites. bump.py exiting 0 proves only that its regexes still
        # MATCHED each file; it cannot catch a substitution that matched and then wrote
        # the wrong value (a mis-numbered backreference, the wrong variable). Assert the
        # new version at each site, in the shape that site actually uses — a bare
        # "NEW appears somewhere in the file" would pass on the release-notes text too.
        v = re.escape(NEW)
        sites = [
            ("oneup/__init__.py", "APP_VERSION", rf'APP_VERSION = "{v}"'),
            ("packaging/rpm/oneup.spec", "Version:", rf"^Version:\s+{v}$"),
            ("packaging/rpm/oneup.spec", "%changelog stanza", rf"^\* .+ - {v}-0$"),
            ("packaging/obs/_service", "versionformat", rf'versionformat">{v}<'),
            ("packaging/obs/_service", "revision tag", rf'revision">v{v}<'),
            ("data/za.co.antsprojectshub.OneUp.metainfo.xml", "<release> entry",
             rf'<release version="{v}" date="\d{{4}}-\d{{2}}-\d{{2}}">'),
        ]
        check("ONEUP-0617: a wrapped bullet's lead reaches the release notes as one line",
              all("A lead that wraps onto a second line." in (tmp / rel).read_text()
                  for rel in ("packaging/rpm/oneup.spec",
                              "data/za.co.antsprojectshub.OneUp.metainfo.xml")))
        for rel, site, pattern in sites:
            found = re.search(pattern, (tmp / rel).read_text(), re.M) is not None
            check(f"{rel} {site}: bumped to {NEW}",
                  found)

        # AppStream is XML: a bare '&' or '<' in a release note makes the file unreadable.
        metainfo = tmp / "data/za.co.antsprojectshub.OneUp.metainfo.xml"
        try:
            # The file bump.py just wrote from this repository's own copy: trusted.
            notes = [li.text for li in ElementTree.parse(metainfo).iterfind(  # noqa: S314
                f".//release[@version='{NEW}']//li")]
        except ElementTree.ParseError as exc:
            notes = [f"unreadable: {exc}"]
        check(f"a '&' and a '<' in a release note reach the metainfo as valid XML ({notes})",
              "Fixes A & <B>." in notes)

        # '%' is the spec file's macro sigil, so a bare one in a release note breaks the
        # RPM build on OBS, unattended (ONEUP-0160). It must arrive escaped as '%%'.
        spec = (tmp / "packaging/rpm/oneup.spec").read_text()
        check("a '%' in a release note reaches the RPM %changelog escaped as '%%'",
              "- Downloads finish in 50%% of the time." in spec)

    # A version lower than (or equal to) the current one must be refused before any file
    # is touched: every site would agree, the lockstep gate would pass, and users on the
    # newer version would never be offered an update again (ONEUP-0160).
    current = re.search(r'APP_VERSION = "(\d+\.\d+\.\d+)"',
                        (ROOT / "oneup/__init__.py").read_text()).group(1)
    # bump.py is one of five readers of that line, each with a pattern of its own, so an
    # annotation or a trailing comment can pass one and be missed by another. The two shell
    # commands are run as their files spell them; the window's own reader, which needs its
    # package, is checked by tests/self-update-test.py (ONEUP-0541).
    for rel, command, wanted in (
            ("local-CI.sh", r"^v_py=\$\((grep .+ oneup/__init__\.py)\)$", current),
            (".github/workflows/release.yml", r"^\s*(grep .+ oneup/__init__\.py) \|\| \{$", "")):
        found = re.search(command, (ROOT / rel).read_text(), re.M)
        proc = subprocess.run(  # noqa: S603 — a grep line from our own tracked file.
            ["bash", "-c", found.group(1) if found else "exit 9"],  # noqa: S607
            cwd=ROOT, env={**os.environ, "ver": current}, capture_output=True, text=True)
        check(proc.returncode == 0 and proc.stdout.strip() == wanted,
              f"{rel} reads APP_VERSION {current} (exit {proc.returncode})")
    recipe = json.loads((ROOT / ".claude/bump.json").read_text())
    read = re.search(recipe["version_pattern"], (ROOT / recipe["version_source"]).read_text())
    check(read is not None and read.group(1) == current,
          f".claude/bump.json's pattern reads APP_VERSION {current}")

    # "9.9.09" is above any real version, so only the leading-zero rule refuses it
    # (SemVer 2.0.0 §2; ONEUP-0430).
    for older in ("0.0.1", current, "9.9.09"):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for rel in REAL_FILES:
                dst = tmp / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / rel, dst)
            (tmp / "CHANGELOG.md").write_text(CHANGELOG_FIXTURE)
            before = {rel: (tmp / rel).read_text() for rel in [*REAL_FILES, "CHANGELOG.md"]}
            proc = subprocess.run(  # noqa: S603 — fixed argv, temp-tree paths.
                [sys.executable, str(tmp / "bump.py"), older],
                capture_output=True, text=True)
            check(f"bump.py {older} (not above the current {current}, or not SemVer) is refused",
                  proc.returncode != 0)
            check(f"bump.py {older} leaves every file untouched",
                  all((tmp / rel).read_text() == text for rel, text in before.items()))

    # A CHANGELOG with nothing below [Unreleased] has no release link to add the new one
    # above. That is the reason to give, before any file is touched (ONEUP-0538).
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for rel in REAL_FILES:
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, dst)
        (tmp / "CHANGELOG.md").write_text(
            "# Changelog\n\n## [Unreleased]\n### Added\n- **A first thing.**\n", encoding="utf-8")
        before = {rel: (tmp / rel).read_bytes() for rel in [*REAL_FILES, "CHANGELOG.md"]}
        proc = subprocess.run(  # noqa: S603 — fixed argv, temp-tree paths.
            [sys.executable, str(tmp / "bump.py"), NEW], capture_output=True, text=True)
        check(f"an [Unreleased]-only CHANGELOG is refused for that reason "
              f"(stderr: {proc.stderr.strip()!r})",
              proc.returncode != 0 and "no earlier release link" in proc.stderr)
        check("and leaves every file untouched",
              all((tmp / rel).read_bytes() == data for rel, data in before.items()))

    # Every file is read and written as UTF-8, never as the locale's encoding, which can
    # mis-decode the CHANGELOG (ONEUP-0538). Python warns at each call that names none.
    strict = [sys.executable, "-X", "warn_default_encoding", "-W", "error::EncodingWarning"]
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for rel in REAL_FILES:
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, dst)
        (tmp / "CHANGELOG.md").write_text(CHANGELOG_FIXTURE, encoding="utf-8")
        proc = subprocess.run(  # noqa: S603 — fixed argv, temp-tree paths.
            [*strict, str(tmp / "bump.py"), NEW], capture_output=True, text=True)
        last = proc.stderr.strip().splitlines()[-1:]
        check(f"bump.py names its encoding at every file ({last})",
              proc.returncode == 0)

    # packaging/appimage/hash-requirements.py rewrites the pinned set. PyPI is replaced by
    # a made-up hash; a rename that fails must leave the old file whole (ONEUP-0538).
    pins = "# pins\nPySide6==1.0 \\\n    --hash=sha256:old\n"
    for fail_rename in (False, True):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            shutil.copy(ROOT / "packaging/appimage/hash-requirements.py", tmp / "hr.py")
            reqs = tmp / "requirements.txt"
            reqs.write_text(pins, encoding="utf-8")
            reqs.chmod(0o640)
            probe = (
                "import os, sys\n"
                "sys.dont_write_bytecode = True\n"
                f"sys.path.insert(0, {str(tmp)!r})\n"
                "import hr\n"
                "hr.hashes = lambda name, version: ['new']\n"
                "def boom(*a, **k): raise OSError('forced')\n"
                f"if {fail_rename}: os.replace = boom\n"
                "try:\n"
                "    hr.main()\n"
                "except OSError:\n"
                "    sys.exit(3)\n"
            )
            proc = subprocess.run(  # noqa: S603 — fixed argv, temp-tree paths.
                [*strict, "-c", probe], capture_output=True, text=True)
            left = sorted(p.name for p in tmp.iterdir())
            if fail_rename:
                check(f"a failed rename leaves requirements.txt as it was (exit {proc.returncode})",
                      proc.returncode == 3 and reqs.read_text(encoding="utf-8") == pins)
                check(f"and leaves no temporary file ({left})",
                      left == ["hr.py", "requirements.txt"])
            else:
                last = proc.stderr.strip().splitlines()[-1:]
                check(f"hash-requirements.py rewrites the hashes, naming its encoding ({last})",
                      proc.returncode == 0 and "--hash=sha256:new" in
                      reqs.read_text(encoding="utf-8"))
                check("the rewritten file keeps its permissions",
                      reqs.stat().st_mode & 0o777 == 0o640)

    # A rename that fails must not strand the temporary file beside the real one: the
    # next ./release.sh would refuse it as an unclean tree (ONEUP-0430). The failure is
    # forced in-process, on the temp tree's own copy of bump.py.
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shutil.copy(ROOT / "bump.py", tmp / "bump.py")
        (tmp / "f.txt").write_text("v1\n")
        probe = (
            "import os, sys\n"
            f"sys.path.insert(0, {str(tmp)!r})\n"
            "import bump\n"
            "def boom(*a, **k): raise OSError('forced')\n"
            "bump.os.replace = boom\n"
            "try:\n"
            "    bump.edit('f.txt', 'v1', 'v2')\n"
            "except OSError:\n"
            "    sys.exit(3)\n"
        )
        proc = subprocess.run(  # noqa: S603 — fixed argv, temp-tree paths.
            [sys.executable, "-c", probe], capture_output=True, text=True)
        check(f"a forced rename failure reaches the caller (exit {proc.returncode})",
              proc.returncode == 3)
        check("a failed rename leaves no temporary file",
              not list(tmp.rglob("*.bump-tmp")))
        check("a failed rename leaves the file as it was",
              (tmp / "f.txt").read_text() == "v1\n")

    print(f"\n{harness.tally()}")
    return 1 if harness.FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
