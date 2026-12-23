"""A theme as a file: reading one, writing one, and OneUp's own folder of them.

`docs/specs/ONEUP-0586-custom-themes.md` §4.1 to §4.4 is the contract, and
`docs/making-a-theme.md` the guide. A file comes from anywhere, and its colours end up in
the stylesheet, so only a value that is a colour gets through and the name never does.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QFile, QSettings

from . import contrast, paths, theme
from .theme import Theme

FORMAT = 1
MAX_BYTES = 64 * 1024
MAX_NAME = 40
MAX_THEMES = 20

_COLOUR = re.compile(r"\A#[0-9a-fA-F]{6}\Z")
_SHOWN = 40            # how much of a file's own text a message repeats
_EXAMPLE = theme.BY_ID["midnight"].palette["btn_accent_stops"]     # for the messages


@dataclass(frozen=True)
class Colour:
    """One colour of a theme file: its name there, and the palette keys it sets."""
    name: str
    keys: tuple[str, ...]
    two: bool = False


# Every colour a file can set, in the guide's order. A name is permanent: renaming one, or
# changing whether it takes two colours, breaks people's files (INV-4).
COLOURS: tuple[Colour, ...] = (
    Colour("window", ("win",)),
    Colour("card", ("card",)),
    Colour("row", ("rowcard",)),
    Colour("row_hover", ("rowhov",)),
    Colour("heading", ("header",)),
    Colour("tagline", ("tag",)),
    Colour("row_title", ("tname",)),
    Colour("row_text", ("tdesc",)),
    Colour("badge", ("badgebg",)),
    Colour("badge_text", ("badgefg",)),
    Colour("log", ("logbg",)),
    Colour("log_text", ("logfg",)),
    Colour("log_border", ("logbd",)),
    Colour("status_text", ("status",)),
    Colour("last_run_text", ("lastrun",)),
    Colour("warning_text", ("amber",)),
    Colour("progress_track", ("progbg",)),
    Colour("progress", ("progfill",), two=True),
    Colour("button_text", ("ghostfg",)),
    Colour("button_border", ("ghostbd",)),
    Colour("highlight", ("ghosthov",)),
    Colour("link", ("linkfg",)),
    Colour("link_hover", ("linkhov",)),
    Colour("disabled", ("disbg",)),
    Colour("disabled_text", ("disfg",)),
    Colour("tooltip", ("tip",)),
    Colour("tooltip_text", ("tipfg",)),
    Colour("tooltip_border", ("tipbd",)),
    Colour("switch_on", ("switchon",)),
    Colour("switch_off", ("switchoff",)),
    Colour("switch_symbol", ("switchmark",)),
    Colour("switch_knob", ("switchknob",)),
    Colour("switch_outline", ("switchtrackrim",)),
    Colour("switch_knob_outline", ("switchknobrim",)),
    Colour("tray_alert", ("trayattn",)),
    Colour("tray_idle", ("trayidle",)),
    Colour("tray_outline", ("trayrim",)),
    Colour("tray_symbol", ("traymark",)),
    Colour("main_button", ("btn_accent_stops",), two=True),
    Colour("main_button_hover", ("btn_accent_hov_stops",), two=True),
    Colour("main_button_pressed", ("btn_accent_press_stops",), two=True),
    Colour("danger_button", ("btn_danger_stops",), two=True),
    Colour("danger_button_hover", ("btn_danger_hov_stops",), two=True),
    Colour("filled_button_text", ("btnfg",)),
    Colour("danger_border", ("dangerbd",)),
    Colour("frame", ("accent",), two=True),
    Colour("row_ring", ("rowringtint", "rowringtint2"), two=True),
    Colour("row_ring_hover", ("rowringhovtint", "rowringhovtint2"), two=True),
    Colour("warning_tint", ("warntint",)),
    Colour("danger_tint", ("dangertint",)),
    Colour("information_tint", ("infotint", "infotint2"), two=True),
)
_BY_NAME = {colour.name: colour for colour in COLOURS}
_BASES = {"dark": "midnight", "light": "daylight"}   # the theme that fills in what is left out


class ThemeRefused(ValueError):
    """A file that cannot be a theme. `reasons` are plain sentences, never empty."""

    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


@dataclass(frozen=True)
class ThemeFile:
    """What a theme file says: only the colours it gave, and the names OneUp ignored."""
    name: str
    base: str
    colours: dict[str, str | tuple[str, str]]
    ignored: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        """The name's own id, so the same name again is the same theme. A hash, because a
        name may be in any script and the id becomes a file name."""
        digest = hashlib.sha256(self.name.casefold().encode()).hexdigest()
        return theme.IMPORTED_PREFIX + digest[:16]

    def theme(self) -> Theme:
        """The base theme's palette with this file's colours over it."""
        palette = dict(theme.BY_ID[_BASES[self.base]].palette)
        for name, value in self.colours.items():
            keys = _BY_NAME[name].keys
            if len(keys) == 2:
                palette.update(zip(keys, value, strict=True))
            elif isinstance(value, str) or isinstance(palette[keys[0]], tuple):
                palette[keys[0]] = value
            else:
                palette[keys[0]] = theme.diagonal_gradient(value)
        return Theme(self.id, self.name, self.base, palette)


# --- reading ---------------------------------------------------------------

def _printable(text: str) -> str:
    """`text` without control, format, surrogate and private-use characters. An unassigned
    one (Cn) stays: a newer Python may know it, and the id must not depend on which reads."""
    return "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Co"))


def _shown(text: str) -> str:
    """Text from the file as a message may repeat it: printable, and cut short."""
    text = _printable(text)
    return text if len(text) <= _SHOWN else text[:_SHOWN] + "…"


def _clean_name(raw: str) -> str:
    """The name as OneUp keeps it. Dropping characters comes before NFC: the other way
    round, a joiner between a letter and its accent makes a second cleaning give another
    name, and so another id."""
    return " ".join(unicodedata.normalize("NFC", _printable(raw)).split())


def _decode(text: str):
    """The JSON value `text` holds, and a reason for each key given twice."""
    repeated: list[str] = []

    def pairs(items):
        seen = set()
        for key, _value in items:
            if key in seen:
                repeated.append(QCoreApplication.translate(
                    "theme_file", "“{name}” is given twice. Keep one of them.").format(
                        name=_shown(key)))
            seen.add(key)
        return dict(items)

    def constant(_name):
        raise ValueError       # NaN and Infinity, which JSON itself does not have

    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant), repeated
    except json.JSONDecodeError as exc:
        raise ThemeRefused([QCoreApplication.translate(
            "theme_file", "The file has a typing mistake near line {line}: a missing or "
            "extra comma, quote or bracket, perhaps.").format(line=exc.lineno)]) from exc
    except (ValueError, RecursionError) as exc:
        raise ThemeRefused([QCoreApplication.translate(
            "theme_file", "The file holds something no theme file needs, such as a very "
            "long number.")]) from exc


def _version_reason(version) -> str:
    """Why `oneup_theme` cannot be used, or "" when it can."""
    if type(version) is int and version > FORMAT:
        return QCoreApplication.translate(
            "theme_file", "This theme was made for a newer OneUp. Update OneUp to use it.")
    if type(version) is not int or version != FORMAT:       # True == 1, hence the type
        return QCoreApplication.translate(
            "theme_file", "“oneup_theme” must be the number {version}.").format(
                version=FORMAT)
    return ""


def is_reserved(name: str) -> bool:
    """Whether `name` is one of OneUp's own entries in the theme picker."""
    taken = {th.label.casefold() for th in theme.THEMES}
    taken |= {"follow system",
              QCoreApplication.translate("window", "Follow system").casefold()}
    return name.casefold() in taken


def _name_reason(name: str, stored: bool) -> str:
    """Why a cleaned name cannot be used, or "" when it can."""
    if not any(ch.isalnum() for ch in name):
        return QCoreApplication.translate(
            "theme_file", "“name” must be the theme's name in quotes, with at least one "
            "letter or digit.")
    if len(name) > MAX_NAME:
        return QCoreApplication.translate(
            "theme_file", "“name” is too long. Use at most {limit} characters.").format(
                limit=MAX_NAME)
    # Not asked of a stored file: a later OneUp may ship a theme of that name (§4.1).
    if not stored and is_reserved(name):
        return QCoreApplication.translate(
            "theme_file", "“{name}” is the name of one of OneUp's own themes. Change "
            "“name” to something else.").format(name=name)
    return ""


def _is_colour(value) -> bool:
    return isinstance(value, str) and _COLOUR.match(value) is not None


def _colour_value(colour: Colour, value):
    """`value` as a palette takes it, or None when it is not what `colour` holds."""
    if not colour.two:
        return value.lower() if _is_colour(value) else None
    if isinstance(value, list) and len(value) == 2 and all(map(_is_colour, value)):
        return (value[0].lower(), value[1].lower())
    return None


def _colour_reason(colour: Colour, value) -> str:
    if colour.two:
        return QCoreApplication.translate(
            "theme_file", "“{name}” needs two colours, written like {example}.").format(
                name=colour.name, example=json.dumps(_EXAMPLE))
    if isinstance(value, str):
        return QCoreApplication.translate(
            "theme_file", "“{name}” is “{value}”, which is not a colour. Write # and six "
            "characters from 0-9 and a-f, like {example}.").format(
                name=colour.name, value=_shown(value), example=_EXAMPLE[0])
    return QCoreApplication.translate(
        "theme_file", "“{name}” must be one colour in quotes: # and six characters from "
        "0-9 and a-f, like {example}.").format(name=colour.name, example=_EXAMPLE[0])


def parse(text: str, *, stored: bool = False) -> ThemeFile:
    """The theme `text` holds. Raises ThemeRefused with every reason. `stored` is for
    OneUp's own copy, which may have a built-in theme's name."""
    data, reasons = _decode(text)
    if not isinstance(data, dict) or "oneup_theme" not in data:
        raise ThemeRefused([QCoreApplication.translate(
            "theme_file", "This is not a OneUp theme file.")])
    wrong_version = _version_reason(data["oneup_theme"])
    if wrong_version:
        raise ThemeRefused([wrong_version])      # the rest may mean something else there

    name = _clean_name(data["name"]) if isinstance(data.get("name"), str) else ""
    name_reason = _name_reason(name, stored)
    if name_reason:
        reasons.append(name_reason)
    base = data.get("base")
    if base not in ("dark", "light"):
        reasons.append(QCoreApplication.translate(
            "theme_file", "“base” must be “dark” or “light”."))
    given = data.get("colours")
    if not isinstance(given, dict):
        given = {}
        reasons.append(QCoreApplication.translate(
            "theme_file", "“colours” must hold the theme's colours, between { and }."))

    colours, ignored = {}, [key for key in data
                            if key not in ("oneup_theme", "name", "base", "colours")]
    for key, value in given.items():
        colour = _BY_NAME.get(key)
        if colour is None:
            ignored.append(key)
            continue
        colours[key] = _colour_value(colour, value)
        if colours[key] is None:
            reasons.append(_colour_reason(colour, value))
    if reasons:
        raise ThemeRefused(reasons)
    return ThemeFile(name, base, colours, tuple(_shown(key) for key in ignored))


def _unreadable(why: str) -> ThemeRefused:
    return ThemeRefused([QCoreApplication.translate(
        "theme_file", "OneUp could not read the file: {why}").format(why=why)])


def _read_text(path: Path) -> str:
    """The file's text. Never waits on a pipe, and never reads past the size limit."""
    try:
        with open(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise _unreadable(QCoreApplication.translate(
                    "theme_file", "it is not an ordinary file."))
            raw = handle.read(MAX_BYTES + 1)
    except OSError as exc:
        raise _unreadable(exc.strerror or str(exc)) from exc
    if len(raw) > MAX_BYTES:
        raise _unreadable(QCoreApplication.translate(
            "theme_file", "it is far larger than a theme file."))
    try:
        return raw.decode("utf-8-sig")       # some editors put a mark at the start
    except UnicodeDecodeError as exc:
        raise _unreadable(QCoreApplication.translate(
            "theme_file", "it is not a text file.")) from exc


def read(path: Path, *, stored: bool = False) -> ThemeFile:
    """The theme in the file at `path`. Raises ThemeRefused, never OSError."""
    return parse(_read_text(path), stored=stored)


# --- writing ---------------------------------------------------------------

def _text(name: str, base: str, colours: dict) -> str:
    return json.dumps({"oneup_theme": FORMAT, "name": name, "base": base, "colours": colours},
                      indent=2, ensure_ascii=False) + "\n"


def dump(source: Theme, name: str) -> str:
    """`source` as a theme file called `name`, holding every colour."""
    colours = {}
    for colour in COLOURS:
        values = [value for key in colour.keys
                  for value in contrast.surfaces(source.palette, key)]
        colours[colour.name] = values if colour.two else values[0]
    return _text(name, source.base, colours)


# --- OneUp's own copies ----------------------------------------------------

UNUSABLE: dict[Path, str] = {}      # stored files that are not themes, and why
folder_error = ""                   # why the folder itself could not be read, or ""


def folder() -> Path:
    """Where OneUp keeps imported themes: beside its settings file."""
    return Path(QSettings("OneUp", "OneUp").fileName()).parent / "themes"


def path_of(theme_id: str) -> Path:
    return folder() / f"{theme_id}.json"


def _stored_files() -> list[Path]:
    """The theme files in the folder, by name. A folder not made yet holds none."""
    try:
        return sorted(folder() / name for name in os.listdir(folder())
                      if name.endswith(".json"))
    except FileNotFoundError:
        return []


def _load_one(path: Path) -> None:
    try:
        found = read(path, stored=True)
    except ThemeRefused as exc:
        UNUSABLE[path] = "\n".join(exc.reasons)
        return
    if path != path_of(found.id):
        # A copy, or a renamed theme: Remove and the picker go by the id, so it would
        # stand for another file.
        UNUSABLE[path] = QCoreApplication.translate(
            "theme_file", "OneUp did not put this file here. Add it with “Import a theme”.")
        return
    theme.IMPORTED[found.id] = found.theme()


def load() -> None:
    """Fill `theme.IMPORTED` and `UNUSABLE` from the folder. Never raises: the window has
    to start whatever is in there."""
    global folder_error
    folder_error = ""
    theme.IMPORTED.clear()
    UNUSABLE.clear()
    try:
        stored = _stored_files()
    except OSError as exc:
        # Not in UNUSABLE: that row's Remove would take the whole folder.
        folder_error = QCoreApplication.translate(
            "theme_file", "OneUp could not read its themes folder, {path}: {why}").format(
                path=folder(), why=exc.strerror or str(exc))
        return
    for path in stored[:MAX_THEMES]:
        _load_one(path)
    for path in stored[MAX_THEMES:]:
        UNUSABLE[path] = _too_many()


def _too_many() -> str:
    return QCoreApplication.translate(
        "theme_file", "OneUp keeps at most {limit} imported themes. Remove one first.").format(
            limit=MAX_THEMES)


def save(file: ThemeFile) -> None:
    """Keep `file` as one of OneUp's own, replacing the theme of that name. Raises OSError,
    or ThemeRefused when it would be one theme too many."""
    path = path_of(file.id)
    stored = _stored_files()
    if path not in stored and len(stored) >= MAX_THEMES:
        raise ThemeRefused([_too_many()])
    paths.write_whole(path, _text(file.name, file.base, file.colours))
    theme.IMPORTED[file.id] = file.theme()
    UNUSABLE.pop(path, None)


def _to_bin(path: Path) -> bool:
    return QFile(str(path)).moveToTrash()


def remove(path: Path) -> bool:
    """Move a stored theme to the desktop's bin. False, with nothing changed, when the bin
    refuses: it may be the only copy, so it is never deleted outright."""
    if os.path.lexists(path) and not _to_bin(path):
        return False
    UNUSABLE.pop(path, None)
    theme.IMPORTED.pop(path.stem, None)
    return True
