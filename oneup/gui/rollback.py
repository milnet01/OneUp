"""Going back to a snapshot, and thinning the ones that piled up.

The picker is listing only; the destructive rollback and the guarded snapper
cleanup are the two privileged calls, and each stays in the same module as the
guard that protects it (`docs/standards/security.md` §9.4). `selected_id` and
`rollback` both re-check that the snapshot id is a bare number, because it is
given to a root command.
"""
from __future__ import annotations

import shiboken6
from PySide6.QtCore import QCoreApplication, QProcess, Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from . import i18n, markers, paths
from .placement import center_on_parent
from .settings_dialog import button_strip

# Run as root by `pkexec sh -c`, the snapshot id as `$1`: a value passed as an argument is
# never read as shell text. Each half exits with its own code, so a failure says which half
# failed: a set rollback whose restart failed is half-done, and the user must be told to
# restart rather than left to assume nothing changed (ONEUP-0157).
_ROLLBACK_SCRIPT = 'snapper rollback "$1" || exit 3; systemctl reboot || exit 4'


def exit_code(code: int, status) -> int | None:
    """A finished process's exit code, or None when it crashed. Qt defines the code only
    for a normal exit: a program killed by signal 3 reports 3, and a crash may report 0,
    so every branch on a code asks this first (ONEUP-0420, ONEUP-0513)."""
    return None if status == QProcess.CrashExit else code


class RollbackDialog(QDialog):
    """Pick which pre-update restore point to roll back to (ONEUP-0020).

    Listing only — the destructive rollback itself is confirmed and run (via one
    pkexec prompt) by ``rollback``, in this module. Each ``snapshots`` entry is an
    (id, date, description) tuple sourced from @@SNAPSHOT_ITEM@@ markers; the
    engine already trimmed and ordered them oldest→newest, so we show them
    newest-first and pre-select the pre-update snapshot."""

    def __init__(self, parent, snapshots: list[tuple[str, str, str]], preselect_id: str):
        super().__init__(parent)
        self.setWindowTitle(QCoreApplication.translate("rollback", "Roll back this update"))
        self.setMinimumWidth(560)

        root = QVBoxLayout(self)
        intro = QLabel(
            QCoreApplication.translate(
                "rollback",
                "Choose the restore point to return to. OneUp will restore the "
                "system to that snapshot and then reboot — anything changed since "
                "then will be lost. The point taken just before this update is "
                "selected for you."))
        intro.setWordWrap(True)
        root.addWidget(intro)

        self.list = QListWidget()
        self.list.setObjectName("RollbackList")   # see RepoScroll (ONEUP-0076)
        self.list.setAccessibleName(QCoreApplication.translate("rollback", "Restore points"))
        for sid, date, desc in reversed(snapshots):
            what = desc or QCoreApplication.translate(
                "rollback", "snapshot", "a restore point that has no description")
            item = QListWidgetItem(QCoreApplication.translate(
                "rollback", "{date}  —  {what}   (#{number})",
                "one restore point in the list: its date, description and number").format(
                    date=date, what=what, number=sid))
            item.setData(Qt.UserRole, sid)
            self.list.addItem(item)
            if sid == preselect_id:
                self.list.setCurrentItem(item)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)   # newest, if the pre-update id wasn't listed
        self.list.itemDoubleClicked.connect(lambda *_: self.accept())
        root.addWidget(self.list, 1)

        ok = QPushButton(QCoreApplication.translate("rollback", "Roll back && reboot"))
        ok.setObjectName("RunBtn")
        ok.clicked.connect(self.accept)
        cancel = QPushButton(QCoreApplication.translate("rollback", "Cancel"))
        cancel.setObjectName("GhostBtn")
        cancel.clicked.connect(self.reject)
        root.addWidget(button_strip(ok, cancel))

    def selected_id(self) -> str:
        """The chosen snapshot number, or "" if nothing valid is selected. Re-checks
        isdecimal() so a spliced non-numeric payload can never reach the root shell."""
        item = self.list.currentItem()
        sid = item.data(Qt.UserRole) if item else ""
        return sid if isinstance(sid, str) and sid.isdecimal() else ""

    def showEvent(self, event):
        # Centre over the main window each time it opens (dialog standard).
        super().showEvent(event)
        center_on_parent(self)


def rollback(win):
    # The rollback target defaults to the pre-update snapshot, but when the
    # engine enumerated recent restore points (@@SNAPSHOT_ITEM@@) the user can
    # pick an older one — e.g. to undo a problem that started two updates ago
    # (ONEUP-0020). Both the picker and the guard below re-check the id is a
    # bare number: it is given to a root command, so a spliced
    # non-numeric payload must never reach it. (isdecimal() also covers empty.)
    p = getattr(win, "_rollback_proc", None)
    if p is not None and p.state() != QProcess.NotRunning:
        return  # a rollback is already in flight (ONEUP-0509)
    target = win._snapshot
    if win._snapshots:
        dlg = RollbackDialog(win, win._snapshots, win._snapshot)
        if dlg.exec() != QDialog.Accepted:
            return
        target = dlg.selected_id()
    if not target.isdecimal():
        return
    answer = QMessageBox.warning(
        win, QCoreApplication.translate("rollback", "Roll back this update?"),
        QCoreApplication.translate(
            "rollback",
            "This restores the system to restore point #{target} and then "
            "REBOOTS. Anything changed since that snapshot will be "
            "lost.\n\nContinue?").format(target=target),
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    if answer == QMessageBox.Yes:
        win._rollback_proc = QProcess(win)
        win._rollback_proc.finished.connect(
            lambda code, status=None, t=target: _on_rollback_finished(win, code, t, status))
        win._rollback_proc.errorOccurred.connect(   # no `finished` follows (ONEUP-0183)
            lambda err: err == QProcess.FailedToStart and QMessageBox.information(
                win, QCoreApplication.translate("rollback", "Roll back"),
                QCoreApplication.translate(
                    "rollback",
                    "Nothing was changed — the administrator prompt (pkexec) could not "
                    "be started.")))
        win._rollback_proc.start("pkexec", ["sh", "-c", _ROLLBACK_SCRIPT, "sh", target])


def _on_rollback_finished(win, code: int, target: str, status=None):
    """Say what a rollback that did not end in a restart actually did."""
    # A crash matches no branch below, so it claims no half it never reached (ONEUP-0420)
    # and reaches the unexpected end, which shows the number.
    meant = exit_code(code, status)
    if meant == 0:
        return   # the restart is under way
    if meant in (126, 127):   # pkexec: prompt dismissed, or not authorised
        QMessageBox.information(
            win, QCoreApplication.translate("rollback", "Roll back"),
            QCoreApplication.translate(
                "rollback",
                "Nothing was changed — the administrator prompt was cancelled or "
                "refused."))
    elif meant == 3:
        QMessageBox.warning(
            win, QCoreApplication.translate("rollback", "Roll back"),
            QCoreApplication.translate(
                "rollback",
                "Snapper couldn't roll back to restore point #{target}, so OneUp "
                "did not restart the computer.").format(target=target))
    elif meant == 4:
        QMessageBox.warning(
            win, QCoreApplication.translate("rollback", "Roll back"),
            QCoreApplication.translate(
                "rollback",
                "Restore point #{target} is set, but the restart failed. Restart "
                "the computer yourself to finish the rollback.").format(target=target))
    else:
        QMessageBox.warning(
            win, QCoreApplication.translate("rollback", "Roll back"),
            QCoreApplication.translate(
                "rollback",
                "The rollback ended unexpectedly (exit code {code}). Before "
                "restarting, check the restore points with: sudo snapper list").format(code=code))


def thin_snapshots(win):
    """Thin accumulated Btrfs snapshots via the engine's guarded snapper cleanup
    (retention policy only — never a hand-picked delete), after the user confirms.
    Runs as its own privileged engine process so the recent rollback points stay."""
    p = getattr(win, "_thin_proc", None)
    if p is not None and p.state() != QProcess.NotRunning:
        return  # a thin is already in flight
    if win._run_active:
        QMessageBox.information(
            win, QCoreApplication.translate("rollback", "Update in progress"),
            QCoreApplication.translate(
                "rollback",
                "Let the current update finish, then thin the snapshots."))
        return
    box = QMessageBox(win)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle(QCoreApplication.translate("rollback", "Thin old snapshots?"))
    box.setText(QCoreApplication.translate(
        "rollback",
        "Remove older system restore points to free disk space?"))
    box.setInformativeText(
        QCoreApplication.translate(
            "rollback",
            "OneUp will ask Btrfs's snapshot tool (snapper) to clear out the "
            "older restore points its own retention policy considers "
            "expendable. Your most recent restore points are kept, so you can "
            "still roll back a bad update."))
    box.setStandardButtons(QMessageBox.Cancel | QMessageBox.Ok)
    box.button(QMessageBox.Ok).setText(QCoreApplication.translate("rollback", "Thin snapshots"))
    box.setDefaultButton(QMessageBox.Cancel)
    QTimer.singleShot(0, lambda: win._center_child(box))
    if box.exec() != QMessageBox.Ok or not paths.log_dir_ready(win):
        return
    if not paths.engine_available():
        # engine_argv would raise after the button below was disabled (ONEUP-0398).
        _thin_not_started(win)
        return
    win.warn_btn.setEnabled(False)
    win.status.setText(QCoreApplication.translate(
        "rollback",
        "Thinning snapshots… (approve the password popup)"))
    p = QProcess(win)
    p.setProcessChannelMode(QProcess.MergedChannels)
    p.finished.connect(lambda _c, _s, pr=p: _on_thin_finished(win, pr))
    # No `finished` follows a failed start, so the button stayed disabled (ONEUP-0398).
    p.errorOccurred.connect(lambda err: err == QProcess.ProcessError.FailedToStart
                            and _thin_not_started(win))
    win._thin_proc = p
    argv = paths.engine_argv("--thin-snapshots", f"--log={paths.new_log('thin')}")
    p.start(argv[0], argv[1:])


def _thin_not_started(win):
    """The thinning engine never started: say so, and give the button back."""
    win.warn_btn.setEnabled(True)
    text = QCoreApplication.translate(
        "rollback", "Snapshots were not thinned: OneUp's update engine could not be started.")
    win.status.setText(text)
    QMessageBox.warning(
        win, QCoreApplication.translate("rollback", "Snapshots not thinned"), text)


def _on_thin_finished(win, proc: QProcess):
    """Report the outcome of a --thin-snapshots run and clear the advisory banner.

    Every outcome ends in one message box closed with OK — the user's choice
    (ONEUP-0230): the status line alone was easy to miss, and a failure the engine
    gave no hint for said nothing at all."""
    if not (shiboken6.isValid(win) and shiboken6.isValid(proc)):   # ONEUP-0204
        return
    out = bytes(proc.readAllStandardOutput()).decode(errors="replace")
    win.warn_btn.setEnabled(True)
    title = QCoreApplication.translate("rollback", "Thin snapshots")
    removed = None
    hinted = False
    for line in out.splitlines():
        if line.startswith("@@SNAPSHOTS@@|thinned|"):
            n = line.split("|")[-1]
            removed = int(n) if n.isdecimal() else None
        elif sentence := markers.hint_sentence(line):
            hinted = True
            QMessageBox.warning(win, QCoreApplication.translate(
                "rollback",
                "Couldn't thin snapshots"), sentence)
    if removed and hinted:
        # ONEUP-0445: some removed, but a cleanup failed. The hint's box was the one
        # box; the banner stays so the user can try again.
        win.status.setText(i18n.counted("snapshots-thinned", removed))
    elif removed:
        done = i18n.counted("snapshots-thinned", removed)
        win.status.setText(done)
        win._warn_snapshots = False
        win.warn_banner.setVisible(False)
        QMessageBox.information(win, title, done)
    elif removed == 0 and not hinted:
        done = QCoreApplication.translate("rollback", "No old snapshots needed thinning.")
        win.status.setText(done)
        win._warn_snapshots = False
        win.warn_banner.setVisible(False)
        QMessageBox.information(win, title, done)
    else:
        # No marker (auth cancelled / error), or none removed because the cleanup failed
        # (ONEUP-0516): leave the banner so it can be retried.
        win.status.setText(QCoreApplication.translate("rollback", "Ready."))
        if not hinted:   # a hint has already said why, in its own box
            QMessageBox.warning(win, title, QCoreApplication.translate(
                "rollback",
                "The snapshots were not thinned. The password request may have been "
                "cancelled, or snapper may have stopped with an error. The log in "
                "{folder} says which; you can try again from the banner.").format(
                    folder=paths.STATE_LOG_DIR))
