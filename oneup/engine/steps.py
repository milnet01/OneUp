"""The steps' shared bookkeeping, and every step but the system one.

Each step owns its own trap, and the traps are the reason the bodies are not
interchangeable: flatpak counts before it updates so it can say how many;
firmware claims success only when the flash itself succeeded, because that is
what drives the reboot advice; orphans refreshes under ONEUP-0048's guard when
the system step did not, and removes only *unneeded* packages while merely
reporting orphaned ones; cache keeps the downloads when the system step failed
(ONEUP-0087). A step whose tool is absent is `skip`, never `fail`. The system
step is `transaction.py`, and the list of what it will change is `pending.py`.

The per-step outcome tables below are read by the run driver's summary. They
are module state rather than a passed-around record because the Bash engine's
`RESULT`/`DETAIL`/`SECS` are, and the summary, the reboot check, the service
split and `--notify` all read them from four different places in the run. The
system step writes its own `SYS_*` outcomes here, as `steps.SYS_…`, for the same
readers; what only that step uses stays in `transaction.py`.
"""

from __future__ import annotations

import re
import shutil
import time
from collections.abc import Callable
from typing import NamedTuple

from . import markers, parsers, privilege, proc, repos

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
# `dup` could not update everything, so this run left the stuck packages as they are
# (ONEUP-0592).
SYS_HELD = False
# The user stopped during or just after the download: the third safe boundary.
SYS_STOPPED = False
# The commit failed AFTER rpm had changed a package, so the system is part-updated:
# the run ends after this step, advising no reboot and no service restart
# (`docs/standards/testing.md` §5 item 2, ONEUP-0330).
SYS_PARTIAL = False
# Some package started downloading in the system step, so the cache may hold what a
# retry needs (ONEUP-0228). Set after each download pass, because the next one truncates
# the log it is read from (ONEUP-0480); read by run_cache.
SYS_DOWNLOAD_BEGAN = False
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
    # An app this scope lists twice, as two branches of one runtime, is not named: the
    # table does not say which row a ref is (ONEUP-0601).
    here = [row for row in rows if f"--{phase}" in row.scopes]
    apps = [row.app for row in here]
    listed = {row.app: row for row in here if apps.count(row.app) == 1}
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
    stopped = False
    # Count what will update FIRST — the same read-only query `--check` uses — so
    # the detail can say how many apps were updated rather than just "done".
    listed, unasked = flatpak_updates(deadline=FLATPAK_QUERY_SECONDS)
    rows = [row for row in listed if valid_package(row.app)]
    count = len(rows)
    for row in rows:
        markers.marker("PKG", "flatpak", "queued", row.app, row.version, row.size, "",
                       row.remote)
    succeeded: set[str] = set()
    confirmed: set[tuple[str, str]] = set()    # app and version: one app can have two rows

    def confirm() -> None:
        # The exit status is the only per-scope evidence there is, so an app is
        # installed only when EVERY scope that listed it succeeded (ONEUP-0259
        # INV-12) — said after each pass, so a user-only app need not wait for the
        # system pass (ONEUP-0364).
        for row in rows:
            if (row.app, row.version) not in confirmed and row.scopes <= succeeded:
                confirmed.add((row.app, row.version))
                markers.marker("PKG", "flatpak", "installed", row.app, row.version)

    read, end = _flatpak_pass("user", rows)
    if proc.run(["flatpak", "update", "--user", "-y"], stream=True, on_line=read)[0] == 0:
        succeeded.add("--user")
    else:
        ok = False
    end()
    confirm()
    read, end = _flatpak_pass("system", rows)
    rc = privilege.root("flatpak-system-update", stream=True, on_line=read)[0]
    if rc == 0:
        succeeded.add("--system")
    elif rc == privilege.ZYPP_LOCKED and proc.stop_pending():
        stopped = True      # the wait for another OneUp task was stopped: nothing ran
    else:
        ok = False
    end()
    confirm()
    if stopped and ok:
        end_step("flatpak", "skip", "skipped", "stopped before the system-wide apps")
        return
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
    fw_rc, fw_said = proc.run(["fwupdmgr", "get-updates"], no_input=True, merge_stderr=True)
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
        _log_reason(fw_said)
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
    columns = 0
    for line in lines:
        if re.match(r"-+\+", line):
            rows = True
            columns = line.count("+") + 1
            continue
        if not rows:
            continue
        fields = line.split("|")
        if len(fields) < 3:
            continue
        # zypper prints a "|" in a repository's name as it is, and that column comes
        # first: counted from the end, the name is where the heading has it (ONEUP-0613).
        name = fields[2 + max(0, len(fields) - columns)].replace(" ", "")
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
    rc, out = proc.run(["rpm", "-q", "--qf", "%{NAME}\n", "--", *names], merge_stderr=True)
    if rc != 0:
        markers.out(f"Couldn't check installed versions (rpm exit {rc}).")
        # What is not a name asked for is rpm's reason.
        _log_reason("\n".join(ln for ln in out.split("\n") if ln not in names))
        return None
    seen = out.split("\n")
    multi = [n for n in names if seen.count(n) > 1]
    for name in multi:
        markers.out(f"  Kept {name}: more than one version is installed, and removing it "
                    "by name would remove every version.")
    return [n for n in names if n not in multi]


def _log_reason(output: str) -> None:
    """The end of a failed command's captured output: a hint sends the user to the log for
    the reason, and captured output is not in it (ONEUP-0613)."""
    for line in [ln for ln in output.splitlines() if ln.strip()][-5:]:
        markers.out(f"    {line}")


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
    if rc == privilege.ZYPP_LOCKED and proc.stop_pending():
        end_step("orphans", "skip", "skipped", "stopped before removing anything")
        return
    if rc != 0:
        markers.out(f"Couldn't list leftover dependency packages (zypper exit {rc}).")
        # zypper gives its reason on stderr, left out above so no warning lands among the
        # table's rows. Asked once more, for the reason alone: it changes nothing.
        _log_reason(privilege.root("orphans-unneeded", merge_stderr=True)[1])
        if proc.stop_pending():         # that call can wait for the package lock too
            end_step("orphans", "skip", "skipped", "stopped before removing anything")
            return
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
        if rc == privilege.ZYPP_LOCKED and proc.stop_pending():
            # The user stopped the wait for the package lock, so nothing ran (ONEUP-0605).
            end_step("orphans", "skip", "skipped", "stopped before removing anything")
        elif zypper_ok(rc):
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
    rc = privilege.root("cache-clean", stream=True)[0]
    if rc == privilege.ZYPP_LOCKED and proc.stop_pending():
        end_step("cache", "skip", "skipped", "stopped before cleaning anything")
        return
    if rc != 0:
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


def _have(binary: str) -> bool:
    """`command -v`: is this tool on PATH? A missing one is a skip, never a fail."""
    return shutil.which(binary) is not None


# zypper(8), EXIT CODES: 103 = run it again, 106 = a repository was skipped, 107 = all
# installed, but a package's %post script failed.
RESTART_NEEDED, REPO_SKIPPED, SCRIPT_FAILED = 103, 106, 107
_INFORMATIONAL = frozenset({100, 101, 102, RESTART_NEEDED, REPO_SKIPPED, SCRIPT_FAILED})


def zypper_ok(rc: int) -> bool:
    """zypper's INFORMATIONAL exits are not failures. The one list of them.

    Read as a failure, a `dup` that installed cleanly and exited 102 or 107 reported a
    failed step, withheld the reboot advice for packages that really landed, and made
    the cache step hoard the downloads for a retry nobody needed (ONEUP-0479).
    """
    return rc == 0 or rc in _INFORMATIONAL
