"""What the app looks like.

The stylesheet, the eight themes' palettes and the two high-contrast overlays,
the font-size derivation, the focus-cue derivation (ONEUP-0076) and the two
small helpers that exist only because of how the sheet paints — `card_inside`,
which nests the surface a `#RowBorder` needs, and `_app_icon`, which resolves
the icon the window and the tray both draw.

`_app_icon` lives here rather than in `app.py`, where
`docs/specs/ONEUP-0034-gui-modules.md` §4.2 places it: both `window.py` and
`tray.py` need it, and `app.py` imports `window.py`, so putting it there makes
those two import the starter and inverts the direction §4.3 rule 2 exists to
keep one-way.
"""
from __future__ import annotations

import contextlib
from string import Template

from PySide6.QtCore import QCoreApplication, QSettings, Qt
from PySide6.QtGui import QColor, QFontInfo, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QFrame, QVBoxLayout

from .. import APP_ID
from . import paths

# ONEUP-0027 moved every colour a theme has to reach into the palette
# dictionaries below. Nothing here holds one any more except `_BLACK` and
# `_WHITE`, which are the ends of the sRGB range rather than colours anyone
# chose — INV-5's gate names them as its only exemption.

# ---------------------------------------------------------------------------
# The focus cue, DERIVED rather than authored (ONEUP-0076).
#
# A focused control's own fill becomes the smallest blend of its resting colour
# toward black or toward white — whichever direction reaches it at the lower
# blend fraction — that measures at least 3:1 against EVERY colour the control
# rests on. Its text is redrawn in whichever of black or white contrasts more
# with that fill.
#
# It is a derivation and not a palette entry because SC 2.4.13 compares the
# focused and unfocused states of the SAME pixels: what counts is the distance
# from each control's own rest colour, so one authored token passes on the card
# and fails on the accent button in the same theme. And it DARKENS, because
# lightening has a ceiling — pure white measures 2.63:1 against the Run button's
# top gradient stop, so no lighter shade of anything reaches 3:1 there.
#
# Every figure in `docs/specs/ONEUP-0076-ringless-focus-cue.md` §4.3 is this
# code's output. The 1% step and the round-to-nearest are what make those hexes
# reproducible: a binary search or a finer step prints different ones.
# ---------------------------------------------------------------------------
FOCUS_MIN = 3.0    # SC 2.4.13 — the focus indicator against the rest pixels
INK_MIN = 4.5      # SC 1.4.3 — the label against the fill behind it
_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)


class FocusDerivationError(RuntimeError):
    """No fill clears the threshold against every surface a control rests on.

    Raised rather than returning a best-effort colour: a fill that fails is a
    cue that is not there, and shipping one silently is the state ONEUP-0076
    exists to end. `apply_app_theme` catches it at the boundary and falls back.

    `label` names the focus pair that failed, so an import can say which of the
    file's colours to change (ONEUP-0586 §4.5).
    """

    def __init__(self, message: str, label: str = ""):
        super().__init__(message)
        self.label = label


def _rgb(value) -> tuple[int, int, int]:
    if isinstance(value, tuple):
        return value
    h = value.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(c: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*c)


def _linear(v: int) -> float:
    """One 8-bit sRGB channel as linear light, 0 to 1."""
    v /= 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


# Every value a channel can hold, worked out once: the gradient derivation asks for tens
# of thousands of them each time a theme is applied (ONEUP-0553).
_LINEAR = tuple(_linear(v) for v in range(256))


def _luminance(c: tuple[int, int, int]) -> float:
    r, g, b = c
    return 0.2126 * _LINEAR[r] + 0.7152 * _LINEAR[g] + 0.0722 * _LINEAR[b]


def contrast(a, b) -> float:
    """WCAG relative-contrast ratio between two colours, hex or (r, g, b)."""
    return _ratio(_luminance(_rgb(a)), _luminance(_rgb(b)))


def _ratio(la: float, lb: float) -> float:
    """The contrast ratio between two colours already turned into luminances."""
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def _blend(c: tuple[int, int, int], t: float, target: int) -> tuple[int, int, int]:
    return tuple(round(x + t * (target - x)) for x in c)


def composite(over: str, alpha: float, under: str) -> str:
    """`over` at `alpha` painted on `under` — a translucent rest colour resolved
    to the hex actually rendered, so the check stays a pure computation with no
    screenshot. The three banners' washes are the rest surfaces that need it."""
    o, u = _rgb(over), _rgb(under)
    return _hex(tuple(round(alpha * o[k] + (1 - alpha) * u[k]) for k in range(3)))


def _ink_for(fills) -> str:
    """Black or white, whichever contrasts more with the WORST of `fills`.

    For ONE fill it always clears 4.5:1: the two directions are equal at relative
    luminance 0.1791, where both measure 4.58:1, so the larger is never below
    that. For several fills — a gradient's samples — there is no such floor: a
    gradient running from dark to light defeats both inks. What holds the result
    to 4.5:1 there is `focus_report`'s ink row, not this function.
    """
    black = min(contrast(f, _BLACK) for f in fills)
    white = min(contrast(f, _WHITE) for f in fills)
    return _hex(_BLACK if black >= white else _WHITE)


def derive_focus(source: str, surfaces, *, label: str = "",
                 threshold: float = FOCUS_MIN) -> tuple[str, str]:
    """The focus (fill, ink) pair for a control resting on `surfaces`.

    `source` is the colour blended FROM — the first surface the control's row in
    §4.2 names. `surfaces` is the whole set the result is tested against; the two
    are different jobs, and a control with several rest pixels has no derivation
    at all until the source is pinned. Both directions are tried from that one
    source: anchoring on one surface and never retrying the other direction is
    how a satisfiable set gets reported as unsatisfiable.
    """
    src = _rgb(source)
    rest = [_rgb(s) for s in surfaces]
    best = None
    for target in (_BLACK[0], _WHITE[0]):
        for step in range(1, 101):
            t = step / 100.0
            fill = _blend(src, t, target)
            if all(contrast(fill, s) >= threshold for s in rest):
                if best is None or t < best[0]:
                    best = (t, fill)
                break
    if best is None:
        raise FocusDerivationError(
            f"no focus fill reaches {threshold}:1 for {label or source} against "
            f"{', '.join(str(s) for s in surfaces)}", label)
    fill = _hex(best[1])
    return fill, _ink_for([fill])


def _border_on(colour: str, grounds, *, label: str) -> str:
    """`colour` where it already clears 3:1 on every one of `grounds`, else the
    smallest blend of it that does — a rest border moved only as far as a ground
    it was not authored for needs."""
    if all(contrast(colour, g) >= FOCUS_MIN for g in grounds):
        return colour
    return derive_focus(colour, grounds, label=label)[0]


def _each_sample(a, b, n: int = 101):
    """`n` points down a two-stop gradient, endpoints included, one at a time."""
    ra, rb = _rgb(a), _rgb(b)
    for i in range(n):
        yield tuple(round(ra[k] + (i / (n - 1)) * (rb[k] - ra[k])) for k in range(3))


def _samples(a, b) -> list[tuple[int, int, int]]:
    return list(_each_sample(a, b))


def derive_focus_gradient(stops, *, label: str = "",
                          threshold: float = FOCUS_MIN) -> tuple[list[str], str]:
    """The focus pair for a gradient fill: ONE blend fraction, not one per stop.

    Blending toward a fixed target is affine in the source colour, so it commutes
    with the interpolation between the stops — one fraction applied to both gives
    exactly the colour that fraction would give anywhere in between. ONE direction
    serves the whole gradient, because a gradient straddling L = 0.1791 could
    otherwise want to darken at one end and lighten at the other; it is chosen the
    same way `derive_focus` chooses it, by the SMALLER blend fraction across both.
    Sampled at 101 points, since a gradient is governed by its worst pixel and not
    by its stops, and each focused sample is compared against the rest sample it
    replaces — SC 2.4.13 compares the same pixels, so the top of the button is not
    held against the bottom of its own previous state. The focused samples are
    taken BETWEEN THE BLENDED STOPS, which is what Qt paints and what
    `focus_report` measures: blending each rest sample on its own rounds
    differently, by up to one per channel, and accepted a fraction that painted
    at 2.99:1 (ONEUP-0427).
    """
    # Once, not once per step: up to 200 steps compare against these same samples.
    rest = [_luminance(s) for s in _samples(*stops)]
    ends = [_rgb(s) for s in stops]
    best = None
    for target in (_BLACK[0], _WHITE[0]):
        for step in range(1, 101):
            t = step / 100.0
            # Lazily: most steps fail at their first sample, and need no more of them.
            focused = _each_sample(*(_blend(e, t, target) for e in ends))
            if all(_ratio(_luminance(f), r) >= threshold
                   for f, r in zip(focused, rest, strict=True)):
                if best is None or t < best[0]:
                    best = (t, target)
                break
    if best is None:
        raise FocusDerivationError(
            f"no focus fill reaches {threshold}:1 for the {label or 'gradient'} "
            f"{stops[0]} → {stops[1]} in either direction", label)
    t, target = best
    fills = [_hex(_blend(_rgb(s), t, target)) for s in stops]
    return fills, _ink_for(_samples(*fills))


# ---------------------------------------------------------------------------
# Theme — a gradient-ringed "instrument panel" that follows the desktop's
# light/dark preference. The signature azure→cyan accent (echoing the app icon)
# stays constant; the surfaces and inks are what the eight palettes below change.
# The stylesheet is a $-template so the swap is a plain dict substitution with no
# brace-escaping. Selectors are keyed to object names so system dialogs keep the
# desktop's native look.
#
# Accessibility (ONEUP-0028): font sizes are DERIVED from the desktop's own
# default point size times the user's text-size setting — never hard-coded
# pixels — so OneUp follows the system font and can be enlarged from Settings.
# A high-contrast overlay (_HC_QSS) is appended after the base sheet when the
# user asks for it; Qt resolves equal-specificity conflicts the CSS way, so the
# later rule wins. Focus draws no ring at all; the focus section of the sheet
# says why.
# ---------------------------------------------------------------------------
# The two BUTTON gradient fills a focus cue is derived from are authored in each
# palette as stop PAIRS rather than as sheet strings, so the derivation and the
# sheet cannot drift apart (ONEUP-0027 §4.3). `accent` is the diagonal gradient
# of the main card's frame ring (`#Frame`) — different geometry, its own stops —
# and is authored whole.
def _vgradient(stops) -> str:
    return ("qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            f"stop:0 {stops[0]}, stop:1 {stops[1]})")


def diagonal_gradient(stops) -> str:
    """The corner-to-corner gradient `accent` and `progfill` are authored as, for a
    theme file, which gives only its two colours (ONEUP-0586 §4.2)."""
    return ("qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            f"stop:0 {stops[0]}, stop:1 {stops[1]})")


def _rgba(colour: str, alpha: str) -> str:
    """`colour` as a QSS `rgba(...)` at `alpha`.

    The banner washes were decimal `rgba()` triples in the sheet, restating hues
    that are also palette tokens — the warning one being the very colour the
    focus derivation blends from. Writing them from the token is what stops a
    theme moving the wash and leaving the cue behind.
    """
    r, g, b = _rgb(colour)
    # The alpha is a STRING so the sheet reads exactly as it was authored:
    # formatting 0.20 as a float prints "0.2", which Qt treats the same but
    # which makes a byte-comparison against the pre-tokenised sheet noisy.
    return f"rgba({r},{g},{b},{alpha})"


# The warning banner's ground is a two-stop ALPHA wash, not a flat token, so a
# control inside it has no hex to blend from until the tint is composited over
# the surface beneath (`card`). §4.4 resolves it that way rather than by
# rendering, which is what keeps the whole check a pure computation.
#
# Each banner's wash as (palette token, alpha) per stop, the one place it is written: the
# sheet's wash colours, the grounds measured against and `contrast`'s tables all read it.
WARN_TINT_STOPS = (("warntint", 0.20), ("warntint", 0.04))
INFO_TINT_STOPS = (("infotint", 0.20), ("infotint2", 0.05))
DANGER_TINT_STOPS = (("dangertint", 0.22), ("dangertint", 0.05))

# Text-size choices offered in Settings. The multiplier scales every font size
# plus the two metrics that BOUND text (badge padding, progress-bar height) —
# every other length is decoration that doesn't crowd at a larger size.
TEXT_SCALES = [("Normal", 1.0), ("Large", 1.2), ("Larger", 1.45)]


def text_scale_index(stored: float) -> int:
    """Which TEXT_SCALES entry a stored value names; 0, Normal, when it names none.

    The one reading of the setting, shared by the Settings button's label and the
    sheet, so the two cannot disagree: a hand-edited 0 or a negative size would
    otherwise reach the sheet as `0.0pt` or a negative point size, which Qt
    discards (ONEUP-0427)."""
    for i, (_label, mult) in enumerate(TEXT_SCALES):
        if abs(mult - stored) < 0.01:
            return i
    return 0

# Font sizes as multiples of the desktop's default point size. The ratios are the
# app's original pixel sizes over a 10 pt (~13.3 px at 96 dpi) default, so
# "Normal" reproduces the pre-ONEUP-0028 look to within a fraction of a point.
# Large type (ONEUP-0239): fs_spot for Rail's heading, fs_headline for Spotlight's package
# line (ONEUP-0355), fs_figure for its figures, fs_percent for its step percentage. fs_list is
# the package views' size: the desktop's own at Normal, which they had before they
# followed the text size at all (ONEUP-0323).
_FONT_SCALE = dict(fs_header=1.58, fs_med=1.05, fs_body=0.90, fs_small=0.83,
                   fs_spot=1.45, fs_headline=2.3, fs_figure=1.2, fs_percent=3.0,
                   fs_list=1.0)

_QSS = Template(r"""
* { font-family: "Inter", "Noto Sans", "Segoe UI", "Cantarell", sans-serif; font-size: $fs_list; }
/* QDialog is named alongside QMainWindow because a dialog does NOT inherit a
   background written for another selector: without this rule it paints Qt's own
   platform grey (#efefef) in BOTH themes, measured. That is a defect in its own
   right in dark mode, and it also puts every dialog control on a surface no
   palette controls — which is what the focus derivation blends from. */
QMainWindow, QDialog { background: $win; }
/* A label no rule below names — a message box's text, a dialog's intro — would
   take the DESKTOP's text colour onto the theme's surface: black on near-black
   with a dark theme on a light desktop (ONEUP-0301). Every named label's own
   rule outranks this one. */
QLabel { color: $tname; }

/* The painted ToggleSwitch can't be reached by a stylesheet, so the sheet hands
   it the contrast state as a Qt property. The explicit `false` is MANDATORY: a
   qproperty- assignment is not reverted when its rule stops matching, so without
   it a switch would stay stuck in high-contrast paint after HC is turned off.
   The focused tracks arrive the same way and for the same reason — no stylesheet
   colour rule reaches what paintEvent draws, and the switches are the largest
   group of controls that had no focus cue at all. */
ToggleSwitch {
    qproperty-highContrast: false;
    qproperty-focusTrackOn: $switchfocuson;
    qproperty-focusTrackOff: $switchfocusoff;
}
/* A drawn symbol takes its button's label colour by the same route (ONEUP-0322). */
SymbolButton {
    qproperty-restInk: $ghostfg;
    qproperty-hoverInk: $ghosthov;
    qproperty-focusInk: $focusink;
}

#Frame { border-radius: 16px; background: $accent; }
#Card  { border-radius: 14px; background: $card; }

QLabel#Header  { font-size: $fs_header; font-weight: 700; color: $header; }
QLabel#GroupHeading { font-size: $fs_med; font-weight: 700; color: $header; }
QLabel#BoardTitle { font-size: $fs_spot; font-weight: 700; color: $header; }
QLabel#Tagline { font-size: $fs_body; color: $tag; }

#RowBorder { border-radius: 12px; background: $rowring; }
#RowBorder:hover { background: $rowringhov; }
#RowCard { border-radius: 11px; background: $rowcard; }
#RowBorder:hover #RowCard { background: $rowhov; }
/* The running step's row (ONEUP-0239 §4.1.1): colours only, so it never resizes. */
#RowBorder[running="true"] { background: $accent; }
#RowBorder[running="true"] #RowCard { background: $rowhov; }
QLabel#TaskName { font-size: $fs_med; font-weight: 600; color: $tname; }
QLabel#TaskDesc { font-size: $fs_body; color: $tdesc; }
QLabel#Badge {
    background: $badgebg; color: $badgefg; border-radius: 9px;
    padding: $badgepad; font-size: $fs_small; font-weight: 600;
}
/* A badge with nothing to say keeps its space and shows nothing in it
   (ONEUP-0239 §4.1); Qt paints the pill before the label can decline to. */
QLabel#Badge[empty="true"] { background: transparent; }
/* A row's own bar: thin, its height set by the widget from the font. */
QProgressBar#RowProgress { min-height: 0px; border-radius: 2px; }
QProgressBar#RowProgress::chunk { border-radius: 2px; }
QLabel#SizeResult { color: $tname; font-size: $fs_body; font-weight: 600; }

QPushButton#RunBtn {
    font-size: $fs_med; font-weight: 700; color: $btnfg; border: none;
    border-radius: 11px; padding: 12px 18px; background: $btn_accent;
}
QPushButton#RunBtn:hover {
    background: $btn_accent_hov;
}
QPushButton#RunBtn:pressed {
    background: $btn_accent_press;
}
QPushButton#RunBtn:disabled { color: $disfg; background: $disbg; }

QPushButton#GhostBtn {
    color: $ghostfg; font-weight: 600; background: transparent;
    border: 1px solid $ghostbd; border-radius: 8px; padding: 8px 14px;
    min-width: 24px; min-height: 24px;
}
QPushButton#GhostBtn:hover { border-color: $ghosthov; color: $ghosthov; }
QPushButton#GhostBtn:checked { border-color: $ghosthov; color: $ghosthov; }
QPushButton#GhostBtn:disabled { color: $disfg; border-color: $disbg; }
/* The log's two buttons (ONEUP-0299) are the ghost button made smaller, so they
   keep its colours and focus cue. Only the box shrinks, never below the 24 px
   target. */
QPushButton#GhostBtn[small="true"] { padding: 3px 10px; border-radius: 6px; }
/* Retry rests on the warning banner's wash, so its border is the one derived to
   clear 3:1 there (ONEUP-0123). The qualified rule outranks the bare :hover and
   :disabled ones, so both are restated. */
#WarnBanner QPushButton#GhostBtn { border-color: $warnghostbd; }
#WarnBanner QPushButton#GhostBtn:hover { border-color: $ghosthov; }
#WarnBanner QPushButton#GhostBtn:disabled { border-color: $disbg; }
/* The package filter's buttons are tabs (ONEUP-0239 §4.3, §4.8): the checked one
   is filled and the others are bare text, so the choice shows by shape as well
   as colour. The rest border stays, transparent, so checking a tab never
   resizes it. */
#PackageFilter QPushButton#GhostBtn { border-color: transparent; }
#PackageFilter QPushButton#GhostBtn:hover { border-color: $ghosthov; }
#PackageFilter QPushButton#GhostBtn:checked {
    background: $ghosthov; color: $tabink; border-color: $ghosthov;
}
/* Settings' tabs (ONEUP-0303) wear the ghost button on `win`, as the dialog's
   Close does, and the current tab its :checked look. */
QTabBar#SettingsTabs::tab {
    color: $ghostfg; font-weight: 600; background: transparent;
    border: 1px solid $ghostbd; border-radius: 8px; padding: 8px 14px; margin: 0 3px 6px 3px;
    min-width: 24px; min-height: 24px;
}
QTabBar#SettingsTabs::tab:hover, QTabBar#SettingsTabs::tab:selected {
    border-color: $ghosthov; color: $ghosthov;
}
/* Colour is not the only cue (ui-and-accessibility.md §3): the current tab's
   label is underlined too, which leaves the tab's size alone. */
QTabBar#SettingsTabs::tab:selected { text-decoration: underline; }

/* The theme picker (ONEUP-0027 §4.6). It takes the ghost button's shape so it
   sits in a SettingsDialog row beside the two controls that already look like
   this; without a rule it would paint Qt's platform combo, which is the one
   widget a user would find unthemed in every theme. */
QComboBox#ThemeCombo {
    color: $ghostfg; background: $rowcard;
    border: 1px solid $ghostbd; border-radius: 8px; padding: 7px 12px;
    min-width: 140px; min-height: 24px;
}
QComboBox#ThemeCombo:hover { border-color: $ghosthov; color: $ghosthov; }
QComboBox#ThemeCombo::drop-down { border: none; width: 22px; }
QListView#ThemeList {
    background: $card; color: $tname; border: 1px solid $ghostbd;
}
/* The list holds its own rows, so focus leaves its fill alone and the cue is the
   current row (ui-and-accessibility.md §5.1). An ::item rule, because the selection
   colours reach neither style whole: the row measured 1.1:1 under Fusion and Breeze
   alike, and 1.0:1 under Fusion with the overlay on (2026-12-23, ONEUP-0503). */
QListView#ThemeList::item:selected { background: $focusfill; color: $focusink; }
/* An ::item rule also drops the desktop style's own row spacing, so it is given here. */
QListView#ThemeList::item, QListWidget#RollbackList::item { padding: 5px 6px; }
QLabel#ThemeNote { color: $amber; font-size: $fs_body; }

/* Stop is filled with the danger family's gradient, as every sketch draws it and
   as #RestartBtn is, so its focus cue is derived from its own fill, as
   #RestartBtn's is (ONEUP-0239 §4.1.3). Greyed out while packages install, it
   takes the disabled Run button's pair. */
QPushButton#StopBtn {
    color: $btnfg; font-weight: 700; border: none; border-radius: 8px; padding: 8px 14px;
    min-width: 24px; min-height: 24px; background: $btn_danger;
}
QPushButton#StopBtn:hover { background: $btn_danger_hov; }
QPushButton#StopBtn:disabled { color: $disfg; background: $disbg; }

QPushButton#LinkBtn {
    color: $linkfg; font-weight: 600;
    background: transparent; border: none; padding: 4px 2px;
    min-width: 24px; min-height: 24px;
}
QPushButton#LinkBtn:hover { color: $linkhov; }
QPushButton#LinkBtn:disabled { color: $disfg; }

QLabel#Status  { font-size: $fs_body; color: $status; }
QLabel#LastRun { font-size: $fs_body; color: $lastrun; }
QLabel#LastRun[stale="true"] { color: $amber; }

QProgressBar {
    border: none; border-radius: 9px; background: $progbg;
    min-height: $progmin;
}
/* The caption is a label under the bar, not text on the fill (ONEUP-0163). */
QLabel#ProgressCaption { color: $status; font-size: $fs_body; }
QProgressBar::chunk { border-radius: 9px; background: $progfill; }

/* A theme import's report is a scrolling text like the log, and wears its look and its
   focus cue (ONEUP-0586 §4.8). */
QPlainTextEdit#Log, QPlainTextEdit#ThemeReport {
    background: $logbg; color: $logfg;
    border: 2px solid $logbd; border-radius: 10px; padding: 6px;
    font-family: "JetBrains Mono", "Fira Code", "Noto Sans Mono", monospace; font-size: $fs_small;
}
/* What's new's notes: the log's panel and focus cue, but prose, so the window's font. */
QTextBrowser#ReleaseNotes {
    background: $logbg; color: $logfg;
    border: 2px solid $logbd; border-radius: 10px; padding: 6px;
}
/* The package views share the log's place and are scrolling content like it, so
   they take its panel and its focus mechanism B: a 2px rest border, present
   focused or not, whose COLOUR alone moves on focus — recolouring the fill of a
   panel that holds its own content would recolour the content (ONEUP-0239 §4.8). */
QTableView#PackageTable, QListView#PackageBoard, QListView#PackageLists {
    background: $logbg; color: $logfg; font-size: $fs_list;
    border: 2px solid $logbd; border-radius: 10px;
    /* The current package's focus pair, which LinesDelegate paints while the
       view has focus. The views select nothing, so nothing else reads these. */
    selection-background-color: $logfocusfill; selection-color: $logfocusink;
}
QTableView#PackageTable QHeaderView::section {
    background: $logbg; color: $logfg; font-size: $fs_list; font-weight: 600;
    border: none; border-bottom: 1px solid $logbd; padding: 4px 6px;
}
/* These paint nothing, so every button on them rests on the card and takes the
   card's focus pair. */
#PackageFilter, #PackageSummary { background: transparent; }
/* Spotlight's panel is raised, as the steps' rows are, and its figure boxes sunk,
   as the log is; it holds no button, so no focus pair rests on it (ONEUP-0239 §4.8). */
#SpotlightPanel { background: $rowcard; border: 1px solid $logbd; border-radius: 14px; }
#FigureBox { background: $logbg; border-radius: 10px; }
QLabel#SpotlightNow { font-size: $fs_small; font-weight: 700; color: $ghosthov; }
QLabel#SpotlightHeadline { font-size: $fs_headline; font-weight: 700; color: $header; }
QLabel#SpotlightAbout { font-size: $fs_body; color: $tdesc; }
QLabel#SpotlightPercent { font-size: $fs_percent; font-weight: 700; color: $ghosthov; }
QLabel#FigureLabel { font-size: $fs_small; color: $tag; }
QLabel#FigureValue { font-size: $fs_figure; font-weight: 700; color: $header; }
QScrollArea#MessageStrip, QWidget#MessageStack { background: transparent; border: none; }
QScrollArea#SettingsScroll, QWidget#SettingsBody { background: transparent; border: none; }
/* The size strip is painted, so its ink arrives as a property, and its groups'
   colours with it: done in the switch's green, now in the checked tab's blue. */
#SizeStrip { qproperty-ink: $tname; qproperty-doneFill: $switchon; qproperty-nowFill: $ghosthov; }
/* Rail's cards are painted too: the strip's two colours for their dots and the
   downloading card's rim, the panel's border for every other rim, and the source
   label in the badge's colours (ONEUP-0315). */
QListView#PackageBoard {
    qproperty-doneFill: $switchon; qproperty-nowFill: $ghosthov; qproperty-rim: $logbd;
    qproperty-labelFill: $badgebg; qproperty-labelInk: $badgefg; qproperty-labelRim: $badgebg;
}
/* Rows' source labels are painted too, in the badge's colours, and the row of the
   package downloading now in the checked tab's pair (ONEUP-0313). */
QTableView#PackageTable {
    qproperty-labelFill: $badgebg; qproperty-labelInk: $badgefg; qproperty-labelRim: $badgebg;
    qproperty-nowFill: $ghosthov; qproperty-nowInk: $tabink;
}
/* The window's bar marks where a step's install half starts, in the surface's colour. */
QProgressBar#RunProgress { qproperty-mark: $card; qproperty-emptyMark: $status; }
/* The two dialog panels, on `win` rather than on the card. Same mechanism, same
   2px rest border; both were unnamed until ONEUP-0076 named them, which is what
   let two OneUp-built focusable widgets sit outside the sweep entirely. */
QScrollArea#RepoScroll { border: 2px solid $logbd; border-radius: 10px; background: transparent; }
QListWidget#RollbackList {
    background: $logbg; color: $logfg;
    border: 2px solid $logbd; border-radius: 10px; padding: 4px;
}
/* The chosen restore point, or its colour is the desktop's and nothing measures it. */
QListWidget#RollbackList::item:selected { background: $logfocusfill; color: $logfocusink; }
/* Scrollbars (ONEUP-0262). The trough is transparent, so the handle is read
   against whatever panel holds it — `logbg`, `card` or `win` — and §4.7 measures
   it on all three. It takes the ghost button's boundary pair: both are a control's
   edge on a neutral surface, held to 3:1. No step arrows: styling a bar means
   styling every sub-control, and the wheel, the keyboard and the trough's own
   page-click all still scroll. */
QScrollBar::handle { background: $ghostbd; border-radius: 4px; }
QScrollBar:vertical { background: transparent; border: none; width: 14px; margin: 0; }
QScrollBar:horizontal { background: transparent; border: none; height: 14px; margin: 0; }
QScrollBar::handle:vertical { min-height: 32px; margin: 3px; }
QScrollBar::handle:horizontal { min-width: 32px; margin: 3px; }
QScrollBar::handle:hover, QScrollBar::handle:pressed { background: $ghosthov; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QAbstractScrollArea::corner { background: transparent; }

#RebootBanner {
    border: 1px solid $dangerbd; border-radius: 10px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 $dangerwash1, stop:1 $dangerwash2);
}
QPushButton#RestartBtn {
    color: $btnfg; font-weight: 700; border: none; border-radius: 8px; padding: 7px 15px;
    min-width: 24px; min-height: 24px; background: $btn_danger;
}
QPushButton#RestartBtn:hover {
    background: $btn_danger_hov;
}

#InfoBanner {
    border: 1px solid $infobd2; border-radius: 10px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 $infowash1, stop:1 $infowash2);
}
#WarnBanner {
    border: 1px solid $warnbd2; border-radius: 10px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 $warnwash1, stop:1 $warnwash2);
}
QLabel#BannerText { color: $header; font-weight: 600; border: none; background: transparent; }
QPushButton#BannerBtn {
    color: $btnfg; font-weight: 700; border: none; border-radius: 8px; padding: 7px 15px;
    min-width: 24px; min-height: 24px; background: $btn_accent;
}
QPushButton#BannerBtn:hover {
    background: $btn_accent_hov;
}
QPushButton#BannerBtn:disabled { color: $disfg; background: $disbg; }

QToolTip {
    background: $tip; color: $tipfg; border: 1px solid $tipbd;
    border-radius: 4px; padding: 4px 6px;
}

/* Keyboard focus — never a border or an outline ring (a deliberate design
   decision: an outline draws a square around our rounded buttons, because Qt
   ignores `outline-radius`, and a border resizes the widget). What moves is the
   control's own FILL, to a colour DERIVED from the one it replaces; the label
   is redrawn in whichever of black or white reads on it, and any border the
   control keeps takes that same ink, because a border left at its rest colour
   sits at about 1:1 against the new fill and disappears.
   Focus does NOT reuse the hover look: hover lightens, and pure white measures
   2.63:1 against the accent's top stop, so no lighter shade of anything reaches
   3:1 there at any saturation.
   Emitted LAST because :focus ties with :hover / :checked on specificity —
   placed earlier, a focused *checked* toggle would show no cue at all.
   One object name can rest on several surfaces, and each of those takes a
   selector QUALIFIED by the nearest container unique to it, never a rename:
   #Card contains every on-card case and is useless as a qualifier, while
   #RowCard, #WarnBanner, #DialogButtons and #PackageFilter each contain
   exactly one surface. Qt resolves them by specificity, so the qualified rule wins.
   A rule that sets no `outline` hands the focus rectangle back to the desktop
   style, and Fusion draws it as a box round the label (ONEUP-0304), so these
   three switch it off. */
QPushButton, QTabBar, QAbstractItemView { outline: none; }
QPushButton#RunBtn:focus, QPushButton#BannerBtn:focus {
    background: $accentfocus; color: $accentfocusink;
}
QPushButton#RestartBtn:focus, QPushButton#StopBtn:focus {
    background: $dangerfocus; color: $dangerfocusink;
}

/* The tabs' qualified rest rules outrank the bare ghost :focus rule, so their
   focus is restated. The checked tab rests on its own fill and takes the pair
   derived from it, as #RunBtn's is derived from its own. */
#PackageFilter QPushButton#GhostBtn:checked:focus {
    background: $tabfocusfill; color: $tabfocusink; border-color: $tabfocusink;
}
#PackageFilter QPushButton#GhostBtn:focus {
    background: $focusfill; color: $focusink; border-color: $focusink;
}
QPushButton#GhostBtn:focus {
    background: $focusfill; color: $focusink; border-color: $focusink;
}
#RowCard QPushButton#GhostBtn:focus {
    background: $rowfocusfill; color: $rowfocusink; border-color: $rowfocusink;
}
#DialogButtons QPushButton#GhostBtn:focus,
QTabBar#SettingsTabs::tab:selected:focus {
    background: $winfocusfill; color: $winfocusink; border-color: $winfocusink;
}
#WarnBanner QPushButton#GhostBtn:focus {
    background: $warnfocusfill; color: $warnfocusink; border-color: $warnfocusink;
}

/* The picker sits inside a SettingsDialog row, so it takes the pair derived
   for a row's two hover states rather than the card's. */
QComboBox#ThemeCombo:focus {
    background: $rowfocusfill; color: $rowfocusink; border-color: $rowfocusink;
}

QPushButton#LinkBtn:focus { background: $focusfill; color: $focusink; }
#RowCard QPushButton#LinkBtn:focus {
    background: $rowfocusfill; color: $rowfocusink;
}
#WarnBanner QPushButton#LinkBtn:focus { background: $warnfocusfill; color: $warnfocusink; }

QPlainTextEdit#Log:focus, QTableView#PackageTable:focus, QListView#PackageBoard:focus,
QListView#PackageLists:focus, QScrollArea#RepoScroll:focus, QListWidget#RollbackList:focus,
QPlainTextEdit#ThemeReport:focus, QTextBrowser#ReleaseNotes:focus {
    border-color: $logbdfocus;
}
""")

# High-contrast overlay, appended AFTER the base sheet (later rule wins). It has
# to restate every :hover / :checked / :pressed / [attr] variant the base defines
# — a bare `QPushButton#RunBtn` rule does NOT beat `QPushButton#RunBtn:hover`,
# because Qt follows CSS2 specificity and a pseudo-state selector outranks it.
# Miss one and high contrast leaks the gradient back on exactly the interaction a
# low-vision user performs.
_HC_QSS = Template(r"""
ToggleSwitch { qproperty-highContrast: true; }
SymbolButton {
    qproperty-restInk: $text;
    qproperty-hoverInk: $btntext;
    qproperty-focusInk: $btntext;
}

QMainWindow, QDialog { background: $win; }
#Frame { background: $border; }
#Card  { background: $card; }
#RowBorder { background: $border; }
#RowCard   { background: $card; }
#RowBorder:hover { background: $focus; }
#RowBorder:hover #RowCard { background: $card; }
#RowBorder[running="true"] { background: $focus; }
#RowBorder[running="true"] #RowCard { background: $card; }

/* Catch-all FIRST, so a label nobody remembered to name still gets full-contrast
   text instead of the base sheet's dim grey — the exact failure HC exists to
   prevent, and the one that made the Settings rows unreadable (ONEUP-0088). The
   named rules below still win: an ID selector outranks a bare type selector. */
QLabel { color: $text; }
QLabel#Header, QLabel#GroupHeading, QLabel#TaskName, QLabel#SizeResult,
QLabel#BannerText, QLabel#BoardTitle { color: $text; }
QLabel#Tagline, QLabel#TaskDesc, QLabel#Status, QLabel#LastRun,
QLabel#ProgressCaption { color: $text; }
QLabel#LastRun[stale="true"] { color: $text; font-weight: 700; }
QLabel#Badge {
    background: $card; color: $text; border: 1px solid $border;
    padding: $badgepad; font-size: $fs_small; font-weight: 700;
}
QLabel#Badge[empty="true"] { background: transparent; border: none; }
QProgressBar#RowProgress { border: 1px solid $border; }
/* 2px, not the 1px this rule used to restate: the overlay is APPENDED, so a 1px
   border here would override the base sheet's 2px rest border and drop the focus
   cue below SC 2.4.13's area threshold in exactly the appearance mode that most
   needs it. The package views and the two dialog panels carried no overlay rule
   at all, so theirs are created rather than widened. */
QPlainTextEdit#Log, QPlainTextEdit#ThemeReport, QTextBrowser#ReleaseNotes {
    background: $card; color: $text; border: 2px solid $border;
}
QTableView#PackageTable, QListView#PackageBoard, QListView#PackageLists {
    background: $card; color: $text; border: 2px solid $border;
    selection-background-color: $hclogfocusfill; selection-color: $hclogfocusink;
}
QTableView#PackageTable QHeaderView::section {
    background: $card; color: $text; border: none; border-bottom: 1px solid $border;
}
#PackageFilter, #PackageSummary { background: transparent; }
#SpotlightPanel { background: $card; border: 2px solid $border; border-radius: 14px; }
#FigureBox { background: $card; border: 1px solid $border; border-radius: 10px; }
QLabel#SpotlightHeadline, QLabel#SpotlightAbout, QLabel#FigureLabel,
QLabel#FigureValue { color: $text; }
QLabel#SpotlightNow, QLabel#SpotlightPercent { color: $link; }
QScrollArea#MessageStrip, QWidget#MessageStack { background: transparent; border: none; }
QScrollArea#SettingsScroll, QWidget#SettingsBody { background: transparent; border: none; }
#SizeStrip { qproperty-ink: $text; qproperty-doneFill: $text; qproperty-nowFill: $link; }
/* The cards take the overlay's border for their rims and its link for the
   downloading one's, and the overlay badge's look for the source label. */
QListView#PackageBoard {
    qproperty-doneFill: $text; qproperty-nowFill: $link; qproperty-rim: $border;
    qproperty-labelFill: $card; qproperty-labelInk: $text; qproperty-labelRim: $border;
}
/* The source label takes the overlay badge's look: the card, ringed. The row of the
   package downloading now takes the overlay's checked tab pair. */
QTableView#PackageTable {
    qproperty-labelFill: $card; qproperty-labelInk: $text; qproperty-labelRim: $border;
    qproperty-nowFill: $btn; qproperty-nowInk: $btntext;
}
QScrollArea#RepoScroll { background: transparent; border: 2px solid $border; }
QListWidget#RollbackList { background: $card; color: $text; border: 2px solid $border; }
/* The overlay's surfaces are all `card` or `win`, which it makes one colour, so
   the handle takes `text` at rest and `focus` under the cursor — both already
   measured on those two surfaces. :hover and :pressed are restated because the
   base sheet's pseudo-state rule would otherwise outrank a bare one here. */
QScrollBar::handle { background: $text; }
QScrollBar::handle:hover, QScrollBar::handle:pressed { background: $focus; }
QProgressBar { background: $card; border: 1px solid $border; color: $text; }
QProgressBar::chunk { background: $progchunk; }
QToolTip { background: $card; color: $text; border: 1px solid $border; }

QPushButton#RunBtn, QPushButton#RestartBtn, QPushButton#BannerBtn {
    background: $btn; color: $btntext; border: 2px solid $border; font-weight: 700;
}
QPushButton#RunBtn:hover, QPushButton#RunBtn:pressed,
QPushButton#RestartBtn:hover, QPushButton#BannerBtn:hover {
    background: $btnhov; color: $btntext; border: 2px solid $focus;
}
QPushButton#RunBtn:disabled, QPushButton#BannerBtn:disabled {
    background: $card; color: $text; border: 2px dashed $border;
}
QPushButton#GhostBtn { background: $card; color: $text; border: 2px solid $border; }
QPushButton#GhostBtn:hover   { background: $btn; color: $btntext; border: 2px solid $focus; }
QPushButton#GhostBtn:checked { background: $btn; color: $btntext; border: 2px solid $border; }
QPushButton#GhostBtn:disabled { background: $card; color: $text; border: 2px dashed $border; }
/* The base sheet's qualified tab rules outrank the bare ones above, so the
   overlay restates them: its tabs keep the ghost look, checked on `btn`. */
#PackageFilter QPushButton#GhostBtn { background: $card; color: $text; border: 2px solid $border; }
#PackageFilter QPushButton#GhostBtn:hover {
    background: $btn; color: $btntext; border: 2px solid $focus;
}
#PackageFilter QPushButton#GhostBtn:checked {
    background: $btn; color: $btntext; border: 2px solid $border;
}
/* The banner's own ghost border rules outrank the bare ones too. The overlay's
   banner is plain `card`, so Retry keeps the overlay's ghost colours. */
#WarnBanner QPushButton#GhostBtn { border-color: $border; }
#WarnBanner QPushButton#GhostBtn:hover { border-color: $focus; }
#WarnBanner QPushButton#GhostBtn:disabled { border-color: $border; }
QTabBar#SettingsTabs::tab { background: $card; color: $text; border: 2px solid $border; }
QTabBar#SettingsTabs::tab:hover { background: $btn; color: $btntext; border: 2px solid $focus; }
QTabBar#SettingsTabs::tab:selected { background: $btn; color: $btntext; border: 2px solid $border; }
QComboBox#ThemeCombo { background: $card; color: $text; border: 2px solid $border; }
QComboBox#ThemeCombo:hover { background: $btn; color: $btntext; border: 2px solid $focus; }
QListView#ThemeList { background: $card; color: $text; border: 2px solid $border; }
/* Both lists rest on $card, so a current row takes the pair derived for a current
   item there. The combo rests where a ghost button does and takes the ghost pair
   (ONEUP-0188). */
QListView#ThemeList::item:selected, QListWidget#RollbackList::item:selected {
    background: $hclogfocusfill; color: $hclogfocusink;
}
QLabel#ThemeNote { color: $text; }
QComboBox#ThemeCombo:focus {
    background: $btnhov; color: $btntext; border: 2px solid $btntext;
}
/* Stop takes #RestartBtn's fill here, `btn` — the overlay never carries a literal
   red — keeping the danger token as its border (ONEUP-0239 §4.1.3). Without this
   set the one control that interrupts a running update would be unstyled in the
   one appearance mode that exists for low-vision users. */
QPushButton#StopBtn { background: $btn; color: $btntext; border: 2px solid $errbd; }
QPushButton#StopBtn:hover { background: $btnhov; color: $btntext; border: 2px solid $focus; }
QPushButton#StopBtn:disabled { background: $card; color: $text; border: 2px dashed $errbd; }
/* The window's bar keeps its install-half mark in the overlay's own colours. */
QProgressBar#RunProgress { qproperty-mark: $card; qproperty-emptyMark: $text; }
QPushButton#LinkBtn { color: $link; text-decoration: underline; }
QPushButton#LinkBtn:hover { color: $text; }
QPushButton#LinkBtn:disabled { color: $text; text-decoration: none; }

#RebootBanner { background: $card; border: 2px solid $errbd; }
#InfoBanner   { background: $card; border: 2px solid $infobd; }
#WarnBanner   { background: $card; border: 2px solid $warnbd; }

/* Focus here is mechanism A too, and for the same reason — no outline ring (see
   the base sheet). The overlay's buttons do carry a rest border, but the pixels
   focus moves are the FILL: recolouring that border would not work anyway, since
   $border → $focus measures 1.43:1 dark and 1.87:1 light.
   The primary family's pair is DERIVED. #GhostBtn's is not: $card → $btnhov
   already measures 14.67:1 dark and 11.22:1 light, and deriving it would replace
   that with the smallest blend reaching 3:1 — roughly a fourfold cut. A pair that
   already passes is kept. Its border moves to $btntext rather than $focus, which
   is identical to $btnhov in both overlay palettes and so vanished into the fill.
   Every qualified selector the base sheet uses is restated, because a qualified
   base rule outranks a bare overlay one and would otherwise win. */
/* The current Settings tab rests on $btn, as the primary family does, so it
   takes the pair derived against $btn: the ghost pair's $btnhov measures 1.43:1
   dark and 1.87:1 light against it (ONEUP-0303). A switched-on ghost button
   rests on $btn too, for the same measured reason (ONEUP-0305); its two states
   outrank the ghost :focus rule below, so it wins from here. */
QPushButton#RunBtn:focus, QPushButton#RestartBtn:focus, QPushButton#BannerBtn:focus,
QPushButton#StopBtn:focus,
QTabBar#SettingsTabs::tab:selected:focus,
QPushButton#GhostBtn:checked:focus,
#PackageFilter QPushButton#GhostBtn:checked:focus,
#RowCard QPushButton#GhostBtn:checked:focus,
#DialogButtons QPushButton#GhostBtn:checked:focus,
#WarnBanner QPushButton#GhostBtn:checked:focus {
    background: $hcfocusfill; color: $hcfocusink; border: 2px solid $hcfocusink;
}
QPushButton#GhostBtn:focus,
#PackageFilter QPushButton#GhostBtn:focus,
#RowCard QPushButton#GhostBtn:focus,
#DialogButtons QPushButton#GhostBtn:focus,
#WarnBanner QPushButton#GhostBtn:focus {
    background: $btnhov; color: $btntext; border: 2px solid $btntext;
}
/* The overlay's own link rule is the one that fails outright rather than merely
   weakening: it moves text alone, $link → $text, which is 1.65:1 dark and 1.87:1
   light. No recolour of that text can carry the cue, so it takes a fill. */
QPushButton#LinkBtn:focus,
#RowCard QPushButton#LinkBtn:focus,
#WarnBanner QPushButton#LinkBtn:focus {
    background: $btnhov; color: $btntext;
}
QPlainTextEdit#Log:focus, QTableView#PackageTable:focus, QListView#PackageBoard:focus,
QListView#PackageLists:focus, QScrollArea#RepoScroll:focus, QListWidget#RollbackList:focus,
QPlainTextEdit#ThemeReport:focus, QTextBrowser#ReleaseNotes:focus {
    border-color: $hcbdfocus;
}
""")

# Several keys hold the same value in all eight palettes: the button stop pairs, `accent`,
# the row-ring and banner tints, `btnfg`, `dangerbd`, `tipbd`, `trayidle`, `switchoff`,
# the switch whites and `switchknobrim`. Change one here and in `_LIGHT` and in every
# palette below; the check only fails a pair that falls under its floor.
#
# `ghostbd`, `linkfg`, `linkhov` and `ghosthov` carry values ONEUP-0076 §4.3
# MOVED. The old ones were measured and failed: the light link's #4aa3ff read
# 2.63:1 on its own card against a 4.5:1 bar, and the ghost button's rest border
# 1.62:1 against a 3:1 one.
_DARK = dict(
    win="#0f1216", card="#12161c", header="#f4f7fb", tag="#8b95a5",
    rowcard="#1a1f27", rowhov="#1e242e", tname="#eef2f8", tdesc="#a7b0be",
    badgebg="#20304a", badgefg="#cfe0ff", logbg="#0b0e12", logfg="#cdd6e2",
    logbd="#262d38", status="#c3ccd9", lastrun="#828d9d", amber="#f5a623", progbg="#0c0f13",
    ghostbd="#686e79", ghostfg="#c7d0dd", ghosthov="#4aa3ff",
    linkfg="#4aa3ff", linkhov="#6fb6ff",
    disbg="#262b34", disfg="#aeb7c4",
    tip="#1a1f27", tipfg="#e9edf3", focus="#66b8ff",
    # The painted controls (ONEUP-0027 §4.3). A stylesheet cannot reach these:
    # ToggleSwitch.paintEvent and tray._tray_icon draw them with QPainter.
    # ONEUP-0027 §4.8: the "on" track darkened from #2ecc71 so the white
    # bar-and-circle — the colour-blind cue, and the weakest thing on screen
    # carrying meaning at 2.10:1 — clears 3:1 on it. Per palette, which is
    # what tokenising buys: light needs a darker green than dark does.
    switchon="#26a95e", switchoff="#e74c3c",
    switchmark="#ffffff", switchknob="#ffffff",
    switchtrackrim="#ffffff", switchknobrim="#000000",
        trayidle="#888888",
    # Darkened from #f5a623 (1.79:1 on a light tray panel, and its white rim only
    # 2.03:1 on the badge). Decided with the user 2026-08-24 rather than
    # excepted, even though the badge is composited over the app icon in a
    # panel whose colour the app does not control.
    trayattn="#ba7e1b", trayrim="#ffffff", traymark="#3a2600",
    # The sheet's own former literals.
    btnfg="#ffffff", dangerbd="#e0553f", tipbd="#4aa3ff",
    # Gradients. The two BUTTON fills are authored as stop pairs and built by
    # _vgradient, so the sheet and the focus derivation cannot drift apart;
    # `accent` is the diagonal gradient of the card's frame ring and is authored whole.
    # The row ring's four stops are hex here and composited by `derived_keys`,
    # the way the banner washes below are: the sheet held them as decimal rgba()
    # literals, which no theme could reach and the contrast check could not read
    # (it takes its colours from a token as hex). Values unchanged (ONEUP-0179).
    accent="qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)",
    # `progfill` is the progress bar's fill, a token of its own so a theme can
    # deepen it without moving the frame ring's `accent`. The fill IS the progress,
    # so it is held to 3:1 against its own trough, `progbg` (ONEUP-0198); the
    # dark themes reach that with the accent as it is.
    progfill="qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)",
    rowringtint="#4aa3ff", rowringtint2="#22d3ee",
    rowringhovtint="#68b8ff", rowringhovtint2="#3ae4fa",
    # ONEUP-0027 §4.8, decided with the user 2026-08-24: the TOP stop of each
    # button fill darkened so the white label clears 4.5:1 (SC 1.4.3). It read
    # 2.63:1 on the accent and 3.06:1 on the danger fill — a real defect on the
    # app's most-pressed control. Both bottom stops already cleared and did not
    # move, so the gradient keeps its hue and only its light end deepens.
    # The hover and pressed stops carry the same label, so each failing one was
    # deepened in its own hue to the lightest shade clearing 4.5:1; hover now
    # reads by saturation, not brightness (ONEUP-0391).
    btn_accent_stops=("#3779bd", "#2f6fe0"),
    btn_accent_hov_stops=("#0073e0", "#256eee"),
    btn_accent_press_stops=("#1573db", "#2560c8"),
    btn_danger_stops=("#bf5544", "#d6412a"),
    btn_danger_hov_stops=("#df2e10", "#d83a21"),
    # Banner washes. Each is a hue the sheet composites at two alphas; the
    # warning one is also what the focus derivation blends from, so a theme that
    # moved one and not the other would light a focus cue the banner never wears.
    warntint="#e9b23f", infotint="#4aa3ff", infotint2="#22d3ee", dangertint="#e74c3c",
)
_LIGHT = dict(
    win="#eef1f5", card="#ffffff", header="#1b2027", tag="#5c6673",
    rowcard="#f4f6f9", rowhov="#eaeef3", tname="#1b2027", tdesc="#5c6673",
    badgebg="#dbe8ff", badgefg="#1f4e9c", logbg="#f6f8fa", logfg="#2a2f36",
    logbd="#d5dbe2", status="#3a424d",
    # ONEUP-0027 §4.8: darkened from #8a94a2 (3.07:1 on card, 2.71:1 on win)
    # and #b5730a (3.87:1 on card). Both are body text and there was no
    # reason to except either; §7 knew about `lastrun` and said it must not
    # be discovered by the check and quietly ignored.
    lastrun="#666e78", amber="#996208", progbg="#dfe4ea",
    ghostbd="#848990", ghostfg="#3a424d", ghosthov="#326dab",
    linkfg="#326dab", linkhov="#446f9c",
    disbg="#d5dbe2", disfg="#9aa3ad",
    tip="#ffffff", tipfg="#1b2027", focus="#0b5fd0",
    switchon="#239b56", switchoff="#e74c3c",
    switchmark="#ffffff", switchknob="#ffffff",
    switchtrackrim="#ffffff", switchknobrim="#000000",
        trayidle="#888888",
    # Darkened from #f5a623 (1.79:1 on a light tray panel, and its white rim only
    # 2.03:1 on the badge). Decided with the user 2026-08-24 rather than
    # excepted, even though the badge is composited over the app icon in a
    # panel whose colour the app does not control.
    trayattn="#ba7e1b", trayrim="#ffffff", traymark="#3a2600",
    btnfg="#ffffff", dangerbd="#e0553f", tipbd="#4aa3ff",
    accent="qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)",
    # ONEUP-0198, decided with the user 2026-10-13: the accent read about 1.4:1
    # on the pale trough, so the bar looked empty however far it had got. The
    # light themes deepen the same two hues instead; the trough does not move.
    progfill="qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1e66c8, stop:1 #0e7490)",
    rowringtint="#4aa3ff", rowringtint2="#22d3ee",
    rowringhovtint="#68b8ff", rowringhovtint2="#3ae4fa",
    # ONEUP-0027 §4.8, decided with the user 2026-08-24: the TOP stop of each
    # button fill darkened so the white label clears 4.5:1 (SC 1.4.3). It read
    # 2.63:1 on the accent and 3.06:1 on the danger fill — a real defect on the
    # app's most-pressed control. Both bottom stops already cleared and did not
    # move, so the gradient keeps its hue and only its light end deepens.
    # The hover and pressed stops carry the same label, so each failing one was
    # deepened in its own hue to the lightest shade clearing 4.5:1; hover now
    # reads by saturation, not brightness (ONEUP-0391).
    btn_accent_stops=("#3779bd", "#2f6fe0"),
    btn_accent_hov_stops=("#0073e0", "#256eee"),
    btn_accent_press_stops=("#1573db", "#2560c8"),
    btn_danger_stops=("#bf5544", "#d6412a"),
    btn_danger_hov_stops=("#df2e10", "#d83a21"),
    warntint="#e9b23f", infotint="#4aa3ff", infotint2="#22d3ee", dangertint="#e74c3c",
)

# The six palettes ONEUP-0027 adds, beside the two that already shipped. Each was
# generated by tinting `midnight`/`daylight`'s SURFACES toward a hue and then
# correcting every foreground the check failed — done ONCE, at authoring time,
# with the output frozen here as literals. §9 rejects deriving a palette from a
# hue at RUN time, and for a reason this does not touch: a generated palette has
# no way to satisfy a 3:1 boundary except by luck, so it would need this same
# check anyway. What makes freezing them safe is that INV-2 re-measures every
# one of them on every run. The keys every palette shares are named above `_DARK`.

_CARBON = dict(
    win='#121212', card='#171717', header='#f4f7fb', tag='#8b95a5', rowcard='#202020',
    rowhov='#262626', tname='#eef2f8', tdesc='#a7b0be', badgebg='#353535',
    badgefg='#cfe0ff', logbg='#0e0e0e', logfg='#cdd6e2', logbd='#262d38', status='#c3ccd9',
    lastrun='#828d9d', amber='#f5a623', progbg='#101010', ghostbd='#69707a',
    ghostfg='#c7d0dd', ghosthov='#4ca4ff', linkfg='#4ca4ff', linkhov='#6fb6ff',
    disbg='#2d2d2d', disfg='#aeb7c4', tip='#202020',
    tipfg='#e9edf3', focus='#66b8ff', switchon='#26a95e', switchoff='#e74c3c',
    switchmark='#ffffff', switchknob='#ffffff', switchtrackrim='#ffffff',
    switchknobrim='#000000', trayidle='#888888', trayattn='#d5901f', trayrim='#000000',
    traymark='#241a00', btnfg='#ffffff', dangerbd='#e0553f', tipbd='#4aa3ff',
    accent='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    progfill='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    rowringtint='#4aa3ff', rowringtint2='#22d3ee',
    rowringhovtint='#68b8ff', rowringhovtint2='#3ae4fa',
    btn_accent_stops=('#3779bd', '#2f6fe0'), btn_accent_hov_stops=('#0073e0', '#256eee'),
    btn_accent_press_stops=('#1573db', '#2560c8'), btn_danger_stops=('#bf5544', '#d6412a'),
    btn_danger_hov_stops=('#df2e10', '#d83a21'), warntint='#e9b23f', infotint='#4aa3ff',
    infotint2='#22d3ee', dangertint='#e74c3c'
)

_FOREST = dict(
    win='#0e170e', card='#101e11', header='#f4f7fb', tag='#8b95a5', rowcard='#182918',
    rowhov='#1b311c', tname='#eef2f8', tdesc='#a7b0be', badgebg='#19511b',
    badgefg='#cfe0ff', logbg='#0a130a', logfg='#cdd6e2', logbd='#262d38', status='#c3ccd9',
    lastrun='#828d9d', amber='#f5a623', progbg='#0b140b', ghostbd='#6e757e',
    ghostfg='#c7d0dd', ghosthov='#51a7ff', linkfg='#51a7ff', linkhov='#6fb6ff',
    disbg='#243624', disfg='#aeb7c4', tip='#182918',
    tipfg='#e9edf3', focus='#66b8ff', switchon='#26a95e', switchoff='#e74c3c',
    switchmark='#ffffff', switchknob='#ffffff', switchtrackrim='#ffffff',
    switchknobrim='#000000', trayidle='#888888', trayattn='#c3981c', trayrim='#000000',
    traymark='#241a00', btnfg='#ffffff', dangerbd='#e0553f', tipbd='#4aa3ff',
    accent='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    progfill='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    rowringtint='#4aa3ff', rowringtint2='#22d3ee',
    rowringhovtint='#68b8ff', rowringhovtint2='#3ae4fa',
    btn_accent_stops=('#3779bd', '#2f6fe0'), btn_accent_hov_stops=('#0073e0', '#256eee'),
    btn_accent_press_stops=('#1573db', '#2560c8'), btn_danger_stops=('#bf5544', '#d6412a'),
    btn_danger_hov_stops=('#df2e10', '#d83a21'), warntint='#e9b23f', infotint='#4aa3ff',
    infotint2='#22d3ee', dangertint='#e74c3c'
)

_PLUM = dict(
    win='#150e17', card='#1a101e', header='#f4f7fb', tag='#8b95a5', rowcard='#251829',
    rowhov='#2b1b31', tname='#eef2f8', tdesc='#a7b0be', badgebg='#431951',
    badgefg='#cfe0ff', logbg='#110a13', logfg='#cdd6e2', logbd='#262d38', status='#c3ccd9',
    lastrun='#828d9d', amber='#f5a623', progbg='#120b14', ghostbd='#666d77',
    ghostfg='#c7d0dd', ghosthov='#4aa3ff', linkfg='#4aa3ff', linkhov='#6fb6ff',
    disbg='#322436', disfg='#aeb7c4', tip='#251829',
    tipfg='#e9edf3', focus='#66b8ff', switchon='#26a95e', switchoff='#e74c3c',
    switchmark='#ffffff', switchknob='#ffffff', switchtrackrim='#ffffff',
    switchknobrim='#000000', trayidle='#888888', trayattn='#de6920', trayrim='#000000',
    traymark='#241a00', btnfg='#ffffff', dangerbd='#e0553f', tipbd='#4aa3ff',
    accent='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    progfill='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    rowringtint='#4aa3ff', rowringtint2='#22d3ee',
    rowringhovtint='#68b8ff', rowringhovtint2='#3ae4fa',
    btn_accent_stops=('#3779bd', '#2f6fe0'), btn_accent_hov_stops=('#0073e0', '#256eee'),
    btn_accent_press_stops=('#1573db', '#2560c8'), btn_danger_stops=('#bf5544', '#d6412a'),
    btn_danger_hov_stops=('#df2e10', '#d83a21'), warntint='#e9b23f', infotint='#4aa3ff',
    infotint2='#22d3ee', dangertint='#e74c3c'
)

_PAPER = dict(
    win='#f6f3ed', card='#ffffff', header='#1b2027', tag='#5c6673', rowcard='#faf8f3',
    rowhov='#f4f0e9', tname='#1b2027', tdesc='#5c6673', badgebg='#fff3db',
    badgefg='#1f4e9c', logbg='#fbf9f5', logfg='#2a2f36', logbd='#d5dbe2', status='#3a424d',
    lastrun='#666e78', amber='#9b6308', progbg='#ece7dd', ghostbd='#858b91',
    ghostfg='#3a424d', ghosthov='#326dab', linkfg='#326dab', linkhov='#446f9c',
    disbg='#e4ded3', disfg='#9aa3ad', tip='#ffffff',
    tipfg='#1b2027', focus='#0b5fd0', switchon='#239b56', switchoff='#e74c3c',
    switchmark='#ffffff', switchknob='#ffffff', switchtrackrim='#ffffff',
    switchknobrim='#000000', trayidle='#888888', trayattn='#a86918', trayrim='#000000',
    traymark='#241a00', btnfg='#ffffff', dangerbd='#e0553f', tipbd='#4aa3ff',
    accent='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    progfill='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1e66c8, stop:1 #0e7490)',
    rowringtint='#4aa3ff', rowringtint2='#22d3ee',
    rowringhovtint='#68b8ff', rowringhovtint2='#3ae4fa',
    btn_accent_stops=('#3779bd', '#2f6fe0'), btn_accent_hov_stops=('#0073e0', '#256eee'),
    btn_accent_press_stops=('#1573db', '#2560c8'), btn_danger_stops=('#bf5544', '#d6412a'),
    btn_danger_hov_stops=('#df2e10', '#d83a21'), warntint='#e9b23f', infotint='#4aa3ff',
    infotint2='#22d3ee', dangertint='#e74c3c'
)

_SKY = dict(
    win='#edf3f6', card='#ffffff', header='#1b2027', tag='#5c6673', rowcard='#f3f7fa',
    rowhov='#e8f0f5', tname='#1b2027', tdesc='#5c6673', badgebg='#dbf2ff',
    badgefg='#1f4e9c', logbg='#f5f9fb', logfg='#2a2f36', logbd='#d5dbe2', status='#3a424d',
    lastrun='#666e78', amber='#996208', progbg='#dde7ec', ghostbd='#848990',
    ghostfg='#3a424d', ghosthov='#326dab', linkfg='#326dab', linkhov='#446f9c',
    disbg='#d3dee4', disfg='#9aa3ad', tip='#ffffff',
    tipfg='#1b2027', focus='#0b5fd0', switchon='#239b56', switchoff='#e74c3c',
    switchmark='#ffffff', switchknob='#ffffff', switchtrackrim='#ffffff',
    switchknobrim='#000000', trayidle='#888888', trayattn='#a48818', trayrim='#000000',
    traymark='#241a00', btnfg='#ffffff', dangerbd='#e0553f', tipbd='#4aa3ff',
    accent='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    progfill='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1e66c8, stop:1 #0e7490)',
    rowringtint='#4aa3ff', rowringtint2='#22d3ee',
    rowringhovtint='#68b8ff', rowringhovtint2='#3ae4fa',
    btn_accent_stops=('#3779bd', '#2f6fe0'), btn_accent_hov_stops=('#0073e0', '#256eee'),
    btn_accent_press_stops=('#1573db', '#2560c8'), btn_danger_stops=('#bf5544', '#d6412a'),
    btn_danger_hov_stops=('#df2e10', '#d83a21'), warntint='#e9b23f', infotint='#4aa3ff',
    infotint2='#22d3ee', dangertint='#e74c3c'
)

_SAND = dict(
    win='#f8f2eb', card='#ffffff', header='#1b2027', tag='#5c6673', rowcard='#fbf7f2',
    rowhov='#f6efe7', tname='#1b2027', tdesc='#5c6673', badgebg='#ffeedb',
    badgefg='#1f4e9c', logbg='#fcf8f4', logfg='#2a2f36', logbd='#d5dbe2', status='#3a424d',
    lastrun='#666e78', amber='#9b6308', progbg='#eee5db', ghostbd='#858b91',
    ghostfg='#3a424d', ghosthov='#326dab', linkfg='#326dab', linkhov='#446f9c',
    disbg='#e7dcd0', disfg='#9aa3ad', tip='#ffffff',
    tipfg='#1b2027', focus='#0b5fd0', switchon='#239b56', switchoff='#e74c3c',
    switchmark='#ffffff', switchknob='#ffffff', switchtrackrim='#ffffff',
    switchknobrim='#000000', trayidle='#888888', trayattn='#c7681d', trayrim='#000000',
    traymark='#241a00', btnfg='#ffffff', dangerbd='#e0553f', tipbd='#4aa3ff',
    accent='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4aa3ff, stop:1 #22d3ee)',
    progfill='qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1e66c8, stop:1 #0e7490)',
    rowringtint='#4aa3ff', rowringtint2='#22d3ee',
    rowringhovtint='#68b8ff', rowringhovtint2='#3ae4fa',
    btn_accent_stops=('#3779bd', '#2f6fe0'), btn_accent_hov_stops=('#0073e0', '#256eee'),
    btn_accent_press_stops=('#1573db', '#2560c8'), btn_danger_stops=('#bf5544', '#d6412a'),
    btn_danger_hov_stops=('#df2e10', '#d83a21'), warntint='#e9b23f', infotint='#4aa3ff',
    infotint2='#22d3ee', dangertint='#e74c3c'
)


# High-contrast palettes: pure black/white surfaces and text (21:1), one saturated
# focus/attention hue, and no dimmed secondary text — "dim" grey is the first thing
# that fails for a low-vision user, so HC deliberately has none.
# `progchunk` is the progress bar's FILL, and it is its own token rather than
# `text` so that text on it could be read: this mid-grey clears 4.5:1 under `text`
# and 3:1 against the trough. No bar shows text now; the caption is a label under
# it (ONEUP-0163).
_HC_DARK = dict(
    win="#000000", card="#000000", text="#ffffff", border="#ffffff",
    focus="#ffd400", btn="#ffffff", btntext="#000000", btnhov="#ffd400",
    link="#7fd4ff", errbd="#ff8080", warnbd="#ffd400", infobd="#7fd4ff",
    progchunk="#767676",
)
_HC_LIGHT = dict(
    win="#ffffff", card="#ffffff", text="#000000", border="#000000",
    focus="#0000cc", btn="#000000", btntext="#ffffff", btnhov="#0000cc",
    link="#0000cc", errbd="#a00000", warnbd="#7a4f00", infobd="#00008b",
    progchunk="#757575",
)


class Theme:
    """`(id, label, base, palette)` — ONEUP-0027 §4.1.

    `base` is what decides which of the two high-contrast overlays is appended;
    nothing else reads it. Follow system does not: `system_theme` picks its two
    themes by id. The `id` is what gets stored and never changes; the `label` is
    what Settings shows and is translatable (ONEUP-0032). A named theme is ONE
    palette, not a light/dark pair — choosing one means choosing not to follow the
    desktop, which is what Follow system is for.
    """

    __slots__ = ("base", "id", "label", "palette")

    def __init__(self, id_: str, label: str, base: str, palette: dict):
        self.id, self.label, self.base, self.palette = id_, label, base, palette

    @property
    def dark(self) -> bool:
        return self.base == "dark"


SYSTEM = "system"          # not a theme but a MODE, and the initial default

THEMES: list[Theme] = [
    Theme("midnight", "Midnight", "dark", _DARK),
    Theme("carbon", "Carbon", "dark", _CARBON),
    Theme("forest", "Forest", "dark", _FOREST),
    Theme("plum", "Plum", "dark", _PLUM),
    Theme("daylight", "Daylight", "light", _LIGHT),
    Theme("paper", "Paper", "light", _PAPER),
    Theme("sky", "Sky", "light", _SKY),
    Theme("sand", "Sand", "light", _SAND),
]
BY_ID = {th.id: th for th in THEMES}

# The user's own themes by id, filled by `theme_file` (ONEUP-0586). Kept apart from
# THEMES, so a sweep over the themes OneUp ships never takes in one it does not.
IMPORTED: dict[str, Theme] = {}
IMPORTED_PREFIX = "user-"      # every imported theme's id starts so; no built-in one does

# The reference set is `midnight`'s key set — not a list written down here, which
# would rot the first time a token was added (§4.1). The high-contrast overlay is
# deliberately NOT part of it: §7 keeps it an overlay rather than a theme.
REFERENCE_KEYS = frozenset(_DARK)


def resolve(theme_id: str) -> Theme | None:
    """The theme an id names, or None for Follow system and anything unknown.

    Qt returns whatever is stored, valid or not — a `theme` key holding
    `Forrest`, or an id from a later version, comes back verbatim — so the
    default argument is NOT the fallback and the lookup has to be explicit.
    """
    return BY_ID.get(theme_id) or IMPORTED.get(theme_id)


def _tint(stops, palette: dict) -> tuple[str, str]:
    """A banner wash's two ground colours, composited over the card."""
    return tuple(composite(palette[token], alpha, palette["card"]) for token, alpha in stops)


def _washes(name: str, stops, palette: dict) -> dict:
    """The same wash as the sheet's `<name>wash1` and `<name>wash2`."""
    return {f"{name}wash{n}": _rgba(palette[token], f"{alpha:.2f}")
            for n, (token, alpha) in enumerate(stops, 1)}


def warn_tint(palette: dict) -> tuple[str, str]:
    """The warning banner's two ground colours."""
    return _tint(WARN_TINT_STOPS, palette)


def info_tint(palette: dict) -> tuple[str, str]:
    """The information banner's two ground colours."""
    return _tint(INFO_TINT_STOPS, palette)


def danger_tint(palette: dict) -> tuple[str, str]:
    """The reboot banner's two ground colours."""
    return _tint(DANGER_TINT_STOPS, palette)


# The surface families a focus fill is derived for, each as (key prefix, the name
# `focus_report` shows, the palette tokens it rests on). The first token is what the
# fill is derived from; the fill must clear 3:1 on every one. `"warn"` stands for the
# warning banner's two composited ground colours. `focus_keys` and `focus_report`
# both read this table, so a family added here is derived and measured.
_FOCUS_FAMILIES = (
    # The header and action-row ghost buttons and the three link buttons that sit
    # directly on the card. (Stop takes the danger gradient's pair, not this one.)
    ("focus", "ghost / link on the card", ("card",)),
    # A row's two hover states: every SettingsDialog row's ghost button and the
    # repository dialog's Remove link. A fill derived from `rowcard` alone measures
    # 2.83:1 on `rowhov`.
    ("rowfocus", "row buttons", ("rowcard", "rowhov")),
    # A dialog's own Close / Cancel, in its button strip rather than a row.
    ("winfocus", "dialog Close / Cancel, Settings tabs", ("win",)),
    # The current package in a focused package view, drawn by its delegate
    # (ONEUP-0260 §4.5). An item is not a widget, so the fill reaches the views as
    # their selection colours. The rollback dialog's chosen restore point rests on the
    # same surface and takes the same pair.
    ("logfocus", "current package / restore point", ("logbg",)),
    # Inside the warning banner: `warn_copy_btn` and, since ONEUP-0064, `retry_btn`.
    ("warnfocus", "warning-banner buttons", "warn"),
    # The checked package tab, which rests on its own `ghosthov` fill (ONEUP-0239 §4.8).
    ("tabfocus", "checked package tab", ("ghosthov",)),
)


def _family_surfaces(palette: dict, tokens) -> tuple[str, ...]:
    return warn_tint(palette) if tokens == "warn" else tuple(palette[t] for t in tokens)


def focus_keys(palette: dict) -> dict:
    """Every derived focus pair for one BASE palette.

    One entry per control family of `docs/specs/ONEUP-0076-ringless-focus-cue.md`
    §4.2, keyed by the surface the family rests on rather than by object name —
    three object names share the `card` pair, and one object name (`#LinkBtn`)
    spans three surfaces. The sheet resolves that with a qualified selector; this
    table resolves it by not caring what the control is called.
    """
    keys: dict[str, str] = {}
    for name, _control, tokens in _FOCUS_FAMILIES:
        surfaces = _family_surfaces(palette, tokens)
        fill, ink = derive_focus(surfaces[0], surfaces, label=name)
        keys[name + "fill"] = fill
        keys[name + "ink"] = ink
    # Mechanism B — the panels that hold their own scrolling content. Recolouring
    # every pixel would recolour the CONTENT, so what moves is an existing 2px
    # rest border. No ink: their text does not move.
    keys["logbdfocus"], _ = derive_focus(
        palette["logbd"], (palette["logbd"],), label="logbd")
    # The two gradient fills.
    for name, stops in (("accentfocus", palette["btn_accent_stops"]),
                        ("dangerfocus", palette["btn_danger_stops"])):
        fills, ink = derive_focus_gradient(stops, label=name)
        keys[name] = _vgradient(fills)
        keys[name + "ink"] = ink
    # The painted switch. Its fill carries a second constraint nothing else has:
    # the state shape is drawn ON the track, so the focused track must also clear
    # 3:1 against the white mark and the white knob, or the one colour-independent
    # cue this app has stops reading.
    # The surface set is BOTH white things drawn on the track — the state shape
    # and the knob — which ONEUP-0027 §4.3 splits into two themeable tokens. A
    # focused track measured against only one of them can swallow the other.
    for name, key in (("switchfocuson", "switchon"), ("switchfocusoff", "switchoff")):
        track = palette[key]
        keys[name], _ = derive_focus(
            track, (track, palette["switchmark"], palette["switchknob"]), label=name)
    return keys


def hc_focus_keys(hc: dict) -> dict:
    """The overlay's derived pairs.

    Only the primary button family and the mechanism-B borders are derived. The
    overlay's own `#GhostBtn` focus pair — `$card` → `$btnhov` — already measures
    14.67:1 dark and 11.22:1 light, and §4.1's floor keeps a pair that passes:
    "the smallest blend reaching 3:1" would WEAKEN those roughly fourfold, in the
    one appearance mode that exists for low-vision users.
    """
    fill, ink = derive_focus(hc["btn"], (hc["btn"],), label="hc primary")
    border, _ = derive_focus(hc["border"], (hc["border"],), label="hc panel border")
    # The overlay repaints the package views on `card`, so their current item's
    # fill is derived from it (ONEUP-0260 §4.5).
    item, item_ink = derive_focus(hc["card"], (hc["card"],), label="hc current package")
    return dict(hcfocusfill=fill, hcfocusink=ink, hcbdfocus=border,
                hclogfocusfill=item, hclogfocusink=item_ink)


def focus_report(theme, high_contrast: bool = False) -> list[dict]:
    """Every colour pair the focus contract measures, for one theme.

    A pure computation — no rendering and no screenshot — which is what lets it
    run over a palette nobody has written yet, and what makes ONEUP-0076 §4.3 the
    output of a check rather than a table somebody transcribed. Each row carries
    the floor it is held to, so the caller asserts rather than re-deciding:
    3:1 for an indicator or a boundary (SC 2.4.13, SC 1.4.11), 4.5:1 for text
    (SC 1.4.3).

    A translucent rest colour is composited over the token beneath it first, and a
    gradient is sampled at 101 points down its length rather than at its two
    stops, because a gradient is governed by its worst pixel.
    """
    rows: list[dict] = []

    def add(control, kind, value, against, floor):
        rows.append(dict(control=control, kind=kind, value=value, against=against,
                         ratio=contrast(value, against), floor=floor))

    if high_contrast:
        hc = dict(_HC_DARK if theme.dark else _HC_LIGHT)
        hc.update(hc_focus_keys(hc))
        primary = "primary family, Settings tabs, switched-on ghost (HC)"
        add(primary, "fill", hc["hcfocusfill"], hc["btn"], FOCUS_MIN)
        add(primary, "ink", hc["hcfocusink"], hc["hcfocusfill"], INK_MIN)
        add(primary, "border", hc["hcfocusink"], hc["hcfocusfill"], FOCUS_MIN)
        # The overlay's ghost pair is KEPT, not derived — it already clears 3:1 by
        # a wide margin, and §4.1's floor supplies a cue rather than replacing one.
        add("ghost family (HC)", "fill", hc["btnhov"], hc["card"], FOCUS_MIN)
        add("ghost family (HC)", "ink", hc["btntext"], hc["btnhov"], INK_MIN)
        add("ghost family (HC)", "border", hc["btntext"], hc["btnhov"], FOCUS_MIN)
        add("panel border (HC)", "border", hc["hcbdfocus"], hc["border"], FOCUS_MIN)
        # The checked package tab rests on `btn`, as the switched-on ghost does.
        add("checked package tab (HC)", "fill", hc["hcfocusfill"], hc["btn"], FOCUS_MIN)
        add("current package (HC)", "fill", hc["hclogfocusfill"], hc["card"], FOCUS_MIN)
        add("current package (HC)", "ink", hc["hclogfocusink"], hc["hclogfocusfill"],
            INK_MIN)
        # The theme list's and the restore points' current rows, on `card` too.
        add("theme list / restore point, current row (HC)", "fill",
            hc["hclogfocusfill"], hc["card"], FOCUS_MIN)
        return rows

    palette = dict(theme.palette)
    palette.update(derived_keys(palette))
    keys = focus_keys(palette)
    tint = warn_tint(palette)
    # Mechanism A, the surface families. The fill is measured against EVERY
    # surface the family rests on, which is the whole point of the rule: a fill
    # derived from `rowcard` alone measures 2.83:1 on `rowhov`.
    for prefix, control, tokens in _FOCUS_FAMILIES:
        surfaces = _family_surfaces(palette, tokens)
        fill, ink = keys[prefix + "fill"], keys[prefix + "ink"]
        for s in surfaces:
            add(control, "fill", fill, s, FOCUS_MIN)
        add(control, "ink", ink, fill, INK_MIN)
        # A control that keeps a rest border while its fill moves gives that
        # border the INK. It cannot keep its rest colour: `ghostbd` and the fill
        # are the smallest blend in the same direction, so they land on the same
        # luminance and measure about 1:1 against each other.
        add(control, "border", ink, fill, FOCUS_MIN)
    for control, prefix, stops in (
            ("Run / banner button", "accentfocus", palette["btn_accent_stops"]),
            ("Restart / Stop button", "dangerfocus", palette["btn_danger_stops"])):
        fills, _ = derive_focus_gradient(stops)
        rest, focused = _samples(*stops), _samples(*fills)
        for r, f in zip(rest, focused, strict=True):
            add(control, "fill", _hex(f), _hex(r), FOCUS_MIN)
            add(control, "ink", keys[prefix + "ink"], _hex(f), INK_MIN)
    for control, key, track in (("switch, on", "switchfocuson", palette["switchon"]),
                                ("switch, off", "switchfocusoff", palette["switchoff"])):
        add(control, "fill", keys[key], track, FOCUS_MIN)
        # The one control whose fill is constrained by something drawn ON it: the
        # state shape and the knob are both white, and a track that swallowed them
        # would take the only colour-independent cue this app has with it.
        add(control, "state shape", palette["switchmark"], keys[key], FOCUS_MIN)
        add(control, "knob", palette["switchknob"], keys[key], FOCUS_MIN)
    add("log / package / dialog panels", "border",
        keys["logbdfocus"], palette["logbd"], FOCUS_MIN)
    # The theme picker's current row: the card's pair, on the popup's own `card`.
    add("theme list, current row", "fill", keys["focusfill"], palette["card"], FOCUS_MIN)
    add("theme list, current row", "ink", keys["focusink"], keys["focusfill"], INK_MIN)

    # The rest and hover colours this item MOVED, on every surface they land on
    # — not only `card`. An ink measured against the card alone reads 4.53:1 and
    # 3.89:1 on a row, so the surface set is what makes this assertion mean
    # anything. The ghost border is here rather than with the palette-wide sweep
    # because its `:hover` value shares one literal with the ink it moves with.
    surfaces = (palette["card"], palette["rowcard"], palette["rowhov"], *tint)
    for control, colour, floor in (("link button, rest", palette["linkfg"], INK_MIN),
                                   ("link button, hover", palette["linkhov"], INK_MIN),
                                   ("ghost button, hover ink", palette["ghosthov"], INK_MIN)):
        for s in surfaces:
            add(control, "text", colour, s, floor)
    add("ghost button, rest border", "border", palette["ghostbd"], palette["card"], FOCUS_MIN)
    add("ghost button, hover border", "border", palette["ghosthov"],
        palette["card"], FOCUS_MIN)
    return rows


def _font_metrics(scale: float) -> dict:
    """Font sizes (in pt) and the two text-bounding metrics, for `scale`.

    Sizes are derived from the DESKTOP's default point size so OneUp follows the
    system font setting; `scale` is the user's own text-size choice on top. The
    clamp defends against Qt's "font was specified in pixels" sentinel — that is
    -1, which is TRUTHY, so `pointSizeF() or 10.0` would silently pass it through
    and emit negative point sizes that Qt discards, leaving the app unstyled.
    """
    base = QFontInfo(QApplication.font()).pointSizeF() if QApplication.instance() else 0.0
    if not 6.0 <= base <= 30.0:
        base = 10.0
    metrics = {k: f"{base * mult * scale:.1f}pt" for k, mult in _FONT_SCALE.items()}
    metrics["badgepad"] = f"{round(2 * scale)}px {round(9 * scale)}px"
    metrics["progmin"] = f"{round(20 * scale)}px"
    return metrics


# One derivation per distinct palette. It is a pure function of the palette, and most of
# its cost is the focus half's two gradients, up to 200 steps of 101 samples each, while
# a theme change asked for it twice (ONEUP-0180).
_DERIVED: dict = {}


def derived_keys(palette: dict) -> dict:
    """Everything `build_theme` computes from an authored palette.

    Kept separate from `build_theme` so the contrast check can reach exactly the
    key set the sheet is substituted with — ONEUP-0027 INV-4's universe is the
    authored keys plus these, and a check that iterated only the authored ones
    would exempt the tokens no theme author ever sees.

    Remembered per palette, and a fresh copy returned each time, so a caller that
    edits the result cannot change what the next caller gets. A derivation that
    raises is not remembered, so an unusable palette fails every time it is asked.
    """
    key = tuple(sorted(palette.items()))
    if key not in _DERIVED:
        _DERIVED[key] = _derive_keys(palette)
    return dict(_DERIVED[key])


def _derive_keys(palette: dict) -> dict:
    keys = {
        # The button fills, built from the stop pairs the palette authors so the
        # sheet and the focus derivation cannot disagree about what is painted.
        "btn_accent": _vgradient(palette["btn_accent_stops"]),
        "btn_accent_hov": _vgradient(palette["btn_accent_hov_stops"]),
        "btn_accent_press": _vgradient(palette["btn_accent_press_stops"]),
        "btn_danger": _vgradient(palette["btn_danger_stops"]),
        "btn_danger_hov": _vgradient(palette["btn_danger_hov_stops"]),
        # The banner washes, at the alphas the contrast check composites with.
        **_washes("warn", WARN_TINT_STOPS, palette),
        "warnbd2": _rgba(palette["warntint"], "0.6"),
        **_washes("info", INFO_TINT_STOPS, palette),
        "infobd2": _rgba(palette["infotint"], "0.55"),
        **_washes("danger", DANGER_TINT_STOPS, palette),
        # The task row's ring and its hover, composited here for the same reason
        # the washes are: the alphas belong to the sheet, the hues to the palette.
        "rowring": ("qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                    f"stop:0 {_rgba(palette['rowringtint'], '0.65')}, "
                    f"stop:1 {_rgba(palette['rowringtint2'], '0.50')})"),
        "rowringhov": ("qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                       f"stop:0 {_rgba(palette['rowringhovtint'], '1.0')}, "
                       f"stop:1 {_rgba(palette['rowringhovtint2'], '0.85')})"),
        # The checked package tab's label, black or white on its `ghosthov` fill.
        "tabink": _ink_for([palette["ghosthov"]]),
        # Retry's rest border. It rests on the warning banner's wash, not on the
        # card `ghostbd` is authored for, and in the dark themes measured about
        # 2.4:1 there (ONEUP-0123).
        "warnghostbd": _border_on(palette["ghostbd"], warn_tint(palette),
                                  label="warnghostbd"),
    }
    # The focus pairs are computed rather than authored, so a palette gets its
    # cue with no further work — and fails loudly if it cannot have one, rather
    # than shipping a fill that does not read.
    keys.update(focus_keys({**palette, **keys}))
    return keys


_CURRENT_PALETTE: dict = {}


def current_palette() -> dict:
    """The palette `apply_app_theme` last resolved — authored keys plus derived.

    A painted widget calls this; it never binds a colour at import, because a
    name bound with `from … import` keeps its own copy and would leave the
    control on the colour it had at start-up (ONEUP-0034 §4.4, applied to
    colours). Returns the BASE palette: the high-contrast overlay is never
    merged in, because the painted widgets need base keys under high contrast
    (`switchtrackrim`, `switchknobrim`) and the overlay's smaller key set
    collapses many base tokens onto a few. A painter that needs to know whether
    high contrast is on reads the `highContrast` property the sheet hands it.

    Falls back to the dark palette before the first `apply_app_theme` — a
    painter constructed in a test, or during start-up, gets colours rather than
    a KeyError.
    """
    return _CURRENT_PALETTE or {**_DARK, **derived_keys(_DARK)}


def build_theme(theme, scale: float = 1.0, high_contrast: bool = False) -> str:
    """The stylesheet for one theme.

    Takes the THEME, not a `dark` flag: with eight palettes chosen by id there is
    nothing for a boolean to select. `True`/`False` are still accepted and mean
    `midnight`/`daylight`, because the suite and the focus report ask for a base
    palette by name and a second entry point would be a second thing to keep
    right.
    """
    if isinstance(theme, bool):
        theme = BY_ID["midnight" if theme else "daylight"]
    palette = dict(theme.palette)
    palette.update(derived_keys(palette))
    metrics = _font_metrics(scale)
    palette.update(metrics)
    qss = _QSS.substitute(palette)
    if high_contrast:
        # The overlay is picked from the theme's `base` — §4.1's fourth field,
        # which exists for exactly this.
        hc = dict(_HC_DARK if theme.dark else _HC_LIGHT)
        hc.update(hc_focus_keys(hc))
        hc.update(metrics)
        qss += _HC_QSS.substitute(hc)
    return qss


# Set when a theme could not be applied, so the picker can say so rather than
# leaving a control that silently does nothing (§4.5, INV-13). Read and cleared
# by the picker; the console line is not a user-visible report.
last_theme_error: str = ""


def system_theme(app: QApplication):
    """What Follow system resolves to right now."""
    return BY_ID["midnight" if current_is_dark(app) else "daylight"]


def chosen_theme(app: QApplication):
    """The theme the stored preference names, and whether it was recognised.

    An unrecognised id — a downgrade, a hand-edited config, a theme from a later
    version — starts in Follow system and the STORED VALUE IS LEFT ALONE, so a
    user who downgrades, starts once and upgrades again gets their theme back.
    """
    stored = QSettings("OneUp", "OneUp").value("theme", SYSTEM)
    if stored == SYSTEM:
        return system_theme(app), True
    theme = resolve(str(stored))
    if theme is None:
        return system_theme(app), False
    return theme, True


# True while `readable` paints the app in a built-in theme over an imported one.
_painting_readable = False


@contextlib.contextmanager
def readable(app: QApplication):
    """Paint the whole app in Follow system's colours while an imported theme is in use,
    and in the stored theme again on the way out, whatever happened (ONEUP-0586 §4.7). A
    question about a theme that cannot be read must not be asked in it. The setting is
    never written. With a built-in theme in use this does nothing."""
    global _painting_readable
    if _painting_readable or chosen_theme(app)[0].id not in IMPORTED:
        yield
        return
    _painting_readable = True
    try:
        apply_app_theme(app)
        yield
    finally:
        _painting_readable = False
        apply_app_theme(app)


def _unknown_theme_note(stored: str) -> str:
    """What the picker says about a stored id that names no theme. Only an imported one
    gets a message: its file has gone or cannot be read, and the user can act on that."""
    if not stored.startswith(IMPORTED_PREFIX):
        return ""
    return QCoreApplication.translate(
        "theme", "The colour theme you chose is missing or its file cannot be used, so "
        "OneUp follows your desktop instead. “Your themes” below shows any file with a "
        "problem.")


# What the frame round the theme picker's open list is coloured with now.
_popup_card: QColor | None = None


def _colour_popup_frame(app: QApplication, theme, high_contrast: bool) -> None:
    """Give the frame round the theme picker's open list the list's own colour. It shows
    above and below the rows, and took the desktop's colour: a white band in a dark theme
    (ONEUP-0587). Qt keeps style sheets off this one widget, so only a palette reaches it."""
    global _popup_card
    overlay = _HC_DARK if theme.dark else _HC_LIGHT
    _popup_card = QColor((overlay if high_contrast else theme.palette)["card"])
    keep_popup_frame(app)


def keep_popup_frame(app: QApplication) -> None:
    """Give that frame its colour again if it has lost it. Qt drops the frame's palette
    whenever the desktop's colours change, then sends the signal `app.main` ties this to."""
    current = app.palette("QComboBoxPrivateContainer")
    roles = (QPalette.ColorRole.Window, QPalette.ColorRole.Base)
    # Setting it is itself such a change, so a frame already right is left alone.
    if _popup_card is None or all(current.color(role) == _popup_card for role in roles):
        return
    pal = QPalette(app.palette())
    for role in roles:
        pal.setColor(role, _popup_card)
    app.setPalette(pal, "QComboBoxPrivateContainer")


def apply_app_theme(app: QApplication):
    """Install the stylesheet for the chosen theme plus the user's accessibility
    preferences. The single place the QSS is applied — startup, a light/dark
    switch, the picker and the two Settings controls all route through here, so a
    change takes effect live with no restart and no window rebuild."""
    global _CURRENT_PALETTE, last_theme_error
    s = QSettings("OneUp", "OneUp")
    theme, known = (system_theme(app), True) if _painting_readable else chosen_theme(app)
    scale = TEXT_SCALES[text_scale_index(
        float(s.value("text_scale", 1.0, type=float)))][1]
    high_contrast = bool(s.value("high_contrast", False, type=bool))
    try:
        qss = build_theme(theme, scale=scale, high_contrast=high_contrast)
    except FocusDerivationError as exc:
        # A palette whose surfaces are too far apart for any one fill to clear
        # 3:1 against all of them has no focus cue, and half-applying it would
        # ship the state ONEUP-0076 exists to end. Now that `build_theme` takes a
        # theme there is somewhere to fall back TO, which is what §4.5 asks for:
        # Follow system, the stored id left alone, and the user told.
        fallback = system_theme(app)
        last_theme_error = QCoreApplication.translate(
            "theme", "{theme} could not be applied and was skipped: {reason}").format(
                theme=theme.label, reason=exc)
        if fallback.id == theme.id:
            print(f"OneUp: unusable theme — {exc}; the installed style stays")
            # The fallback IS what failed. Apply nothing and keep the sheet
            # already installed, which preserves the user's text size and
            # high-contrast choice — dropping those would take away the one
            # appearance mode that exists for low-vision users.
            return
        print(f"OneUp: unusable theme — {exc}; falling back to Follow system")
        theme = fallback
        try:
            qss = build_theme(theme, scale=scale, high_contrast=high_contrast)
        except FocusDerivationError as exc2:
            # The fallback cannot be derived either. No built-in theme reaches
            # this; the app must still not die of it, so the installed sheet stays.
            print(f"OneUp: the fallback theme is unusable too — {exc2}")
            return
    else:
        last_theme_error = "" if known else _unknown_theme_note(str(s.value("theme")))
    base = dict(theme.palette)
    base.update(derived_keys(base))
    _CURRENT_PALETTE = base
    app.setStyleSheet(qss)
    _colour_popup_frame(app, theme, high_contrast)
    # Setting the sheet re-polishes the widgets it styles, but a painter reading
    # `current_palette()` is not styled by it — nothing tells the switch its
    # colours moved. So repaint what the sheet cannot reach. This reaches the
    # switches through their parents; the tray icon has no parent and is rebuilt
    # by its own window (INV-8).
    for w in app.topLevelWidgets():
        w.update()


def current_is_dark(app: QApplication) -> bool:
    """Follow the desktop's colour scheme (Qt 6.5+); default to dark if unknown."""
    try:
        return app.styleHints().colorScheme() != Qt.ColorScheme.Light
    except AttributeError:      # a Qt older than 6.5 has neither name
        return True


def card_inside(border: QFrame) -> QFrame:
    """Nest the #RowCard that paints a #RowBorder's interior, and return it.

    RowBorder is a BORDER, not a surface: the high-contrast sheet fills it solid
    ($border — white in HC dark) and only the RowCard child painting over it leaves
    the 1px edge showing. A row that uses RowBorder alone therefore renders as a
    solid white block with unreadable text (ONEUP-0088). Put every row's content
    inside the frame this returns, never in the RowBorder itself.
    """
    outer = QVBoxLayout(border)
    outer.setContentsMargins(1, 1, 1, 1)   # 1px gradient border
    outer.setSpacing(0)
    inner = QFrame()
    inner.setObjectName("RowCard")
    outer.addWidget(inner)
    return inner


def _app_icon() -> QIcon:
    """Prefer the installed theme icon (set once the .desktop/icon are in place,
    and inside a package); fall back to the bundled asset when running from a
    git checkout."""
    icon = QIcon.fromTheme(APP_ID)
    if icon.isNull():
        asset = paths.HERE / "data" / f"{APP_ID}.svg"
        if asset.exists():
            icon = QIcon(str(asset))
    return icon
