"""The runs that are not an update.

`--auth-status`, the `--emit-guard` that proves a guard is current, the
read-only `--check`, `--size=`, the grant/revoke pair, `--thin-snapshots` and
`--restart-services=`.
The hold that `--size --hold` waits in is `runstate.py`'s: it writes a state
file, so it belongs beside the others.
"""

from __future__ import annotations

import os
import pwd
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from .. import APP_ID, APP_NAME
from . import markers, parsers, pending, privilege, proc, repos, steps, transaction

if TYPE_CHECKING:  # the run-time import would be a cycle — `__main__` imports this module
    from .__main__ import Options

# Overridable so the suite points them at throwaway paths, never real /etc.
AUTH_FILE = Path(os.environ.get("ONEUP_AUTH_FILE") or "/etc/sudoers.d/oneup")

# /usr/libexec per FHS 3.0 (Tumbleweed since 2020), /usr/lib on Leap 15.x. Every
# guard path derives from these two, so revoke sweeps wherever a grant could have
# put one. The window's `gui/auth.py` `OLD_GUARDS` mirrors `_SYSTEM_GUARDS`.
_GUARD_DIRS = ("/usr/libexec", "/usr/lib")
_GUARD_NAME = "oneup-download-guard"
_SYSTEM_GUARDS = tuple(f"{folder}/{_GUARD_NAME}" for folder in _GUARD_DIRS)
GUARD_DIR = _GUARD_DIRS[0] if Path(_GUARD_DIRS[0]).is_dir() else _GUARD_DIRS[1]
GUARD_FILE = Path(os.environ.get("ONEUP_GUARD_FILE") or f"{GUARD_DIR}/{_GUARD_NAME}")
# Where sudo reads its policy: a drop-in under either is live.
_LIVE_POLICY = ("/etc/", "/usr/etc/")


def _unfit_for_live_rule() -> str | None:
    """Why a rule sudo reads may not be written now, or None when it may.

    `ONEUP_GUARD_FILE` and `ONEUP_SYSTEM_PATH` are the suite's seams. Left exported,
    the first put a guard in a folder the user owns — root-owned, yet replaceable —
    into a live NOPASSWD rule with any arguments (ONEUP-0419), and the second chose
    the binaries that rule names (ONEUP-0471). A drop-in outside `_LIVE_POLICY` is the
    suite's sandbox, which sudo never reads, so both are accepted there.
    """
    if not os.path.realpath(AUTH_FILE).startswith(_LIVE_POLICY):
        return None
    if str(GUARD_FILE) not in _SYSTEM_GUARDS:
        return (f"The download helper path {GUARD_FILE} is not one of the system's "
                "own, so no live rule may name it. Unset ONEUP_GUARD_FILE.")
    if privilege.SYSTEM_PATH_OVERRIDDEN:
        return ("The system folders are overridden, so no live rule may name what is "
                "found in them. Unset ONEUP_SYSTEM_PATH.")
    return None

def auth_cmnds() -> str | None:
    """The granted scope, written in ONE place (ONEUP-0092).

    Built from the binaries actually present on THIS machine, so each rule
    matches the exact path sudo will resolve. zypper is required; the optional
    ones are skipped when absent. Returns None when the scope cannot be built —
    a bare command name makes visudo reject the whole file.
    """
    zypper = privilege.system_which("zypper")
    if not zypper:
        return None
    cmds = [zypper]                                    # any zypper subcommand
    for name in ("snapper", "flatpak"):                # snapper create/list, flatpak update
        found = privilege.system_which(name)
        if found:
            cmds.append(found)
    systemctl = privilege.system_which("systemctl")
    if systemctl:
        cmds.append(f"{systemctl} stop packagekit")
    # The engine pins the locale via `sudo env LC_ALL=C zypper …`. sudo resolves the
    # command (env) to a path but matches the REST of the argv literally, so this
    # pattern's second word must be the bare `zypper` the engine typed, not its path.
    env = privilege.system_which("env")
    if env:
        cmds.append(f"{env} LC_ALL=C zypper *")
    # Both argvs are written once, in privilege.py, and read by the call site AND by
    # this rule (ONEUP-0092 §4.2). `None` means the binary is absent — refuse the whole
    # rule rather than emit a bare name, which visudo rejects outright, taking the
    # user's working sudoers with it.
    refresh, cache_du = privilege.REFRESH_SUDO_ARGV, privilege.CACHE_DU_ARGV
    if refresh is None or cache_du is None:
        return None
    # The budget lands in the one slot a wildcard would make exploitable, and it arrives
    # from the environment, so it is pinned to digits rather than trusted: `5 *` would
    # generate `timeout 5 * zypper *`, which visudo accepts and which
    # `timeout 5 /bin/sh -c 'zypper x'` then satisfies.
    if not refresh[1].isdecimal():
        return None
    cmds.append(" ".join(refresh) + " *")   # timeout <budget> zypper …
    cmds.append(" ".join(cache_du))         # exactly this
    cmds.append(str(GUARD_FILE))                           # any args: the guard restricts itself
    return ", ".join(cmds)


def download_guard_src() -> str | None:
    """The download guard's text — the single source, and the bytes that get installed.

    Compared byte-for-byte by `guard_current`, so every edit here re-grants for
    every user (`docs/standards/security.md` §5.7). It must also stay identical
    to `update_system.sh`'s `download_guard_src`: a guard granted by either
    engine has to read as current to the other. Its stop-and-reap loop has a
    second copy in `transaction._STOP_WRAPPER`, kept apart for that reason: a fix to
    one is owed to the other.
    """
    zypper = privilege.system_which("zypper")
    if not zypper:
        return None
    scope = auth_cmnds()
    if scope is None:
        return None
    # `# oneup-auth-scope:` is what makes this file a version stamp for the drop-in beside
    # it: the drop-in is 0440 root-only, so the engine cannot read back what it granted,
    # but both files are written by the same grant and this one is world-readable.
    return f"""#!/bin/bash
# Installed by OneUp's "remember my authorization" setting (ONEUP-0092). Runs the package
# download as root so a Stop request can reach zypper, which an unprivileged parent cannot
# signal. It can exec exactly one program — the zypper below — so granting it in sudoers
# grants no more than the drop-in's own zypper entry.
# Delete it (or turn the setting off in OneUp) to revoke.
# oneup-auth-scope: {scope}
export LC_ALL=C
stop_file="$1"; run_state="$2"; poll="$3"
[[ "$4" == zypper ]] || {{ echo "oneup-download-guard: refusing to run '$4'" >&2; exit 2; }}
shift 4
"{zypper}" "$@" --download-only &
z=$!
# A signal to this wrapper alone must not leave its zypper running as root (ONEUP-0429).
reap() {{ kill -TERM "$z" 2>/dev/null; wait "$z"; exit 143; }}
trap reap INT TERM HUP
while kill -0 "$z" 2>/dev/null; do
    # Same staleness rule as stop_pending: a request older than run.state is a leftover.
    # Re-implemented because a shell function cannot cross sudo.
    if [[ -e "$stop_file" && -e "$run_state" && "$stop_file" -nt "$run_state" ]]; then
        kill -TERM "$z" 2>/dev/null
        break
    fi
    sleep "$poll"
done
wait "$z"        # never exit without reaping — an unreaped root child is the
exit $?          # ONEUP-0041 orphan shape, one level down
"""


def guard_current() -> bool:
    """Is the installed guard the one THIS engine expects?

    A pure file comparison — no sudo, so it is safe to call mid-run. Trailing
    newlines are stripped on both sides, matching the Bash engine's command
    substitution: this compares the text rather than the bytes.
    """
    want = download_guard_src()
    if want is None:
        return False
    try:
        have = GUARD_FILE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return have.rstrip("\n") == want.rstrip("\n")


def auth_current() -> bool:
    """Is passwordless actually working for THIS engine?

    Both halves are needed: the drop-in is live, AND it grants what this run
    needs. Asking only the first question of one command out of six is how
    ONEUP-0092's three uncovered calls went unseen.
    """
    zypper = privilege.system_which("zypper")
    if not zypper:
        return False
    # `-k` ignores any cached credential so a recent run cannot false-positive, and `-n`
    # refuses to prompt. Measured: -k does NOT invalidate a warm credential, so this is
    # safe to issue at any point in a run.
    rc, _ = privilege.sudo([zypper, "--version"], flags=("-k", "-n"))
    return rc == 0 and guard_current()


def auth_status() -> int:
    """`--auth-status`: report whether passwordless WORKS, not whether a rule exists.

    A drop-in installed by an older OneUp is live and still leaves a run
    prompting (`docs/standards/security.md` §5.6 — report real state, never a
    saved preference).
    """
    from . import route
    if privilege.chosen_route() == route.SERVICE:
        # On the service route the answer is polkit's, asked without a box (ONEUP-0249
        # §4.7, INV-11): `on` means CanUpdate said yes just now, not that a service exists.
        from . import service_client
        try:
            allowed = service_client.can_update() == "yes"
        except (service_client.Refused, service_client.Unreachable) as exc:
            # No answer is not "off": an explicit off makes the window remove the weekly
            # update (ONEUP-0092 INV-13, ONEUP-0607).
            markers.err(f"OneUp's system service did not answer: {exc}")
            return 1
        markers.marker("AUTH", "on" if allowed else "off")
        return 0
    markers.marker("AUTH", "on" if auth_current() else "off")
    return 0


def emit_guard() -> int:
    """`--emit-guard`: print the guard this engine expects, for the caller to install."""
    src = download_guard_src()
    if src is None:
        markers.hint("passwordless-unsupported", say=_GRANT_IMPOSSIBLE)
        return 1
    print(src, end="", flush=True)
    return 0


# --- `--check`: the read-only "what would update?" pass -----------------------
#
# Never becomes root and never mutates: an unattended timer runs it, so a
# password prompt would strand the run. It reads the repository METADATA cache
# it cannot refresh, which is why it has to be scrupulous about saying when the
# metadata was not there to read (ONEUP-0056).


def notify_send(title: str, body: str) -> None:
    """A desktop notification. Not a marker, and never fatal."""
    if shutil.which("notify-send"):
        proc.run(["notify-send", "-a", APP_NAME, "-i", APP_ID, title, body])


def _check_system(sizes: bool) -> tuple[int, bool, bool]:
    """Count pending system updates.

    Returns (count, whether a source was unreadable, whether the count is a floor).
    One read serves the count and the per-package detail (`pending.system_changes`):
    the update's own dry run where the system service can run it, else the rootless
    list, which misses new and removed packages and is worded "at least"
    (ONEUP-0329). zypper reports a repository it had to set aside as a warning
    (exit 106), and that warning is the only difference between "nothing to
    update" and "I couldn't read the repository that had the updates".
    """
    listing = pending.system_changes(sizes)
    n = listing.count
    basis = None if listing.exact else "at-least"
    unreadable: tuple[str, ...] = ()
    if listing.rc != 0 or not listing.readable:
        # Name the repositories if zypper did; otherwise report the failure without
        # guessing at a cause. The marker carries a code and one name per field; the
        # terminal keeps the English.
        if listing.skipped:
            unreadable = ("sources-unreadable", *listing.skipped)
            why = "OneUp couldn't read these software sources: " + ", ".join(listing.skipped)
        else:
            unreadable = ("sources-unknown-error", str(listing.rc))
            why = f"OneUp couldn't read the software sources (zypper exited {listing.rc})"
        why += " — this list may be incomplete. Running an update refreshes them."
        markers.out(f"  System packages: couldn't check — {why}")
    elif listing.exact:
        markers.out(f"  System packages: {n} update(s)")
    else:
        markers.out(f"  System packages: at least {n} update(s) "
                    f"(no exact count: {listing.why})")
    markers.emit_check("system", n, "system package(s)", unreadable, basis)
    for row in listing.rows:
        markers.marker("CHECK_ITEM", "system", row.name, row.old, row.edition,
                       row.size, row.repo, row.change if listing.exact else None)
    return n, bool(unreadable), not listing.exact


def _check_flatpak(query: steps.FlatpakQuery) -> tuple[int, bool]:
    """Count pending Flatpak updates, asking each remote separately (`steps.FlatpakQuery`)."""
    rows, unreachable = query.result()
    # Counted as listed below, and as the run counts them (ONEUP-0494).
    rows = [row for row in rows if steps.valid_package(row.app)]
    n = len(rows)
    unreadable: tuple[str, ...] = ()
    if unreachable:
        unreadable = ("flatpak-remotes-unreachable", *unreachable)
        markers.out("  Flatpak apps: couldn't check — OneUp couldn't reach these Flatpak "
                    "sources: " + ", ".join(unreachable) + " — this list may be incomplete.")
    else:
        markers.out(f"  Flatpak apps: {n} update(s)")
    markers.emit_check("flatpak", n, "Flatpak app(s)", unreadable)
    for row in rows:
        markers.marker("CHECK_ITEM", "flatpak", row.app, "", row.version, row.size, row.remote)
    return n, bool(unreadable)


def _check_firmware() -> tuple[int, bool]:
    """Ask fwupd whether anything is pending, and say when it could not answer.

    fwupdmgr(1) EXIT STATUS: 0 = ran and found something, 2 = ran with no actions,
    1/3 = it could not answer. So there IS an unreadable case: read as a bare zero,
    an unreachable daemon would say "you're up to date".
    """
    fw_rc, _ = proc.run(["fwupdmgr", "get-updates"], no_input=True)  # ONEUP-0222
    if fw_rc not in (0, 2):
        markers.marker("CHECK_UNKNOWN", "firmware", "fwupd-unreachable")
        markers.out("  Firmware: couldn't check")
        return 0, True
    n = 1 if fw_rc == 0 else 0
    # fwupd answered, so the zero is earned and reported — the same output
    # `emit_check` gives with no unreadable reason.
    markers.marker("CHECK", "firmware", n, "firmware update(s)")
    markers.out("  Firmware: " + ("available" if n else "up to date"))
    return n, False


# The steps `check` can look ahead for. `main` refuses a check of none of them: its
# total of nothing would read as an all-clear (ONEUP-0494).
CHECKABLE = frozenset({"system", "flatpak", "firmware"})


def check(opts: Options) -> int:
    """`--check`: report what WOULD update, install nothing, become root nowhere.

    `orphans` and `cache` have no check arm, and a Flatpak or firmware step whose tool
    is absent is not checked at all — neither case emits a marker of any kind.
    """
    markers.out("Checking for available updates (read-only)…")
    total = 0
    incomplete = False
    at_least = False
    # Asked now and read after the system count, so the Flatpak servers answer
    # while zypper works; the markers still come in step order (ONEUP-0413). The
    # run's own count passes the same per-call budget, so one dead remote cannot
    # hang the check either (ONEUP-0387).
    flatpak = None
    if opts.selected("flatpak") and shutil.which("flatpak"):
        flatpak = steps.FlatpakQuery(steps.FLATPAK_QUERY_SECONDS)
    try:
        if opts.selected("system"):
            n, bad, at_least = _check_system(opts.sizes)
            total += n
            incomplete = incomplete or bad
        if flatpak is not None:
            n, bad = _check_flatpak(flatpak)
            total += n
            incomplete = incomplete or bad
    finally:
        if flatpak is not None:
            flatpak.kill()
    if opts.selected("firmware") and shutil.which("fwupdmgr"):
        n, bad = _check_firmware()
        total += n
        incomplete = incomplete or bad
    # A step whose read FAILED still contributes its partial count: incompleteness is
    # carried by CHECK_UNKNOWN and by the wording below, never by a lowered total.
    # Flatpak and firmware counts are exact, so only the system count makes the
    # total a floor (ONEUP-0329 §4.5).
    markers.marker("CHECK", "TOTAL", total, "updates available",
                   "at-least" if at_least else None)
    least = "at least " if at_least and total else ""
    if incomplete:
        markers.out(f"  Total: {least}{total} update(s) found, "
                    "but at least one source couldn't be read")
        markers.out("         — treat this as a floor, not an all-clear.")
    else:
        markers.out(f"  Total: {least}{total} update(s) available.")
    if opts.notify and total > 0:
        notify_send("Updates available",
                    f"{least.capitalize()}{total} update(s) ready to install. "
                    "Open OneUp to update.")
    markers.marker("DONE", "ok")
    return 0


# --- `--size=<step>`: what would this cost to download? -----------------------

# The documented exit codes worth naming, in the user's words rather than
# zypper's. Anything else reports its code and shows what zypper actually said.
_WHY = {
    7: "another program is using the package manager (PackageKit, or a zypper "
       "you have open elsewhere) — close it and try again.",
    5: "OneUp wasn't allowed to run the check as administrator — the password "
       "prompt may have been cancelled.",
    6: "no software sources are enabled, so there is nothing to weigh up.",
}

# The window's code for each named reason (ONEUP-0072 §4.2); anything else is
# "size-failed" with the exit status as its argument.
_WHY_CODE = {7: ("size-busy",), 5: ("size-cancelled",), 6: ("size-no-sources",)}

# How many lines of zypper's own output to show after a failed dry run. `out` is
# captured into a variable, so without this the log records only "unavailable"
# and the user has nothing to act on.
_TAIL = 5

EXIT_WRONG_STEP = 2


# The size this process quoted, for `hold.state`'s third line.
HOLD_SIZE = ""
# Set by the caller when `--hold` was asked for, so the DONE is withheld.
HOLDING = False


def size_delivered(size: str) -> None:
    """Close out a successful `--size` probe.

    Under `--hold` the process does not end here and the `@@DONE@@` is withheld
    until its true end — the marker reference describes exactly one DONE per run
    (§4.9), and for a run another window merely FOLLOWED through `run.state` it
    is the only verdict there is. Two in one stream, the first saying ok before
    a single step had run, is what breaks that reader.
    """
    global HOLD_SIZE
    HOLD_SIZE = size
    if not HOLDING:
        markers.marker("DONE", "ok")


def run_size(step: str) -> int:
    """`--size=<step>`: price the system transaction without performing it."""
    if step != "system":
        markers.err("Download-size preview is only available for the system step.")
        return EXIT_WRONG_STEP
    privilege.sudo_init()
    repos.release_zypper_lock()
    markers.out("Calculating download size (dry run)…")
    # The table's row is the run's own transaction plus `--dry-run`, built by the same
    # `rootops._txn` (ONEUP-0085 INV-5): a flag the transaction does not have would
    # quote a different transaction's size.
    rc, out = privilege.root("size-dry-run", {"cdn": False}, merge_stderr=True)
    if transaction.dup_is_stuck(rc, out):
        # The run will leave the stuck packages as they are, so weigh that (ONEUP-0592).
        rc, out = privilege.root("size-dry-run" + transaction.HELD_OP, {"cdn": False},
                                 merge_stderr=True)
    size = parsers.download_size(out)
    if size:
        markers.marker("SIZE", "system", size)
        markers.out(f"  Download size: {size}")
        size_delivered(size)
        return 0
    # Never "nothing" with a repository skipped: its packages were not weighed.
    if (steps.zypper_ok(rc) and rc != steps.REPO_SKIPPED
            and parsers.nothing_to_fetch(out)):
        # zypper ran fine and said there is nothing to fetch. Report zero so the
        # window shows a definitive answer. With no size line and no such words,
        # the failure arm below answers instead (ONEUP-0400).
        markers.marker("SIZE", "system", "0 B")
        markers.out("  Download size: nothing to fetch.")
        size_delivered("0 B")
        return 0
    # The dry run FAILED. Never answer "0 B" here: a confident zero the run did
    # not earn is the exact failure class the test suite exists to prevent. Stay
    # silent on SIZE and return non-zero — the window re-arms its "Show download
    # size" link for a retry.
    why = _WHY.get(rc, f"the package manager reported an error (code {rc}) — see the lines below.")
    # The terminal line below carries the reason in English; the window gets a code
    # per reason, and the default one names the exit status (ONEUP-0072 §4.2).
    markers.hint(*_WHY_CODE.get(rc, ("size-failed", rc)))
    markers.out(f"  Download size: unavailable — {why}")
    for line in out.rstrip("\n").split("\n")[-_TAIL:]:
        markers.out(f"    zypper: {line}")
    return 1


def build_auth_rule() -> str | None:
    """The sudoers drop-in's text, or None when the scope cannot be built."""
    cmnds = auth_cmnds()
    if cmnds is None:
        return None
    # The REAL account, from the uid. `getpass.getuser()` reads USER and LOGNAME first,
    # and `su other` without `-` keeps the invoking user's — so the rule would grant
    # passwordless root to an account the operator never named (ONEUP-0148). The Bash
    # engine asks `id -un`, which is the same question.
    user = pwd.getpwuid(os.getuid()).pw_name
    return (
        '# Installed by OneUp\'s "remember my authorization" setting — stores NO password.\n'
        f"# Lets {user} run OneUp's update commands as root without a password prompt.\n"
        "# Delete this file (or turn the setting off in OneUp) to revoke immediately.\n"
        f"Cmnd_Alias ONEUP_UPDATE = {cmnds}\n"
        f"{user} ALL=(root) NOPASSWD: ONEUP_UPDATE\n"
    )


_GRANT_IMPOSSIBLE = (
    "Passwordless authorization can't be set up on this machine: zypper, timeout or du "
    "was not found, or the refresh budget is not a whole number of seconds."
)


def _take_back_grant() -> None:
    """After a failed install: neither file stays, and a failed removal is said. install(1)
    can fail with its target already written, as on a full disk, so both go (ONEUP-0614)."""
    if privilege.sudo(["rm", "-f", str(AUTH_FILE), str(GUARD_FILE)])[0] != 0:
        markers.hint("guard-remove-failed", GUARD_FILE,
                     say=f"Could not remove the download helper ({GUARD_FILE}).")


def grant_auth() -> int:
    """Install the guard and the sudoers drop-in — in that order, all or nothing.

    The order is fixed and each position is load-bearing (ONEUP-0092 §4.3):
    validate FIRST so a malformed rule costs nothing, then the guard, then the
    drop-in — and any failure after the guard lands removes it again. A stranded
    root-owned executable is worse than a failed grant: the toggle then reads
    off, which makes the window's revoke arm unreachable, so the user has
    consented to a file they can no longer withdraw.
    """
    unfit = _unfit_for_live_rule()
    if unfit:
        markers.hint("passwordless-unsupported", say=unfit)
        return 1
    rule, guard = build_auth_rule(), download_guard_src()
    if rule is None or guard is None:
        markers.hint("passwordless-unsupported", say=_GRANT_IMPOSSIBLE)
        return 1
    privilege.ask_as(privilege.GRANT_PROMPT)
    privilege.sudo_init()
    # Both texts go to root on standard input, never through a file the user owns: one
    # could be swapped between the check and the install (ONEUP-0475).
    #
    # Validate the generated rule in ISOLATION before it can affect the live
    # policy: a syntactically broken file under /etc/sudoers.d can lock the
    # user out of sudo entirely.
    if privilege.sudo(["visudo", "-cf", "-"], input_text=rule)[0] != 0:
        markers.hint("auth-rule-invalid", say="The generated authorization rule failed "
                     "validation — nothing was changed.")
        return 1
    # 0755: the window and the engine both read the guard back to tell whether
    # the drop-in beside it is the one this OneUp needs; only root may write it.
    if privilege.sudo(["install", "-o", "root", "-g", "root", "-m", "0755",
                       "/dev/stdin", str(GUARD_FILE)], input_text=guard)[0] != 0:
        markers.hint("guard-write-failed", GUARD_FILE,
                     say=f"Could not write the download helper ({GUARD_FILE}).")
        _take_back_grant()
        return 1
    # install(1) places it root-owned and 0440, the mode sudo requires.
    if privilege.sudo(["install", "-o", "root", "-g", "root", "-m", "0440",
                       "/dev/stdin", str(AUTH_FILE)], input_text=rule)[0] != 0:
        markers.hint("auth-write-failed", AUTH_FILE,
                     say=f"Could not write the authorization rule ({AUTH_FILE}).")
        _take_back_grant()
        return 1
    markers.out("Passwordless authorization for OneUp's update commands is now enabled.")
    markers.marker("AUTH", "on")
    return 0


def revoke_auth() -> int:
    """Remove the drop-in and the guard, sweeping BOTH candidate guard paths.

    `GUARD_DIR` is recomputed per run, so a `/usr/libexec` created by another
    package after the grant would move it and leave the `/usr/lib` copy beyond
    reach. With the override set the sweep collapses to that one path — the
    override exists so the suite never touches a real system directory.
    """
    privilege.ask_as(privilege.REVOKE_PROMPT)
    privilege.sudo_init()
    if os.environ.get("ONEUP_GUARD_FILE"):
        guards = [str(GUARD_FILE)]
    else:
        guards = list(_SYSTEM_GUARDS)
    if privilege.sudo(["rm", "-f", str(AUTH_FILE), *guards])[0] != 0:
        markers.hint("auth-remove-failed", AUTH_FILE,
                     say=f"Could not remove the authorization rule ({AUTH_FILE}).")
        return 1
    markers.out("Passwordless authorization has been revoked.")
    markers.marker("AUTH", "off")
    return 0


def thin_snapshots() -> int:
    """Run snapper's OWN retention cleanup and report the before/after difference.

    Only the `number` and `timeline` algorithms, which drop nothing the
    configured policy does not already consider surplus — we never hand-delete a
    specific snapshot, so the most recent rollback points are always kept.
    """
    if not shutil.which("snapper"):
        markers.hint("snapper-missing",
                     say="Snapper isn't installed, so there are no snapshots to thin.")
        return 0
    privilege.sudo_init()
    before = _snapshot_count()
    cleaned = True
    for algorithm in ("number", "timeline"):
        rc, _ = privilege.root("snapshot-thin", {"algorithm": algorithm},
                               merge_stderr=True, stream=True)
        cleaned = cleaned and rc == 0
    after = _snapshot_count()
    # ONEUP-0189: an unreadable list is not "already satisfied". Say we could not
    # look instead, and emit no count.
    if before is None or after is None:
        markers.hint("snapshots-unreadable", say="Couldn't read the list of restore points, "
                     "so OneUp can't tell whether any were removed.")
        return 1
    if before > after:
        markers.out(f"Thinned {before - after} old snapshot(s) ({before} → {after}).")
        markers.marker("SNAPSHOTS", "thinned", before - after)
        if not cleaned:
            # ONEUP-0445: the count is true, but the other cleanup's failure must not
            # pass as a clean run — some surplus restore points may still be there.
            markers.hint("snapper-cleanup-partial",
                         say="One of snapper's two cleanups failed, so some old restore "
                             "points may remain.")
            return 1
    elif not cleaned:
        markers.hint("snapper-cleanup-failed",
                     say="Snapper's cleanup failed, so no restore points were removed.")
        return 1
    else:
        # Zero rather than nothing: a run that removed none still answered the
        # question, and the window has no other way to tell that from silence.
        markers.out("No snapshots needed thinning — snapper's retention policy is "
                    "already satisfied.")
        markers.marker("SNAPSHOTS", "thinned", 0)
    return 0


def restart_services(units: list[str]) -> int:
    """`--restart-services=`: restart these units through the system service (ONEUP-0459).

    The service route's only: on the sudo route the window restarts them with pkexec,
    and the drop-in grants no `systemctl restart`, so this never falls back to sudo.
    The service refuses a unit that is not a running one `zypper ps` names, or whose
    restart would end the session; its reason is the line `privilege.root` prints.
    """
    from . import route
    if privilege.chosen_route() != route.SERVICE:
        markers.err("Restarting services this way needs OneUp's system service.")
        return 1
    os.environ["ONEUP_BACKEND"] = route.SERVICE     # a refused session aborts, never falls back
    privilege.sudo_init()
    rc, _ = privilege.root("service-restart", {"units": units}, merge_stderr=True, stream=True)
    return rc


def _snapshot_count() -> int | None:
    """How many snapshots snapper lists, or None when it could not be read."""
    rc, listing = privilege.root("snapshot-list", {"csv": False})
    if rc != 0:
        return None
    return len([line for line in listing.splitlines() if line.strip()])
