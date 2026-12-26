"""The "Show download size" link and the figure that replaces it (ONEUP-0239 §4.6).

Moved out of the system step's row unchanged: one control the window owns, which
each layout places in its own package summary or panel. The link and its result
take turns in one slot, so the slot is pinned to the widest text either can show,
the way Check and Stop are — neither keeps its space while hidden, or each would
hold a slot of its own.

On the service route the window fetches the size itself after a check, asking for
no password, and the link stays hidden unless that fetch fails (ONEUP-0300).
"""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QWidget

from .elided_label import ElidedLabel


def _link_text() -> str:
    return QCoreApplication.translate("size_link", "Show download size")


def nothing_to_download() -> str:
    """The figure shown when the check found no download. `run.py` shows it, and
    `_pin_width` sizes the slot to it, so the two cannot drift."""
    return QCoreApplication.translate("size_link", "Nothing to download")


def to_download(size: str) -> str:
    """The figure shown for the system step's download size (see nothing_to_download)."""
    return QCoreApplication.translate("size_link", "↓ {size} to download").format(size=size)


def _pending_text() -> str:
    # Name the expected wait. Getting the figure means asking zypper's solver to
    # work out the WHOLE transaction (a --dry-run), which takes tens of seconds on
    # a big Tumbleweed upgrade; a bare "Calculating…" for that long reads as a hung
    # button, so the label says up front that it's normal.
    return QCoreApplication.translate("size_link", "Calculating… (up to a minute)")


class SizeLink(QWidget):
    """The link, or the figure it fetched — one slot, one width."""

    def __init__(self, on_click, automatic: bool = False) -> None:
        super().__init__()
        self.automatic = automatic
        self.size_btn = QPushButton(_link_text())
        self.size_btn.setObjectName("LinkBtn")
        self.size_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.size_btn.clicked.connect(on_click)
        self.size_result = ElidedLabel("")
        self.size_result.setObjectName("SizeResult")
        self.size_result.setVisible(False)
        self._has_size = False
        self._pending = False
        self._available = True
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.size_btn)
        lay.addWidget(self.size_result, 1)
        self.size_btn.setVisible(not automatic)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._pin_width()
        self.size_btn.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange):
            QTimer.singleShot(0, self._pin_width)
        return super().eventFilter(obj, event)

    def _pin_width(self) -> None:
        """The slot's width: the widest of the link's two labels and the result's
        two usual sentences. A longer figure than these elides, whole in its tooltip."""
        shown = self.size_btn.text()
        widths = []
        for label in (_link_text(), _pending_text()):
            self.size_btn.setText(label)
            widths.append(self.size_btn.sizeHint().width())
        self.size_btn.setText(shown)
        fm = self.size_result.fontMetrics()
        m = self.size_result.contentsMargins()
        # The two sentences `run.py` shows through `set_size_result`, from the same
        # functions. The figure is the engine's own `@@SIZE@@` text, not
        # `markers.format_size`'s, so the sample is not `markers.WIDEST_SIZE`.
        for sentence in (nothing_to_download(), to_download("9999.9 MiB")):
            widths.append(fm.horizontalAdvance(sentence) + m.left() + m.right())
        self.setMinimumWidth(max(widths))

    def set_size_result(self, text: str) -> None:
        """Show the download-size figure and retire the link."""
        self.size_btn.setVisible(False)
        self.size_result.setText(text)
        self.size_result.setVisible(True)
        self._has_size = True

    def set_available(self, available: bool) -> None:
        """Off while a run or a check goes on: the fetch would be refused then."""
        self._available = available
        self._sync_enabled()

    def _sync_enabled(self) -> None:
        self.size_btn.setEnabled(self._available and not self._pending)

    def size_pending(self) -> None:
        self._pending = True
        self._sync_enabled()
        self.size_btn.setText(_pending_text())

    def size_failed(self) -> None:
        """Re-arm the link so the user can retry after a failed size fetch — shown
        even where the window fetches by itself, since asking is then the only way."""
        self.size_btn.setVisible(True)
        self._pending = False
        self._sync_enabled()
        self.size_btn.setText(_link_text())

    def has_size(self) -> bool:
        return self._has_size

    def reset(self) -> None:
        """Back to the link, between runs — or to nothing, where the window fetches."""
        self.size_result.setVisible(False)
        self.size_result.setText("")
        self._has_size = False
        self.size_btn.setVisible(not self.automatic)
        self._pending = False
        self._sync_enabled()
        self.size_btn.setText(_link_text())
