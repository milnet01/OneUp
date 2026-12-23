"""Refresh, skip and disable repositories.

`docs/specs/ONEUP-0054-python-engine.md` §4.2 places this module. It is
deliberately separate from `parsers.py`: an earlier draft had one `zypper.py`
holding the pure parsers *and* the code that calls `sudo`, which would have made
§4.3.4's table-driven tests import the privileged half to reach the pure one.

Only the text-parsing halves live next door. The `$ZYPP_PID_FILE` and
`/proc/<pid>` probe stay here; so does `enabled_repo_aliases`' `zypper lr -u`
invocation, whose table `parsers.enabled_aliases` reads.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from . import markers, parsers, privilege, proc, runstate

# Overridable so tests never read or damage the real machine's state
# (`docs/standards/testing.md` §2).
ZYPP_PID_FILE = Path(os.environ.get("ONEUP_ZYPP_PID_FILE") or "/run/zypp.pid")
REPOS_DIR = Path(os.environ.get("ONEUP_REPOS_DIR") or "/etc/zypp/repos.d")

# Aliases WE disabled this run. `cleanup` re-enables every one (§4.2's split
# table calls this the part of `cleanup` to be careful with).
DISABLED: list[str] = []
# The sudo route's copy of DISABLED on disk (ONEUP-0411). An engine killed outright never
# reaches restore_disabled, so the next run switches back on what this file still names.
# The service route keeps its own, as root (ONEUP-0406).
PAUSED_FILE = Path(os.environ.get("ONEUP_PAUSED_FILE") or runstate.STATE_DIR / "paused-sources")
# Its time is when a check last finished with every update list read; it holds nothing. A
# run begun soon after installs from those lists, not fetching them again (ONEUP-0384).
CHECKED_FILE = Path(os.environ.get("ONEUP_CHECKED_FILE") or runstate.STATE_DIR / "lists-checked")
CHECK_COUNTS_SECONDS = 600      # the user's choice, 2026-12-23
# What restore_stranded could not switch back on: kept in every later write of the record.
STRANDED: list[str] = []

# A FULL match, not an anchored `re.match`. Bash's `=~ ^…$` rejects a trailing
# newline; Python's `$` matches before one, so `re.match` on the same pattern
# accepts "oss\n" — measured. This is the shape guard
# `docs/standards/security.md` §4 puts in front of a privileged command, so the
# two engines must not disagree about what it lets through.
_ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9:@._+-]*")

# zypper's own wording for a signing-key or signature FAILURE. Never a bare token: a
# transaction's plan lists package names, and gpg2, keyutils or anything with "signature"
# in its name matched the old `signature|GPG|key`, so an unrelated failure offered "Import
# signing key & retry" (measured 2026-10-14, ONEUP-0276). That remedy imports keys, a
# trust decision, so it keys on an error message and nothing looser. Text, not a compiled
# pattern, because larger ones embed it. Every user matches it case-insensitively:
# `_REPO_SCOPED` and `_SIGNATURE` here, and in transaction.py `_NOT_TRANSFER` (no CDN retry
# for a key failure) and `_failure` (which offers the key import).
KEY_FAILURE_RE = (r"Signature verification failed|signed with an unknown key|is unsigned"
                  r"|is not signed|public key is not available|NOKEY|GPG check failed"
                  r"|gpg key .*expired|key [^ ]*(expired|rejected)|\(key (expired|rejected)\)")

# A failure that is one repository's fault rather than the transaction's.
_REPO_SCOPED = re.compile(
    KEY_FAILURE_RE + r"|metadata|Valid metadata not found|Curl|could not resolve"
    r"|Download.*failed|Skipping repository",
    re.IGNORECASE,
)


def valid_alias(alias: str) -> bool:
    """`valid_alias`: is this safe to pass to a privileged command? Never all digits:
    zypper also reads a repository argument as its list number, so "2" could change a
    different repository — the window's `alias_ok` refuses it too (ONEUP-0449)."""
    return bool(_ALIAS.fullmatch(alias)) and not alias.isdecimal()


def enabled_repo_aliases(*, manual_refresh: bool = False) -> list[str]:
    """The alias of each ENABLED repository. Read-only; no root.

    With `manual_refresh`, only those whose autorefresh is off (ONEUP-0466).
    """
    _, text = proc.run(
        ["zypper", "--non-interactive", "lr", "-u"],
        env={"LC_ALL": "C"},  # keeps the column layout parseable on any locale
    )
    # Checked HERE, where the list enters: zypper's table is untrusted input
    # (security.md §4), and every alias returned reaches `sudo … refresh` and a
    # marker the window forwards back as `--skip-repo=`. An alias starting with `-`
    # is an option to zypper, not a name (ONEUP-0144).
    safe = []
    listed = parsers.manual_refresh_aliases if manual_refresh else parsers.enabled_aliases
    for alias in listed(text):
        if not alias:
            continue
        if valid_alias(alias):
            safe.append(alias)
        else:
            markers.err(f"  Refusing unsafe repo alias: {alias}")
    return safe


def lock_holder() -> str | None:
    """"<pid> <name>" of whatever else holds the package lock, or None.

    One busy program makes every zypper step below fail for the same
    uninteresting reason, and zypper says so only in its own words (ONEUP-0039).
    libzypp records the holder's pid in a world-readable file, so we can name it
    before touching anything.
    """
    try:
        text = ZYPP_PID_FILE.read_text()
    except OSError:
        return None
    pid = parsers.lock_pid(text)
    if pid is None:
        return None
    # A pid with no /proc entry is a stale lock from a crashed run, not a live
    # holder — zypper clears it itself, so it must not block us.
    if not Path(f"/proc/{pid}").is_dir():
        return None
    if pid == os.getpid():
        return None
    try:
        name = Path(f"/proc/{pid}/comm").read_text().strip()
    except OSError:
        name = ""
    # The name, or nothing: the caller words the unnamed case, so no English
    # reaches a marker argument (ONEUP-0072 §4.2).
    return f"{pid} {name}"


def repo_scoped_failure(log: Path) -> bool:
    """Did this transaction fail for one repository's reason?"""
    try:
        text = log.read_text(errors="replace")
    except OSError:
        return False
    return bool(_REPO_SCOPED.search(parsers.without_package_names(text)))


def make_cdn_reposd() -> str:
    """A throwaway repos.d pointing openSUSE mirrors at the CDN (ONEUP-0094).

    **The alias is the cache key.** libzypp keys `/var/cache/zypp/packages/`
    by repository alias, and an openSUSE alias usually CONTAINS the host name
    (`download.opensuse.org-oss`) — so a blanket host substitution renames the
    alias and silently discards every package already downloaded, defeating
    ONEUP-0087 on the one path where the kept cache matters most. The
    substitution is anchored to `baseurl=` lines carrying that host, and to
    nothing else.

    Returns "" on any failure: a recovery attempt that cannot be staged simply
    does not happen.
    """
    try:
        directory = tempfile.mkdtemp()  # 0700 by default; root only reads it
    except OSError:
        return ""
    try:
        sources = sorted(REPOS_DIR.glob("*.repo"))
        if not sources:
            shutil.rmtree(directory, ignore_errors=True)
            return ""
        for src in sources:
            # UTF-8 with surrogateescape on both sides, so every byte zypper wrote
            # comes back out unchanged. With the locale's codec and no handler, a
            # non-ASCII name under a C locale raised UnicodeEncodeError, which the
            # OSError handler below does not catch (ONEUP-0188).
            text = src.read_text(encoding="utf-8", errors="surrogateescape")
            rewritten = "\n".join(
                _cdn_line(line) for line in text.split("\n")
            )
            (Path(directory) / src.name).write_text(
                rewritten, encoding="utf-8", errors="surrogateescape")
    except OSError:
        shutil.rmtree(directory, ignore_errors=True)
        return ""
    return directory


_BASEURL = re.compile(r"^baseurl[ \t]*=", re.IGNORECASE)
_CDN_HOST = re.compile(r"(https?://)download\.opensuse\.org", re.IGNORECASE)


def _cdn_line(line: str) -> str:
    """Rewrite one line, and only if it is a `baseurl=` naming that host."""
    if not _BASEURL.match(line):
        return line
    return _CDN_HOST.sub(r"\1downloadcontentcdn.opensuse.org", line)


# --- the privileged half -----------------------------------------------------

# Whether this run's refresh hit a problem, and whether it has refreshed at all.
# A later step needs to tell fresh metadata from stale without paying for a
# second refresh — the orphans step is reached with the second still False
# whenever the system step was not selected.
REFRESH_FAILED = False
REPOS_REFRESHED = False

_SIGNATURE = re.compile(KEY_FAILURE_RE, re.IGNORECASE)
_METADATA = re.compile(r"metadata|Valid metadata not found", re.IGNORECASE)

# `timeout` runs AS ROOT so it can actually kill its zypper child, and its exit
# 124 means "I killed it" — a slow server, not a broken repository.
_TIMED_OUT = 124

# One repository's budget, as text. The argv it goes into is not built here: rootops.py's
# `repo-refresh` row builds it from `privilege.REFRESH_SUDO_ARGV`, which the sudoers rule
# that grants it reads too, so both name one `timeout` binary (ONEUP-0092 §4.2).
REFRESH_TIMEOUT = privilege.REFRESH_TIMEOUT
# The same budget as the table's `u` argument. Anything but ASCII digits is 0,
# which the table refuses, as the drop-in refuses to grant it.
REFRESH_BUDGET = (int(REFRESH_TIMEOUT)
                  if REFRESH_TIMEOUT.isascii() and REFRESH_TIMEOUT.isdecimal() else 0)


def release_zypper_lock() -> None:
    """Stop the desktop updater if it is holding the package lock."""
    if proc.succeeds(["systemctl", "is-active", "--quiet", "packagekit"]):
        markers.out("Stopping the desktop updater (PackageKit) so it isn't "
                    "holding the package lock...")
        privilege.root("release-lock")


_ON = frozenset({"1", "yes", "true", "on", "always", "+"})


def repo_switched_off(alias: str) -> bool:
    """Does a repository file define `alias` with zypper reading it as switched off?

    Read from the files, as zypper reads them — measured with `zypper
    --reposd-dir … lr` (ONEUP-0393; `always`, `+`, `never` and `-` on 2026-11-25):
    no `enabled=` line is on; `1`, `yes`, `true`, `on`, `always`, `+` and a
    non-zero number are on; `0`, `no`, `false`, `off`, `never`, `-`, an empty
    value and anything else are off. An alias no file defines is not
    "off": False, so the caller acts as it did before this check.
    """
    for path in sorted(REPOS_DIR.glob("*.repo")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        section, value = None, None
        for line in [*text.splitlines(), "[]"]:     # the sentinel closes the last section
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                if section == alias:
                    if value is None:
                        return False
                    value = value.lower()
                    number = value.lstrip("+-")
                    return not (value in _ON or (
                        number.isascii() and number.isdecimal() and int(number) != 0))
                section, value = line[1:-1], None
            elif section == alias and "=" in line:
                key, _, val = line.partition("=")
                if key.strip() == "enabled":
                    value = val.strip()
    return False


def disable_repo(alias: str, reason: str) -> bool:
    """Disable one repository. Fail-closed, and records what to re-enable.

    A repository already switched off is left alone and not recorded, so the
    run's end never switches on what an administrator turned off (ONEUP-0393).
    It is still reported skipped: for this run it is out of the way.
    """
    if not valid_alias(alias):
        markers.err(f"  Refusing unsafe repo alias: {alias}")
        return False
    if repo_switched_off(alias):
        if privilege.service_ready():
            # Off, perhaps, because the service still owes it a re-enable, which would come
            # in the middle of this run. Asking makes it this session's (ONEUP-0615).
            privilege.root("repo-disable", {"alias": alias})
        markers.marker("REPO_SKIPPED", alias, reason)
        return True
    _record_paused([*DISABLED, alias])      # before the switch-off, so a kill cannot lose it
    rc, _ = privilege.root("repo-disable", {"alias": alias})
    if rc != 0:
        _record_paused(DISABLED)
        markers.out(f"  Couldn't switch off the '{alias}' source (zypper exit {rc}).")
        return False
    DISABLED.append(alias)
    markers.marker("REPO_SKIPPED", alias, reason)
    return True


def find_failing_repos() -> list[str]:
    """Which enabled repositories fail their own refresh, and why.

    Returns "<alias> <reason>" per failing repository. A local list, not the
    Bash's `FAILING` global: the Bash needed one to keep the loop out of a
    subshell, and Python has no subshell to avoid (ONEUP-0192). The
    classification stays here rather than in `parsers.py`: §4.2 places this
    function whole and its `parsers.py` row names nothing of it.
    """
    failing: list[str] = []
    aliases = [a for a in enabled_repo_aliases() if a]
    for i, alias in enumerate(aliases, start=1):
        # Between sources, as `refresh_repos` checks: unchecked, a Stop waited out one
        # budget per repository (ONEUP-0424). The caller acts on no list after a Stop.
        if proc.stop_pending():
            break
        # The same marker `refresh_repos` sends, so a slow probe names its source
        # rather than freezing the window (ONEUP-0442).
        markers.marker("REFRESH", i, len(aliases), alias)
        # Under the SAME per-source budget `refresh_repos` uses. This function runs
        # only after a failure, i.e. exactly when a source is broken or crawling,
        # and its output goes to a variable rather than the log pane — so unbounded
        # it hangs the run showing nothing, which is the ONEUP-0048 failure the
        # `repo-refresh` row's `timeout <budget>` argv (rootops.py) exists to
        # prevent. That shape is granted by security.md §5.2, as `refresh_repos`
        # uses it too.
        rc, out = privilege.root(
            "repo-refresh", {"alias": alias, "import_keys": False, "budget": REFRESH_BUDGET},
            merge_stderr=True,
        )
        if rc == 0:
            continue
        if rc == _TIMED_OUT:
            reason = "unreachable"
        elif _SIGNATURE.search(out):
            reason = "signature"
        elif _METADATA.search(out):
            reason = "metadata"
        else:
            reason = "unreachable"
        failing.append(f"{alias} {reason}")
    return failing


def note_checked() -> None:
    """Record that a check has just finished with every enabled repository's lists read."""
    with contextlib.suppress(OSError):      # unrecorded, the next run only fetches again
        runstate.write_whole(CHECKED_FILE, "")


def _take_check() -> bool:
    """Did a check finish under ten minutes ago, with no source changed since?

    Asking uses the record up, whatever the answer. A run that fails on lists the servers
    have since moved past must fetch them when it is tried again, not reuse them.

    zypper itself fetches no list younger than ten minutes during a check, so one can be
    older than the check. The transaction then fetches it, by zypper's same rule.
    """
    try:
        checked = CHECKED_FILE.stat().st_mtime
        # The folder's own time covers a source added or removed.
        changed = max(p.stat().st_mtime for p in (REPOS_DIR, *REPOS_DIR.glob("*.repo")))
        CHECKED_FILE.unlink()
    except OSError:
        return False
    return 0 <= time.time() - checked < CHECK_COUNTS_SECONDS and changed < checked


def refresh_repos(*, import_keys: bool = False) -> None:
    """Refresh each enabled repository on its own, with its own time budget.

    One bulk `zypper refresh` cannot give any of the three things this buys
    (ONEUP-0048): a NAME, so `@@REFRESH@@` says which source is being fetched —
    bulk refresh reports progress as undelimited dots with no newline, and a
    line-based reader draws nothing at all for the whole phase; an ESCAPE, since
    zypper has no timeout of its own and a mirror serving an 18 MB index at
    1 KB/s hangs the run for hours; and a STOP, because the request is checked
    between repositories, which is the longest phase of a run and free to leave,
    nothing having been installed yet.

    A check that has just done all this is not repeated (ONEUP-0384), except where keys
    are to be imported, which only a refresh does.
    """
    global REFRESH_FAILED, REPOS_REFRESHED
    REPOS_REFRESHED = True
    if _take_check() and not import_keys:
        markers.out("Not fetching the update lists again: a check finished "
                    "less than 10 minutes ago.")
        return
    aliases = [a for a in enabled_repo_aliases() if a]
    total = len(aliases)
    if total == 0:
        # The repository list is only available by parsing zypper's own table,
        # so it can come back empty. Fall back to one bulk refresh: upgrading
        # from stale metadata because we quietly skipped the refresh is far
        # worse than losing the per-source progress.
        rc, _ = privilege.root("repo-refresh-all", {"import_keys": import_keys}, stream=True)
        if rc != 0:
            REFRESH_FAILED = True
        return
    for i, alias in enumerate(aliases, start=1):
        if proc.stop_pending():
            return
        markers.marker("REFRESH", i, total, alias)
        rc, _ = privilege.root(
            "repo-refresh", {"alias": alias, "import_keys": import_keys, "budget": REFRESH_BUDGET},
            stream=True,
        )
        if rc == 0:
            continue
        if rc == _TIMED_OUT:
            # A slow server, not a broken repository — say so in those words and
            # offer the skip the window already knows how to apply. The repo is
            # NOT disabled here: we simply could not refresh it this run.
            markers.out(f"  Gave up on '{alias}' after {REFRESH_TIMEOUT}s — "
                        "its server is too slow right now.")
            markers.hint(
                "repo-slow", alias,
                say=f"The '{alias}' source is serving updates too slowly to wait for, so OneUp "
                f'moved on. Use "Skip {alias} & update the rest" to leave it out of the '
                "next run, or try again later."
            )
            markers.marker("REMEDY", "skip-repo", alias)
        REFRESH_FAILED = True


def restore_disabled() -> None:
    """Re-enable every repository this run set aside, on the way out.

    `cleanup`'s half, and §4.2 flags it as the one to be careful with when a
    function is split three ways: the scenario that asserts it is *"an
    interrupted --skip-repo run still re-enables the source (trap restore)"*.

    Non-interactively (`-n`): a cold credential must log the manual fix rather
    than block the exit on a password dialog nobody is watching.
    """
    # Each alias leaves the list only once its re-enable has been TRIED, so a
    # cleanup interrupted part-way leaves the rest for the next one — as the Bash,
    # which never clears the array, does. Emptying it up front left a repository
    # disabled with no retry (ONEUP-0188). Still idempotent: a finished pass leaves
    # nothing for a second one.
    privilege.allow_lock_wait()
    while DISABLED:
        alias = DISABLED[0]
        if not alias:
            DISABLED.pop(0)
            continue
        rc, _ = privilege.root("repo-enable", {"alias": alias}, flags=("-n",))
        DISABLED.pop(0)
        if rc != 0:
            markers.err(f"  ! Couldn't re-enable repository '{alias}' — run: "
                        f"sudo zypper modifyrepo --enable {alias}")
        else:
            _record_paused([*DISABLED, *(a for a in _read_paused() if a != alias)])


def _sudo_route() -> bool:
    from . import route
    return privilege.chosen_route() == route.SUDO


def _read_paused() -> list[str]:
    try:
        return [a for a in PAUSED_FILE.read_text().split() if valid_alias(a)]
    except OSError:
        return []


def _record_paused(aliases: list[str]) -> None:
    """Write the sudo route's record whole, or remove it when nothing is off. Never on the
    service route, whose service keeps its own. A failed write costs only the recovery."""
    if not _sudo_route():
        return
    kept = sorted(set(aliases) | set(STRANDED))
    try:
        if not kept:
            PAUSED_FILE.unlink(missing_ok=True)
            return
        PAUSED_FILE.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=PAUSED_FILE.name + ".", dir=PAUSED_FILE.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write("".join(f"{a}\n" for a in kept))
            os.replace(name, PAUSED_FILE)
        except OSError:
            Path(name).unlink(missing_ok=True)
            raise
    except OSError as exc:
        markers.err(f"  ! Could not record the paused sources in {PAUSED_FILE}: {exc}")


def restore_stranded() -> None:
    """Switch back on what an earlier run on this route left off (ONEUP-0411).

    Called once the run owns `run.state`, so no live run's sources are in the file. An
    alias no longer switched off, or no longer defined, only leaves the record."""
    if not _sudo_route():
        return
    left = []
    for alias in _read_paused():
        if not repo_switched_off(alias):
            continue
        rc, _ = privilege.root("repo-enable", {"alias": alias})
        if rc == 0:
            markers.out(f"  Switched '{alias}' back on: an interrupted run had left it off.")
        else:
            left.append(alias)
            markers.err(f"  ! Couldn't re-enable repository '{alias}', left off by an "
                        f"interrupted run — run: sudo zypper modifyrepo --enable {alias}")
    STRANDED[:] = left
    _record_paused([])



def redirectable() -> bool:
    """Does any repository actually name the host the CDN retry replaces?

    ONEUP-0094's guard: a retry against a copy that rewrote nothing would be
    byte-identical to the attempt that just failed.
    """
    try:
        files = sorted(REPOS_DIR.glob("*.repo"))
    except OSError:
        return False
    for path in files:
        try:
            text = path.read_text(errors="replace")
        except OSError:
            continue
        # Split as make_cdn_reposd splits, or a line only one of them sees starts a
        # retry that rewrites nothing (ONEUP-0486).
        for line in text.split("\n"):
            if _BASEURL.match(line) and _CDN_HOST.search(line):
                return True
    return False
