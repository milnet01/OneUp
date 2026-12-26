"""Starting OneUp, with a window or without one.

`--check` and `--update` are the headless modes the two optional systemd user
timers invoke; everything else builds the window. A launch always defers to a
copy that is already running, tray or no tray (ONEUP-0084).
"""
from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from functools import partial

from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from .. import APP_ID, APP_NAME
from . import i18n, markers, paths, placement, theme, theme_file, tray, weekly
from .theme import _app_icon, apply_app_theme, keep_popup_frame
from .window import Updater


def _headless_engine(args: list[str], read) -> int:
    """Run the engine for a timer, echoing every line it prints and handing each marker
    to `read`. Returns its exit status.

    The output is read line by line and written straight back out, so a terminal user
    and the systemd journal still see the run go past (ONEUP-0077 INV-6) and nothing
    buffers a whole transcript. stderr is left inherited: it carries no markers, and
    redirecting it would swallow the engine's own refusals.

    `ONEUP_NONINTERACTIVE=1`: nobody is at the screen for a timer run, so the engine
    must never let polkit ask (ONEUP-0249 INV-16)."""
    proc = subprocess.Popen(  # noqa: S603 — the resolver's argv, no shell.
        paths.engine_argv(*args, env={"ONEUP_NONINTERACTIVE": "1"}),
        stdout=subprocess.PIPE, text=True,
        errors="replace", bufsize=1)
    echo = True
    for line in proc.stdout or ():
        if echo:
            try:
                sys.stdout.write(line)
                sys.stdout.flush()
            except OSError:      # the terminal closed; the markers still matter (ONEUP-0427)
                echo = False
                _discard_stdout()
        if line.startswith("@@"):
            parsed = markers.split_marker(line.rstrip("\n"))
            if parsed:
                read(parsed[0], parsed[1])
    return proc.wait()


def _discard_stdout() -> None:
    """Point stdout at /dev/null once its reader has gone, so the flush at exit
    does not raise BrokenPipeError again (the recipe in Python's `signal` docs)."""
    with contextlib.suppress(OSError, ValueError):
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        os.close(devnull)


def _notify(flag: str, title: str, body: str) -> None:
    """Raise a desktop notification with no display and no Qt: the desktop's
    notification service, as the engine did (ONEUP-0077 INV-4). Never fatal. One the
    desktop could not show is kept for the window (ONEUP-0593). `flag` is the timer's."""
    if tray.notify(title, body, wait=True):
        weekly.told(flag)
    else:
        weekly.keep(flag, title, body)


def _headless_log(kind: str) -> str | None:
    """A timestamped log under the window's own log folder, so a notification can
    name it (ONEUP-0077 §4). None, said on stderr, when the folder can't be made."""
    if not paths.log_dir_ready(quiet=True):
        return None
    return str(paths.new_log(kind))


def _headless_start(path: str, kind: str) -> str | None:
    """The log a timer's run writes to, or None where the run cannot start — once a
    notification has said why. stderr reaches only the journal, so without one a timer
    failed every week and nobody was told (ONEUP-0502). `path` is "run" or "check",
    as in the notification table. Call it once the application object exists."""
    if paths.engine_available():
        log = _headless_log(kind)
        if log is not None:
            return log
        reason = QCoreApplication.translate(
            "app", "OneUp couldn't write to its log folder:\n{folder}").format(
                folder=paths.STATE_LOG_DIR)
    else:
        reason = QCoreApplication.translate(
            "app", "OneUp couldn't find its update engine. It looked for:\n{tried}").format(
                tried=paths.engine_tried())
    _notify(weekly.CHECK if path == "check" else weekly.UPDATE,
            *markers.not_started_notification(path, reason))
    return None


def _headless_app() -> QCoreApplication:
    """The application object a timer path needs before it renders a sentence.
    A `QCoreApplication`, which needs no display — a timer may have none — and
    without which no catalogue can be installed (ONEUP-0032 §4.2, INV-9)."""
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    i18n.load()
    return app


def _headless_check() -> int:
    """`oneup --check`: the engine's read-only check, and the window's notification.
    This is what the optional weekly systemd-user timer invokes."""
    app = _headless_app()  # noqa: F841 — held for the run: the catalogues live on it
    log = _headless_start("check", "check")
    if log is None:
        return 1
    seen = {"total": 0, "reasons": [], "at_least": False}

    def read(tag: str, parts: list[str]) -> None:
        if tag == "CHECK" and parts[0] == "TOTAL":
            seen["total"], seen["at_least"] = markers.check_count(parts)
        elif tag == "CHECK_UNKNOWN":
            seen["reasons"].append(markers.render_check_unknown(parts[1:]))

    rc = _headless_engine(["--check", f"--log={log}"], read)
    note = markers.check_notification(seen["total"], seen["reasons"], seen["at_least"])
    if note:
        _notify(weekly.CHECK, *note)
    return rc


def _headless_update() -> int:
    """`oneup --update`: the FULL engine and the window's end-of-run notification, no
    GUI. This is what the optional weekly systemd-user UPDATE timer invokes. `--update`
    is a GUI-only token — the engine runs its default steps, which is every step, and
    is NEVER handed --update (its arg parser would reject it). --auto-skip-repos is
    additive: an unattended run should set a single broken software source aside and
    finish the rest, not fail the whole update."""
    app = _headless_app()  # noqa: F841 — held for the run: the catalogues live on it
    log = _headless_start("run", "")
    if log is None:
        return 1
    seen = {"done": None, "count": "", "changed": False, "skipped": [], "held": False}

    def read(tag: str, parts: list[str]) -> None:
        if tag == "DONE" and parts:
            seen["done"] = parts[0]
        elif tag == "INSTALLED" and parts:
            seen["count"] = parts[0]
            sys_and_fw_changed = parts[1:3]
            seen["changed"] = "yes" in sys_and_fw_changed
        elif tag == "REPO_SKIPPED" and parts and parts[0]:
            seen["skipped"].append(parts[0])
        elif tag == "HINT" and parts and markers.is_held(parts[0]):
            seen["held"] = True

    rc = _headless_engine(["--auto-skip-repos", f"--log={log}"], read)
    _notify(weekly.UPDATE, *markers.run_notification(
        seen["done"], seen["count"], seen["changed"], seen["skipped"], log, seen["held"]))
    return rc


def _raise_existing_instance(intent: bytes) -> bool:
    """True if another OneUp for this user answered, and was told what we wanted.

    `intent` is `tray.SHOW_INTENT` for a person launching OneUp — raise the running
    window — or `tray.TRAY_INTENT` for the autostart entry, which must NOT throw a
    window up over whatever the user is doing at login; it only needs to learn that
    someone is resident.
    """
    return tray.send_intent(tray.single_instance_name(), intent)


def _build_window(argv: list[str]) -> Updater | None:
    """Claim the single-instance socket, THEN build the window; None when another
    copy owns the socket and has been told what this launch wanted.

    The claim comes first because building the window is not free: it rewrites
    launchers, asks GitHub for a newer version and runs the engine. Two copies
    started together at login — KDE's autostart entry plus Plasma restoring the
    window left open at logout (ONEUP-0084) — used to do all of that twice
    before the loser found out (ONEUP-0427)."""
    owned, server = tray._claim_single_instance(QApplication.instance())
    if not owned:
        _raise_existing_instance(tray.TRAY_INTENT if "--tray" in argv else tray.SHOW_INTENT)
        return None
    win = Updater()
    if server is not None:
        tray._adopt_server(win, server)
    return win


def _rethemed(app: QApplication, *_):
    """The desktop switched light/dark: re-theme, then rebuild the tray icon. A theme
    chosen by name follows nothing, so it is left as it is (ONEUP-0027 INV-9).

    `apply_app_theme` deliberately does not touch the tray — the icon has no
    parent widget and belongs to its window — so without this second half the
    icon keeps the old palette's colours on this route (ONEUP-0027 INV-8).
    """
    stored = QSettings("OneUp", "OneUp").value("theme", theme.SYSTEM)
    if theme.resolve(str(stored)) is not None:
        return
    apply_app_theme(app)
    for widget in app.topLevelWidgets():
        if getattr(widget, "_tray", None) is not None:
            tray.refresh_icon(widget)


def main():
    paths.restore_machine_library_path()
    if "--check" in sys.argv[1:]:
        sys.exit(_headless_check())
    if "--update" in sys.argv[1:]:
        sys.exit(_headless_update())

    # sys.argv, so Qt sees its own options — `-reverse` is how the right-to-left
    # test reaches the window (ONEUP-0032 §4.2). Qt leaves sys.argv as it found it.
    app = QApplication(sys.argv)
    paths.restore_machine_qt_paths(app)
    i18n.load()
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)  # ties the window to its .desktop/icon
    placement.install_message_box_centring(app)

    # One theming entry point (module-level apply_app_theme): it folds in the
    # user's text-size and high-contrast settings, and the Settings controls call
    # the same function, so every path stays consistent.
    theme_file.load()       # first, or a stored imported theme names nothing yet
    apply_app_theme(app)
    try:  # re-theme live when the desktop switches light/dark (Qt 6.5+)
        app.styleHints().colorSchemeChanged.connect(partial(_rethemed, app))
    except (AttributeError, TypeError):
        pass
    app.paletteChanged.connect(lambda *_: keep_popup_frame(app))

    argv = sys.argv[1:]
    tray_wanted = (QSettings("OneUp", "OneUp").value("tray_enabled", False, type=bool)
                   and QSystemTrayIcon.isSystemTrayAvailable())

    icon = _app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    # Defer to a copy that is already running — ALWAYS, not only when the tray is on:
    # two copies are two tray icons, two check timers and two engines able to race
    # for the zypper lock (ONEUP-0084). The socket is held for the whole life of the
    # process, so the NEXT launch has something to defer to.
    win = _build_window(argv)
    if win is None:
        sys.exit(0)   # the running copy has been told; nothing left for us to do
    if not icon.isNull():
        win.setWindowIcon(icon)
    if tray_wanted:
        tray._ensure_tray(win)                 # owns quit-behaviour, server, and the check timer
        if "--tray" not in argv:
            win.show()                     # autostart (--tray) starts hidden; a normal launch shows
    else:
        win.show()   # no tray wanted/available (incl. --tray with no tray): degrade
    app.exec()
