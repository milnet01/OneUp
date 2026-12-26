"""Running OneUp without being asked to.

The autostart desktop entry and the two systemd user timers — the weekly check
and the weekly unattended update. `_headless_command` builds the command a unit
runs, and takes the entry point from `paths.ENTRY_POINT` rather than from its
own `__file__`: a unit built here from `__file__` would run
`python3 …/oneup/gui/autostart.py --check`, which does nothing at all, and the
existing assertions pass either way (spec §4.4).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMessageBox

from .. import APP_ID
from . import auth, paths, settings_dialog, weekly

# The two weekly timers: basename -> (unit Description, headless flag). One table, so
# installing a timer and refreshing an installed one write the same unit (ONEUP-0158).
TIMERS = {
    "oneup-check": ("OneUp weekly update check", weekly.CHECK),
    "oneup-update": ("OneUp weekly automatic update", weekly.UPDATE),
}


def _user_units_dir() -> Path:
    return Path.home() / ".config" / "systemd" / "user"


def _unit_arg(p) -> str:
    """One argument of a unit's command. It is quoted (for spaces) and any '%',
    '$', '"', backslash or line break is escaped: systemd does C-unescaping plus env-var
    and specifier expansion inside double quotes, so an unescaped one in an
    install path would silently corrupt the unit."""
    s = str(p).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    s = s.replace("$", "$$").replace("%", "%%")
    return '"' + s + '"'


def _headless_command(flag: str) -> str:
    """A stable command that re-launches OneUp headless with `flag`
    (`--check` or `--update`)."""
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        return f"{_unit_arg(appimage)} {flag}"
    launcher = shutil.which("oneup")
    if launcher:
        return f"{_unit_arg(launcher)} {flag}"
    return f"{_unit_arg(sys.executable)} {_unit_arg(paths.ENTRY_POINT)} {flag}"


def _timer_service_text(description: str, flag: str) -> str:
    """A timer's service unit. `KillMode=process`: by default, stopping the service
    signals everything it started, so a `systemctl stop` during a weekly update killed
    the engine and its zypper mid-transaction (security.md §6.1). OneUp itself only ever
    stops the timer, which leaves a running service alone. `weekly.unit_lines` adds the
    step that speaks up when OneUp could not (ONEUP-0593)."""
    return (f"[Unit]\nDescription={description}\n\n"
            f"[Service]\nType=oneshot\nKillMode=process\n"
            # A run missed while the machine was off starts at login, often before the
            # network is up. The "-" carries on without it, or without NetworkManager.
            f"ExecStartPre=-/usr/bin/nm-online -q -t 120\n"
            f"ExecStart={_headless_command(flag)}\n"
            f"{weekly.unit_lines(flag, _unit_arg)}")


def _autostart_path() -> Path:
    return Path.home() / ".config" / "autostart" / f"{APP_ID}-tray.desktop"


# The keys a desktop's own autostart settings write to switch an entry off without
# deleting it: Hidden is the freedesktop one, the other is GNOME's.
_ENTRY_OFF = {"Hidden": "true", "X-GNOME-Autostart-enabled": "false"}


def _entry_switches(text: str) -> dict[str, str]:
    """The `_ENTRY_OFF` keys an autostart entry holds, with their values as written."""
    pairs = (line.partition("=") for line in text.splitlines())
    return {key.strip(): value.strip() for key, _, value in pairs
            if key.strip() in _ENTRY_OFF}


def _startboot_enabled() -> bool:
    """True when the entry exists and the desktop's settings have not switched it off."""
    try:
        switches = _entry_switches(_autostart_path().read_text())
    except (OSError, UnicodeDecodeError):
        return False
    return not any(value.lower() == _ENTRY_OFF[key] for key, value in switches.items())


def _autostart_exec() -> str:
    """Executable (same resolution as _headless_command) quoted for a freedesktop
    Desktop Entry Exec key, then ' --tray'. This is NOT the systemd escaping:
    per the Desktop Entry Spec, the string-value backslash-unescape runs before the
    Exec quote-unescape, so a literal '$', '"' or '`' in the file is '\\$', '\\"' or
    '\\`', a literal backslash is '\\\\', and a literal '%' (a field code) is '%%'."""
    def _arg(p) -> str:
        out = ['"']
        for ch in str(p):
            if ch == "%":
                out.append("%%")
            elif ch == "\\":
                out.append("\\\\\\\\")   # four backslashes on disk
            elif ch == "$":
                out.append("\\\\$")      # \\$ on disk (freedesktop-unambiguous)
            elif ch == '"':
                out.append('\\\\"')      # \\" on disk, as '$'
            elif ch == "`":
                out.append("\\\\`")      # \\` on disk, as '$'
            else:
                out.append(ch)
        out.append('"')
        return "".join(out)

    appimage = os.environ.get("APPIMAGE")
    if appimage:
        return f"{_arg(appimage)} --tray"
    launcher = shutil.which("oneup")
    if launcher:
        return f"{_arg(launcher)} --tray"
    return f"{_arg(sys.executable)} {_arg(paths.ENTRY_POINT)} --tray"


def _autostart_text(switches: dict[str, str] | None = None) -> str:
    """The entry's whole text, enabled unless `switches` carries over what the user
    set in the desktop's own autostart settings (ONEUP-0507)."""
    switches = {"X-GNOME-Autostart-enabled": "true", **(switches or {})}
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            "Name=OneUp (tray)\n"
            "Comment=OneUp update status in the system tray\n"
            f"Exec={_autostart_exec()}\n"
            f"Icon={APP_ID}\n"
            "Terminal=false\n"
            "NoDisplay=true\n"
            + "".join(f"{key}={value}\n" for key, value in switches.items()))


def _refresh_stale_launchers():
    """ONEUP-0158: an installed start-at-boot entry or timer service names the
    executable that was running when it was ENABLED. An AppImage upgrade deletes
    that file, and both toggles keep reading on while nothing runs. So at startup,
    rewrite any installed entry whose text differs from what this copy would write
    now. Only entries that exist: enabling one stays the user's act, and an entry
    switched off in the desktop's own settings stays off (ONEUP-0507)."""
    entry = _autostart_path()
    try:
        switches = _entry_switches(entry.read_text())
    except (OSError, UnicodeDecodeError):
        switches = {}
    wanted = [(entry, _autostart_text(switches), False)]
    units = _user_units_dir()
    wanted += [(units / f"{base}.service", _timer_service_text(*args), True)
               for base, args in TIMERS.items()]
    reload = False
    for path, text, is_unit in wanted:
        try:
            if path.is_file() and path.read_text(errors="replace") != text:
                paths.write_whole(path, text)
                reload = reload or is_unit
        except OSError as exc:
            print(f"OneUp: could not refresh {path}: {exc}", file=sys.stderr)
    if reload:
        _systemctl_user("daemon-reload")   # bounded, as every other call (ONEUP-0399)


def _install_autostart(win) -> bool:
    """Write the autostart .desktop entry; return True iff it lands on disk.
    A plain file drop — no systemctl reload (unlike the update timers)."""
    path = _autostart_path()
    try:
        paths.write_whole(path, _autostart_text())
    except OSError as exc:
        QMessageBox.warning(win, QCoreApplication.translate(
            "autostart",
            "Could not change start-at-boot"), str(exc))
        return False
    return path.exists()


def _remove_autostart():
    try:
        _autostart_path().unlink()
    except OSError:      # already gone — fine (mirrors remove_user_timer)
        pass


# Every call below runs on the window's thread, so a user manager that never answers
# would freeze the window (ONEUP-0387). systemctl answers in milliseconds when healthy.
SYSTEMCTL_SECONDS = 5.0


def _systemctl_user(*args: str) -> str | None:
    """`systemctl --user <args>`'s stdout, or None if it did not answer in time.

    An OSError still propagates: `install_user_timer` reports it to the user."""
    try:
        # Safe: a fixed program, verbs from this module and a unit name built here; no shell.
        return subprocess.run(["systemctl", "--user", *args],  # noqa: S603,S607
                              capture_output=True, text=True,
                              timeout=SYSTEMCTL_SECONDS, check=False).stdout
    except subprocess.TimeoutExpired:
        return None


def _systemctl_quiet(*args: str) -> str | None:
    """`_systemctl_user`, with a systemctl that cannot start read as no answer. For the
    reads and removals, which have no box of their own to report it in."""
    try:
        return _systemctl_user(*args)
    except OSError:
        return None


def _timer_state(timer: str) -> bool | None:
    """True if `timer` is enabled, False if not, None if systemctl did not answer."""
    out = _systemctl_quiet("is-enabled", timer)
    return None if out is None else out.strip() == "enabled"


def _timer_enabled(timer: str) -> bool:
    return _timer_state(timer) is True


def enabled_timers() -> set[str]:
    """The names in `TIMERS` whose timer is on. The window asks as it is built, so both
    go in one systemctl call rather than one each (ONEUP-0551)."""
    out = _systemctl_quiet("is-enabled", *(f"{name}.timer" for name in TIMERS))
    if out is None:
        return set()
    states = out.split()
    if len(states) != len(TIMERS):
        # Some systemctl versions print no line for a timer that does not exist, and
        # then which line is whose cannot be told: ask for each.
        return {name for name in TIMERS if _timer_enabled(f"{name}.timer")}
    return {name for name, state in zip(TIMERS, states, strict=True) if state == "enabled"}


def autoupdate_may_be_enabled() -> bool:
    """False when systemctl says the weekly update timer is off. A timed-out answer is
    not "off": the revoke path must still remove a timer it cannot see (ONEUP-0403).
    With no answer, the timer's unit file decides: OneUp writes it before enabling, so
    without it there is no timer to remove (ONEUP-0427)."""
    state = _timer_state("oneup-update.timer")
    if state is None:
        return (_user_units_dir() / "oneup-update.timer").exists()
    return state


def install_user_timer(win, basename: str, description: str,
                        exec_flag: str) -> bool | None:
    """Write + enable a weekly systemd-user timer. True iff it ends up enabled; False
    if the enable did not take; None if writing the unit failed, which this has
    already told the user about, so the caller does not say it again."""
    units = _user_units_dir()
    try:
        units.mkdir(parents=True, exist_ok=True)
        paths.write_whole(units / f"{basename}.service",
                          _timer_service_text(description, exec_flag))
        paths.write_whole(units / f"{basename}.timer",
            f"[Unit]\nDescription={description}\n\n"
            "[Timer]\nOnCalendar=weekly\nPersistent=true\n\n"
            "[Install]\nWantedBy=timers.target\n"
        )
        _systemctl_user("daemon-reload")
        # A record of the last run, kept from before the timer was turned off some other way
        # than `remove_user_timer`, would start one at once.
        _systemctl_quiet("clean", "--what=state", f"{basename}.timer")
        _systemctl_user("enable", "--now", f"{basename}.timer")
    except OSError as exc:
        QMessageBox.warning(win, QCoreApplication.translate(
            "autostart",
            "Could not change the schedule"), str(exc))
        return None
    state = _timer_state(f"{basename}.timer")
    if state is None:
        # No answer is not "off". Enabling a timer is making this link, so look for it.
        return (units / "timers.target.wants" / f"{basename}.timer").is_symlink()
    return state


def remove_user_timer(basename: str) -> bool:
    """Disable and delete a weekly timer. True iff systemctl then says it is off: a
    disable that timed out or failed must not read as done (ONEUP-0403)."""
    units = _user_units_dir()
    _systemctl_quiet("disable", "--now", f"{basename}.timer")
    # Its record of the last run too, or turning it on again weeks later runs at once.
    _systemctl_quiet("clean", "--what=state", f"{basename}.timer")
    for name in (f"{basename}.timer", f"{basename}.service"):
        try:
            (units / name).unlink()
        except OSError:
            pass
    _systemctl_quiet("daemon-reload")
    return _timer_state(f"{basename}.timer") is False


def _refresh_autocheck_label(win):
    on = win.auto_btn.isChecked()
    win.auto_btn.setText(QCoreApplication.translate("autostart", "Weekly check: on") if on
                         else QCoreApplication.translate("autostart", "Weekly check: off"))


def on_autocheck_toggled(win, on: bool):
    if on:
        enabled = install_user_timer(win, "oneup-check", *TIMERS["oneup-check"])
        if not enabled:
            settings_dialog.set_quietly(win.auto_btn, False)
        if enabled is False:      # None: the install has already said why
            QMessageBox.warning(
                win, QCoreApplication.translate(
                    "autostart", "Could not enable the weekly check"),
                QCoreApplication.translate(
                    "autostart", "The weekly check timer could not be enabled."))
    else:
        remove_user_timer("oneup-check")
    _refresh_autocheck_label(win)


def _refresh_autoupdate_label(win):
    on = win.autoupdate_btn.isChecked()
    win.autoupdate_btn.setText(
        QCoreApplication.translate("autostart", "Automatic updates: on") if on
        else QCoreApplication.translate("autostart", "Automatic updates: off"))


def set_autoupdate_checked(win, on: bool):
    """Reflect the real state on the toggle WITHOUT re-firing on_autoupdate_toggled."""
    settings_dialog.set_quietly(win.autoupdate_btn, on)
    _refresh_autoupdate_label(win)


def on_autoupdate_toggled(win, on: bool):
    # Up-front engine guard, as on_auth_toggled has: with no engine nothing can grant
    # passwordless or answer a probe, so the switch goes back before any consent box
    # is shown or the latch is set.
    if not paths.engine_available():
        set_autoupdate_checked(win, False)
        return
    if on:
        # The reflected passwordless switch is only used to pick the entry branch;
        # the install itself always waits for a FRESH auth settle (never trusts the
        # possibly-stale switch). Disable the toggle for the async op (closes the
        # mirror race where the user un-clicks mid-probe); re-enabled in the settle.
        if win.auth_btn.isChecked() or win._service_route:
            # Looks on — verify with a fresh probe; the settle installs iff truly on.
            # On the service route there is nothing OneUp can grant, so the probe is
            # the whole answer and the settle says why when it is no (ONEUP-0249 §4.10).
            win._pending_autoupdate = True
            win.autoupdate_btn.setEnabled(False)
            auth._query_auth_status(win)
        else:
            # Offer to enable BOTH at once, with the shared consent caveat. The latch
            # is set only once the user agrees: a probe that started earlier can land
            # while the box is open, and its "off" would settle it (ONEUP-0427).
            if auth._confirm_passwordless(win, lead=QCoreApplication.translate(
                    "autostart", "Automatic updates need OneUp to run without a password.\n\n")):
                win._pending_autoupdate = True
                win.autoupdate_btn.setEnabled(False)
                auth._run_auth(win, "--grant-auth", QCoreApplication.translate(
                    "auth", "Setting up… (approve the password popup)"))
                # _run_auth -> _on_auth_finished -> _query_auth_status -> settle installs.
            else:
                set_autoupdate_checked(win, False)
    else:
        # User turns auto-update off: remove the timer, clear any stray latch. A timer
        # that is still on keeps the switch on, so it never reads off while active.
        win._pending_autoupdate = False
        if not remove_user_timer("oneup-update"):
            set_autoupdate_checked(win, True)
            QMessageBox.warning(
                win,
                QCoreApplication.translate("autostart", "Could not turn off automatic updates"),
                QCoreApplication.translate(
                    "autostart",
                    "The weekly update timer may still be on. Try again, or run:\n"
                    "systemctl --user disable --now oneup-update.timer"))
        _refresh_autoupdate_label(win)


def _refresh_startboot_label(win):
    win.startboot_btn.setText(
        QCoreApplication.translate("autostart", "Start at login: on")
        if win.startboot_btn.isChecked()
        else QCoreApplication.translate("autostart", "Start at login: off"))


def _set_startboot_checked(win, on: bool):
    settings_dialog.set_quietly(win.startboot_btn, on)
    _refresh_startboot_label(win)


def on_startboot_toggled(win, on: bool):
    if on:
        # Start-at-boot needs the tray on; enabling it turns the tray on first.
        if not win.tray_btn.isChecked():
            win.tray_btn.setChecked(True)   # fires on_tray_toggled(True) -> _ensure_tray
        if not _install_autostart(win):
            _set_startboot_checked(win, False)   # write failed; tray stays on (valid)
    else:
        _remove_autostart()             # does NOT turn the tray off
    _refresh_startboot_label(win)
