"""Telling the user what went wrong, and offering the one thing that fixes it.

The reboot, services, warning and new-version banners, the strip that holds them, and
the actions the first three's buttons run. The services banner's, `restart_services`,
is the longest. `window.py` builds the banners and `app_update.py` fills the last.
`split_session_critical` and `restart_services` stay in one module because a
guard and the command it protects must not be separated
(`docs/standards/security.md` §9.4, spec INV-11); the same is true of
`_service_units` and its callers here. `run.py` calls it too, to decide which
banner to draw, so a change to its filter is a change to both.
"""
from __future__ import annotations

import os
import re
import subprocess

import shiboken6
from PySide6.QtCore import QCoreApplication, QProcess, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import auth, i18n, paths, repos, rollback, run

# --- services that must never be restarted from the window -------------------
# Restarting one of these ends the user's graphical session, kills this window, or
# breaks the authorisation agent carrying out the restart. `zypper ps -sss` reports
# whatever holds a replaced library, so after a glibc, systemd, Qt or dbus update these
# are exactly what it names — they are the longest-running processes on the box and they
# link everything. `restart_services` (below) restarts none of them on any path
# (ONEUP-0111); a reboot is the honest advice, and the window already has that button.
#
# NetworkManager and wickedd are deliberately absent: disruptive, recoverable, and a
# legitimate thing to restart without a reboot.
#
# The engine and the root service keep their own copy (`engine/rootops.py`,
# `session_critical`): change both together. `tests/gui-smoke.py` compares them.
_SESSION_CRITICAL = frozenset({
    "display-manager", "sddm", "gdm", "gdm3", "lightdm", "xdm", "kdm", "lxdm", "greetd",
    "dbus", "dbus-broker", "systemd-logind", "polkit", "polkitd",
})
# `user@1000` and friends — the user's own systemd session, which contains this window.
_USER_MANAGER_RE = re.compile(r"user@\d+")

def split_session_critical(svcs: list[str]) -> tuple[list[str], list[str]]:
    """Split validated unit names into (safe to restart, would end the session).

    The display manager is RESOLVED rather than guessed: `/etc/systemd/system/
    display-manager.service` is a symlink to whichever one the distro installed, so its
    target's name is added at call time. The literal names above are the fallback for a
    system without that symlink. A hardcoded list on its own would be the same shape of
    defect ONEUP-0110 fixed — a guard written against an assumed name — which is why the
    symlink is the mechanism and the list is the backstop.
    """
    critical = set(_SESSION_CRITICAL)
    try:
        target = os.path.realpath("/etc/systemd/system/display-manager.service")
        # A target without the suffix still names the login screen (ONEUP-0490).
        critical.add(os.path.basename(target).removesuffix(".service"))
    except OSError:
        pass                      # no symlink, or an unreadable /etc — the set stands
    safe, risky = [], []
    for s in svcs:
        base = s[:-len(".service")] if s.endswith(".service") else s
        (risky if base in critical or _USER_MANAGER_RE.fullmatch(base) else safe).append(s)
    return safe, risky


def _running(units: list[str]) -> list[str] | None:
    """Those of `units` systemd reports running, or None when it cannot say.

    `zypper ps` names a service because one of its processes still holds a replaced
    library, so a unit it truthfully names is running. One that is not running is
    data that did not come from there — and for `systemd-reboot.service`,
    `systemd-poweroff.service` or `rescue.service`, starting the unit IS the action:
    root's `systemctl restart` of it restarts or halts the machine (ONEUP-0427). A
    list of such names would be a guard written against assumed names; asking
    systemd is the mechanism. `is-active` needs no root and prints one state a unit,
    in the order given; its exit status only says whether any was active."""
    try:
        states = subprocess.run(["systemctl", "is-active", "--", *units],  # noqa: S603, S607 — fixed argv, validated names.
                                capture_output=True, text=True, timeout=5).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return None
    if len(states) != len(units):
        return None
    return [u for u, state in zip(units, states, strict=True)
            if state in ("active", "reloading")]


def _make_banner(win, frame_obj: str, btn_obj: str, btn_text: str, slot,
                 name: str = ""):
    fr = QFrame()
    fr.setObjectName(frame_obj)
    if name:
        fr.setAccessibleName(name)
    lay = QHBoxLayout(fr)
    lay.setContentsMargins(14, 10, 12, 10)
    lbl = QLabel("")
    lbl.setObjectName("BannerText")
    lbl.setTextFormat(Qt.TextFormat.PlainText)  # repository names and URLs reach it (ONEUP-0183)
    lbl.setWordWrap(True)
    # The FRAME carries the name; the label carries it as a DESCRIPTION. An explicit
    # name on a QLabel is permanent and this label is the `source` `show_warning`
    # announces on, so naming it makes the reader say "Warning" instead of the
    # warning. Same rule ONEUP-0028 states for the status label.
    if name:
        lbl.setAccessibleDescription(name)
    btn = QPushButton(btn_text)
    btn.setObjectName(btn_obj)
    btn.setCursor(Qt.PointingHandCursor)
    btn.clicked.connect(slot)
    lay.addWidget(lbl, 1)
    lay.addWidget(btn, 0)
    fr.setVisible(False)
    return fr, lbl, btn


class MessageStrip(QScrollArea):
    """The one fixed place every layout shows its messages (ONEUP-0239 §4.4).

    The four banners stack inside it in their usual order, each keeping its own
    rules for when it shows. The strip itself is three lines of banner text tall
    whatever it holds, so a banner appearing moves nothing outside it; more than
    fits scrolls. Empty, it paints nothing.
    """

    def __init__(self, banner_list) -> None:
        super().__init__()
        self.setObjectName("MessageStrip")
        # A QScrollArea takes keyboard focus by default (focusPolicy() 11, measured
        # 2026-10-12); the strip is not a stop of its own, its buttons are.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("MessageStack")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        for banner in banner_list:
            lay.addWidget(banner)
        lay.addStretch(1)
        self.setWidget(inner)
        self._sample = banner_list[0]
        # Qt does not scroll a child into view when Tab arrives from outside the
        # strip (measured 2026-10-12: the value stayed 0 of 116), so the strip does.
        QApplication.instance().focusChanged.connect(self._on_focus)

    def _on_focus(self, _old, new) -> None:
        if new is not None and shiboken6.isValid(self) and self.widget().isAncestorOf(new):
            self.ensureWidgetVisible(new)

    def apply_metrics(self) -> None:
        """Three lines of banner text plus a banner's own padding, from the font
        the banner text is drawn in; called again when the text size changes."""
        label = self._sample.findChild(QLabel, "BannerText")
        fm = label.fontMetrics()
        m = self._sample.layout().contentsMargins()
        frame = 2 * self._sample.frameWidth() if isinstance(self._sample, QFrame) else 0
        self.setFixedHeight(fm.lineSpacing() * 3 + m.top() + m.bottom() + frame + 2)


def show_warning(win, text: str, command: str = "", role: str = ""):
    """Show the warning banner with `text`, exposing a Copy button when the hint
    it shows names a `command` — passed as data (`markers.hint_command`), never
    found by an English cue in a sentence a translation rewords (ONEUP-0235).

    The button's role goes with the text (ONEUP-0154): it resets to "Show
    details" unless `role` names one — "snapshots" (thin them), "repo-dup"
    (open the repository manager) or "dismiss" (hide the banner). Without the
    reset, a pre-flight snapshot advisory left "Thin snapshots…" under a later "A
    download failed…". A remedy that on_finished arms sets its own label after this
    call."""
    win._warn_snapshots = role == "snapshots"
    win._warn_repo_dup = role == "repo-dup"
    win._warn_dismiss = role == "dismiss"
    win._warn_remedy = ""        # `offer_remedy` arms it with the button that shows it
    if role == "snapshots":
        win.warn_btn.setText(QCoreApplication.translate("run", "Thin snapshots…"))
    elif role == "repo-dup":
        win.warn_btn.setText(QCoreApplication.translate("run", "Manage repositories…"))
    elif role == "dismiss":
        win.warn_btn.setText(QCoreApplication.translate("banners", "Dismiss"))
    else:
        win.warn_btn.setText(QCoreApplication.translate("run", "Show details"))
    win.warn_label.setText(QCoreApplication.translate("banners", "⚠  {text}").format(text=text))
    win._hint_command = command
    win.warn_copy_btn.setVisible(bool(command))
    if command:
        win.warn_copy_btn.setText(QCoreApplication.translate("banners", "Copy command"))
    win.warn_banner.setVisible(True)
    # A banner that merely appears is silent to a screen reader. Announced last
    # in on_finished's ordering, so the warning — the more urgent message —
    # is the one left standing rather than the summary.
    win._announce(QCoreApplication.translate("banners", "Warning: {text}").format(text=text),
                  win.warn_label)


def offer_remedy(win, remedy: str, label: str):
    """Make the warning's button a fix: `skip` or `keys`. The label and what a press does
    are set together, so the button never does what it does not say (ONEUP-0595)."""
    win._warn_remedy = remedy
    win.warn_btn.setText(label)


def _copy_hint_command(win):
    if not win._hint_command:
        return
    QApplication.clipboard().setText(win._hint_command)
    win.warn_copy_btn.setText(QCoreApplication.translate("banners", "Copied ✓"))


def _warn_action(win):
    """The warning banner's button adapts to the warning: offer to skip a broken
    source, offer the one-click signing-key fix, open the repo manager for a
    duplicate, thin the snapshots, hide a kept weekly message, else show the log. When
    both a skip and a key-import remedy are armed (an expired key), skip is primary here
    and import stays reachable via warn_btn2 (see on_finished)."""
    if win._warn_remedy == "skip":
        _skip_repo_and_retry(win)
    elif win._warn_remedy == "keys":
        _fix_keys_and_retry(win)
    elif win._warn_repo_dup:
        win.open_repos()
    elif win._warn_snapshots:
        rollback.thin_snapshots(win)
    elif win._warn_dismiss:
        win.warn_banner.setVisible(False)
    else:
        win._show_log()


def _confirm_key_import(win) -> bool:
    """Warn about the trust decision before importing a repository signing key,
    and return whether the user approved."""
    box = QMessageBox(win)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(QCoreApplication.translate(
        "banners",
        "Import the source's signing key?"))
    box.setText(QCoreApplication.translate(
        "banners",
        "Import the new signing key and retry the update?"))
    box.setInformativeText(
        QCoreApplication.translate(
            "banners",
            "A source's signing key has changed or expired, which is why "
            "the update was refused.\n\nTo continue, OneUp will import the "
            "source's new key and run the update again. Importing a key "
            "means trusting it — only do this for sources you set up and "
            "trust. A key you don't recognise could let unverified software "
            "be installed on your computer."))
    box.setStandardButtons(QMessageBox.Cancel | QMessageBox.Ok)
    box.button(QMessageBox.Ok).setText(QCoreApplication.translate("banners", "Import && retry"))
    box.setDefaultButton(QMessageBox.Cancel)
    # Centre over the main window once laid out (mirrors show_about).
    QTimer.singleShot(0, lambda: win._center_child(box))
    return box.exec() == QMessageBox.Ok


def _steps_to_retry(win) -> list[str]:
    """The steps a remedy re-runs. The `system` step is the one that reads signed
    repositories and so the one a repository remedy is about, if none is recorded."""
    return list(win._failed_steps) or ["system"]


def _fix_keys_and_retry(win):
    """Re-run the failed update with signing-key import enabled, after the user
    confirms the trust decision."""
    if not _confirm_key_import(win):
        return
    steps = _steps_to_retry(win)
    run._launch(win, steps, check=False, import_keys=True)


def repo_display_names(aliases: list[str]) -> list[str]:
    """Each repo alias as its human-readable name, for the banner text, or the raw
    alias where it can't be found (repo removed, zypper unavailable, …). All in one
    call: `read_repos` runs zypper on the window's thread (ONEUP-0554)."""
    names = {r.get("alias"): r.get("name") for r in repos.read_repos()}
    return [names.get(alias) or alias for alias in aliases]


def _skip_repo_and_retry(win):
    """Re-run the failed steps with the flagged source(s) set aside for this run
    only — the engine re-enables them on exit (--skip-repo, in oneup/engine/repos.py)."""
    aliases = list(win._remedy_skips)
    if not aliases:
        return
    steps = _steps_to_retry(win)
    run._launch(win, steps, check=False, skip_repos=aliases)


def _service_units(win) -> list[str]:
    r"""The `@@SERVICES@@` payload, filtered to names safe to hand to `systemctl`.

    Shared by the banner and the button deliberately. ONEUP-0110 was invisible for
    months because the banner was drawn from the RAW marker while the handler acted
    on a filtered copy, so the two could disagree with nothing on screen to show it.

    A spliced token (a leading-dash option, a path) must never reach a root
    `systemctl` as an argument — the same guard shape as the snapshot id in
    rollback(). The name is matched WITHOUT requiring a ".service" suffix, because
    `zypper ps -sss` does not print one: libzypp captures the unit name from the
    cgroup path with (.*)\.service, so what reaches us is bare — "sshd", "dbus",
    "user@1000". Requiring the suffix emptied this list on every real run and the
    button silently did nothing (ONEUP-0110). `systemctl` resolves a bare name to
    the .service unit itself, which is why the engine's own advice works.
    """
    return [s for s in win._services.split()
            if not s.startswith("-")
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9:@._-]*", s)]


def _confirm_reboot(win, title: str, body: str):
    """Ask, and restart the machine on yes — the one place the window reboots.
    No is the default, so Enter never reboots (ONEUP-0183)."""
    if QMessageBox.question(win, title, body, QMessageBox.Yes | QMessageBox.No,
                            QMessageBox.No) == QMessageBox.Yes:
        _start_reboot(win)


def _not_started(program: str) -> str:
    """What a program that never started is reported as: it prints nothing, so the
    words are ours."""
    return QCoreApplication.translate(
        "banners", "{program} could not be started.").format(program=program)


def _failure_detail(output: str, code: int | None) -> str:
    """Why a restart command failed, for the box: the tail of its own output, which
    is data shown as it came, or its exit code when it printed nothing. No code means
    it crashed (`rollback.exit_code`)."""
    if tail := output.strip()[-600:]:
        return tail
    if code is None:
        return QCoreApplication.translate(
            "banners", "The restart command stopped before it finished.")
    return QCoreApplication.translate("banners", "exit code {code}").format(code=code)


def _start_reboot(win) -> None:
    """Run `systemctl reboot` attached, so a refusal is reported (ONEUP-0403). Started
    detached, a logind or polkit refusal left a user who said Yes with nothing — the
    pattern ONEUP-0229 fixed for the service restart. The one place it starts: the suite
    replaces this, so no test reboots the machine."""
    p = QProcess(win)
    p.setProcessChannelMode(QProcess.MergedChannels)
    p.finished.connect(lambda code, status, p=p: _on_reboot_finished(
        win, rollback.exit_code(code, status), bytes(p.readAll()).decode(errors="replace")))
    p.errorOccurred.connect(lambda err: err == QProcess.FailedToStart
                            and _on_reboot_finished(win, -1, _not_started("systemctl")))
    win._reboot_proc = p    # never read: held besides its parent, as every process here is
    p.start("systemctl", ["reboot"])


def _on_reboot_finished(win, code: int | None, output: str) -> None:
    """Say why a restart did not happen. A zero exit says nothing: the session is ending."""
    if code == 0:
        return
    detail = _failure_detail(output, code)
    QMessageBox.warning(
        win, QCoreApplication.translate("banners", "Could not restart"),
        QCoreApplication.translate(
            "banners", "The computer could not be restarted:\n\n{detail}").format(detail=detail))


def restart_now(win):
    _confirm_reboot(win, QCoreApplication.translate("banners", "Restart now?"),
                         QCoreApplication.translate(
                             "banners",
                             "Save your work first. Restart the computer now?"))


def _paragraphs(*texts: str) -> str:
    """Whole translated paragraphs, one under another, the empty ones left out."""
    return "\n\n".join(t for t in texts if t)


def restart_services(win):
    svcs = _service_units(win)
    if not svcs:
        return
    # Never restart a service that would end the session (ONEUP-0111).
    safe, critical = split_session_critical(svcs)
    # Nor one that is not running (ONEUP-0427): `_running` says why. Each name is a
    # .service unit, written out: the name check also accepts "reboot.target", and
    # `systemctl restart reboot.target` reboots the machine (ONEUP-0401).
    # "reboot.target.service" names no unit.
    units = {s: s if s.endswith(".service") else f"{s}.service" for s in safe}
    running = _running(list(units.values())) if safe else []
    if running is None:
        QMessageBox.warning(
            win, QCoreApplication.translate("banners", "Could not restart services"),
            QCoreApplication.translate(
                "banners",
                "OneUp could not check which of these services are running, so it "
                "restarted none of them. Restarting the computer picks up the new "
                "libraries."))
        return
    to_restart = [s for s in safe if units[s] in running]
    stopped = [s for s in safe if units[s] not in running]
    if not to_restart and not critical:
        # Said, not silent: a button that does nothing is ONEUP-0110's shape.
        QMessageBox.information(
            win, QCoreApplication.translate("banners", "Nothing to restart"),
            QCoreApplication.translate(
                "banners",
                "None of these services is running any more, so nothing needs "
                "restarting."))
        win.services_banner.setVisible(False)
        return
    # The banner named them, so the box says why they are not in its list (ONEUP-0517).
    left_out = QCoreApplication.translate(
        "banners", "These are no longer running, so they will be left alone:\n\n{names}"
        ).format(names=i18n.join_names(stopped)) if stopped else ""
    if not to_restart:
        # ONEUP-0115: where the advice is a reboot, OFFER the reboot. on_finished shows
        # the reboot banner in this state, so reaching here means something went round it.
        offer = QCoreApplication.translate(
            "banners",
            "Everything that needs restarting is part of what runs your desktop "
            "session, so restarting it here would break or end that session:\n\n"
            "{names}\n\nRestarting the computer is the clean way to pick up the new "
            "libraries. Save your work first. Restart now?").format(
                names=i18n.join_names(critical))
        _confirm_reboot(win,
            QCoreApplication.translate("banners", "Restart the computer?"),
            _paragraphs(left_out, offer))
        return
    if critical:
        body = QCoreApplication.translate(
            "banners",
            "These will be restarted now:\n\n{names}\n\nThese need a restart of the "
            "computer instead, because restarting them here would break or end your "
            "desktop session:\n\n{critical}\n\nThe Restart now button above will do "
            "that when you are ready.").format(names=i18n.join_names(to_restart),
                                                 critical=i18n.join_names(critical))
    else:
        body = QCoreApplication.translate(
            "banners", "These will be restarted now:\n\n{names}").format(
                names=i18n.join_names(to_restart))
    body = _paragraphs(body, left_out)
    title = QCoreApplication.translate("banners", "Restart services?")
    if QMessageBox.question(win, title, body, QMessageBox.Yes | QMessageBox.No,
                            QMessageBox.No) == QMessageBox.Yes:   # Enter = No (ONEUP-0183)
        names = [units[s] for s in to_restart]
        if auth.service_route() and paths.engine_available():
            # The system service restarts them without a password where updates need
            # none (ONEUP-0459), and refuses any unit this guard would have removed.
            if not paths.log_dir_ready(win):
                return                  # it has said why; nothing was started
            argv = paths.engine_argv(f"--restart-services={','.join(names)}",
                                     f"--log={paths.new_log('restart')}")
            _start_service_restart(win, argv[0], argv[1:], names)
        else:
            _start_service_restart(win, "pkexec", ["systemctl", "restart", *names], names)
        # Hidden while it runs, and shown again only if the restart fails, so a failed
        # one can be retried. Anything still needing a reboot is carried by the reboot
        # banner, which on_finished has already shown.
        win.services_banner.setVisible(False)


def _start_service_restart(win, prog: str, args: list[str], units: list[str]) -> None:
    """Run `prog args` attached, so its result can be reported (ONEUP-0229): started
    detached, the user was never told whether it worked. `units` are the names the
    report lists. The one place it starts: the suite replaces this, so no test
    launches a real pkexec."""
    p = QProcess(win)
    p.setProcessChannelMode(QProcess.MergedChannels)
    p.finished.connect(lambda code, status, p=p: _on_services_restarted(
        win, rollback.exit_code(code, status), bytes(p.readAll()).decode(errors="replace"), units,
        pkexec=prog == "pkexec"))
    p.errorOccurred.connect(lambda err: err == QProcess.FailedToStart
                            and _on_services_restarted(
                                win, -1, _not_started(prog), units))
    win._restart_proc = p
    p.start(prog, args)


def _on_services_restarted(win, code: int | None, output: str, units: list[str], *,
                           pkexec: bool = True) -> None:
    """Say how the restart went, in a box the user closes with OK (ONEUP-0229, the
    user's choice 2026-10-02). pkexec exits 126 when its password prompt is dismissed
    and 127 when authorisation fails or pkexec itself errs (pkexec(1)); any other
    non-zero status is systemctl's own failure, and its output is the reason. The
    engine (`pkexec` false) gives no such codes: its output says why."""
    names = i18n.join_names(units)
    if code == 0:
        QMessageBox.information(
            win, QCoreApplication.translate("banners", "Services restarted"),
            QCoreApplication.translate(
                "banners", "These services were restarted:\n\n{names}").format(names=names))
        return
    if pkexec and code == 126:
        reason = QCoreApplication.translate(
            "banners", "The password prompt was closed, so nothing was restarted.")
    elif pkexec and code == 127:
        reason = QCoreApplication.translate(
            "banners", "Permission to restart them was refused, or could not be asked for.")
    else:
        reason = QCoreApplication.translate(
            "banners", "The restart failed:\n\n{detail}").format(
                detail=_failure_detail(output, code))
    win.services_banner.setVisible(True)
    QMessageBox.warning(
        win, QCoreApplication.translate("banners", "Services not restarted"),
        QCoreApplication.translate(
            "banners", "{reason}\n\nServices: {names}").format(reason=reason, names=names))


