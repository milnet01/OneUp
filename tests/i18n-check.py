#!/usr/bin/env python3
"""Source checks for the translation groundwork — the rules no reader catches.

Each guards a way the window could stop being translatable, or stop mirroring
for right-to-left languages, without any test noticing:

  INV-1   nothing under oneup/engine/ touches translation machinery: the half
          that runs as root has no locale.
  INV-3   nothing sets the layout direction, and no widget reads its own. An
          explicit setLayoutDirection overrides `-reverse`, so the right-to-left
          pass would go green while running left to right. tests/ is read too:
          one in the suite defeats `-reverse` exactly as one in the window does.
  INV-6   no left- or right-handed stylesheet property and no AlignLeft or
          AlignRight anywhere under oneup/: Qt mirrors neither, so each is a
          control on the wrong side in Arabic and Hebrew only.
  INV-7   every string handed to a user in oneup/gui/ is wrapped for
          translation: no bare literal, f-string, `+`, `%` or `.join` at any
          call on the closed list below. It reads the argument at the call, so a
          sentence assembled into a variable first is invisible to it.
  INV-12  no wording is derived by a case change or joined with a literal
          separator under oneup/gui/: CJK has no case and its list separator is
          not ", ". Every such call is data — a search key, an argv, a log line —
          and is on the closed exemption list below with the reason.
  INV-8   the catalogue extracts and compiles, and a finished translation
          survives the round trip. pyside6-lupdate is given the .py files, never
          the directory, which extracts nothing. The one check that needs the Qt
          tools: it alone skips without them, and says so.
  INV-10  nothing sets QFont.NoFontMerging, so a glyph the chosen font lacks is
          always drawn from a font that has it — CJK text never draws as boxes.
  INV-11  no widget caps the size its text can grow to. Every fixed- or
          maximum-size call, and every width/height/max-width/max-height in the
          window's two stylesheets, is on the closed exemption list below, and
          each entry says why that site shows no text or scrolls it.

An AST walk, not a grep: a mention in a docstring or comment is prose and must
not fail the gate. The source checks are stdlib-only and always run; INV-8 alone
uses the Qt tools, in subprocesses. Exit 1 on any failure; otherwise 77 when INV-8
was skipped, so that no gate reads the run as a full pass, and 0 when all of it ran.
`local-CI.sh` and the release workflow both name it by hand, because nothing in
this project discovers tests.

Contract: `docs/specs/ONEUP-0032-i18n.md` §5.
"""
import ast
import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import harness
from harness import check, docstring_ids

REPO = Path(__file__).resolve().parent.parent
PKG = REPO / "oneup"
GUI = PKG / "gui"
ENGINE = PKG / "engine"
TESTS = REPO / "tests"
THEME = GUI / "theme.py"


def _modules(root: Path, skip: tuple[Path, ...] = ()):
    """Every Python module under `root`, with its parsed tree."""
    paths = sorted(root.rglob("*.py"))
    # ONEUP-0627: a moved root yields nothing, and every rule over it then passes.
    if not paths:
        check(f"{_rel(root)}/ yields a module to read", False)
    for path in paths:
        if path.resolve() not in skip:
            yield path, ast.parse(path.read_text(), filename=str(path))


def _rel(path: Path) -> str:
    return str(path.relative_to(REPO))


def _found(offenders: list[str]) -> str:
    return "; ".join(offenders) or "none"


# INV-11's closed exemption list. A size cap on a widget that shows a translatable
# string clips a longer or wider translation, so every cap must be here, with the
# reason it shows no text or scrolls it. Keyed by (file, method, the receiver as
# written) for a call, and by (selector, property) for a stylesheet declaration.
SIZE_CAP_EXEMPT = {
    ("oneup/gui/toggle_switch.py", "setFixedSize", "self"):
        "ToggleSwitch is painted geometry with no label of its own",
    ("oneup/gui/banners.py", "setFixedHeight", "self"):
        "the message strip is a scroll area: its banners scroll rather than clip",
}
QSS_CAP_EXEMPT = {
    ("QComboBox#ThemeCombo::drop-down", "width"):
        "the combo box's arrow sub-control, which shows no text",
    ("QScrollBar:vertical", "width"): "a scrollbar, which shows no text",
    ("QScrollBar:horizontal", "height"): "a scrollbar, which shows no text",
    ("QScrollBar::add-line, QScrollBar::sub-line", "width"):
        "the scrollbar's step arrows, hidden at zero size; they show no text",
    ("QScrollBar::add-line, QScrollBar::sub-line", "height"):
        "the scrollbar's step arrows, hidden at zero size; they show no text",
}
# INV-7's closed list: every call that hands a sentence to a user, with the
# positions of the arguments that carry one. Adding a text-setting call to the
# window means adding it here in the same commit, or it is silently exempt.
_SETTERS = {name: (0,) for name in (
    "setText", "setToolTip", "setWindowTitle", "setAccessibleName",
    "setAccessibleDescription", "setPlaceholderText", "addItem", "setInformativeText",
    "setStatusTip", "setWhatsThis", "setTitle", "addAction", "addMenu",
    "_announce",                        # the screen-reader announcement, a window method
    "setFormat",                        # the progress bar's caption
    "set_badge", "set_size_result",     # TaskRow helpers that set a label's text
    "_page", "_row", "_settings_status")}   # the Settings dialog's own helpers
_SETTERS.update({"showMessage": (0, 1),  # QSystemTrayIcon: title, message
                 "addButton": (0,),
                 "setPlainText": (0,),
                 "getOpenFileName": (1, 3),      # QFileDialog: caption, filter
                 "getSaveFileName": (1, 3),
                 "getExistingDirectory": (1,)})
_MESSAGE_BOX = {"warning", "critical", "information", "question"}   # (parent, title, text)
_HELPERS = {                             # project helpers whose parameter reaches a user
    "show_warning": (1,), "_confirm_reboot": (1, 2), "_set_activity": (1,),
    "_notify_when_away": (1,), "_notify": (0, 1), "notify": (0, 1),
    "_make_banner": (3,)}                # (win, frame name, button name, button text, …)
_WIDGETS = {"QLabel", "QPushButton", "QCheckBox", "QAction", "QGroupBox",
            "QToolButton", "QRadioButton", "QMenu",
            "QListWidgetItem"}                               # text as argument 0
# The keyword names those arguments go by, checked at any call above.
_SENTENCE_KEYWORDS = {"text", "title", "body", "btn_text", "name", "description",
                      "message", "format"}


def _translated(node: ast.AST) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("translate", "tr"))


def _unwrapped(node: ast.AST) -> str | None:
    """Why this argument is an unwrapped sentence, or None if it is not one. A
    translate/tr call passes — and so does `.format` on one, which is
    `wording-and-translation.md` §6.2's own form, and a `.join` whose separator is
    not a literal, which is how ONEUP-0032 §4.5 joins a list. A literal with no
    letter in it (an empty string, a lone symbol) is not a sentence."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return "a bare literal" if any(c.isalpha() for c in node.value) else None
    if isinstance(node, ast.JoinedStr):
        return "an f-string"
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return "a + or % concatenation"
    if isinstance(node, ast.IfExp):
        return _unwrapped(node.body) or _unwrapped(node.orelse)
    if isinstance(node, ast.BoolOp):
        return next((why for value in node.values if (why := _unwrapped(value))), None)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr == "join" and isinstance(node.func.value, ast.Constant):
            return "a .join on a literal separator"   # a translated separator passes
        if node.func.attr == "format" and not _translated(node.func.value):
            return "a .format on something not translated"
    return None


def _sentence_args(call: ast.Call) -> tuple[int, ...]:
    func = call.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    if isinstance(func, ast.Attribute) and name in _MESSAGE_BOX:
        owner = func.value                       # QMessageBox or QtWidgets.QMessageBox
        if getattr(owner, "id", getattr(owner, "attr", "")) == "QMessageBox":
            return (1, 2)
    if name in _HELPERS:
        return _HELPERS[name]
    if name == "drawText":                  # the text is last in every form in use
        return (len(call.args) - 1,)
    if name in _WIDGETS:
        return (0,)
    return _SETTERS.get(name, ()) if isinstance(func, ast.Attribute) else ()


def _unwrapped_sentences(tree: ast.AST) -> list[tuple[int, str]]:
    """(line, why) for every unwrapped sentence handed to a call on the closed list,
    by position or by keyword."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not (positions := _sentence_args(node)):
            continue
        handed = [node.args[i] for i in positions if i < len(node.args)]
        handed += [kw.value for kw in node.keywords if kw.arg in _SENTENCE_KEYWORDS]
        found += [(node.lineno, why) for arg in handed if (why := _unwrapped(arg))]
    return found


# INV-12's closed exemption list, keyed by (file, enclosing function, call). Every
# entry is data no user reads as wording.
WORD_LOGIC_EXEMPT = {
    ("oneup/gui/auth.py", "_lists_zypper_rule", "join ' '"):
        "rejoins a `sudo -l` entry wrapped across lines, to parse it; never shown",
    ("oneup/gui/autostart.py", "_arg", "join ''"):
        "quotes one argument for a systemd unit's or .desktop file's command line",
    ("oneup/gui/autostart.py", "_autostart_text", "join ''"):
        "the .desktop file's own key lines, read by the desktop",
    ("oneup/gui/autostart.py", "_startboot_enabled", "lower"):
        "reads a .desktop file's true or false as a flag",
    ("oneup/gui/banners.py", "_paragraphs", "join '\\n\\n'"):
        "sets whole translated paragraphs one under another: layout, not wording",
    ("oneup/gui/banners.py", "restart_services", "join ','"):
        "the unit names for the engine's --restart-services= argument, never shown",
    ("oneup/gui/contrast.py", "bad_exceptions", "lower"):
        "a search key: looks for deferral words in a contrast exemption's reason",
    ("oneup/gui/contrast.py", "report", "join '\\n'"):
        "a developer's contrast report, printed for a palette author",
    ("oneup/gui/details_dialog.py", "details_text", "join '\\n'"):
        "layout, not wording: the details box's lines, each translated or zypper's own",
    ("oneup/gui/details_dialog.py", "flatpak_text", "join '\\n'"):
        "layout, not wording: a Flatpak's details lines, each translated or the catalogue's own",
    ("oneup/gui/diagnostics.py", "build_diagnostics", "join '  '"):
        "the bug-report payload, read by a developer (ONEUP-0032 §10)",
    ("oneup/gui/diagnostics.py", "build_diagnostics", "join '\\n'"):
        "the bug-report payload's lines, read by a developer",
    ("oneup/gui/flatpak_details.py", "_flat", "join ' '"):
        "the catalogue's own words, whitespace collapsed (ONEUP-0260 §4.7)",
    ("oneup/gui/flatpak_details.py", "_flat", "join ''"):
        "the catalogue's own text runs, inline markup dropped",
    ("oneup/gui/flatpak_details.py", "_text", "join '\\n'"):
        "the catalogue's own paragraphs and bullets, one per line",
    ("oneup/gui/flatpak_details.py", "flatpak_arch", "lower"):
        "a machine architecture name mapped to Flatpak's, never shown",
    ("oneup/gui/layout_rail.py", "__init__", "join '\\n'"):
        "layout, not wording: a card's three lines, each one its own field",
    ("oneup/gui/layout_rows.py", "__init__", "join '\\n'"):
        "layout, not wording: the package cell's name above its source",
    ("oneup/gui/package_details.py", "parse_info", "join '\\n'"):
        "zypper's own description lines, shown as zypper gives them (ONEUP-0260 §10)",
    ("oneup/gui/paths.py", "_resolve_engine", "join '; '"):
        "the stderr line naming the paths the resolver tried",
    ("oneup/gui/paths.py", "engine_argv", "join '; '"):
        "an exception message, for a developer",
    ("oneup/gui/paths.py", "engine_tried", "join '\\n'"):
        "one path or tool name per line — data, not a sentence",
    ("oneup/gui/repos.py", "_parse_repos", "lower"):
        "reads zypper's Yes/No column as a flag",
    ("oneup/gui/repos.py", "_repo_purpose", "lower"):
        "a search key over the alias, name and URL",
    ("oneup/gui/repos.py", "_build_apply_command", "join ' '"):
        "a shell script's argument slots, for pkexec",
    ("oneup/gui/repos.py", "_build_apply_command", "join ' && '"):
        "chains shell commands for pkexec",
    ("oneup/gui/run.py", "_engine_args", "join ','"):
        "the engine's --steps= argument",
    ("oneup/gui/run.py", "_adopt_held_engine", "join ','"):
        "the go-ahead file's step list, read by the engine",
    ("oneup/gui/run.py", "handle_lines", "join '\\n'"):
        "the log pane's lines, as the engine and zypper printed them",
    ("oneup/gui/self_update.py", "version_text", "join '.'"):
        "a version number's X.Y.Z, the form its tag and the signature use",
    ("oneup/gui/theme.py", "derive_focus", "join ', '"):
        "an exception message naming colours, for a palette author",
    ("oneup/gui/theme_file.py", "__init__", "join ' '"):
        "an exception message, for a developer; the window shows its reasons",
    ("oneup/gui/theme_file.py", "id", "casefold"):
        "a theme's identity: the same name in another letter case is the same theme",
    ("oneup/gui/theme_file.py", "_printable", "join ''"):
        "the user's own text with its invisible characters dropped",
    ("oneup/gui/theme_file.py", "_clean_name", "join ' '"):
        "the user's own theme name, white space collapsed",
    ("oneup/gui/theme_file.py", "is_reserved", "casefold"):
        "a search key: is the name one of OneUp's own?",
    ("oneup/gui/theme_file.py", "_colour_value", "lower"):
        "a colour's hexadecimal digits",
    ("oneup/gui/theme_file.py", "_load_one", "join '\\n'"):
        "layout, not wording: whole translated reasons one under another",
    ("oneup/gui/theme_manager.py", "shortfall_line", "join ', '"):
        "names as the theme file spells them, in every language",
    ("oneup/gui/theme_manager.py", "ignored_note", "join ', '"):
        "names copied from the theme file",
    ("oneup/gui/theme_manager.py", "_question", "join '\\n'"):
        "layout, not wording: one translated line per colour pair",
    ("oneup/gui/theme_manager.py", "_question", "join '\\n\\n'"):
        "layout, not wording: whole translated paragraphs one under another",
    ("oneup/gui/theme_manager.py", "_refuse", "join '\\n\\n'"):
        "layout, not wording: whole translated reasons one under another",
    ("oneup/gui/theme_manager.py", "imported_by_name", "casefold"):
        "a sort key over the user's own theme names",
    ("oneup/gui/update_dialog.py", "notes_markdown", "join '\\n\\n'"):
        "layout, not wording: Markdown's blank line between versions, each translated",
}
# ONEUP-0627: an exemption covers this many sites and no more; one, unless said here.
WORD_LOGIC_SITES = {
    ("oneup/gui/diagnostics.py", "build_diagnostics", "join '\\n'"): 2,
    ("oneup/gui/theme_file.py", "is_reserved", "casefold"): 3,
    ("oneup/gui/theme_file.py", "_colour_value", "lower"): 3,
}
_CASE_CALLS = {"lower", "upper", "capitalize", "title", "swapcase", "casefold"}


def _enclosing(tree: ast.AST) -> dict[int, str]:
    """id(node) -> the name of the function it sits in."""
    where: dict[int, str] = {}

    def walk(node, name):
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, (ast.FunctionDef,
                                                     ast.AsyncFunctionDef)) else name
            where[id(child)] = inner
            walk(child, inner)
    walk(tree, "<module>")
    return where


_CAP_CALLS = {"setFixedWidth", "setFixedHeight", "setFixedSize",
              "setMaximumWidth", "setMaximumHeight", "setMaximumSize"}
_HANDED_QSS = re.compile(
    r"\b(?:margin|padding|border)(?:-(?:top|bottom))?-(?:left|right)"
    r"(?:-(?:width|color|style|radius))?\s*:"
    r"|\b(?:text-align|float)\s*:\s*(?:left|right)\b"
    r"|\bsubcontrol-position\s*:[^;{}\"]*\b(?:left|right)\b"
    r"|\bqproperty-alignment\b")
_QSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_QSS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_QSS_CAP = re.compile(r"(?:^|;)\s*(max-width|max-height|width|height)\s*:")


def _stylesheets() -> dict[str, str]:
    """The window's two stylesheet templates, `_QSS` and `_HC_QSS`, by name."""
    sheets = {}
    for node in ast.parse(THEME.read_text()).body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id in ("_QSS", "_HC_QSS")):
            value = node.value       # `Template(r"""…""")`: the template is its argument
            if isinstance(value, ast.Call) and value.args:
                value = value.args[0]
            sheets[node.targets[0].id] = ast.literal_eval(value)
    return sheets


_ROUND_TRIP = """
import sys
from PySide6.QtCore import QCoreApplication, QTranslator
app = QCoreApplication([])
t = QTranslator()
ok = t.load(sys.argv[1]) and app.installTranslator(t)
print("TRANSLATED" if ok and QCoreApplication.translate(sys.argv[2], sys.argv[3])
      == sys.argv[4] else "ENGLISH")
"""


def _catalogue_round_trip() -> bool:
    """INV-8: extract, finish one message, compile, and read it back through Qt.
    False when the Qt tools are absent, so nothing was checked."""
    lupdate, lrelease = shutil.which("pyside6-lupdate"), shutil.which("pyside6-lrelease")
    if not (lupdate and lrelease):
        print("  SKIP - INV-8 needs pyside6-lupdate and pyside6-lrelease, not installed")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        ts, qm = os.path.join(tmp, "oneup_xx.ts"), os.path.join(tmp, "oneup_xx.qm")
        files = [str(p) for p in sorted(PKG.rglob("*.py"))]
        subprocess.run([lupdate, *files, "-ts", ts],  # noqa: S603 — fixed argv, no shell.
                       capture_output=True, check=True)
        tree = ET.parse(ts)   # noqa: S314 — the file lupdate wrote a moment ago
        contexts = {c.findtext("name"): c for c in tree.getroot().iter("context")}
        wanted = {"markers", "steps", "run", "window", "_Counted"}
        check(f"ONEUP-0032 INV-8: extraction reaches the window and its tables (missing: "
              f"{_found(sorted(wanted - set(contexts)))})", wanted <= set(contexts))
        counted = list(contexts.get("_Counted", ET.Element("x")).iter("message"))
        singular = [m.findtext("source") for m in counted if m.get("numerus") != "yes"]
        check(f"ONEUP-0032 INV-8: the counted sentences extract as plurals "
              f"(not: {_found(singular)})", bool(counted) and not singular)
        if "markers" not in contexts:
            return True         # reported above; there is nothing to round-trip
        target = next(m for m in contexts["markers"].iter("message")
                      if m.get("numerus") != "yes")
        source = target.findtext("source")
        translation = target.find("translation")
        translation.attrib.pop("type", None)
        translation.text = "INV-8 round trip"
        tree.write(ts, encoding="utf-8", xml_declaration=True)
        subprocess.run([lrelease, ts, "-qm", qm],  # noqa: S603 — fixed argv, no shell.
                       capture_output=True, check=True)
        out = subprocess.run(  # noqa: S603 — this interpreter, a fixed script.
            [sys.executable, "-c", _ROUND_TRIP, qm, "markers", source, "INV-8 round trip"],
            capture_output=True, text=True, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        check("ONEUP-0032 INV-8: a finished translation survives extract, compile and load",
              out.stdout.strip() == "TRANSLATED")
    return True


def _engine_translation(tree: ast.AST) -> list[tuple[int, str]]:
    """(line, what) for every way a module reaches translation machinery, an import of
    the window's package included (ONEUP-0627)."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            else:
                base = node.module or ""
                mods = [base] + [f"{base}.{a.name}" if base else a.name for a in node.names]
            for mod in mods:
                parts = mod.split(".")
                relative = getattr(node, "level", 0) > 0
                if (parts[0] in ("gettext", "PySide6") or parts[:2] == ["oneup", "gui"]
                        or (relative and parts[0] == "gui")):
                    found.append((node.lineno, f"imports {mod}"))
                    break
        elif isinstance(node, ast.Name) and node.id in (
                "QTranslator", "QCoreApplication", "QT_TRANSLATE_NOOP"):
            found.append((node.lineno, f"names {node.id}"))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr == "tr"):
            found.append((node.lineno, "calls .tr()"))
    return found


def _check_engine_purity() -> None:
    # --- INV-1: the engine has no translation machinery at all.
    offenders = [f"{_rel(path)}:{line} {what}" for path, tree in _modules(ENGINE)
                 for line, what in _engine_translation(tree)]
    check(f"ONEUP-0032 INV-1: nothing under oneup/engine/ touches translation "
          f"({_found(offenders)})",
          not offenders)
    planted = ast.parse("from ..gui import i18n\nfrom .. import gui\nimport oneup.gui.steps\n"
                        "from oneup.gui import steps\nimport gettext\nfrom . import proc\n")
    check("ONEUP-0032 INV-1: the rule sees every spelling of an import from oneup.gui",
          [line for line, _ in _engine_translation(planted)] == [1, 2, 3, 4, 5])


def _direction_reads(tree: ast.AST) -> list[tuple[int, str]]:
    """(line, name) for a direction set, or read from anything but the application."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        if node.attr in ("setLayoutDirection", "layoutDirection"):
            found.append((node.lineno, node.attr))
        elif node.attr in ("isRightToLeft", "isLeftToRight"):
            owner = getattr(node.value, "id", getattr(node.value, "attr", ""))
            if owner not in ("QApplication", "QGuiApplication", "app"):   # ONEUP-0627
                found.append((node.lineno, node.attr))
    return found


def _check_layout_direction() -> None:
    # --- INV-3: the direction is Qt's to derive — never set, never read per widget.
    offenders = []
    this = Path(__file__).resolve()
    for root in (PKG, TESTS):
        for path, tree in _modules(root, skip=(this,)):
            offenders += [f"{_rel(path)}:{line} {name}" for line, name in _direction_reads(tree)]
    check(f"ONEUP-0032 INV-3: nothing sets the layout direction or reads a widget's own "
          f"({_found(offenders)})", not offenders)
    planted = ast.parse("w.setLayoutDirection(d)\nw.layoutDirection()\nself.isRightToLeft()\n"
                        "w.isLeftToRight()\nQtWidgets.QApplication.isRightToLeft()\n")
    check("ONEUP-0032 INV-3: the rule sees a widget reading its own direction",
          sorted(line for line, _ in _direction_reads(planted)) == [1, 2, 3, 4])


def _check_handedness() -> None:
    # --- INV-6: nothing handed — not in any string under oneup/ (every stylesheet
    # the window applies is one), and no fixed-side alignment flag. Docstrings are
    # prose and are skipped; `text-align: center` has no hand and is not matched.
    offenders = []
    for path, tree in _modules(PKG):
        docs = docstring_ids(tree)
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and id(node) not in docs):
                offenders += [f"{_rel(path)}:{node.lineno} {m.group(0).strip()}"
                              for m in _HANDED_QSS.finditer(node.value)]
            elif isinstance(node, ast.Attribute) and node.attr in ("AlignLeft", "AlignRight"):
                offenders.append(f"{_rel(path)}:{node.lineno} {node.attr}")
    check(f"ONEUP-0032 INV-6: nothing under oneup/ is left- or right-handed ({_found(offenders)})",
          not offenders)
    handed = ("margin-left: 1px", "padding-right:2px", "border-left-width: 3px",
              "border-right-color: red", "border-top-left-radius: 4px", "float: right",
              "subcontrol-position: top right", "text-align: left", "qproperty-alignment: x")
    either = ("text-align: center", "border-top-width: 1px", "subcontrol-position: top center")
    missed = [s for s in handed if not _HANDED_QSS.search(s)]
    missed += [s for s in either if _HANDED_QSS.search(s)]
    check(f"ONEUP-0032 INV-6: the rule tells a handed property from the rest ({_found(missed)})",
          not missed)


def _check_wrapped_sentences() -> None:
    # --- INV-7: every sentence a user is handed is wrapped.
    offenders = []
    for path, tree in _modules(GUI):
        offenders += [f"{_rel(path)}:{line} {why}"
                      for line, why in _unwrapped_sentences(tree)]
    check(f"ONEUP-0032 INV-7: every sentence handed to a user is wrapped ({len(offenders)} not: "
          f"{_found(offenders)})", not offenders)
    # ONEUP-0627: one line per rejected form and per newer call, then two that pass.
    forms = ast.parse('w.setText("Plain words")\n'
                      'w.setText(f"{x}")\n'
                      'w.setText(x + y)\n'
                      'w.setText(x % y)\n'
                      'w.setText(", ".join(x))\n'
                      'w.setText("{}".format(x))\n'
                      'w.setText(x if y else "Plain words")\n'
                      'w.setText(x or "Plain words")\n'
                      'w.setPlainText("Plain words")\n'
                      'QListWidgetItem("Plain words")\n'
                      'QFileDialog.getOpenFileName(w, "Plain words", d, f)\n'
                      'painter.drawText(rect, flags, "Plain words")\n'
                      'w.setText(sep.join(x))\n'
                      'w.setText(self.tr("{n}").format(n=x))\n')
    check("ONEUP-0032 INV-7: the rule rejects every form it names, at every call it lists",
          sorted(line for line, _ in _unwrapped_sentences(forms)) == list(range(1, 13)),
          sorted(_unwrapped_sentences(forms)))
    planted = ast.parse('w.setText(text="Plain words")\n'
                        'QtWidgets.QLabel("Plain words")\n'
                        'QtWidgets.QMessageBox.warning(w, "Plain words", x)\n'
                        'notify(title="Plain words", body=x)\n'
                        'banners.show_warning(win, text=f"{x}")\n'
                        'w.setText(x, objectName="Plain")\n'
                        'QtWidgets.QLabel(self.tr("Plain words"))\n')
    check("ONEUP-0032 INV-7: the rule sees a sentence handed by keyword or through a module",
          sorted(line for line, _ in _unwrapped_sentences(planted)) == [1, 2, 3, 4, 5])


def _check_word_logic() -> None:
    # --- INV-12: no wording by case change or literal-separator join.
    offenders, seen = [], collections.Counter()
    for path, tree in _modules(GUI):
        where = _enclosing(tree)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            if node.func.attr in _CASE_CALLS and not node.args:
                call = node.func.attr
            elif node.func.attr == "join" and isinstance(node.func.value, ast.Constant):
                call = f"join {node.func.value.value!r}"
            else:
                continue
            key = (_rel(path), where.get(id(node), "<module>"), call)
            seen[key] += 1
            if key not in WORD_LOGIC_EXEMPT:
                offenders.append(f"{key[0]}:{node.lineno} {key[2]} in {key[1]}")
    check(f"ONEUP-0032 INV-12: no wording by a case change or a literal separator "
          f"({_found(offenders)})",
          not offenders)
    stale = [str(k) for k in WORD_LOGIC_EXEMPT if k not in seen]
    check(f"ONEUP-0032 INV-12: every exemption still names a real site "
          f"({_found(stale)})", not stale)
    miscounted = [f"{k} has {seen[k]} sites, {WORD_LOGIC_SITES.get(k, 1)} exempted"
                  for k in WORD_LOGIC_EXEMPT if k in seen and seen[k] != WORD_LOGIC_SITES.get(k, 1)]
    check(f"ONEUP-0032 INV-12: each exemption covers its own number of sites "
          f"({_found(miscounted)})", not miscounted)


def _check_font_fallback() -> None:
    # --- INV-10: font fallback is never switched off.
    offenders = [f"{_rel(path)}:{node.lineno}"
                 for path, tree in _modules(PKG) for node in ast.walk(tree)
                 if (isinstance(node, ast.Attribute) and node.attr == "NoFontMerging")
                 or (isinstance(node, ast.Name) and node.id == "NoFontMerging")]
    check(f"ONEUP-0032 INV-10: nothing sets QFont.NoFontMerging "
          f"({_found(offenders)})", not offenders)


def _check_size_caps() -> None:
    # --- INV-11: no size cap a translation could outgrow.
    offenders, seen = [], set()
    for path, tree in _modules(GUI):
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in _CAP_CALLS):
                key = (_rel(path), node.func.attr, ast.unparse(node.func.value))
                seen.add(key)
                if key not in SIZE_CAP_EXEMPT:
                    offenders.append(f"{key[0]}:{node.lineno} {key[2]}.{key[1]}")
    sheets = _stylesheets()
    check("ONEUP-0032 INV-11: both stylesheet templates were found and read",
          set(sheets) == {"_QSS", "_HC_QSS"})
    for name, qss in sheets.items():
        for selector, body in _QSS_RULE.findall(_QSS_COMMENT.sub("", qss)):
            for prop in _QSS_CAP.findall(body):
                key = (" ".join(selector.split()), prop)
                seen.add(key)
                if key not in QSS_CAP_EXEMPT:
                    offenders.append(f"{name}: {key[0]} {{ {prop} }}")
    check(f"ONEUP-0032 INV-11: every size cap is on the exemption list ({_found(offenders)})",
          not offenders)
    stale = [str(k) for k in (*SIZE_CAP_EXEMPT, *QSS_CAP_EXEMPT) if k not in seen]
    check(f"ONEUP-0032 INV-11: every exemption still names a real site "
          f"({_found(stale)})", not stale)


def main() -> int:
    _check_engine_purity()
    _check_layout_direction()
    _check_handedness()
    _check_wrapped_sentences()
    _check_word_logic()
    _check_font_fallback()
    _check_size_caps()
    whole = _catalogue_round_trip()

    print(f"\n  {harness.tally()}")
    if harness.FAIL:
        return 1
    return 0 if whole else 77


if __name__ == "__main__":
    sys.exit(main())
