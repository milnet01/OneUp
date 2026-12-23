"""A weekly run's message always reaches the user (ONEUP-0593).

The two weekly timers run OneUp with no window, and a notification is all the user
sees of them. Two things could swallow it: OneUp never starting, so nothing composes
one, and a desktop that cannot show it. So the timer's unit has a last step of its own,
which needs no OneUp to run, and a message nobody could be shown is kept in a file the
window reads the next time it is opened.

How the two halves agree: systemd gives each run a folder (`RuntimeDirectory=`), still
there when the last step runs. OneUp puts a `told` file in it once the user has been
told. The last step speaks up only for a run that failed with no such file. A run that
succeeded is passed over by its result, not by the file: a run already going when the
window rewrites its unit has the new last step but never had the folder.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QCoreApplication

from .. import APP_ID, APP_NAME
from . import banners, i18n, markers, paths

# The two timers, each by the headless flag its unit passes.
CHECK, UPDATE = "--check", "--update"
# Each one's half of the notification table.
_PATHS = {CHECK: "check", UPDATE: "run"}

# The unit's last step, in plain sh: OneUp itself may be what is broken. $1 and $2 are
# the title and body, $3 the file for a message the desktop could not show.
_LAST_STEP = ('[ "$SERVICE_RESULT" = success ] && exit 0; '
              '[ -e "$RUNTIME_DIRECTORY/told" ] && exit 0; '
              f'timeout 10 notify-send -a {APP_NAME} -i {APP_ID} -u critical "$1" "$2" '
              '&& exit 0; '
              'mkdir -p "${3%/*}" && printf "%s\\n%s\\n" "$1" "$2" > "$3"')


def _run_name(flag: str) -> str:
    return f"oneup-{flag.removeprefix('--')}"


def _untold_file(flag: str) -> Path:
    """Where a message from this timer waits for the window. One a timer, because both
    fire at the same time and the second must not replace the first."""
    return paths.STATE_DIR / f"untold-{_PATHS[flag]}"


def _lost(flag: str) -> tuple[str, str]:
    """The last step's title and body. The timers outlive a removed OneUp, so the body
    gives the command that ends them."""
    return markers.lost_notification(
        _PATHS[flag], f"systemctl --user disable --now {_run_name(flag)}.timer")


def unit_lines(flag: str, quote) -> str:
    """The `[Service]` lines that add the last step to a timer's unit. `quote` escapes
    one argument for systemd. The words are fixed when the unit is written, in the
    language of that moment; the window rewrites a unit whose text has changed."""
    title, body = _lost(flag)
    return (f"RuntimeDirectory={_run_name(flag)}\n"
            f"ExecStopPost=/bin/sh -c {quote(_LAST_STEP)} {quote(APP_NAME)} "
            f"{quote(title)} {quote(body)} {quote(_untold_file(flag))}\n")


def _run_folder(flag: str) -> Path | None:
    """The folder systemd made for this run, or None where no timer started it: a
    person running `oneup --update` in a terminal reads the outcome there."""
    folder = Path(os.environ.get("RUNTIME_DIRECTORY", ""))
    return folder if folder.name == _run_name(flag) else None


def told(flag: str) -> None:
    """The user has been told how this run ended."""
    folder = _run_folder(flag)
    if folder is not None:
        try:
            (folder / "told").touch()
        except OSError as exc:      # the last step then speaks too: twice beats never
            print(f"OneUp: could not write in {folder}: {exc}", file=sys.stderr)


def keep(flag: str, title: str, body: str) -> None:
    """Keep a message the desktop could not show, for the window to show. When it cannot
    be kept either, the run stays untold and the unit's last step has a go."""
    if _run_folder(flag) is None:
        return
    try:
        paths.write_whole(_untold_file(flag), f"{title}\n{body}\n")
    except OSError as exc:
        print(f"OneUp: could not keep the message: {exc}", file=sys.stderr)
        return
    told(flag)


def show_untold(win) -> None:
    """Show any kept message in the warning banner, once. During a run, or with a warning
    already on screen, the banner is not free: the message waits for the next time the
    window is shown."""
    if win._liveness_active or win._tray_run or not win.warn_banner.isHidden():
        return
    texts = []
    for flag in _PATHS:
        file = _untold_file(flag)
        try:
            title, _, body = file.read_text(encoding="utf-8").strip().partition("\n")
            when = datetime.fromtimestamp(file.stat().st_mtime)
            file.unlink()
        except (OSError, UnicodeDecodeError):
            continue
        texts.append(QCoreApplication.translate(
            "weekly", "OneUp couldn't show you this on {date}: {title}. {body}").format(
                date=i18n.date_time(when),
                title=title, body=body))
    if texts:
        between = QCoreApplication.translate(
            "weekly", "\n", "separator between two weekly messages in one banner")
        banners.show_warning(win, between.join(texts), role="dismiss")
