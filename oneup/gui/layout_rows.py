"""Rows: the five step rows above a table of packages (ONEUP-0239 §4.3).

The default layout. Below the header: the rows in their full form, the package
area, the message strip, the status with the action slot, and the footer.
"""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import i18n, steps
from . import package_views as pv
from .elided_label import ElidedLabel
from .layout_host import LayoutHost

# The three tabs: the step key each shows, or None for all of them, and its short word.
_FILTERS = (
    (None, lambda: QCoreApplication.translate("layout_rows", "All")),
    ("system", lambda: QCoreApplication.translate("layout_rows", "System")),
    ("flatpak", lambda: QCoreApplication.translate("layout_rows", "Flatpak")),
)


# A tab is as wide as its label with this count, so a count that grows moves no tab
# (§4.2 item 3).
_WIDEST_COUNT = 9999
# The table's columns, in the order of the column list in `RowsLayout.__init__`.
_COL_STATE, _COL_PACKAGE, _COL_VERSIONS = 0, 1, 2
# The versions column holds this many fixed-pitch characters: a line as long as
# "1.23.5-pm.21 → 1.23.5-pm.22", and one to spare.
_VERSION_CHARS = 28
# Pixels a column has beyond its text, so the text it is sized for is not elided: the
# item's own side margins, and the heading's side padding from the sheet, with room over.
_VERSION_PAD = 16
_HEADING_PAD = 24


def _tab_text(word: str, count: int) -> str:
    return QCoreApplication.translate("layout_rows", "{tab} · {count}").format(
        tab=word, count=i18n.number(count))


class RowsLayout(LayoutHost):
    LAYOUT_ID = "rows"
    FORM = "full"

    def __init__(self, win) -> None:
        super().__init__(win)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        for key, _t, _d in steps.TASKS:
            v.addWidget(win.rows[key])
        v.addWidget(win.package_area, 1)
        v.addWidget(win.message_strip)
        v.addLayout(self.status_block())
        v.addLayout(self.footer())

        # The package page: the tab strip, with the total and the size link at its
        # trailing end, then a table.
        bar = QFrame()
        bar.setObjectName("PackageFilter")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 0, 0, 0)
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self.filter_buttons: list[QPushButton] = []
        for n, (key, label) in enumerate(_FILTERS):
            btn = QPushButton(label())
            btn.setObjectName("GhostBtn")
            btn.setCheckable(True)
            btn.setChecked(n == 0)
            btn.setProperty("step", key)
            self.filter_group.addButton(btn, n)
            self.filter_buttons.append(btn)
            bl.addWidget(btn)
        self.total = ElidedLabel("")
        self.total.setObjectName("Tagline")
        self.total.setAlignment(Qt.AlignmentFlag.AlignTrailing)
        bl.addWidget(self.total, 1)
        bl.addWidget(win.size_link, 0)
        self.filter_group.idToggled.connect(lambda _i, on: on and self.refresh())

        model = win.packages
        self.items = pv.PackageItems(model, [
            lambda p: pv.state_word(model, p),
            lambda p: "\n".join(x for x in (pv.name_text(win, p), p.repo) if x),
            pv.versions,
            pv.size_text,
        ], [QCoreApplication.translate("layout_rows", "State"),
            QCoreApplication.translate("layout_rows", "Package"),
            QCoreApplication.translate("layout_rows", "Versions"),
            QCoreApplication.translate("layout_rows", "Size")],
            has_details=win.details.has_details, mark_column=_COL_PACKAGE,
            now=lambda p: pv.downloading_now(win, p))
        self.table = pv.package_table(self.items, QCoreApplication.translate(
            "layout_rows", "Packages this update changes"), model.shown_state)
        self.opens_details(self.table, self.items)

        pl = QVBoxLayout(self.page)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(6)
        pl.addWidget(bar)
        pl.addWidget(self.body(self.table), 1)
        self.listen()

    def _filter_key(self):
        return self.filter_buttons[self.filter_group.checkedId()].property("step")

    def refresh(self) -> None:
        model = self.win.packages
        lists = {key: model.packages(key) for key, _word in _FILTERS}
        shown = lists[self._filter_key()]
        self.items.set_packages(shown)
        for btn, (key, word) in zip(self.filter_buttons, _FILTERS, strict=True):
            btn.setText(_tab_text(word(), len(lists[key])))
        self.total.setText(pv.total_phrase(shown))
        self.show_bodies(bool(lists[None]))

    def page_controls(self) -> list[QWidget]:
        return [*self.filter_buttons, self.win.size_link.size_btn, self.table]

    def apply_metrics(self) -> None:
        super().apply_metrics()
        header = self.table.verticalHeader()
        header.setDefaultSectionSize(pv.row_height(self.table))
        header.setSectionResizeMode(header.ResizeMode.Fixed)
        # Versions are as wide as _VERSION_CHARS of the fixed-pitch font, so a
        # long version elides rather than moving the columns (§4.2).
        fixed = QFontMetrics(pv.fixed_font(self.table.font()))
        self.table.horizontalHeader().resizeSection(
            _COL_VERSIONS, fixed.horizontalAdvance("0" * _VERSION_CHARS) + _VERSION_PAD)
        # The state column holds a symbol, so its heading sets its width.
        heading = self.items.headerData(_COL_STATE, Qt.Orientation.Horizontal)
        self.table.horizontalHeader().resizeSection(
            _COL_STATE,
            self.table.horizontalHeader().fontMetrics().horizontalAdvance(heading) + _HEADING_PAD)
        for btn, (_k, word) in zip(self.filter_buttons, _FILTERS, strict=True):
            shown = btn.text()
            btn.setText(_tab_text(word(), _WIDEST_COUNT))
            btn.setMinimumWidth(btn.sizeHint().width())
            btn.setText(shown)
        pv.hold_rows(self.table, self.PACKAGE_ROWS, header.defaultSectionSize())
