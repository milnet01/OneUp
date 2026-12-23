"""Putting a window where the user expects to find it.

On Wayland an application may not place its own windows — the compositor owns
placement, so Qt's `move()` is accepted and silently ignored. Asking KWin is the
only way to position anything, which is why both window recentring and dialog
placement come through `run_kwin_script`.

This module spells it *centre*. `center_on_parent` and `kwin_recenter` keep the other
spelling because other modules and the suite call them by it, and Qt's own names have it.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import time
import uuid

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QMessageBox, QScrollArea, QStyle


def screen_room(widget) -> QSize:
    """What `widget`'s window may take up of its screen, leaving room for its frame.
    Before the window is on screen its frame is not known. On Wayland it may never be,
    and the screen's "available" size still counts the desktop's panel (seen in the VM:
    800 reported, about 726 given), so title bar and panel are estimated from the text
    size. Too little here brings a sideways scroll bar; too much only a little scrolling
    the user can resize away."""
    win = widget.window()
    screen = win.screen() or QApplication.primaryScreen()
    frame = win.frameGeometry().size() - win.size()
    if frame.height() <= 0:
        frame.setHeight(4 * win.fontMetrics().height())
    return screen.availableGeometry().size() - frame


class ScreenFit(QScrollArea):
    """Holds all of a window, and scrolls it only where its screen cannot show it
    (ONEUP-0358). On a screen with room, the window's minimum is its content's and this
    draws nothing of its own. A window's height is never squeezed out of its package
    list: the content keeps its full size and the window scrolls over it."""

    def __init__(self, content) -> None:
        super().__init__()
        self.setObjectName("ScreenFit")
        self.setFrameShape(QFrame.Shape.NoFrame)
        # Not a stop on the Tab order, nor anything a screen reader need name. The
        # controls inside it stay reachable: Qt scrolls to whichever takes focus.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWidgetResizable(True)
        self.setWidget(content)
        # setWidget turns the fill on, which paints the corners a rounded frame leaves.
        content.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)

    def _fit(self, want: QSize) -> QSize:
        room = screen_room(self)
        fit = want.boundedTo(room)
        # The bar one direction needs takes room from the other, which must not then
        # need a bar of its own.
        bar = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        if want.height() > fit.height():
            fit.setWidth(min(want.width() + bar, room.width()))
        if want.width() > fit.width():
            fit.setHeight(min(want.height() + bar, room.height()))
        return fit

    def minimumSizeHint(self) -> QSize:
        return self._fit(self.widget().minimumSizeHint())

    def sizeHint(self) -> QSize:
        return self._fit(self.widget().sizeHint())


def _platform_name() -> str:
    return QApplication.platformName()


def _on_wayland() -> bool:
    # Qt's platform plugin, not XDG_SESSION_TYPE (ONEUP-0181): a Wayland session started
    # without that variable would otherwise take the X11 branch, where move() is accepted
    # and ignored.
    return _platform_name().startswith("wayland")


# `Scripting.start` only queues a script: KWin reads the file and runs it later. Unloaded
# and deleted straight after, 7 runs in 300 never ran (a private KWin 6.8.3, 2026-11-20),
# so a script stays loaded, its file in place, this long — or until its answer is read.
KWIN_SCRIPT_KEEP_MS = 3000

_KWIN = ["dbus-send", "--session", "--dest=org.kde.KWin", "--print-reply", "/Scripting"]
_pending: dict[str, str] = {}       # name -> file, of scripts started and not yet dropped
_quit_hooked = None                 # the application whose aboutToQuit drops them


def _call_timeout(deadline: float | None) -> float:
    """Seconds one call to KWin or the journal may take: 3, or what is left of
    `deadline` (a `time.monotonic()` figure). Never under 0.1, so the script a late
    answer leaves behind is still unloaded."""
    return 3 if deadline is None else max(0.1, deadline - time.monotonic())


def _start_kwin_script(js: str, deadline: float | None = None) -> tuple[str, str] | None:
    """Load and start a one-shot KWin script (Plasma 6): its (name, file), for
    `_drop_kwin_script`, or None when KWin did not take it.

    KWin answers a load it refuses with `int32 -1`, and `dbus-send` still exits 0, so
    the reply is read. Each script has its own name: under a fixed one, a single
    unload that failed would make KWin refuse every later load."""
    if not shutil.which("dbus-send"):
        return None
    name = f"oneup_place_{uuid.uuid4().hex}"
    path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".js",
                                         prefix="oneup_place_", delete=False) as f:
            path = f.name          # capture before write so a write error still cleans up
            f.write(js)
        loaded = subprocess.run([*_KWIN, "org.kde.kwin.Scripting.loadScript",  # noqa: S603 — fixed argv.
                                 f"string:{path}", f"string:{name}"],
                                capture_output=True, text=True,
                                timeout=_call_timeout(deadline))
        taken = re.search(r"int32 (-?\d+)", loaded.stdout or "")
        if loaded.returncode == 0 and taken and int(taken.group(1)) >= 0:
            # `start` answers nothing, so its exit status is all that says KWin refused.
            begun = subprocess.run([*_KWIN, "org.kde.kwin.Scripting.start"],  # noqa: S603 — fixed argv.
                                   capture_output=True, timeout=_call_timeout(deadline))
            if begun.returncode == 0:
                return name, path
    except (OSError, subprocess.SubprocessError):
        pass        # the file could not be written or KWin did not answer: not taken
    _drop_kwin_script(name, path, deadline)
    return None


def _drop_kwin_script(name: str, path: str | None, deadline: float | None = None) -> None:
    """Unload a script and delete its file. Safe on one KWin never loaded."""
    _pending.pop(name, None)
    try:
        subprocess.run([*_KWIN, "org.kde.kwin.Scripting.unloadScript",  # noqa: S603 — fixed argv, our own name.
                        f"string:{name}"],
                       capture_output=True, timeout=_call_timeout(deadline))
    except (OSError, subprocess.SubprocessError):
        pass        # KWin has gone or is stuck; a script left loaded has run and is idle
    if path:
        try:
            os.unlink(path)
        except OSError:
            pass    # already gone, or a small temporary file is left behind


def _drop_pending() -> None:
    for name, path in list(_pending.items()):
        _drop_kwin_script(name, path)


def run_kwin_script(js: str) -> bool:
    """Run a one-shot KWin script that sends no answer back (Plasma 6).

    On Wayland an application may not place its own windows — the compositor owns
    placement, so Qt's move() is accepted and silently ignored. Asking KWin is the only
    way to position anything, which is why both window recentring and dialog placement
    come through here.

    True means KWin took the script, never that it did anything. The script is dropped
    KWIN_SCRIPT_KEEP_MS later, or as the application quits, whichever comes first."""
    started = _start_kwin_script(js)
    if started is None:
        return False
    name, path = started
    app = QApplication.instance()
    if app is None:                 # no event loop to wait on
        _drop_kwin_script(name, path)
        return True
    global _quit_hooked
    if _quit_hooked is not app:
        app.aboutToQuit.connect(_drop_pending)
        _quit_hooked = app
    _pending[name] = path
    QTimer.singleShot(KWIN_SCRIPT_KEEP_MS, app, lambda: _drop_kwin_script(name, path))
    return True


def kept_on_screen(frame: QRect, area: QRect) -> QRect:
    """`frame` moved the least that puts it inside `area`, a screen's usable part. One
    larger than the area starts at its top-left corner, so the title bar can be reached."""
    x = max(area.left(), min(frame.left(), area.right() + 1 - frame.width()))
    y = max(area.top(), min(frame.top(), area.bottom() + 1 - frame.height()))
    return QRect(QPoint(x, y), frame.size())


def center_on_parent(widget) -> None:
    """Put a dialog in the middle of the window that opened it.

    On X11 the direct move works. On Wayland it does nothing whatsoever, which is why
    OneUp's dialogs kept opening away from the window (ONEUP-0049) — there we ask KWin to
    centre this one over its parent, and no other: centring every transient window of
    ours also pulled back a dialog the user had moved (ONEUP-0254). Matching on
    `transientFor` rather than on a window title means every dialog is covered, including
    the message boxes that have no title of their own; `_centre_script` says how the
    widget is picked out."""
    if not _on_wayland():
        # The window, as the Wayland branch takes it: a child widget's own rectangle is
        # in its parent's coordinates, not the screen's.
        parent = widget.parentWidget()
        parent = parent.window() if parent is not None else None
        if parent is not None:
            fg = widget.frameGeometry()
            fg.moveCenter(parent.frameGeometry().center())
            # Clamp to the screen, as the Wayland branch below does: a dialog taller
            # than its parent would otherwise hang off it (ONEUP-0181).
            screen = parent.screen() or QApplication.primaryScreen()
            if screen is not None:
                fg = kept_on_screen(fg, screen.availableGeometry())
            widget.move(fg.topLeft())
        return
    def centre():
        if widget.isVisible():              # hidden meanwhile: KWin no longer lists it
            run_kwin_script(_centre_script(widget))
    _when_exposed(widget, centre)


def _centre_script(widget) -> str:
    """The KWin script that centres `widget`, and no other window, over its parent.

    KWin cannot be told which of our windows is which, so the script picks the newest
    transient of ours whose client area is the widget's size and whose parent's is the
    parent's. KWin appends each new window to the list, so the newest is last. A dialog
    the user moved is older or another size, so it stays put; if KWin does not know the
    widget yet, a same-size older one could still match, which the parent check narrows
    (ONEUP-0254)."""
    parent = widget.parentWidget()
    parent = parent.window() if parent is not None else None
    parent_check = "" if parent is None else f"""
    var pc = c.transientFor.clientGeometry;
    if (Math.abs(pc.width - {parent.width()}) > 1
            || Math.abs(pc.height - {parent.height()}) > 1) continue;"""
    return f"""\
var wins = workspace.windowList();
for (var i = wins.length - 1; i >= 0; i--) {{
    var c = wins[i];
    if (c.pid !== {os.getpid()} || !c.transientFor) continue;
    var cg = c.clientGeometry;
    if (Math.abs(cg.width - {widget.width()}) > 1
            || Math.abs(cg.height - {widget.height()}) > 1) continue;{parent_check}
    var g = c.frameGeometry, pg = c.transientFor.frameGeometry;
    var area = workspace.clientArea(KWin.PlacementArea, c);
    var x = pg.x + Math.round((pg.width - g.width) / 2);
    var y = pg.y + Math.round((pg.height - g.height) / 2);
    // Clamp to the screen: a dialog taller than its parent would otherwise hang off it.
    x = Math.max(area.x, Math.min(x, area.x + area.width - g.width));
    y = Math.max(area.y, Math.min(y, area.y + area.height - g.height));
    c.frameGeometry = {{ x: x, y: y, width: g.width, height: g.height }};
    break;
}}
"""


# KWin can only move a window it already knows about, and its own placement of a new
# window undoes a move made too soon. One tick after the first Expose the saved position
# came back 0 times in 10; 100 ms after the window showed, 12 in 12, and 300 ms, 20 in 20
# (a private KWin 6.8.3, 2026-11-20). So placement waits this long after the first
# Expose, and the fallback is for a window no Expose arrives for.
PLACEMENT_SETTLE_MS = 300
PLACEMENT_FALLBACK_MS = 1000


class _ExposeOnce(QObject):
    """Runs `action` once: PLACEMENT_SETTLE_MS after the window's first Expose, or at
    the fallback when no Expose has come by then."""

    def __init__(self, handle, action):
        super().__init__(handle)
        self._action = action
        self._exposed = False
        handle.installEventFilter(self)
        QTimer.singleShot(PLACEMENT_FALLBACK_MS, self, self._fall_back)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Expose and obj.isExposed() and not self._exposed:
            self._exposed = True
            QTimer.singleShot(PLACEMENT_SETTLE_MS, self, self._fire)
        return False

    def _fall_back(self):
        if not self._exposed:               # an Expose that came has its own timer
            self._fire()

    def _fire(self):
        if self._action is None:            # the Expose path or the fallback got here first
            return
        action, self._action = self._action, None
        self.parent().removeEventFilter(self)
        self.deleteLater()
        action()


def _when_exposed(widget, action) -> None:
    handle = widget.windowHandle()
    # The widget as context drops the call if the widget is deleted first.
    if handle is None:                      # not shown yet: no Expose to wait for
        QTimer.singleShot(PLACEMENT_FALLBACK_MS, widget, action)
    elif handle.isExposed():
        QTimer.singleShot(PLACEMENT_SETTLE_MS, widget, action)
    else:
        _ExposeOnce(handle, action)


class _MessageBoxCentrer(QObject):
    """Centres every message box that has a parent, as it is shown (ONEUP-0247).

    QMessageBox.information(win, ...) and its siblings build, show and run their own
    box, so no call site gets a chance to centre it — and on Wayland it then opened in
    the screen's corner. Watching the whole application catches every one of them."""

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Show and isinstance(obj, QMessageBox)
                and obj.parent() is not None):
            # A tick later, as _center_child does: the box sizes to its content on show.
            # Passing obj as the context drops the call if the box is gone by then.
            QTimer.singleShot(0, obj, lambda: center_on_parent(obj))
        return False


def install_message_box_centring(app) -> None:
    app._message_box_centrer = _MessageBoxCentrer(app)
    app.installEventFilter(app._message_box_centrer)



def _main_window_script(body: str, before: str = "") -> str:
    """A KWin script that runs `body` on OneUp's main window and stops there, with
    `before` ahead of the loop. The window is found by PID, transients skipped: that
    finds the main window and never a dialog that happens to come first (centring a
    dialog is `center_on_parent`'s job). `body` sees `c`, the window. Every script
    that works on the main window is built here, so how it is recognised is one rule."""
    inner = textwrap.indent(body.strip("\n"), "    ")
    return f"""\
{before}var wins = workspace.windowList();
for (var i = 0; i < wins.length; i++) {{
    var c = wins[i];
    if (c.pid !== {os.getpid()} || c.transientFor) continue;
{inner}
    break;
}}
"""


def kwin_recenter() -> bool:
    # False where KWin did not take the script: on another desktop there is no KWin.
    # Centred via KWin scripting (Plasma 6), with KWin.PlacementArea for the usable
    # screen rectangle — the approach proven to work on this machine's KDE Wayland
    # session. Clamped to that rectangle, so a window larger than it starts at its
    # corner rather than at a negative offset.
    return run_kwin_script(_main_window_script("""\
var area = workspace.clientArea(KWin.PlacementArea, c);
var g = c.frameGeometry;
var x = area.x + Math.round((area.width - g.width) / 2);
var y = area.y + Math.round((area.height - g.height) / 2);
x = Math.max(area.x, Math.min(x, area.x + area.width - g.width));
y = Math.max(area.y, Math.min(y, area.y + area.height - g.height));
c.frameGeometry = { x: x, y: y, width: g.width, height: g.height };
"""))


# How long the whole question may take: starting the script, waiting for KWin's answer to
# reach the journal, and unloading it. Measured on Plasma 6.7.5: about 10 ms, 600 ms on
# the first query of a session. Bounded because it runs as the window hides, on the GUI
# thread; a thread would have to hold the window open instead, since KWin knows only a
# window that is on screen.
FRAME_ANSWER_TIMEOUT = 1.5


def _frame_from_journal(text: str, marker: str) -> tuple[int, int] | None:
    """The x, y KWin printed after `marker`, or None if no line carries two numbers.
    Rounded: KWin's geometry is fractional under display scaling."""
    for line in text.splitlines():
        if marker in line:
            try:
                x, y = line.split(marker, 1)[1].split()[:2]
                return round(float(x)), round(float(y))
            except (ValueError, OverflowError):
                return None
    return None


def main_frame_position() -> tuple[int, int] | None:
    """Where KWin has the main window's frame, as x, y — or None if it cannot say.

    Wayland gives a client no global coordinates, so Qt reports 0,0 wherever the window
    is (ONEUP-0246). KWin knows, and a script's print() is the one channel back from it:
    the line lands in the user journal, tagged with a marker no other line carries. Only
    meaningful while the window is mapped — a hidden window is unknown to KWin."""
    if not shutil.which("journalctl"):
        return None
    # One deadline over every call: each had its own, so a stuck KWin held the closing
    # window for about 10 s (ONEUP-0501).
    deadline = time.monotonic() + FRAME_ANSWER_TIMEOUT
    marker = f"oneup_frame_{uuid.uuid4().hex}"
    since = f"@{int(time.time()) - 2}"
    started = _start_kwin_script(_main_window_script(
        f'print("{marker}", Math.round(c.frameGeometry.x), Math.round(c.frameGeometry.y));'),
        deadline)
    if started is None:
        return None
    # The script stays loaded until its answer is read: see KWIN_SCRIPT_KEEP_MS.
    try:
        while True:
            try:
                out = subprocess.run(["journalctl", "--user", "-b", "--since", since,  # noqa: S603, S607
                                      "-o", "cat"],
                                     capture_output=True, text=True, errors="replace",
                                     timeout=_call_timeout(deadline)).stdout
            except (OSError, subprocess.SubprocessError):
                return None
            pos = _frame_from_journal(out, marker)
            if pos is not None or time.monotonic() >= deadline:
                return pos
            time.sleep(0.05)
    finally:
        _drop_kwin_script(*started, deadline)


def kwin_restore_position(x: int, y: int) -> None:
    """Ask KWin to put the main window's frame at x, y, keeping its current size.

    Clamped to the usable area of the screen holding that point, or of the window's own
    screen when that monitor is gone. The size is written too: KWin takes the whole
    rectangle as given. `KWin.PlacementArea`, not `workspace.PlacementArea`, which is
    undefined on Plasma 6 (measured 2026-10-10)."""
    run_kwin_script(_main_window_script("""\
var g = c.frameGeometry, area = null;
for (var j = 0; j < workspace.screens.length; j++) {
    var s = workspace.screens[j].geometry;
    if (x >= s.x && x < s.x + s.width && y >= s.y && y < s.y + s.height)
        area = workspace.clientArea(KWin.PlacementArea, workspace.screens[j],
                                    workspace.currentDesktop);
}
if (area === null) area = workspace.clientArea(KWin.PlacementArea, c);
x = Math.max(area.x, Math.min(x, area.x + area.width - g.width));
y = Math.max(area.y, Math.min(y, area.y + area.height - g.height));
c.frameGeometry = { x: x, y: y, width: g.width, height: g.height };
""", before=f"var x = {int(x)};\nvar y = {int(y)};\n"))
