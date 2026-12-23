# ONEUP-0586 — make your own colour theme and import it

**Status:** Reviewed
**Kind:** feature
**Roadmap:** ONEUP-0586
**Branch:** main
**Verified at:** `cb1edc0` — every symbol below was opened on 2026-12-23, and every figure is
a dated measurement taken that day.

**Sections:** 1 goal · 2 background · 3 scope decisions · 4 design · 5 correctness
invariants · 6 failure modes · 7 tests · 8 docs & release · 9 alternatives · 10 out of
scope · 11 cold-eyes loop log

**In one sentence:** you can save a OneUp theme to a small file, change its colours, and
add it to Settings like the built-in ones; OneUp says which colours are hard to read
before it uses them.

**Amends, by pointer:** `docs/specs/ONEUP-0027-themes.md` §10 and INV-13, and
`docs/standards/ui-and-accessibility.md` §7 (§8 below).

## 1. Goal

After this ships, Settings can save the theme in use to a file, import a theme file that
somebody edited or was sent, and remove an imported one. An imported theme is listed after
the built-in ones and is remembered. A theme that is hard to read is imported only after a
warning that names each pair of colours. A theme in which OneUp cannot show where the
keyboard is gets refused, naming the colours to change. One key press always brings a
readable theme back. A page in the repository explains every colour.

## 2. Background

1. **The themes are fixed.** `oneup/gui/theme.py`'s `THEMES` is a literal, and
   `Updater`'s theme picker lists exactly its entries. Someone whose eyes need other
   colours must change the code.
2. **The checks already ship.** `contrast.check_pairs`, `contrast.hc_short` and
   `theme.focus_report` compute over a palette with no rendering, so they can judge a
   theme nobody has written yet. Only the test suite calls them.
3. **A palette is not a safe thing to read from a file as it is.** `build_theme` puts each
   value into the stylesheet as it stands, and two keys, `accent` and `progfill`, hold
   gradient text. A loose reader would let a file add stylesheet text of its own.
4. **Some palettes cannot be used at all.** `derive_focus` raises `FocusDerivationError`
   when no colour stands out from every surface a control rests on. Three parts can raise
   it: the task row's two backgrounds, the two switch tracks, and the two filled buttons'
   gradients. Every other focus pair rests on one colour, where black or white always clears
   3:1, or on the warning banner's two washes over the card, which are never far enough apart
   to fail (measured 2026-12-23).
5. **One palette key paints nothing.** `focus` is read by the high-contrast sheet, which has
   its own, and by `contrast.PAIRS`; the base sheet and the painters never use it.

## 3. Scope decisions (agreed with the user)

- **A hard-to-read theme is imported after a warning, never refused for that.** User,
  2026-12-22: *"see how LocalWebServerManager did it."* What is readable differs per person.
- **A theme whose keyboard highlight cannot be worked out is refused.** User, 2026-12-23.
  The app's own themes are held to the same rule.
- **The rest follows LocalWebServerManager's design** (`LWSM-1630`), which the user pointed
  to. These are recommendations taken from it, not the user's words: a theme's name is its
  identity, and importing the name again replaces the theme after a question; OneUp keeps
  its own copy, so moving the original changes nothing; an import switches to the new
  theme; questions are drawn in a built-in theme; Ctrl+Shift+T goes back to the default;
  the way to start is to save a theme, not a separate starter file; at most 20 imported
  themes; the guide opens in the browser.
- **Differences from it, decided here:** colours left out of a file come from a built-in
  theme, as the roadmap item proposes, because OneUp has about three times as many colours.
  Removing always uses the desktop's bin, so no rule is needed for which file might be the
  only copy.

## 4. Design

### 4.1 The file

UTF-8 JSON, at most 64 KiB:

```json
{
  "oneup_theme": 1,
  "name": "Harbour",
  "base": "dark",
  "colours": {
    "window": "#101820",
    "card": "#15202b",
    "main_button": ["#3779bd", "#2f6fe0"]
  }
}
```

- **`oneup_theme`** is the integer 1. It marks the file as OneUp's and gives the format's
  version. A higher one is refused: the file was made for a newer OneUp. It rises only for a
  change an older OneUp would misread; a new colour is not one.
- **`name`** is a string. Every control, format, surrogate and private-use character is dropped, the
  rest is put in Unicode NFC, runs of white space become one space, and the ends are trimmed.
  In that order, cleaning a cleaned name changes nothing, so a stored name keeps its id.
  The result holds a letter or digit and at most 40 characters; a longer one is refused, not
  cut. A name that equals a built-in theme's label or *Follow system*, ignoring case, is
  refused in a chosen file, and accepted in a stored one: a later OneUp may ship a theme of
  that name.
- **`base`** is `"dark"` or `"light"`. It picks the high-contrast overlay, as `Theme.base`
  does, and the theme that supplies a colour the file leaves out: Midnight or Daylight.
- **`colours`** is an object. Every colour is optional, and the object may be empty. A colour
  is a string matching `\A#[0-9a-fA-F]{6}\Z`, read as lower case. A two-colour entry (§4.2)
  is a list of exactly two such strings, first colour to second. No other form is read: no
  short form, colour name or transparency.

The first four keys are required. Any other key, at the top or in `colours`, is ignored and
named to the user. A key given twice refuses the file, because either value could be meant.

### 4.2 The colours

The file's names are its own, so a palette key can be renamed in the code without breaking
anyone's file. `theme_file.COLOURS` is the one table that maps them, in this order. A row
with two keys, or a key that holds two colours, is a two-colour entry.

| In the file | Palette key | What it paints |
| --- | --- | --- |
| `window` | `win` | the window behind the main panel, and dialogs |
| `card` | `card` | the main panel |
| `row`, `row_hover` | `rowcard`, `rowhov` | a task row, and the row under the mouse |
| `heading`, `tagline` | `header`, `tag` | headings; the quiet line under one |
| `row_title`, `row_text` | `tname`, `tdesc` | a row's name and ordinary labels; its description |
| `badge`, `badge_text` | `badgebg`, `badgefg` | the count badge and its text |
| `log`, `log_text`, `log_border` | `logbg`, `logfg`, `logbd` | the log and package lists |
| `status_text`, `last_run_text` | `status`, `lastrun` | the status line; "last run" |
| `warning_text` | `amber` | overdue and warning text |
| `progress_track`, `progress` (2) | `progbg`, `progfill` | the progress bar |
| `button_text`, `button_border` | `ghostfg`, `ghostbd` | outlined buttons, scrollbars |
| `highlight` | `ghosthov` | a button under the mouse, the current tab, the package being worked on |
| `link`, `link_hover` | `linkfg`, `linkhov` | text buttons |
| `disabled`, `disabled_text` | `disbg`, `disfg` | a control that cannot be used now |
| `tooltip`, `tooltip_text`, `tooltip_border` | `tip`, `tipfg`, `tipbd` | tooltips |
| `switch_on`, `switch_off` | `switchon`, `switchoff` | the switch's track; `switch_on` also paints the finished packages in the package views |
| `switch_symbol`, `switch_knob` | `switchmark`, `switchknob` | the shape and knob on it |
| `switch_outline`, `switch_knob_outline` | `switchtrackrim`, `switchknobrim` | their outlines in high contrast |
| `tray_alert`, `tray_idle`, `tray_outline`, `tray_symbol` | `trayattn`, `trayidle`, `trayrim`, `traymark` | the tray icon's disc |
| `main_button`, `main_button_hover`, `main_button_pressed` (2 each) | `btn_accent_stops`, `btn_accent_hov_stops`, `btn_accent_press_stops` | the Run button, top to bottom |
| `danger_button`, `danger_button_hover` (2 each) | `btn_danger_stops`, `btn_danger_hov_stops` | Stop and Restart |
| `filled_button_text` | `btnfg` | the text on both |
| `danger_border` | `dangerbd` | the restart banner's outline |
| `frame` (2) | `accent` | the thin line round the main panel |
| `row_ring`, `row_ring_hover` (2 each) | `rowringtint` + `rowringtint2`, `rowringhovtint` + `rowringhovtint2` | the thin line round a row |
| `warning_tint`, `danger_tint` | `warntint`, `dangertint` | the wash behind those banners |
| `information_tint` (2) | `infotint` + `infotint2` | the wash behind the information banner |

`focus` has no entry, because it paints nothing (§2); an imported theme keeps its base's.
A name in this table is never renamed or given another meaning once released.

### 4.3 Reading and keeping themes

`oneup/gui/theme_file.py`, new. No widgets; `QtCore` only for translation, the settings
path and the bin.

```python
FORMAT = 1
MAX_BYTES = 64 * 1024
MAX_NAME = 40
MAX_THEMES = 20

@dataclass(frozen=True)
class Colour:
    name: str                 # in the file
    keys: tuple[str, ...]     # palette keys: two for a pair kept under two keys
    two: bool

COLOURS: tuple[Colour, ...]   # §4.2, in order

class ThemeRefused(ValueError):
    reasons: list[str]        # plain sentences, never empty

@dataclass(frozen=True)
class ThemeFile:
    name: str
    base: str
    colours: dict[str, str | tuple[str, str]]   # only what the file gave
    ignored: tuple[str, ...]                    # names it gave that OneUp does not know

    @property
    def id(self) -> str: ...
    def theme(self) -> Theme: ...               # the base's palette with these over it

# Both raise ThemeRefused with every reason, never OSError. `stored` accepts a built-in name.
def parse(text: str, *, stored: bool = False) -> ThemeFile: ...
def read(path: Path, *, stored: bool = False) -> ThemeFile: ...
def dump(theme: Theme, name: str) -> str: ...   # every colour of §4.2, in order

UNUSABLE: dict[Path, str]     # stored files that are not themes, and why

def folder() -> Path: ...
def load() -> None: ...                         # fills theme.IMPORTED and UNUSABLE
def save(file: ThemeFile) -> None: ...          # raises OSError or ThemeRefused
def remove(path: Path) -> bool: ...
```

- **Identity.** `id` is `user-` and the first 16 hexadecimal digits of the SHA-256 of the
  casefolded name in UTF-8. It works for a name in any script. No built-in id starts so.
- **The folder** is `themes` beside the settings file, which `QSettings("OneUp",
  "OneUp").fileName()` names. A theme is `<id>.json` in it, holding the four keys of §4.1 and
  only the colours the file gave, so a colour a later OneUp adds still comes from the base.
  Written with `paths.write_whole`.
- **`read`** opens the file without waiting (`O_NONBLOCK`), refuses anything but a regular
  file, and reads at most one byte more than `MAX_BYTES`.
- **`load`** runs at start, before the first `apply_app_theme`, and after a removal, since a
  file past the limit may then fit. It sorts the `*.json` names and reads the first
  `MAX_THEMES`; the rest are unusable, as is a file whose name is not its theme's id. A
  missing folder holds nothing; one that cannot be read sets `folder_error`, which the dialog
  shows. It never raises.
- **`save`** refuses a new theme when the folder already holds `MAX_THEMES` `*.json` files.
  Replacing one is always allowed. The file is written first, then `theme.IMPORTED` changes, and the
  path leaves `UNUSABLE`, so a good copy replaces a broken one's row.
- **`remove`** moves the file to the desktop's bin with `QFile.moveToTrash`. If the bin
  refuses, the file and the theme stay, and it returns `False`. A file already gone counts as
  removed. Once removed, it leaves `theme.IMPORTED` and `UNUSABLE`.

In `theme.py`, `IMPORTED: dict[str, Theme]` sits beside `BY_ID`, and `resolve` looks in both.
`THEMES` and `BY_ID` keep meaning the built-in themes, so every sweep over them does too.
*Follow system* never picks an imported theme.

### 4.4 What a file is refused for

Each reason is one translatable sentence. A value from the file is quoted only when it is a
string, cut to 40 characters.

| Problem | Reason |
| --- | --- |
| missing, not a regular file, unreadable or too large | the file cannot be read, and why |
| not UTF-8, not JSON | it is not a text file OneUp can read, or it has a typing mistake near line N |
| `NaN`, a number too long to read, nesting too deep | it holds something no theme file needs |
| not an object, or no `oneup_theme` | this is not a OneUp theme file |
| a wrong `name`, `base`, `colours` or `oneup_theme` | what that key must hold |
| a repeated key | which one is given twice |
| a wrong colour | which one, and how a colour is written; for a two-colour entry, that it needs two |
| no focus colour can be worked out | §4.5 |

### 4.5 A theme that cannot show the keyboard

`FocusDerivationError` gains `label`, the name its caller passes to `derive_focus`,
`derive_focus_gradient` or `_border_on` today; its message does not change.
`theme_manager.focus_refusal(error)` turns the error's label into the sentence, naming the
file's colours and what to change:

| Label | Colours | What to change |
| --- | --- | --- |
| `rowfocus` | `row`, `row_hover` | make the two closer to each other |
| `switchfocuson`, `switchfocusoff` | `switch_on` or `switch_off`, with `switch_symbol`, `switch_knob` | make the track lighter or darker, and the symbol and knob closer to each other |
| `accentfocus`, `dangerfocus` | `main_button` or `danger_button` | make its two colours closer to each other, or darker or lighter together |

Any other label gives a general sentence holding the error's own text. The import finds the
error by calling `build_theme` once; only the first is reported, because the derivation stops
there.

### 4.6 What the warning lists

`contrast.py` gains:

```python
def shortfalls(theme) -> list[dict]:
    """Every pair below its floor: fg, bg, ratio, floor, high_contrast. Worst first."""
```

`fg` and `bg` are palette keys, derived ones included, or a ground's name. It joins three
checks that exist:

- `check_pairs` over the palette with its derived keys, without the pairs whose foreground is
  `focus` (§2);
- the label on a focused filled button, from `theme.focus_report` with high contrast off: the
  worst of each button's samples, as `accentfocusink` on `accentfocus` and `dangerfocusink` on
  `dangerfocus`. Its other rows either pass whenever `build_theme` succeeds or are in
  `check_pairs` already;
- the painted half of `hc_short`, which this item splits out as `hc_painted_rows(theme)`
  returning rows, with `hc_short` formatting them.

The suite's INV-2 sweep and the import so judge a theme by the same tables.

`theme_manager` turns a row into a sentence, such as *"The row's description on a task row:
2.31 to 1, needs 4.5 to 1"*. The ratio is rounded down, so a near miss never reads as a pass.
Every token and ground a row can hold has words, held in one table; a row about high contrast
says so.

### 4.7 Settings

*Appearance* gains a row under the theme picker: *"Make a colour theme of your own, or add one
somebody sent you. Ctrl+Shift+T goes back to Follow system."* Its button,
**Your themes**, opens `ThemesDialog`, in a new module `oneup/gui/theme_manager.py`. The dialog
is modal, holds one row for each imported theme and each unusable file (its name, why it cannot
be used, and **Remove**), and four buttons: **Import a theme**, **Save this theme as a file**,
**How to make a theme** and **Close**.

The picker lists imported themes after the built-in ones, below a separator, sorted by name.
The picker's delegate shows a separator as an empty row, not a line (measured 2026-12-23).
`Updater._fill_theme_combo` builds the list. Whenever `ThemesDialog` has closed, whatever theme
was in use, the window fills the picker again, calls `apply_app_theme` and then
`tray.refresh_icon`. That is what puts an import or a removal into effect.

**The dialog and everything it opens are drawn in a built-in theme.** `theme.readable(app)` is a
context manager. While the theme in use is an imported one, it applies *Follow system*'s
colours to the whole app, with the user's text size and high contrast, and on leaving by any
route applies the stored choice again. With a built-in theme in use it does nothing. It covers
the app rather than one dialog, because ONEUP-0027 INV-7 forbids a widget a stylesheet of its
own. It never writes the setting. `apply_app_theme` keeps to it while it is active, so a
desktop change or a text-size change cannot bring the unreadable theme back underneath.

### 4.8 Import

1. Choose a file.
2. `theme_file.read`, then `build_theme` (§4.5). On a refusal, show the reasons with only
   **Close**, and stop.
3. If a stored file has this id, or `shortfalls` is not empty, ask. The question says that it
   replaces the theme of that name, then lists every shortfall, then says that Ctrl+Shift+T goes
   back if the window cannot be read. Its buttons are **Import** and **Cancel**; Cancel is the
   default and Escape. Anything but Import stops with nothing changed.
4. `theme_file.save`. A failure says why, and nothing else changes.
5. Store the id as the `theme` setting and close `ThemesDialog` (§4.7). Names the file gave that
   OneUp does not know are shown in the picker's note.

A question or refusal is `ThemeReport`: a heading, a read-only `QPlainTextEdit` named
`ThemeReport` that Tab leaves and the arrow keys scroll, and the buttons. A `QMessageBox` cannot
hold it: with every colour the same, `contrast.short` measured 82 pairs. The report takes the
log's rules in both sheets, its focus cue included. All text from a file is shown as plain text.

### 4.9 Remove, save and the guide

- **Remove** asks first and says the file goes to the bin. If the theme in use, or the one the
  setting names, was removed, the setting becomes *Follow system*.
- **Save this theme as a file** writes `dump` of the theme the setting names, not of the one
  §4.7 paints meanwhile, and of the resolved theme under *Follow system*. A built-in theme is
  saved as "My Midnight" and so on, because §4.1 refuses its own name; so is an imported one
  that a later OneUp's theme shares a name with. The file holds every
  colour. The suggested name is `oneup-theme.json` in the user's Documents folder.
- **How to make a theme** opens `docs/making-a-theme.md` on GitHub, on `main`. If nothing opens
  it, a message gives the address.

### 4.10 The way back

A `QShortcut` for Ctrl+Shift+T on the main window, with application-wide context, stores
*Follow system*, applies it and updates the picker and the tray icon. Settings is not modal, so
it works there too. The imported theme stays in the list.

At start, when the setting names an id starting `user-` that `resolve` does not know,
`apply_app_theme` uses Follow system, leaves the setting alone (ONEUP-0027 INV-10) and sets
`last_theme_error` to say the theme's file is missing or cannot be used. Settings then opens on
the picker's note, as it does today for a theme that failed.

## 5. Correctness invariants

- **INV-1** Only a value matching §4.1's pattern becomes a colour, and a name never reaches the
  stylesheet. *Test:* `tests/theme-file-test.py` replaces one colour of a valid file with each
  of `red`, `#fff`, seven digits, `#12345g`, `#112233;}`, a trailing newline, full-width
  digits, a number, `null`, one colour for a two-colour entry and three for it; each is refused
  naming that entry. Two themes that differ only in name, one called `} QLabel { color: red`,
  give the same `build_theme` text. Breaks when the pattern ends in `$`, or `QColor` decides.

- **INV-2** `read` returns a theme or raises `ThemeRefused`, and does not wait. *Test:*
  `tests/theme-file-test.py`: a pipe with no writer, a folder, a missing file, one byte over
  the cap, invalid UTF-8, nesting that raises `RecursionError`, a 5,000-digit number, `NaN`, a
  list, a repeated key inside `colours`, `true` as `oneup_theme`. Breaks when one exception type
  is left out, or `isinstance(True, int)` passes for a version.

- **INV-3** `COLOURS` covers every authored palette key but `focus`, once each, and `dump` then
  `parse` gives back every built-in theme's palette. *Test:* `tests/theme-file-test.py` compares
  the table with `theme.REFERENCE_KEYS` and round-trips each of `THEMES`. Breaks when a key is
  added to the palettes and not to the table, or a gradient is rebuilt with other geometry.

- **INV-4** The file's names are permanent. *Test:* `tests/theme-file-test.py` holds the first
  release's list and fails if one is missing or changed between one colour and two. Breaks when a
  name is tidied up along with its palette key.

- **INV-5** A colour the file leaves out comes from its base, and an unknown name never refuses
  the file. *Test:* `tests/theme-file-test.py`, an empty `colours` gives Midnight's or Daylight's
  palette; an unknown name holding a nested object is listed in `ignored`. Breaks when an unknown
  entry's value is checked.

- **INV-6** The import and the suite judge the same pairs. *Test:* `tests/gui-smoke.py`:
  `shortfalls` is empty for each of `THEMES`, and for each row of `contrast.PAIRS` whose foreground
  the file can set, a palette whose foreground is set to its background's colour reports that pair, or is refused
  under §4.5. Every token and ground in the tables has words. Breaks when a pair is added to one
  check only.

- **INV-7** A theme with no focus colour is refused, and the reason names the file's own colours.
  *Test:* `tests/gui-smoke.py` imports one theme for each row of §4.5's table; each is refused,
  the report holds the names in that row, no file is written and the setting is unchanged. Breaks
  when the check runs after the save, or a label has no sentence.

- **INV-8** A refused or cancelled import changes nothing: no file, picker entry, theme in use or
  setting. *Test:* `tests/gui-smoke.py`: a refused file, a built-in name in another letter case,
  and a hard-to-read theme answered Cancel. Breaks when the store saves before the question.

- **INV-9** The warning lists every shortfall, an unreadable theme can still be imported, and
  Enter and Escape choose Cancel. *Test:* `tests/gui-smoke.py`, a theme whose every colour is
  the same grey, which still has a focus colour (measured 2026-12-23): one line per shortfall,
  Cancel is the default, Escape rejects; answered Import with a built-in theme in use, the
  stylesheet and the tray's attention icon are the new theme's. Breaks when the list is
  capped, or the first button becomes the default.

- **INV-10** Nothing `ThemesDialog` shows is drawn in an imported theme, and the stored theme is
  back when it closes, whatever happened. *Test:* `tests/gui-smoke.py`, an imported theme in use:
  the application's stylesheet is a built-in theme's in the dialog, each question and a failure,
  also after a text-size change and a desktop change made while it is open; after Close, and after
  an exception, it is the imported theme's again and the setting never changed. Breaks when the
  restore is not in a `finally`.

- **INV-11** One key press restores a readable theme. *Test:* `tests/gui-smoke.py` sends a real
  Ctrl+Shift+T to the main window and to Settings, with the all-grey theme in use: the setting, the
  stylesheet, the picker and the tray icon are Follow system's. Breaks when the shortcut belongs to
  the Settings button, which is hidden most of the time.

- **INV-12** A stored theme that is missing or unusable at start gives Follow system and a message,
  and leaves the setting as it was. *Test:* `tests/gui-smoke.py`, the file deleted, cut short and
  edited to have no focus colour. Breaks when the fallback is stored.

- **INV-13** The folder never grows past `MAX_THEMES` through OneUp, a replacement is allowed at the
  limit, and a file counts only under its own id. *Test:* `tests/theme-file-test.py`: at the limit, a
  new name is refused and a stored one saved; a copy under another name is unusable; a stored theme
  with a built-in theme's name loads; a name holding a joiner between a letter and its accent is saved
  and loads. Breaks when the limit is checked before asking whether the theme is there, or the name
  is put in NFC before characters are dropped.

- **INV-14** Removing a theme never deletes its file for good, and a theme whose file could not be
  removed stays. *Test:* `tests/theme-file-test.py` with the bin call replaced: one that accepts, one
  that refuses. `tests/gui-smoke.py`: removing the theme in use stores Follow system; removing
  another changes nothing in use. Breaks when a failed bin falls back to `unlink`.

- **INV-15** The guide's table lists exactly `COLOURS`, in order, and its example is accepted with no
  shortfall and nothing ignored. *Test:* `tests/theme-file-test.py` reads the page. Breaks when a
  colour is added and the page is not changed.

## 6. Failure modes

- **A stored file is edited by hand.** Nothing changes until the next `load`. It then loads with no
  warning, because the check runs at import; Ctrl+Shift+T is the way back.
- **A hand edit leaves no focus colour.** ONEUP-0027 INV-13's fallback applies, now reachable by a
  user.
- **A built-in theme's colours change in a later OneUp.** An imported theme that left colours out
  follows them, and a pair that read well may stop doing so. A file made with *Save this theme as a
  file* holds every colour and cannot.
- **A later OneUp ships a theme with an imported theme's name.** Both are listed; their ids differ.
- **An older OneUp starts with an imported theme stored.** It does not know the id, so it uses Follow
  system and leaves the setting alone.
- **The main window is hidden in the tray while a dialog is open.** Qt ignores a shortcut on a hidden
  window, so Ctrl+Shift+T does nothing until OneUp is opened.
- **Another dialog that blocks the main window is open**, such as Repositories. Qt gives it the
  keyboard, so Ctrl+Shift+T does nothing until it is closed (measured 2026-12-23).
- **The chosen file is on a slow network drive.** The window waits for the read.
- **The desktop has no bin**, or the folder is on a disk without one: Remove says so, and the user can
  delete the file by hand; the message gives its path.

## 7. Tests

| Locks in | Test | New? |
| --- | --- | --- |
| INV-1 to INV-5, INV-13, INV-14 (the bin), INV-15 | `tests/theme-file-test.py` — reading, writing and keeping themes, with no window | new suite |
| INV-6 to INV-12, INV-14 (the theme in use) | `tests/gui-smoke.py` | new scenarios |

The new suite needs PySide6, so it exits 77 without it, as `tests/gui-smoke.py` does, and is named in
`local-CI.sh`, `release.yml`, `docs/standards/testing.md` §1 and `docs/standards/workflow.md` §6. It
sets its own `HOME` and `XDG_CONFIG_HOME`, so it never touches the user's themes. The window tests
replace the file choosers and the question, so none waits for a person. Each test is seen failing
against a tree without the code it guards.

## 8. Docs & release

- **`docs/making-a-theme.md`** — new, for someone who has never edited such a file: save, edit, rename,
  import, repeat; a table with a row for each colour; how a colour is written; what "4.5 to 1" means;
  what each common refusal means; Ctrl+Shift+T; sharing and removing; a complete example.
- **`README.md`** — the themes bullet gains a sentence and the link.
- **`CHANGELOG.md`** — one `Added` entry.
- **`docs/specs/ONEUP-0027-themes.md`** — §10's custom-themes line points here, and INV-13 no longer
  says nothing can reach the fallback.
- **`docs/standards/ui-and-accessibility.md`** §7 — the pass-every-check rule binds the themes OneUp
  ships; an imported one is measured by the same tables and may be used after a warning, but never
  without a focus colour.
- **`docs/standards/security.md`** §4 — a theme file is untrusted input; its values are checked by shape
  before they reach the stylesheet.
- **`docs/standards/files-and-naming.md`** — the two modules, the suite and the guide, where it lists their
  kind.

A new feature and no change to an existing file or setting, so a MINOR release.

## 9. Alternatives considered (and rejected)

- **Accept a Qt stylesheet.** More freedom, but it can hide controls and load files, and cannot be checked.
- **Use the palette's own key names in the file.** They are short codes such as `tname`, and renaming one
  would break people's files.
- **Require every colour.** Safer against a later change to Midnight, but a first theme would need dozens of
  lines, and a colour added later would break every file.
- **Fewer colours, with the rest worked out from them.** ONEUP-0027 §9 rejects working a palette out from a
  hue at run time; and what is worked out can fail the contrast check in ways the file's author cannot fix.
- **Refuse any theme below the floors.** Decided against (§3).
- **Fall back to black or white when no focus colour can be worked out.** Offered to the user on 2026-12-23 and
  declined: the highlight could be too faint to find.
- **Keep the user's own file and remember its path.** Clearing the Downloads folder would lose the theme.
- **Theme only the dialog.** ONEUP-0027 INV-7 forbids it, and LocalWebServerManager measured that a dialog
  under a styled parent keeps the parent's colours.

## 10. Out of scope

- **An editor inside OneUp, a gallery, or downloading themes.** Deferred; not queued.
- **An imported theme as one of Follow system's two.** Deferred; not queued.
- **Changing layout, spacing or fonts from a theme.** A theme supplies colours only
  (`docs/standards/ui-and-accessibility.md` §7).

## 11. Cold-eyes loop log

| Loop | Date | Findings | Outcome |
| --- | --- | --- | --- |
| 1 | 2026-12-23 | Q1 4 · Q2 2 · Q3 3 · Q4 1 — all 10 verified, 0 dismissed | all fixed. 2 lanes, one Opus and one Sonnet, each holding every question. Five were found by running the spec's claims before the lanes read it: the warning banner can never lack a focus colour, so its refusal row could not be tested; the switch's advice was wrong for a white and black pair; two derived pairs INV-6 asked to fail cannot; `focus_report`'s rows carry no key; and a modal dialog blocks Ctrl+Shift+T. Both lanes found that a first import was never applied, and that a stored theme would be refused once a built-in took its name |
| 2 | 2026-12-23 | Q1 1 · Q2 1 — both 2 verified, 0 dismissed | both fixed, read by no lane: the build is their reader. 2 lanes, one Opus and one Sonnet, each holding every question; the Sonnet lane found nothing. `focus_refusal` took only a label and was asked for the error's text; the picker's separator shows as an empty row. The spec cap of two loops is reached, and it is a calm cap: neither finding landed on text this run wrote. The whole document was new, so there is no share of findings on the change under review to give |
