"""The system step: the zypper transaction, its stops, its recovery and its hints.

The transaction runs as two passes, a download the user may stop and a commit
nothing may signal (ONEUP-0085). Around them: one retry of a failed download
against openSUSE's content network (ONEUP-0094), setting aside a failing
repository (ONEUP-0025), and turning zypper's failures into one plain sentence.

What the run driver and the other steps read of the outcome is written to
`steps.SYS_…`. The module state here is this step's own.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import tempfile
from pathlib import Path

from . import markers, parsers, pending, privilege, proc, repos, runstate, steps

# Set by the download-recovery path (ONEUP-0094) to a throwaway repos.d built by
# `repos.make_cdn_reposd`. Empty means "use the system's own".
REPOSD_OVERRIDE = ""
# Set once `dup` found no way to update everything without changing a package's supplier:
# the rest of this attempt then runs `zypper update`, which leaves the stuck packages as
# they are (ONEUP-0592). `steps.SYS_HELD` keeps the answer for the run's closing words.
HOLD_STUCK = False
# The root operation table's name for that transaction is the plain one's plus this. Its own
# operations, not an argument: a service still running an older version refuses these alone.
HELD_OP = "-held"


def system_txn_argv(reposd_dir: str | None = None, *, held: bool | None = None) -> list[str]:
    """The system transaction's argv, without `--dry-run`.

    BOTH arms take `--reposd-dir`, or download recovery would be a no-op on Leap
    while working on Tumbleweed — a retry byte-identical to the attempt that just
    failed (ONEUP-0094 §4.3). `reposd_dir` is the root operation table's: it
    names the directory outright, where None reads `REPOSD_OVERRIDE`. `held` asks for
    the transaction that leaves stuck packages alone; None reads `HOLD_STUCK`.
    """
    if reposd_dir is None:
        reposd_dir = REPOSD_OVERRIDE
    if held is None:
        held = HOLD_STUCK
    reposd = ["--reposd-dir", reposd_dir] if reposd_dir else []
    if _is_leap():
        return ["zypper", "--non-interactive", *reposd, "update"]
    # Tumbleweed: no package changes supplier, as openSUSE advises (ONEUP-0592). Named
    # outright, because zypp.conf can turn the change on. With Packman ahead of openSUSE
    # `dup` then has no solution, and `update` installs all that does not depend on it.
    return ["zypper", "--non-interactive", *reposd, "update" if held else "dup",
            "--no-allow-vendor-change"]


def _is_leap() -> bool:
    """Same test as the Bash: `grep -q Leap /etc/os-release`, absent file = no."""
    try:
        return "Leap" in Path("/etc/os-release").read_text(errors="replace")
    except OSError:
        return False


def finish_by_hand_hint() -> tuple[str, str]:
    """The hint-code suffix and the command a user types to finish the update by hand:
    the short form of the transaction this run used. `update` serves a stuck Tumbleweed
    as it does Leap: `dup` has no solution there."""
    if _is_leap() or steps.SYS_HELD:
        return "-leap", "sudo zypper update"
    return "", "sudo zypper dup"


# How often the download pass's root-side wrapper looks for a stop request. Checked once,
# here, for both routes: the sudo route passed the raw text to the root `sleep`
# (ONEUP-0419). `_STOP_POLL_ARG` is that argv word, `2` rather than `2.0`.
STOP_POLL_SECONDS = privilege.env_seconds("ONEUP_STOP_POLL_SECONDS", 2.0)
_STOP_POLL_ARG = f"{STOP_POLL_SECONDS:g}"
# More than this failing at once is systemic — a network or system problem, not
# one bad source — so we do not silently set them all aside.
MAX_SKIP_REPOS = 2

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
# Did contact with the system service go during the commit? Then it may still be running.
SYS_COMMIT_LOST = False
# The failing sources an interactive run offers to skip, for the failure's words.
UNREAD_SOURCES: list[str] = []
SYS_SOURCE_SKIPPED = False      # zypper left a source out of the transaction (exit 106)

_SYS_LOG: Path | None = None
_SYS_LOG_FIRST: Path | None = None
# Where in the transaction log an exit-103 rerun's output begins, or None with no
# rerun. Each run prints its own plan, so the updated count adds the two (ONEUP-0446).
_RERUN_AT: int | None = None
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


def _op(name: str) -> str:
    """The table's name for this attempt's transaction, stuck packages held or not."""
    return name + HELD_OP if HOLD_STUCK else name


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
            _op("system-download"), {"cdn": bool(REPOSD_OVERRIDE)}, cdn_dir=REPOSD_OVERRIDE,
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
    SYS_DL_RC = privilege.through_lock(_op("system-download"), lambda: (proc.stream_filtered(
        argv, step="system", phase="download", log=_SYS_LOG, append=False), ""))[0]
    return _download_status()


def _download_status() -> bool:
    """Read the download pass's status the same way on both routes to root."""
    global SYS_DL_RC
    # zypper prints one of these lines per package it starts to fetch.
    if _FETCHING.search(_log_text()):
        steps.SYS_DOWNLOAD_BEGAN = True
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
    return steps.zypper_ok(SYS_DL_RC) or SYS_DL_RC == 143


def _commit_pass() -> bool:
    """Pass 2 of 2: the rpm transaction, and nothing else.

    Every package is already cached, so this performs no network I/O — which is
    exactly why it is NEVER signalled (`security.md` §6.1). It APPENDS to the
    transaction log, because the download pass's output is where a download
    failure's evidence lives.
    """
    def commit() -> int:
        return privilege.root_stream(_op("system-commit"), {"cdn": bool(REPOSD_OVERRIDE)},
                                     cdn_dir=REPOSD_OVERRIDE, step="system", phase="install",
                                     log=_SYS_LOG, append=True)

    global _RERUN_AT, SYS_SCRIPT_FAILED, SYS_COMMIT_LOST, SYS_SOURCE_SKIPPED
    _RERUN_AT = None
    SYS_COMMIT_LOST = False
    rc = commit()
    if rc == privilege.ZYPP_LOCKED and proc.stop_pending():
        # The user stopped the wait for the lock, so the commit never started: the same
        # state as a Stop between the two passes (ONEUP-0488).
        steps.SYS_STOPPED, SYS_SCRIPT_FAILED = True, False
        return True
    # 103 = ZYPPER_EXIT_INF_RESTART_NEEDED: zypper installed an update to itself and must
    # run again to install the rest (zypper(8), EXIT CODES). `zypper_ok` counts it as
    # informational, which read it as a finished update with the rest left uninstalled
    # (ONEUP-0234). The same transaction runs once more and that run decides. A guard:
    # on Leap 15.6 and 16.0 only `zypper patch` exited 103, never `update` (ONEUP-0446).
    if rc == steps.RESTART_NEEDED:
        markers.out("  zypper updated itself — running the update again for the rest.")
        _RERUN_AT = len(_log_text())
        rc = commit()
    SYS_COMMIT_LOST = rc == privilege.CONTACT_LOST
    SYS_SCRIPT_FAILED = rc == steps.SCRIPT_FAILED
    SYS_SOURCE_SKIPPED = steps.REPO_SKIPPED in (rc, SYS_DL_RC)
    # A rerun that asks for yet another run left packages uninstalled (ONEUP-0485).
    return steps.zypper_ok(rc) and rc != steps.RESTART_NEEDED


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
_SOLVER_PROBLEM = re.compile(r"^Problem: [0-9]", re.MULTILINE)
_CONFLICT = re.compile(
    r"conflict|nothing provides|not installable|cannot be provided"
    rf"|{_SOLVER_PROBLEM.pattern}|does not belong to a distupgrade repository",
    re.IGNORECASE | re.MULTILINE)
_NOT_TRANSFER = re.compile(
    "|".join((_DISK_FULL.pattern, _CONFLICT.pattern, repos.KEY_FAILURE_RE)),
    re.IGNORECASE | re.MULTILINE)


_ZYPP_ERROR = 4     # ZYPPER_EXIT_ERR_ZYPP, zypper(8): with a "Problem:", the solver's


def dup_is_stuck(rc: int, text: str) -> bool:
    """Did `dup` find no way to update everything? Nothing was downloaded or installed.
    Never on Leap, whose `update` leaves stuck packages alone already."""
    return not _is_leap() and rc == _ZYPP_ERROR and bool(_SOLVER_PROBLEM.search(text))


def _log_text() -> str:
    """The transaction's output so far, what the log could not take included."""
    if _SYS_LOG is None:
        return ""
    try:
        text = _SYS_LOG.read_text(encoding="utf-8", errors="replace")  # proc writes UTF-8
    except OSError:
        text = ""
    if not proc.UNLOGGED:
        return text
    # The first of them may be cut short in the file already; a whole one follows here.
    return text + "\n" * (text != "" and not text.endswith("\n")) \
        + "".join(f"{line}\n" for line in proc.UNLOGGED)


def _system_upgrade() -> bool:
    """The transaction, with download recovery. Clears both overrides on every exit.

    The clearing is why this wrapper exists: the caller's repo-skip path can run
    the transaction a third time after disabling a repository, and `disable_repo`
    edits the REAL directory — so an attempt still reading the redirected copy
    would not see the repository just disabled (ONEUP-0094 §4.1).
    """
    global REPOSD_OVERRIDE, HOLD_STUCK
    steps.SYS_HELD = False
    try:
        return _system_upgrade_inner()
    finally:
        REPOSD_OVERRIDE = ""
        HOLD_STUCK = False


def _system_upgrade_inner() -> bool:
    global SYS_DL_RC, DL_RECOVERY_TRIED, DL_RETRY_FAILED, HOLD_STUCK
    global REPOSD_OVERRIDE, _SYS_LOG_FIRST, _CDN_REPOSD_DIR, DL_RECOVERED
    SYS_DL_RC = 0
    DL_RETRY_FAILED = False
    ok = _download_pass()
    if not ok and dup_is_stuck(SYS_DL_RC, _log_text()):
        if proc.stop_pending():
            steps.SYS_STOPPED = True           # nothing went wrong, and nothing was installed
            return True
        # Before the CDN retry, which then covers this transaction's download too.
        markers.out("  Some packages cannot be updated yet. Updating the rest and leaving "
                    "those as they are.")
        HOLD_STUCK = steps.SYS_HELD = True
        SYS_DL_RC = 0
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
        steps.SYS_STOPPED = True               # the third safe boundary (ONEUP-0085 §4.2)
        return True
    if _commit_pass():
        return True
    # With contact lost, the install may still be going on, whatever the log shows.
    steps.SYS_PARTIAL = SYS_COMMIT_LOST or parsers.rpm_changed(_log_text())
    return False


_UPGRADE_COUNT = parsers.UPGRADE_COUNT
_INSTALL_COUNT = parsers.INSTALL_COUNT
_FAILED_PKG = re.compile(r"^(?:Preloading|Retrieving): (\S+) \[([^]]*)\]", re.MULTILINE)
# zypper also prints "[..done]" and "[done (1.2 MiB/s)]" (seen in this app's logs).
_CACHED = re.compile(r"^\.*(done( \(.*\))?|already in cache)$", re.IGNORECASE)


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


_HELD_NAMED = 10     # how many held-back packages the closing note names


def _success(refresh_ok: bool) -> None:
    """Interpret a transaction that SUCCEEDED, and only then."""
    log = _log_text()
    if not refresh_ok:
        # The upgrade worked, but off possibly-stale metadata — say so, or a
        # genuinely newer package is silently missed until the next run.
        _note("Couldn't refresh one or more repositories — upgraded from cached "
              "metadata. A future run should refresh cleanly.", "refresh-failed-cached")
    # After an exit 103 the commit runs again and appends to this log, and that rerun
    # may print "Nothing to do." after the first run installed zypper itself. So rpm's
    # own lines decide, not the words alone (ONEUP-0400).
    if "Nothing to do." in log and not parsers.rpm_changed(log) and steps.SYS_HELD:
        # Not up to date: every update there is waits on a stuck package.
        steps.end_step("system", "ok", "done", "nothing could be updated yet")
    elif "Nothing to do." in log and not parsers.rpm_changed(log):
        steps.SYS_COUNT = "0"
        steps.end_step("system", "ok", "up-to-date", "already up to date")
    else:
        steps.SYS_CHANGED = True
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
        # A run that only removed or downgraded has no figure to give, and "0" reads as
        # up to date (ONEUP-0612).
        steps.SYS_COUNT = str(count) if count else ""
        # Read the reboot-reason components now, while the transaction log still
        # exists — it is discarded at the end of this step, long before the
        # reboot check runs.
        steps.SYS_REBOOT_PARTS = parsers.reboot_components(parsers.installed_packages(log))
        if count > 0:
            steps.end_step("system", "ok", "installed", f"{count} package(s) updated", count)
        else:
            steps.end_step("system", "ok", "updated", "packages updated")
    if steps.SYS_HELD:
        held = parsers.held_packages(log)
        names = ", ".join(held[:_HELD_NAMED]) + (", …" if len(held) > _HELD_NAMED else "")
        why = ("Their newest versions do not fit the rest of the system yet, so OneUp left "
               "them as they are and will try again next time.")
        if held:
            _note(f"Not updated this time: {names}. {why}", "packages-held", names)
        else:
            _note(f"Some packages were not updated this time. {why}", "packages-held-unnamed")
    if SYS_SOURCE_SKIPPED:
        _note("One or more software sources could not be read, so any updates they hold are "
              "missing. The log names them. Run the update again later.", "source-skipped")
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
    key_failure = re.search(repos.KEY_FAILURE_RE, text, re.IGNORECASE)
    if systemic and not key_failure:
        code = "repos-failing-systemic"
        hint = ("Several repositories are failing at once — likely a network or system "
                "problem, not a single bad source. Check your connection and retry.")
    elif DL_RETRY_FAILED and not steps.SYS_PARTIAL and _TRANSFER_FAILURE.search(text) \
            and not _DISK_FULL.search(text):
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
    elif key_failure:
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
    elif not steps.SYS_PARTIAL and (failed := _INSTALL_FAILED.search(log)):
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
    if steps.SYS_PARTIAL:
        # Sent before the cause's hint, and the window puts it ahead of every hint:
        # it is what the user must act on first, whatever the cause (ONEUP-0331).
        suffix, command = finish_by_hand_hint()
        markers.hint(
            "system-incomplete" + suffix,
            say="The update stopped part-way, so your system is only partly updated. "
                "Do not restart yet. Run the update again; if it fails again, finish it "
                f"in a terminal with: {command}")
    # The window shows the first hint. A signing key has a fix of its own, so it goes
    # first; any other cause is less use than the names of the sources to skip.
    names = ", ".join(UNREAD_SOURCES)
    unread = (f"These software sources could not be read: {names}. You can skip them and "
              "update the rest.", "sources-failing", names)
    if names and not key_failure:
        _note(*unread)
    if hint:
        markers.out(f"  Hint: {hint}")
        markers.hint(code, *args)
    if names and key_failure:
        _note(*unread)
    if not hint and not names and not steps.SYS_PARTIAL:
        # No pattern named the cause. The window still owes a sentence (testing.md §5).
        markers.hint("system-failed",
                     say="The system update failed. The log has the reason; "
                         "run the update again.")
    steps.end_step("system", "fail", "failed", "zypper reported an error")


def _skip_failed(alias: str) -> None:
    """End the step on a source that would not switch off: nothing was installed."""
    markers.hint("repo-skip-failed", alias,
                 say=f"OneUp could not set aside the '{alias}' source, so it installed "
                     "nothing. The log has the reason; run the update again.")
    steps.end_step("system", "fail", "failed", f"couldn't set aside {alias}")


def _set_aside_failing_sources(opts) -> tuple[bool, bool, str]:
    """After a repo-scoped failure: name the failing sources and act on them.

    Returns (ok, systemic, stuck), `stuck` naming a source that would not switch off,
    or "". Unattended (`--auto-skip-repos`), the culprits are switched off and the
    transaction retried; interactively each is offered as a `REMEDY` and nothing is
    switched off. More than `MAX_SKIP_REPOS` at once, or every source, is
    systemic, not one bad source.
    The caller checks `SYS_STOPPED` after this.
    """
    failing = repos.find_failing_repos()
    if proc.stop_pending():
        # A probe cut short names only some sources, and a Stop is never
        # answered by setting sources aside and running again (ONEUP-0424).
        return False, False, ""
    if not failing:
        return False, False, ""
    # Every source failing is the network, however few there are. Set aside, they would
    # leave a transaction with none, which plans removals (ONEUP-0596).
    aliases = {entry.partition(" ")[0] for entry in failing}
    if len(failing) > MAX_SKIP_REPOS or aliases >= set(repos.enabled_repo_aliases()):
        return False, True, ""
    if not opts.auto_skip:
        for entry in failing:
            markers.marker("REMEDY", "skip-repo", entry.partition(" ")[0])
        UNREAD_SOURCES[:] = sorted(aliases)     # `_failure` words it, beside the cause
        return False, False, ""
    for entry in failing:
        alias, _, reason = entry.partition(" ")
        # Retry only with every failing source out of the way: with one still on, the
        # transaction fails as it just did (ONEUP-0485).
        if not repos.disable_repo(alias, reason):
            # Not switched off because the user stopped the wait for the package lock.
            return False, False, "" if proc.stop_pending() else alias
    return _system_upgrade(), False, ""


def run_system(opts) -> None:
    """The system transaction, with its refresh, its stops and its repo resilience.

    The transaction — NOT the refresh — decides whether the step succeeded. A
    refresh can fail transiently while zypper still upgrades cleanly from cached
    metadata; failing the step then would deny a working update and drop the
    reboot advice for changes that really landed.
    """
    global _SYS_LOG
    UNREAD_SOURCES.clear()
    steps.begin_step("system")
    # An interactive "Skip & update the rest" re-run: set the named sources aside
    # up front, before anything reads them. A source that will not switch off ends
    # the step here: updating with it on is the run the user just declined, and the
    # probe that would name it is off on a --skip-repo run (ONEUP-0421).
    for alias in opts.skip_repos:
        # An empty --skip-repo= names no source, so there is nothing to refuse over.
        if alias and not repos.disable_repo(alias, "manual"):
            if proc.stop_pending():     # the user stopped the wait to switch it off
                steps.end_step("system", "skip", "skipped", "stopped before installing anything")
            else:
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
        steps.end_step("system", "skip", "skipped", "stopped before installing anything")
        return
    # The package model's list for this run, from its own dry run (ONEUP-0335 (d)).
    # The transaction's own lines then move each package on. `change` is sent only
    # when the dry run answered, so the rootless list's lines are as before.
    listing = pending.planned_changes()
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
        steps.end_step("system", "fail", "failed", "couldn't create the transaction log")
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
        if (not ok and not steps.SYS_STOPPED and not steps.SYS_PARTIAL and not opts.skip_repos
                and repos.repo_scoped_failure(_log_text())):
            ok, systemic, stuck = _set_aside_failing_sources(opts)
            if stuck:
                _skip_failed(stuck)
                return
        # The one stop check for the first transaction AND the retry: without it a
        # stopped retry reports the solver's package count as an install that never
        # happened (INV-1).
        if steps.SYS_STOPPED:
            steps.end_step("system", "skip", "skipped", "stopped before installing anything")
            return
        if ok:
            _success(refresh_ok)
        else:
            _failure(systemic, opts.import_keys)
    finally:
        _discard_logs()
