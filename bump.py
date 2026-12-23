#!/usr/bin/env python3
"""Bump OneUp to a new version across every version-bearing file at once.

Usage:  ./bump.py X.Y.Z

Edits the six lockstep sites docs/standards/workflow.md §5.1 documents —
oneup/__init__.py APP_VERSION, the RPM spec Version + %changelog, the OBS
_service versionformat + revision, the AppStream
<release>, and the CHANGELOG heading + link — and derives the spec/metainfo release
notes from the CHANGELOG's `## [Unreleased]` bullets, so that section is the single
source of truth. A new site also goes in release.sh's `bumped` files and local-CI.sh's
lockstep step. Afterwards, review `git diff` and run ./local-CI.sh (its
version-lockstep gate confirms all six agree). ./release.sh calls this for you.
"""
import datetime
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AUTHOR = "Anthony Schemel <aant.schemel@gmail.com>"
REPO = "milnet01/OneUp"


def die(msg: str):
    print(f"bump: {msg}", file=sys.stderr)
    sys.exit(1)


def edit(rel_path: str, pattern: str, repl: str, count: int = 1, flags: int = 0):
    path = ROOT / rel_path
    text = path.read_text(encoding="utf-8")
    new, n = re.subn(pattern, repl, text, count=count, flags=flags)
    if n == 0:
        die(f"no match for {pattern!r} in {rel_path} — file drifted from the expected format")
    # Written beside the file and renamed over it, so an interruption leaves the old
    # file or the new one, never an empty or half-written one (ONEUP-0186).
    # A failed write must not leave the temporary file: the next ./release.sh would refuse
    # the untracked file as an unclean tree (ONEUP-0430).
    tmp = path.with_name(path.name + ".bump-tmp")
    try:
        tmp.write_text(new, encoding="utf-8")
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main():
    # No leading zeros (SemVer 2.0.0 §2): 2.0.01 would pass the "above current" check
    # as (2, 0, 1) and ship a tag no later bump could follow (ONEUP-0430).
    # release.sh checks its argument the same way; change both.
    part = r"(0|[1-9]\d*)"
    if len(sys.argv) != 2 or not re.fullmatch(rf"{part}\.{part}\.{part}", sys.argv[1]):
        die("usage: ./bump.py X.Y.Z (no leading zeros)")
    ver = sys.argv[1]
    # Refuse anything not above the current version, before any file is touched: all six
    # sites would agree and the lockstep gate pass, while the release lists fall out of
    # newest-first order and users already on the newer version are never offered an
    # update again, since the in-app check compares against APP_VERSION (ONEUP-0160).
    init = (ROOT / "oneup/__init__.py").read_text(encoding="utf-8")
    cur = re.search(r'APP_VERSION = "(\d+\.\d+\.\d+)"', init)
    if not cur:
        die("no APP_VERSION in oneup/__init__.py — file drifted from the expected format")
    if tuple(map(int, ver.split("."))) <= tuple(map(int, cur.group(1).split("."))):
        die(f"{ver} is not above the current version {cur.group(1)}")
    today = datetime.date.today().isoformat()               # 2026-07-21
    rpmdate = datetime.date.today().strftime("%a %b %d %Y")  # Tue Jul 21 2026

    # --- the CHANGELOG [Unreleased] bullets are the single source of truth ---
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"## \[Unreleased\]\n(.*?)(?=\n## \[|\Z)", changelog, re.S)
    if not m or not m.group(1).strip():
        die("CHANGELOG.md has no non-empty '## [Unreleased]' section to release — "
            "add your changes there first.")
    # Step 6 adds this release's link above the previous one. Checked here, because by
    # then the other sites would already be written.
    if not re.search(r"^\[\d+\.\d+\.\d+\]: ", changelog, re.M):
        die("CHANGELOG.md has no earlier release link ('[X.Y.Z]: …') to add this one above")
    # Only the bold lead of each bullet is taken: the RPM changelog and AppStream notes
    # want one short line per change, not the bullet's full prose. A bullet with no
    # bold lead is left out; with none at all the notes read "Release X.Y.Z.".
    # A lead may wrap onto a second line; it comes back as one.
    items = [" ".join(it.split())
             for it in re.findall(r"^- \*\*(.+?)\*\*", m.group(1), re.M | re.S)]
    if not items:
        items = [f"Release {ver}."]
    # strip inline-code backticks for the plain-text/XML targets
    plain = [re.sub(r"`", "", it).strip() for it in items]

    # 1. the package's APP_VERSION
    edit("oneup/__init__.py", r'APP_VERSION = "\d+\.\d+\.\d+"', f'APP_VERSION = "{ver}"')

    # 2. RPM spec Version:
    edit("packaging/rpm/oneup.spec", r'^(Version:\s+)\d+\.\d+\.\d+',
         rf'\g<1>{ver}', flags=re.M)

    # 3. RPM spec %changelog — prepend a stanza
    # '%' is the spec file's macro sigil; a bare one breaks the OBS build (ONEUP-0160).
    # The "-0" is the spec's `Release: 0`; change one and the other must follow.
    stanza = f"* {rpmdate} {AUTHOR} - {ver}-0\n" + "".join(
        f"- {it.replace('%', '%%')}\n" for it in plain)
    edit("packaging/rpm/oneup.spec", r'(%changelog\n)', lambda mo: mo.group(1) + stanza)

    # 4. OBS _service versionformat + revision (revision is the git tag vX.Y.Z)
    edit("packaging/obs/_service", r'(versionformat">)\d+\.\d+\.\d+', rf'\g<1>{ver}')
    edit("packaging/obs/_service", r'(revision">)v?\d+\.\d+\.\d+', rf'\g<1>v{ver}')

    # 5. AppStream metainfo <release> — prepend a new entry
    li = "\n".join(f"          <li>{xml_escape(it)}</li>" for it in plain)
    rel = (f'<release version="{ver}" date="{today}">\n'
           f'      <description>\n'
           f'        <p>Release {ver}.</p>\n'
           f'        <ul>\n{li}\n        </ul>\n'
           f'      </description>\n'
           f'    </release>\n    ')
    edit("data/za.co.antsprojectshub.OneUp.metainfo.xml",
         r'(<releases>\n\s*)(<release)', lambda mo: mo.group(1) + rel + mo.group(2))

    # 6. CHANGELOG — promote [Unreleased] to the version (leaving a fresh empty
    #    [Unreleased] on top for the next cycle, per Keep a Changelog), add the
    #    release link, and advance the [Unreleased] compare base to the tag just
    #    cut (else it keeps pointing at the previous release, a stale range — ONEUP-0033).
    edit("CHANGELOG.md", r'## \[Unreleased\]', f'## [Unreleased]\n\n## [{ver}] - {today}')
    # Anchored to the first version LINK definition: unanchored, it matched the first
    # line anywhere opening with "[" and a digit (ONEUP-0186).
    edit("CHANGELOG.md", r'^(?=\[\d+\.\d+\.\d+\]: )',
         f'[{ver}]: https://github.com/{REPO}/releases/tag/v{ver}\n', flags=re.M)
    edit("CHANGELOG.md", r'(\[Unreleased\]: \S+/compare/)v\d+\.\d+\.\d+(\.\.\.HEAD)',
         rf'\g<1>v{ver}\g<2>')

    print(f"bump: {ver} written to all six version sites (notes from CHANGELOG [Unreleased]).")
    print("Next: review 'git diff', then './local-CI.sh' — or just run './release.sh " + ver + "'.")


if __name__ == "__main__":
    main()
