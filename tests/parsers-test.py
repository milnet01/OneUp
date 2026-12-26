#!/usr/bin/env python3
"""Table-driven tests for the pure half of the Python engine — oneup/engine/parsers.py
and the emitter predicates in oneup/engine/markers.py — for the repository-index
size reader, oneup/engine/pkgsizes.py, and for the window's
Qt-free package-details parsers, oneup/gui/package_details.py (ONEUP-0260) and
oneup/gui/flatpak_details.py (ONEUP-0365).

`docs/specs/ONEUP-0054-python-engine.md` §4.3.4: `to_bytes`, the zypper progress
wordings, the two download-size wordings, `lr` output and `lock_holder`'s text
are today reachable only through a full engine run. As pure functions they get a
table instead, which is the right shape for the stale-parser canary — the
scenario *"a transaction with no recognisable progress lines says so"* exists to
fire when zypper changes its wording under us, and it can only fire on wordings
somebody wrote down.

An input here is real captured output, quoted from `update_system.sh`'s own worked
examples and from the mocks `tests/run-tests.sh` ships, unless its row or comment
says it was built. A table invented from the docstring tests the docstring.

Stdlib-only, exit 0 on success and 1 on any failure, so it runs wherever Python
does — `local-CI.sh` and the release workflow both name it by hand, because
nothing in this project discovers tests.
"""
import contextlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

import harness
from harness import check_equal

# The repo root, so `oneup.engine` imports without an install step.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from oneup.engine import markers, parsers, pkgsizes
from oneup.gui import flatpak_details as fd
from oneup.gui import package_details as pd

# --- to_bytes ----------------------------------------------------------------
# Integer arithmetic over every fractional digit, truncating only the final byte:
# `1.3 GiB` is 1395864371 and not 1395864371.2 rounded up. The Bash engine keeps one
# digit; the Python engine no longer matches it there (ONEUP-0335).
TO_BYTES = [
    # (number, unit, bytes, why this row is here)
    ("31.0", "KiB", 31744, "the worked example in progress_filter's comment"),
    ("1.3", "GiB", 1395864371, "the Leap download-size line; truncates, never rounds"),
    ("371.4", "MiB", 389441126, "the Tumbleweed download-size line"),
    ("86.4", "MiB", 90596966, "the ONEUP-0048 slow-mirror figure"),
    ("0", "B", 0, "a definite zero is a real answer"),
    ("31", "MiB", 32505856, "no decimal point at all"),
    ("08.0", "MiB", 8388608, "zero-padded: decimal, never an invalid octal literal"),
    ("1.25", "GiB", 1342177280, "a second fractional digit counts (ONEUP-0335)"),
    ("1.75", "GiB", 1879048192, "the 2026-10-23 run's total, which read as 1.7 GiB (ONEUP-0335)"),
    ("12.5", "KB", 0, "KB passes progress_filter's regex and is NOT a unit we know"),
    ("1.9", "TiB", 0, "an unknown unit is 0, never a guess"),
    ("31.", "KiB", 0, "a trailing dot leaves no fractional digit"),
    (".5", "MiB", 0, "no whole part"),
    ("x", "MiB", 0, "not a number at all"),
]

# --- the two download-size wordings ------------------------------------------
# They disagree in BOTH directions, which is why parsers.py carries two
# functions. A single parser would change what @@SIZE@@ reports.
SIZE_TEXT = [
    ("Overall download size: 1.3 GiB. Already cached: 0 B.", "1.3 GiB"),
    ("Package download size:   371.4 MiB", "371.4 MiB"),
    ("Overall download size: 1.5 MiB. Already cached: 0 B.", "1.5 MiB"),
    ("Package download size:    86.4 MiB", "86.4 MiB"),
    ("Overall download size: 1.3 TiB. Already cached: 0 B.", "1.3 TiB"),
    ("Package download size:371.4MiB", None),
    ("Nothing to do.", None),
    ("Package install size change:", None),
    # With part of the transaction cached, the header has no number and the figure is
    # the "already in cache" row's first column (zypper src/Summary.cc, ONEUP-0223).
    ("Package download size:", None),
    ("                |     105.7 MiB  overall package size", None),
    ("      99.2 MiB  |  -    6.4 MiB  already in cache", "99.2 MiB"),
    ("Preloading: git-2.55.0-3.1.x86_64.rpm [already in cache]", None),
]

SIZE_BYTES = [
    ("Overall download size: 1.3 GiB. Already cached: 0 B.", 1395864371),
    ("Package download size:   371.4 MiB", 389441126),
    ("Package download size:371.4MiB", 389441126),
    ("Overall download size: 1.3 TiB. Already cached: 0 B.", None),
    ("  Overall download size: 1.3 GiB.", None),
    ("Package install size change:", None),
    ("Package download size:", None),
    ("                |     105.7 MiB  overall package size", None),
    ("      99.2 MiB  |  -    6.4 MiB  already in cache", 104018739),
    ("Preloading: git-2.55.0-3.1.x86_64.rpm [already in cache]", None),
]

# --- the progress wordings ---------------------------------------------------
RETRIEVING = [
    # (line, fraction, bytes)
    ("Retrieving: cpupower-lang-7.1.4-17.noarch (devel-tools) (1/77),  31.0 KiB",
     "1/77", 31744),
    ("Retrieving: kernel-default-6.9.1-1.x86_64 (repo-oss) (77/77),  86.4 MiB",
     "77/77", 90596966),
    ("Retrieving: something-1.0.noarch (12/34)", "12/34", 0),
]

INSTALLING = [
    ("( 1/77) Installing: cpupower-lang-7.1.4-17.noarch [...done]", " 1/77"),
    ("(77/77) Removing: obsolete-package-2.0.x86_64", "77/77"),
    ("( 3/10) Upgrading: libfoo-1.2.3.x86_64", " 3/10"),
]

# --- zypper lr -u ------------------------------------------------------------
# Verbatim from the "the refresh names each source and says how far through the
# list it is" scenario's zypper mock.
LR_TABLE = """#  | Alias   | Name         | Enabled | GPG Check | Refresh
---+---------+--------------+---------+-----------+--------
 1 | oss     | Main OSS     | Yes     | (r ) Yes  | Yes
 2 | games   | Games        | Yes     | (r ) Yes  | Yes
 3 | offrepo | Disabled one | No      | ----      | ----
"""

# --- /run/zypp.pid -----------------------------------------------------------
LOCK_PID = [
    ("447150\n", 447150),
    ("447150 zypper\n", 447150),
    ("", None),
    ("\n", None),
    ("not-a-pid\n", None),
    ("-1\n", None),
]

# --- the reboot reason -------------------------------------------------------
REBOOT = [
    ("kernel-default-6.9.1-1.x86_64",
     "a new kernel was installed"),
    # An NVIDIA kmp is NOT also "kernel driver modules": the module filter is
    # `grep -vi nvidia`, so the driver it already named is excluded. Read back
    # from the Bash — this table's first draft got it the other way round.
    ("nvidia-gfxG06-kmp-default-550.x86_64",
     "your NVIDIA graphics driver was installed"),
    # A NON-NVIDIA kmp beside it IS, which is the case that separates the two
    # nvidia patterns parsers.py carries.
    ("nvidia-gfxG06-550.x86_64\nvbox-kmp-default-7.0",
     "your NVIDIA graphics driver and kernel driver modules were installed"),
    ("broadcom-wl-kmp-default-6.30.x86_64",
     "kernel driver modules was installed"),
    # ONEUP-0613: the firmware package is not the driver.
    ("kernel-default-6.9.1-1.x86_64\nkernel-firmware-nvidia-20261014-1.1",
     "a new kernel was installed"),
    # A bare \r is NOT a line break to the Bash, which splits the transaction log
    # on \n alone. Python's splitlines() also breaks on \r, \v, \f and the Unicode
    # separators — and here that fabricates a reason: split in two, the vbox kmp no
    # longer has the nvidia name beside it to exclude it, so "kernel driver modules"
    # appears in a reason the Bash engine never gives (ONEUP-0152).
    ("nvidia-gfxG06-550.x86_64\rvbox-kmp-default-7.0",
     "your NVIDIA graphics driver was installed"),
    ("nvidia-gfxG06-550.x86_64\x0bvbox-kmp-default-7.0",
     "your NVIDIA graphics driver was installed"),
    ("Mesa-24.1.0-1.x86_64",
     "your graphics driver was installed"),
    ("kernel-default-6.9.1-1.x86_64\nMesa-24.1.0-1.x86_64\nvbox-kmp-default-7.0",
     "a new kernel, your graphics driver, and kernel driver modules were installed"),
    ("kernel-default-6.9.1-1.x86_64\nnvidia-compute-G06-550.x86_64",
     "a new kernel and your NVIDIA graphics driver were installed"),
    ("libfoo-1.2.3.x86_64\nbar-2.0.noarch", ""),
    ("", ""),
    # ONEUP-0422: headers are not a kernel.
    ("kernel-default-devel-6.9.1-1.1", ""),
]


# --- one package at a time (ONEUP-0259) ---------------------------------------
# Real lines from a OneUp run log of 2026-10-12, except where a row says it was
# built to break the rule it tests.
NVRA = [
    ("cpupower-lang-7.1.4-17.noarch", ("cpupower-lang", "7.1.4-17", "noarch")),
    ("ImageMagick-config-7-SUSE-7.1.2.32-2.1.noarch",
     ("ImageMagick-config-7-SUSE", "7.1.2.32-2.1", "noarch")),
    ("libgstvideo-1_0-0-32bit-1.28.8-1.1.x86_64",
     ("libgstvideo-1_0-0-32bit", "1.28.8-1.1", "x86_64")),
    ("foo-1:2.0-3.1.x86_64", ("foo", "1:2.0-3.1", "x86_64")),   # an epoch stays in the version
    ("noarch-at-all", None),
    ("onlyname.x86_64", None),
    ("", None),
]

# (lines fed in order, the states that come out) — INV-6.
PACKAGE_LINES = [
    (["(  1/320) Installing: ImageMagick-config-7-SUSE-7.1.2.32-2.1.noarch [...done]"],
     [("installed", "ImageMagick-config-7-SUSE", "7.1.2.32-2.1", 0)]),
    (["(  3/320) Installing: akonadi-contacts-26.08.2-1.1.x86_64 [..done]"],
     [("installed", "akonadi-contacts", "26.08.2-1.1", 0)]),
    (["(1/6) Removing: mariadb-12.3.2-3.1.x86_64 [...done]"],
     [("removed", "mariadb", "12.3.2-3.1", 0)]),
    # Built to break it: an action that failed is never done.
    (["(1/6) Removing: mariadb-12.3.2-3.1.x86_64 [...error]"], []),
    # A package's script splits the line; a later `done]` completes it.
    (["(117/320) Installing: xorg-x11-server-21.1.24-2.1.x86_64 [...",
      "Updating /etc/sysconfig/displaymanager ...",
      "done]"],
     [("installed", "xorg-x11-server", "21.1.24-2.1", 0)]),
    (["(153/320) Installing: gstreamer-1.28.8-1.1.x86_64 [..",
      "/usr/libexec/gstreamer-1.0/gst-ptp-helper: setting to root:root 0755 "
      '"cap_net_bind_service=ep". (missing capabilities)',
      ".done]"],
     [("installed", "gstreamer", "1.28.8-1.1", 0)]),
    # Built to break it: a cut action followed by the NEXT action never completes.
    (["(3/6) Removing: x-1-2.noarch [..",
      "(4/6) Removing: y-1-2.noarch [..done]"],
     [("removed", "y", "1-2", 0)]),
    (["Preloading: libglfw3-3.4-67.34.x86_64.rpm [done]"],
     [("downloaded", "libglfw3", "3.4-67.34", 0)]),
    (["Preloading: libglfw3-3.4-67.34.x86_64.rpm [already in cache]"],
     [("downloaded", "libglfw3", "3.4-67.34", 0)]),
    (["Preloading: libglfw3-3.4-67.34.x86_64.rpm [error]"], []),
    # A fetch ends at the pass's end (ONEUP-0335, ONEUP-0239 §4.3.1).
    (["Retrieving: akonadi-calendar-26.08.2-1.1.x86_64 (Main Repository (OSS)) "
      "(2/320),  36.3 KiB    "],
     [("downloading", "akonadi-calendar", "26.08.2-1.1", 37171),
      ("downloaded", "akonadi-calendar", "26.08.2-1.1", 0)]),
    # ONEUP-0239 INV-21: a fetch also ends at the next package's `Retrieving:` line, and
    # at the pass's first action line, so a fetched package leaves "now".
    (["Retrieving: cpupower-lang-7.1.4-17.noarch (devel-tools) (1/2),  31.0 KiB",
      "Retrieving: libcapstone5-5.0.6-18.x86_64 (devel-tools) (2/2), 1.0 MiB",
      "(1/2) Installing: cpupower-lang-7.1.4-17.noarch [..done]"],
     [("downloading", "cpupower-lang", "7.1.4-17", 31744),
      ("downloaded", "cpupower-lang", "7.1.4-17", 0),
      ("downloading", "libcapstone5", "5.0.6-18", 1048576),
      ("downloaded", "libcapstone5", "5.0.6-18", 0),
      ("installed", "cpupower-lang", "7.1.4-17", 0)]),
    # Built to break it: the file's own `Retrieving: <nvra>.rpm` line, as the suite's
    # download-only mock prints it, is the same package. Read with `.rpm` as its
    # architecture it was a second one, edition `2.0-1.1.x86_64` (ONEUP-0335).
    (["Retrieving: alpha-2.0-1.1.x86_64 (Main Repository) (1/1),  10.0 KiB",
      "Retrieving: alpha-2.0-1.1.x86_64.rpm [done]"],
     [("downloading", "alpha", "2.0-1.1", 10240),
      ("downloaded", "alpha", "2.0-1.1", 0)]),
]

# `zypper --xmlout list-updates`, shaped by /usr/share/zypper/xml/xmlout.rnc's
# `other-update`. A patch update is not a package and is left out.
UPDATE_XML = """<?xml version='1.0'?>
<stream>
<message type="info">Loading repository data...</message>
<message type="warning">Skipping repository &apos;Packman&apos; because of an error.</message>
<update-status version="0.6">
<update-list>
<update name="vlc" edition="3.0.24-1699.5.pm.3" arch="x86_64" kind="package"
 edition-old="3.0.24-1699.5.pm.1">
<summary>Graphical media player</summary><description>x</description><license/>
<source url="https://ftp.gwdg.de/pub/linux/misc/packman" alias="packman"/>
</update>
<update name="openSUSE-2026-1" edition="1" arch="noarch" kind="patch" status="needed"
 pkgmanager="false" restart="false">
<summary>p</summary><description>p</description><license/><source url="x" alias="oss"/>
</update>
<update name="bash" edition="5.3.9-1.1" arch="x86_64" kind="package">
<summary>s</summary><description>d</description><license/>
</update>
</update-list>
</update-status>
</stream>
"""

# ONEUP-0329 INV-4: a dry run's install summary, in the shape zypper 1.14.101 printed
# it on 2026-10-23 (`type`, not the schema's `kind`). One distinct package in each of
# the eight mapped elements, `-bad` failing `valid_package`; a product; `a` listed a
# second time under `to-install`; `to-change-vendor` BEFORE `to-downgrade`, holding
# `e` again and `v` of its own; `packages-to-change` reading 99. A parser counting
# `<solvable>` tags returns twelve; one taking the first listing's word calls `e` an
# upgrade. tests/run-tests.sh carries the same fixture for the count half.
CHANGE_XML = """<?xml version='1.0'?>
<stream>
<message type="info">Computing distribution upgrade...</message>
<install-summary download-size="1" space-usage-diff="0"
    packages-to-change="99" need-restart="0" need-reboot="0">
<to-upgrade>
<solvable type="package" name="a" edition="2-1" arch="x86_64" repository="oss" edition-old="1-1"/>
<solvable type="product" name="openSUSE" edition="20261023-0" arch="x86_64"
    repository="oss" edition-old="20261020-0"/>
</to-upgrade>
<to-upgrade-change-arch>
<solvable type="package" name="b" edition="2-1" arch="noarch"
    repository="oss" edition-old="1-1" arch-old="x86_64"/>
</to-upgrade-change-arch>
<to-reinstall>
<solvable type="package" name="c" edition="1-1" arch="x86_64" repository="oss" edition-old="1-1"/>
</to-reinstall>
<to-change-arch>
<solvable type="package" name="-bad" edition="1-1" arch="noarch"
    repository="oss" edition-old="1-1"/>
</to-change-arch>
<to-change-vendor>
<solvable type="package" name="e" edition="0.9-1" arch="x86_64"
    repository="oss" edition-old="1.0-1"/>
<solvable type="package" name="v" edition="2-1" arch="x86_64" repository="oss" edition-old="1-1"/>
</to-change-vendor>
<to-downgrade>
<solvable type="package" name="e" edition="0.9-1" arch="x86_64"
    repository="oss" edition-old="1.0-1"/>
</to-downgrade>
<to-downgrade-change-arch>
<solvable type="package" name="f" edition="0.9-1" arch="noarch"
    repository="oss" edition-old="1.0-1" arch-old="x86_64"/>
</to-downgrade-change-arch>
<to-install>
<solvable type="package" name="g" edition="1-1" arch="x86_64" repository="oss"/>
<solvable type="package" name="a" edition="2-1" arch="x86_64" repository="oss"/>
</to-install>
<to-remove>
<solvable type="package" name="h" edition="3-1" arch="x86_64" repository="@System"/>
</to-remove>
</install-summary>
<message type="warning">Skipping repository &apos;Packman&apos; because of an error.</message>
</stream>
"""


# --- the window's package details (oneup/gui/package_details.py) -----------
# ONEUP-0260 §4.1 and §4.3. Qt-free on purpose, so these run here. The rpm
# texts are built with the two separators the window's --qf formats use.
_E, _F = "\x1e", "\x1f"

INFO_TEXT = """Loading repository data...
Reading installed packages...


Information for package bash:
-----------------------------
Repository     : Main Repository (OSS)
Name           : bash
Version        : 5.3.20-9.1
Upstream URL   : https://www.gnu.org/software/bash/bash.html
Summary        : The GNU Bourne-Again Shell
Description    :~
    Bash is an sh-compatible command interpreter that executes commands
    read from standard input or from a file.


Information for package vlc:
----------------------------
Name           : vlc
Summary        :~
Description    :~

package 'nosuchpkg-xyz' not found.
""".replace("~", " ")   # zypper ends an empty value with a space


def details_checks() -> None:
    about = pd.parse_info(INFO_TEXT)
    check_equal("parse_info: bash's summary", about.get("bash") and about["bash"].summary,
                "The GNU Bourne-Again Shell")
    check_equal("parse_info: the description's continuation lines, joined",
                about.get("bash") and about["bash"].description,
                "Bash is an sh-compatible command interpreter that executes commands\n"
                "read from standard input or from a file.")
    check_equal("parse_info: the upstream address", about.get("bash") and about["bash"].url,
                "https://www.gnu.org/software/bash/bash.html")
    check_equal("parse_info: a block with no summary and no description has no About",
                "vlc" in about, False)
    check_equal("parse_info: a name zypper did not find has no About",
                "nosuchpkg-xyz" in about, False)

    # INV-2. The leading "-" is the case only the name pattern rejects.
    check_equal("build_info_argv keeps only valid names, after fixed options",
                pd.build_info_argv(["bash", "-rf", "a*b"]),
                ["zypper", "--no-refresh", "--non-interactive", "info", "bash"])
    check_equal("build_info_argv with nothing valid is None", pd.build_info_argv(["-x"]), None)
    check_equal("strip_epoch drops a leading N:", pd.strip_epoch("1:2.3-4"), "2.3-4")
    check_equal("strip_epoch leaves an edition with none",
                pd.strip_epoch("5.3.20-9.1"), "5.3.20-9.1")

    with tempfile.TemporaryDirectory() as root:
        d = Path(root) / "repo-oss" / "x86_64"
        d.mkdir(parents=True)
        (d / "foo-2.3-4.x86_64.rpm").write_bytes(b"")
        check_equal("find_download: an epoched edition finds the file named without it",
                    pd.find_download("foo", "1:2.3-4", root), str(d / "foo-2.3-4.x86_64.rpm"))
        check_equal("find_download: an edition holding a glob character finds nothing",
                    pd.find_download("foo", "2.*", root), None)
        check_equal("find_download: no file is None", pd.find_download("bar", "1-1", root), None)

    calls = []

    def run(argv, **_kw):
        calls.append(argv)
        raise AssertionError("rpm must not be called")

    got = pd.changelog("foo", "2.*", "installed", None, run=run)
    check_equal("changelog: an edition with '*' gives no entries and calls nothing",
                (got.entries, calls), ([], []))

    # ONEUP-0420: a failed or timed-out rpm reached the dialog as "no change notes",
    # a fact OneUp never established. Only an rpm that answered with no entries is that.
    def answered(code, text=""):
        return lambda argv, **_kw: subprocess.CompletedProcess(argv, code, text, "")

    def timed_out(argv, **_kw):
        raise subprocess.TimeoutExpired(argv, 5)

    check_equal("changelog: rpm exiting non-zero is unreadable, not 'no notes'",
                pd.changelog("foo", "2.3-4", "installed", None,
                       run=answered(1, "package foo-2.3-4 is not installed\n")).kind,
                "unreadable")
    check_equal("changelog: rpm timing out is unreadable",
                pd.changelog("foo", "2.3-4", "installed", None, run=timed_out).kind, "unreadable")
    check_equal("changelog: an rpm that answered with no entries is still 'no notes'",
                pd.changelog("foo", "2.3-4", "installed", None, run=answered(0)).kind, "no-notes")

    base = (_F.join(("bash", "5.3.20-9.1", "100", "A <a@x>", "old text")) + _E
            + "package nosuch is not installed\n"
            + _F.join(("kernel-default", "7.2.8-1.1", "50", "K <k@x>", "k old")) + _E
            + _F.join(("kernel-default", "7.2.9-1.1", "60", "K <k@x>", "k new")) + _E
            + _F.join(("libavcodec62", "1.0-1", "(none)", "(none)", "(none)")) + _E)
    olds = {"bash": "5.3.20-9.1", "kernel-default": "7.2.8-1.1", "libavcodec62": "1.0-1"}
    bl = pd.parse_baseline(base, olds)
    check_equal("parse_baseline: time, author and text", bl.get("bash"),
                pd.Entry(100, "A <a@x>", "old text"))
    check_equal("parse_baseline: a multiversion name takes the line matching its old version",
                bl.get("kernel-default"), pd.Entry(50, "K <k@x>", "k old"))
    check_equal("parse_baseline: (none) gives no entry", "libavcodec62" in bl, False)

    # INV-3. Both new entries share the baseline's date AND author; only the text
    # tells the baseline entry from the new one below it.
    new = pd.parse_entries(_F.join(("200", "A <a@x>", "newest")) + _E
                           + _F.join(("100", "A <a@x>", "same day, same author")) + _E
                           + _F.join(("100", "A <a@x>", "old text")) + _E
                           + _F.join(("90", "B <b@x>", "older")) + _E)
    entries, known = pd.new_entries(new, pd.Entry(100, "A <a@x>", "old text"))
    check_equal("new_entries: matched on time, author and text",
                ([e.text for e in entries], known), (["newest", "same day, same author"], True))
    entries, known = pd.new_entries(new, None)
    check_equal("new_entries: no baseline shows the newest, flagged unknown",
                (len(entries), known), (4, False))
    entries, known = pd.new_entries(new, pd.Entry(5, "Z", "never"))
    check_equal("new_entries: a baseline never met is the same fallback", known, False)
    many = pd.parse_entries(_E.join(_F.join((str(n), "A", f"t{n}")) for n in range(30, 0, -1)) + _E)
    check_equal("new_entries: the fallback stops at 20", len(pd.new_entries(many, None)[0]), 20)

    # ONEUP-0514: int() raises on more digits than Python's limit, 4300 by default.
    huge = "9" * 5000
    for name, call, want in (
            ("parse_entries", lambda: [e.text for e in pd.parse_entries(
                _F.join((huge, "A", "bad")) + _E + _F.join(("5", "A", "good")) + _E)], ["good"]),
            ("parse_baseline", lambda: pd.parse_baseline(
                _F.join(("bash", "5.3.20-9.1", huge, "A", "x")) + _E, olds), {})):
        try:
            got = call()
        except ValueError as exc:
            got = repr(exc)
        check_equal(f"{name}: a time of 5000 digits is no time, not a crash", got, want)


def size_checks() -> None:
    """ONEUP-0400: zero download needs the dry run to say so."""
    for text, want in (("Nothing to do.\n", True),
                       ("3 packages to remove.\n", True),
                       ("2 packages to upgrade, 1 to remove.\n", False),
                       ("1 new package to install, 3 packages to remove.\n", False),
                       ("12 packages to upgrade.\n", False),
                       ("", False)):
        check_equal(f"nothing_to_fetch({text.strip()!r})", parsers.nothing_to_fetch(text), want)


# --- a Flatpak's details (oneup/gui/flatpak_details.py) ---------------------------
# ONEUP-0260 §4.7 (ONEUP-0365). Each component copies a shape read from Flathub's
# catalogue on this machine, 2026-11-05: a translated summary beside the plain one,
# a <p>/<ul> description over indented lines, releases with and without notes, a
# runtime with no releases (org.kde.Platform), one ID listed once per branch, and
# an older ".desktop" ID.
APPSTREAM = """<?xml version="1.0" encoding="UTF-8"?>
<components version="0.8" origin="flatpak">
  <component type="desktop-application">
    <id>com.example.Chat</id>
    <name>Chat</name>
    <summary>Talk, play, hang out</summary>
    <summary xml:lang="ru">Общайся</summary>
    <description>
      <p>Chat is a place
      to talk.</p>
      <ul><li>Voice <em>and</em> video</li><li>Servers</li></ul>
    </description>
    <description xml:lang="ru"><p>Нет</p></description>
    <url type="bugtracker">https://example.com/bugs</url>
    <url type="homepage">https://example.com</url>
    <releases>
      <release timestamp="1792972800" version="1.0.167" />
      <release timestamp="1793318400" version="1.0.168">
        <description><p>Fixes the call button.</p></description>
      </release>
      <release timestamp="1792540800" version="1.0.166" />
    </releases>
    <bundle type="flatpak">app/com.example.Chat/x86_64/stable</bundle>
  </component>
  <component type="runtime">
    <id>org.example.Platform</id>
    <name>Example Platform</name>
    <summary>Shared libraries</summary>
    <bundle type="flatpak">runtime/org.example.Platform/x86_64/6.10</bundle>
  </component>
  <component type="runtime">
    <id>org.example.Base</id>
    <name>Base</name>
    <releases><release timestamp="1" version="base-25.08.19" /></releases>
  </component>
  <component type="runtime">
    <id>org.example.Base</id>
    <name>Base</name>
    <releases><release timestamp="2" version="base-26.08.4" /></releases>
  </component>
  <component type="desktop">
    <id>org.example.Old.desktop</id>
    <name>Old</name>
  </component>
  <component type="desktop-application">
    <id>org.example.Unwanted</id>
    <name>Unwanted</name>
  </component>
</components>
"""


def flatpak_checks() -> None:
    import gzip
    import os

    for name, want in (("com.discordapp.Discord", True), ("org.kde.Platform", True),
                       ("-x", False), (".hidden", False), ("a/b", False), ("", False),
                       ("../etc", False)):
        check_equal(f"flatpak valid_id({name!r})", fd.valid_id(name), want)

    with tempfile.TemporaryDirectory() as tmp:
        user, system = Path(tmp, "user"), Path(tmp, "system")
        plain = user / "appstream" / "flathub" / fd.flatpak_arch() / "active"
        plain.mkdir(parents=True)
        (plain / "appstream.xml").write_text(APPSTREAM)
        (plain / "appstream.xml.gz").write_bytes(b"not read: the plain file wins")
        zipped = system / plain.relative_to(user)
        zipped.mkdir(parents=True)
        (zipped / "appstream.xml.gz").write_bytes(gzip.compress(APPSTREAM.encode()))
        # ONEUP-0626: where the "../flathub" remote would land, so only the name check
        # keeps it out.
        landed = user / "flathub" / fd.flatpak_arch() / "active"
        landed.mkdir(parents=True)
        (landed / "appstream.xml").write_text(APPSTREAM)
        saved = {k: os.environ.get(k) for k in ("FLATPAK_USER_DIR", "FLATPAK_SYSTEM_DIR")}
        os.environ["FLATPAK_USER_DIR"], os.environ["FLATPAK_SYSTEM_DIR"] = str(user), str(system)
        try:
            files = fd.appstream_files({"flathub", "missing", "../flathub"})
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        check_equal("appstream_files: the plain file in the user installation, the gzip in "
                    "the system one, nothing for a missing or invalid remote",
                    files, [str(plain / "appstream.xml"), str(zipped / "appstream.xml.gz")])
        wanted = {"com.example.Chat", "org.example.Platform", "org.example.Base",
                  "org.example.Old", "org.example.Absent"}
        got = fd.read(files, wanted)
        check_equal("read: a gzip catalogue reads as the plain one does",
                    fd.read(files[1:], wanted), fd.read(files[:1], wanted))
        broken = Path(tmp, "broken.xml")
        broken.write_text(APPSTREAM[:APPSTREAM.index("<component type=\"runtime\">")])
        check_equal("read: a truncated catalogue keeps what it gave before failing",
                    list(fd.read([str(broken), str(Path(tmp, "absent.xml"))], wanted)),
                    ["com.example.Chat"])
        # ONEUP-0397: a corrupt deflate stream raises zlib.error, which is no OSError, and
        # one bad catalogue lost every other file's details. Byte 10 is the first deflate
        # block's header; 0x07 is the reserved block type, so the read fails every time.
        good = gzip.compress(APPSTREAM.encode())
        corrupt = Path(tmp, "corrupt.xml.gz")
        corrupt.write_bytes(good[:10] + b"\x07" + good[11:])
        try:
            kept = sorted(fd.read([str(corrupt), files[0]], wanted))
        except Exception as exc:  # noqa: BLE001 — the escape is the failure
            kept = repr(exc)
        check_equal("read: a corrupt gzip catalogue costs only its own components",
                    kept, ["com.example.Chat", "org.example.Base", "org.example.Old",
                     "org.example.Platform"])
        odd = Path(tmp, "odd.xml")
        for said, stamp in (("digits int() refuses", "²"), ("5000 digits", "9" * 5000)):
            odd.write_text('<components><component type="desktop"><id>org.example.Odd</id>'
                           f'<releases><release timestamp="{stamp}" version="1"/></releases>'
                           '</component></components>')
            try:
                stamps = [r.time for r in fd.read([str(odd)], {"org.example.Odd"})
                          ["org.example.Odd"][0].releases]
            except Exception as exc:  # noqa: BLE001 — the escape is the failure
                stamps = repr(exc)[:60]
            check_equal(f"read: a timestamp of {said} reads as none", stamps, [0])

    check_equal("read: only the wanted IDs, a .desktop suffix dropped, an absent one absent",
                sorted(got), ["com.example.Chat", "org.example.Base", "org.example.Old",
                        "org.example.Platform"])
    chat = got["com.example.Chat"][0]
    check_equal("read: the untranslated name and summary",
                (chat.name, chat.summary), ("Chat", "Talk, play, hang out"))
    check_equal("read: the description as paragraphs and bullets, inline markup kept as text",
                chat.description, "Chat is a place to talk.\n\n• Voice and video\n• Servers")
    check_equal("read: the homepage, not the first url", chat.url, "https://example.com")
    check_equal("read: releases newest first, by timestamp, whatever the file's order",
                [r.version for r in chat.releases], ["1.0.168", "1.0.167", "1.0.166"])
    check_equal("read: a release's notes, and none where it has none",
                [r.text for r in chat.releases], ["Fixes the call button.", "", ""])
    check_equal("read: one component per branch the catalogue lists",
                len(got["org.example.Base"]), 2)

    base = got["org.example.Base"]
    check_equal("choose: the branch that lists the new version",
                fd.choose(base, "base-26.08.4"), base[1])
    check_equal("choose: no branch lists it, so the first",
                fd.choose(base, "base-27"), base[0])
    check_equal("choose: no edition, so the first", fd.choose(base, ""), base[0])
    check_equal("choose: nothing to choose from", fd.choose([], "1"), None)

    check_equal("parse_installed: a version per ref, branches merged, a blank version left out",
                fd.parse_installed("com.example.Chat\t1.0.166\norg.example.Base\tbase-25.08.19\n"
                             "org.example.Base\tbase-26.08.4\nio.example.NoVersion\t\n\n"),
                {"com.example.Chat": {"1.0.166"},
                 "org.example.Base": {"base-25.08.19", "base-26.08.4"}})

    WC = fd.WhatChanged
    rel = list(chat.releases)
    for why, comp, installed, want in (
        ("two versions behind: both newer releases", chat, {"1.0.166"},
         WC("entries", rel[:2])),
        ("already on the newest: nothing new, and known", chat, {"1.0.168"},
         WC("entries", [])),
        ("the installed version is not listed: the newest few, unknown", chat, {"0.9"},
         WC("entries", rel, known=False)),
        ("installed versions never read: unknown", chat, None, WC("entries", rel, known=False)),
        ("a runtime with no releases", got["org.example.Platform"][0], {"1"}, WC("no-notes")),
        ("no component", None, {"1"}, WC("no-notes")),
    ):
        check_equal(f"what_changed: {why}", fd.what_changed(comp, installed), want)
    many = [fd.Release(str(n), n, "") for n in range(7, 0, -1)]
    check_equal("what_changed: with the installed one unknown, only the newest five",
                fd.what_changed(fd.Component("A", "", "", "", tuple(many)), None),
                WC("entries", many[:5], known=False))


def pkgsizes_checks() -> None:
    """The repository-index size reader, on indexes that are corrupt, odd or endless."""
    import gzip

    with tempfile.TemporaryDirectory() as tmp:
        # Byte 10 is the first deflate block's header; 0x07 is the reserved block type.
        good = gzip.compress(b"<metadata/>")
        corrupt = Path(tmp, "corrupt.xml.gz")
        corrupt.write_bytes(good[:10] + b"\x07" + good[11:])
        try:
            sizes = pkgsizes._scan(corrupt, {("bash", "1-1", "x86_64")}, 5.0)
        except Exception as exc:  # noqa: BLE001 — the escape is the failure
            sizes = repr(exc)
        check_equal("pkgsizes: a corrupt gzip repository index gives no sizes, and no crash",
                    sizes, {})
        # ONEUP-0425: the pattern pass decoded every match strictly, so one byte that
        # is not UTF-8 in ANY package raised UnicodeDecodeError past _read.
        block = ('<package type="rpm"><name>{}</name><arch>x86_64</arch>'
                 '<version epoch="0" ver="1" rel="1"/><size package="{}"/></package>\n')
        odd_bytes = Path(tmp, "primary.xml.gz")
        odd_bytes.write_bytes(gzip.compress(
            b"<metadata>\n" + block.format("caf\udcff", 7).encode("utf-8", "surrogateescape")
            + block.format("bash", 42).encode() + b"</metadata>\n"))
        try:
            sizes = pkgsizes._scan(odd_bytes, {("bash", "1-1", "x86_64")}, 5.0)
        except Exception as exc:  # noqa: BLE001 — the escape is the failure
            sizes = repr(exc)
        check_equal("pkgsizes: a byte that is not UTF-8 costs no other package its size",
                    sizes, {("bash", "1-1", "x86_64"): 42})

    # ONEUP-0483: with no </package> the pattern pass kept every byte and never looked at
    # the clock, and the tree pass looked only at a package's end.
    class Endless(io.RawIOBase):
        """64 MiB with no package in it, counting what is read."""
        def __init__(self, opening: bytes) -> None:
            self.opening, self.given = opening, 0

        def read(self, size: int = -1) -> bytes:
            if self.given >= 64 << 20:
                return b""
            chunk = (self.opening + b"<a/>" * (size // 4))[:size - size % 4]
            self.opening = b""
            self.given += len(chunk)
            return chunk

    keys = {("bash", "1-1", "x86_64")}
    for reader, opening in ((pkgsizes._pattern_pass, b""), (pkgsizes._tree_pass, b"<m> ")):
        stream = Endless(opening)
        sized = reader(stream, keys, float("inf"))
        check_equal(f"pkgsizes {reader.__name__}: a file whose packages never end is given up on",
                    (sized, stream.given <= 16 << 20), ({}, True))
        stream = Endless(opening)
        sized = reader(stream, keys, 0.0)
        check_equal(f"pkgsizes {reader.__name__}: past its deadline it reads nothing more",
                    (sized, stream.given), ({}, 0))


def main() -> int:
    for number, unit, want, why in TO_BYTES:
        check_equal(f"to_bytes({number!r}, {unit!r}) — {why}",
                    parsers.to_bytes(number, unit), want)

    for line, want in SIZE_TEXT:
        check_equal(f"download_size({line[:38]!r}…)", parsers.download_size(line), want)

    # ONEUP-0367: the counter alone, so a translated verb still counts.
    for line, want in (("( 7/48) Removing: libfoo-1-1.x86_64 [...done]", (7, 48)),
                       ("(48/48) Entfernen: libfoo-1-1.x86_64 [...fertig]", (48, 48)),
                       ("48 packages to remove.", None),
                       ("Retrieving: libfoo-1-1.x86_64 (528/760), 1.0 MiB", None)):
        check_equal(f"transaction_count({line[:24]!r}…)", parsers.transaction_count(line), want)

    # ONEUP-0364: a row of Flatpak's table, as the host printed it on 2026-11-04.
    for line, want in ((" 1.\t   \tcom.discordapp.Discord\tstable\tu\tflathub\t< 252.2 MB",
                        (1, "com.discordapp.Discord")),
                       ("12.\t   \torg.kde.Sdk.Locale\t6.11\tu\tflathub\t< 418.2 MB",
                        (12, "org.kde.Sdk.Locale")),
                       ("Updating 1/8…", None),
                       ("   org.freedesktop.Platform 24.08 is no longer receiving fixes.", None)):
        check_equal(f"flatpak_table_row({line[:20]!r}…)", parsers.flatpak_table_row(line), want)

    # ONEUP-0465: one row of `remote-ls --updates --columns=application,version,
    # download-size`, tab-separated as Flatpak 1.18 prints it, with the NO-BREAK SPACE
    # before the unit. An empty version stays empty; a size that is not one is 0.
    for line, want in (("com.discordapp.Discord\t1.0.171\t253.4\u00a0MB",
                        ("com.discordapp.Discord", "1.0.171", 253_400_000)),
                       ("org.freedesktop.Platform.amd.amf\t\t8.0\u00a0MB",
                        ("org.freedesktop.Platform.amd.amf", "", 8_000_000)),
                       ("org.kde.Sdk\t6.11\t1.2 GB", ("org.kde.Sdk", "6.11", 1_200_000_000)),
                       ("org.example.Tiny\tstable\t12.0\u00a0kB",
                        ("org.example.Tiny", "stable", 12_000)),
                       ("org.example.NoSize\t2", ("org.example.NoSize", "2", 0)),
                       ("org.example.Odd\t2\tlarge", ("org.example.Odd", "2", 0)),
                       ("org.example.Bare", ("org.example.Bare", "", 0)),
                       ("", None), ("\t1\t3.0 MB", None)):
        check_equal(f"flatpak_update_row({line[:30]!r})", parsers.flatpak_update_row(line), want)

    # The caller passes whole captured output, not one line: the first MATCHING
    # line wins, and lines before it must not stop the search.
    check_equal("download_size skips non-matching lines and takes the first hit",
                parsers.download_size(
                    "Loading repository data...\n"
                    "Reading installed packages...\n"
                    "Package download size:   371.4 MiB\n"
                    "Package install size change:\n"),
                "371.4 MiB")
    check_equal("download_size reads the cached-split table, header and all (ONEUP-0223)",
                parsers.download_size(
                    "12 packages to upgrade.\n"
                    "\n"
                    "Package download size:\n"
                    "                |     105.7 MiB  overall package size\n"
                    "      99.2 MiB  |  -    6.4 MiB  already in cache\n"),
                "99.2 MiB")
    check_equal("download_size takes the LAST figure on a line, as the sed's greedy .* does",
                parsers.download_size(
                    "Overall download size: 1.3 GiB. Package download size: 2.0 MiB"),
                "2.0 MiB")

    for line, want in SIZE_BYTES:
        check_equal(f"progress_total_bytes({line[:38]!r}…)",
                    parsers.progress_total_bytes(line), want)

    for line, frac, want_bytes in RETRIEVING:
        check_equal(f"retrieving_fraction({line[12:34]!r}…)",
                    parsers.retrieving_fraction(line), frac)
        check_equal(f"retrieving_bytes({line[12:34]!r}…)",
                    parsers.retrieving_bytes(line), want_bytes)

    for line, frac in INSTALLING:
        check_equal(f"install_fraction({line[:24]!r}…)", parsers.install_fraction(line), frac)

    check_equal("enabled_aliases lists both enabled repositories, in table order",
                parsers.enabled_aliases(LR_TABLE), ["oss", "games"])
    check_equal("enabled_aliases leaves out the disabled one",
                "offrepo" in parsers.enabled_aliases(LR_TABLE), False)
    check_equal("enabled_aliases on an unexpected format is empty, never wrong",
                parsers.enabled_aliases("zypper: command not found\n"), [])
    check_equal("enabled_aliases on no output at all is empty",
                parsers.enabled_aliases(""), [])
    manual = (" 1 | oss   | O | Yes | (r ) Yes | Yes | http://o/\n"
              " 2 | oneup | U | Yes | (r ) Yes | No  | http://u/\n"
              " 3 | off   | F | No  | (r ) Yes | No  | http://f/\n"
              " 4 | short | S | Yes | (r ) Yes\n")
    check_equal("manual_refresh_aliases lists an enabled repository with Refresh No, and only it",
                parsers.manual_refresh_aliases(manual), ["oneup"])
    check_equal("manual_refresh_aliases on a table with every Refresh Yes is empty",
                parsers.manual_refresh_aliases(LR_TABLE), [])

    # ONEUP-0484, verbatim from `zypper --reposd-dir … lr -u` 1.14.103: a "|" in a name
    # hid the enabled repository and switched the disabled one on.
    piped = ("# | Alias | Name         | Enabled | GPG Check | Refresh | URI\n"
             "--+-------+--------------+---------+-----------+---------+-------------------------\n"
             "1 | main  | Main | Extra | Yes     | ( p) Yes  | No      | http://example.invalid/a\n"
             "2 | off   | Off | yes    | No      | ----      | ----    | http://example.invalid/b\n"

             "3 | plain | Plain        | Yes     | ( p) Yes  | No      | http://example.invalid/c\n")
    check_equal("enabled_aliases: a | in a repository's name shifts no column",
                parsers.enabled_aliases(piped), ["main", "plain"])
    check_equal("manual_refresh_aliases: a | in a repository's name shifts no column",
                parsers.manual_refresh_aliases(piped), ["main", "plain"])

    for text, want in LOCK_PID:
        check_equal(f"lock_pid({text!r})", parsers.lock_pid(text), want)

    for log, want in REBOOT:
        check_equal(f"reboot_phrase(reboot_components("
                    f"{log.splitlines()[0][:34] if log else ''!r}…))",
                    parsers.reboot_phrase(parsers.reboot_components(log)), want)
    # The marker carries the codes, not the phrase (ONEUP-0072 §4.1).
    check_equal("reboot_components names a kernel and the NVIDIA driver as codes",
                parsers.reboot_components("kernel-default-6.9.1-1.x86_64\n"
                                    "nvidia-compute-G06-550.x86_64"),
                ["kernel-new", "graphics-driver-nvidia"])
    check_equal("reboot_components: all three, in the reason's order",
                parsers.reboot_components("kernel-default-6.9.1-1.x86_64\nMesa-24.1.0-1.x86_64\n"
                                    "vbox-kmp-default-7.0"),
                ["kernel-new", "graphics-driver-generic", "kernel-modules"])
    check_equal("reboot_components: nothing qualifying is empty",
                parsers.reboot_components("libfoo-1.2.3.x86_64"), [])
    # ONEUP-0422: headers are not a kernel; the minimal kernel is.
    check_equal("reboot_components: kernel-default-devel is not a new kernel",
                parsers.reboot_components("kernel-default-devel-6.9.1-1.1"), [])
    check_equal("reboot_components: kernel-default-base is a new kernel",
                parsers.reboot_components("kernel-default-base-6.9.1-1.1"), ["kernel-new"])

    # ONEUP-0422: the reason reads only what rpm finished installing.
    check_equal("installed_packages: installs only, never the plan or a removal",
                parsers.installed_packages(
                    "The following package is going to be REMOVED:\n  kernel-default-6.8.0-1.1\n"
                    "(1/2) Removing: kernel-default-6.8.0-1.1.x86_64 [...done]\n"
                    "(2/2) Installing: kernel-default-devel-6.9.1-1.1.noarch [...done]\n"),
                "kernel-default-devel-6.9.1-1.1")

    # A line ends at \n alone, as the live stream and the Bash read it (ONEUP-0152). Split
    # at the vertical tab, this line's tail read as an action rpm finished.
    tabbed = "Updating /etc/x\x0b(1/1) Installing: foo-1.0-1.1.x86_64 [...done]\n"
    check_equal("rpm_changed: a vertical tab does not start a line", parsers.rpm_changed(tabbed),
                False)
    check_equal("installed_packages: a vertical tab does not start a line",
                parsers.installed_packages(tabbed), "")

    # ONEUP-0422: the failure patterns read the log with package names taken out. The
    # line shapes are a real run's (2026-11-16); a download error on its line survives.
    masked = parsers.without_package_names(
        "The following 2 packages are going to be upgraded:\n"
        "  libcurl4 python3-importlib-metadata\n"
        "\n"
        "Retrieving: libcurl4-8.23.0-3.1.x86_64 (Main Repository (OSS)) (1/2), 586.6 KiB\n"
        "In cache python3-importlib-metadata-8.7.0-1.1.noarch.rpm (2/2), 50.0 KiB\n"
        'Preloading: python3-async_timeout-5.0.1-1.1.noarch.rpm [Error: "The requested '
        'URL returned error: 404", trying next mirror.]\n'
        "( 1/2) Installing: libcurl4-8.23.0-3.1.x86_64 [...done]\n"
        "Installation of python3-async_timeout-5.0.1-1.1.noarch failed:\n"
        "Error: Download (curl) error for 'https://x/': Curl error 28\n")
    check_equal("without_package_names: no package name is left to match",
                [t for t in ("libcurl4", "metadata", "async_timeout") if t in masked], [])
    check_equal("without_package_names: an error on a progress line is kept",
                "returned error: 404" in masked and "Curl error 28" in masked, True)

    for nvra, want in NVRA:
        check_equal(f"split_nvra({nvra!r})", parsers.split_nvra(nvra), want)

    for lines, want in PACKAGE_LINES:
        reader = parsers.PackageLines()
        got = [r for line in lines for r in reader.feed(line)] + reader.finish()
        check_equal(f"PackageLines({lines[0][:44]!r}… x{len(lines)})", got, want)

    listed = parsers.update_list(UPDATE_XML)
    check_equal("update_list: packages only, in zypper's order",
                [u.name for u in listed[0]] if listed else None, ["vlc", "bash"])
    check_equal("update_list: edition, old edition, arch and alias",
                listed[0][0] if listed else None,
                parsers.Update("vlc", "3.0.24-1699.5.pm.3", "3.0.24-1699.5.pm.1", "x86_64",
                               "packman"))
    check_equal("update_list: no edition-old and no source read as empty",
                (listed[0][1].old, listed[0][1].alias) if listed else None, ("", ""))
    check_equal("update_list: a message comes back unescaped, so its quotes can be matched",
                any("Skipping repository 'Packman'" in m for m in listed[1])
                if listed else None, True)
    check_equal("repo_names maps each alias to its display name",
                parsers.repo_names('<stream><repo-list>'
                             '<repo alias="download.opensuse.org-non-oss" '
                             'name="Main Repository (NON-OSS)"/>'
                             '<repo alias="devel-tools" name="devel-tools"/></repo-list></stream>'),
                {"download.opensuse.org-non-oss": "Main Repository (NON-OSS)",
                 "devel-tools": "devel-tools"})
    check_equal("repo_names on output that is not XML is empty",
                parsers.repo_names("zypper: command not found"), {})
    check_equal("update_list: output that is not well-formed is None, never a partial list",
                parsers.update_list(UPDATE_XML[:300]), None)

    # ONEUP-0329 §4.3, INV-4's parser half.
    changed = parsers.change_list(CHANGE_XML)
    check_equal("change_list: one change per (name, edition), each with its word",
                [(c.name, c.change) for c in changed[0]] if changed else None,
                [("a", "upgrade"), ("b", "upgrade"), ("c", "upgrade"), ("-bad", "upgrade"),
                 ("e", "downgrade"), ("v", "upgrade"), ("f", "downgrade"), ("g", "new"),
                 ("h", "remove")])
    check_equal("change_list: a downgrade keeps its old edition, a new package has none",
                [(c.edition, c.old) for c in changed[0] if c.name in ("e", "g")]
                if changed else None,
                [("0.9-1", "1.0-1"), ("1-1", "")])
    check_equal("change_list: a removal's old edition is its own",
                [c for c in changed[0] if c.name == "h"] if changed else None,
                [parsers.Change("h", "3-1", "3-1", "x86_64", "@System", "remove")])
    check_equal("change_list: a message comes back unescaped",
                any("Skipping repository 'Packman'" in m for m in changed[1]) if changed else None,
                True)
    check_equal("change_list: nothing to do is an empty summary and zero changes",
                parsers.change_list('<stream><install-summary packages-to-change="0">'
                              '</install-summary><message>Nothing to do.</message></stream>'),
                ([], ["Nothing to do."]))
    for why, text in (
            ("not well-formed", CHANGE_XML[:400]),
            ("no install-summary", "<stream><message>Nothing</message></stream>"),
            ("an element the table lacks",
             CHANGE_XML.replace("to-downgrade-change-arch", "to-sidegrade")),
            ("a solvable with neither type nor kind",
             CHANGE_XML.replace('type="package" name="g"', 'name="g"'))):
        check_equal(f"change_list: {why} is None, never a count", parsers.change_list(text), None)
    check_equal("change_list: the schema's kind attribute is read where type is absent",
                len(parsers.change_list(CHANGE_XML.replace('type="package"', 'kind="package"'))[0]),
                9)

    # --- the emitter (oneup/engine/markers.py) ------------------------------
    # `emit_progress` returns False when there was no counter to parse, and that
    # distinction is the whole input to the ONEUP-0046 stale-parser canary: a
    # transaction that installed packages while nothing was recognised. A pattern
    # that accepts more than the Bash does blinds the canary.
    for frac, want in (("1/77", True),
                       ("  12 / 141 ", True),
                       # `$` matches before a trailing newline; the Bash `case` does
                       # not. `\Z` is the anchor that means end-of-string.
                       ("1/77\n", False),
                       ("( 1/77", False),
                       ("x/77", False),
                       ("", False)):
        with contextlib.redirect_stdout(io.StringIO()):
            got = markers.emit_progress("system", frac, "download")
        check_equal(f"emit_progress(frac={frac!r})", got, want)

    # The two byte fields travel together, and "0" is a REAL reading ("nothing has
    # come down yet"), not an absent one. Only the empty string means absent. The
    # emitter tests the argument for emptiness rather than truth, so a caller that
    # ever passes a falsy non-string cannot silently drop both fields.
    for got_arg, tail in (("0", "|0|397410304"), ("41943040", "|41943040|397410304"),
                          ("", "")):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            markers.emit_progress("system", "1/77", "download", got_arg, "397410304")
        check_equal(f"emit_progress(got={got_arg!r}) line",
                    buf.getvalue(), f"@@PROGRESS@@|system|1|77|download{tail}\n")

    # One marker call must produce exactly one line. The payload is interpolated
    # straight into the output, so a newline reaching it fabricates a whole second
    # marker — and the window parses whatever comes out.
    for payload, folded in (("plain", "plain"), ("two\nlines", "two lines"),
                            ("carriage\rreturn", "carriage return"),
                            ("vertical\x0btab", "vertical tab")):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            markers.marker("HINT", payload)
        check_equal(f"marker(HINT, {payload!r}) emits one line",
                    buf.getvalue(), f"@@HINT@@|{folded}\n")

    details_checks()
    size_checks()
    flatpak_checks()
    pkgsizes_checks()

    print(f"\n  {harness.tally()}")
    return 1 if harness.FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
