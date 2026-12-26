"""One update run, from Run to the summary.

The engine's QProcess and its argv, the marker application that drives the
window, the activity clock that keeps a slow mirror distinguishable from a hang
(ONEUP-0048), and the end-of-run summary.

Two rules this module exists to keep. A step must never claim a success or
advise a reboot it did not earn — `docs/standards/testing.md` §5 owns the four
invariants. And the engine is never signalled to stop: `request_stop` creates
the file the engine watches, because signalling mid-transaction would leave rpm
half-applied or orphan a zypper that carries on regardless (ONEUP-0047).
"""
from __future__ import annotations

import contextlib
import itertools
import time
from functools import partial

import shiboken6
from PySide6.QtCore import QCoreApplication, QProcess, QTimer
from PySide6.QtWidgets import QMessageBox

from .. import APP_NAME
from . import (
    app_update,
    banners,
    i18n,
    markers,
    packages,
    paths,
    repos,
    size_link,
    step_progress,
    steps,
    tray,
)
from .diagnostics import cache_bytes

# How long the engine may produce NOTHING before the liveness line calls it stalled
# (ONEUP-0048). Generously past a normal gap — a big repository's cache rebuild is quiet
# for a while — so the wording is trustworthy when it does appear.
STALL_SECONDS = 45

# How often we look for a held engine's `hold.state` while its dry run is still going
# (ONEUP-0044 §4.5, the middle row of the Update table). That wait is seconds to a
# minute — the whole dry run — and it is the state a user who presses Show download size
# and then immediately presses Update is in.
HOLD_WAIT_POLL_MS = 200


def stop_tooltip(installing: bool) -> str:
    """Stop's tooltip. Which one is true depends on what the run is doing (ONEUP-0095)."""
    if installing:
        return QCoreApplication.translate(
            "run",
            "Packages are being changed, and that cannot be stopped safely "
            "part-way. Stop comes back as soon as this step finishes.")
    return QCoreApplication.translate(
        "run",
        "Stop after the current step. Anything already installed stays "
        "installed — an install is never cut off half-way, because that "
        "can break programs.")


def sync_stop(win):
    """Stop is clickable only while a click can take effect soon (ONEUP-0095). While
    packages install or are removed, and through their scripts after (ONEUP-0363,
    ONEUP-0366), rpm is mid-transaction, which is never interrupted (security.md
    §6.1), so a click there would sit on "Stopping…" until the step ends — grey it
    out and say why instead. Re-run whenever progress_phase changes."""
    if win._stop_asked:
        return
    if hold_waiting(win):
        win.stop_btn.setEnabled(True)
        win.stop_btn.setText(QCoreApplication.translate("run", "Cancel"))
        tip = QCoreApplication.translate(
            "run",
            "Stop waiting, and do not start the update. Nothing has been installed.")
        win.stop_btn.setToolTip(tip)
        win.stop_btn.setAccessibleDescription(tip)
        return
    installing = win.progress_phase in ("install", "remove", "finish")
    win.stop_btn.setEnabled(not installing)
    tip = stop_tooltip(installing)
    win.stop_btn.setToolTip(tip)
    win.stop_btn.setAccessibleDescription(tip)


def hold_waiting(win) -> bool:
    """True while Update waits for the size preview to hold (§4.5's middle row)."""
    timer = getattr(win, "_hold_wait", None)
    # Not once a run is under way. The tick stops the timer before adopting (ONEUP-0418);
    # this keeps a live timer from ever reading as a wait during a run.
    return timer is not None and timer.isActive() and not win._run_active


def cancel_hold_wait(win):
    """Stop waiting for the preview to hold, and start nothing. The preview itself is
    left to finish: it installs nothing, and the engine is never signalled (security.md
    §6). Without this the wait had no way out but quitting (ONEUP-0403)."""
    win._hold_wait.stop()
    win.set_controls_enabled(True)
    win.status.setText(QCoreApplication.translate(
        "run", "Update cancelled. Nothing was installed."))
    win._announce(QCoreApplication.translate("run", "Update cancelled."))


def request_stop(win):
    """Ask the engine to stop at its next safe point by creating the file it watches.
    Not a signal: signalling mid-transaction would either leave rpm half-applied or
    orphan a zypper that carries on anyway (ONEUP-0047). While Update is only waiting
    for the size preview, there is no run yet, and Stop is that wait's Cancel."""
    if hold_waiting(win):
        cancel_hold_wait(win)
        return
    try:
        paths.RUN_STATE.parent.mkdir(parents=True, exist_ok=True)
        paths.STOP_REQUEST.touch()
    except OSError as exc:
        QMessageBox.warning(win, QCoreApplication.translate(
            "run", "Stop"), QCoreApplication.translate(
            "run",
            "Could not ask the update to stop:\n{exc}").format(exc=exc))
        return
    win._stop_asked = True
    win.stop_btn.setEnabled(False)
    win.stop_btn.setText(QCoreApplication.translate("run", "Stopping…"))
    win.status.setText(QCoreApplication.translate(
        "run",
        "Stopping after the current step — nothing new will start…"))
    win._announce(QCoreApplication.translate("run", "Stopping after the current step."))


class EngineProcess(QProcess):
    """The engine's process. A QProcess destroyed while its child runs kills the
    child, and quitting destroys the window and every process it owns, so quitting
    mid-run killed the engine the quit warning promises keeps going (ONEUP-0390).
    `detach` marks it not running, so its destruction leaves the child alone."""

    def detach(self):
        if self.state() != QProcess.ProcessState.NotRunning:
            self.setProcessState(QProcess.ProcessState.NotRunning)


def release_engine(win):
    """At quit: let the engine run on without the window (security.md §6.3).

    The run, a held preview it adopted included, a Passwordless change, which killed
    half-way left part of its rule (ONEUP-0614), and a size preview still going. That
    preview is no run, but killing it skips its cleanup; left alone it sees the
    window's pid gone and exits (ONEUP-0044 §6 row 1)."""
    for name in ("proc", "_size_proc", "_authchg_proc"):
        proc = getattr(win, name, None)
        if isinstance(proc, EngineProcess) and shiboken6.isValid(proc):
            proc.detach()
    _retire_hold_log(win)


def _retire_hold_log(win):
    """Name a size preview's log as one. It has a run's name in case Update adopts the
    preview; one that ended never became a run, and must not pass for it (ONEUP-0602)."""
    held, win._hold_log = getattr(win, "_hold_log", None), None
    if held is not None:
        with contextlib.suppress(OSError):
            held.rename(held.with_suffix(".size.log"))


def start_check(win):
    _launch(win, win.selected_steps(), check=True)


def start_run(win):
    """Update. The window is in exactly one of three states, and this is the table from
    ONEUP-0044 §4.5.

    No preview running, or nothing selected -> `_launch`, a fresh engine.

    Preview running, `hold.state` present and its line 1 is our own `_size_proc` pid ->
    adopt that process as the run's, so the credential it already cached is the one the
    run uses, and the user is asked for a password once, not twice.

    Preview running, no `hold.state` yet -> WAIT. It must not write `go.request` here:
    the engine takes a go-ahead that was there before its hold for a leftover, so an
    early request would be ignored, leaving the user with a dead button.
    """
    if not (_size_running(win) and win.selected_steps()):
        _launch(win, win.selected_steps(), check=False)
    elif not _start_from_hold(win):
        _wait_for_hold(win)


def _size_running(win) -> bool:
    """True while a size preview's engine is alive: working the size out, or holding."""
    proc = getattr(win, "_size_proc", None)
    return proc is not None and proc.state() != QProcess.NotRunning


class _GoAheadNotWritten(Exception):
    """`go.request` could not be written, and the user has been told."""


def _start_from_hold(win) -> bool:
    """Start the run from the size preview, if it holds: False while it does not yet.

    Where the go-ahead cannot be written the preview cannot be adopted, so a fresh
    engine starts beside it instead, as for a preview that never held (INV-7). It is
    not tried again: every retry would fail the same way and raise another modal box
    (ONEUP-0156)."""
    try:
        return _adopt_held_engine(win)
    except _GoAheadNotWritten:
        win.set_controls_enabled(True)
        _launch(win, win.selected_steps(), check=False, beside_hold=True)
        return True


def _adopt_held_engine(win) -> bool:
    """Turn a held preview into the run. False means there is no hold of ours to adopt,
    which is never an error; a go-ahead that cannot be written raises
    `_GoAheadNotWritten`."""
    if not _holding(win):
        return False
    proc = win._size_proc
    steps = win.selected_steps()
    # The steps travel WITH the go-ahead rather than being fixed at preview time: the
    # preview is started for `system` alone, but the run uses whatever is selected when
    # Update is pressed, which may have changed in between (§4.6).
    try:
        _write_go_request(",".join(steps) + "\n")
    except OSError as exc:
        QMessageBox.warning(win, QCoreApplication.translate(
            "run", "Update"), QCoreApplication.translate(
            "run",
            "Could not start the update:\n{exc}").format(exc=exc))
        raise _GoAheadNotWritten from exc
    # Anything the preview read but has not yet split into a whole line. Dropping it
    # would lose the head of whatever marker follows.
    carried = getattr(win, "_size_buf", "")
    _reset_for_run(win, steps, check=False)
    win._buf = carried
    # And the part of a character the preview's last read ended inside (ONEUP-0343).
    win._dec = getattr(win, "_size_dec", win._dec)
    # `_log_path` is assigned from what `request_size` already passed as `--log=`, NOT
    # recomputed from a fresh stamp — see `_reset_for_run`'s docstring.
    win._log_path, win._hold_log = win._hold_log, None     # the run's log now, no preview's
    win.bar.setRange(0, step_progress.FULL)
    win.bar.setValue(0)
    win.bar.setFormat(QCoreApplication.translate("run", "Starting…"))
    win.status.setText(QCoreApplication.translate("run", "Starting the update…"))
    win.set_controls_enabled(False)
    proc.readyReadStandardOutput.disconnect()
    proc.finished.disconnect()
    proc.readyReadStandardOutput.connect(partial(on_output, win))
    proc.finished.connect(partial(on_finished, win))
    proc.errorOccurred.connect(partial(on_error, win))
    win.proc = proc
    win._size_proc = None
    return True


def _holding(win) -> bool:
    """True when the preview has worked out the size and is now HOLDING for Update.

    The process stays alive through the hold, so its being alive says nothing about
    whether the size is known; `hold.state` says that. Line 1 must be OUR engine's pid.
    That one test refuses both of §6's impostors: a `hold.state` a SIGKILLed engine left
    behind, and a second window's hold — which has no `_size_proc` of ours to match, so
    it launches its own engine rather than adopting a hold it did not start.
    """
    if not _size_running(win):
        return False
    try:
        first = paths.HOLD_STATE.read_text().splitlines()[0].strip()
    except (OSError, IndexError, ValueError):
        return False       # no hold yet, or a file that is not one: no line 1, or not text
    return first.isdecimal() and int(first) == win._size_proc.processId()


def _write_go_request(text: str) -> None:
    """Write `go.request` whole. The engine reads its first line the moment a new file is
    there, so a truncate-then-write could be read empty — and an
    empty go-ahead is refused. A rename is atomic: the engine sees all of it or none."""
    paths.write_whole(paths.GO_REQUEST, text)


def _wait_for_hold(win):
    """The middle row of §4.5's table: a preview is running but has not reached its hold
    yet, so wait for it rather than starting a second engine (which is the defect) or
    writing a go-ahead the engine would discard as stale."""
    if getattr(win, "_hold_wait", None) is None:
        win._hold_wait = QTimer(win)
        win._hold_wait.setInterval(HOLD_WAIT_POLL_MS)
        win._hold_wait.timeout.connect(partial(_hold_wait_tick, win))
    win._hold_wait_since = time.monotonic()
    _show_hold_wait(win)
    win._announce(QCoreApplication.translate(
        "run",
        "Working out the download size first. The update will start as "
        "soon as that finishes."))
    # Started first: set_controls_enabled offers Cancel only while the wait is live.
    win._hold_wait.start()
    win.set_controls_enabled(False)


def _show_hold_wait(win):
    """Say what the window is waiting for, and for how long so far (ONEUP-0238). A
    wait with no sign of life reads as a hang, and the user closes the window. The
    clock counts up because the dry run's length cannot be known in advance. Spoken
    once by `_wait_for_hold`; the ticking figure updates silently."""
    waited = markers.format_duration(int(time.monotonic() - win._hold_wait_since))
    win.status.setText(QCoreApplication.translate(
        "run",
        "Working out the download size first — the update starts as soon "
        "as that finishes. {waited} so far.").format(waited=waited))


def _hold_wait_tick(win):
    if not _size_running(win):
        # The preview failed or was cancelled before it ever held. Fall back to starting
        # a fresh engine, which asks for the password again — a second prompt, never an
        # error (INV-7).
        win._hold_wait.stop()
        win.set_controls_enabled(True)
        _launch(win, win.selected_steps(), check=False)
        return
    # Stopped BEFORE adopting: a failed write opens a modal box, whose event loop would
    # otherwise run this tick again inside it — another box, and a second launch when
    # both frames fall back (ONEUP-0418).
    win._hold_wait.stop()
    if not _start_from_hold(win):
        win._hold_wait.start()
        _show_hold_wait(win)


def retry_failed(win):
    if win._failed_steps:
        _launch(win, list(win._failed_steps), check=False)


def request_size(win, key: str, unasked: bool = False):
    """Fetch the exact download size for a step on demand (system only). Runs
    the engine's --size mode, which authenticates and does a `zypper dup
    --dry-run`, so it stays out of the password-free --check path.

    `unasked` is the service route's fetch after a check (ONEUP-0300). Nobody
    clicked, so it may not raise a box: the engine asks polkit non-interactively,
    a policy that wants a password fails it, and the link comes back. Its lines
    stay out of the log, where they would read as a fault in a run nobody started."""
    if key != "system" or not paths.engine_available():
        return
    link = win.size_link
    if _size_running(win) or win._liveness_active:
        return  # a fetch, a run or a check is already in flight
    if not paths.log_dir_ready(win):
        return
    link.size_pending()
    win._size_quoted = False
    win._size_unasked = unasked
    if not unasked:
        # The button's "up to a minute" label is invisible to a screen reader, so
        # say it out loud too — otherwise a blind user gets silence for the wait.
        win._announce(QCoreApplication.translate(
            "run",
            "Working out the download size — this can take up to a minute."),
                       link.size_btn)
    win._size_buf = ""
    win._size_dec = markers.utf8_decoder()
    # Named as a RUN log, not `<stamp>.size.log`, because --hold means this preview may
    # become the run. The engine writes its --log= value verbatim into `run.state` for
    # run-following, so a run that logged to a `.size.log` would be followed at a path
    # `_log_path` does not name and "Open log file" would show the wrong file. Naming it
    # correctly up front costs nothing and needs no extra payload in `go.request`
    # (ONEUP-0044 §4.5). Held here rather than in `_log_path`, which must keep pointing
    # at the last real run until this preview actually becomes one.
    size_log = paths.new_log()
    win._hold_log = size_log
    p = EngineProcess(win)     # it may become the run (`_adopt_held_engine`)
    p.setProcessChannelMode(QProcess.MergedChannels)
    p.readyReadStandardOutput.connect(partial(_on_size_output, win))
    p.finished.connect(partial(_on_size_finished, win))
    # No `finished` follows a failed start, so without this the link said "working
    # out…" for the rest of the session (ONEUP-0398). It ends as a failed size.
    p.errorOccurred.connect(lambda err: err == QProcess.ProcessError.FailedToStart
                            and _on_size_finished(win, -1, None))
    win._size_proc = p
    # --hold keeps this process alive after it has quoted the size, so the run that
    # follows reuses the credential it has already cached. Two engines are two sudo
    # timestamp records and therefore two password dialogs, because with no terminal sudo
    # keys its cache to the PARENT process id (ONEUP-0044).
    argv = paths.engine_argv(f"--size={key}", "--hold", f"--log={size_log}",
                             env={"ONEUP_NONINTERACTIVE": "1"} if unasked else None)
    p.start(argv[0], argv[1:])


def _on_size_output(win, final: bool = False):
    chunk = win._size_dec.decode(bytes(win._size_proc.readAllStandardOutput()), final)
    lines, win._size_buf = markers.split_lines(win._size_buf, chunk)
    if final and win._size_buf.rstrip("\r"):
        lines.append(win._size_buf.rstrip("\r"))   # no line ending; still a line
        win._size_buf = ""
    for line in lines:
        if line.startswith("@@SIZE@@|"):
            parts = line[len("@@SIZE@@|"):].split("|")
            # Only the system step has a size to fetch (`request_size`).
            if len(parts) >= 2 and parts[0] == "system":
                win.size_link.set_size_result(size_link.to_download(parts[1]))
                win._size_quoted = True
        elif getattr(win, "_size_unasked", False):
            continue
        elif sentence := markers.hint_sentence(line):
            # The size probe failed (busy package manager, cancelled password
            # prompt). Say why in the log — the link re-arms itself for a retry
            # in _on_size_finished, but a silent re-arm looks like a dead button.
            win.log.appendPlainText(sentence)
        elif not line.startswith("@@"):
            win.log.appendPlainText(line)


def _on_size_finished(win, exit_code: int, _status):
    # Clear the held-engine state FIRST. The early return below fires whenever a size
    # arrived — which is exactly when a hold existed — so anything placed after it would
    # never run for a held engine, and the window would go on offering a process that has
    # gone. Expiry, Cancel and a killed engine all land here, and none of the three may
    # end in an error: the next Update simply launches a fresh engine (ONEUP-0044 §4.2,
    # INV-7).
    # Read what the probe printed last before judging it, then release it (ONEUP-0183).
    # A SIZE line with no line ending sat in the buffer unread, so a real size was
    # reported as "Nothing to download"; and the process was never deleted.
    proc = getattr(win, "_size_proc", None)
    if proc is not None and shiboken6.isValid(proc):
        if shiboken6.isValid(win):
            _on_size_output(win, final=True)
        proc.deleteLater()
    win._size_proc = None
    _retire_hold_log(win)
    # A window Qt already destroyed (quitting mid-probe, or teardown at exit) has nothing
    # left to update, and touching its row raises (ONEUP-0204).
    if not shiboken6.isValid(win):
        return
    link = win.size_link
    # A run started beside the hold has cleared the figure; it was quoted all the same,
    # so its absence does not mean there is nothing to fetch (ONEUP-0498).
    if not shiboken6.isValid(link) or link.has_size() or win._size_quoted:
        return
    # No SIZE marker arrived. Exit 0 = solver found nothing to fetch; non-zero
    # = auth cancelled or an error, so re-arm the link for a retry.
    if exit_code == 0:
        link.set_size_result(size_link.nothing_to_download())
    else:
        link.size_failed()


def _engine_args(steps: list[str], check: bool = False, import_keys: bool = False,
                  skip_repos: list[str] | None = None) -> list[str]:
    """Build the engine ARGUMENTS for the stable flags (steps/check/import_keys),
    plus one --skip-repo=<alias> per entry in skip_repos. The engine itself is not
    in here: `_launch` hands these to `paths.engine_argv`, which decides which
    engine runs (ONEUP-0054 §4.7). `_launch` also inserts --log=<path> at call
    time — this helper doesn't know about the log path."""
    args = [f"--steps={','.join(steps)}"]
    if check:
        # The window's own check asks for each package's size; the tray's does not,
        # so its background poll never pays for the lookup (ONEUP-0259 INV-5).
        args += ["--check", "--sizes"]
    elif import_keys:
        args.append("--import-keys")
    for alias in (skip_repos or []):
        args.append(f"--skip-repo={alias}")
    return args


def _reset_for_run(win, steps: list[str], check: bool, keep_size: bool = False):
    """Everything a run needs cleared before it starts, factored out of `_launch`
    because ONEUP-0044's adopt path needs it too. `keep_size` leaves the quoted
    download size on show, for a check that runs beside the preview holding it.

    An adopt path that only re-pointed `on_output`, `on_finished` and `on_error` would
    ship a run with no progress range, stale banners and badges from the previous run,
    and `_run_active` false — which leaves the standalone thin-snapshots action
    unguarded (§4.5).

    `_log_path` is deliberately NOT here, and that exclusion is the point of
    ONEUP-0044 §4.5's paragraph on the factored block. `_launch` computes it from a fresh
    `datetime.now()` stamp, so a shared block run on the adopt path would overwrite it
    with a path no engine ever wrote to — and disagree with `run.state` line 2, so a
    window following the run would look for the log in the wrong place and "Open log
    file" would show the wrong file. The stamp and the assignment stay in `_launch`;
    the adopt path keeps the path `request_size` already passed as `--log=`.
    """
    # Reset per-run state and any banners/badges from a previous run.
    win._check_mode = check
    win._reboot = False
    win._reboot_reason = ""
    win._installed_count = ""
    win._installed_basis = ""
    win._system_pending = 0
    win._sys_changed = False
    win._held = False
    win._other_changed = {}     # Flatpak/firmware/leftover step → its count, if it acted
    win._step_caption = ""
    win.progress_phase = ""
    win._done_status = ""
    _reset_activity(win)
    win._failed_steps = []
    win._services = ""
    win._snapshot = ""
    win._snapshots = []
    win._hints = []
    win._hint_commands = []
    win._skipped_repos = []
    win._unchecked = []
    win._buf = ""
    win._dec = markers.utf8_decoder()
    win._total = len(steps)
    for b in (win.reboot_banner, win.services_banner, win.warn_banner):
        b.setVisible(False)
    # Reset the warning banner's button back to its default "Show details" role
    # (a previous run may have switched it to the repo-manager action).
    win._warn_repo_dup = False
    win._warn_snapshots = False
    win._warn_dismiss = False
    win._warn_remedy = ""
    win._disk_warning = ""
    win.warn_btn.setText(QCoreApplication.translate("run", "Show details"))
    win.warn_btn.setEnabled(True)
    win._hint_command = ""
    win._remedy_keys = False
    win._remedy_skips = []
    win._remedy_unknown = []
    win._run_active = not check   # a real run guards the standalone thin action
    # Separate from `_run_active`, which answers "may the standalone thin action
    # run?" and is False on a check. The liveness line has to work on BOTH paths:
    # a check is the metadata-refresh phase ONEUP-0048 was written for, and its
    # progress bar is indeterminate, so it animates whether or not the engine is
    # alive. One flag cannot answer both questions.
    win._liveness_active = True
    win._activity_timer.start()   # `_end_run` stops it
    win.warn_copy_btn.setVisible(False)
    win.warn_btn2.setVisible(False)
    win.retry_btn.setVisible(False)
    win.rollback_btn.setVisible(False)
    # The run state the layouts read (ONEUP-0239 §4.1), cleared before the model
    # reset below notifies the layouts, so they redraw from a clean slate.
    step_progress.set_current(win, "")
    win.latest_package = None
    win.engine_finished = False
    # Recorded here, so the summary and the tray judge the steps the run really ran,
    # and cleared so a run that never begins a step is not reported done (ONEUP-0400).
    win._run_steps = list(steps)
    win._step_begun = False
    step_progress.reset(win)
    for r in win.rows.values():
        r.clear_badge()
        r.clear_progress()
    if not check:
        step_progress.wait(win, steps)
    if not keep_size:
        win.size_link.reset()
    win.packages.reset()
    win.log.clear()


def _launch(win, steps: list[str], check: bool, import_keys: bool = False,
            skip_repos: list[str] | None = None, beside_hold: bool = False):
    if not steps:
        QMessageBox.information(win, QCoreApplication.translate("run", "Nothing selected"),
                                QCoreApplication.translate(
                                    "run",
                                    "Turn on at least one task first."))
        return
    if win._liveness_active:
        # An engine is running. A second would take over the window's one process slot,
        # and quitting could then kill the first mid-install (ONEUP-0595).
        return
    if not paths.engine_available():
        QMessageBox.critical(win, QCoreApplication.translate("run", "Engine missing"),
                             QCoreApplication.translate(
                                 "run", "Could not find the update engine:\n{tried}").format(
                                     tried=paths.engine_tried()))
        return
    # Never start a second engine while a download-size preview is in flight. Doing so
    # IS the ONEUP-0044 defect: with no terminal sudo keys its cached credential to the
    # parent process id, so two engines are two timestamp records and two password
    # dialogs. `start_run` routes to the held engine instead of coming here; this guard
    # covers the other ways in — Check for updates, and Retry failed steps.
    #
    # Once the size is known the preview HOLDS, still running, so the guard asks which
    # of the two it is (ONEUP-0266). A check never asks for a password, so it may run
    # beside a hold; while the size is still being worked out it waits, because both
    # drive zypper. A retry is a run and always waits, told the truth either way.
    # `beside_hold` is Update's fallback after the go-ahead could not be written: the
    # hold cannot be adopted, so refusing here left Update dead (ONEUP-0418).
    held = False
    if _size_running(win):
        held = _holding(win)
        if not (held and (check or beside_hold)):
            if held:
                text = QCoreApplication.translate(
                    "run",
                    "OneUp has worked out the download size and is keeping the update "
                    "ready to start.\n\nPress Run selected updates to start it, or try "
                    "again in two minutes.")
            else:
                text = QCoreApplication.translate(
                    "run",
                    "OneUp is working out the download size.\n\nThat takes up to a "
                    "minute. Try again once it has finished.")
            QMessageBox.information(
                win, QCoreApplication.translate("run", "Just a moment"), text)
            return

    if not paths.log_dir_ready(win):
        return
    # The held preview quotes its size once, and Update would still run that preview, so
    # a check beside it keeps the figure (ONEUP-0498).
    _reset_for_run(win, steps, check, keep_size=check and held)

    win._log_path = paths.new_log("check" if check else "")

    if check:
        win.bar.setRange(0, 0)  # indeterminate
        win.bar.setFormat(QCoreApplication.translate("run", "Checking…"))
        win.status.setText(QCoreApplication.translate("run", "Checking for available updates…"))
    else:
        win.bar.setRange(0, step_progress.FULL)
        win.bar.setValue(0)
        win.bar.setFormat(QCoreApplication.translate("run", "Starting…"))
        # Only a run that will really prompt asks for the popup: polkit on the service
        # route, and a passwordless grant, can both allow it silently (ONEUP-0333).
        if win._service_route or win.auth_btn.isChecked():
            win.status.setText(QCoreApplication.translate("run", "Starting the update…"))
        else:
            win.status.setText(QCoreApplication.translate(
                "run",
                "Authenticating… (approve the password popup)"))
    win.set_controls_enabled(False)

    args = _engine_args(steps, check, import_keys, skip_repos)
    args.insert(1, f"--log={win._log_path}")  # after --steps, before --check/etc.
    win.proc = EngineProcess(win)
    win.proc.setProcessChannelMode(QProcess.MergedChannels)
    win.proc.readyReadStandardOutput.connect(partial(on_output, win))
    win.proc.finished.connect(partial(on_finished, win))
    win.proc.errorOccurred.connect(partial(on_error, win))
    argv = paths.engine_argv(*args)
    win.proc.start(argv[0], argv[1:])


def on_output(win):
    raw = bytes(win.proc.readAllStandardOutput())
    chunk = win._dec.decode(raw)
    # Stamped on the raw bytes, before decoding or line splitting: zypper's progress is
    # a stream of dots with no line ending, so a partial line is the only proof of life
    # during a metadata fetch. Waiting for a complete line would call a working
    # download stalled (ONEUP-0048), and a read ending inside a character decodes to "".
    if raw:
        win._activity_at = time.monotonic()
    lines, win._buf = markers.split_lines(win._buf, chunk)
    handle_lines(win, lines)


def _show_detail(win, detail: str):
    """One progress sentence on the status line and the bar's caption, which
    carries the step's caption in front of it when there is one.

    REFRESH's sentence stays on the status line. PROGRESS's is replaced there at once
    by `_show_status`, which builds its own, so only the caption keeps it."""
    win.status.setText(QCoreApplication.translate("run", "{detail}…").format(detail=detail))
    win.bar.setFormat(QCoreApplication.translate("run", "{caption} — {detail}").format(
        caption=win._step_caption, detail=detail) if win._step_caption
        else QCoreApplication.translate("run", "{detail}…").format(detail=detail))


def handle_lines(win, lines: list[str]):
    """Handle every line of one read, adding its log text to the pane in one go: 5000
    lines took 200 to 350 ms one append at a time and 5 to 8 ms as one (measured
    offscreen 2026-12-23, ONEUP-0550)."""
    win._log_batch = []
    try:
        for line in lines:
            handle_line(win, line)
    finally:
        batch, win._log_batch = win._log_batch, None
        # Added one at a time, a blank line at the top of an empty pane shows nothing.
        if win.log.document().isEmpty():
            batch = list(itertools.dropwhile(lambda text: not text, batch))
        if batch:
            win.log.appendPlainText("\n".join(batch))


def handle_line(win, line: str):
    if line.startswith("@@"):
        handle_marker(win, line)
        return
    _log(win, line)


def _log(win, text: str):
    """Add `text` to the log pane, or to the batch `handle_lines` is collecting.
    Whatever a line of a run writes to the log goes through here, to keep its order."""
    if win._log_batch is None:
        win.log.appendPlainText(text)
    else:
        win._log_batch.append(text)


def _refresh_layout(win):
    """Redraw the current layout from the window's run state (ONEUP-0239 §4.1)."""
    host = getattr(win, "host", None)
    if host is not None and shiboken6.isValid(host):
        host.refresh()


def _set_activity(win, text: str):
    # Never shown: the status line carries what a user must see (ONEUP-0239 §4.1.3).
    win.activity.setText(text)


def _show_status(win):
    """The one status line (ONEUP-0239 §4.1.3). Inside a step's PROGRESS: the step's
    title, the phase and its count, the byte figure and the time left, each only
    when known; a stall's sentence takes the time left's place.
    Otherwise the text it was last given — a refresh's, a check's, a stop request's —
    with the clock of what is being fetched, so a mirror trickling dots still reads as
    moving (ONEUP-0322 item 4). A stall's sentence ends the line either way.

    Text set on `status` by anyone else becomes the line's base, which is how every
    other status message keeps working without knowing about this one."""
    if win.status.text() != win._status_shown:
        win._status_base = win.status.text()
    separator = QCoreApplication.translate(
        "run", " · ", "separator between the parts of the status line")
    if win.current_step and win.progress_phase and not win._stop_asked:
        parts = (steps.title(win.current_step),
                 _phase_count(win), _byte_figure(win))
        win._status_base = separator.join(p for p in parts if p)
        tail = (win._status_stall or step_progress.time_left(win),)
    else:
        tail = (win._status_clock, win._status_stall)
    win._status_shown = separator.join(p for p in (win._status_base, *tail) if p)
    win.status.setText(win._status_shown)


def _phase_count(win) -> str:
    """The status line's phase and count — "Downloading 4 of 24" (ONEUP-0239 §4.1.3)."""
    n, total = win.progress_count
    return _phase_words(win, win.progress_phase, step_progress.shown_phase(win), n, total,
                        with_noun=False)


def _phase_words(win, phase: str, said: str, n: int, total: int, with_noun: bool) -> str:
    """A phase in words, with its count. `said` is the half the words name, which
    `step_progress.worded_phase` decides: past the halfway mark a late download line reads
    as installing (ONEUP-0239 §4.1.1).

    Total 0 is zypper's preload phase, which reports no denominator, so the words give
    the honest running tally rather than invent one (marker-protocol.md §4.3). Whole
    sentences per phase, never a verb dropped into a frame (wording-and-translation.md
    §6.2). `with_noun`: the bar's caption has room for "packages"; the status line,
    which carries the byte figure and the time left beside it, does not."""
    named = _named_part(win, phase, n, total)
    if named:
        return named
    downloading = said == "download"
    if total and with_noun:
        text = (QCoreApplication.translate("run", "Downloading {n} of {total} packages")
                if downloading else
                QCoreApplication.translate("run", "Installing {n} of {total} packages"))
    elif total:
        text = (QCoreApplication.translate("run", "Downloading {n} of {total}") if downloading
                else QCoreApplication.translate("run", "Installing {n} of {total}"))
    else:
        text = (QCoreApplication.translate("run", "Downloading packages — {n} so far")
                if downloading else
                QCoreApplication.translate("run", "Installing packages — {n} so far"))
    return text.format(n=n, total=total)


def _flatpak_apps(win) -> tuple[int, int] | None:
    """How many of the run's listed Flatpak apps have started, of how many — or None
    where no app was listed, and only Flatpak's own count of refs is left (ONEUP-0364)."""
    apps = win.packages.packages("flatpak")
    if not apps:
        return None
    return sum(p.state != "queued" for p in apps), len(apps)


def _named_part(win, phase: str, n: int, total: int) -> str:
    """The words of a phase that is not zypper's download or install, with its count,
    or "" for those two.

    The Flatpak step's passes — "Updating your apps: 3 of 12" (ONEUP-0239 §4.1.4) —
    never say downloading or installing, as Flatpak prints no such split. Their count
    arrives already of the listed apps, from `handle_marker` (ONEUP-0364). A removal is
    counted (ONEUP-0366); the post-transaction scripts are not (ONEUP-0363)."""
    if phase == "remove":
        text = (QCoreApplication.translate("run", "Removing {n} of {total} packages")
                if total else QCoreApplication.translate("run", "Removing packages"))
    elif phase == "finish":
        text = QCoreApplication.translate("run", "Finishing up")
    elif phase == "user":
        text = (QCoreApplication.translate("run", "Updating your apps: {n} of {total}")
                if total else QCoreApplication.translate("run", "Updating your apps"))
    elif phase == "system":
        text = (QCoreApplication.translate("run", "Updating system apps: {n} of {total}")
                if total else QCoreApplication.translate("run", "Updating system apps"))
    elif phase == "unused":
        text = QCoreApplication.translate("run", "Removing unused runtimes")
    else:
        return ""
    return text.format(n=n, total=total)


def _phase_announcement(phase: str) -> str:
    """What a screen reader hears when the phase changes, once per phase."""
    if phase == "user":
        return QCoreApplication.translate("run", "Updating your Flatpak apps.")
    if phase == "system":
        return QCoreApplication.translate("run", "Updating system Flatpak apps.")
    if phase == "unused":
        return QCoreApplication.translate("run", "Removing unused Flatpak runtimes.")
    if phase == "remove":
        return QCoreApplication.translate("run", "Removing packages.")
    if phase == "finish":
        return QCoreApplication.translate("run", "Finishing up.")
    if phase == "download":
        return QCoreApplication.translate("run", "Downloading packages.")
    return QCoreApplication.translate("run", "Installing packages.")


def _byte_figure(win) -> str:
    """How much has come down, of how much — download half only (ONEUP-0239 §4.1.1).
    A Flatpak pass has none: Flatpak never says what came down (ONEUP-0465)."""
    if step_progress.shown_phase(win) != "download" or not win.dl_got:
        return ""
    got = markers.format_size(win.dl_got)
    if not win.dl_total:
        return got
    return QCoreApplication.translate("run", "{got} of {total}").format(
        got=got, total=markers.format_size(win.dl_total))


def _reset_activity(win):
    """Clear the liveness line and start its clock. Called as a run begins — the
    first thing being waited on is the password prompt, which counts as activity."""
    win._activity_at = time.monotonic()
    win._activity_what = ""
    win._activity_since = 0.0
    win._activity_stalled = False
    _reset_download(win)
    # Weighed once, before anything is fetched, so later samples can tell what THIS
    # run fetched from what an earlier, stopped run left behind (ONEUP-0093).
    win._dl_base = cache_bytes()
    win._status_clock = win._status_stall = ""
    _set_activity(win, "")


def _reset_download(win):
    """Forget the figures of the download being shown. Each step is a download of its
    own, so this runs as a run begins and again at every step."""
    win._dl_at = 0.0            # first byte reading of this download, for the rate
    win._dl_from = 0            # bytes already fetched at that reading
    win._dl_bytes = 0           # bytes fetched so far, as reported by zypper
    win.dl_total = 0           # transaction's total download size (0 = unknown)
    win._dl_grown = 0           # the package cache's growth at the last weighing (ONEUP-0155)
    win.dl_got = 0             # the byte figure the line and the bar both show
    win.dl_rate = 0.0          # bytes a second over the whole download, 0 = none yet
    win.progress_count = (0, 0)   # the last PROGRESS line's done and total


def _tick_activity(win, reweigh: bool = True):
    """Work out the liveness figures: what we're waiting on, for how long, and how
    fast it's moving. Runs every 5s for the length of a run, and again whenever fresh
    figures arrive. What the user sees is the status line, which `_show_status` builds
    from `_status_clock` and `_status_stall`; the `activity` label this also fills is
    never shown, and the suite reads it.

    Only the 5s tick re-weighs the package cache. By mid-download it holds thousands
    of files and markers can arrive several times a second, so a marker-driven redraw
    (reweigh=False) reuses the last weight rather than stall the window (ONEUP-0155)."""
    if not getattr(win, "_liveness_active", False):
        return
    now = time.monotonic()
    bits = []
    win._status_clock = win._status_stall = ""
    if win._activity_what and win._activity_since:
        waited = markers.format_duration(int(now - win._activity_since))
        win._status_clock = QCoreApplication.translate("run", "{what} — {waited}").format(
            what=win._activity_what, waited=waited)
        bits.append(win._status_clock)
    # Two byte sources, whichever is further along: what zypper printed (per-package
    # sizes, when it prints them at all) and what its package cache actually weighs.
    # The cache is the only one that covers the prefetch phase — the phase a big
    # download spends its time in, and the one that reports nothing whatsoever.
    got = win._dl_bytes
    if win.progress_phase == "download":
        if reweigh:
            win._dl_grown = cache_bytes() - win._dl_base
        have = win._dl_grown
        if win.dl_total:
            # zypper's total still counts packages an earlier, stopped run left in the
            # cache (measured 2026-10-14: 166 MiB cached, total 695.5 MiB), so they
            # count as fetched here too, or the figure lags and never reaches the total
            # (ONEUP-0093). Capped, because a cache holding leftovers this transaction
            # does not need must not run past it. The rate is unchanged: it is measured
            # from the first figure, which already holds the baseline.
            have = min(win._dl_base + win._dl_grown, win.dl_total)
        got = max(got, have)
        if win.dl_total:
            # zypper rounds each package's size, so their sum can pass its own total
            # (609.1 of 609.0 MiB, seen 2026-11-25): capped like the weight (ONEUP-0455).
            got = min(got, win.dl_total)
        win.dl_got = got
    win.dl_rate = 0.0
    if got > 0:
        human = markers.format_size(got)
        bits.append(QCoreApplication.translate("run", "{got} of {total}").format(
            got=human, total=markers.format_size(win.dl_total)) if win.dl_total else human)
        if not win._dl_at:                       # anchor the rate on first sight
            win._dl_at, win._dl_from = now, got
        # Averaged over the whole download, not sampled: an average is steady enough
        # to read, and the question being asked is "will this ever finish?".
        secs, moved = now - win._dl_at, got - win._dl_from
        if secs >= 1 and moved > 0:
            win.dl_rate = moved / secs
            bits.append(f"{markers.format_size(int(win.dl_rate))}/s")
    if win.progress_phase == "download" and win.current_step:
        # The same figure moves the step's download half, so the bar agrees with
        # this line through the prefetch, which sends no bytes (ONEUP-0239 §4.1.1).
        # After the rate, so Spotlight's Time left box redraws from this tick's.
        step_progress.download(win, win.current_step, got, win.dl_total,
                               *win.progress_count)
    quiet = int(now - win._activity_at) if win._activity_at else 0
    stalled = quiet >= STALL_SECONDS
    # The server is blamed only while something is known to be downloading: a source
    # being fetched before any package phase, or the system step's download phase
    # (ONEUP-0232). Anything else going quiet — flatpak deploying to a busy disk, an
    # install — is not the server's, and Stop is prompt only while downloading
    # (ONEUP-0085), so neither claim is made there.
    fetching = (win.progress_phase == "download"
                or (not win.progress_phase and bool(win._activity_what)))
    if stalled and fetching:
        win._status_stall = QCoreApplication.translate(
            "run", "nothing received for {duration} — the server may have stalled. "
            "Stopping now is safe.").format(duration=markers.format_duration(quiet))
    elif stalled:
        win._status_stall = QCoreApplication.translate(
            "run", "nothing new for {duration} — still working").format(
                duration=markers.format_duration(quiet))
    if win._status_stall:
        bits.append(win._status_stall)
    elif bits:
        bits.append(QCoreApplication.translate("run", "still working"))
    separator = QCoreApplication.translate(
        "run", " · ", "separator between the parts of the activity line")
    _set_activity(win, separator.join(bits))
    _show_status(win)
    # Announced on the transition only — a live region that speaks every tick would
    # bury the rest of the run, but going quiet for minutes is genuinely news.
    if stalled != win._activity_stalled:
        win._activity_stalled = stalled
        if stalled:
            win._announce(QCoreApplication.translate(
                "run",
                "No response from the server. Stopping now is safe.")
                          if fetching else QCoreApplication.translate(
                              "run",
                              "No new output for a while. Still working."))


def handle_marker(win, line: str):
    """Apply one line the engine wrote with a leading @@. Each marker's fields and
    rules are in `docs/reference/marker-protocol.md`, and each has one function below.

    The engine's stdout and stderr are merged, so a marker can arrive spliced by other
    text. Each function checks a field before it unpacks or converts it, and leaves a
    malformed line alone: a throw out of the read slot would drop the rest of the
    run's markers (marker-protocol.md §1.2). A marker with no function changes nothing."""
    split = markers.split_marker(line)
    if split is None:
        # A line that starts with @@ but isn't a real marker (e.g. a diff hunk
        # header "@@ -1,4 +1,4 @@") is ordinary output — log it, don't drop it.
        _log(win, line)
        return
    tag, parts, _rest = split
    handler = _MARKER_HANDLERS.get(tag)
    if handler is not None:
        handler(win, parts)


def _on_step_begin(win, parts: list[str]):
    """`key|index|total`: a step starts, so everything about the one before it goes."""
    # Three fields since ONEUP-0072 retired the label: a floor of four would ignore
    # every one.
    if len(parts) < 3 or not parts[1].isdecimal():
        return
    key, index, total = parts[0], parts[1], parts[2]
    # The window's own phrasing, keyed by step. A key it has no entry for gets
    # the long fallback where there is room for a sentence and the bare key in
    # the caption, which has none (ONEUP-0108 §4.3, ONEUP-0072 §4.1's table).
    phrasing = steps.IN_PROGRESS.get(key)
    if phrasing:
        phrasing = QCoreApplication.translate("steps", phrasing)
    label = phrasing or markers.fallback_long(key)
    win.status.setText(QCoreApplication.translate(
        "run",
        "{phrasing}…").format(phrasing=phrasing) if phrasing else label)
    # Kept so @@PROGRESS@@ can rebuild the bar's caption without re-deriving
    # the step's label and position from a marker it doesn't carry.
    win._step_caption = QCoreApplication.translate(
        "run", "{phrasing}  (step {index} of {total})").format(
            phrasing=phrasing or key, index=index, total=total)
    win.progress_phase = ""
    # The last step's package is not this step's (ONEUP-0457).
    win.latest_package = None
    sync_stop(win)
    # A new step is a new thing to wait on, and its own download: carrying the
    # previous step's elapsed time or byte rate over would misreport both.
    win._activity_what = ""
    win._activity_since = 0.0
    _reset_download(win)
    _tick_activity(win)   # redraw now; a 5s-stale line would name the old step
    win.bar.setFormat(win._step_caption)
    # The step's own bar and the window's, busy until PROGRESS says how far
    # (ONEUP-0239 §4.1.1).
    step_progress.set_current(win, key)
    win._step_begun = True
    step_progress.begin(win, key)
    _refresh_layout(win)
    # Progress out loud: without this a blind user gets silence for the
    # whole run. Announced AFTER status.setText, so the fallback path's
    # Alert reads text that already matches.
    win._announce(QCoreApplication.translate(
        "run",
        "{label}, step {index} of {total}").format(label=label, index=index, total=total))


def _on_step_end(win, parts: list[str]):
    """`key|status|code[|count]`: a step ended; its row's badge says how."""
    key = parts[0]
    status = parts[1] if len(parts) >= 2 else ""
    # The code and its arguments (ONEUP-0072 §4.1); the window words the badge.
    code, args = (parts[2] if len(parts) >= 3 else ""), parts[3:]
    # Badge the task row with what actually happened (mirrors the "N available"
    # badge --check shows, but for a real run: "3 installed", "Up to date", …).
    row = win.rows.get(key)
    if row:
        badge = markers.step_badge(status, code, args)
        row.set_badge(badge)
        if key in ("flatpak", "firmware", "orphans") and code in (
                "installed", "updated", "removed"):
            win._other_changed[key] = args[0] if args else ""
        # The outcome, spoken once. A later TIMING/FREED marker refines the
        # badge but is NOT re-announced — it stays reachable by Tab via the
        # switch's accessible description. Two utterances per step is the budget.
        win._announce(QCoreApplication.translate(
            "run",
            "{title}: {badge}").format(title=row.title, badge=badge), row.badge)
    if key:
        step_progress.end(win, key)
    if key and key == win.current_step:
        step_progress.set_current(win, "")
        _refresh_layout(win)
    if status == "fail":
        win._failed_steps.append(key)
    # From here a package this step did not install or remove reads "not
    # changed" — the step's own status is never taken as its evidence (INV-7).
    if key:
        win.packages.end_step(key)


def _on_timing(win, parts: list[str]):
    """`key|seconds`: how long the step took, added to its badge ("3 installed · 42s")."""
    key = parts[0]
    secs = int(parts[1]) if len(parts) > 1 and parts[1].isdecimal() else 0
    row = win.rows.get(key)
    if row:
        row.set_timing(markers.format_duration(secs))


def _on_freed(win, parts: list[str]):
    """`cache|human`: the disk the cache clean reclaimed, as the cache row's badge
    ("Reclaimed 1.4G  ·  <1s"). It comes after STEP_END, so it replaces the "Done"
    that set."""
    key = parts[0]
    human = parts[1] if len(parts) > 1 else ""
    row = win.rows.get(key)
    if row and human:
        row.set_badge(QCoreApplication.translate(
            "run",
            "Reclaimed {human}").format(human=human))


def _on_check(win, parts: list[str]):
    """`key|count|label[|basis]`: the updates a check found in one step, or in TOTAL."""
    key = parts[0]
    n, at_least = markers.check_count(parts)
    if key == "TOTAL":
        win._installed_count = str(n)       # updates waiting: read by _finish_check
        win._installed_basis = "at-least" if at_least else ""
    else:
        if key == "system":
            win._system_pending = n
        row = win.rows.get(key)
        if row:
            if n == 0:
                row.set_badge(QCoreApplication.translate("run", "up to date"))
            elif at_least:
                row.set_badge(QCoreApplication.translate(
                    "run", "at least {count} available").format(count=n))
            else:
                row.set_badge(QCoreApplication.translate(
                    "run", "{count} available").format(count=n))


def _on_check_unknown(win, parts: list[str]):
    """`key|code[|name…]`: a step could not read one of its sources, so its count is a
    floor, not an answer. Recorded so `_finish_check` can refuse the "up to date"
    summary — the whole point of the marker (ONEUP-0056)."""
    win._unchecked.append(markers.render_check_unknown(parts[1:]))
    row = win.rows.get(parts[0])
    if row:
        # Text, not colour: the badge must read as unknown to everyone.
        row.set_badge(QCoreApplication.translate("run", "couldn't check"))


def _on_check_item(win, parts: list[str]):
    """`key|name|from|to[|bytes|repo[|change]]`: one pending package, into the package
    model every view reads (ONEUP-0259). The model guards its own fields."""
    win.packages.add_check_item(parts)


def _on_pkg(win, parts: list[str]):
    """`key|state|name|edition[|bytes[|from|repo[|change]]]`: one package's place in a run.

    The latest package is set BEFORE the model notifies the layouts, and on
    apply's own guard, so Spotlight never names a line the model refused. Never a
    queued line: that package has not started, and the last one queued was named
    while Flatpak updated something else (ONEUP-0457)."""
    if (len(parts) >= 4 and parts[0] and parts[2] and parts[1] in packages.STATES
            and parts[1] != "queued"
            and (len(parts) < 5 or not parts[4] or parts[4].isdecimal())
            and (len(parts) < 8 or not parts[7] or parts[7] in packages.CHANGES)):
        win.latest_package = (parts[0], parts[2], parts[3])
    win.packages.apply(parts)


def _on_installed(win, parts: list[str]):
    """`count|sys_changed|fw_changed`: what the run changed. The window needs only the
    first two: firmware's own STEP_END says whether it acted."""
    win._installed_count = parts[0]
    win._sys_changed = len(parts) > 1 and parts[1] == "yes"


def _on_snapshot(win, parts: list[str]):
    """`id`: the restore point taken before this run, which the rollback button offers."""
    win._snapshot = parts[0]


def _on_snapshot_item(win, parts: list[str]):
    """`id|date|description`: one recent restore point for the rollback picker, oldest
    first, as the engine emits them. Only a well-formed numeric id is kept: it is later
    given to a root `snapper rollback`, so a spliced non-numeric payload must
    never be captured."""
    if parts and parts[0].isdecimal():
        date = parts[1] if len(parts) > 1 else ""
        desc = parts[2] if len(parts) > 2 else ""
        win._snapshots.append((parts[0], date, desc))


def _on_progress(win, parts: list[str]):
    """`key|done|total|phase[|bytes|bytes_total]`: live progress inside a step
    (ONEUP-0040). Without this the app shows one static line for the whole download — a
    user reasonably read a working 379 MiB fetch as a hang and quit mid-transaction."""
    if len(parts) < 4 or not parts[1].isdecimal() or not parts[2].isdecimal():
        return
    key, phase = parts[0], parts[3]
    n, total = int(parts[1]), int(parts[2])
    if phase in step_progress.FLATPAK_PASSES and total:
        # Flatpak counts refs, .Locale packs and runtimes nobody listed among them.
        # Every figure counts the listed apps instead, so the status line and
        # Spotlight's Packages box agree (ONEUP-0364, ONEUP-0457).
        n, total = _flatpak_apps(win) or (n, total)
    downloading = phase == "download"
    # What the words say (§4.1.1). `downloading` stays the line's own, for the bar.
    said = step_progress.worded_phase(win, key, phase)
    _show_detail(win, _phase_words(win, phase, said, n, total, with_noun=True))
    # Spoken once per phase, not per package: a screen reader announcing all
    # 141 packages would bury everything else, but silence through the run's
    # longest stretch is exactly what made it look hung.
    announce = said != step_progress.shown_phase(win)
    # Set the phase FIRST, before the byte fields and the redraw below: the
    # liveness line's cache-weighing fallback is gated on it, so a stale phase
    # would skip the very first measurement.
    win.progress_phase = phase
    # Packages moving means the refresh is over: keeping its source and clock drew
    # "Fetching <alias> — 2m 15s" over a whole real download (ONEUP-0284).
    win._activity_what = ""
    win._activity_since = 0.0
    sync_stop(win)
    # Optional trailing byte fields: how much zypper says has come down, and its
    # total for the transaction. Either may be 0 for "not known" — during the
    # prefetch phase zypper reports no sizes at all, and the liveness line falls
    # back to weighing the package cache (the phase, set above, gates that).
    if len(parts) > 4 and parts[4].isdecimal():
        win._dl_bytes = max(win._dl_bytes, int(parts[4]))
        if len(parts) > 5 and parts[5].isdecimal() and int(parts[5]):
            win.dl_total = int(parts[5])
    win.progress_count = (n, total)
    # Redraw now, not on the next 5s tick: the status line is built from the count
    # and the byte figure, and a finished refresh's label must go (ONEUP-0284).
    # The tick does all of that while the liveness clock runs; without it, the line
    # does its own.
    if win._liveness_active:
        _tick_activity(win, reweigh=False)
    else:
        _show_status(win)
    # The step's two halves (ONEUP-0239 §4.1.1), after the byte figure is current.
    # A Flatpak pass is neither half, so it leaves the bars busy (§4.1.4).
    if downloading:
        # The tick has already moved the running step's download half.
        if not (win._liveness_active and key == win.current_step):
            step_progress.download(win, key, win.dl_got, win.dl_total, n, total)
    elif phase == "install":
        step_progress.install(win, key, n, total,
                              has_bytes=len(parts) > 4 and parts[4].isdecimal())
    elif phase == "remove":
        step_progress.remove(win, key, n, total)
    elif phase == "finish":
        step_progress.run_scripts(win, key)
    else:
        step_progress.show_figures(win)
    if announce:
        win._announce(_phase_announcement(said))


def _on_refresh(win, parts: list[str]):
    """`done|total|alias`: the source being fetched, and how far through the list
    (ONEUP-0048). This phase used to be a blank several minutes: zypper reports it as
    dots with no line ending, so there was nothing for the log pane to draw, and a
    crawling mirror was indistinguishable from a hung app."""
    if len(parts) < 3 or not parts[0].isdecimal() or not parts[1].isdecimal():
        return
    n, total, alias = int(parts[0]), int(parts[1]), parts[2]
    # A probe after a failed download: the last phase is over, and its line would be
    # drawn over this one (ONEUP-0616).
    win.progress_phase = ""
    sync_stop(win)
    _show_detail(win, QCoreApplication.translate(
        "run", "Checking for updates from {alias} ({n} of {total} sources)").format(
            alias=alias, n=n, total=total))
    win._activity_what = QCoreApplication.translate("run", "Fetching {alias}").format(
        alias=alias)
    win._activity_since = time.monotonic()
    _tick_activity(win, reweigh=False)


def _on_services(win, parts: list[str]):
    """`svc1 svc2 …`: the running services that need a restart, separated by spaces."""
    win._services = parts[0].strip()


def _on_hint(win, parts: list[str]):
    """`code[|arg…]`: the window holds the sentence (ONEUP-0108), and the command it
    names beside it, for Copy command (ONEUP-0235).

    A part-updated system's warning goes first, ahead of any hint sent earlier
    in the run: the banner shows only the first (testing.md §5 item 2)."""
    at = (0 if parts and parts[0] in ("system-incomplete", "system-incomplete-leap")
          else len(win._hints))
    win._hints.insert(at, markers.render_hint(parts))
    if parts and markers.is_held(parts[0]):
        win._held = True
    win._hint_commands.insert(at, markers.hint_command(parts))


def _on_repo_skipped(win, parts: list[str]):
    """`alias|reason`: a source was set aside for this run (disabled, upgrade ran, will be
    re-enabled by the engine on exit — see --skip-repo/--auto-skip-repos)."""
    if parts:
        alias = parts[0]
        win._skipped_repos.append(alias)
        _log(win, QCoreApplication.translate(
            "run", "  Set aside this run: {alias} (will retry next time)").format(
                alias=alias))


def _on_remedy(win, parts: list[str]):
    """`import-keys` or `skip-repo|alias`: the engine says a one-click fix is available
    for this run's failure — a rotated or expired signing key, or a single broken source
    to set aside and update the rest. Armed here; `_show_failure_banner` offers it, the
    key import behind a confirmation."""
    if parts and parts[0] == "import-keys":
        win._remedy_keys = True
    elif (parts and parts[0] == "skip-repo" and len(parts) >= 2
          and repos.alias_ok(parts[1])):
        # Checked because the alias goes back to the engine as --skip-repo=
        # (security.md §4, ONEUP-0144): the same guard the repository editor uses.
        win._remedy_skips.append(parts[1])
    elif parts and parts[0] not in win._remedy_unknown:
        # A fix this window does not know, or a skip whose alias it may not send:
        # arm no button — there is no action it can perform — and say so in the
        # banner, once per code (ONEUP-0072 §4.1, ONEUP-0505). The two known
        # actions above are this family's register; a retired one stays as a
        # commented-out arm there (§4.2).
        win._remedy_unknown.append(parts[0])


def _on_reboot(win, parts: list[str]):
    """`yes[|codes]` or `no`: whether the run earned a restart. The codes name what makes
    it matter (a new kernel, a graphics driver, …), worded here; a plain reboot has none."""
    win._reboot = parts[0] == "yes"
    win._reboot_reason = markers.render_reboot_reason(parts[1] if len(parts) > 1 else "")


def _on_snapshots(win, parts: list[str]):
    """`warn|count`: pre-flight, a lot of Btrfs restore points have piled up and may be
    using disk. Offers a one-click thin (snapper's own retention cleanup) on the warning
    banner. The `thinned|removed` form comes from the dedicated --thin-snapshots process
    and is read in `rollback._on_thin_finished`, not here."""
    if parts[0] != "warn":
        return
    win._snapshot_count = int(parts[1]) if len(parts) > 1 and parts[1].isdecimal() else 0
    _advise(win,
        QCoreApplication.translate(
            "run",
            "{snapshot_count} system restore points (snapshots) are stored. "
            "On Tumbleweed these build up with each update and can use a lot "
            "of disk space — you can safely thin the older ones.").format(
                snapshot_count=win._snapshot_count), "snapshots")


def _advise(win, msg: str, role: str):
    """Show a pre-flight advisory. A low-disk warning came first and matters more, so it
    stays in front of it, where the one banner used to lose it at once (ONEUP-0616)."""
    if win._disk_warning:
        between = QCoreApplication.translate(
            "run", "  ", "separator between whole sentences in one banner")
        msg = between.join((win._disk_warning, msg))
    banners.show_warning(win, msg, role=role)


def _on_disk(win, parts: list[str]):
    """`warn|mount|free`: little disk space is left where the update will write. Shown at
    once, like `_on_repo`'s, so the warning is visible during the run and not buried in
    the log."""
    if len(parts) >= 3:
        msg = QCoreApplication.translate(
            "run", "Low disk space on {mount} — only {free} free. Updating may fail.").format(
                mount=parts[1], free=parts[2])
    else:
        msg = QCoreApplication.translate("run", "Pre-flight warning — see the log for details.")
    win._disk_warning = msg
    banners.show_warning(win, msg)


def _on_repo(win, parts: list[str]):
    """`warn|duplicate|urls`: two enabled sources share a URL. Names the culprits, and
    points the banner's button at the repository manager to fix it in the app."""
    urls = parts[2].strip() if len(parts) >= 3 else ""
    if urls:
        msg = QCoreApplication.translate(
            "run", "Duplicate repository URL(s): {urls}. Open Repositories to "
            "turn off or remove the extra copy.").format(urls=urls)
    else:
        msg = QCoreApplication.translate(
            "run",
            "Duplicate repository URLs detected — a common cause of update conflicts.")
    _advise(win, msg, "repo-dup")


def _on_done(win, parts: list[str]):
    """`ok`, `errors` or `stopped`: the run's own verdict.

    On every run, DONE alone says "stopped": a stopped run exits 0, so the exit
    code cannot (`markers.run_notification`). The exit code decides ok against
    errors — except for a run followed through its log, started by an earlier
    window (_attach_to_running_engine), which has no exit code and takes DONE's."""
    win._done_status = parts[0] if parts else ""


# The engine's SIZE and AUTH are absent: each comes from a run of the engine that is no
# update run, and has a reader of its own (marker-protocol.md §2).
_MARKER_HANDLERS = {
    "STEP_BEGIN": _on_step_begin,
    "STEP_END": _on_step_end,
    "TIMING": _on_timing,
    "FREED": _on_freed,
    "CHECK": _on_check,
    "CHECK_UNKNOWN": _on_check_unknown,
    "CHECK_ITEM": _on_check_item,
    "PKG": _on_pkg,
    "INSTALLED": _on_installed,
    "SNAPSHOT": _on_snapshot,
    "SNAPSHOT_ITEM": _on_snapshot_item,
    "PROGRESS": _on_progress,
    "REFRESH": _on_refresh,
    "SERVICES": _on_services,
    "HINT": _on_hint,
    "REPO_SKIPPED": _on_repo_skipped,
    "REMEDY": _on_remedy,
    "REBOOT": _on_reboot,
    "SNAPSHOTS": _on_snapshots,
    "DISK": _on_disk,
    "REPO": _on_repo,
    "DONE": _on_done,
}


def on_error(win, err):
    # Only a failed START is ours to handle. Every other error (Crashed, ReadError,
    # Timedout…) arrives while the engine is running or just ending: `finished`
    # reports the outcome, and deleting a QProcess that is still running KILLS the
    # engine mid-transaction (security.md §6.3; ONEUP-0344).
    if err != QProcess.ProcessError.FailedToStart:
        return
    win.status.setText(QCoreApplication.translate("run", "Could not start the update script."))
    win.bar.setRange(0, 1)
    # QProcess does not emit `finished` after a start failure, so nothing else ends
    # the run — and a window left mid-run blocks the thin action for the rest of the
    # session, warns "an update is still running" on every quit, leaves the rows
    # `_reset_for_run` set waiting and the package pages reading it as going
    # (ONEUP-0398). Before the controls: some stay off while a run is active.
    _end_run(win)
    win.set_controls_enabled(True)


def _end_run(win):
    """What every way a run ends shares, `on_finished` and a failed start alike: the
    run is no longer active, its waiting rows and clock stop, the layout redraws, and
    the process object is released (each run parents a new one to the window). A run
    we merely FOLLOWED has no process of ours (ONEUP-0045)."""
    win._run_active = False
    win._liveness_active = False
    win.engine_finished = True     # the package pages' empty sentence reads it
    step_progress.set_current(win, "")
    step_progress.stop_waiting(win)
    win._activity_timer.stop()
    _set_activity(win, "")
    _refresh_layout(win)
    proc = getattr(win, "proc", None)
    if proc is not None:
        proc.deleteLater()


def _notify_when_away(win, body: str, urgency: str = "normal"):
    """Fire a desktop notification for a finished run, but only when the window
    isn't focused — you started an update and tabbed away, so tell you it's done."""
    if not win.isActiveWindow():
        tray.notify(APP_NAME, body, urgency)


def _first_hint_command(win) -> str:
    """The command the first hint names, recorded beside it as it arrived, or ''."""
    return win._hint_commands[0] if win._hints and win._hint_commands else ""


def _show_restart_banners(win):
    """The reboot and services banners, from what the run reported. Shown for a
    stopped run too: the steps that finished earned them, and the engine's own
    summary still prints the reboot advice after a stop (ONEUP-0427)."""
    n = win._installed_count
    count = int(n) if n.isdecimal() else 0
    # Reboot vs the lighter "just restart these services" path.
    #
    # The service list is split HERE as well as in the button (ONEUP-0115). A unit
    # this window will never restart (ONEUP-0111) is not advice the user can act on
    # from the services banner, so where the honest answer is a reboot the reboot is
    # what gets offered — rather than a banner whose button opens a dialog naming
    # what it refuses to touch. Both halves can be true at once, and then both
    # banners show: restart the safe ones now, reboot for the rest.
    svc_safe, svc_risky = banners.split_session_critical(banners._service_units(win))
    if win._reboot:
        if win._reboot_reason:
            # Name what triggered it, e.g. "A new kernel and your NVIDIA graphics
            # driver were installed — restart …". The reason arrives already in its
            # sentence-start form: deriving one with a case change would break every
            # language without case (ONEUP-0032 §4.5).
            r = win._reboot_reason
            # The fallback (ONEUP-0108 §4.3) is already a whole sentence.
            win.reboot_label.setText(
                QCoreApplication.translate(
                    "run", "⚠  {reason} Restart so everything uses the latest version.")
                .format(reason=r) if r.endswith(".") else
                QCoreApplication.translate(
                    "run", "⚠  {reason} — restart so everything uses the latest version.")
                .format(reason=r))
        elif count:
            win.reboot_label.setText(i18n.counted("reboot-updates-installed", count))
        else:
            win.reboot_label.setText(
                QCoreApplication.translate(
                    "run",
                    "⚠  Updates were installed — a restart is recommended so "
                    "everything uses the latest libraries."))
        win.reboot_banner.setVisible(True)
    else:
        # The unit names are listed space-separated, as they always were; the
        # separator is still the language's to choose.
        units_sep = QCoreApplication.translate(
            "run", " ", "separator between service names in a button's tooltip")
        if svc_safe:
            win.services_label.setText(i18n.counted(
                "services-restart" if svc_risky else "services-restart-no-reboot",
                len(svc_safe)))
            win.services_btn.setToolTip(units_sep.join(svc_safe))
            win.services_banner.setVisible(True)
        if svc_risky:
            win.reboot_label.setText(i18n.counted("services-session", len(svc_risky)))
            win.restart_btn.setToolTip(units_sep.join(svc_risky))
            win.reboot_banner.setVisible(True)


def on_finished(win, exit_code: int, _status):
    # Quitting mid-run tears the window down around a running engine, and Qt then
    # delivers `finished` to a window it already destroyed (ONEUP-0204, ONEUP-0387).
    if not shiboken6.isValid(win):
        return
    # Flush any final line the engine emitted without a trailing newline before
    # computing the summary, so a last marker can't be silently dropped.
    win._buf += win._dec.decode(b"", True)   # a truncated last character
    if win._buf.strip():
        handle_line(win, win._buf.rstrip("\r"))
    win._buf = ""
    _end_run(win)
    app_update.refresh_restart(win)   # a run that updated OneUp itself offers a restart
    ok = exit_code == 0
    win.set_controls_enabled(True)
    if win._check_mode:
        _finish_check(win, ok)
    else:
        _finish_run(win, ok)


def _finish_check(win, ok: bool):
    """The end of a check: the count it found, or why it has none."""
    win.bar.setRange(0, 1)
    win.bar.setValue(1)
    win.bar.setFormat(QCoreApplication.translate("run", "Check complete"))
    # On a check this field holds @@CHECK@@|TOTAL's count, the updates waiting; only a
    # run's @@INSTALLED@@ makes it what was installed.
    n = win._installed_count
    total = int(n) if n.isdecimal() else 0
    at_least = win._installed_basis == "at-least"
    # After a @@CHECK_UNKNOWN@@ the count is a floor, not an answer: a source could not
    # be read, and it may hold every update that is waiting. So it is never worded as an
    # all-clear. Say what we found AND what we couldn't see (ONEUP-0056).
    #
    # A check that finished always exits 0, so a non-zero exit means it never
    # did — crashed, killed, or refused because a run was going. Its count is
    # no answer at all, and the hint says why (ONEUP-0391).
    if not ok:
        win.status.setText(QCoreApplication.translate(
            "run", "Couldn't check for updates — see the log."))
        if win._hints:
            banners.show_warning(win, win._hints[0], _first_hint_command(win))
    elif win._unchecked:
        win.status.setText(
            i18n.counted("updates-partial", total) if total
            else QCoreApplication.translate(
                "run", "Couldn't check for updates — no sources could be read."))
        between = QCoreApplication.translate(
            "run", "  ", "separator between whole sentences in one banner")
        banners.show_warning(win, between.join(win._unchecked))
    else:
        run_key = "updates-available-run-at-least" if at_least else "updates-available-run"
        win.status.setText(
            i18n.counted(run_key, total) if total
            else QCoreApplication.translate("run", "Everything is up to date. 🎉"))
    win._announce(win.status.text())
    if not ok or (win._unchecked and not total):
        away = QCoreApplication.translate("run", "Couldn't check for updates.")
    elif total:
        away = i18n.counted(
            "updates-available-at-least" if at_least else "updates-available", total)
    else:
        away = QCoreApplication.translate("run", "Everything is up to date.")
    _notify_when_away(win, away)
    if ok and _covers_tray_check(win):
        tray.apply_tray_total(win, total, uncertain=bool(win._unchecked),
                               at_least=at_least)
    win._check_mode = False
    if win.size_link.automatic and ok and win._system_pending:
        request_size(win, "system", unasked=True)


def _show_what_changed(win):
    """What a run's changes earned, stopped or not: the restart banners, and the
    rollback button once the system itself changed."""
    _show_restart_banners(win)
    if win._sys_changed and win._snapshot:
        win.rollback_btn.setVisible(True)


def _show_failure_banner(win):
    """The warning banner for a run that sent a hint or armed a remedy: the first hint,
    with a Copy button when it names a command the app couldn't run for you, and a
    button for each remedy.

    The armed remedy picks the buttons, and a sentence of its own that is shown when no
    hint came: a corrupt-metadata source arms @@REMEDY@@|skip-repo with no @@HINT@@, and
    its fix must never be a dead end behind an invisible banner. A skip takes the first
    button. A key import armed beside it (an expired key: both a skip and a real fix
    exist) gets the second, since a single button can't offer two actions."""
    import_keys = QCoreApplication.translate("run", "Import signing key && retry")
    sentence = button = second = ""
    # The names cost a zypper call on this thread, so they are read once, and only where
    # one is shown: on the button for one source, or in the banner where nothing else
    # words it (ONEUP-0554).
    if win._remedy_skips:
        if len(win._remedy_skips) == 1:
            names = banners.repo_display_names(win._remedy_skips)
            sentence = QCoreApplication.translate(
                "run",
                "{names} is failing — skip it and update everything else, or "
                "check the log.").format(names=i18n.join_names(names))
            # "&&" draws one "&"; a lone "&" is a mnemonic (ONEUP-0251).
            button = QCoreApplication.translate("run", "Skip {source} && update the rest").format(
                source=names[0].replace("&", "&&"))
        else:
            if not (win._hints or win._remedy_unknown):
                sentence = QCoreApplication.translate(
                    "run",
                    "These sources are failing: {names} — skip them and update "
                    "everything else, or check the log.").format(names=i18n.join_names(
                        banners.repo_display_names(win._remedy_skips)))
            button = QCoreApplication.translate(
                "run", "Skip {count} sources && update the rest").format(
                    count=len(win._remedy_skips))
        if win._remedy_keys:
            second = import_keys
    elif win._remedy_keys:
        sentence = QCoreApplication.translate("run", "A source's signing key is out of date.")
        button = import_keys
    if win._hints:
        sentence = win._hints[0]
    if win._remedy_unknown:
        # A fix this window cannot do is always named, after the hint where there is one.
        between = QCoreApplication.translate(
            "run", "  ", "separator between whole sentences in one banner")
        sentence = between.join([*win._hints[:1],
                                 *(markers.fallback_remedy(c) for c in win._remedy_unknown)])
    # The banner first: it puts its button back to "Show details".
    banners.show_warning(win, sentence, _first_hint_command(win))
    if button:
        banners.offer_remedy(win, "skip" if win._remedy_skips else "keys", button)
    if second:
        win.warn_btn2.setText(second)
        win.warn_btn2.setVisible(True)


def _finish_run(win, ok: bool):
    """The end of an update run: the summary, the banners and the notification."""
    # A stopped run is neither: nothing went wrong, but it didn't do what was asked.
    # Claiming "All done" would be a success it never earned.
    stopped = win._done_status == "stopped"
    win.bar.setRange(0, step_progress.FULL)
    win.bar.setValue(step_progress.FULL)
    if stopped:
        win.bar.setFormat(QCoreApplication.translate("run", "Stopped"))
    elif ok:
        win.bar.setFormat(QCoreApplication.translate("run", "Finished"))
    else:
        win.bar.setFormat(QCoreApplication.translate("run", "Finished with errors"))
    if stopped:
        win.status.setText(QCoreApplication.translate(
            "run",
            "Stopped — anything already installed is still installed."))
        win._announce(win.status.text())
        win.save_last_run("stopped")
        win.refresh_last_run()
        _show_what_changed(win)
        # Only the hint: no remedy is offered for a run the user chose to stop.
        if win._hints:
            banners.show_warning(win, win._hints[0], _first_hint_command(win))
        return

    if ok and not getattr(win, "_step_begun", True):
        # Exit 0 with no step begun: a held preview whose ceiling fired as Update was
        # pressed ended without running anything. Nothing was done, so nothing is
        # "All done", and the tray's count stands (ONEUP-0400).
        win.bar.setFormat(QCoreApplication.translate("run", "Not started"))
        win.status.setText(QCoreApplication.translate(
            "run", "The update did not start. Press Update to try again."))
        win._announce(win.status.text())
        return

    n = win._installed_count
    count = int(n) if n.isdecimal() else 0
    # A source set aside this run is named in the summary. Without it a run that
    # skipped an entire software source still ended "All done", which claims more
    # than the run earned (ONEUP-0025 promises the skip reaches the summary).
    aside = []
    if win._skipped_repos:
        aside = [i18n.counted("sources-set-aside", len(win._skipped_repos)).format(
            names=i18n.join_names(win._skipped_repos))]
    # One whole sentence per source that changed something, so a run that also
    # updated Flatpak apps or firmware says so, rather than one system-only number
    # (ONEUP-0288).
    installed = []
    if count:
        installed.append(i18n.counted("system-installed", count))
    elif win._sys_changed:
        installed.append(QCoreApplication.translate("run", "System packages updated."))
    if "flatpak" in win._other_changed:
        fp = win._other_changed["flatpak"]
        installed.append(
            i18n.counted("flatpak-updated", int(fp)) if fp.isdecimal() and int(fp)
            else QCoreApplication.translate("run", "Flatpak apps updated."))
    if "firmware" in win._other_changed:
        installed.append(QCoreApplication.translate("run", "Firmware updated."))
    # Removals are not installs, but a run that removed packages has changed the
    # system, so it is never "already up to date" (ONEUP-0296).
    left = win._other_changed.get("orphans", "")
    if left.isdecimal() and int(left):
        installed.append(i18n.counted("leftovers-removed", int(left)))
    # Whole sentences, one per outcome — never a fragment dropped into a frame.
    between = QCoreApplication.translate(
        "run", " ", "separator between whole sentences in the run's summary")
    if not ok:
        summary = QCoreApplication.translate(
            "run", "Finished — some steps had errors (see details).")
    elif installed:
        summary = QCoreApplication.translate(
            "run", "All done. {installed}",
            "then one whole sentence per source that changed something").format(
                installed=between.join(installed))
    elif "system" in run_steps(win):
        # Only the system step can say "up to date": the others report nothing to do
        # as nothing at all, so a run without it claims no more than "finished".
        summary = (
            QCoreApplication.translate("run", "All done — the updates there are must wait.")
            if win._held
            else QCoreApplication.translate("run", "All done — already up to date."))
    else:
        summary = QCoreApplication.translate("run", "All done — finished.")
    win.status.setText(between.join([summary, *aside]))
    # Announced here, where the summary is set. Any warning banner below
    # announces afterwards and so supersedes this (announcements are Polite
    # priority, and the warning is the message that matters more).
    win._announce(win.status.text())
    win.save_last_run("OK" if ok else "errors")

    _show_what_changed(win)
    if win._hints or win._remedy_skips or win._remedy_keys or win._remedy_unknown:
        _show_failure_banner(win)

    # Retry sits INSIDE the warning banner (ONEUP-0064), so any failed step raises the
    # banner, also one that sent no hint and armed no remedy: a hidden banner would leave
    # no way to retry. A stopped run never offers Retry; it returned above.
    if win._failed_steps:
        # isHidden, not isVisible: a window hidden to the tray reports every child
        # as invisible, which would overwrite the warning (and its button) just set.
        if win.warn_banner.isHidden():
            banners.show_warning(win, QCoreApplication.translate(
                "run",
                "Some steps did not finish. Open the log to see what went wrong, "
                "or retry them."))
        win.retry_btn.setVisible(True)
    if not ok:
        win._show_log(True)

    # Tell the user a run they walked away from has finished.
    _notify_when_away(win,
        summary if ok
        else QCoreApplication.translate("run", "Finished — some steps had errors."),
        urgency="normal" if ok else "critical")

    # Keep the ambient tray icon honest: a clean run just installed updates. One that
    # left some behind (ONEUP-0592) did not install them all.
    if ok and _covers_tray_check(win) and not win._held:
        tray.apply_tray_total(win, 0)


def _covers_tray_check(win) -> bool:
    """True when this run covered every step the tray's own check counts. A run of
    only some of them knows nothing about the rest, so it must leave the tray's count
    alone rather than turn "3 updates waiting" into "up to date" (ONEUP-0345)."""
    steps = run_steps(win)
    return all(key in steps for key in ("system", "flatpak", "firmware"))


def run_steps(win) -> list[str]:
    """The steps this run was started with. Not the switches as they stand now: a
    retry runs only the failed steps, and a followed run ran what `run.state` names
    (ONEUP-0400). A window that never started a run falls back to its switches."""
    steps = getattr(win, "_run_steps", None)
    return list(steps) if steps is not None else win.selected_steps()


