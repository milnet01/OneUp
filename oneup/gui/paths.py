"""Where OneUp's own files live, and how to start its engine.

**No other module builds a path from its own `__file__`; each imports the
location from here.** (The machine's own folders — `~/.config/autostart`,
`/etc/os-release` — are named where they are used.) A module
under `oneup/gui/` that computes the parent of its own file gets `oneup/gui/`,
so the engine would be looked for in the wrong directory and never found — the
window opens and Run fails (`docs/standards/files-and-naming.md` §4.2).

**Read these through the module — `paths.RUN_STATE`, never
`from .paths import RUN_STATE`.** The suite redirects them to a sandbox so it
cannot touch the machine it runs on (`docs/standards/testing.md` §2), and a
name bound into another module keeps its own copy: the redirect would land
somewhere nobody reads, the suite would stay green, and the window would delete
the real run's `run.state`
(`docs/specs/ONEUP-0034-gui-modules.md` §4.4, INV-2).
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

# Where our bundled files (the engine, the icon) live. Normally the repo root;
# inside a PyInstaller/AppImage bundle they are unpacked flat to _MEIPASS, where
# a nested package directory does not exist at all — which is why the AppImage
# carries the engine's source as data under `engine-src/` (ONEUP-0054 §4.7).
if getattr(sys, "frozen", False):
    HERE = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    # …/oneup/gui/paths.py -> …/ — parents[2] is the repo root, which is where
    # updater.py and the oneup package sit.
    HERE = Path(__file__).resolve().parents[2]


def _state_home() -> Path:
    """The XDG state base directory (ONEUP-0059).

    `XDG_STATE_HOME` wins when it is set to an ABSOLUTE path; anything else —
    unset, empty, or relative — falls back to the specification's own default.
    The absolute test is the specification's ("all paths must be absolute; an
    invalid one must be ignored") and is what stops a stray relative value
    creating a state directory under whatever the working directory happens to
    be. The engine applies the identical rule in `oneup/engine/runstate.py` (and
    the Bash fallback in `update_system.sh`): the two halves must agree, or Stop
    writes where the engine never looks and quietly stops working
    (`docs/design/oneup-2.0.md` §6.5).
    """
    xdg = os.environ.get("XDG_STATE_HOME", "")
    return Path(xdg) if xdg.startswith("/") else Path.home() / ".local" / "state"



def sync_folder(folder: Path) -> None:
    """Make a rename inside `folder` durable. Best effort: the rename has happened."""
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write_whole(path: Path, text: str) -> None:
    """Write `path` whole, through a temporary file and a rename (ONEUP-0184). A full
    disk or a crash part-way leaves the old file rather than a truncated one, which
    systemd refuses as a unit and history.json reads as "never". Raises OSError.

    The data is synced before the rename and the folder after it, or a power cut can
    leave the new name pointing at an empty file (ONEUP-0423)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
        sync_folder(path.parent)
    except BaseException:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def log_dir_ready(win=None, quiet: bool = False) -> bool:
    """Make the log folder, or say why it can't be made (ONEUP-0184). Called before
    a launcher changes any state, so a full or read-only disk leaves the window as
    it was instead of raising out of a slot with a button left disabled. `quiet` is
    for background probes, which have nobody to tell. Qt is imported only on that
    failure path, so this module stays importable with no Qt at all."""
    try:
        STATE_LOG_DIR.mkdir(parents=True, exist_ok=True)
        _prune_by_setting()
        return True
    except OSError as exc:
        if quiet or win is None:
            print(f"OneUp: cannot write logs to {STATE_LOG_DIR}: {exc}", file=sys.stderr)
        else:
            from PySide6.QtCore import QCoreApplication
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(
                win, QCoreApplication.translate("paths", "Can't write OneUp's logs"),
                QCoreApplication.translate(
                    "paths", "OneUp couldn't create its log folder:\n{folder}\n\n{error}").format(
                        folder=STATE_LOG_DIR, error=exc))
        return False


def new_log(kind: str = "") -> Path:
    """A fresh log's path in `STATE_LOG_DIR`, named for the time now.

    `kind` is the middle of the name — `auth`, `check`, `thin` — and "" names an
    update run's log, `<stamp>.log`. The difference matters: `diagnostics.latest_run_log`
    takes a one-dot name for an update run, so a probe that left out its kind would be
    attached to a bug report as the latest run, and kept by pruning as one.

    The file is created here, empty, which is what makes the name this run's own. The
    engine appends, so a timer's run and the window's started in one second wrote into
    one log (ONEUP-0504); the second now gets `<stamp>-2`."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    tail = f".{kind}.log" if kind else ".log"
    n = 1
    while True:
        path = STATE_LOG_DIR / (f"{stamp}{tail}" if n == 1 else f"{stamp}-{n}{tail}")
        try:
            path.touch(exist_ok=False)
        except FileExistsError:
            n += 1
            continue
        except OSError:
            pass            # nothing can be created here: the engine says so when it tries
        return path


# How long OneUp keeps its own logs, in days — the choices Settings offers, in the
# order its button cycles through them (ONEUP-0082). A stored value not on the list
# means the default, so a hand-edited config can never leave the button showing one
# age while pruning uses another.
LOG_KEEP_DAYS = (7, 14, 30, 90, 365)
LOG_KEEP_DEFAULT = 30


def log_keep_days(stored) -> int:
    """The age, in days, a stored `log_keep_days` value means."""
    try:
        days = int(stored)
    except (TypeError, ValueError):
        return LOG_KEEP_DEFAULT
    return days if days in LOG_KEEP_DAYS else LOG_KEEP_DEFAULT


def prune_logs(keep_days: int, keep: set[Path]) -> None:
    """Delete the logs in `STATE_LOG_DIR` last written more than `keep_days` ago,
    except those in `keep`. Age is the file's modification time, not the stamp in
    its name: a long run's log is old by its start time and new by its last line.
    A file that cannot be read or deleted is skipped — pruning never stops a run."""
    cutoff = time.time() - keep_days * 86400
    try:
        logs = list(STATE_LOG_DIR.glob("*.log"))
    except OSError:
        return
    for log in logs:
        try:
            if log not in keep and log.stat().st_mtime < cutoff:
                log.unlink()
        except OSError:
            continue


def _prune_by_setting() -> None:
    """Prune at the age the user chose, keeping the two logs age must not decide:
    the one a running engine names in `run.state`, and the newest update-run log,
    which Copy diagnostics attaches to a bug report. Qt and `diagnostics` are
    imported here, not at the top, so this module stays importable with no Qt."""
    from PySide6.QtCore import QSettings

    from .diagnostics import latest_run_log
    keep = set()
    try:
        lines = RUN_STATE.read_text().splitlines()
        if len(lines) > 1:
            keep.add(Path(lines[1]))
    except (OSError, ValueError):   # unreadable or garbled: keep by age alone
        pass
    preview = None                  # a size preview waiting for Update is no run yet
    with contextlib.suppress(OSError, ValueError, IndexError):
        preview = Path(HOLD_STATE.read_text().splitlines()[1])
    newest = latest_run_log(STATE_LOG_DIR, preview)
    if preview is not None:
        keep.add(preview)
    if newest is not None:
        keep.add(newest)
    prune_logs(log_keep_days(QSettings("OneUp", "OneUp").value("log_keep_days")), keep)



# What an engine's command line contains: either engine, since both write `run.state`.
# The same marks as `runstate._ENGINE_MARKS` in the engine.
ENGINE_MARKS = (b"update_system", b"oneup.engine")


def engine_alive(pid: int) -> bool:
    """Is `pid` a live OneUp engine? The engine's own test (`runstate.run_state_holder`).

    A bare `kill -0` is fooled after a power loss: pids restart at boot, so a stale
    record's pid can belong to any process, and the window then followed a run that did
    not exist (ONEUP-0394). The command line is readable for root's processes too, so an
    engine we may not signal still counts.
    """
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return False
    return any(mark in cmdline for mark in ENGINE_MARKS)


def clear_run_state(pid: int) -> None:
    """Delete `run.state` if it still names `pid`, holding the engines' claim lock.

    Unlocked, a window deleting a stale record could delete the one a starting engine
    had just put in its place, and that run's Stop would then do nothing (ONEUP-0394).
    Same lock file and the same rules as `runstate.claim_lock`; a lock that cannot be
    had at once is skipped, because the engine's claim removes a stale record itself.
    """
    try:
        fd = os.open(f"{RUN_STATE}.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    except OSError:
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with contextlib.suppress(OSError):
            first = RUN_STATE.read_text(errors="replace").split("\n", 1)[0].strip()
            if first == str(pid):
                RUN_STATE.unlink()
    except OSError:
        pass
    finally:
        os.close(fd)

# The lowest Python the engine runs on: `docs/standards/coding.md` §1's floor. Only
# the AppImage asks, because only there is the interpreter the machine's own.
PYTHON_FLOOR = (3, 13)

# What the resolver learned once per process: the machine's python3 and the engine's
# copy (AppImage only), and whether the "not found" line has gone to stderr. One dict,
# so the suite can clear it before each case — a cached answer would otherwise leak
# between them.
_engine_cache: dict = {}


def _reset_engine_cache() -> None:
    _engine_cache.clear()


def _machine_library_path() -> str | None:
    """The `LD_LIBRARY_PATH` a program OneUp starts should have, or None for none.

    A PyInstaller one-file bundle points `LD_LIBRARY_PATH` at its own `_MEI…`
    directory, and every child inherits that (measured 2026-10-02). The bootloader
    keeps the original in `LD_LIBRARY_PATH_ORIG` when there was one; with none, the
    variable must go. Everything here that starts a program applies this one rule."""
    return os.environ.get("LD_LIBRARY_PATH_ORIG")


def _library_path_env() -> list[str]:
    """`env` arguments giving the engine the machine's libraries. The machine's
    python3 must load the machine's libraries — the bundle's go when the window
    exits, mid-run."""
    orig = _machine_library_path()
    return [f"LD_LIBRARY_PATH={orig}"] if orig is not None else ["-u", "LD_LIBRARY_PATH"]


def restore_machine_library_path() -> None:
    """In the AppImage, give every program OneUp starts the machine's libraries.

    The bundle's `LD_LIBRARY_PATH` otherwise reaches what `QDesktopServices.openUrl`
    starts: `kde-open` then loads the bundle's older Qt, fails on a missing
    `Qt_6.12` symbol and opens nothing, so "View release" and "Open log file" did
    nothing (measured 2026-11-07). OneUp's own process is unaffected: the loader
    reads `LD_LIBRARY_PATH` once, at start-up."""
    if not getattr(sys, "frozen", False):
        return
    orig = _machine_library_path()
    if orig is None:
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = orig


_BUNDLE_QT_VARS = ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH")


def restore_machine_qt_paths(app) -> None:
    """In the AppImage, keep the bundle's Qt plugin folders out of what OneUp opens.

    PyInstaller's PySide6 hook sets `QT_PLUGIN_PATH` and `QML2_IMPORT_PATH` to the
    bundle's folders, and `QDesktopServices.openUrl` passes them on: Okular then
    loaded the bundle's platform plugins, aborted, and "Open log file" opened
    nothing (ONEUP-0453, measured 2026-11-23). Call it once the QApplication exists:
    its plugin folders are pinned first, so OneUp's own Qt keeps them. Only entries
    inside the bundle are removed."""
    if not getattr(sys, "frozen", False):
        return
    app.setLibraryPaths(app.libraryPaths())
    bundle = getattr(sys, "_MEIPASS", None)
    if not bundle:
        return
    for var in _BUNDLE_QT_VARS:
        value = os.environ.get(var)
        if value is None:
            continue
        kept = [p for p in value.split(os.pathsep)
                if p and not (p == bundle or p.startswith(bundle.rstrip("/") + "/"))]
        if kept:
            os.environ[var] = os.pathsep.join(kept)
        else:
            os.environ.pop(var, None)


def _machine_python() -> str | None:
    """The machine's python3, if it meets PYTHON_FLOOR. Asked once per process."""
    if "python3" not in _engine_cache:
        found, ok = shutil.which("python3"), False
        if found:
            env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
            if (orig := _machine_library_path()) is not None:
                env["LD_LIBRARY_PATH"] = orig
            probe = f"import sys; sys.exit(sys.version_info < {PYTHON_FLOOR!r})"
            try:
                ok = subprocess.run([found, "-c", probe], env=env,  # noqa: S603
                                    capture_output=True, timeout=10).returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
        _engine_cache["python3"] = found if ok else None
    return _engine_cache["python3"]


def _engine_copy() -> Path | None:
    """The AppImage's engine, copied out of the bundle (ONEUP-0054 §4.7).

    The bundle's mount goes when the window exits, and an engine still reading
    from it mid-transaction would break INV-5 — so the source is copied to a
    directory named for its own content and run from there. Written whole into a
    temporary sibling and renamed into place, so a half-written copy is never
    launched. Older copies are left alone: nothing records which one a live engine
    is using, so no deletion can be shown safe.

    Worked out once per process: the bundle cannot change under a running window,
    and every `engine_available` call resolves the engine, so hashing each time read
    every source file on the window's thread again. A copy deleted since is made
    again."""
    cached = _engine_cache.get("copy")
    if cached is not None and (cached / "oneup" / "engine" / "__main__.py").is_file():
        return cached
    _engine_cache["copy"] = copy = _copy_engine_source()
    return copy


def _copy_engine_source() -> Path | None:
    """`_engine_copy`'s work: hash the bundle's engine source and copy it out."""
    src = HERE / "engine-src"
    files = sorted(p for p in src.rglob("*.py") if "__pycache__" not in p.parts) \
        if src.is_dir() else []
    if not files:
        return None
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(src).as_posix().encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    dest = STATE_DIR / "engine" / digest.hexdigest()[:16]

    def whole() -> bool:
        return all((dest / path.relative_to(src)).is_file() for path in files)

    if whole():
        return dest
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=dest.name + ".", dir=dest.parent))
        try:
            for path in files:
                target = tmp / path.relative_to(src)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
            if dest.exists() and not whole():
                # Part of a copy, left by a cleaner or a half-done delete. A rename onto
                # it fails, so the engine was never found again (ONEUP-0504). Moved
                # aside, not deleted in place: root's engine may have written bytecode
                # in it that this user cannot delete.
                aside = tmp.with_name(tmp.name + ".old")
                os.replace(dest, aside)
                shutil.rmtree(aside, ignore_errors=True)
            os.replace(tmp, dest)
        except OSError:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    except OSError:
        pass                     # another process won the rename, or the disk is full
    return dest if whole() else None


def _resolve_engine() -> tuple[list[str] | None, list[str]]:
    """The argv prefix that launches the engine, or None — plus what was tried.

    A missing engine is decided here, not by each caller
    (`docs/standards/files-and-naming.md` §7 Trap 4): this reports what it tried,
    and says so on stderr once per process, so a guard that returns silently still
    leaves a trace (ONEUP-0054 §4.7: "so no caller has to")."""
    if getattr(sys, "frozen", False):
        python, copy = _machine_python(), _engine_copy()
        tried = [f"the engine source in {HERE / 'engine-src'}",
                 f"a python3 of {PYTHON_FLOOR[0]}.{PYTHON_FLOOR[1]} or newer on PATH"]
        # ONEUP_BACKEND=sudo: the AppImage's engine never uses a system service, which
        # may be a different version from it (ONEUP-0249 INV-10).
        prefix = (["env", *_library_path_env(), f"PYTHONPATH={copy}", "ONEUP_BACKEND=sudo",
                   python, "-P", "-m", "oneup.engine"] if python and copy else None)
    else:
        main = HERE / "oneup" / "engine" / "__main__.py"
        tried = [str(main)]
        inherited = os.environ.get("PYTHONPATH", "")
        pythonpath = f"{HERE}{os.pathsep}{inherited}" if inherited else str(HERE)
        prefix = (["env", f"PYTHONPATH={pythonpath}", sys.executable, "-P", "-m", "oneup.engine"]
                  if main.is_file() else None)
    if prefix is None and not _engine_cache.get("reported"):
        _engine_cache["reported"] = True
        print(f"OneUp: the update engine was not found; tried {'; '.join(tried)}",
              file=sys.stderr)
    return prefix, tried


def engine_argv(*args: str, env: dict[str, str] | None = None) -> list[str]:
    """The full command that launches the engine, program first.

    `env` adds variables for this one launch, ahead of the resolver's own `env`, so
    a variable the resolver sets wins (the AppImage's `ONEUP_BACKEND=sudo`).

    A `QProcess` site takes `argv[0]` as the program and `argv[1:]` as its
    arguments; a `subprocess` site passes the list whole. Every launch in the
    window goes through here. Call it only where `engine_available()` said yes —
    with no engine there is no command to give, and it raises.

    The argv is headed by `env` carrying `PYTHONPATH`: `-m` resolves only from
    the package's parent otherwise, and an argv cannot carry an environment any
    other way short of a per-site environment at every call site. The engine
    spells a call the same way (`sudo env LC_ALL=C bash -c` in `oneup/engine/transaction.py`).
    """
    prefix, tried = _resolve_engine()
    if prefix is None:
        raise FileNotFoundError(f"no update engine; tried {'; '.join(tried)}")
    extra = ["env", *(f"{k}={v}" for k, v in env.items())] if env else []
    return [*extra, *prefix, *args]


def engine_environ() -> dict[str, str]:
    """The environment the engine is launched with: this process's, changed by the
    `env` words heading the resolver's argv. The window asks the engine's own
    `route.engine_route` with it, so both read the same route (ONEUP-0249 §4.10)."""
    environ = dict(os.environ)
    prefix = _resolve_engine()[0] or []
    i = 1 if prefix[:1] == ["env"] else len(prefix)
    while i < len(prefix):
        word = prefix[i]
        if word == "-u" and i + 1 < len(prefix):
            environ.pop(prefix[i + 1], None)
            i += 2
        elif "=" in word:
            name, _, value = word.partition("=")
            environ[name] = value
            i += 1
        else:
            break                                   # the program: env's words end here
    return environ


def engine_available() -> bool:
    """Can the engine be launched? The guard every launch site checks first."""
    return _resolve_engine()[0] is not None


def engine_tried() -> str:
    """What the resolver looked for, for a "could not find" message."""
    return "\n".join(_resolve_engine()[1])


# The root updater.py — the thing a launcher names. Resolved once, here, because
# a systemd unit built from a package module's __file__ would run
# `python3 …/oneup/gui/autostart.py --check`, which does nothing at all, and the
# existing assertions pass either way (spec §4.4).
ENTRY_POINT = HERE / "updater.py"
# OneUp's own translation catalogues, `oneup_<lang>.qm` (ONEUP-0032 §4.2). Resolved
# from the package's location, never the working directory, so a checkout, the
# AppImage and the RPM find it by the same relative path. 2.0 ships none, so the
# directory need not exist: a missing catalogue is the normal case.
TRANSLATIONS_DIR = HERE / "oneup" / "translations"
STATE_DIR = _state_home() / "oneup"
HISTORY = STATE_DIR / "history.json"
STATE_LOG_DIR = STATE_DIR / "logs"
# Where the engine records a run in flight, so a window that opens mid-run can find
# it, say so, and follow the log instead of letting the user launch a second run that
# can only fail on the package lock (ONEUP-0045). Must match RUN_STATE in
# oneup/engine/runstate.py (and RUN_STATE_FILE in the update_system.sh fallback).
RUN_STATE = STATE_DIR / "run.state"
# Creating this file asks a running engine to stop at its next safe point. Must match
# STOP_REQUEST in oneup/engine/runstate.py (STOP_FILE in update_system.sh).
STOP_REQUEST = STATE_DIR / "stop.request"
# ONEUP-0044's pair, and they are a contract between the two halves in exactly the way
# the two above are — not part of the marker protocol, because the window writes one of
# them (`docs/reference/marker-protocol.md` §8).
#
# `hold.state` is written by a held engine and read by us: line 1 is its pid, which is
# how we tell a live hold from one a SIGKILLed engine left behind. Must match
# HOLD_STATE in oneup/engine/runstate.py (HOLD_STATE_FILE in update_system.sh).
HOLD_STATE = STATE_DIR / "hold.state"
# `go.request` is written by US to tell a held engine to proceed, and carries a
# comma-separated step list on line 1 and nothing else. It is an authorisation read by a
# root process, so the engine refuses the whole list if any key is unknown rather than
# running the part that resolved. Must match GO_REQUEST in oneup/engine/runstate.py
# (GO_FILE in update_system.sh).
GO_REQUEST = STATE_DIR / "go.request"
# zypper's package cache, which is world-readable — so OneUp can weigh it without root.
# This is the ONLY byte figure available during the prefetch phase: zypper prints one line
# per finished package and nothing else, so an 86 MB download from a slow mirror produced
# no output for ten minutes at a stretch and read as a dead app.
ZYPP_PACKAGE_CACHE = Path("/var/cache/zypp/packages")
