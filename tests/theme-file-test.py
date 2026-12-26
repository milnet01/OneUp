#!/usr/bin/env python3
"""Theme files, with no window: reading, writing and keeping them, and the guide
(docs/specs/ONEUP-0586-custom-themes.md §7).

A sandbox HOME, and the desktop's bin replaced or, for one real move, inside the sandbox, so
neither the user's own themes nor their bin is touched (docs/standards/testing.md §2). Exits 0
on success, 1 on any failure, and 77 when PySide6 is absent, which release.yml treats as a
failure.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import threading
from pathlib import Path

import harness
from harness import check, check_equal

WORK = Path(tempfile.mkdtemp(prefix="oneup-themes-"))
os.environ["HOME"] = str(WORK)
os.environ["XDG_CONFIG_HOME"] = str(WORK / "config")
os.environ["XDG_DATA_HOME"] = str(WORK / "data")     # the bin the real move goes to
(WORK / "data").mkdir()                              # Qt refuses a bin it cannot see
os.environ["QT_QPA_PLATFORM"] = "offscreen"
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

try:
    import PySide6  # noqa: F401 — only its presence is asked
except ImportError:
    print("PySide6 is not installed — skipping (exit 77)")
    shutil.rmtree(WORK, ignore_errors=True)
    sys.exit(77)

from oneup.gui import contrast, theme, theme_file  # noqa: E402 — after sys.path and HOME
from oneup.gui.theme_file import COLOURS, MAX_BYTES, MAX_THEMES, ThemeRefused  # noqa: E402

GUIDE = REPO / "docs" / "making-a-theme.md"
JOINER = "\N{ZERO WIDTH JOINER}"
ACCENT = "\N{COMBINING ACUTE ACCENT}"


def text_of(**changes) -> str:
    """A valid theme file, with these top-level keys changed."""
    return json.dumps({"oneup_theme": 1, "name": "Harbour", "base": "dark", "colours": {},
                       **changes})


def refusal(fn) -> str:
    """The reasons a call refused with, "" when it did not, or what else it raised."""
    try:
        fn()
    except ThemeRefused as exc:
        return "\n".join(exc.reasons)
    except Exception as exc:  # noqa: BLE001 — any other escape is the failure being asked
        return f"RAISED {type(exc).__name__}"
    return ""


def refused(fn, *needs: str) -> bool:
    why = refusal(fn)
    return bool(why) and not why.startswith("RAISED") and all(n in why for n in needs)


def test_only_a_colour_gets_through():
    """INV-1."""
    wide_digits = "#" + "\N{FULLWIDTH DIGIT ONE}" * 6
    for value in ("red", "#fff", "#1122334", "#12345g", "#112233;}", "#112233\n", wide_digits,
                  112233, None, ["#112233", "#445566"], {"a": 1}, True):
        check(f"INV-1 {value!r} is not a colour",
              refused(lambda v=value: theme_file.parse(text_of(colours={"card": v})), "card"))
    for value in ("#112233", ["#112233"], ["#112233"] * 3, ["#112233", "red"], "ab"):
        check(f"INV-1 {value!r} is not two colours", refused(
            lambda v=value: theme_file.parse(text_of(colours={"main_button": v})),
            "main_button"))
    check_equal("INV-1 a colour is kept in lower case",
                theme_file.parse(text_of(colours={"card": "#AABBCC"})).colours,
                {"card": "#aabbcc"})
    plain = theme_file.parse(text_of(name="Plain"))
    sly = theme_file.parse(text_of(name="} QLabel { color: red"))
    check("INV-1 a name never reaches the stylesheet",
          theme.build_theme(plain.theme()) == theme.build_theme(sly.theme()))
    why = refusal(lambda: theme_file.parse(
        text_of(colours={"card": "red", "row": "blue"}, base="grey")))
    check("every reason is given at once", all(n in why for n in ("card", "row", "base")), why)


def test_read_never_waits_or_escapes(work: Path):
    """INV-2."""
    good = work / "good.json"
    good.write_text(text_of())
    check_equal("a valid file is read", theme_file.read(good).name, "Harbour")
    good.write_bytes(b"\xef\xbb\xbf" + text_of().encode())
    check_equal("a byte-order mark is allowed", theme_file.read(good).name, "Harbour")
    pipe = work / "pipe.json"
    os.mkfifo(pipe)
    # ONEUP-0625: in a thread, so a read that waits on the pipe fails and does not hang.
    answer: list[bool] = []
    reader = threading.Thread(
        target=lambda: answer.append(refused(lambda: theme_file.read(pipe), "ordinary file")),
        daemon=True)
    reader.start()
    reader.join(5)
    check("INV-2 a pipe nobody writes to is refused at once", answer == [True])
    check("INV-2 a folder is refused", refused(lambda: theme_file.read(work)))
    check("INV-2 a missing file is refused",
          refused(lambda: theme_file.read(work / "none.json"), "could not read"))
    padded = text_of()
    good.write_text(padded + " " * (MAX_BYTES - len(padded)))
    check_equal("a file at the size limit is read", theme_file.read(good).name, "Harbour")
    good.write_text(padded + " " * (MAX_BYTES + 1 - len(padded)))
    check("INV-2 one byte more is refused", refused(lambda: theme_file.read(good), "larger"))
    good.write_bytes(b"\xff\xfe\x00")
    check("INV-2 bytes that are not text are refused",
          refused(lambda: theme_file.read(good), "not a text file"))

    head = '{"oneup_theme": 1, "name": "A", "base": "dark", "colours": '
    for what, text, *needs in (
            ("a missing comma", '{"oneup_theme": 1\n"name": "A"}', "line 2"),
            ("nesting too deep", "[" * 60000, "no theme file needs"),
            ("a number too long to read", head + '{"x": ' + "9" * 5000 + "}}"),
            ("NaN", head + '{"x": NaN}}'),
            ("a list", "[]", "not a OneUp theme"),
            ("no oneup_theme", '{"name": "A"}', "not a OneUp theme"),
            ("a key given twice in colours",
             head + '{"card": "#111111", "card": "#222222"}}', "card", "twice"),
            ("true as the version", text_of(oneup_theme=True), "oneup_theme"),
            ("a later version", text_of(oneup_theme=2), "newer OneUp"),
            ("version 0", text_of(oneup_theme=0), "oneup_theme"),
            ("colours that are a list", text_of(colours=[]), "colours"),
            ("a base that is a list", text_of(base=["dark"]), "base")):
        check(f"INV-2 {what} is refused",
              refused(lambda t=text: theme_file.parse(t), *needs),
              refusal(lambda t=text: theme_file.parse(t))[:200])
    for key in ("name", "base", "colours"):
        data = json.loads(text_of())
        del data[key]
        check(f"{key} is required", refused(lambda d=data: theme_file.parse(json.dumps(d)), key))


def test_names():
    """§4.1's name rules, and the id."""
    def name(raw, **kwargs):
        return theme_file.parse(text_of(name=raw), **kwargs).name

    check_equal("white space is collapsed and trimmed", name("  My   theme "), "My theme")
    check_equal("control and format characters go",
                name("My\N{RIGHT-TO-LEFT OVERRIDE} th\x07eme" + JOINER), "My theme")
    check_equal("half a surrogate pair goes", name("A" + chr(0xD800) + "b"), "Ab")
    newer = chr(0x0378)              # unassigned: another Python may know it
    check_equal("a character this Python does not know is kept", name("A" + newer), "A" + newer)
    joined = name("e" + JOINER + ACCENT)
    check("cleaning a cleaned name changes nothing", name(joined) == joined, joined)
    check_equal("40 characters are allowed", name("x" * 40), "x" * 40)
    for bad in ("x" * 41, "", "  ", "—!—", 5, None):
        check(f"the name {str(bad)[:10]!r} is refused",
              refused(lambda b=bad: theme_file.parse(text_of(name=b)), "name"))
    for own in ("Midnight", "mIdNiGhT", "Follow system"):
        check(f"{own} is refused as OneUp's own",
              refused(lambda o=own: theme_file.parse(text_of(name=o)), "own themes"))
        check_equal(f"and accepted in a stored file ({own})", name(own, stored=True), own)

    def id_of(raw):
        return theme_file.parse(text_of(name=raw)).id
    check("letter case does not change the id", id_of("Harbour") == id_of("HARBOUR"))
    check("another name has another id", id_of("Harbour") != id_of("Harbour 2"))
    check("a name in any script has a usable id",
          re.fullmatch(r"user-[0-9a-f]{16}", id_of("港")) is not None)


def test_colour_table():
    """INV-3, INV-4 and INV-5."""
    keys = [key for colour in COLOURS for key in colour.keys]
    check_equal("INV-3 the table covers every palette key but focus, once each",
                sorted(keys), sorted(theme.REFERENCE_KEYS - {"focus"}))
    for th in theme.THEMES:
        back = theme_file.parse(theme_file.dump(th, f"My {th.label}"))
        check(f"INV-3 {th.id} comes back as it was", back.theme().palette == th.palette
              and back.base == th.base and len(back.colours) == len(COLOURS))
    one = """window card row row_hover heading tagline row_title row_text badge badge_text log
        log_text log_border status_text last_run_text warning_text progress_track button_text
        button_border highlight link link_hover disabled disabled_text tooltip tooltip_text
        tooltip_border switch_on switch_off switch_symbol switch_knob switch_outline
        switch_knob_outline tray_alert tray_idle tray_outline tray_symbol filled_button_text
        danger_border warning_tint danger_tint""".split()
    two = """progress main_button main_button_hover main_button_pressed danger_button
        danger_button_hover frame row_ring row_ring_hover information_tint""".split()
    now = {colour.name: colour.two for colour in COLOURS}
    released = {**dict.fromkeys(one, False), **dict.fromkeys(two, True)}
    check_equal("INV-4 every released name is there and takes what it took",
                {name: now.get(name) for name in released}, released)

    for base, built_in in (("dark", "midnight"), ("light", "daylight")):
        made = theme_file.parse(text_of(base=base)).theme()
        check(f"INV-5 an empty {base} theme is {built_in}'s colours",
              made.palette == theme.BY_ID[built_in].palette and made.base == base)
    made = theme_file.parse(text_of(
        author={"x": [1]}, colours={"card": "#101010", "glow": {"deep": [None]}}))
    check_equal("INV-5 unknown names are listed, whatever they hold",
                made.ignored, ("author", "glow"))
    changed = {k for k, v in made.theme().palette.items()
               if v != theme.BY_ID["midnight"].palette[k]}
    check_equal("a theme changes only what its file gives", changed, {"card"})


def stored(name: str, **changes) -> theme_file.ThemeFile:
    return theme_file.parse(text_of(name=name, **changes), stored=True)


def test_store():
    """INV-13."""
    # A stop, not a failed check: what follows deletes that folder.
    if not theme_file.folder().is_relative_to(WORK):
        raise SystemExit(f"  FAIL - the theme folder is outside the sandbox: {theme_file.folder()}")
    theme_file.load()
    check("a folder that does not exist holds no themes",
          not theme.IMPORTED and not theme_file.UNUSABLE)
    first = stored("Theme 0", colours={"card": "#101010"})
    theme_file.save(first)
    check("a saved theme can be chosen at once", theme.resolve(first.id).label == "Theme 0")
    kept = json.loads(theme_file.path_of(first.id).read_text())
    check_equal("only the colours the file gave are kept", kept["colours"], {"card": "#101010"})
    for n in range(1, MAX_THEMES):
        theme_file.save(stored(f"Theme {n}"))
    check("INV-13 a theme past the limit is refused",
          refused(lambda: theme_file.save(stored("One too many")), str(MAX_THEMES))
          and len(list(theme_file.folder().iterdir())) == MAX_THEMES)
    theme_file.save(stored("Theme 0", colours={"card": "#202020"}))
    check("INV-13 replacing one at the limit is allowed",
          theme.resolve(first.id).palette["card"] == "#202020")
    theme_file.load()
    check("every stored theme loads", len(theme.IMPORTED) == MAX_THEMES
          and not theme_file.UNUSABLE)
    (theme_file.folder() / "zz.json").write_text(text_of(name="Zz"))
    theme_file.load()
    check("a file past the limit is unusable", len(theme.IMPORTED) == MAX_THEMES
          and [p.name for p in theme_file.UNUSABLE] == ["zz.json"])

    shutil.rmtree(theme_file.folder())
    theme_file.save(first)
    copy = theme_file.folder() / "copy.json"
    shutil.copy(theme_file.path_of(first.id), copy)
    broken = stored("Broken")
    theme_file.path_of(broken.id).write_text("{")
    theme_file.save(stored("Midnight"))
    theme_file.save(stored("Cafe" + JOINER + ACCENT))
    theme_file.load()
    check("INV-13 a copy under another name is unusable, and so is a broken file",
          set(theme_file.UNUSABLE) == {copy, theme_file.path_of(broken.id)})
    check_equal("INV-13 a stored theme may have a built-in name, or a joiner in it",
                sorted(th.label for th in theme.IMPORTED.values()),
                ["Café", "Midnight", "Theme 0"])
    theme_file.save(broken)
    check("a good copy over a broken one clears its row",
          theme_file.path_of(broken.id) not in theme_file.UNUSABLE
          and broken.id in theme.IMPORTED)
    shutil.rmtree(theme_file.folder())
    theme_file.folder().write_text("a file where the folder goes")
    theme_file.load()
    check("a folder that cannot be read says so", not theme.IMPORTED
          and str(theme_file.folder()) in theme_file.folder_error)
    theme_file.folder().unlink()
    theme_file.load()
    check("and stops saying so once it can", not theme_file.folder_error)
    check("the built-in themes stay as they were", len(theme.BY_ID) == len(theme.THEMES)
          and not set(theme.IMPORTED) & set(theme.BY_ID))


def test_remove():
    """INV-14, the bin's half."""
    kept = stored("Kept")
    theme_file.save(kept)
    path, asked = theme_file.path_of(kept.id), []
    real = theme_file._to_bin
    try:
        theme_file._to_bin = lambda p: asked.append(p) or False
        check("INV-14 a bin that refuses leaves the file and the theme",
              not theme_file.remove(path) and path.exists() and kept.id in theme.IMPORTED)
        theme_file._to_bin = lambda p: asked.append(p) or True
        check("INV-14 a bin that accepts takes the theme off the list",
              theme_file.remove(path) and kept.id not in theme.IMPORTED)
        check_equal("INV-14 the file only ever goes to the bin", (asked, path.exists()),
                    ([path, path], True))
        path.unlink()
        theme.IMPORTED[kept.id] = kept.theme()
        check("a file already gone counts as removed", theme_file.remove(path)
              and len(asked) == 2 and kept.id not in theme.IMPORTED)
    finally:
        theme_file._to_bin = real

    # ONEUP-0626: the real move, once, into a bin inside the sandbox. It may be the only
    # copy, so it must end up there and not merely be gone.
    theme_file.save(kept)
    removed = theme_file.remove(path)
    binned = list((WORK / "data" / "Trash" / "files").glob(f"{path.stem}*"))
    check("INV-14 a removed theme's file is in the desktop's bin",
          removed and not path.exists() and len(binned) == 1, binned)


def test_guide():
    """INV-15."""
    page = GUIDE.read_text()
    rows = re.findall(r"^\| `(\w+)` \| (.+) \|$", page, re.M)
    check_equal("INV-15 the guide lists every colour, in order",
                [(name, "(two colours)" in what) for name, what in rows],
                [(colour.name, colour.two) for colour in COLOURS])
    examples = re.findall(r"^`{3}json\n(.*?)^`{3}$", page, re.M | re.S)
    check("the guide has its two examples", len(examples) == 2)
    for text in examples:
        made = theme_file.parse(text)
        short = contrast.shortfalls(made.theme())
        check(f"INV-15 the guide's {made.name} is accepted and easy to read",
              not made.ignored and not short, short)
    check("the guide's last example is complete", len(made.colours) == len(COLOURS))


def main() -> int:
    try:
        test_only_a_colour_gets_through()
        (WORK / "read").mkdir()
        test_read_never_waits_or_escapes(WORK / "read")
        test_names()
        test_colour_table()
        test_store()
        test_remove()
        test_guide()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    print()
    print(f"  {harness.tally()}")
    return 1 if harness.FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
