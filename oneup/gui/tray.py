"""Living in the system tray.

The tray icon and its silent background check, plus the single-instance socket
— which is armed on EVERY GUI launch and never torn down while the process
lives, because two copies are two check timers and two engines racing for the
zypper lock whether or not a tray icon is involved (ONEUP-0084).
"""
from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
from datetime import datetime
from functools import partial

import shiboken6
from PySide6.QtCore import QCoreApplication, QDir, QLockFile, QProcess, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QAbstractSocket, QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .. import APP_ID, APP_NAME
from . import app_update, autostart, i18n, markers, paths, run, theme
from .theme import _app_icon

# Single-instance handshake budget (ONEUP-0084). Both ends are local sockets on the
# same machine, so this is generous; it only has to be long enough that a copy still
# working through its own startup can still answer before we conclude it isn't there.
SINGLE_INSTANCE_TIMEOUT_MS = 500
# How long a launch waits for another one's claim (ONEUP-0427). A holder probes once and
# writes once, each bounded by the timeout above, so this covers both with room over.
CLAIM_LOCK_TIMEOUT_MS = 4 * SINGLE_INSTANCE_TIMEOUT_MS
# What a launch that lost the socket tells the winner (`send_intent`). Anything else
# reads as "a person launched OneUp" and raises the window, so an intent is named
# here, never spelled at its sender (ONEUP-0403).
PROBE_INTENT = b"probe"   # another copy checking whether this one is alive
TRAY_INTENT = b"tray"     # the login autostart entry: stay hidden
SHOW_INTENT = b"show"     # a person launched OneUp: raise the window


# Tray: one QTimer drives both the short initial check and the recurring one, so a
# single .stop() on tray-off cancels everything (no stray one-shot survives).
TRAY_INITIAL_DELAY_MS = 4000                 # first check ~4s after launch (don't slow login)
# Then every so many hours — the choices Settings offers, in the order its button
# cycles through them (ONEUP-0279). An hour is the floor the user set: on the service
# route each check refreshes the software sources first. A stored value not on the
# list means the default, as Keep logs does.
TRAY_CHECK_HOURS = (1, 2, 3, 6, 12, 24)
TRAY_CHECK_DEFAULT = 6


def tray_check_hours(stored) -> int:
    """The gap, in hours, a stored `tray_check_hours` value means."""
    try:
        hours = int(stored)
    except (TypeError, ValueError):
        return TRAY_CHECK_DEFAULT
    return hours if hours in TRAY_CHECK_HOURS else TRAY_CHECK_DEFAULT


def _tray_check_interval_ms(win) -> int:
    return tray_check_hours(win.settings.value("tray_check_hours")) * 60 * 60 * 1000


def single_instance_name() -> str:
    """Per-user, so two people logged into the same machine each get their own copy.

    Overridable so the suite can exercise the guard without connecting to the user's
    LIVE OneUp — which would pop their window open mid-test, and would make the
    result depend on whether they happen to have it running
    (docs/standards/testing.md §2).
    """
    return os.environ.get("ONEUP_INSTANCE_NAME") or f"OneUp-{os.getuid()}"


def _tray_icon(attention: bool) -> QIcon:
    """Compose the tray icon at runtime: the app icon, plus an amber badge when
    updates are waiting. Drawn (not themed), so it reads on any desktop theme;
    falls back to a plain disc if the app icon can't be found (never blank).

    Its four colours are palette tokens (ONEUP-0027 §4.3), read through
    `current_palette()` on every call so a theme change repaints the badge. Nothing
    rebuilds it by itself: `apply_app_theme` leaves the tray alone, so each re-theme
    path calls `refresh_icon` after it (`app.py`, `window.py`)."""
    pal = theme.current_palette()
    base = _app_icon()
    if not base.isNull():
        pm = base.pixmap(64, 64)
    else:
        pm = QPixmap(64, 64)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(pal["trayidle"]))
        p.drawEllipse(8, 8, 48, 48)
        p.end()
    if attention:
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(pal["trayrim"]))
        p.setBrush(QColor(pal["trayattn"]))
        d = 26
        x, y = pm.width() - d - 3, pm.height() - d - 3
        p.drawEllipse(x, y, d, d)
        # An exclamation mark inside the disc, so "updates waiting" differs in
        # SHAPE and not only in colour — an amber dot alone is invisible to a
        # colour-blind user (ONEUP-0028).
        font = QFont()
        font.setBold(True)
        font.setPixelSize(int(d * 0.72))
        p.setFont(font)
        p.setPen(QColor(pal["traymark"]))
        p.drawText(QRectF(x, y, d, d), Qt.AlignCenter, "!")
        p.end()
    return QIcon(pm)


def _show_window(win):
    """Un-hide + best-effort raise. Un-hiding is reliable; the focus-raise is
    subject to the same Wayland limitation the app documents for recenter."""
    app_update.refresh_restart(win)   # OneUp may have been updated while hidden
    win.showNormal()
    win.raise_()
    win.activateWindow()


def _tray_check_args(log_path) -> list[str]:
    # The read-only check, WITHOUT --notify: the ambient icon replaces the popup.
    # ARGUMENTS only — `paths.engine_argv` supplies the engine (ONEUP-0054 §4.7).
    return ["--check", f"--log={log_path}"]


def _tray_check(win):
    """Run the engine's read-only --check on its own QProcess and read only the
    TOTAL marker — never disturbs the window's task rows / progress / run state."""
    if not paths.engine_available():
        return
    # A second engine beside one this window drives or follows would read the system while
    # the first is still changing it. The next timed check asks again (ONEUP-0515).
    # So does an engine a weekly timer started, which only run.state names (ONEUP-0610).
    if win._liveness_active or win._read_run_state() is not None:
        return
    proc = win._traycheck_proc
    if proc is not None and proc.state() != QProcess.NotRunning:
        return  # a check is already in flight
    try:
        log = _traycheck_log()
    except OSError as exc:        # a full or read-only disk skips this check (ONEUP-0184)
        print(f"OneUp: tray check skipped, cannot write {paths.STATE_LOG_DIR}: {exc}",
              file=sys.stderr)
        return
    win._traycheck_buf = ""
    win._traycheck_dec = markers.utf8_decoder()
    win._traycheck_unknown = False
    p = QProcess(win)
    p.setProcessChannelMode(QProcess.MergedChannels)
    p.readyReadStandardOutput.connect(partial(_on_traycheck_output, win))
    p.finished.connect(partial(_on_traycheck_finished, win))
    win._traycheck_proc = p
    argv = paths.engine_argv(*_tray_check_args(log))
    p.start(argv[0], argv[1:])


def _traycheck_log():
    """One rolling log for the silent tray check, truncated each run (ONEUP-0024).
    A resident tray checks up to 24 times a day indefinitely; a per-run timestamped file would
    pile up. The engine appends its `--log` to the truncated file, so reusing one
    fixed name still overwrites (the output is silent, so no history is lost)."""
    paths.STATE_LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = paths.STATE_LOG_DIR / "traycheck.log"
    path.write_text("")   # roll: overwrite the previous check's output
    return path


def _on_traycheck_output(win):
    chunk = win._traycheck_dec.decode(bytes(win._traycheck_proc.readAllStandardOutput()))
    lines, win._traycheck_buf = markers.split_lines(win._traycheck_buf, chunk)
    for line in lines:
        _parse_tray_line(win, line)


def _parse_tray_line(win, line: str):
    # A source the check couldn't read makes the total a floor, not an answer —
    # the tray must not sit there quietly claiming "up to date" (ONEUP-0056).
    # The engine emits CHECK_UNKNOWN before the TOTAL it qualifies.
    split = markers.split_marker(line) if line.startswith("@@") else None
    if split is None:
        return
    tag, parts, _rest = split
    if tag == "CHECK_UNKNOWN":
        win._traycheck_unknown = True
    elif tag == "CHECK" and parts[0] == "TOTAL":
        total, at_least = markers.check_count(parts)
        apply_tray_total(win, total, uncertain=win._traycheck_unknown, at_least=at_least)


def _on_traycheck_finished(win, *args):
    if not shiboken6.isValid(win):   # destroyed with its window (ONEUP-0204)
        return
    if win._traycheck_proc is not None:
        win._traycheck_proc.deleteLater()   # don't accumulate over a long session
        win._traycheck_proc = None


def _tooltip(n: int, uncertain: bool = False, at_least: bool = False) -> str:
    """What the tray icon says on hover once a check has answered.

    `at_least`: the total is the rootless floor (ONEUP-0329 §4.6). A zero still
    reads "up to date".
    """
    if uncertain:
        return (i18n.counted("tray-waiting-partial", n).format(app=APP_NAME) if n > 0
                else QCoreApplication.translate(
                    "tray", "{app} — couldn't check for updates").format(app=APP_NAME))
    if n > 0:
        key = "tray-waiting-at-least" if at_least else "tray-waiting"
        return i18n.counted(key, n).format(app=APP_NAME)
    return QCoreApplication.translate("tray", "{app} — up to date").format(app=APP_NAME)


def apply_tray_total(win, n: int, uncertain: bool = False, at_least: bool = False):
    win._tray_total = n
    win._tray_at_least = at_least
    win._tray_uncertain = uncertain   # a rebuilt tooltip must not drop it (ONEUP-0400)
    win._tray_checked_at = datetime.now()
    if win._tray is None:
        return
    win._tray.setIcon(_tray_icon(n > 0))
    win._tray.setToolTip(_tooltip(n, uncertain, at_least))


def _claim_single_instance(parent):
    """Claim the per-user socket so a later launch defers to THIS copy.

    Returns `(owned, server)`. `(False, None)`: a live copy answered, so this one
    must hand over and exit. `(True, server)`: ours. `(True, None)`: the socket
    could not be made for some other reason — a full or unwritable temporary
    folder — so this copy runs unguarded and says why on stderr; exiting there
    left the user with no window and no message (ONEUP-0427).

    Listen first, and clear the address only once a connect has PROVEN nobody
    answers it: removeServer() unlinks whatever socket is there, a LIVE one
    included, and calling it up front made a second launch evict the first —
    two copies at login, two tray icons (ONEUP-0084).

    The lock serialises that remove-and-listen. Without it, two copies finding a
    crashed copy's socket both proved it stale, and the second removal deleted
    the first copy's live socket, leaving two resident copies (ONEUP-0427).
    """
    name = single_instance_name()
    lock = QLockFile(_claim_lock_path(name))
    locked = lock.tryLock(CLAIM_LOCK_TIMEOUT_MS)   # not in time: go on without it
    try:
        server = QLocalServer(parent)
        if server.listen(name):
            return True, server
        if server.serverError() == QAbstractSocket.SocketError.AddressInUseError:
            if _live_copy_answers(name):
                server.deleteLater()
                return False, None
            QLocalServer.removeServer(name)  # proven stale (a crash left it)
            if server.listen(name):
                return True, server
        print(f"OneUp: no single-instance guard, so a second launch will not find this "
              f"copy ({server.errorString()})", file=sys.stderr)
        server.deleteLater()
        return True, None
    finally:
        if locked:
            lock.unlock()


def _claim_lock_path(name: str) -> str:
    """Beside the socket file, where QLocalServer puts a name that is not a path."""
    return (name if os.path.isabs(name) else os.path.join(QDir.tempPath(), name)) + ".lock"


def _live_copy_answers(name: str) -> bool:
    """Connect to `name`; True when a running copy answered.

    The probe is itself a connection, so it says so: with no intent the winner
    would read "a person launched OneUp" and throw its window up at login
    (ONEUP-0403)."""
    return send_intent(name, PROBE_INTENT)


def send_intent(name: str, intent: bytes) -> bool:
    """Tell the copy listening on `name` what this launch wants; True if one answered.

    The one sender of every intent — the probe here and `app`'s hand-over — so the
    handshake cannot differ between them. `_on_single_instance_connection` reads it."""
    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(SINGLE_INSTANCE_TIMEOUT_MS):
        return False
    sock.write(intent)
    sock.flush()
    sock.waitForBytesWritten(SINGLE_INSTANCE_TIMEOUT_MS)
    sock.disconnectFromServer()
    return True


def _adopt_server(win, server):
    """Hand a claimed socket to the window, and answer any launch that arrived
    while the window was being built: Qt signals newConnection once per
    connection, and nobody was listening for that one."""
    server.newConnection.connect(partial(_on_single_instance_connection, win))
    win._local_server = server
    while server.hasPendingConnections():
        _on_single_instance_connection(win)


def _arm_single_instance(win):
    """Claim the socket for a window that does not hold it yet — `_ensure_tray`'s
    call, for a copy that ran unguarded. True unless another live copy owns it.

    Armed on EVERY GUI launch, not only a resident one, and never torn down
    while the process lives: two copies are two check timers and two engines
    racing for the zypper lock whether or not a tray icon is involved.
    """
    if win._local_server is not None:
        return True                          # already ours, from an earlier call
    owned, server = _claim_single_instance(win)
    if server is not None:
        _adopt_server(win, server)
    return owned


def _on_single_instance_connection(win):
    conn = win._local_server.nextPendingConnection()
    if conn is None:
        return
    intent = ""
    if conn.waitForReadyRead(SINGLE_INSTANCE_TIMEOUT_MS):
        intent = bytes(conn.readAll()).decode(errors="replace").strip()
    conn.close()
    # The autostart entry, and another copy's liveness probe, only need to learn that
    # someone is already resident. Anything else is a person launching OneUp.
    if intent not in (TRAY_INTENT.decode(), PROBE_INTENT.decode()):
        _show_window(win)


def _on_tray_activated(win, reason):
    if reason == QSystemTrayIcon.Trigger:    # left-click
        _show_window(win)


def _on_tray_timer(win):
    _tray_check(win)
    win._tray_timer.setInterval(_tray_check_interval_ms(win))  # short first fire, then hours


def _refresh_traycheck_label(win):
    win.traycheck_btn.setText(i18n.counted(
        "tray-every", tray_check_hours(win.settings.value("tray_check_hours"))))


def on_traycheck_clicked(win):
    """Store the next gap and show it. A timer already past its first fire takes the
    new gap at once, counted from now; one still in its short first delay keeps it."""
    hours = TRAY_CHECK_HOURS
    current = tray_check_hours(win.settings.value("tray_check_hours"))
    win.settings.setValue("tray_check_hours", hours[(hours.index(current) + 1) % len(hours)])
    _refresh_traycheck_label(win)
    timer = win._tray_timer
    if timer is not None and timer.interval() != TRAY_INITIAL_DELAY_MS:
        timer.setInterval(_tray_check_interval_ms(win))


def refresh_icon(win):
    """Rebuild the tray icon for the palette in force (ONEUP-0027 INV-8).

    The icon is painted from theme colours, so a theme change has to rebuild it.
    Deliberately NOT `_tray_update`, which is the menu's "Update now" action and
    starts a privileged run; the two were confused once and a theme change
    started an update.

    The tooltip is left alone: it reports the last check, which a theme change
    does not alter.
    """
    if win._tray is None:
        return
    win._tray.setIcon(_tray_icon(win._tray_total > 0))


def _tray_update(win):
    """The menu's "Update now". Raise the window; start a run only where its own Run
    button could. That button is disabled while a run, a check or a followed run is
    going, and starting anyway wiped the live display and began a second engine
    (ONEUP-0391)."""
    # A run clears the banner, so a kept weekly message waits for the next show rather
    # than be shown and lost at once (ONEUP-0610).
    win._tray_run = win.run_btn.isEnabled()
    try:
        _show_window(win)
    finally:
        win._tray_run = False
    if win.run_btn.isEnabled():
        run.start_run(win)


def _ensure_tray(win):
    """The single 'become resident' entry point — idempotent. Every path that makes
    OneUp resident funnels through it, so all resident setup lives in one place."""
    if win._tray is not None or not win._tray_available:
        return
    if not _arm_single_instance(win):
        # This copy ran unguarded and another now holds the socket, so that one is the
        # resident copy; a second icon and timer would race it. Stay a plain window,
        # shown, because a hidden one with no icon could be neither reached nor quit.
        print("OneUp: another copy is already running in the tray; "
              "this one stays an ordinary window.", file=sys.stderr)
        _show_window(win)
        return
    win._tray = QSystemTrayIcon(win)
    # Parent the menu to win: setContextMenu does not reparent it, and an
    # unparented QMenu can be garbage-collected out from under the tray icon.
    menu = QMenu(win)
    menu.addAction(QCoreApplication.translate("tray", "Check now"), partial(_tray_check, win))
    menu.addAction(QCoreApplication.translate("tray", "Update now"), partial(_tray_update, win))
    menu.addAction(QCoreApplication.translate("tray", "Open OneUp"), partial(_show_window, win))
    menu.addSeparator()
    menu.addAction(QCoreApplication.translate("tray", "Quit"), win._quit_requested)
    win._tray.setContextMenu(menu)
    win._tray.activated.connect(partial(_on_tray_activated, win))
    win._tray.setIcon(_tray_icon(win._tray_total > 0))
    win._tray.setToolTip(
        QCoreApplication.translate("tray", "{app} — not checked yet").format(app=APP_NAME)
        if win._tray_checked_at is None else _tooltip(
            win._tray_total, win._tray_uncertain, at_least=win._tray_at_least))
    win._tray.show()
    win._tray_timer = QTimer(win)
    win._tray_timer.timeout.connect(partial(_on_tray_timer, win))
    win._tray_timer.start(TRAY_INITIAL_DELAY_MS)
    QApplication.setQuitOnLastWindowClosed(False)


def _teardown_tray(win):
    """Reverse every _ensure_tray step. Never leaves the app invisible + unquittable.

    Deliberately does NOT release the single-instance server: that guard belongs
    to the process, not to residency (ONEUP-0084). Switching the tray off must
    not make a second copy launchable. It dies with the process either way.
    """
    if win._tray_timer is not None:
        win._tray_timer.stop()
        win._tray_timer = None
    if win._tray is not None:
        if isinstance(win._tray, QSystemTrayIcon):   # tests stand an object() in for one
            win._tray.hide()
        win._tray = None
    QApplication.setQuitOnLastWindowClosed(True)
    if win.isHidden():
        _show_window(win)


def _refresh_tray_label(win):
    win.tray_btn.setText(QCoreApplication.translate(
        "tray", "Tray icon: on") if win.tray_btn.isChecked() else QCoreApplication.translate(
        "tray",
        "Tray icon: off"))


def on_tray_toggled(win, on: bool):
    win.settings.setValue("tray_enabled", on)
    if on:
        if win._tray_available:
            _ensure_tray(win)
    else:
        # Turning the tray off also clears start-at-boot and fully ends residency.
        autostart._remove_autostart()
        autostart._set_startboot_checked(win, False)
        _teardown_tray(win)
    _refresh_tray_label(win)


def _notify_tray_hint(win):
    """A one-off 'still running in the tray' nudge. Not `run._notify_when_away`: its
    isActiveWindow guard would suppress it, as the window is still active at close."""
    notify(APP_NAME, QCoreApplication.translate(
        "tray", "OneUp is still running in the tray — right-click the icon to quit."))


def notify(title: str, body: str, urgency: str | None = None, wait: bool = False) -> bool:
    """Raise a desktop notification through the desktop's own service, notify-send.
    Best effort: no notify-send, or one that cannot start, is silent. The window's
    notifications and the headless timer paths all send through here.

    `wait`: the headless paths exit straight after, so they wait for it, bounded.
    False where it is known not to have been shown; only `wait` can know that the
    desktop refused it."""
    if not shutil.which("notify-send"):
        return False
    argv = ["notify-send", "-a", APP_NAME, "-i", APP_ID,
            *(["-u", urgency] if urgency else []), title, body]
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if wait:
            return subprocess.run(argv, stdout=subprocess.DEVNULL,  # noqa: S603 — fixed argv, no shell.
                                  stderr=subprocess.DEVNULL, timeout=10,
                                  check=False).returncode == 0
        subprocess.Popen(argv, stdout=subprocess.DEVNULL,  # noqa: S603 — fixed argv.
                         stderr=subprocess.DEVNULL)
        return True
    return False


