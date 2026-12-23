"""Your themes: importing, saving and removing the user's own colour themes.

`docs/specs/ONEUP-0586-custom-themes.md` §4.5 to §4.9. `theme_file` owns the file and the
folder; this module owns what the user sees, which is why the words for each colour pair
and each refusal are here. Everything it shows is painted in a built-in theme
(`theme.readable`), because a question about a theme that cannot be read must not be asked
in it.
"""
from __future__ import annotations

import itertools
import math
import os
from pathlib import Path

import shiboken6
from PySide6.QtCore import (
    QT_TRANSLATE_NOOP,
    QCoreApplication,
    QSettings,
    QStandardPaths,
    Qt,
    QUrl,
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import REPO_SLUG
from . import contrast, paths, theme, theme_file
from .placement import center_on_parent
from .settings_dialog import RowsScroll, button_strip
from .theme import card_inside

GUIDE_URL = f"https://github.com/{REPO_SLUG}/blob/main/docs/making-a-theme.md"
_IGNORED_SHOWN = 10        # names the note lists before it stops


# --- the words -------------------------------------------------------------

# What each measured foreground is, to start a line with. Marked here for the catalogue
# and translated where it is shown, since no language is loaded yet when this is read.
FOREGROUNDS: dict[str, str] = {
    "header": QT_TRANSLATE_NOOP("theme_manager", "Headings"),
    "tag": QT_TRANSLATE_NOOP("theme_manager", "The quiet line under a heading"),
    "tname": QT_TRANSLATE_NOOP("theme_manager", "Row names and ordinary labels"),
    "tdesc": QT_TRANSLATE_NOOP("theme_manager", "A row's description"),
    "badgefg": QT_TRANSLATE_NOOP("theme_manager", "The badge's text"),
    "logfg": QT_TRANSLATE_NOOP("theme_manager", "The log's text"),
    "status": QT_TRANSLATE_NOOP("theme_manager", "The status line"),
    "lastrun": QT_TRANSLATE_NOOP("theme_manager", "The “Last run” line"),
    "ghostfg": QT_TRANSLATE_NOOP("theme_manager", "An outlined button's text"),
    "ghosthov": QT_TRANSLATE_NOOP("theme_manager", "The highlight"),
    "amber": QT_TRANSLATE_NOOP("theme_manager", "Warning text"),
    "tipfg": QT_TRANSLATE_NOOP("theme_manager", "A tooltip's text"),
    "btnfg": QT_TRANSLATE_NOOP("theme_manager", "A filled button's text"),
    "linkfg": QT_TRANSLATE_NOOP("theme_manager", "A text button"),
    "linkhov": QT_TRANSLATE_NOOP("theme_manager", "A text button under the mouse"),
    "tabink": QT_TRANSLATE_NOOP("theme_manager", "The current tab's text"),
    "switchon": QT_TRANSLATE_NOOP("theme_manager", "A switch that is on"),
    "switchoff": QT_TRANSLATE_NOOP("theme_manager", "A switch that is off"),
    "switchtrackrim": QT_TRANSLATE_NOOP("theme_manager", "A switch's outline"),
    "switchknobrim": QT_TRANSLATE_NOOP("theme_manager", "A switch knob's outline"),
    "trayattn": QT_TRANSLATE_NOOP("theme_manager", "The tray icon's alert disc"),
    "trayidle": QT_TRANSLATE_NOOP("theme_manager", "The tray icon's plain disc"),
    "trayrim": QT_TRANSLATE_NOOP("theme_manager", "The tray disc's outline"),
    "traymark": QT_TRANSLATE_NOOP("theme_manager", "The tray disc's symbol"),
    "ghostbd": QT_TRANSLATE_NOOP("theme_manager", "An outlined button's border"),
    "warnghostbd": QT_TRANSLATE_NOOP("theme_manager", "A button's border in the warning banner"),
    "dangerbd": QT_TRANSLATE_NOOP("theme_manager", "The restart banner's outline"),
    "progfill": QT_TRANSLATE_NOOP("theme_manager", "The progress bar"),
    "accentfocusink": QT_TRANSLATE_NOOP(
        "theme_manager", "The main button's text while it has the keyboard"),
    "dangerfocusink": QT_TRANSLATE_NOOP(
        "theme_manager", "The danger button's text while it has the keyboard"),
}

# And what each measured background is, to follow "on".
GROUNDS: dict[str, str] = {
    "win": QT_TRANSLATE_NOOP("theme_manager", "the window"),
    "card": QT_TRANSLATE_NOOP("theme_manager", "the main panel"),
    "rowcard": QT_TRANSLATE_NOOP("theme_manager", "a row"),
    "rowhov": QT_TRANSLATE_NOOP("theme_manager", "a row under the mouse"),
    "logbg": QT_TRANSLATE_NOOP("theme_manager", "the log"),
    "badgebg": QT_TRANSLATE_NOOP("theme_manager", "the badge"),
    "tip": QT_TRANSLATE_NOOP("theme_manager", "the tooltip"),
    "btn_accent_stops": QT_TRANSLATE_NOOP("theme_manager", "the main button"),
    "btn_accent_hov_stops": QT_TRANSLATE_NOOP("theme_manager", "the main button under the mouse"),
    "btn_accent_press_stops": QT_TRANSLATE_NOOP("theme_manager", "the main button while pressed"),
    "btn_danger_stops": QT_TRANSLATE_NOOP("theme_manager", "the danger button"),
    "btn_danger_hov_stops": QT_TRANSLATE_NOOP("theme_manager", "the danger button under the mouse"),
    "ghosthov": QT_TRANSLATE_NOOP("theme_manager", "the highlight"),
    "switchon": QT_TRANSLATE_NOOP("theme_manager", "the switch's “on” track"),
    "switchoff": QT_TRANSLATE_NOOP("theme_manager", "the switch's “off” track"),
    "switchmark": QT_TRANSLATE_NOOP("theme_manager", "the switch's symbol"),
    "switchknob": QT_TRANSLATE_NOOP("theme_manager", "the switch's knob"),
    "trayattn": QT_TRANSLATE_NOOP("theme_manager", "the tray's alert disc"),
    "trayidle": QT_TRANSLATE_NOOP("theme_manager", "the tray's plain disc"),
    "progbg": QT_TRANSLATE_NOOP("theme_manager", "the bar's empty part"),
    contrast.WARN_GROUND: QT_TRANSLATE_NOOP("theme_manager", "the warning banner"),
    contrast.INFO_GROUND: QT_TRANSLATE_NOOP("theme_manager", "the information banner"),
    contrast.DANGER_GROUND: QT_TRANSLATE_NOOP("theme_manager", "the restart banner"),
    "accentfocus": QT_TRANSLATE_NOOP("theme_manager", "the main button while it has the keyboard"),
    "dangerfocus": QT_TRANSLATE_NOOP(
        "theme_manager", "the danger button while it has the keyboard"),
}

# The file's names behind each palette key, and behind what is worked out from one. A
# banner's ground is its tint laid thinly over the panel, so the panel comes first.
_FILE_NAMES = {key: (colour.name,) for colour in theme_file.COLOURS for key in colour.keys} | {
    "tabink": ("highlight",),
    "warnghostbd": ("button_border",),
    "accentfocusink": ("main_button",),
    "accentfocus": ("main_button",),
    "dangerfocusink": ("danger_button",),
    "dangerfocus": ("danger_button",),
    contrast.WARN_GROUND: ("card", "warning_tint"),
    contrast.INFO_GROUND: ("card", "information_tint"),
    contrast.DANGER_GROUND: ("card", "danger_tint"),
}


def _ratio(value: float) -> str:
    """Rounded DOWN, so a near miss never reads as a pass."""
    return f"{math.floor(value * 100) / 100:.2f}"


def shortfall_line(row: dict) -> str:
    """One pair that is hard to read, and the colours in the file that decide it."""
    names = _FILE_NAMES[row["fg"]]
    # High contrast paints its own window and panel, which no theme file sets.
    if not (row["high_contrast"] and row["bg"] in ("win", "card")):
        names = dict.fromkeys(names + _FILE_NAMES[row["bg"]])
    words = dict(what=QCoreApplication.translate("theme_manager", FOREGROUNDS[row["fg"]]),
                 ground=QCoreApplication.translate("theme_manager", GROUNDS[row["bg"]]),
                 ratio=_ratio(row["ratio"]), floor=f"{row['floor']:g}", names=", ".join(names))
    if row["high_contrast"]:
        return QCoreApplication.translate(
            "theme_manager", "{what} on {ground}, in high contrast: {ratio} to 1, needs "
            "{floor} to 1 ({names})").format(**words)
    return QCoreApplication.translate(
        "theme_manager", "{what} on {ground}: {ratio} to 1, needs {floor} to 1 "
        "({names})").format(**words)


def focus_refusal(error: theme.FocusDerivationError) -> str:
    """Why a theme in which the keyboard's place cannot be shown is refused, and what to
    change. The labels are the ones the derivation passes; an unknown one still says so."""
    if error.label == "rowfocus":
        return QCoreApplication.translate(
            "theme_manager", "OneUp could not show which button in a row has the keyboard: "
            "no colour stands out from both “row” and “row_hover”. Make those two colours "
            "closer to each other.")
    if error.label in ("switchfocuson", "switchfocusoff"):
        track = "switch_on" if error.label == "switchfocuson" else "switch_off"
        return QCoreApplication.translate(
            "theme_manager", "OneUp could not show which switch has the keyboard: no colour "
            "stands out from “{track}”, “switch_symbol” and “switch_knob” together. Make "
            "“{track}” lighter or darker, and “switch_symbol” and “switch_knob” closer to "
            "each other.").format(track=track)
    if error.label in ("accentfocus", "dangerfocus"):
        button = "main_button" if error.label == "accentfocus" else "danger_button"
        return QCoreApplication.translate(
            "theme_manager", "OneUp could not show when a filled button has the keyboard: "
            "no change stands out along the whole of “{button}”. Make its two colours closer "
            "to each other, or both darker or both lighter.").format(button=button)
    return QCoreApplication.translate(
        "theme_manager", "OneUp could not show where the keyboard is with these colours: "
        "{reason}").format(reason=error)


def ignored_note(ignored: tuple[str, ...]) -> str:
    """What the picker says about names in the file that OneUp does not know."""
    if not ignored:
        return ""
    names = ", ".join(ignored[:_IGNORED_SHOWN]) + ("…" if len(ignored) > _IGNORED_SHOWN else "")
    return QCoreApplication.translate(
        "theme_manager", "OneUp does not know these names in the theme file, so it left them "
        "out: {names}").format(names=names)


def _question(file: theme_file.ThemeFile, short: list[dict]) -> str:
    """What an import asks about, as paragraphs. "" when there is nothing to ask."""
    parts = []
    if os.path.lexists(theme_file.path_of(file.id)):    # never raises, as exists() can
        parts.append(QCoreApplication.translate(
            "theme_manager", "This replaces the theme you already have with this name."))
    if short:
        parts.append(QCoreApplication.translate(
            "theme_manager", "These colours are hard to tell apart. Each line gives the "
            "contrast, the contrast OneUp's own themes keep to, and the names to change in "
            "the file:"))
        parts.append("\n".join(map(shortfall_line, short)))
        parts.append(QCoreApplication.translate(
            "theme_manager", "If you cannot read the window afterwards, press Ctrl+Shift+T to "
            "go back to Follow system."))
    return "\n\n".join(parts)


# --- the dialogs -----------------------------------------------------------

class ThemeReport(QDialog):
    """A question or a message about a theme, with room for a long list.

    A message box cannot hold one: a theme of a single colour has dozens of pairs to
    name. With `accept` it asks, and Enter and Escape both choose Cancel; without, it
    tells, with only Close."""

    def __init__(self, parent, heading: str, text: str = "", accept: str = ""):
        super().__init__(parent)
        self.setWindowTitle(QCoreApplication.translate("theme_manager", "Colour theme"))
        self.setMinimumWidth(520)
        # Read by a screen reader as the dialog opens, since focus lands on a button.
        self.setAccessibleDescription(heading)
        root = QVBoxLayout(self)
        title = QLabel(heading)
        title.setTextFormat(Qt.TextFormat.PlainText)      # it may hold the theme's name
        title.setWordWrap(True)
        root.addWidget(title)

        self.text = QPlainTextEdit(text)
        self.text.setObjectName("ThemeReport")
        self.text.setReadOnly(True)
        self.text.setTabChangesFocus(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                          | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.text.setAccessibleName(QCoreApplication.translate("theme_manager", "Details"))
        self.text.setMinimumHeight(180)
        self.text.setVisible(bool(text))
        root.addWidget(self.text, 1)

        self.accept_btn = QPushButton(accept)
        self.accept_btn.setObjectName("GhostBtn")
        self.accept_btn.setVisible(bool(accept))
        self.accept_btn.clicked.connect(self.accept)
        self.close_btn = QPushButton(
            QCoreApplication.translate("theme_manager", "Cancel") if accept
            else QCoreApplication.translate("theme_manager", "Close"))
        self.close_btn.setObjectName("GhostBtn")
        self.close_btn.clicked.connect(self.reject)
        root.addWidget(button_strip(self.accept_btn, self.close_btn))
        self.close_btn.setDefault(True)
        self.close_btn.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        center_on_parent(self)


class ThemesDialog(QDialog):
    """The user's own themes: one row each, and what can be done with them. `note` is
    what the theme picker should say once this has closed."""

    def __init__(self, parent, settings: QSettings):
        super().__init__(parent)
        self._settings = settings
        self.note = ""
        self.setWindowTitle(QCoreApplication.translate("theme_manager", "Your themes"))
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        intro = QLabel(QCoreApplication.translate(
            "theme_manager",
            "To make a theme, save the one in use as a file, change its colours in a text "
            "editor, and import it."))
        intro.setWordWrap(True)
        root.addWidget(intro)

        self.scroll = RowsScroll()
        self.scroll.setObjectName("SettingsScroll")
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)    # its buttons are the stops
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(self.scroll, 1)
        self.status = QLabel("")
        self.status.setObjectName("Tagline")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        root.addWidget(self.status)

        self.import_btn = self._button(
            QCoreApplication.translate("theme_manager", "Import a theme"), self._import)
        self.save_btn = self._button(
            QCoreApplication.translate("theme_manager", "Save this theme as a file"), self._save)
        self.guide_btn = self._button(
            QCoreApplication.translate("theme_manager", "How to make a theme"), self._guide)
        self.close_btn = self._button(
            QCoreApplication.translate("theme_manager", "Close"), self.reject)
        root.addWidget(button_strip(self.import_btn, self.save_btn, self.guide_btn,
                                    self.close_btn))
        self._populate()
        QApplication.instance().focusChanged.connect(self._on_focus)
        self.import_btn.setFocus()

    def _button(self, text: str, slot) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("GhostBtn")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda *_: slot())
        return button

    def _populate(self) -> None:
        """One row per imported theme, by name, then one per file that is not one."""
        inner = QWidget()
        inner.setObjectName("SettingsBody")
        rows = QVBoxLayout(inner)
        rows.setContentsMargins(0, 0, 0, 0)
        self.remove_btns: list[QPushButton] = []
        for th in imported_by_name():
            rows.addWidget(self._row(th.label, "", theme_file.path_of(th.id)))
        for path, why in theme_file.UNUSABLE.items():
            rows.addWidget(self._row(path.name, why, path))
        if not self.remove_btns:
            empty = QLabel(theme_file.folder_error or QCoreApplication.translate(
                "theme_manager", "You have not imported any themes yet."))
            empty.setTextFormat(Qt.TextFormat.PlainText)
            empty.setWordWrap(True)
            rows.addWidget(empty)
        rows.addStretch(1)
        # Not deleted here: one of the old rows holds the button still being pressed.
        if self.scroll.widget() is not None:
            self.scroll.takeWidget().deleteLater()
        self.scroll.setWidget(inner)
        stops = [*self.remove_btns, self.import_btn, self.save_btn, self.guide_btn,
                 self.close_btn]
        for a, b in itertools.pairwise(stops):
            self.setTabOrder(a, b)

    def _row(self, name: str, why: str, path: Path) -> QFrame:
        frame = QFrame()
        frame.setObjectName("RowBorder")
        lay = QHBoxLayout(card_inside(frame))
        lay.setContentsMargins(12, 8, 12, 8)
        words = QVBoxLayout()
        for text, style in ((name, "TaskName"), (why, "TaskDesc")):
            if text:
                label = QLabel(text)
                label.setObjectName(style)
                label.setTextFormat(Qt.TextFormat.PlainText)     # the file's own words
                label.setWordWrap(True)
                words.addWidget(label)
        lay.addLayout(words, 1)
        button = self._button(QCoreApplication.translate("theme_manager", "Remove"),
                              lambda: self._remove(name, path))
        button.setAccessibleName(QCoreApplication.translate(
            "theme_manager", "Remove {name}").format(name=name))
        lay.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.remove_btns.append(button)
        return frame

    def _tell(self, heading: str, text: str = "") -> None:
        self._show_report(ThemeReport(self, heading, text))

    def _ask(self, heading: str, text: str, accept: str) -> bool:
        return self._show_report(ThemeReport(self, heading, text, accept))

    @staticmethod
    def _show_report(report: ThemeReport) -> bool:
        try:
            return report.exec() == QDialog.DialogCode.Accepted
        finally:
            report.deleteLater()

    # --- what the buttons do -------------------------------------------------

    def _import(self) -> None:
        chosen, _filter = QFileDialog.getOpenFileName(
            self, QCoreApplication.translate("theme_manager", "Import a theme"),
            _documents(), _file_filter())
        if chosen:
            self.import_file(Path(chosen))

    def import_file(self, path: Path) -> None:
        """Check, ask about, keep and choose the theme at `path` (§4.8)."""
        try:
            file = theme_file.read(path)
            found = file.theme()
            theme.build_theme(found)
        except theme_file.ThemeRefused as exc:
            self._refuse(exc.reasons)
            return
        except theme.FocusDerivationError as exc:
            self._refuse([focus_refusal(exc)])
            return
        question = _question(file, contrast.shortfalls(found))
        if question and not self._ask(
                QCoreApplication.translate("theme_manager", "Import “{name}”?").format(
                    name=file.name),
                question, QCoreApplication.translate("theme_manager", "Import")):
            return
        try:
            theme_file.save(file)
        except theme_file.ThemeRefused as exc:
            self._refuse(exc.reasons)
            return
        except OSError as exc:
            self._refuse([exc.strerror or str(exc)])
            return
        self._settings.setValue("theme", file.id)
        self.note = ignored_note(file.ignored)
        self.accept()

    def _refuse(self, reasons: list[str]) -> None:
        self._tell(QCoreApplication.translate(
            "theme_manager", "This theme cannot be imported."), "\n\n".join(reasons))

    def _remove(self, name: str, path: Path) -> None:
        if not self._ask(
                QCoreApplication.translate(
                    "theme_manager", "Remove “{name}”? Its file goes to the bin.").format(
                        name=name),
                "", QCoreApplication.translate("theme_manager", "Remove")):
            return
        if not theme_file.remove(path):
            self._tell(QCoreApplication.translate(
                "theme_manager", "The file could not be moved to the bin, so OneUp kept it. "
                "You can delete it yourself:"), str(path))
            return
        if self._settings.value("theme", theme.SYSTEM) == path.stem:
            self._settings.setValue("theme", theme.SYSTEM)
        self.status.setText(QCoreApplication.translate(
            "theme_manager", "Removed “{name}”.").format(name=name))
        theme_file.load()                # one past the limit may fit now
        self._populate()
        self.import_btn.setFocus()       # the button that was pressed has gone

    def _save(self) -> None:
        # The theme the setting names, not the one `readable` is painting meanwhile.
        current, _known = theme.chosen_theme(QApplication.instance())
        chooser = QFileDialog(
            self, QCoreApplication.translate("theme_manager", "Save this theme as a file"),
            str(Path(_documents()) / "oneup-theme.json"), _file_filter())
        chooser.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        chooser.setSupportedSchemes(["file"])     # it is written as a local file
        chooser.setDefaultSuffix("json")      # or Import's filter would hide the file
        try:
            if chooser.exec() != QDialog.DialogCode.Accepted:
                return
            chosen = chooser.selectedFiles()[0]
        finally:
            chooser.deleteLater()
        # A built-in theme's own name would be refused when the file is imported.
        name = current.label if not theme_file.is_reserved(current.label) else (
            QCoreApplication.translate("theme_manager", "My {name}").format(name=current.label))
        try:
            paths.write_whole(Path(chosen), theme_file.dump(current, name))
        except OSError as exc:
            self._tell(QCoreApplication.translate(
                "theme_manager", "The theme could not be saved."), exc.strerror or str(exc))
            return
        self.status.setText(QCoreApplication.translate(
            "theme_manager", "Saved as {path}").format(path=chosen))

    def _guide(self) -> None:
        if not QDesktopServices.openUrl(QUrl(GUIDE_URL)):
            self._tell(QCoreApplication.translate(
                "theme_manager", "Your browser could not be opened. The guide is at:"),
                GUIDE_URL)

    def _on_focus(self, _old, new) -> None:
        if new is not None and shiboken6.isValid(self):
            self.scroll.show_focused(new)

    def showEvent(self, event):
        super().showEvent(event)
        center_on_parent(self)


def _documents() -> str:
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)


def _file_filter() -> str:
    return QCoreApplication.translate("theme_manager", "OneUp themes (*.json)")


def imported_by_name() -> list[theme.Theme]:
    """The imported themes in the order the picker and this dialog list them."""
    return sorted(theme.IMPORTED.values(), key=lambda th: th.label.casefold())


def manage(parent, settings: QSettings) -> str:
    """Show Your themes until it is closed. Returns what the theme picker should say."""
    with theme.readable(QApplication.instance()):
        dialog = ThemesDialog(parent, settings)
        try:
            dialog.exec()
            return dialog.note
        finally:
            dialog.deleteLater()
