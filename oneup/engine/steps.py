"""Run the five steps: system, flatpak, firmware, orphans, cache.

Each step owns its own trap, and the traps are the reason the bodies are not
interchangeable: flatpak counts before it updates so it can say how many;
firmware claims success only when the flash itself succeeded, because that is
what drives the reboot advice; orphans refreshes under ONEUP-0048's guard when
the system step did not, and removes only *unneeded* packages while merely
reporting orphaned ones; cache keeps the downloads when the system step failed
(ONEUP-0087). A step whose tool is absent is `skip`, never `fail`.

The per-step outcome tables below are read by the run driver's summary. They
are module state rather than a passed-around record because the Bash engine's
`RESULT`/`DETAIL`/`SECS` are, and the summary, the reboot check, the service
split and `--notify` all read them from four different places in the run.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from . import markers, parsers, pkgsizes, privilege, proc, repos, route, runstate

# Set by the download-recovery path (ONEUP-0094) to a throwaway repos.d built by
# `repos.make_cdn_reposd`. Empty means "use the system's own".
REPOSD_OVERRIDE = ""

# The human label per step key, in the run order both engines share. Also the
# closed vocabulary `_adopt_go_ahead` (in `__main__`) tests a go-ahead's steps against.
LABEL = {
    "system": "Updating system packages",
    "flatpak": "Updating Flatpak apps",
    "firmware": "Checking firmware updates",
    "orphans": "Removing leftover packages",
    "cache": "Cleaning package cache",
}

# Per-step outcome tracking for the final summary.
RESULT: dict[str, str] = {}
DETAIL: dict[str, str] = {}
SECS: dict[str, int] = {}
ERRORS = 0

# Where we are in the run. TOTAL is set by the driver once the selection is made.
STEP_INDEX = 0
TOTAL = 0
_STEP_START = 0.0

# What the system step found, read by the reboot check and the summary.
SYS_CHANGED = False
SYS_COUNT = ""      # text, as the summary tests it: "" = no count, "0" = up to date
SYS_REBOOT_PARTS: list[str] = []   # reboot-reason component codes
FW_CHANGED = False
FLATPAK_UPDATED = 0   # Flatpak apps updated; the summary and notification report it (ONEUP-0277)
ORPHANS_REMOVED = 0   # leftover packages removed; the summary reports it (ONEUP-0296)


def begin_step(key: str) -> None:
    """Announce a step: the banner, then `@@STEP_BEGIN@@`.

    The label stays on the banner, for the terminal reader, and leaves the
    marker: the window owns the wording of a step in progress (ONEUP-0072 §4.1,
    fate 1), so the marker carries only the key and the position."""
    global STEP_INDEX, _STEP_START
    STEP_INDEX += 1
    _STEP_START = time.monotonic()
    markers.out("")
    markers.out("==========================================")
    markers.out(f"  [{STEP_INDEX}/{TOTAL}] {LABEL[key]}")
    markers.out("==========================================")
    markers.marker("STEP_BEGIN", key, STEP_INDEX, TOTAL)


def end_step(key: str, status: str, code: str, detail: str = "",
             count: int | None = None) -> None:
    """Close a step: record it, count a failure, then `@@STEP_END@@` and `@@TIMING@@`.

    The marker carries a code from ONEUP-0072 §4.1's closed set, and a count for
    `installed` and `removed` — the window words the badge (ONEUP-0108). The
    English `detail` stays here, for the end-of-run summary the terminal reader
    sees. Two markers in that order, because the window reads them separately.
    """
    global ERRORS
    SECS[key] = int(time.monotonic() - _STEP_START)
    RESULT[key] = status
    DETAIL[key] = detail
    if status == "fail":
        ERRORS += 1
    markers.marker("STEP_END", key, status, code, count)
    markers.marker("TIMING", key, SECS[key])


# A per-call budget for the read-only Flatpak update counts — §4.3.2's runner,
# on a step other than the repo refresh. v1 has no budget here: `flatpak
# remote-ls --updates` reaches every configured remote, and a remote that
# accepts the connection then serves nothing hangs the step with the window
# showing an open step and no progress — the shape ONEUP-0048 measured on a
# crawling zypper mirror. The count is a best-effort figure the step already
# degrades without, so expiry can cost the detail line and never the update.
FLATPAK_QUERY_SECONDS = privilege.env_seconds("ONEUP_FLATPAK_TIMEOUT", 60.0)


class FlatpakRow(NamedTuple):
    """One pending Flatpak update. An app pending in both scopes at one version is
    one row: the counts follow the rows (ONEUP-0259 §4.3)."""

    app: str
    version: str             # "" when the remote gives none
    remote: str              # the first remote that listed it
    scopes: frozenset[str]   # "--user", "--system": every scope that listed it
    size: int = 0            # Flatpak's upper bound in bytes, 0 when not given (ONEUP-0465)


def flatpak_updates(deadline: float) -> tuple[list[FlatpakRow], list[str]]:
    """Ask each Flatpak remote for its pending updates.

    Returns one row per app and version, and the remotes that could not be asked.
    Both `--check` and the run count this way.
    """
    return FlatpakQuery(deadline).result()


class FlatpakQuery:
    """`flatpak_updates`, started now and read later, so `--check` can overlap it.

    Every remote is asked at once (ONEUP-0413): one after another, the user and
    system Flathub queries took 3.2 s on a warm cache. A caller that starts one and
    then raises must call `kill`, or the queries outlive it (security.md §2.4).
    """

    def __init__(self, deadline: float) -> None:
        # `flatpak remote-ls --updates` with no remote named abandons the WHOLE
        # listing the moment any single remote can't be summarised — and a local
        # --no-enumerate origin (what `flatpak install ./app.flatpak` leaves behind)
        # never can be. Measured: six such leftovers on one box hid a real Discord
        # update for weeks. Per-remote, one broken source costs only itself.
        self._unlisted: list[str] = []
        self._asked: list[tuple[str, str, str]] = []      # (scope, remote, options)
        for scope in ("--user", "--system"):
            rc, listing = proc.run(["flatpak", "remotes", scope, "--columns=name,options"],
                                   deadline=deadline)
            if rc != 0:
                # Its remotes could not even be listed, so none of them was asked.
                # Named as flatpak names the installation, "user" or "system"
                # (ONEUP-0400).
                self._unlisted.append(scope.removeprefix("--"))
            for entry in listing.splitlines():
                remote, _, opts = entry.partition("\t")
                if remote.strip():
                    self._asked.append((scope, remote, opts))
        self._batch = proc.BoundedBatch(
            [["flatpak", "remote-ls", "--updates", scope, remote,
              "--columns=application,version,download-size"]
             for scope, remote, _ in self._asked],
            deadline,
            # A comma locale prints "685,2 MB", which the size pattern does not read
            # (measured, Flatpak 1.18.6; ONEUP-0486).
            env={"LC_ALL": "C.UTF-8"},
        )

    def kill(self) -> None:
        """Abandon whatever is still being asked."""
        self._batch.kill()

    def result(self) -> tuple[list[FlatpakRow], list[str]]:
        """Wait for every remote, merging in the order they were listed."""
        found: dict[tuple[str, str], FlatpakRow] = {}
        unreachable: list[str] = []
        answers = list(zip(self._asked, self._batch.collect(), strict=True))
        for scope in ("--user", "--system"):
            if scope.removeprefix("--") in self._unlisted:
                unreachable.append(scope.removeprefix("--"))
            for (asked_scope, remote, opts), (rc, out) in answers:
                if asked_scope != scope:
                    continue
                if rc == 0:
                    for line in out.splitlines():
                        row = parsers.flatpak_update_row(line)
                        if row is None:
                            continue
                        key = row[:2]
                        prior = found.get(key)
                        found[key] = FlatpakRow(
                            key[0], key[1], prior.remote if prior else remote,
                            (prior.scopes if prior else frozenset()) | {scope},
                            max(row[2], prior.size if prior else 0))
                elif "no-enumerate" not in opts:
                    # A no-enumerate origin serves no listing BY DESIGN — apps
                    # installed from a local file have no remote updates to miss, so
                    # it is not a failed check. Any other remote failing means apps
                    # went uncounted.
                    unreachable.append(remote)
        return list(found.values()), unreachable


# zypper names a repository it had to set aside (exit 106) in this warning.
SKIPPED_REPO = re.compile(r"Skipping repository '([^']*)'")


class Pending(NamedTuple):
    """One pending system update, as the package model carries it (ONEUP-0259 §4.1)."""

    name: str
    old: str
    edition: str
    size: int        # download bytes; 0 = unknown
    repo: str        # the repository's display name, or its alias; "" for a removal
    change: str = "upgrade"   # upgrade | downgrade | new | remove (ONEUP-0329 §4.3)


class SystemListing(NamedTuple):
    rc: int                  # list-updates' exit status
    readable: bool           # its stdout was well-formed XML
    count: int               # every package update zypper listed
    rows: list[Pending]      # those whose name passes `valid_package`, in zypper's order
    skipped: list[str]       # repositories zypper said it set aside
    exact: bool = False      # the update's own dry run answered (ONEUP-0329 §4.2)
    why: str = ""            # when it did not, why, for the terminal line


def system_updates(sizes: bool) -> SystemListing:
    """The pending system updates, read without root. `--check` and the run share it.

    stdout is the XML and is parsed alone, so a warning on stderr cannot make it
    ill-formed; the skipped-repository warning is searched for in stderr and in
    the parsed `<message>` text, because which of the two carries it in XML mode
    has not been measured (ONEUP-0259 §4.3).
    """
    rc, out, err = proc.run_apart(
        ["zypper", "--xmlout", "--no-refresh", "--non-interactive", "list-updates"],
        env={"LC_ALL": "C"},     # keeps zypper's English, which SKIPPED_REPO matches
    )
    listed = parsers.update_list(out)
    texts = [err, *(listed[1] if listed else [])]
    skipped = sorted(set(SKIPPED_REPO.findall("\n".join(texts))))
    if listed is None:
        return SystemListing(rc, False, 0, [], skipped)
    updates = listed[0]
    found = (pkgsizes.download_sizes(
        [(u.alias, u.name, u.edition, u.arch) for u in updates],
        pkgsizes.SIZE_LOOKUP_SECONDS) if sizes else {})
    names = parsers.repo_names(proc.run(["zypper", "--xmlout", "repos"])[1]) if updates else {}
    rows = [Pending(u.name, u.old, u.edition,
                    found.get((u.alias, u.name, u.edition, u.arch), 0),
                    names.get(u.alias) or u.alias)
            for u in updates if valid_package(u.name)]
    return SystemListing(rc, True, len(updates), rows, skipped)


def _flatpak_pass(phase: str, rows: list[FlatpakRow]
                  ) -> tuple[Callable[[str], None], Callable[[], None]]:
    """Name a Flatpak pass now; return the reader that sends its progress, and its end.

    `phase` is `user` or `system` (ONEUP-0239 §4.1.4). The pass opens with a count
    of 0 of 0, before Flatpak prints anything; then each new count Flatpak prints is
    sent once, though Flatpak repeats it at every percentage step.

    Flatpak numbers its refs in a table first, and `Updating N/M…` starts ref N, so
    a listed app is `downloading` from its start and `downloaded` once the next ref
    starts or the pass ends (ONEUP-0364). A ref nobody listed names no app.

    A count carries no bytes: Flatpak prints only each ref's upper bound and a
    percentage, and an estimate from them ran far ahead of the real download
    (ONEUP-0465). Each app's bound rides on its queued line instead.
    """
    markers.marker("PROGRESS", "flatpak", 0, 0, phase)
    listed = {row.app: row for row in rows}
    refs: dict[int, str] = {}
    last: tuple[int, int] | None = None
    current: FlatpakRow | None = None

    def end() -> None:
        nonlocal current
        if current is not None:
            markers.marker("PKG", "flatpak", "downloaded", current.app, current.version)
            current = None

    def read(line: str) -> None:
        nonlocal last, current
        row = parsers.flatpak_table_row(line)
        if row is not None:
            refs[row[0]] = row[1]
            return
        count = parsers.flatpak_count(line)
        if count is None or count == last:
            return
        last = count
        end()
        current = listed.get(refs.get(count[0], ""))
        # The app before the count: the window counts started apps when it
        # redraws on PROGRESS.
        if current is not None:
            markers.marker("PKG", "flatpak", "downloading", current.app, current.version, 0)
        markers.marker("PROGRESS", "flatpak", count[0], count[1], phase)
    return read, end


def run_flatpak() -> None:
    """Update Flatpak apps in both scopes, then drop unused runtimes."""
    global FLATPAK_UPDATED
    begin_step("flatpak")
    if not _have("flatpak"):
        markers.out("Flatpak is not installed. Skipping.")
        end_step("flatpak", "skip", "not-installed", "not installed")
        return
    ok = True
    # Count what will update FIRST — the same read-only query `--check` uses — so
    # the detail can say how many apps were updated rather than just "done".
    listed, unasked = flatpak_updates(deadline=FLATPAK_QUERY_SECONDS)
    rows = [row for row in listed if valid_package(row.app)]
    count = len(rows)
    for row in rows:
        markers.marker("PKG", "flatpak", "queued", row.app, row.version, row.size, "",
                       row.remote)
    succeeded: set[str] = set()
    confirmed: set[str] = set()

    def confirm() -> None:
        # The exit status is the only per-scope evidence there is, so an app is
        # installed only when EVERY scope that listed it succeeded (ONEUP-0259
        # INV-12) — said after each pass, so a user-only app need not wait for the
        # system pass (ONEUP-0364).
        for row in rows:
            if row.app not in confirmed and row.scopes <= succeeded:
                confirmed.add(row.app)
                markers.marker("PKG", "flatpak", "installed", row.app, row.version)

    read, end = _flatpak_pass("user", rows)
    if proc.run(["flatpak", "update", "--user", "-y"], stream=True, on_line=read)[0] == 0:
        succeeded.add("--user")
    else:
        ok = False
    end()
    confirm()
    read, end = _flatpak_pass("system", rows)
    if privilege.root("flatpak-system-update", stream=True, on_line=read)[0] == 0:
        succeeded.add("--system")
    else:
        ok = False
    end()
    confirm()
    markers.out("Cleaning up unused Flatpak runtimes...")
    # Named, but never counted: the window says only that runtimes are being removed.
    markers.marker("PROGRESS", "flatpak", 0, 0, "unused")
    cleaned = [
        proc.run(["flatpak", "uninstall", "--user", "--unused", "-y"], stream=True)[0],
        privilege.root("flatpak-system-unused", stream=True)[0],
    ]
    if ok and any(cleaned):
        # Fails no step: the apps are updated, and the next run tries again (ONEUP-0485).
        markers.hint("flatpak-cleanup-failed",
                     say="OneUp could not remove the Flatpak runtimes no app needs any more. "
                         "Your apps are not affected. The log has the reason; the next "
                         "update tries again.")
    if not ok:
        markers.hint("flatpak-failed",
                     say="One or more Flatpak apps could not be updated. "
                         "The log has the reason; run the update again.")
        end_step("flatpak", "fail", "failed", "a flatpak update failed")
    elif count > 0:
        FLATPAK_UPDATED = count
        end_step("flatpak", "ok", "installed", f"{count} app(s) updated", count)
    elif unasked:
        # A source that could not be asked may have had updates, and the update
        # above may have installed them: finished, but not "up to date" (ONEUP-0400).
        end_step("flatpak", "ok", "done", "finished; some sources could not be counted")
    else:
        end_step("flatpak", "ok", "up-to-date", "up to date")


def run_firmware() -> None:
    """Refresh fwupd's metadata, then flash whatever it offers.

    fwupd elevates through polkit on its own, so nothing here is under `sudo`.
    """
    global FW_CHANGED
    begin_step("firmware")
    if not _have("fwupdmgr"):
        markers.out("fwupd is not installed. Skipping.")
        end_step("firmware", "skip", "not-installed", "not installed")
        return
    # Every fwupdmgr call reads no input: with a keyboard it may stop to ask a
    # question (old metadata, an unreported upload) that nobody sees (ONEUP-0222).
    # refresh exits 0 when it downloaded the list, and 2 on fwupd versions that
    # report an already-current list as "nothing to do".
    refresh_rc, _ = proc.run(["fwupdmgr", "refresh"], stream=True, no_input=True)
    # fwupdmgr(1) EXIT STATUS: 0 = ran and found something, 2 = ran with no actions,
    # 1/3 = it could not answer. Treating every non-zero as "nothing to do" tells a
    # user their firmware is current when we never managed to ask.
    fw_rc, _ = proc.run(["fwupdmgr", "get-updates"], no_input=True)
    if fw_rc == 2 and refresh_rc not in (0, 2):
        # get-updates answered from the last-downloaded list, not today's.
        markers.out("No firmware updates in the last firmware list downloaded "
                    "(couldn't refresh it).")
        markers.hint("firmware-list-stale", say=(
            "Couldn't download the latest firmware list, so the firmware check used "
            "the last one downloaded. Check your internet connection, then retry."))
        end_step("firmware", "ok", "up-to-date", "up to date as of the last check")
        return
    if fw_rc == 2:
        markers.out("No firmware updates available.")
        end_step("firmware", "ok", "up-to-date", "up to date")
        return
    if fw_rc != 0:
        markers.out(f"Couldn't ask fwupd about firmware updates (exit {fw_rc}).")
        markers.hint("firmware-check-failed",
                     say="OneUp could not ask the firmware service about updates. "
                         "The log has the reason; run the update again later.")
        end_step("firmware", "fail", "failed", "couldn't check for firmware updates")
        return
    # Claim success only if the flash itself succeeded: a failed update must not
    # report "applied", because that is what advises the reboot.
    # --no-reboot-check: -y may answer fwupd's own "Restart now?" with yes and reboot
    # before the later steps and the summary. The summary advises the restart instead
    # (ONEUP-0391).
    if proc.run(["fwupdmgr", "update", "-y", "--no-reboot-check"],
                stream=True, no_input=True)[0] == 0:
        FW_CHANGED = True
        end_step("firmware", "ok", "updated", "updates applied")
    else:
        markers.hint("firmware-failed", say="A firmware update failed. The log has the reason.")
        end_step("firmware", "fail", "failed", "firmware update failed")


# A package name, for the same reason `repos.valid_alias` exists: this column is
# parsed out of zypper's own table — one of the untrusted sources security.md §4
# names — and the result is handed to a ROOT `zypper remove`. The leading class
# excludes `-`, so a spliced field can never be read as an option.
_PACKAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")


def valid_package(name: str) -> bool:
    """Is this safe to pass to a privileged `zypper remove`?"""
    return bool(_PACKAGE.fullmatch(name))


def package_column(text: str) -> list[str] | None:
    """The name column of a `zypper packages` table: field 3 of each row.

    Public because the root service relies on it too: `orphans-remove` accepts only names
    this returns from a fresh list (ONEUP-0249 INV-7), so returning None for a table it
    cannot read whole is a security check there, not only a parse.

    Rows start after the `---+---` line under the heading. zypper prints progress
    lines on stdout before the table, so a fixed line count lands on the heading
    and reads its "Name" as a package (ONEUP-0226).

    Returns None when any row fails the shape test — fail closed, per security.md
    §4.2. Dropping the bad row and removing the rest would be a clean-up-and-
    continue on the argv of a root package removal, which §4.4 forbids.

    Also None when a table appears with no `---+` line: a layout this does not know,
    which "no rows" would report as nothing to remove (ONEUP-0420).
    """
    lines = text.splitlines()
    if not any(re.match(r"-+\+", line) for line in lines) and any("|" in line for line in lines):
        markers.err("Refusing zypper's package table: its layout is not the one OneUp reads.")
        return None
    names = []
    rows = False
    for line in lines:
        if re.match(r"-+\+", line):
            rows = True
            continue
        if not rows:
            continue
        fields = line.split("|")
        if len(fields) < 3:
            continue
        name = fields[2].replace(" ", "")
        if not name:
            continue
        if not valid_package(name):
            markers.err(f"Refusing unsafe package name from zypper's table: {name!r}")
            return None
        names.append(name)
    return names


def _keep_multiversion(names: list[str]) -> list[str] | None:
    """`names` less any installed in more than one version, which are kept.

    The removal is by bare name, and `zypper remove <name>` takes EVERY installed
    version: one old multiversion kernel listed as unneeded would remove them all,
    the running one included (ONEUP-0401). One `rpm -q` prints a line per installed
    version, so a name it prints twice is one to keep.

    Returns None when rpm is missing or the query fails — fail closed (security.md
    §4.2). A failed query prints nothing, which reads as "no name twice" (ONEUP-0420).
    """
    if not names:
        return names
    if not shutil.which("rpm"):
        markers.out("Couldn't check installed versions: rpm was not found.")
        return None
    rc, out = proc.run(["rpm", "-q", "--qf", "%{NAME}\n", "--", *names])
    if rc != 0:
        markers.out(f"Couldn't check installed versions (rpm exit {rc}).")
        return None
    seen = out.split("\n")
    multi = [n for n in names if seen.count(n) > 1]
    for name in multi:
        markers.out(f"  Kept {name}: more than one version is installed, and removing it "
                    "by name would remove every version.")
    return [n for n in names if n not in multi]


def run_orphans(opts) -> None:
    """Remove packages nothing needs any more; merely REPORT orphaned ones.

    Orphaned packages — installed but provided by no active repository — are
    often software the user installed by hand, so they are never auto-removed.
    """
    global ORPHANS_REMOVED
    begin_step("orphans")
    # zypper auto-refreshes stale metadata before it will answer a `packages`
    # query. With the system step deselected that fetch would happen inside the
    # capture below, losing both of ONEUP-0048's defences at once: its output
    # goes to a variable instead of the log pane, and it runs outside the
    # per-source budget, so a crawling mirror hangs the run showing nothing.
    if not repos.REPOS_REFRESHED:
        repos.refresh_repos(import_keys=opts.import_keys)
    if proc.stop_pending():
        # refresh_repos returns between sources on a stop, and nothing has been
        # removed yet — the same free boundary the system step stops at.
        end_step("orphans", "skip", "skipped", "stopped before removing anything")
        return
    # --no-refresh on both queries: the refresh above is the only one allowed,
    # because it is the only one the user can see and the run can escape from.
    # The status is checked, not discarded: a query that failed returns no rows,
    # which is byte-identical to a clean machine, so an unchecked call reports
    # "nothing to remove" for a step that never managed to look.
    rc, raw = privilege.root("orphans-unneeded")
    if rc != 0:
        markers.out(f"Couldn't list leftover dependency packages (zypper exit {rc}).")
        markers.hint("orphans-list-failed",
                     say="OneUp could not list the leftover packages, so it removed none. "
                         "The log has the reason.")
        end_step("orphans", "fail", "failed", "couldn't list leftover packages")
        return
    unneeded = package_column(raw)
    if unneeded is None:
        markers.hint("orphans-unreadable",
                     say="OneUp could not read the list of leftover packages, so it removed none. "
                         "The log has the reason.")
        end_step("orphans", "fail", "failed", "unreadable package name in zypper's output")
        return
    unneeded = _keep_multiversion(unneeded)
    if unneeded is None:
        markers.hint("orphans-versions-unknown",
                     say="OneUp could not check which leftover packages have more than one "
                         "version installed, so it removed none. The log has the reason.")
        end_step("orphans", "fail", "failed", "couldn't check installed versions")
        return
    if unneeded:
        markers.out(f"Removing {len(unneeded)} leftover dependency package(s):")
        for name in unneeded:
            markers.out(f"  - {name}")
        # `--clean-deps` also takes what only these needed, so zypper's own counter is
        # the real total (ONEUP-0367); the list stands in where it printed none. The
        # same counter is the step's progress (ONEUP-0366), opened before zypper
        # prints, because it resolves the dependencies first.
        total = [len(unneeded)]
        markers.marker("PROGRESS", "orphans", 0, 0, "remove")

        def read(line: str) -> None:
            count = parsers.transaction_count(line)
            if count is not None:
                total[0] = count[1]
                markers.marker("PROGRESS", "orphans", count[0], count[1], "remove")
        rc, _ = privilege.root("orphans-remove", {"names": unneeded}, stream=True,
                               on_line=read)
        if rc == 0:
            ORPHANS_REMOVED = total[0]
            end_step("orphans", "ok", "removed", f"removed {total[0]} package(s)",
                     total[0])
        else:
            markers.hint("orphans-remove-failed",
                         say="The leftover packages could not be removed. "
                             "The log has the reason.")
            end_step("orphans", "fail", "failed", "removal failed")
    else:
        markers.out("No leftover dependency packages to remove.")
        end_step("orphans", "ok", "up-to-date", "nothing to remove")
    _, raw = privilege.root("orphans-orphaned")
    # Report-only, and nothing here reaches a privileged argv — so an unreadable
    # name is not fatal for this half; it just means the count cannot be stated.
    orphaned = len(package_column(raw) or [])
    if orphaned > 0:
        markers.out("")
        markers.out(f"Note: {orphaned} package(s) have no active repository (possibly")
        markers.out("installed by hand). Left in place — review with:  zypper packages --orphaned")


def run_cache() -> None:
    """Clear the downloaded-package cache — unless the system step failed.

    A failed system step almost always failed part-way through the DOWNLOAD, so
    the cache holds most of what the retry needs; clearing it turns one flaky
    mirror into a full re-download (ONEUP-0087).

    Deliberately NOT `clean --all`, which also wipes the repository METADATA
    cache: the rootless `--check` reads that metadata and cannot rebuild it, so
    wiping it made the next check answer "up to date" whatever was waiting
    (ONEUP-0056).
    """
    begin_step("cache")
    # Only a download that BEGAN left anything to keep: a failure in dependency solving
    # fetched nothing, so the cache is cleaned as normal and nothing is said about
    # keeping it (ONEUP-0228, the user's rule 2026-10-02).
    if RESULT.get("system") == "fail" and SYS_DOWNLOAD_BEGAN:
        note = ("Kept the already-downloaded packages, so retrying the update doesn't "
                "fetch them all over again.")
        markers.out(f"  {note}")
        markers.hint("downloads-kept")
        end_step("cache", "skip", "skipped", "kept the downloads for a retry")
        return
    before = _cache_bytes()
    if privilege.root("cache-clean", stream=True)[0] != 0:
        markers.hint("cache-clean-failed",
                     say="The package cache could not be cleaned. "
                         "The log has the reason.")
        end_step("cache", "fail", "failed", "clean failed")
        return
    end_step("cache", "ok", "done")
    after = _cache_bytes()
    # Only report a genuine reclamation, so the window never shows "Reclaimed 0B".
    if before is None or after is None or before <= after:
        return
    freed = human_bytes(before - after)
    markers.out(f"  Reclaimed {freed} from the package cache.")
    markers.marker("FREED", "cache", freed)


def _cache_bytes() -> int | None:
    """`du -sB1 /var/cache/zypp`'s figure, or None when it could not be read."""
    if privilege.CACHE_DU_ARGV is None:
        return None
    _, out = privilege.root("cache-size")
    first = out.split(maxsplit=1)
    if not first or not first[0].isdecimal():
        return None
    return int(first[0])


def human_bytes(count: int) -> str:
    """`numfmt --to=iec`, with the Bash's own fallback to a bare byte figure."""
    rc, out = proc.run(["numfmt", "--to=iec", str(count)])
    if rc == 0 and out.strip():
        return out.strip()
    return f"{count}B"


def system_changes(sizes: bool) -> SystemListing:
    """What the update will really change, for `--check` (ONEUP-0329 §4.2).

    On the service route the service runs the update's own transaction as a dry
    run, so the count holds new and removed packages too. Anywhere that cannot
    happen, the rootless `system_updates` answers, `exact` false and `why` saying
    why. Never through `privilege`: its `auto` route falls back to sudo, and a
    check must never ask for a password.
    """
    if runstate.run_state_holder() is not None:
        # A run's root operations must not meet a refresh as root between them.
        return system_updates(sizes)._replace(why="an update is running")
    if route.engine_route(os.environ) != route.SERVICE:
        return system_updates(sizes)._replace(why="needs the system service")
    from . import service_client
    try:
        try:
            # Never a password box, whatever ONEUP_NONINTERACTIVE says (§4.2 step 2).
            service_client.open_session(interactive=False, import_keys=False)
            # The dry run's own refresh passes over a repository whose autorefresh is
            # off, as OBS's .repo files leave it; the update refreshes each by name, so
            # the check does too (ONEUP-0466). A failed refresh leaves that repository's
            # cached list, which the dry run then reads as it would have.
            for alias in repos.enabled_repo_aliases(manual_refresh=True):
                service_client.run("repo-refresh", {"alias": alias, "import_keys": False,
                                                    "budget": repos.REFRESH_BUDGET},
                                   merge_stderr=True).wait()
            job = service_client.run("check-dry-run", {}, merge_stderr=False)
            out = job.read()
            rc = job.wait()
        finally:
            service_client.close()
    except service_client.Unreachable:
        return system_updates(sizes)._replace(why="the system service did not answer")
    except service_client.Refused as exc:
        return system_updates(sizes)._replace(
            why=f"the system service refused the check ({exc.code} {exc.reason})".strip())
    listing = _dry_run_listing(rc, out, sizes)
    return system_updates(sizes)._replace(why=listing) if isinstance(listing, str) else listing


def planned_changes() -> SystemListing:
    """The run's own list, sizes included: its transaction's dry run, as root.

    Asked after the refresh, so the header counts what the run will change from the
    first line, removals and new packages too (ONEUP-0335 (d)). Where the dry run
    cannot answer, the rootless list, as before; the transaction's own lines then
    add what it lacks.
    """
    rc, out = privilege.root("plan-dry-run", {}, merge_stderr=False)
    listing = _dry_run_listing(rc, out, sizes=True)
    if isinstance(listing, str):
        markers.out(f"  Package list: zypper's update list, which may grow during the run "
                    f"({listing})")
        return system_updates(sizes=True)
    return listing


def _dry_run_listing(rc: int, out: str, sizes: bool) -> SystemListing | str:
    """A dry run's exit and XML as the listing, or why they could not be read."""
    if not zypper_ok(rc):
        return f"the dry run exited {rc}"
    listed = parsers.change_list(out)
    if listed is None:
        return "the dry run's summary could not be read"
    changes, messages = listed
    names = parsers.repo_names(proc.run(["zypper", "--xmlout", "repos"])[1]) if changes else {}
    where = {c: ("", "") if c.change == "remove" else _repo_of(c.repo, names)
             for c in changes}
    found = (pkgsizes.download_sizes(
        [(where[c][0], c.name, c.edition, c.arch) for c in changes if where[c][0]],
        pkgsizes.SIZE_LOOKUP_SECONDS) if sizes else {})
    rows = [Pending(c.name, c.old, c.edition,
                    found.get((where[c][0], c.name, c.edition, c.arch), 0),
                    where[c][1], c.change)
            for c in changes if valid_package(c.name)]
    skipped = sorted(set(SKIPPED_REPO.findall("\n".join(messages))))
    # Only 106 passes through: `actions._check_system` reads any non-zero `rc` as
    # "couldn't read the sources", and the other dry-run exits that reach here
    # (`zypper_ok`) are informational.
    return SystemListing(106 if rc == 106 else 0, True, len(changes), rows, skipped,
                         exact=True)


def _repo_of(value: str, names: dict[str, str]) -> tuple[str, str]:
    """(alias, shown name) for a dry run's `repository` value (ONEUP-0329 §4.4).

    Measured on zypper 1.14.101 it is the alias; a display name naming exactly one
    repository resolves too. Otherwise no alias, so no size, and the value as shown.
    """
    if value in names:
        return value, names[value] or value
    aliases = [alias for alias, name in names.items() if name == value]
    return (aliases[0], value) if len(aliases) == 1 else ("", value)


def _have(binary: str) -> bool:
    """`command -v`: is this tool on PATH? A missing one is a skip, never a fail."""
    return shutil.which(binary) is not None


def system_txn_argv(reposd_dir: str | None = None) -> list[str]:
    """The system transaction's argv, without `--dry-run`.

    BOTH arms take `--reposd-dir`, or download recovery would be a no-op on Leap
    while working on Tumbleweed — a retry byte-identical to the attempt that just
    failed (ONEUP-0094 §4.3). `reposd_dir` is the root operation table's: it
    names the directory outright, where None reads `REPOSD_OVERRIDE`.
    """
    if reposd_dir is None:
        reposd_dir = REPOSD_OVERRIDE
    reposd = ["--reposd-dir", reposd_dir] if reposd_dir else []
    if _is_leap():
        return ["zypper", "--non-interactive", *reposd, "update"]
    # Tumbleweed: --allow-vendor-change lets Packman codec packages update
    # cleanly; without it the upgrade stalls on vendor conflicts.
    return ["zypper", "--non-interactive", *reposd, "dup", "--allow-vendor-change"]


def _is_leap() -> bool:
    """Same test as the Bash: `grep -q Leap /etc/os-release`, absent file = no."""
    try:
        return "Leap" in Path("/etc/os-release").read_text(errors="replace")
    except OSError:
        return False


def finish_by_hand_hint() -> tuple[str, str]:
    """The hint-code suffix and the command a user types to finish the update by hand:
    `update` on Leap, `dup` on Tumbleweed, as `system_txn_argv` runs them."""
    return ("-leap", "sudo zypper update") if _is_leap() else ("", "sudo zypper dup")


# How often the download pass's root-side wrapper looks for a stop request. Checked once,
# here, for both routes: the sudo route passed the raw text to the root `sleep`
# (ONEUP-0419). `_STOP_POLL_ARG` is that argv word, `2` rather than `2.0`.
STOP_POLL_SECONDS = privilege.env_seconds("ONEUP_STOP_POLL_SECONDS", 2.0)
_STOP_POLL_ARG = f"{STOP_POLL_SECONDS:g}"
# More than this failing at once is systemic — a network or system problem, not
# one bad source — so we do not silently set them all aside.
MAX_SKIP_REPOS = 2

# The user stopped during or just after the download: the third safe boundary.
SYS_STOPPED = False
# The commit failed AFTER rpm had changed a package, so the system is part-updated:
# the run ends after this step, advising no reboot and no service restart
# (`docs/standards/testing.md` §5 item 2, ONEUP-0330).
SYS_PARTIAL = False
# The download pass's status. 143 (128+SIGTERM) is the wrapper reporting a stop,
# which is what tells "stopped" from "failed".
SYS_DL_RC = 0
# Recovery was ATTEMPTED this run, and separately how its download pass ended. The
# failure hint keys on DL_RETRY_FAILED, which each transaction attempt starts afresh:
# kept from the first, it told a system the auto-skip retry had part-updated that
# nothing was installed (ONEUP-0480). DL_RECOVERED holds for the run, for the note.
DL_RECOVERY_TRIED = False
DL_RETRY_FAILED = False
DL_RECOVERED = False
# The commit exited 107: everything is installed, but a package's script failed.
SYS_SCRIPT_FAILED = False

_SYS_LOG: Path | None = None
_SYS_LOG_FIRST: Path | None = None
# Where in the transaction log an exit-103 rerun's output begins, or None with no
# rerun. Each run prints its own plan, so the updated count adds the two (ONEUP-0446).
_RERUN_AT: int | None = None
# Some package started downloading in the system step, so the cache may hold what a
# retry needs (ONEUP-0228). Set after each download pass, because the next one truncates
# the log it is read from (ONEUP-0480); read by run_cache.
SYS_DOWNLOAD_BEGAN = False
_CDN_REPOSD_DIR = ""

# The unprivileged engine cannot signal a root child (`security.md` §2.2), so a
# root-side wrapper owns zypper and signals its OWN child. This is the inline
# route, used when no ONEUP-0023 guard is installed; the guard route runs the
# installed file instead. The two texts differ — the guard pins its own
# interpreter and zypper, and shifts 4 where this shifts 3 — so never feed one
# into the other's call. The stop-and-reap loop is the same in both and is not
# shared: the guard's text is compared byte for byte, so a change there is a
# re-grant for every passwordless user (`security.md` §5.7). A fix to this loop is
# owed there too, and vice versa: `actions.download_guard_src`.
_STOP_WRAPPER = '''
stop_file="$1"; run_state="$2"; poll="$3"; shift 3
"$@" --download-only &
z=$!
# A signal to this wrapper alone must not leave its zypper running (ONEUP-0429).
reap() { kill -TERM "$z" 2>/dev/null; wait "$z"; exit 143; }
trap reap INT TERM HUP
while kill -0 "$z" 2>/dev/null; do
    # Same staleness rule as stop_pending: a request older than run.state is a
    # leftover. Re-implemented because a shell function cannot cross sudo.
    if [[ -e "$stop_file" && -e "$run_state" && "$stop_file" -nt "$run_state" ]]; then
        kill -TERM "$z" 2>/dev/null
        break
    fi
    sleep "$poll"
done
wait "$z"        # never exit without reaping — an unreaped root child is the
exit $?          # ONEUP-0041 orphan shape, one level down
'''


# zypper(8), EXIT CODES: 103 = run it again, 106 = a repository was skipped, 107 = all
# installed, but a package's %post script failed.
_RESTART_NEEDED, REPO_SKIPPED, _SCRIPT_FAILED = 103, 106, 107
_INFORMATIONAL = frozenset({100, 101, 102, _RESTART_NEEDED, REPO_SKIPPED, _SCRIPT_FAILED})


def zypper_ok(rc: int) -> bool:
    """zypper's INFORMATIONAL exits are not failures. The one list of them.

    Read as a failure, a `dup` that installed cleanly and exited 102 or 107 reported a
    failed step, withheld the reboot advice for packages that really landed, and made
    the cache step hoard the downloads for a retry nobody needed (ONEUP-0479).
    """
    return rc == 0 or rc in _INFORMATIONAL


def _download_pass() -> bool:
    """Pass 1 of 2: fetch every package, install nothing.

    The one phase of a run that can be interrupted for free, which is why the
    stop the user asked for lands DURING it rather than after (ONEUP-0085).

    Two routes, one contract (ONEUP-0092 §4.5). Where the grant installed a
    guard this engine recognises, run THAT: `env LC_ALL=C bash -c *` is the one
    shape a sudoers rule cannot grant without handing over a root shell, so a
    passwordless run would otherwise meet a password dialog right here.
    """
    global SYS_DL_RC
    from . import actions  # deferred: actions imports this module
    if privilege.service_ready():
        # The service runs the table's row and forwards the user's Stop as `SIGTERM`;
        # the guard and the stop wrapper are the sudo route's (ONEUP-0249 §4.6). Asked
        # with the session opened, so a route that falls back here takes the sudo
        # branch below rather than the bare row (ONEUP-0409).
        SYS_DL_RC = privilege.root_stream(
            "system-download", {"cdn": bool(REPOSD_OVERRIDE)}, cdn_dir=REPOSD_OVERRIDE,
            step="system", phase="download", log=_SYS_LOG, append=False,
            stop_poll=STOP_POLL_SECONDS)
        return _download_status()
    txn = system_txn_argv()
    stop_file, run_state = str(runstate.STOP_REQUEST), str(runstate.RUN_STATE)
    if actions.guard_current():
        argv = privilege.sudo_argv([str(actions.GUARD_FILE), stop_file, run_state,
                                    _STOP_POLL_ARG, *txn])
    else:
        # LC_ALL=C reaches the child as an ARGV PREFIX through `sudo env`, never
        # as a Python `env=` argument: sudo resets the environment, and the
        # sudoers rule grants those literal words.
        argv = privilege.sudo_argv(["env", "LC_ALL=C", "bash", "-c", _STOP_WRAPPER, "_",
                                    stop_file, run_state, _STOP_POLL_ARG, *txn])
    SYS_DL_RC = privilege.through_lock("system-download", lambda: (proc.stream_filtered(
        argv, step="system", phase="download", log=_SYS_LOG, append=False), ""))[0]
    return _download_status()


def _download_status() -> bool:
    """Read the download pass's status the same way on both routes to root."""
    global SYS_DL_RC, SYS_DOWNLOAD_BEGAN
    # zypper prints one of these lines per package it starts to fetch.
    if _FETCHING.search(_log_text()):
        SYS_DOWNLOAD_BEGAN = True
    # zypper CATCHES the wrapper's SIGTERM, prints "Trying to exit gracefully..." and
    # exits 105 (ZYPPER_EXIT_ON_SIGNAL, man zypper), so a stop rarely arrives as 143.
    # Measured on 2026-10-14: two real Stops were reported as a failed step
    # (ONEUP-0275). Read 105 as the stop it is when one was asked for. Read here rather
    # than mapped in the root-side loop, because the installed guard has its own copy of
    # that loop, and changing the guard's text is a re-grant for every passwordless user.
    # 7 is the lock wait a Stop ended (ONEUP-0488).
    if SYS_DL_RC in (105, privilege.ZYPP_LOCKED) and proc.stop_pending():
        SYS_DL_RC = 143
    # 143 is 128+SIGTERM: the user stopped it. Nothing is installed either way, so
    # it is not a failure — and it must not read as one, or the caller admits the
    # step to the repo-scoped probe and re-runs the transaction just stopped.
    return zypper_ok(SYS_DL_RC) or SYS_DL_RC == 143


def _commit_pass() -> bool:
    """Pass 2 of 2: the rpm transaction, and nothing else.

    Every package is already cached, so this performs no network I/O — which is
    exactly why it is NEVER signalled (`security.md` §6.1). It APPENDS to the
    transaction log, because the download pass's output is where a download
    failure's evidence lives.
    """
    def commit() -> int:
        return privilege.root_stream("system-commit", {"cdn": bool(REPOSD_OVERRIDE)},
                                     cdn_dir=REPOSD_OVERRIDE, step="system", phase="install",
                                     log=_SYS_LOG, append=True)

    global _RERUN_AT, SYS_SCRIPT_FAILED, SYS_STOPPED
    _RERUN_AT = None
    rc = commit()
    if rc == privilege.ZYPP_LOCKED and proc.stop_pending():
        # The user stopped the wait for the lock, so the commit never started: the same
        # state as a Stop between the two passes (ONEUP-0488).
        SYS_STOPPED, SYS_SCRIPT_FAILED = True, False
        return True
    # 103 = ZYPPER_EXIT_INF_RESTART_NEEDED: zypper installed an update to itself and must
    # run again to install the rest (zypper(8), EXIT CODES). `zypper_ok` counts it as
    # informational, which read it as a finished update with the rest left uninstalled
    # (ONEUP-0234). The same transaction runs once more and that run decides. A guard:
    # on Leap 15.6 and 16.0 only `zypper patch` exited 103, never `update` (ONEUP-0446).
    if rc == _RESTART_NEEDED:
        markers.out("  zypper updated itself — running the update again for the rest.")
        _RERUN_AT = len(_log_text())
        rc = commit()
    SYS_SCRIPT_FAILED = rc == _SCRIPT_FAILED
    # A rerun that asks for yet another run left packages uninstalled (ONEUP-0485).
    return zypper_ok(rc) and rc != _RESTART_NEEDED


_FETCHING = re.compile(r"^(Retrieving|Preloading): ", re.MULTILINE)
# A file that would not come down, read two ways. The CDN retry asks "would another
# server have it?", so it adds zypper's wordings for a missing or short file. The last
# hint in `_failure` asks "is it the user's connection?", so it adds the wordings for a
# server that never answered, where another server would fare no better.
_DOWNLOAD_FAILED = r"Download.*failed|Curl error|connection failed"
_TRANSFER_FAILURE = re.compile(
    _DOWNLOAD_FAILED + r"|bytes missing|returned error: 404", re.IGNORECASE)
_NETWORK_FAILURE = re.compile(
    _DOWNLOAD_FAILED + r"|Timeout|could not resolve|Temporary failure", re.IGNORECASE)
# Each wording once, for the CDN retry's exclusion below and `_failure`'s hints: a
# conflict wording added to one list only would let the retry run on a conflict
# (ONEUP-0227 had to patch both). zypper's solver words a conflict several ways;
# a real run (2026-09-22) said only "Problem: 1: … cannot be provided".
_DISK_FULL = re.compile(r"No space left|disk full", re.IGNORECASE)
_CONFLICT = re.compile(
    r"conflict|nothing provides|not installable|cannot be provided"
    r"|^Problem: [0-9]|does not belong to a distupgrade repository",
    re.IGNORECASE | re.MULTILINE)
_NOT_TRANSFER = re.compile(
    "|".join((_DISK_FULL.pattern, _CONFLICT.pattern, repos.KEY_FAILURE_RE)),
    re.IGNORECASE | re.MULTILINE)


def _log_text() -> str:
    if _SYS_LOG is None:
        return ""
    try:
        return _SYS_LOG.read_text(encoding="utf-8", errors="replace")  # proc writes UTF-8
    except OSError:
        return ""


def _system_upgrade() -> bool:
    """The transaction, with download recovery. Clears the repos.d override on every exit.

    The clearing is why this wrapper exists: the caller's repo-skip path can run
    the transaction a third time after disabling a repository, and `disable_repo`
    edits the REAL directory — so an attempt still reading the redirected copy
    would not see the repository just disabled (ONEUP-0094 §4.1).
    """
    global REPOSD_OVERRIDE
    try:
        return _system_upgrade_inner()
    finally:
        REPOSD_OVERRIDE = ""


def _system_upgrade_inner() -> bool:
    global SYS_STOPPED, SYS_PARTIAL, SYS_DL_RC, DL_RECOVERY_TRIED, DL_RETRY_FAILED
    global REPOSD_OVERRIDE, _SYS_LOG_FIRST, _CDN_REPOSD_DIR, DL_RECOVERED
    SYS_DL_RC = 0
    DL_RETRY_FAILED = False
    ok = _download_pass()
    if not ok:
        # ONEUP-0094: openSUSE's mirror routing can send one package to a host
        # that will not serve it, and one unfetchable file discards the whole
        # transaction. Retry the DOWNLOAD pass once against the content CDN,
        # which answers directly instead of selecting a mirror. Runs BEFORE the
        # caller's repo-scoped probe: that probe's remedy is to disable a
        # repository, and a transfer failure is the one case where doing so
        # throws away a working source.
        log = _log_text()
        # The patterns read it with package names taken out (ONEUP-0422); the
        # snapshot below keeps them, because the hint names the failed package.
        text = parsers.without_package_names(log)
        if (not DL_RECOVERY_TRIED and not proc.stop_pending()
                and _TRANSFER_FAILURE.search(text) and not _NOT_TRANSFER.search(text)
                and repos.redirectable()):
            cdn_dir = repos.make_cdn_reposd()
            if cdn_dir:
                _CDN_REPOSD_DIR = cdn_dir      # outlives REPOSD_OVERRIDE, for the cleanup
                DL_RECOVERY_TRIED = True
                # The retry TRUNCATES the transaction log, and the failure hint
                # below names its package from this snapshot of the first attempt.
                # A snapshot that cannot be made costs only the package's name in
                # the hint; recovery still runs (ONEUP-0094 §4.5, ONEUP-0423).
                with contextlib.suppress(OSError):
                    handle, first = tempfile.mkstemp(prefix="oneup-sys-")
                    os.close(handle)
                    _SYS_LOG_FIRST = Path(first)
                    _SYS_LOG_FIRST.write_text(log, encoding="utf-8", errors="replace")
                REPOSD_OVERRIDE = cdn_dir
                markers.out("  Recovery: retrying downloads via "
                            "downloadcontentcdn.opensuse.org "
                            f"(repositories copied to {cdn_dir})")
                SYS_DL_RC = 0
                ok = _download_pass()
                DL_RECOVERED, DL_RETRY_FAILED = ok, not ok
        if not ok:
            return False                 # a real download failure — the caller reports it
    if SYS_DL_RC == 143 or proc.stop_pending():
        SYS_STOPPED = True               # the third safe boundary (ONEUP-0085 §4.2)
        return True
    if _commit_pass():
        return True
    SYS_PARTIAL = parsers.rpm_changed(_log_text())
    return False


_UPGRADE_COUNT = parsers.UPGRADE_COUNT
_INSTALL_COUNT = parsers.INSTALL_COUNT
_FAILED_PKG = re.compile(r"^(?:Preloading|Retrieving): (\S+) \[([^]]*)\]", re.MULTILINE)
_CACHED = re.compile(r"^(done|already in cache)$", re.IGNORECASE)


def _last_count(pattern: re.Pattern[str], text: str) -> int:
    """The LAST occurrence's figure, as zypper prints its plan more than once."""
    found = pattern.findall(text)
    return int(found[-1]) if found else 0


def _failed_package() -> str:
    """The package the first download attempt could not fetch, or "".

    A bracketed clause that is neither "done" nor "already in cache" is the
    failure; anything else and the clause is dropped rather than printed empty.
    """
    if _SYS_LOG_FIRST is None:
        return ""
    try:
        text = _SYS_LOG_FIRST.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    for name, state in _FAILED_PKG.findall(text):
        if not _CACHED.match(state.strip()):
            return name
    return ""


def _discard_logs() -> None:
    """Drop this step's temporary files, including the throwaway repos.d copy."""
    global _CDN_REPOSD_DIR
    for path in (_SYS_LOG, _SYS_LOG_FIRST):
        if path is not None:
            with contextlib.suppress(OSError):
                path.unlink()
    if _CDN_REPOSD_DIR:
        shutil.rmtree(_CDN_REPOSD_DIR, ignore_errors=True)
        _CDN_REPOSD_DIR = ""


def _note(text: str, code: str, *args: object) -> None:
    """Say the sentence to the terminal and send its code to the window."""
    markers.out(f"  Note: {text}")
    markers.hint(code, *args)


def _success(refresh_ok: bool) -> None:
    """Interpret a transaction that SUCCEEDED, and only then."""
    global SYS_CHANGED, SYS_COUNT, SYS_REBOOT_PARTS
    log = _log_text()
    if not refresh_ok:
        # The upgrade worked, but off possibly-stale metadata — say so, or a
        # genuinely newer package is silently missed until the next run.
        _note("Couldn't refresh one or more repositories — upgraded from cached "
              "metadata. A future run should refresh cleanly.", "refresh-failed-cached")
    # After an exit 103 the commit runs again and appends to this log, and that rerun
    # may print "Nothing to do." after the first run installed zypper itself. So rpm's
    # own lines decide, not the words alone (ONEUP-0400).
    if "Nothing to do." in log and not parsers.rpm_changed(log):
        SYS_COUNT = "0"
        end_step("system", "ok", "up-to-date", "already up to date")
    else:
        SYS_CHANGED = True
        if proc.PROGRESS_SEEN == 0:
            # ONEUP-0046's canary. A transaction that installed packages while no
            # progress line was recognised is the signature of zypper having
            # renamed the lines we read — and silence is how the "download size:
            # 0 B" bug hid for weeks. Say so rather than quietly showing nothing.
            markers.hint(
                "progress-unrecognised",
                say="Packages were installed, but OneUp couldn't follow the progress — zypper "
                    "has probably renamed the lines it reports progress on. The update itself "
                    "was fine; please report this so the progress display can be updated.")
            markers.out("  Note: no progress lines recognised in zypper's output "
                        "(see the hint above).")
        # After an exit-103 rerun, the run before it and the rerun each installed their
        # own plan; the last plan before the rerun is the first commit's (ONEUP-0446).
        at = len(log) if _RERUN_AT is None else _RERUN_AT
        count = sum(_last_count(_UPGRADE_COUNT, part) + _last_count(_INSTALL_COUNT, part)
                    for part in (log[:at], log[at:]))
        SYS_COUNT = str(count)
        # Read the reboot-reason components now, while the transaction log still
        # exists — it is discarded at the end of this step, long before the
        # reboot check runs.
        SYS_REBOOT_PARTS = parsers.reboot_components(parsers.installed_packages(log))
        if count > 0:
            end_step("system", "ok", "installed", f"{count} package(s) updated", count)
        else:
            end_step("system", "ok", "updated", "packages updated")
    if SYS_SCRIPT_FAILED:
        _note("The update was installed, but a script inside one of its packages failed, so "
              "that package may not work properly. The log has the details; if something "
              "misbehaves, reinstall that package.", "package-script-failed")
    if repos.DISABLED:
        # One space-joined argument: every alias passed repos.valid_alias, which
        # forbids a space (the ONEUP-0072 plan's site 4).
        aliases = " ".join(repos.DISABLED)
        _note(f"Updated everything except: {aliases} — set aside this "
              "run (temporary problem); OneUp will retry next time.", "repos-set-aside", aliases)
    if DL_RECOVERED:
        # This one reports a run that already succeeded, so unlike the failure
        # hints it has nothing for the user to do.
        _note("Recovered from a failed download — some packages were fetched from "
              "openSUSE's content delivery network instead of the mirror that failed.",
              "download-recovered")


# zypper prints this before every commit, so it says nothing about a conflict (ONEUP-0332).
_FILE_CONFLICT_CHECK = re.compile(r"^Checking for file conflicts:.*$", re.MULTILINE)
# "Installation of alpha-2.0-1.1.x86_64 failed:", zypper's line once rpm gives up.
_INSTALL_FAILED = re.compile(r"^Installation of (\S+) failed", re.MULTILINE)


def _failure(systemic: bool, import_keys: bool) -> None:
    """Turn the most common zypper failures into one plain-English line."""
    log = _log_text()
    # The bare-token arms read the log with its package names taken out; the
    # install-failed arm needs the name, so it reads the log itself (ONEUP-0422).
    text = parsers.without_package_names(log)
    hint, code, args = "", "", []
    if systemic:
        code = "repos-failing-systemic"
        hint = ("Several repositories are failing at once — likely a network or system "
                "problem, not a single bad source. Check your connection and retry.")
    elif DL_RETRY_FAILED and not SYS_PARTIAL and _TRANSFER_FAILURE.search(text):
        # Guarded on the RETRY having failed, not merely on recovery having been
        # tried: the latter is still true when the retry succeeded and the commit
        # then failed. The log is re-tested so a retry that died of a full disk
        # still reaches the disk-full arm below.
        named = _failed_package()
        code, args = ("download-failed-package", [named]) if named else ("download-failed", [])
        hint = (f"Could not download {named} — " if named else
                "A package could not be downloaded — ")
        hint += ("openSUSE's servers are still catching up with this update. Nothing was "
                 "installed and everything already downloaded has been kept; try again "
                 "later.")
    elif _DISK_FULL.search(text):
        code = "disk-full"
        hint = ("Ran out of disk space — free some room (clear the package cache, delete "
                "old snapshots) and retry.")
    elif re.search(repos.KEY_FAILURE_RE, text, re.IGNORECASE):
        if import_keys:
            # Keys were already imported this run and it STILL failed, so
            # importing will not help: do not offer the one-click remedy again.
            code = "repo-key-still-rejected"
            hint = ("A repository signing key is still rejected even after importing keys "
                    "— check the log for the offending repository, or run: sudo zypper "
                    "--gpg-auto-import-keys refresh, then retry.")
        else:
            markers.marker("REMEDY", "import-keys")
            code = "repo-key-expired"
            hint = ('A repository signing key is out of date. Use "Import signing key & '
                    'retry" to fix it, or run: sudo zypper --gpg-auto-import-keys refresh, '
                    "then retry.")
    elif _NETWORK_FAILURE.search(text):
        code = "network-failed"
        hint = "A download failed — check your internet connection, then retry."
    elif not SYS_PARTIAL and (failed := _INSTALL_FAILED.search(log)):
        # rpm refused one package before it had changed any: nothing is installed, so
        # this is not the part-updated case below and the run goes on (ONEUP-0332).
        code, args = "install-failed", [failed.group(1)]
        hint = (f"The package {failed.group(1)} could not be installed, so nothing was "
                "changed. The log has the reason; run the update again, and if it fails "
                "the same way, check the log before trying anything else.")
    elif _CONFLICT.search(_FILE_CONFLICT_CHECK.sub("", text)):
        code = "package-conflict"
        hint = ("A package conflict — often a third-party repo. Check the log; you may "
                "need to disable a conflicting repository.")
    if SYS_PARTIAL:
        # Sent before the cause's hint, and the window puts it ahead of every hint:
        # it is what the user must act on first, whatever the cause (ONEUP-0331).
        suffix, command = finish_by_hand_hint()
        markers.hint(
            "system-incomplete" + suffix,
            say="The update stopped part-way, so your system is only partly updated. "
                "Do not restart yet. Run the update again; if it fails again, finish it "
                f"in a terminal with: {command}")
    if hint:
        markers.out(f"  Hint: {hint}")
        markers.hint(code, *args)
    elif not SYS_PARTIAL:
        # No pattern named the cause. The window still owes a sentence (testing.md §5).
        markers.hint("system-failed",
                     say="The system update failed. The log has the reason; "
                         "run the update again.")
    end_step("system", "fail", "failed", "zypper reported an error")


def _skip_failed(alias: str) -> None:
    """End the step on a source that would not switch off: nothing was installed."""
    markers.hint("repo-skip-failed", alias,
                 say=f"OneUp could not set aside the '{alias}' source, so it installed "
                     "nothing. The log has the reason; run the update again.")
    end_step("system", "fail", "failed", f"couldn't set aside {alias}")


def _set_aside_failing_sources(opts) -> tuple[bool, bool, str]:
    """After a repo-scoped failure: name the failing sources and act on them.

    Returns (ok, systemic, stuck), `stuck` naming a source that would not switch off,
    or "". Unattended (`--auto-skip-repos`), the culprits are switched off and the
    transaction retried; interactively each is offered as a `REMEDY` and nothing is
    switched off. More than `MAX_SKIP_REPOS` at once is systemic, not one bad source.
    The caller checks `SYS_STOPPED` after this.
    """
    failing = repos.find_failing_repos()
    if proc.stop_pending():
        # A probe cut short names only some sources, and a Stop is never
        # answered by setting sources aside and running again (ONEUP-0424).
        return False, False, ""
    if len(failing) > MAX_SKIP_REPOS:
        return False, True, ""
    if not failing:
        return False, False, ""
    if not opts.auto_skip:
        for entry in failing:
            markers.marker("REMEDY", "skip-repo", entry.partition(" ")[0])
        return False, False, ""
    for entry in failing:
        alias, _, reason = entry.partition(" ")
        # Retry only with every failing source out of the way: with one still on, the
        # transaction fails as it just did (ONEUP-0485).
        if not repos.disable_repo(alias, reason):
            return False, False, alias
    return _system_upgrade(), False, ""


def run_system(opts) -> None:
    """The system transaction, with its refresh, its stops and its repo resilience.

    The transaction — NOT the refresh — decides whether the step succeeded. A
    refresh can fail transiently while zypper still upgrades cleanly from cached
    metadata; failing the step then would deny a working update and drop the
    reboot advice for changes that really landed.
    """
    global _SYS_LOG
    begin_step("system")
    # An interactive "Skip & update the rest" re-run: set the named sources aside
    # up front, before anything reads them. A source that will not switch off ends
    # the step here: updating with it on is the run the user just declined, and the
    # probe that would name it is off on a --skip-repo run (ONEUP-0421).
    for alias in opts.skip_repos:
        # An empty --skip-repo= names no source, so there is nothing to refuse over.
        if alias and not repos.disable_repo(alias, "manual"):
            _skip_failed(alias)
            return
    repos.REFRESH_FAILED = False
    # One repository at a time, each with its own budget, so a crawling mirror
    # cannot hang the run and the window can name the source it is waiting on.
    repos.refresh_repos(import_keys=opts.import_keys)
    refresh_ok = not repos.REFRESH_FAILED
    # Second safe boundary: the refresh can take a minute on a slow mirror.
    # Nothing has been installed yet, which is exactly why stopping here is free.
    if proc.stop_pending():
        end_step("system", "skip", "skipped", "stopped before installing anything")
        return
    # The package model's list for this run, from its own dry run (ONEUP-0335 (d)).
    # The transaction's own lines then move each package on. `change` is sent only
    # when the dry run answered, so the rootless list's lines are as before.
    listing = planned_changes()
    for row in listing.rows:
        markers.marker("PKG", "system", "queued", row.name, row.edition, row.size,
                       row.old, row.repo, row.change if listing.exact else None)
    try:
        handle, path = tempfile.mkstemp(prefix="oneup-sys-")
    except OSError as exc:
        # Nothing is installed yet, so the step ends here rather than the run
        # ending in a traceback (ONEUP-0423).
        markers.out(f"Couldn't create the transaction log ({exc.strerror or exc}).")
        markers.hint("system-failed",
                     say="The system update failed. The log has the reason; run the "
                         "update again.")
        end_step("system", "fail", "failed", "couldn't create the transaction log")
        return
    os.close(handle)
    _SYS_LOG = Path(path)
    try:
        ok = _system_upgrade()
        systemic = False
        # Only probe when we were not already told which sources to skip — a
        # --skip-repo run already named them, so probing again would mask a
        # genuinely different error — and when the failure really looks
        # repo-scoped (disk-full and conflicts are not).
        # Never on a part-updated system: the probe's remedy is to run the
        # transaction again, on top of one rpm abandoned half-way (ONEUP-0330).
        # Never after a Stop: the probe would re-run the transaction just stopped.
        if (not ok and not SYS_STOPPED and not SYS_PARTIAL and not opts.skip_repos
                and repos.repo_scoped_failure(_SYS_LOG)):
            ok, systemic, stuck = _set_aside_failing_sources(opts)
            if stuck:
                _skip_failed(stuck)
                return
        # The one stop check for the first transaction AND the retry: without it a
        # stopped retry reports the solver's package count as an install that never
        # happened (INV-1).
        if SYS_STOPPED:
            end_step("system", "skip", "skipped", "stopped before installing anything")
            return
        if ok:
            _success(refresh_ok)
        else:
            _failure(systemic, opts.import_keys)
    finally:
        _discard_logs()
