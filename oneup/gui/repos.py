"""Reading and editing the machine's software sources.

Listing is read-only; applying the changes needs one admin (pkexec) prompt, and
`alias_ok` is the guard on the alias that reaches it — the guard and the
command it protects stay in one module on purpose
(`docs/standards/security.md` §9.4).
"""
from __future__ import annotations

import re
import shutil
import subprocess
from collections import Counter

from PySide6.QtCore import QByteArray, QCoreApplication, QProcess, QSettings, Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import package_details
from .placement import center_on_parent
from .rollback import exit_code
from .settings_dialog import button_strip
from .theme import card_inside
from .toggle_switch import ToggleSwitch

# --- repository listing / management ---------------------------------------
# Repo aliases are the identifiers passed to a root `zypper modifyrepo/removerepo`;
# validate them against this before they reach a shell (defence in depth, mirroring
# the rollback snapshot-id and service-name guards).
ALIAS_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9:@._+-]*")


def alias_ok(alias: str) -> bool:
    """May `alias` reach the root zypper command? It must match `ALIAS_RE` and not be
    all digits: zypper also reads a repository argument as its list number, so "2"
    could change a different repository (ONEUP-0427)."""
    return bool(ALIAS_RE.fullmatch(alias)) and not alias.isdecimal()


def _parse_repos(text: str) -> list[dict]:
    """Parse `zypper lr -u` table output into [{alias, name, enabled, url}].
    Rows look like '# | Alias | Name | Enabled | GPG Check | Refresh | URI'; the
    header, separator, and the priority preamble are skipped (their first column
    isn't a number). The columns after Name are read from the right, so a '|' inside
    a name stays in the name."""
    repos = []
    for line in text.splitlines():
        if line.count("|") < 6:
            continue
        num, alias, rest = (c.strip() for c in line.split("|", 2))
        name, enabled, _gpg, _refresh, url = (c.strip() for c in rest.rsplit("|", 4))
        if not num.isdecimal():
            continue
        repos.append({
            "alias": alias,
            "name": name or alias,
            "enabled": enabled[:1].lower() == "y",
            "url": url,
        })
    return repos


_ZYPP_LOCKED = 7        # zypper(8), EXIT CODES: another program holds the package lock


def _repo_purpose(repo: dict) -> str:
    """A one-line, plain-English guess at what a repository is for. openSUSE repos
    carry no description field, so this maps well-known naming patterns (alias / name
    / URL); an unrecognised repo falls back to a generic line. Order matters — the
    narrower patterns (debug, source) come before the broad ones (oss)."""
    hay = f"{repo['alias']} {repo['name']} {repo['url']}".lower()
    if "debug" in hay:
        return QCoreApplication.translate(
            "repos", "Debug symbols — for diagnosing crashes. Usually left off.")
    if "source" in hay or "/src" in hay:
        return QCoreApplication.translate(
            "repos", "Source-code packages — for building software yourself. Usually left off.")
    if "packman" in hay:
        return QCoreApplication.translate(
            "repos", "Packman — extra multimedia codecs and media apps.")
    if "nvidia" in hay:
        return QCoreApplication.translate("repos", "NVIDIA graphics drivers.")
    if "packages.microsoft.com" in hay or "vscode" in hay:
        return QCoreApplication.translate("repos", "Microsoft — e.g. Visual Studio Code.")
    if "dl.google.com" in hay or "google-chrome" in hay:
        return QCoreApplication.translate("repos", "Google Chrome browser.")
    if "brave" in hay:
        return QCoreApplication.translate("repos", "Brave browser.")
    if "non-oss" in hay or "nonoss" in hay:
        return QCoreApplication.translate(
            "repos", "Non-open-source packages — some drivers, firmware and codecs.")
    if "home:" in hay or "/repositories/" in hay:
        return QCoreApplication.translate(
            "repos", "Community package repository (openSUSE Build Service).")
    if "update" in hay and "suse" in hay:       # anyone's source can be called "updates"
        return QCoreApplication.translate("repos", "Official security and bug-fix updates.")
    if re.search(r"\boss\b", hay) or "repo-main" in hay or "-main" in hay:
        return QCoreApplication.translate("repos", "Main openSUSE package collection.")
    return QCoreApplication.translate("repos", "Software package repository.")


def read_repos() -> list[dict]:
    """Read the system's repositories (read-only — no root needed)."""
    if not shutil.which("zypper"):
        return []
    try:
        out = subprocess.run(
            ["zypper", "--non-interactive", "lr", "-u"],  # noqa: S607 — fixed argv.
            capture_output=True, text=True, errors="replace", timeout=15,
            env=package_details.text_locale_env(),  # pin the 'Yes'/'No' + column text
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return _parse_repos(out)


class RepoManagerDialog(QDialog):
    """Turn repositories on/off, and remove ones whose URL duplicates another's.
    Listing is read-only; applying the changes needs one admin (pkexec) prompt."""

    def __init__(self, parent, repos: list[dict]):
        super().__init__(parent)
        self.setWindowTitle(QCoreApplication.translate("repos", "Repositories"))
        self.setMinimumWidth(720)   # wide enough that repo URLs aren't cut off
        self._rows: list[dict] = []   # {repo, switch, remove(bool), frame, rm}
        self._repos = repos           # the state the rows were built from
        self._proc: QProcess | None = None

        # Remember the size the user last left this dialog at (position is always
        # re-centred over the main window in showEvent).
        self._settings = QSettings("OneUp", "OneUp")
        geo = self._settings.value("repos_geometry")
        # A corrupt or hand-edited value must not stop the dialog opening (ONEUP-0184).
        if not (isinstance(geo, QByteArray) and self.restoreGeometry(geo)):
            self.resize(780, 560)

        root = QVBoxLayout(self)
        intro = QLabel(
            QCoreApplication.translate(
                "repos",
                "Turn repositories on or off. ⚠ marks a URL used by more than one "
                "repository — a common cause of update conflicts; you can remove "
                "the extra copy. Nothing changes until you press Apply."))
        intro.setWordWrap(True)
        root.addWidget(intro)

        scroll = QScrollArea()
        # Named as well as described (ONEUP-0076): the focus cue is keyed to
        # object names, and an unnamed OneUp-built focusable widget is a widget
        # the sweep fails rather than one it excuses.
        scroll.setObjectName("RepoScroll")
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(280)
        scroll.setAccessibleName(QCoreApplication.translate("repos", "Repository list"))
        # Named `repo_scroll`, not `scroll`: a plain `self.scroll` shadows the
        # inherited QWidget.scroll(dx, dy), so any later call to it would raise
        # TypeError.
        self.repo_scroll = scroll
        self._populate(repos)
        root.addWidget(scroll, 1)

        self.apply_btn = QPushButton(QCoreApplication.translate("repos", "Apply changes"))
        self.apply_btn.setObjectName("RunBtn")
        self.apply_btn.clicked.connect(self._apply)
        self.close_btn = QPushButton(QCoreApplication.translate("repos", "Close"))
        self.close_btn.setObjectName("GhostBtn")
        self.close_btn.clicked.connect(self.reject)
        root.addWidget(button_strip(self.apply_btn, self.close_btn))

    def _populate(self, repos: list[dict]):
        """(Re)build one row per repository — at open, and after a failed apply so
        the rows show the machine's real state rather than what was asked for."""
        self._repos = repos
        self._rows = []
        # A URL used by more than one repository is the duplicate we can clean up.
        url_counts = Counter(r["url"] for r in repos if r["url"])
        inner = QWidget()
        lst = QVBoxLayout(inner)
        lst.setSpacing(6)
        for repo in repos:
            is_dup = bool(repo["url"]) and url_counts[repo["url"]] > 1
            lst.addWidget(self._make_row(repo, is_dup))
        lst.addStretch(1)
        self.repo_scroll.setWidget(inner)   # takes ownership and deletes the old list

    def _make_row(self, repo: dict, is_dup: bool) -> QFrame:
        fr = QFrame()
        fr.setObjectName("RowBorder")
        lay = QHBoxLayout(card_inside(fr))
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(10)

        text = QVBoxLayout()
        text.setSpacing(1)
        name = QLabel(QCoreApplication.translate("repos", "⚠  {name}").format(name=repo["name"])
                      if is_dup else repo["name"])
        name.setObjectName("TaskName")
        # A plain-English line describing what the repo is for, then its URL (dim).
        purpose = QLabel(_repo_purpose(repo))
        purpose.setWordWrap(True)
        url = QLabel(repo["url"])
        url.setObjectName("TaskDesc")
        url.setWordWrap(True)
        # Names and URLs come from the machine's repository files: shown as typed, never
        # as rich text (ONEUP-0396). The purpose line quotes none of them today.
        for label in (name, purpose, url):
            label.setTextFormat(Qt.TextFormat.PlainText)
        text.addWidget(name)
        text.addWidget(purpose)
        text.addWidget(url)
        lay.addLayout(text, 1)

        entry: dict = {"repo": repo, "remove": False, "frame": fr, "rm": None}
        if is_dup:
            rm = QPushButton(QCoreApplication.translate("repos", "Remove"))
            entry["rm"] = rm
            rm.setObjectName("LinkBtn")
            rm.setCursor(Qt.PointingHandCursor)
            rm.clicked.connect(lambda _=False, e=entry: self._mark_removed(e))
            lay.addWidget(rm, 0)
        switch = ToggleSwitch()
        switch.setChecked(repo["enabled"])
        # Named, but NOT with the on/off state baked in ("… — enabled" would
        # announce "enabled" for a disabled repo). Qt reports checked state itself.
        switch.setAccessibleName(QCoreApplication.translate(
            "repos",
            "{value} — include this repository").format(value=repo['name']))
        lay.addWidget(switch, 0, Qt.AlignVCenter)
        entry["switch"] = switch
        self._rows.append(entry)
        return fr

    def _mark_removed(self, entry: dict):
        url = entry["repo"]["url"]
        kept = [e for e in self._rows
                if e["repo"]["url"] == url and not e["remove"] and e is not entry]
        if not kept:
            return   # ONEUP-0157: the last copy of a URL is never removable
        entry["remove"] = True
        entry["frame"].setEnabled(False)   # grey it out; excluded from the toggle diff
        if len(kept) == 1 and kept[0]["rm"] is not None:
            kept[0]["rm"].setEnabled(False)   # keep one copy: no Remove on the last

    def _build_apply_command(self) -> list[str] | None:
        """The single pkexec command that applies every change, [] if there's
        nothing to do, or None if an alias fails validation (so it never reaches a
        root command). The aliases are arguments the script names as `${1}`, `${2}`…,
        so the shell never reads one as its own text."""
        enable, disable, remove = [], [], []
        for e in self._rows:
            alias = e["repo"]["alias"]
            if e["remove"]:
                remove.append(alias)
            elif e["switch"].isChecked() != e["repo"]["enabled"]:
                (enable if e["switch"].isChecked() else disable).append(alias)
        changes = enable + disable + remove
        if not changes:
            return []
        if not all(alias_ok(a) for a in changes):
            return None
        steps, args = [], []
        for action, aliases in (("modifyrepo --disable", disable),
                                ("modifyrepo --enable", enable), ("removerepo", remove)):
            if aliases:
                first = len(args) + 1
                slots = " ".join(f'"${{{n}}}"' for n in range(first, first + len(aliases)))
                steps.append(f"zypper --non-interactive {action} {slots}")
                args += aliases
        return ["pkexec", "sh", "-c", " && ".join(steps), "sh", *args]

    def _apply(self):
        cmd = self._build_apply_command()
        if cmd == []:
            self.accept()
            return
        if cmd is None:
            QMessageBox.warning(self, QCoreApplication.translate("repos", "Repositories"),
                                QCoreApplication.translate(
                                    "repos",
                                    "A repository name looked unsafe — nothing was changed."))
            return
        if "removerepo" in cmd[3]:
            question = QCoreApplication.translate(
                "repos",
                "OneUp will apply your repository changes. This needs "
                "administrator rights. OneUp can't put back a repository you "
                "remove.\n\nApply now?")
        else:
            question = QCoreApplication.translate(
                "repos",
                "OneUp will apply your repository changes. This needs "
                "administrator rights and is reversible.\n\nApply now?")
        if QMessageBox.question(
                self, QCoreApplication.translate("repos", "Apply repository changes"),
                question,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.apply_btn.setEnabled(False)
        self._proc = QProcess(self)
        self._proc.finished.connect(self._on_applied)
        self._proc.errorOccurred.connect(
            lambda err: err == QProcess.FailedToStart and self._on_apply_not_started())
        self._proc.start(cmd[0], cmd[1:])

    def _on_apply_not_started(self):
        """pkexec could not start, so nothing ran and `finished` never comes. Give the
        button back and say so, rather than leave it greyed out (ONEUP-0183)."""
        QMessageBox.warning(self, QCoreApplication.translate("repos", "Repositories"),
                            QCoreApplication.translate(
                                "repos",
                                "Nothing was changed — the administrator prompt (pkexec) "
                                "could not be started."))
        self.apply_btn.setEnabled(True)

    def _on_applied(self, code: int, status):
        if exit_code(code, status) == 0:
            QMessageBox.information(self, QCoreApplication.translate(
                "repos", "Repositories"), QCoreApplication.translate(
                "repos",
                "Repository changes applied."))
            self.accept()
            return
        # ONEUP-0157: the sub-commands run in sequence, so a failure part-way leaves
        # some changes made. Re-read the machine rather than guess, and say which.
        before = {r["alias"]: r["enabled"] for r in self._repos}
        now_repos = read_repos()
        if not now_repos:
            text = QCoreApplication.translate(
                "repos",
                "Couldn't apply every change, and couldn't re-read the repositories "
                "to check what did change. Close and reopen this window to see.")
        else:
            now = {r["alias"]: r["enabled"] for r in now_repos}
            if now != before:
                text = QCoreApplication.translate(
                    "repos",
                    "Some of the changes were applied and some weren't. The list "
                    "now shows each repository as it actually is.")
            elif code in (126, 127):   # pkexec: prompt dismissed, or not authorised
                text = QCoreApplication.translate(
                    "repos",
                    "Nothing was changed — the administrator prompt was cancelled or refused.")
            elif exit_code(code, status) == _ZYPP_LOCKED:
                text = QCoreApplication.translate(
                    "repos",
                    "Nothing was changed — another program is using the package system. "
                    "Try again when it has finished.")
            else:
                text = QCoreApplication.translate(
                    "repos", "Nothing was changed — the repository commands failed.")
            self._populate(now_repos)
        QMessageBox.warning(self, QCoreApplication.translate("repos", "Repositories"), text)
        self.apply_btn.setEnabled(True)

    def showEvent(self, event):
        # Centre over the main window each time it opens (size is restored from
        # settings; only the position is re-centred).
        super().showEvent(event)
        center_on_parent(self)

    def done(self, result: int):
        # done() is the funnel for Apply, Close and the title-bar close — persist
        # the size on the way out.
        self._settings.setValue("repos_geometry", self.saveGeometry())
        super().done(result)
