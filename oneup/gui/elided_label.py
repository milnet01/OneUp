"""A one-line label whose size never follows its text (ONEUP-0239 §4.2 item 4).

The text is elided when the label is painted, never with `setText`: `text()` keeps
the whole sentence, because `_announce` reads the status label and the tests read
every label's text. The whole text is also the tooltip, so nothing is lost to a
reader the ellipsis hides it from.
"""
from __future__ import annotations

import html
import math

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontMetricsF, QPainter
from PySide6.QtGui import Qt as GuiQt
from PySide6.QtWidgets import QLabel, QSizePolicy

# The width the label asks for, in average characters. Small on purpose: the
# layout, not the text, decides how wide the label is.
_HINT_CHARS = 4


class ElidedLabel(QLabel):
    """One line of plain text, elided at the end that reads last.

    Its size hint is the same whatever it holds, so a new sentence moves nothing
    around it. An empty label paints no text, and carries `empty="true"` so the
    stylesheet drops its background — a badge with no outcome yet leaves a blank
    space rather than an empty pill.
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)   # engine text shown as typed (ONEUP-0183)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setText(text)

    def setText(self, text: str) -> None:
        super().setText(text)
        # A tooltip guesses at HTML; escaped, a package's own words show as typed.
        tip = f"<span>{html.escape(text)}</span>" if GuiQt.mightBeRichText(text) else text
        self.setToolTip(tip)
        # Qt paints a styled background before paintEvent runs, so an empty
        # label's pill is the stylesheet's to drop, keyed on this property.
        empty = "true" if not text else "false"
        if self.property("empty") != empty:
            self.setProperty("empty", empty)
            self.style().unpolish(self)
            self.style().polish(self)

    def whole_width(self, text: str | None = None) -> int:
        """The width that paints `text`, by default its own, with no ellipsis. Measured
        in fractions and rounded up: `QFontMetrics.horizontalAdvance` rounds, and a label
        exactly that wide still elided "Firmware" to "Firmwa…" (ONEUP-0322)."""
        m = self.contentsMargins()
        fm = QFontMetricsF(self.font())
        return (math.ceil(fm.horizontalAdvance(self.text() if text is None else text))
                + m.left() + m.right())

    def sizeHint(self) -> QSize:
        m = self.contentsMargins()
        fm = self.fontMetrics()
        return QSize(fm.averageCharWidth() * _HINT_CHARS + m.left() + m.right(),
                     fm.height() + m.top() + m.bottom())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, event) -> None:
        if not self.text():
            return
        p = QPainter(self)
        self.drawFrame(p)               # the stylesheet's background and border
        rect = self.contentsRect()
        shown = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight,
                                              rect.width())
        # Alignment through the style, which mirrors a leading alignment for a
        # right-to-left window; the label never reads its own direction.
        self.style().drawItemText(p, rect, int(self.alignment() | Qt.AlignmentFlag.AlignVCenter),
                                  self.palette(), self.isEnabled(), shown,
                                  self.foregroundRole())
