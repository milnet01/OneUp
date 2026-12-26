"""Parse the command line and dispatch one run.

The flag surface is frozen (`docs/design/oneup-2.0.md` §3): every flag
`update_system.sh` accepts, with the same spelling and the same behaviour.

`run` below reproduces the Bash engine's straight-line order, and the ORDER is
the deliverable rather than the pieces: five points in it are load-bearing and
the suite can only see them indirectly. They are named on `run` itself.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import oneup

from . import (
    actions,
    markers,
    parsers,
    privilege,
    proc,
    repos,
    rootops,
    route,
    runstate,
    steps,
    transaction,
)

# The default `--steps=` value and the name `versioning-overrides.md` freezes. Derived,
# so a step added to `steps.LABEL` cannot be missing here or from the help.
ALL_STEPS = ",".join(steps.LABEL)

# Exit codes. 0 and 1 are ordinary; EXIT_USAGE is an unknown flag, a selection with no
# valid step, or a check of steps that have none;
# `privilege.install_exit_handlers` owns 130 and 143 (SIGINT, SIGTERM/SIGHUP).
# `docs/specs/ONEUP-0054-python-engine.md` §4.1.2 pins them, and scopes the fourth — 141 —
# to a `tee` without `-p`. v2 has no `tee`, so the construct that code is read from does
# not exist here and it is deliberately not reproduced; `runstate.py`'s mirror owns what
# replaces it.
EXIT_USAGE = 2


@dataclass
class Options:
    """Everything the command line said, whether or not this stage acts on it."""

    steps: str = ALL_STEPS
    log_file: str | None = None
    check_only: bool = False
    size_step: str = ""
    hold: bool = False
    auth_action: str = ""
    import_keys: bool = False
    skip_repos: list[str] = field(default_factory=list)
    auto_skip: bool = False
    thin_snapshots: bool = False
    restart_units: list[str] = field(default_factory=list)
    notify: bool = False
    sizes: bool = False

    def selected(self, key: str) -> bool:
        """`step_selected`: is this step in `--steps=`?"""
        return f",{key}," in f",{self.steps},"


def usage() -> str:
    """The help text, derived from `update_system.sh`'s `usage`.

    Plain concatenation rather than an f-string: ruff's bandit rules read a long
    interpolated literal as a possible SQL query (S608), and a suppression here
    would be silencing a rule rather than answering it.
    """
    # The repository-skip cap is interpolated rather than written out, as the Bash
    # interpolates $MAX_SKIP_REPOS. Hard-coded here, the sentence had already lost
    # the number while the behaviour kept it — gate G2 caught that (stage 6).
    return (_USAGE_HEAD.replace("{MAX_SKIP}", str(transaction.MAX_SKIP_REPOS))
            .replace("{STEPS}", ", ".join(steps.LABEL))
            + str(runstate.USER_LOG_DIR) + _USAGE_TAIL)


_USAGE_HEAD = """System Updater engine

Usage: oneup-engine [--steps=LIST] [--check [--sizes]] [--notify] [--log=FILE] [--help]

  --steps=LIST   Comma-separated steps to run. Default: all.
                 Available: {STEPS}
  --check        Read-only: report how many updates are available and exit.
                 Runs WITHOUT root, so it is safe for an unattended timer.
  --sizes        With --check, also give each package's download size, read
                 from zypper's cached repository data. Still needs no root.
  --notify       Raise a desktop notification: with --check when updates exist,
                 and at the end of a full run with the outcome. A run that ends
                 before its first step, because the package manager is busy or
                 another update is running, raises none.
  --grant-auth   Opt in to passwordless updates: install a scoped sudoers rule
                 so OneUp's update commands run without a password (stores no
                 password). Asks for your password once to set it up.
  --revoke-auth  Remove that rule — updates prompt for a password again.
  --auth-status  Print whether the passwordless rule is active (@@AUTH@@|on/off).
  --import-keys  Refresh with --gpg-auto-import-keys so a rotated/expired repo
                 signing key is imported for the system upgrade (opt-in per run).
  --skip-repo=ALIAS  Exclude this source from the run: disable it, upgrade the
                 rest, re-enable it. Repeatable.
  --auto-skip-repos  Unattended mode: on a repo-scoped failure, auto-detect and
                 skip the culprit(s) (up to {MAX_SKIP}), then continue.
  --thin-snapshots  Ask snapper to remove old, expendable Btrfs snapshots (its own
                 retention cleanup — keeps the recent ones), then report how many.
  --restart-services=UNIT,…  Restart these services through OneUp's system
                 service, after an update replaced libraries they use.
  --size=system  Report the exact download size of the system update and exit.
                 Asks for your password: zypper works the size out only as root.
  --log=FILE     Write the run log here. Default: """

_USAGE_TAIL = """/<timestamp>.log
  --help         Show this help.

Examples:
  oneup-engine                       # update everything
  oneup-engine --steps=system,cache  # only system packages + cache clean
  oneup-engine --check --notify      # background "updates available?" check
  oneup-engine --check --sizes       # each pending package, with its size"""


def parse(argv: list[str]) -> tuple[Options | None, int]:
    """Parse `argv`. Returns (options, exit-code); options is None when we should exit.

    `--hold` and `--emit-guard` are left out of the help on purpose, as the Bash
    usage leaves them out: `--hold` is the window's, and `--emit-guard` is for the
    suite and for checking a release's guard text, not for a user.
    """
    opts = Options()
    for arg in argv:
        if arg.startswith("--steps="):
            opts.steps = arg.split("=", 1)[1]
        elif arg.startswith("--log="):
            opts.log_file = arg.split("=", 1)[1]
        elif arg == "--check":
            opts.check_only = True
        # A bare `--size=` falls to the unknown-option arm below: its empty value
        # read as false at the dispatch and ran a FULL upgrade (ONEUP-0173).
        elif arg.startswith("--size=") and arg != "--size=":
            opts.size_step = arg.split("=", 1)[1]
        elif arg == "--hold":
            opts.hold = True
        elif arg == "--grant-auth":
            opts.auth_action = "grant"
        elif arg == "--revoke-auth":
            opts.auth_action = "revoke"
        elif arg == "--auth-status":
            opts.auth_action = "status"
        elif arg == "--emit-guard":
            opts.auth_action = "emit-guard"
        elif arg == "--import-keys":
            opts.import_keys = True
        elif arg.startswith("--skip-repo="):
            opts.skip_repos.append(arg.split("=", 1)[1])
        elif arg == "--auto-skip-repos":
            opts.auto_skip = True
        elif arg == "--thin-snapshots":
            opts.thin_snapshots = True
        # A bare `--restart-services=` falls to the unknown-option arm, as `--size=` does.
        elif arg.startswith("--restart-services=") and arg != "--restart-services=":
            opts.restart_units = arg.split("=", 1)[1].split(",")
        elif arg == "--notify":
            opts.notify = True
        elif arg == "--sizes":
            opts.sizes = True
        elif arg in ("--help", "-h"):
            markers.out(usage())
            return None, 0
        else:
            markers.err(f"Unknown option: {arg}")
            markers.err(usage())
            return None, EXIT_USAGE
    return opts, 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    opts, code = parse(args)
    if opts is None:
        return code

    # Before the log mirror, or the re-exec'd process installs a second one.
    _reexec_under_inhibitor(opts, args)

    # Mirror the whole run to its log, for EVERY mode. The Bash installs its
    # `tee` above every dispatch, so `--check`, `--size`, `--thin-snapshots` and
    # the auth actions are all logged. Installed after the parse guard above, so
    # `--help` and an unknown flag still write nothing — the Bash's own order.
    log_file = runstate.resolve_log_path(opts.log_file)
    runstate.install_log_mirror(Path(log_file))

    # The selection and its rejection sit ABOVE every dispatch, exactly where the
    # Bash puts them: a `--steps=sytem` typo must be refused whatever mode was
    # asked for, and "ran nothing, all clear" is the one answer an update checker
    # must never give. Inside the run driver it would reach `--check` as
    # `@@CHECK@@|TOTAL|0` and exit 0.
    run_keys = [key for key in steps.LABEL if opts.selected(key)]
    if not run_keys:
        markers.err(f'No valid update steps selected (got --steps="{opts.steps}").')
        markers.err(f"Valid steps: {ALL_STEPS}")
        return EXIT_USAGE
    # The rest still run: a script that has always passed an extra name keeps working. But
    # the name is said, or a typo reads as a step that ran (ONEUP-0494).
    unknown = [key for key in opts.steps.split(",") if key and key not in steps.LABEL]
    if unknown:
        markers.err(f"Ignoring unknown step(s): {', '.join(unknown)}. Valid steps: {ALL_STEPS}")
    if opts.check_only and not actions.CHECKABLE.intersection(run_keys):
        markers.err(f"Nothing to check: --check cannot look ahead for {', '.join(run_keys)}. "
                    "Those steps only do their work in a run.")
        return EXIT_USAGE
    steps.TOTAL = len(run_keys)

    privilege.install_exit_handlers()
    privilege.IMPORT_KEYS = opts.import_keys

    if opts.auth_action == "status":
        return actions.auth_status()
    if opts.auth_action == "emit-guard":
        return actions.emit_guard()
    if opts.auth_action == "grant":
        return actions.grant_auth()
    if opts.auth_action == "revoke":
        return actions.revoke_auth()
    if opts.thin_snapshots:
        return actions.thin_snapshots()
    if opts.restart_units:
        return actions.restart_services(opts.restart_units)
    if opts.check_only:
        return actions.check(opts)

    runstate.discard_future_stop()
    held_auth = False
    if opts.size_step:
        actions.HOLDING = opts.hold
        size_rc = actions.run_size(opts.size_step)
        if not (opts.hold and size_rc == 0):
            return size_rc
        # A go-ahead falls THROUGH into the run below, reusing the credential
        # this process already cached — which is the whole fix. A hold that ends
        # with no go-ahead — Cancel, the ceiling, a departed window, or a hold
        # file that could not be written or read — ends the process with status 0.
        # None of those is a failure, because the job this process was started
        # for — quoting the size — succeeded and was already reported. A
        # go-ahead the membership check REFUSES ends the process too, but as an
        # error, and it must not fall through: the selection has not been
        # re-derived and start-up's default is all five steps, so a tampered
        # go.request would become a full system upgrade.
        asked = runstate.hold_for_go_ahead(
            log_file, actions.HOLD_SIZE, _LAUNCH_PID, _WINDOW_PID, _poll_seconds())
        if asked is None:
            markers.marker("DONE", "ok")      # withheld by size_delivered, emitted here
            return 0
        adopted = _adopt_go_ahead(opts, asked)
        if adopted is None:
            # A go-ahead that ARRIVED and was refused is not a Cancel. Reporting it as
            # one would leave a tampered or corrupted authorisation with no trace, and
            # the window showing success for a run that never started (ONEUP-0150).
            markers.err("Refused an update request that named no valid step; nothing was run.")
            markers.hint(
                "go-ahead-unverified",
                say="OneUp could not verify the request to start the update, so nothing was "
                "changed. Press Update again.")
            markers.marker("DONE", "errors")
            return 1
        run_keys = adopted
        held_auth = True

    return run(opts, run_keys, log_file, held_auth)


def _passed_pid(name: str, default: int) -> int:
    """A pid `_reexec_under_inhibitor` passed on, or `default` when none was.
    Popped, so nothing this engine starts inherits it."""
    value = os.environ.pop(name, "")
    return int(value) if value.isdecimal() else default


# Captured once, at start-up. Re-reading a parent id later can never fire: it is
# not refreshed on reparenting, and systemd reparents a user session's orphans to
# `systemd --user` rather than to pid 1 (`CLAUDE.md` §6). Under the inhibitor our
# parent is the systemd-inhibit wrapper, so the window's pid and the pid the
# window started come from the re-exec instead (ONEUP-0238).
_WINDOW_PID = _passed_pid("ONEUP_WINDOW_PID", os.getppid())
_LAUNCH_PID = _passed_pid("ONEUP_LAUNCH_PID", os.getpid())


def _poll_seconds() -> float:
    """How often the hold looks for an answer — the stop poll's own interval, checked
    where it is read (ONEUP-0419)."""
    return transaction.STOP_POLL_SECONDS


def _adopt_go_ahead(opts: Options, asked: str | None) -> list[str] | None:
    """Adopt a go-ahead's step list, or refuse the whole thing.

    Deliberately STRICTER than `--steps=`, and reusing that path would be a
    security defect: `--steps=` drops an unknown key and only refuses when every
    key is unknown, so `cache,../../evil` would run the cache step and
    report success. `--steps=` is a flag a person types; a `go.request` is an
    authorisation read by a root process (ONEUP-0044 §4.6, INV-8).

    Membership of the label map is the check, never a shape test on the
    characters: a shape check passes anything well-formed, where membership of a
    closed vocabulary is the property actually wanted.

    The whole selection is re-derived. Setting `opts.steps` alone looks right and
    runs all five, because the run path iterates the derived keys and
    `request_size` passes no `--steps=` — INV-6 catches it.
    """
    if not asked:
        return None
    if any(key not in steps.LABEL for key in asked.split(",")):
        return None
    opts.steps = asked
    run_keys = [key for key in steps.LABEL if opts.selected(key)]
    if not run_keys:
        return None
    steps.TOTAL = len(run_keys)
    steps.STEP_INDEX = 0
    return run_keys


def _reexec_under_inhibitor(opts: Options, argv: list[str]) -> None:
    """Hold a shutdown inhibitor for the whole run, by re-exec (ONEUP-0086).

    zypper runs as ROOT inside the user's session cgroup and `systemd --user`
    may not kill root processes, so a logout or reboot asked for mid-run waits
    on something it can never stop: a black screen that never reboots, until
    the user holds the power button — the worst possible moment to cut power to
    an rpm transaction. A block-mode inhibitor turns that silent hang into a
    visible prompt naming OneUp, which the user can still override.

    Re-exec rather than a background lock-holder, so the lock lives exactly as
    long as this process and nothing is left behind if we are `SIGKILL`ed
    (`docs/standards/security.md` §2.4).

    Probed, never assumed: `systemd-inhibit` exits WITHOUT running its command
    when it cannot take the lock (no logind, a container, a locked-down
    session), so a missing or non-working tool must degrade to "no inhibitor",
    never to "no run".

    Re-exec as `sys.executable -m oneup.engine`, not `sys.argv[0]`: the Bash's
    `"$0"` is a runnable script and ours is `.../oneup/engine/__main__.py`,
    which cannot be re-run directly because its relative imports break.
    """
    if os.environ.get("ONEUP_INHIBITED"):
        return
    if opts.auth_action or opts.check_only:
        return
    # `--size` alone is a read-only price quote and needs no lock. `--size --hold`
    # is NOT that: it falls through into the full transaction (ONEUP-0044 §4.5) and
    # is the GUI's ordinary Update path, so it is inhibited like any other run.
    if opts.size_step and not opts.hold:
        return
    # The probe asks for exactly the lock the exec takes (ONEUP-0395). Blocking sleep
    # is a separate permission from blocking shutdown, so a probe for shutdown alone
    # could pass where the real call then refused, ran nothing, and the update never ran.
    lock = ["--what=shutdown:sleep", "--mode=block", "--who=OneUp"]
    try:
        if not proc.succeeds(["systemd-inhibit", *lock, "--why=probe", "true"]):
            return
    except OSError:
        return                                    # not installed at all
    os.environ["ONEUP_INHIBITED"] = "1"
    # The real systemd-inhibit FORKS its command, so the engine we become is the
    # wrapper's child: this pid stays with the wrapper, and this parent is the
    # window. Pass both on, or a held preview names a pid the window never started
    # and watches a wrapper that lives exactly as long as it does (ONEUP-0238).
    os.environ["ONEUP_LAUNCH_PID"] = str(os.getpid())
    os.environ["ONEUP_WINDOW_PID"] = str(os.getppid())
    # And when the run began: Stop is live in the window from the first process on.
    os.environ["ONEUP_BEGAN"] = repr(runstate.began())
    # `-P` keeps the current directory off the path, so name the folder this package is in:
    # run from a checkout, nothing else would lead the new process to it.
    paths_were = os.environ.get("PYTHONPATH")
    root = str(Path(oneup.__path__[0]).resolve().parent)
    os.environ["PYTHONPATH"] = root + (os.pathsep + paths_were if paths_were else "")
    with contextlib.suppress(OSError):
        # S607: a bare name, on purpose — the probe two lines up ran the same
        # name through PATH, so resolving it here would answer a different question.
        os.execvp("systemd-inhibit", [  # noqa: S606,S607 — fixed argv, probed above
            "systemd-inhibit", *lock,
            "--why=Installing updates — interrupting now can leave packages "
            "half-installed",
            sys.executable, "-P", "-m", "oneup.engine", *argv,
        ])
    # The exec failed, so this process runs on uninhibited: its children must not
    # inherit a claim that they were wrapped (ONEUP-0425).
    for name in ("ONEUP_INHIBITED", "ONEUP_LAUNCH_PID", "ONEUP_WINDOW_PID", "ONEUP_BEGAN",
                 "PYTHONPATH"):
        os.environ.pop(name, None)
    if paths_were is not None:
        os.environ["PYTHONPATH"] = paths_were


def _pre_update_snapshot() -> None:
    """Record a rollback point, and enumerate recent ones for the picker.

    Read-only apart from the labelled `snapper create`: Tumbleweed already
    auto-snapshots around zypper, but a named entry is unambiguous. The
    description, date included, is built by `rootops`' `snapshot-create`, so the
    service's clock dates it on that route (ONEUP-0249 §4.2).
    """
    if not shutil.which("snapper"):
        return
    rc, snap_id = privilege.root("snapshot-create")
    snap_id = snap_id.strip()
    # ONEUP-0147: only a create that SUCCEEDED may fall back to the listing. After a
    # failed create the newest listed snapshot predates this run, and reporting it
    # as SNAPSHOT would offer a rollback that discards everything since.
    if rc != 0:
        snap_id = ""
        markers.out("Couldn't create a pre-update snapshot, so this run has no "
                    "restore point of its own.")
    elif not snap_id:
        _, listing = privilege.root("snapshot-list", {"csv": False})
        tail = listing.splitlines()
        snap_id = tail[-1].split()[0] if tail and tail[-1].split() else ""
    # Only a number names a snapshot, whether create printed it or the listing did,
    # as the picker's loop below requires. Anything else is an error or a heading
    # (ONEUP-0188, ONEUP-0429).
    if not snap_id.isdecimal():
        snap_id = ""
    if snap_id:
        markers.out(f"Pre-update snapshot #{snap_id} recorded  "
                    f"(roll back with: sudo snapper rollback {snap_id})")
        markers.marker("SNAPSHOT", snap_id)
    # ONEUP-0020: the newest restore points, for the GUI's rollback picker. Only
    # the id is trusted downstream; the date and description are display-only.
    # Snapshot 0 is the live "current" pseudo-entry and is not a rollback target.
    _, csv = privilege.root("snapshot-list", {"csv": True})
    rows = []
    for line in csv.splitlines()[1:]:
        fields = line.split(",")
        if len(fields) < 3 or not fields[0].isdecimal() or fields[0] == "0" or not fields[1]:
            continue
        desc = line.split(",", 2)[2]
        if desc.startswith('"'):
            desc = desc[1:]
        if desc.endswith('"'):
            desc = desc[:-1]
        rows.append((fields[0], fields[1], desc))    # the emitter rewrites any `|`
    for row in rows[-12:]:
        markers.marker("SNAPSHOT_ITEM", *row)


_LOW_DISK = 2 * 1024 * 1024 * 1024        # recommend at least 2 GiB free
SNAP_WARN_COUNT = 25                      # warn once this many snapshots have piled up


def _preflight() -> None:
    """Read-only warnings BEFORE anything changes: disk, snapshots, repositories."""
    for mount in ("/", "/var"):
        rc, out = proc.run(["df", "-PB1", mount])
        rows = out.splitlines()
        if rc != 0 or len(rows) < 2:
            continue
        fields = rows[1].split()
        if len(fields) < 4 or not fields[3].isdecimal():
            continue
        avail = int(fields[3])
        if avail >= _LOW_DISK:
            continue
        human = steps.human_bytes(avail)
        markers.out(f"  ! Low disk space on {mount}: only {human} free "
                    f"(recommend at least {_LOW_DISK // 2**30} GiB).")
        markers.marker("DISK", "warn", mount, human)
    # Btrfs snapshots accumulate around every zypper transaction and can quietly
    # fill the root filesystem. Count is the honest signal: Btrfs shares extents
    # copy-on-write, so a byte figure would overcount.
    if shutil.which("snapper"):
        _, listing = privilege.root("snapshot-list", {"csv": False})
        # Row 0 is the live system, not a restore point (ONEUP-0494). snapper may mark
        # the number of the booted or the default snapshot with a sign after it.
        numbers = [ln.split()[0].rstrip("*+-") for ln in listing.splitlines() if ln.strip()]
        count = len([number for number in numbers if number != "0"])
        if count >= SNAP_WARN_COUNT:
            markers.out(f"  ! {count} system restore points (snapshots) stored — these build up")
            markers.out("    with each update and can use a lot of disk space; "
                        "consider thinning them.")
            markers.marker("SNAPSHOTS", "warn", count)
    # Duplicate repository URLs are a frequent source of update conflicts.
    _, listing = proc.run(["zypper", "--non-interactive", "lr", "-u"])
    seen: dict[str, int] = {}
    for line in listing.splitlines():
        fields = line.split("|")
        if len(fields) < 6:
            continue
        url = fields[-1].replace(" ", "")
        if url and url != "URI":
            seen[url] = seen.get(url, 0) + 1
    dupes = [u for u, n in seen.items() if n > 1]
    if dupes:
        markers.out("  ! Duplicate repository URL(s) detected — a common cause of conflicts:")
        for url in dupes:
            markers.out(f"      {url}")
        # URLs never contain spaces, so a space-join survives the single marker line.
        markers.marker("REPO", "warn", "duplicate", ' '.join(dupes))


def _reboot_and_services() -> tuple[str, str, str, str]:
    """The reboot verdict, its English `why`, and the services split into safe and risky.

    Not a plain getter: it also sends `@@INSTALLED@@`, `@@REBOOT@@` and, when there are
    any, `@@SERVICES@@`, and it runs `zypper needs-rebooting` and, as root,
    `restart-list`. So call it once, at the end of the run.
    """
    # `reason` is the marker's: component codes space-separated, or one standalone
    # code (ONEUP-0072 §4.1). `why` is the same thing in English for the summary.
    reboot, reason, why = "no", "", ""
    # A part-updated system advises neither, whatever needs-rebooting says: restarting
    # it, or a service on it, is what the part-updated hint warns against (ONEUP-0330).
    if shutil.which("zypper") and not steps.SYS_PARTIAL:
        # zypper exits EXACTLY 102 when a reboot is advised. Any OTHER non-zero
        # code means the check itself failed (the lock was held, say) — reading
        # that as "reboot needed" would make a blocked run nag forever.
        if proc.run(["zypper", "needs-rebooting"], merge_stderr=True)[0] == 102:
            reboot = "yes"
            if steps.SYS_REBOOT_PARTS:
                reason = " ".join(steps.SYS_REBOOT_PARTS)
                why = parsers.reboot_phrase(steps.SYS_REBOOT_PARTS)
            elif steps.SYS_CHANGED:
                reason, why = "core-packages-updated", "core system packages were updated"
            # Otherwise an earlier update left the reboot pending: advised with no
            # reason, since this run updated nothing to name (ONEUP-0425).
    if reboot == "no" and steps.FW_CHANGED:
        reboot, reason, why = "yes", "firmware-updated", "firmware was updated"
    markers.marker("INSTALLED", steps.SYS_COUNT,
                   "yes" if steps.SYS_CHANGED else "no",
                   "yes" if steps.FW_CHANGED else "no")
    # The reason is appended only when a reboot is advised, so the no-reboot
    # marker stays exactly "@@REBOOT@@|no" — the reason is an optional field.
    markers.marker("REBOOT", reboot, reason or None)

    services = safe = risky = ""
    if (steps.SYS_CHANGED and reboot == "no" and not steps.SYS_PARTIAL
            and shutil.which("zypper")):
        rc, raw = privilege.root("restart-list")
        # Never our own service: its restart would wait for the job that asks for it
        # (ONEUP-0599). It exits when idle, so the next run starts the new one.
        services = " ".join(s for s in raw.split() if s != rootops.OWN_UNIT)
        if rc != 0:
            # zypper's reason goes to stderr, which the log does not carry, so a failed
            # check would otherwise leave no trace at all (ONEUP-0295).
            markers.out(f"  Could not check which services need restarting "
                        f"(zypper ps exited {rc}). zypper ps needs the lsof package; "
                        f"if it is missing: sudo zypper install lsof")
        if services:
            markers.marker("SERVICES", services)
        # The marker above deliberately still carries every session-critical
        # name: the window does its own split and marker-protocol.md §5.1
        # freezes the field. Only the printed advice below is split.
        for svc in services.split():
            if rootops.session_critical(svc):
                risky += (" " if risky else "") + svc
            else:
                safe += (" " if safe else "") + svc
    return reboot, why, safe, risky


_ICON = {"ok": "OK  ", "skip": "SKIP", "fail": "FAIL"}


def _summary(opts: Options, run_keys: list[str], reboot: str, why: str,
             safe: str, risky: str) -> None:
    """The closing block: per-step outcomes, what was installed, and `@@DONE@@`."""
    markers.out("")
    markers.out("==========================================")
    markers.out("               Summary                    ")
    markers.out("==========================================")
    for key in run_keys:
        status = steps.RESULT.get(key, "skip")
        detail = steps.DETAIL.get(key, "")
        secs = steps.SECS.get(key, 0)
        icon = _ICON.get(status, "?   ")
        tail = f"   ({detail})" if detail else ""
        markers.out(f"  [{icon}] {steps.LABEL[key]:<26} {secs:3d}s{tail}")
    markers.out("------------------------------------------")
    if steps.SYS_PARTIAL:
        markers.out("  Updates installed: the system is only partly updated — do not "
                    "restart yet; run the update again.")
    elif opts.selected("system"):
        if steps.SYS_COUNT == "0":
            markers.out("  Updates installed: none — system was already up to date.")
        elif steps.SYS_COUNT:
            markers.out(f"  Updates installed: {steps.SYS_COUNT} system package(s).")
        elif steps.SYS_CHANGED:
            markers.out("  Updates installed: yes (system packages updated).")
        elif steps.SYS_HELD and steps.RESULT.get("system") == "ok":
            markers.out("  Updates installed: none — the ones there are must wait.")
    if steps.FW_CHANGED:
        markers.out("  Firmware: updates applied.")
    if steps.FLATPAK_UPDATED > 0:
        markers.out(f"  Flatpak: {steps.FLATPAK_UPDATED} app(s) updated.")
    if steps.ORPHANS_REMOVED > 0:
        markers.out(f"  Leftover packages: {steps.ORPHANS_REMOVED} removed.")
    markers.out("------------------------------------------")
    if steps.ERRORS > 0:
        markers.out(f"  Finished with {steps.ERRORS} error(s) — see the log above.")
        markers.marker("DONE", "errors")
    elif proc.stop_announced():
        # Not "ok": the run did not do what was asked of it. Not "errors"
        # either — nothing went wrong. The window reports it as stopped.
        markers.out("  Stopped at your request — the steps above are all that ran.")
        markers.marker("DONE", "stopped")
    else:
        markers.out("  All selected steps completed cleanly.")
        markers.marker("DONE", "ok")
    if reboot == "yes":
        markers.out("")
        markers.out(f"  ! A REBOOT is recommended — {why}." if why
                    else "  ! A REBOOT is recommended — an earlier update still needs it.")
    elif safe or risky:
        if safe:
            markers.out("")
            markers.out("  ! No reboot needed for these services, but they should "
                        "restart to use the")
            markers.out(f"    new libraries:  {safe}")
        # ONEUP-0115: where the honest answer is a reboot, say so in the same
        # words the reboot path uses, rather than naming units under a heading
        # that has just said no reboot is needed.
        if risky:
            markers.out("")
            markers.out("  ! A REBOOT is recommended — these hold replaced libraries, "
                        "and restarting")
            markers.out("    them would BREAK OR END your desktop session:")
            markers.out(f"      {risky}")


def _notify(opts: Options, log_file: str) -> None:
    """The end-of-run desktop notification, for the unattended weekly timer."""
    if not opts.notify:
        return
    # Unattended auto-skip sets a source aside silently, and this notification is
    # the ONLY place a nobody's-watching run reports it — so name it here.
    skip_note = (f" (skipped: {' '.join(repos.DISABLED)} — will retry next time)"
                 if repos.DISABLED else "")
    held_note = " Some packages wait for a later update." if steps.SYS_HELD else ""
    if steps.ERRORS > 0:
        actions.notify_send("Update failed",
                            f"One or more steps failed — see the log: {log_file}")
    elif proc.stop_announced():
        actions.notify_send("Update stopped",
                            f"What was already installed is still installed.{held_note}{skip_note}")
    elif steps.SYS_COUNT and steps.SYS_COUNT != "0":
        actions.notify_send("Update complete",
                            f"{steps.SYS_COUNT} system package(s) installed.{held_note}{skip_note}")
    elif steps.SYS_CHANGED or steps.FW_CHANGED or steps.FLATPAK_UPDATED > 0:
        actions.notify_send("Update complete", f"Updates were installed.{held_note}{skip_note}")
    elif steps.SYS_HELD:
        actions.notify_send("Updates are waiting",
                            "The new versions do not fit the rest of the system yet. "
                            f"OneUp will try again next time.{skip_note}")
    else:
        actions.notify_send("Already up to date", f"No updates were needed.{skip_note}")


def _wait_for_lock() -> str | None:
    """`repos.lock_holder`, waited on for up to `BUSY_WAIT_SECONDS` on the service route.

    There a check's dry run may hold zypp's lock for a while, so an update started
    meanwhile waits rather than stopping as busy — and so it waits for YaST or a
    hand-run zypper too, by the user's choice (ONEUP-0329 §4.7, §3 item 9). The sudo
    route runs no check's dry run, and still stops at once (ONEUP-0039).

    A Stop pressed meanwhile ends the wait at once (ONEUP-0394): `run` then reports
    the run as stopped, not busy.
    """
    holder = repos.lock_holder()
    if not holder or privilege.chosen_route() != route.SERVICE:
        return holder
    give_up = time.monotonic() + privilege.BUSY_WAIT_SECONDS
    pid, _, name = holder.partition(" ")
    markers.out(f"Waiting for {name or 'another program'} (process {pid}) to finish…")
    while holder and time.monotonic() < give_up and not runstate.stop_since_begun():
        time.sleep(privilege.BUSY_POLL_SECONDS)
        holder = repos.lock_holder()
    return holder


def run(opts: Options, run_keys: list[str], log_file: str, held_auth: bool = False) -> int:
    """One full run, in the Bash's order — which is itself the deliverable.

    Five points where the order is load-bearing and the suite can only see it
    indirectly: `sudo_init` before `release_zypper_lock`; `run.state` written
    only once the run is definitely going ahead, after the lock-holder check;
    the pre-update snapshot before the pre-flight warnings; the banner
    after both, which reads oddly and is where the Bash prints it; and — above
    this function, in `main` — the inhibitor re-exec before the log mirror, or
    the re-exec'd process installs a second one.

    Do not "tidy" the banner back to the top of the run: it is console text, so no
    marker test would see it move, and `update_system.sh`, which is frozen, prints
    it here (ONEUP-0054 stage 6).
    """
    # Firmware elevates through polkit on its own; every other root step reuses
    # the cached credential, so we only bootstrap when a sudo step is selected.
    needs_sudo = any(opts.selected(k) for k in ("system", "flatpak", "orphans", "cache"))
    # A held preview already authenticated in THIS process, so `sudo_init` is not
    # run again: it would repeat the interactive validate. A second keep-alive is
    # not the risk here — `_start_keepalive` refuses to start one while the first
    # is running, and that refusal is what keeps INV-9 (ONEUP-0041, security.md
    # §2.4).
    if needs_sudo and not held_auth:
        privilege.sudo_init()
    if needs_sudo:
        repos.release_zypper_lock()

    # Anything else holding the lock would make every zypper step fail for one
    # reason, so say that reason once and stop rather than reporting a pile of
    # failures (ONEUP-0039). A Flatpak- or firmware-only run is unaffected.
    needs_zypper = any(opts.selected(k) for k in ("system", "orphans", "cache"))
    if needs_zypper:
        holder = _wait_for_lock()
        if holder and runstate.stop_since_begun():
            proc.announce_stop()
            markers.out("  Stopped at your request — nothing was changed.")
            markers.marker("DONE", "stopped")
            return 0
        if holder:
            holder_pid, _, raw_name = holder.partition(" ")
            holder_name = raw_name or "another program"
            markers.out(f"The package manager is busy: {holder_name} "
                        f"(process {holder_pid}) is using it.")
            markers.out("Nothing has been changed. Try again once it has finished.")
            markers.hint(
                *(("package-manager-busy", holder_pid, raw_name) if raw_name
                  else ("package-manager-busy-unnamed", holder_pid)),
                say="Something else is installing or removing software right now — "
                f"{holder_name} (process {holder_pid}). That is often OneUp's own earlier "
                "run still finishing in the background; it clears on its own. Nothing was "
                "changed, so just run the update again in a minute.")
            markers.marker("DONE", "errors")
            return 1

    # From here the run is definitely going ahead, so record it: a window
    # starting up can then find a run already in flight and follow its log
    # rather than offering a Run button that could only fail on the lock.
    # The derived keys, not `opts.steps`: `--steps=` drops an unknown key, and the
    # window counts and judges the run by this line.
    other_engine = runstate.claim_run_state(log_file, ",".join(run_keys))
    if other_engine is not None:
        # Another live engine owns the record (ONEUP-0145). Taking it over would
        # leave whichever run outlives the other with a Stop that can never fire.
        markers.out(f"OneUp is already running an update (process {other_engine}).")
        markers.out("Nothing has been changed. Follow that run in the OneUp window, "
                    "or wait for it to finish.")
        markers.hint(
            "oneup-already-running", other_engine,
            say=f"Another OneUp update is already running (process {other_engine}). "
            "Nothing was changed. Open OneUp to follow it, or run the update again once "
            "it has finished.")
        markers.marker("DONE", "errors")
        return 1
    if not runstate.owns_run_state():
        # stop_pending reads the record as the run's start, so without one no Stop
        # can land. The Bash engine says the same (ONEUP-0429).
        markers.out("Couldn't record this run, so OneUp's Stop button cannot reach it. "
                    "The update goes ahead anyway.")
    if needs_zypper:
        repos.restore_stranded()

    if opts.selected("system"):
        _pre_update_snapshot()
        _preflight()

    markers.out("")
    markers.out("########################################################")
    markers.out("#            Starting System Update                    #")
    markers.out(f"#   Steps: {opts.steps}")
    markers.out(f"#   Log:   {log_file}")
    markers.out("########################################################")

    for key in run_keys:
        if proc.stop_pending():
            break
        _DISPATCH[key](opts)
        if steps.SYS_STOPPED:
            # Said here because a download that ended on a signal need have no stop.request
            # behind it, and the run then read as finished cleanly (ONEUP-0482).
            proc.announce_stop()
            break
        if steps.SYS_PARTIAL:
            # rpm changed some packages and then failed: removing "leftovers" or
            # flashing firmware on a part-updated system can do harm the run cannot
            # undo, so no later step starts (`docs/standards/testing.md` §5 item 2).
            break

    reboot, why, safe, risky = _reboot_and_services()
    _summary(opts, run_keys, reboot, why, safe, risky)
    _notify(opts, log_file)
    markers.out(f"  Log saved: {log_file}")
    markers.out("==========================================")
    # Non-zero when anything failed, so the window can colour the run.
    return 1 if steps.ERRORS else 0


# One entry per `steps.LABEL` key; the suite checks that the two agree. A new step also
# needs its place in `run`'s `needs_sudo` and `needs_zypper`.
_DISPATCH = {
    "system": lambda opts: transaction.run_system(opts),
    "flatpak": lambda _opts: steps.run_flatpak(),
    "firmware": lambda _opts: steps.run_firmware(),
    "orphans": lambda opts: steps.run_orphans(opts),
    "cache": lambda _opts: steps.run_cache(),
}


if __name__ == "__main__":
    sys.exit(main())
