# Making a colour theme for OneUp

A theme is a small text file. You save one of OneUp's own, change its colours, and import it.

## Make one

1. Open **Settings › Appearance › Your themes**.
2. Choose **Save this theme as a file**. You get a file holding every colour of the theme in use.
3. Open that file in a text editor, such as Kate.
4. Change `"name"` to a name of your own.
5. Change any colours you like (below), and save the file.
6. Back in **Your themes**, choose **Import a theme** and pick the file. OneUp switches to it.

To change it again, edit the file and import it again. The same name replaces the theme you had;
OneUp asks first. OneUp keeps its own copy, so moving or deleting your file changes nothing.

**If you cannot read the window, press Ctrl+Shift+T.** OneUp goes back to Follow system. Your theme
stays in the list. If another OneUp window such as Repositories is open, close it first with Escape.

## How a colour is written

A colour is `#` and six characters from `0`–`9` and `a`–`f`: two for red, two for green, two for
blue. `#000000` is black and `#ffffff` is white. Any colour picker shows this code.

Some entries take **two colours** in square brackets, and OneUp blends from the first to the second:

```text
"main_button": ["#3779bd", "#2f6fe0"]
```

## The file

```json
{
  "oneup_theme": 1,
  "name": "Teal lines",
  "base": "dark",
  "colours": {
    "frame": ["#2dd4bf", "#38bdf8"],
    "row_ring": ["#2dd4bf", "#38bdf8"]
  }
}
```

- `oneup_theme` is always `1`.
- `name` is what the theme list shows, up to 40 characters. It cannot be the name of one of OneUp's
  own themes.
- `base` is `"dark"` or `"light"`. A colour you leave out comes from Midnight or Daylight, and
  high contrast uses white on black or black on white.
- `colours` holds as many or as few of these as you like:

| Name | What it colours |
| --- | --- |
| `window` | the window behind the main panel, and the dialogs |
| `card` | the main panel |
| `row` | a task's row |
| `row_hover` | the row under the mouse |
| `heading` | headings |
| `tagline` | the quiet line under a heading |
| `row_title` | a row's name, and ordinary labels |
| `row_text` | a row's description |
| `badge` | the count badge |
| `badge_text` | the badge's text |
| `log` | the log and the package lists |
| `log_text` | their text |
| `log_border` | their border |
| `status_text` | the status line |
| `last_run_text` | the “Last run” line |
| `warning_text` | overdue and warning text |
| `progress_track` | the empty part of the progress bar |
| `progress` | the filled part of the progress bar (two colours) |
| `button_text` | the text of an outlined button |
| `button_border` | an outlined button's border, and the scrollbars |
| `highlight` | a button under the mouse, the current tab, the package being worked on |
| `link` | buttons that are only text |
| `link_hover` | the same under the mouse |
| `disabled` | a button that cannot be used now |
| `disabled_text` | its text |
| `tooltip` | a tooltip |
| `tooltip_text` | its text |
| `tooltip_border` | its border |
| `switch_on` | a switch that is on, and finished packages |
| `switch_off` | a switch that is off |
| `switch_symbol` | the shape on the switch |
| `switch_knob` | the switch's round knob |
| `switch_outline` | the switch's outline, in high contrast only |
| `switch_knob_outline` | the knob's outline, in high contrast only |
| `tray_alert` | the tray icon's disc when updates are waiting |
| `tray_idle` | the plain tray disc, seen only if OneUp's icon is missing |
| `tray_outline` | the disc's outline |
| `tray_symbol` | the disc's symbol |
| `main_button` | the Run button, top to bottom (two colours) |
| `main_button_hover` | the same under the mouse (two colours) |
| `main_button_pressed` | the same while pressed (two colours) |
| `danger_button` | Stop and Restart, top to bottom (two colours) |
| `danger_button_hover` | the same under the mouse (two colours) |
| `filled_button_text` | the text on all of those buttons |
| `danger_border` | the restart banner's outline |
| `frame` | the thin line round the main panel, corner to corner (two colours) |
| `row_ring` | the thin line round a row, corner to corner (two colours) |
| `row_ring_hover` | the same under the mouse (two colours) |
| `warning_tint` | the wash behind the warning banner |
| `danger_tint` | the wash behind the restart banner |
| `information_tint` | the wash behind the information banner, left to right (two colours) |

## When OneUp says a theme is hard to read

OneUp measures how far each colour stands out from what is behind it. *4.5 to 1* is what text needs
and *3 to 1* what a border or a symbol needs, from the international guidelines for readable screens
(WCAG 2.2). A line such as

```text
A row's description on a row: 2.31 to 1, needs 4.5 to 1 (row_text, row)
```

means `row_text` is too close to `row`. Make one lighter or the other darker. You can import the
theme anyway: what is easy to read differs from person to person.

## When OneUp cannot import a theme

| OneUp says | What to do |
| --- | --- |
| the file has a typing mistake near a line | look there, and on the line above, for a missing or extra comma, quote or bracket. The last entry in a list has no comma after it |
| something is not a colour | write `#` and six characters, in quotes |
| something needs two colours | write both in square brackets, as above |
| something is given twice | delete one of the two |
| the name is one of OneUp's own | change `"name"` |
| it was made for a newer OneUp | update OneUp |
| it could not show where the keyboard is | OneUp marks the button the keyboard is on with a colour that stands out from everything round it, and with these colours there is none. Change the ones it names |
| it keeps at most 20 themes | remove one first |

## Share or remove one

Send somebody the file; they import it the same way. A theme holds colours and a name, nothing else.

**Remove**, in **Your themes**, moves OneUp's copy to the desktop's bin.

## A complete theme

```json
{
  "oneup_theme": 1,
  "name": "Harbour",
  "base": "dark",
  "colours": {
    "window": "#0d1519",
    "card": "#111b20",
    "row": "#17252b",
    "row_hover": "#1b2c33",
    "heading": "#f4f7fb",
    "tagline": "#8b95a5",
    "row_title": "#eef2f8",
    "row_text": "#a7b0be",
    "badge": "#1d4252",
    "badge_text": "#cfe0ff",
    "log": "#0a1216",
    "log_text": "#cdd6e2",
    "log_border": "#24363e",
    "status_text": "#c3ccd9",
    "last_run_text": "#828d9d",
    "warning_text": "#f5a623",
    "progress_track": "#0a1216",
    "progress": ["#2dd4bf", "#38bdf8"],
    "button_text": "#c7d0dd",
    "button_border": "#6e7a80",
    "highlight": "#5ab0ff",
    "link": "#5ab0ff",
    "link_hover": "#6fb6ff",
    "disabled": "#24343b",
    "disabled_text": "#aeb7c4",
    "tooltip": "#17252b",
    "tooltip_text": "#e9edf3",
    "tooltip_border": "#4aa3ff",
    "switch_on": "#26a95e",
    "switch_off": "#e74c3c",
    "switch_symbol": "#ffffff",
    "switch_knob": "#ffffff",
    "switch_outline": "#ffffff",
    "switch_knob_outline": "#000000",
    "tray_alert": "#ba7e1b",
    "tray_idle": "#888888",
    "tray_outline": "#ffffff",
    "tray_symbol": "#3a2600",
    "main_button": ["#3779bd", "#2f6fe0"],
    "main_button_hover": ["#0073e0", "#256eee"],
    "main_button_pressed": ["#1573db", "#2560c8"],
    "danger_button": ["#bf5544", "#d6412a"],
    "danger_button_hover": ["#df2e10", "#d83a21"],
    "filled_button_text": "#ffffff",
    "danger_border": "#e0553f",
    "frame": ["#2dd4bf", "#38bdf8"],
    "row_ring": ["#2dd4bf", "#38bdf8"],
    "row_ring_hover": ["#68b8ff", "#3ae4fa"],
    "warning_tint": "#e9b23f",
    "danger_tint": "#e74c3c",
    "information_tint": ["#4aa3ff", "#22d3ee"]
  }
}
```
