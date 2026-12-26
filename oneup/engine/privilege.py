"""Become root safely, and stay the parent of everything that does.

`docs/standards/security.md` §2.3: **one runner owns every privileged child.**
With no terminal — and there is none, because the window runs the engine through
`QProcess` — sudo keys its cached credential to the parent process id. In Bash
that made every `$(sudo …)` subshell authenticate again, and a full run once
asked for the password seven times (ONEUP-0038). Python has no subshell, so the
same trap takes a different shape: scatter raw sudo-headed argvs across
modules and each call site becomes its own discipline to remember. So a root
command goes through `root()`, by its name in `rootops`' table, or through
`root_stream()` for a transaction. `sudo()` and `sudo_argv()` are the layer
under them, called directly only for what the table leaves out: the grant and
revoke, sudo's own checks, and the download pass's guard or wrapper.

The environment, the runner, `sudo_init`'s one-time bootstrap, the keep-alive,
the askpass reaping and `cleanup` — whose ORDER is load-bearing, and is stated
on `cleanup` itself.
"""

from __future__ import annotations

import atexit
import contextlib
import math
import os
import pathlib
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Sequence

from . import markers, proc


def env_seconds(name: str, default: float) -> float:
    """A positive, finite number of seconds from the environment, else `default`.

    Each such value feeds a sleep or a wait: zero or a malformed value busy-loops or
    raises at import, and infinity never wakes (ONEUP-0419).
    """
    try:
        value = float(os.environ.get(name) or default)
    except ValueError:
        return default
    return value if 0 < value < math.inf else default


# Overridable so the suite points it at a mock instead of raising a real KDE dialog.
ASKPASS = os.environ.get("ONEUP_ASKPASS") or "/usr/libexec/ssh/ksshaskpass"
# How long `ldd` may take to read the password box's libraries (ONEUP-0337).
_LDD_SECONDS = 10

# Label EVERY prompt sudo may raise, including ones we did not pass -p to. sudo's own
# default reads "[sudo] password for root" under this distro's `targetpw` setting — an
# unlabelled request for the ROOT password looks like something nefarious to a user who
# only asked for a download size. A prompt nobody can attribute is one they should refuse
# (ONEUP-0037).
# ksshaskpass titles its box "Enter SSH Credentials", so the prompt is the only thing
# saying whose password is wanted. sudo expands %p to that user, honouring targetpw,
# rootpw and runaspw, so the prompt names the right password on any setup (ONEUP-0298).
SUDO_PROMPT = "OneUp needs the password for %p to continue updating. Password: "

# Where a binary that lands in the passwordless rule or the guard is looked up: the
# system's own directories, as sudo's `secure_path` does, never the user's PATH. On
# openSUSE ~/bin comes first there, so a ~/bin/zypper became a NOPASSWD root entry
# that the root-owned guard then ran (ONEUP-0408). `ONEUP_SYSTEM_PATH` is the suite's
# seam: its mock binaries live in a scenario folder (files-and-naming.md §5.1).
_STOCK_SYSTEM_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
SYSTEM_PATH = os.environ.get("ONEUP_SYSTEM_PATH") or _STOCK_SYSTEM_PATH
# A rule sudo reads is never built from an overridden lookup (ONEUP-0471).
SYSTEM_PATH_OVERRIDDEN = SYSTEM_PATH != _STOCK_SYSTEM_PATH


def system_which(name: str) -> str | None:
    """`name`'s path in SYSTEM_PATH, or None when it is not installed there."""
    return shutil.which(name, path=SYSTEM_PATH)


# ---------------------------------------------------------------------------
# The privileged argvs this engine issues in more than one place.
# ---------------------------------------------------------------------------
# ONEUP-0092 §4.2, "One definition per shape": each of these is written ONCE and
# read by both the call site and the sudoers rule that grants it, so a respelling
# on either side cannot drift unnoticed. A drifted pair is invisible until a
# passwordless user meets it mid-run, in sudo's own bare wording.
#
# `None` when the binary is missing, and deliberately NOT a bare-name fallback:
# `build_auth_rule` must emit an absolute path or `visudo -cf` rejects the whole
# file, so the two readers want opposite things on failure and the refusal has to
# win. `auth_cmnds` returns None on it; a caller that needs to RUN one checks first.
_TIMEOUT_BIN = system_which("timeout")
_DU_BIN = system_which("du")

# The per-repository refresh budget. It arrives from the environment, so it is
# pinned to digits where it reaches the sudoers rule rather than trusted here.
# Normalised once, here, so the rule and the call spell it alike: the rule granted
# `timeout 0120 zypper *` while the call sent `timeout 120`, and a passwordless user
# met a prompt (ONEUP-0401). Anything but digits stays as given, for the rule to refuse.
_REFRESH_RAW = os.environ.get("ONEUP_REFRESH_TIMEOUT") or "120"
REFRESH_TIMEOUT = (str(int(_REFRESH_RAW)) if _REFRESH_RAW.isascii() and _REFRESH_RAW.isdecimal()
                   else _REFRESH_RAW)

# `sudo timeout <budget> zypper …` — zypper has no timeout of its own, so a
# crawling mirror is bounded from outside (ONEUP-0048).
REFRESH_SUDO_ARGV: list[str] | None = (
    [_TIMEOUT_BIN, REFRESH_TIMEOUT, "zypper"] if _TIMEOUT_BIN else None
)

# `sudo du -sB1 /var/cache/zypp` — the cache step measures the package cache
# before and after the clean so it can report what it freed. Fixed argv, no
# wildcard: `du` takes no sub-command, so there is nothing to escape into.
CACHE_DU_ARGV: list[str] | None = (
    [_DU_BIN, "-sB1", "/var/cache/zypp"] if _DU_BIN else None
)


def install_environment() -> None:
    """Export what sudo needs before any privileged call.

    EXPORTED, not merely set: sudo falls back to the askpass helper only when it
    finds `SUDO_ASKPASS` in the environment. Without it, a sudo that cannot see a
    cached credential has no way to ask and dies on "a terminal is required" —
    which is what made "Show download size" fail (ONEUP-0036).
    """
    os.environ["SUDO_ASKPASS"] = ASKPASS
    os.environ["SUDO_PROMPT"] = _sudo_prompt


# sudo_init's own prompt label, and it is NOT `SUDO_PROMPT` above. The Bash
# passes this one to the up-front `-v` validate and exports the other for every
# other prompt. A new wording needs its opening in `_PROMPT_MARKS` below, or
# `reap_orphaned_askpass` never matches the dialog that shows it.
VALIDATE_PROMPT = "OneUp needs the password for %p to install updates."
# What the reaper matches a dialog on: the text before %p, which sudo has expanded by
# the time the dialog runs, plus the prompts before ONEUP-0298, which the Bash fallback
# still passes.
_PROMPT_MARKS = (
    VALIDATE_PROMPT.split("%p")[0],
    SUDO_PROMPT.split("%p")[0],
    "System Updater: authenticate to update the system",
    "OneUp needs administrator rights to update this system.",
)

# Turning Passwordless on or off installs nothing, so a box saying the password is "to
# install updates" or "to continue updating" misleads (ONEUP-0441). Each run asks under
# one label, set by `ask_as`. They share the text before %p with the prompts above, so
# the reaper already matches them.
GRANT_PROMPT = "OneUp needs the password for %p to turn Passwordless on. Password: "
REVOKE_PROMPT = "OneUp needs the password for %p to turn Passwordless off. Password: "
_sudo_prompt = SUDO_PROMPT
_validate_prompt = VALIDATE_PROMPT


def ask_as(prompt: str) -> None:
    """Label every password prompt from here on with `prompt`: the validate and the rest."""
    global _sudo_prompt, _validate_prompt
    _sudo_prompt = _validate_prompt = prompt


# Set once sudo_init has asked through the password box. From then on a privileged call
# carries `-A`, so a credential sudo has already forgotten (a timeout under the
# keep-alive's interval, or 0) opens the box again instead of failing with "a terminal
# is required" (ONEUP-0405). A warm credential asks nothing. A passwordless run sets it
# too, for the calls its drop-in does not grant (ONEUP-0452). Never on a timer or a
# terminal run: the first has nobody to ask, the second asks in the terminal.
_REASK_WITH_BOX = False


def sudo_init() -> None:
    """Become root once, up front, so nothing later has to ask again.

    Two halves, and they land together on purpose: the interactive validate, and
    the keep-alive that holds the credential warm. A keep-alive with nothing to
    kill it is the shape `CLAUDE.md` §6's fourth trap names, so it is started
    only where `cleanup` can already reach it.

    It has two early returns. On the service route, a session that opens ends it
    before any validate (`_open_service` returns at once when one is already
    open). On the sudo route the one early return is `auth_current`, which is
    false for precisely the users who need a held preview: `--size --hold`, whose
    process waits for the go-ahead and then runs the update itself
    (`__main__.main`). Re-entering re-runs the validate, so `__main__.run` skips
    the second call when its `held_auth` argument says the preview has already
    asked. Re-entering does NOT start a second keep-alive — `_start_keepalive`
    refuses while one is running, and that refusal is what keeps INV-9.
    """
    # Deferred: `auth_current` is `actions.py`'s by §4.2, and `actions` imports
    # this module — a module-level import back would be a cycle.
    from . import actions, route, transaction

    # The route is chosen here, before the first root command (ONEUP-0249 §4.7).
    if chosen_route() == route.SERVICE:
        why = _open_service()
        if why is None:
            return
        _fall_back_or_abort(why)

    # If the ONEUP-0023 drop-in is active AND grants what this engine needs,
    # every privileged command below is individually NOPASSWD, so no cached
    # credential is needed — and the interactive `-v` here would prompt ANYWAY:
    # sudo's `verifypw` defaults to `all`, so a bare validate is password-free
    # only when EVERY one of the user's sudoers entries is NOPASSWD, which a
    # normal wheel user's is not. Skipping it is what lets a headless timer run.
    #
    # `auth_current`, not a bare zypper probe: a drop-in from an older OneUp is
    # live and still leaves three calls prompting, and that is what turned into
    # a surprise dialog in the middle of step 1 (ONEUP-0092).
    global _REASK_WITH_BOX
    if actions.auth_current():
        # The drop-in grants no `rm`, and revoke and a re-grant still run one. With no
        # terminal, sudo runs the box unasked only while DISPLAY is set (measured in a VM,
        # ONEUP-0452), so say -A. It asks only where a password is needed: granted calls
        # stay silent. Not for a timer, which has nobody to answer.
        _REASK_WITH_BOX = (os.environ.get("ONEUP_NONINTERACTIVE") != "1"
                           and not _terminal_without_desktop())
        return
    # Nobody is at the screen to answer a box, so a timer run stands down here, as it
    # does on the service route (ONEUP-0249 §4.7, INV-19). A computer without PackageKit
    # reaches this route even where automatic updates were switched on under the service.
    if os.environ.get("ONEUP_NONINTERACTIVE") == "1":
        markers.err("Passwordless is off and nobody is here to type the password — aborting.")
        raise SystemExit(1)
    install_environment()
    # From an SSH login with no desktop the box cannot open, so every run failed there
    # (ONEUP-0360, measured in a VM over `ssh -tt`). There sudo asks in the terminal,
    # under the same label. The window's QProcess and a timer have no terminal.
    use_box = not _terminal_without_desktop()
    # STREAMED, not captured. The Bash redirects this call nowhere, so whatever
    # sudo says — a prompt, a refusal, "a terminal is required" — reaches the
    # run's own stderr and its log. Capturing it silently swallows the one
    # message a user who cancelled the dialog has to go on.
    rc, _ = proc.run(["sudo", *(["-A"] if use_box else []), "-p", _validate_prompt, "-v"],
                     stream=True)
    if rc != 0:
        if use_box and _askpass_cannot_start():
            # Not a cancel: the box never appeared, so pressing Update again cannot help.
            # A half-finished update can leave its toolkit mismatched, and the box is a Qt
            # program; the terminal still works (ONEUP-0337).
            suffix, command = transaction.finish_by_hand_hint()
            markers.hint(
                "askpass-unavailable" + suffix,
                say="The password box could not start, so OneUp cannot get administrator "
                    "rights. This can happen after an update stopped part-way; finish the "
                    f"update in a terminal with: {command}")
        markers.err("Authentication failed or cancelled — aborting.")
        raise SystemExit(1)
    _REASK_WITH_BOX = use_box
    _start_keepalive()


def _askpass_cannot_start() -> bool:
    """Is the password box missing, or unable to load its libraries?

    Asked only after the validate failed, to tell a box that never appeared from one
    the user cancelled; sudo words both the same. `ldd` reads the libraries without
    running the program, so no box opens. Where `ldd` is missing or its answer is not
    a missing library, this says no, and the run reports a cancel as before.
    """
    if not os.access(ASKPASS, os.X_OK):
        return True
    ldd = shutil.which("ldd")
    if not ldd:
        return False
    _, out = proc.run([ldd, ASKPASS], merge_stderr=True, deadline=_LDD_SECONDS)
    return "not found" in out


def _terminal_without_desktop() -> bool:
    """Is there a terminal to ask in, and no desktop to show the box on (ONEUP-0360)?

    Both display variables empty, and `/dev/tty` opens: it opens only for a process
    with a controlling terminal, which the window's QProcess and a timer lack.
    """
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return False
    try:
        fd = os.open("/dev/tty", os.O_RDONLY)
    except OSError:
        return False
    os.close(fd)
    return True


# The run's route to root, set once by `chosen_route` (ONEUP-0249 §4.7).
_ROUTE: str | None = None


def chosen_route() -> str:
    """`route.SUDO` or `route.SERVICE`: chosen on the first call, then fixed for the run.

    Fixed because §4.7 forbids a route switch mid-run. The one change it allows is
    `_fall_back_or_abort`'s fallback, which happens before any root command has run.
    """
    global _ROUTE
    if _ROUTE is None:
        from . import route
        _ROUTE = route.engine_route(os.environ)
    return _ROUTE


# Whether this run refreshes with `--gpg-auto-import-keys`. Set by `__main__` before
# `sudo_init`, because the service authorises it when the session opens and never
# after (ONEUP-0249 §4.4).
IMPORT_KEYS = False


def _open_service() -> str | None:
    """Open this run's session with the service, or reuse the one already open.

    None once it is open. Otherwise why §4.7 allows falling back: `"challenge"` when
    polkit had no agent to ask this caller, `"refused"` for any other error the service
    answered with (`Busy`, say), `"unreachable"` for no answer at all. A `NotAuthorized`
    for any reason but `challenge` (`dismissed`, `denied`) ends the run as a cancelled
    validate does.
    """
    from . import service_client
    if service_client.has_session():
        return None
    try:
        service_client.open_session(
            interactive=os.environ.get("ONEUP_NONINTERACTIVE") != "1",
            import_keys=IMPORT_KEYS)
    except service_client.Refused as exc:
        if exc.code == "NotAuthorized" and exc.reason != "challenge":
            markers.err("Authentication failed or cancelled — aborting.")
            raise SystemExit(1) from None
        return "challenge" if exc.code == "NotAuthorized" else "refused"
    except service_client.Unreachable:
        return "unreachable"
    return None


def _fall_back_or_abort(why: str) -> None:
    """The service route failed before its session opened: fall back, or end the run.

    §4.7: only the `auto` route falls back, and only interactively, with one line saying
    so. A forced `ONEUP_BACKEND=service` fails the run, and a run nobody started by hand
    (`ONEUP_NONINTERACTIVE=1`) stands down rather than raise a box nobody can answer.
    `why` is `_open_service`'s answer. On `"challenge"` or `"refused"` the service
    answered, so the line must not say it could not be reached (ONEUP-0360, seen over
    SSH; ONEUP-0425).
    """
    global _ROUTE
    from . import route
    reason = {"challenge": "cannot ask for the password here",
              "refused": "turned the request down"}.get(why, "could not be reached")
    if (os.environ.get("ONEUP_BACKEND") == route.SERVICE
            or os.environ.get("ONEUP_NONINTERACTIVE") == "1"):
        markers.err(f"OneUp's system service {reason} — aborting.")
        raise SystemExit(1)
    markers.out(f"OneUp's system service {reason} — asking for the password directly instead.")
    _ROUTE = route.SUDO


# How often the keep-alive re-validates. Overridable so a test can watch the loop
# run inside its own patience — at 50 seconds it would refresh once per scenario.
KEEPALIVE_SECONDS = env_seconds("ONEUP_KEEPALIVE_SECONDS", 50.0)

# The keep-alive thread's name, so a debugger or a test can pick it out.
KEEPALIVE_TAG = "oneup-keepalive"

_KEEPALIVE: threading.Thread | None = None
_KEEPALIVE_STOP: threading.Event | None = None


# How long one refresh may take. Under `kill_keepalive`'s own wait, so that wait always
# sees the thread end (ONEUP-0493).
_REFRESH_SECONDS = 4


def _refresh_credential() -> None:
    """One `sudo -n -v`, waited on for at most `_REFRESH_SECONDS`.

    `subprocess.run`'s own timeout cannot do this: it waits again after its kill, and a
    root sudo is not ours to kill (`security.md` §2.2).
    """
    try:
        child = subprocess.Popen(["sudo", "-n", "-v"],  # noqa: S607 — fixed argv
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return
    try:
        child.wait(timeout=_REFRESH_SECONDS)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            child.kill()


def _keepalive_loop(interval: float, stop: threading.Event) -> None:
    """Refresh the cached credential now, then every `interval` seconds until `stop`."""
    while True:
        _refresh_credential()
        if stop.wait(interval):
            return


def _start_keepalive() -> None:
    """Refresh the cached credential in the background for the rest of the run.

    A THREAD of the engine, never a child process, so the engine itself is the
    parent of every `sudo -n -v` it runs. With no terminal sudo keys the cached
    credential to the parent pid: a refresh from a child process renewed a
    record of its own, and the engine's expired mid-run. Measured in a VM from
    the window (ONEUP-0392): after the timeout, every root command failed with
    "a terminal is required". From a terminal the record is the terminal's,
    and a thread shares it too (ONEUP-0231).

    A daemon thread dies with the process, so nothing is left behind even when
    the engine is SIGKILLed and no cleanup runs (security.md §2.4).

    Never two, and the early return below is what enforces it (INV-9).
    """
    global _KEEPALIVE, _KEEPALIVE_STOP
    if _KEEPALIVE is not None:
        return
    _KEEPALIVE_STOP = threading.Event()
    _KEEPALIVE = threading.Thread(target=_keepalive_loop, name=KEEPALIVE_TAG, daemon=True,
                                  args=(KEEPALIVE_SECONDS, _KEEPALIVE_STOP))
    _KEEPALIVE.start()


def sudo(argv: Sequence[str], *, flags: Sequence[str] = (), merge_stderr: bool = False,
         stream: bool = False,
         on_line: Callable[[str], None] | None = None,
         input_text: str | None = None) -> tuple[int, str]:
    """Run `argv` as root and return its status and output.

    The single sudo parent for the whole run. `flags` carries sudo's own options
    (`-k`, `-n`, `-A`); everything after them is the command. With `stream` the
    child writes to our own stdout and stderr rather than being captured — see
    `proc.run`, which also says what `on_line` and `input_text` are.
    """
    install_environment()
    if _REASK_WITH_BOX and "-n" not in flags and "-A" not in flags:
        flags = ("-A", *flags)          # ask again rather than fail (ONEUP-0405)
    return proc.run(["sudo", *flags, *argv], merge_stderr=merge_stderr, stream=stream,
                    on_line=on_line, input_text=input_text)


def root(op: str, args: dict[str, object] | None = None, *, flags: Sequence[str] = (),
         merge_stderr: bool = False, stream: bool = False,
         on_line: Callable[[str], None] | None = None) -> tuple[int, str]:
    """Run one operation from `rootops`' table as root, and return what `sudo()` does.

    Both routes' entry to the table (ONEUP-0249 §4.2): the argv is built there,
    never at the call site, so the two routes run the same command. On the service
    route the service builds it and `flags`, which are sudo's own, do not apply. A
    refused argument runs nothing and returns 1 with one line saying why — the
    shape of any other failed root command, so no caller needs a second error path.

    A zypper op that found the package lock held waits for it and runs again
    (`through_lock`).
    """
    return through_lock(op, lambda: _root_once(
        op, args, flags=flags, merge_stderr=merge_stderr, stream=stream, on_line=on_line))


def through_lock(op: str, attempt: Callable[[], tuple[int, str]]) -> tuple[int, str]:
    """Run `attempt`, and again while `op` meets a held package lock (ONEUP-0458).

    Every form of a root zypper op goes through here: `root`, `root_stream` and the
    download pass's own sudo call (ONEUP-0488).
    """
    from . import rootops  # deferred: rootops reads this module's argvs
    unnamed_retry_left = True
    for tries_left in range(_LOCK_RETRIES, -1, -1):
        rc, out = attempt()
        if rc != ZYPP_LOCKED or op not in rootops.LOCK_RETRY_OPS or not tries_left:
            break
        waited = _wait_out_lock()
        if waited is None and unnamed_retry_left:
            unnamed_retry_left = False      # no holder to name: one more try only
        elif not waited:
            break
    return rc, out


# zypper's exit when another program holds the package lock and nothing ran
# (ZYPPER_EXIT_ZYPP_LOCKED, man zypper). The run's start checks the lock, but
# PackageKit can wake later: on 2026-11-26 Discover's notifier started it 26 s
# into a run, and every refresh, the dry run and the download exited 7 at once.
ZYPP_LOCKED = 7
_LOCK_RETRIES = 3                # PackageKit ran three transactions in 23 s
_LOCK_WAIT_GAVE_UP = False      # once a wait times out, later ops fail at once


def allow_lock_wait() -> None:
    """Let the lock be waited for once more, after a wait timed out earlier in the run.

    For the clean-up's re-enables: failing at once there leaves the user's repository
    off until the next run (ONEUP-0488).
    """
    global _LOCK_WAIT_GAVE_UP
    _LOCK_WAIT_GAVE_UP = False


def _wait_out_lock() -> bool | None:
    """Wait for the package lock to come free, and say whether to run the op again.

    True: a named holder let go. None: no holder could be named, so the lock is
    free or unreadable and only one more try is worth making. False: give up.
    Bounded by `BUSY_WAIT_SECONDS` and ended at once by Stop. A wait that times
    out is not repeated for the rest of the run, so a lock held for good costs
    one wait, not one per repository.
    """
    global _LOCK_WAIT_GAVE_UP
    from . import repos, runstate  # deferred: repos imports this module
    if _LOCK_WAIT_GAVE_UP or runstate.stop_since_begun():
        return False
    holder = repos.lock_holder()
    named = bool(holder)
    if holder:
        pid, _, name = holder.partition(" ")
        markers.out(f"Waiting for {name or 'another program'} (process {pid}) "
                    "to finish with the package manager…")
    give_up = time.monotonic() + BUSY_WAIT_SECONDS
    while holder and time.monotonic() < give_up:
        time.sleep(BUSY_POLL_SECONDS)
        if runstate.stop_since_begun():
            return False
        holder = repos.lock_holder()
    if holder:
        _LOCK_WAIT_GAVE_UP = True
        return False
    # A holder between two transactions (PackageKit runs them back to back)
    # needs a moment before the next attempt.
    time.sleep(BUSY_POLL_SECONDS)
    if runstate.stop_since_begun():
        return False
    return True if named else None


def _root_once(op: str, args: dict[str, object] | None, *, flags: Sequence[str],
               merge_stderr: bool, stream: bool,
               on_line: Callable[[str], None] | None) -> tuple[int, str]:
    """One attempt at `root`'s operation, on whichever route the run chose."""
    from . import rootops, route  # deferred: rootops reads this module's argvs
    if chosen_route() == route.SERVICE:
        return _service_root(op, args, flags=flags, merge_stderr=merge_stderr,
                             stream=stream, on_line=on_line)
    try:
        argv = rootops.build(op, args)
    except rootops.Invalid as exc:
        markers.err(f"  Refusing root operation {op}: {exc}")
        return 1, ""
    return sudo(argv, flags=flags, merge_stderr=merge_stderr, stream=stream,
                on_line=on_line)


def service_ready() -> bool:
    """True when root calls go to the service, opening its session first if need be. False
    when the run is on sudo, including a service route that just fell back to it. A caller
    with a sudo-only shape asks this before choosing its branch (ONEUP-0409).

    Not a cheap check: with no session open it runs `sudo_init`, which may ask for the
    password and may end the run."""
    from . import route
    return chosen_route() == route.SERVICE and _service_session()


def _service_session() -> bool:
    """A session for a root call made before `sudo_init`, or False if the route fell back."""
    from . import route, service_client
    if not service_client.has_session():
        sudo_init()
    return chosen_route() == route.SERVICE


# How long a root operation, or the run's lock check, waits for another OneUp job:
# a check's dry run, at most `rootops.CHECK_DRY_RUN_SECONDS`, plus a margin for its
# start-up. Change the two together (ONEUP-0329 §4.7).
BUSY_WAIT_SECONDS = env_seconds("ONEUP_BUSY_WAIT_SECONDS", 210.0)
BUSY_POLL_SECONDS = 2.0
_JOB_RUNNING = "a job is running"    # the service's own `Busy` reasons, verbatim
_PACKAGES_LOCKED = "another program holds the package lock"


def _service_job(op: str, args: dict[str, object] | None, *, merge_stderr: bool):
    """Start `op` on the service, or say why not and return its status (§4.7: no switch
    mid-run). 1 is a refusal. A Stop pressed during the wait below is `ZYPP_LOCKED`, as it
    is when it ends a lock wait: nothing ran, and the callers read it as stopped (ONEUP-0605).

    The service runs one job at a time, and a check's dry run may hold it, so `Busy`
    for a running job is waited out, up to `BUSY_WAIT_SECONDS` (ONEUP-0329 §4.7).
    """
    from . import runstate, service_client
    give_up = time.monotonic() + BUSY_WAIT_SECONDS
    said = False
    try:
        while True:
            try:
                return service_client.run(op, dict(args or {}), merge_stderr=merge_stderr)
            except service_client.Refused as exc:
                if exc.code == "Busy" and exc.reason == _PACKAGES_LOCKED:
                    return ZYPP_LOCKED        # `through_lock` waits, then tries again
                if (exc.code != "Busy" or exc.reason != _JOB_RUNNING
                        or time.monotonic() >= give_up):
                    raise
                if not said:
                    markers.out("Waiting for another OneUp task to finish…")
                    said = True
                time.sleep(BUSY_POLL_SECONDS)
                if runstate.stop_since_begun():
                    return ZYPP_LOCKED
    except service_client.Refused as exc:
        if exc.code == "Invalid":
            markers.err(f"  Refusing root operation {op}: {exc.reason}")
        else:
            markers.err(f"  OneUp's system service refused {op}: {exc.code} {exc.reason}")
    except service_client.Unreachable as exc:
        markers.err(f"  OneUp's system service could not run {op}: {exc}")
    return 1


# A job whose service stopped answering. No tool OneUp runs exits with it.
CONTACT_LOST = 200


def _job_status(job, op: str) -> int:
    """The job's own status, or `CONTACT_LOST`, said, when the service went away.

    The service dying does not end what it started (ONEUP-0249 INV-5), so this is not a
    finished failure (ONEUP-0606).
    """
    rc = job.wait()
    if job.lost is None:
        return rc
    markers.err(f"  Lost contact with OneUp's system service during {op}: {job.lost}. "
                "What it was doing may still be running.")
    return CONTACT_LOST


def _service_root(op: str, args: dict[str, object] | None, *, flags: Sequence[str],
                  merge_stderr: bool, stream: bool,
                  on_line: Callable[[str], None] | None = None) -> tuple[int, str]:
    """`root()` on the service route: the same status and output, from the service's job.

    A streamed call merges stderr, as `proc.run`'s pump does on the sudo route.
    `flags` matter only when the route falls back to sudo here, before the call.
    """
    if not _service_session():
        # One attempt, on sudo now. Not `root`: its lock wait is already around this call.
        return _root_once(op, args, flags=flags, merge_stderr=merge_stderr, stream=stream,
                          on_line=on_line)
    job = _service_job(op, args, merge_stderr=merge_stderr or stream)
    if isinstance(job, int):
        return job, ""
    if stream:
        proc.relay(job.chunks(), on_line)
        return _job_status(job, op), ""
    text = job.read()
    return _job_status(job, op), text


def root_stream(op: str, args: dict[str, object] | None = None, *, cdn_dir: str = "",
                step: str, phase: str, log: pathlib.Path, append: bool,
                stop_poll: float | None = None) -> int:
    """A transaction, read as it runs by `proc` on either route; returns its status.

    On the sudo route this is `proc.stream_filtered` over `root_argv`. On the service
    route the service builds the argv, with its own CDN copy where `cdn` asks for one,
    and `proc.stream_job` reads the same output. With `stop_poll`, the user's Stop is
    forwarded once while the job runs, because the service cannot read `stop.request`
    (§4.6). A held package lock is waited out, as in `root`.
    """
    return through_lock(op, lambda: (_root_stream_once(
        op, args, cdn_dir=cdn_dir, step=step, phase=phase, log=log, append=append,
        stop_poll=stop_poll), ""))[0]


def _root_stream_once(op: str, args: dict[str, object] | None, *, cdn_dir: str, step: str,
                      phase: str, log: pathlib.Path, append: bool,
                      stop_poll: float | None) -> int:
    """One attempt at `root_stream`'s transaction, on whichever route the run chose."""
    from . import route
    if chosen_route() == route.SERVICE and _service_session():
        job = _service_job(op, args, merge_stderr=True)
        if isinstance(job, int):
            return job
        done = threading.Event()
        if stop_poll is not None:
            threading.Thread(target=_forward_stop, args=(done, stop_poll), daemon=True).start()
        try:
            return proc.stream_job(job.chunks(), lambda: _job_status(job, op), step=step,
                                   phase=phase, log=log, append=append)
        finally:
            done.set()
    return proc.stream_filtered(root_argv(op, args, cdn_dir=cdn_dir), step=step, phase=phase,
                                log=log, append=append)


def _forward_stop(done: threading.Event, interval: float) -> None:
    """Call `Stop` once, the first time a stop is requested while the job runs."""
    from . import service_client
    while not done.wait(interval):
        if proc.stop_requested():
            with contextlib.suppress(service_client.Refused, service_client.Unreachable):
                service_client.stop()
            return


def root_argv(op: str, args: dict[str, object] | None = None, *,
              cdn_dir: str = "") -> list[str]:
    """`root()`'s argv, sudo-headed, for a child the caller streams itself.

    Raises `rootops.Invalid`: its one caller passes arguments it built itself,
    so a refusal there is a bug to surface, not a run condition.
    """
    from . import rootops
    if op in rootops.DOWNLOAD_OPS:
        # Its sudo route is the guard or the stop wrapper (transaction._download_pass). The bare
        # row skipped both, so Stop was not honoured mid-download (ONEUP-0409).
        raise rootops.Invalid("system-download runs through the guard or wrapper on sudo")
    return sudo_argv(rootops.build(op, args, cdn_dir=cdn_dir))


def sudo_argv(argv: Sequence[str]) -> list[str]:
    """The sudo-headed argv for a child this module does not run itself.

    `proc.stream_filtered` turns a transaction's lines into markers as it runs, which
    `sudo()` above cannot do. Routing that argv through here keeps the rule of
    this module whole: the environment is installed, and the prefix is written
    once (ONEUP-0174).
    """
    install_environment()
    return ["sudo", *(["-A"] if _REASK_WITH_BOX else []), *argv]   # as sudo() (ONEUP-0405)


def reap_orphaned_askpass() -> None:
    """Kill a password dialog nobody is waiting on any more.

    Both the helper's path AND one of our own prompts must appear: the path
    alone would catch another app's dialog, a prompt alone could match an
    unrelated process that merely mentions the text. Matched as substrings,
    because a script helper shows up as `bash <script> …`.

    A dialog someone IS waiting on is a child of the sudo that launched it, so
    the PARENT's name is the test (`_is_orphaned_askpass`). Deliberately not "parent is pid 1":
    systemd reparents a user session's orphans to `systemd --user`, so an
    orphan-check against pid 1 silently never fires — that was the first version
    of this function in Bash and it reaped nothing.

    `ps` only finds the candidates: each is held by a pidfd and looked at again before
    the signal, so a pid reused since the listing is never the one signalled (ONEUP-0493).
    """
    try:
        rc, out = proc.run(["ps", "-eo", "pid=,args="])
    except OSError:
        return
    if rc != 0:
        return
    for line in out.splitlines():
        pid, _, args = line.strip().partition(" ")
        if not pid.isdecimal() or not _is_our_askpass(args):
            continue
        with contextlib.suppress(OSError):
            held = os.pidfd_open(int(pid))
            try:
                if _is_orphaned_askpass(int(pid)):
                    signal.pidfd_send_signal(held, signal.SIGTERM)
            finally:
                os.close(held)


def _is_our_askpass(args: str) -> bool:
    return ASKPASS in args and any(mark in args for mark in _PROMPT_MARKS)


def _is_orphaned_askpass(pid: int) -> bool:
    """Is `pid`, right now, one of our password dialogs with no sudo waiting on it?"""
    here = pathlib.Path(f"/proc/{pid}")
    args = here.joinpath("cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    if not _is_our_askpass(args):
        return False
    # The name in brackets may itself hold spaces and brackets; the parent's pid is the
    # second field after the last one.
    parent = here.joinpath("stat").read_text(errors="replace").rpartition(")")[2].split()[1]
    try:
        name = pathlib.Path(f"/proc/{parent}/comm").read_text(errors="replace").strip()
    except OSError:
        return True                       # the parent has gone
    return not name.startswith("sudo")    # `sudo-rs` too


def kill_keepalive() -> None:
    """Stop the keep-alive and wait for a refresh in flight, so none runs after cleanup."""
    global _KEEPALIVE, _KEEPALIVE_STOP
    if _KEEPALIVE is None or _KEEPALIVE_STOP is None:
        return
    _KEEPALIVE_STOP.set()
    _KEEPALIVE.join(timeout=5)
    _KEEPALIVE = _KEEPALIVE_STOP = None


def cleanup() -> None:
    """Everything this process must undo, whatever way it is leaving.

    §4.2 splits the Bash `cleanup` three ways and this is the seam that
    re-joins them. **The ORDER is load-bearing**: the repository re-enable runs
    `sudo -n`, non-interactively, so it needs the credential the keep-alive is
    keeping warm — stop it first and an interrupted `--skip-repo` run
    leaves the user's repository disabled. No scenario can see it; the suite's
    cached-sudo mock succeeds on `sudo -n` either way.

    **A second signal must not cut it short** (ONEUP-0393). The exit handlers
    raise `SystemExit`, and one raised in here skips every re-enable still owed.
    A no-op handler, not `SIG_IGN`: an ignored signal stays ignored across
    `exec`, so the `sudo` children below would inherit it.
    """
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _ignore_signal)
    # Deferred: both modules import this one, so a top-level import is a cycle.
    from . import repos, runstate

    runstate.clear_owned_state()
    reap_orphaned_askpass()
    repos.restore_disabled()
    _close_service()
    kill_keepalive()


def _close_service() -> None:
    """End the service session, after the re-enables that need it. A no-op on sudo."""
    if _ROUTE is not None:
        from . import route
        if _ROUTE == route.SERVICE:
            from . import service_client
            service_client.close()


def _signal_exit(code: int):
    """A handler that EXITS rather than merely tidying up.

    A handler that ran `cleanup` and returned would resume after the interrupted
    call and plough on through the remaining privileged steps the user just
    cancelled. Raising `SystemExit` unwinds instead, and the `atexit` hook below
    still runs. 130 = 128+SIGINT, 143 = 128+SIGTERM, the conventional codes
    `docs/specs/ONEUP-0054-python-engine.md` §4.1.2 freezes.
    """
    def handler(_signum, _frame):
        raise SystemExit(code)
    return handler


def _ignore_signal(_signum, _frame) -> None:
    """Swallow a signal that arrives while `cleanup` runs."""


def install_exit_handlers() -> None:
    """Run `cleanup` however this process leaves — including on an exception.

    SIGHUP, the terminal going away, exits 143 as SIGTERM does, not 129: the Bash engine
    traps the two together, and §4.1.2 of the ONEUP-0054 spec freezes that code.
    """
    atexit.register(cleanup)
    signal.signal(signal.SIGINT, _signal_exit(130))
    signal.signal(signal.SIGTERM, _signal_exit(143))
    signal.signal(signal.SIGHUP, _signal_exit(143))

