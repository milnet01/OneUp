#!/usr/bin/env python3
"""Structural checks on the oneup/ package — the rules no reader catches.

Every one of these passes review by looking correct and fails only later, in a
place that looks unrelated:

  INV-2  a path constant bound by name (`from .paths import RUN_STATE`), or copied
         at import time (`X = paths.RUN_STATE`), keeps its own copy, so the suite's
         redirect lands somewhere nobody reads: the suite stays green while the
         window deletes the real run's `run.state`.
  INV-3  an engine module importing a Qt-free helper out of `oneup/gui/` passes
         the design's G5 gate — which only proves the engine imports no Qt — and
         still inverts the dependency the split exists to keep one-way.
  INV-4  a module that builds a path from its own `__file__` gets `oneup/gui/`
         rather than the repo root, so the engine is looked for in the wrong
         directory and the Run button fails; and a systemd unit written from one
         runs a package module that does nothing at all. The existing
         assertions pass either way.
  INV-12 the entry point runs as `__main__`, so importing it by name from inside
         the package would execute the whole file a second time under a second
         name — two QApplication set-ups, two of everything.
  engine a launch site that builds its own argv bypasses the resolver, so it can
         launch an engine the window no longer runs, or one the AppImage cannot
         reach. The tell is the engine's name outside paths.py: naming
         `update_system.sh` or `oneup.engine` in code means building the launch.
  0112   (ONEUP-0112 INV-15) a network request outside app_update.py puts a second
         door in the self-update's trust boundary; (INV-17) a module-level
         `cryptography` import makes a package install, which never verifies
         anything, fail to start without a library it does not require.

An AST walk, not a grep: a mention inside a docstring or a comment is prose and
must not fail the gate, and `# noqa`-style evasion is not available.
Stdlib-only, exit 0 on success and 1 on any failure, so it runs wherever Python
does — `local-CI.sh` and the release workflow both name it by hand, because
nothing in this project discovers tests.

Contracts: `docs/specs/ONEUP-0034-gui-modules.md` §5 for the INV-numbered rules
above, and `docs/specs/ONEUP-0112-self-update.md` §5 for its two;
`docs/specs/ONEUP-0054-python-engine.md` §4.7 for the engine-launch rule, which
carries no INV number because it is a build-step guarantee rather than one of that
spec's invariants.
"""
import ast
import subprocess
import sys
from pathlib import Path

import harness
from harness import check, docstring_ids

REPO = Path(__file__).resolve().parent.parent
PKG = REPO / "oneup"
GUI = PKG / "gui"
ENGINE = PKG / "engine"
PATHS_MODULE = GUI / "paths.py"


def _modules(root: Path):
    """Every Python module under `root`, with its parsed tree."""
    for path in sorted(root.rglob("*.py")):
        yield path, ast.parse(path.read_text(), filename=str(path))


def _rel(path: Path) -> str:
    return str(path.relative_to(REPO))


def _imported_names(tree: ast.AST):
    """(module, imported-name-or-None, node) for every import in the tree.

    A relative `from . import paths` reports as ".paths"; a plain
    `from .paths import RUN_STATE` as ".paths" with the name. The leading dots
    are kept so a relative import is distinguishable from an absolute one.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, None, node
        elif isinstance(node, ast.ImportFrom):
            mod = "." * (node.level or 0) + (node.module or "")
            for alias in node.names:
                yield mod, alias.name, node


def _gui_import_offenders(tree: ast.AST) -> list[tuple[int, str]]:
    """(line, module) for every import of anything in `oneup.gui`, in any spelling:
    `from oneup import gui` and `from .. import gui` name it as the imported name
    (ONEUP-0034 INV-3)."""
    found = []
    for mod, name, node in _imported_names(tree):
        full = mod if name is None else mod + ("" if mod.endswith(".") else ".") + name
        parts = full.lstrip(".").split(".")
        if parts[0] == "gui" or parts[:2] == ["oneup", "gui"]:
            found.append((node.lineno, full))
    return found


def _path_copies(tree: ast.AST) -> list[tuple[int, str]]:
    """(line, name) for every `paths.CONSTANT` read while the module is being
    imported: a module or class value, a default argument or a decorator. Each keeps
    its own copy, as `from .paths import CONSTANT` does (ONEUP-0034 INV-2)."""
    # ONEUP-0626: `paths` under any name the module imported it as.
    names = {"paths"} | {alias.asname for node in ast.walk(tree)
                         if isinstance(node, (ast.Import, ast.ImportFrom))
                         for alias in node.names
                         if alias.asname and alias.name.split(".")[-1] == "paths"}
    found = []
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            # The body runs later; the defaults and decorators run now.
            stack += [d for d in (*node.args.defaults, *node.args.kw_defaults) if d]
            stack += getattr(node, "decorator_list", [])
            continue
        if isinstance(node, ast.Attribute) and node.attr.isupper():
            owner = node.value
            if getattr(owner, "id", getattr(owner, "attr", "")) in names:
                found.append((node.lineno, node.attr))
        stack += ast.iter_child_nodes(node)
    return found


def _network_offenders(tree: ast.AST) -> list[int]:
    """Lines that reach the network: QNetworkAccessManager, urllib, http.client, or
    socket.create_connection (ONEUP-0112 INV-15)."""
    lines = []
    for mod, name, node in _imported_names(tree):
        bare = mod.lstrip(".")
        if (name == "QNetworkAccessManager" or bare == "urllib" or bare.startswith("urllib.")
                or bare == "http.client" or (bare == "http" and name == "client")
                or (bare == "socket" and name == "create_connection")):   # ONEUP-0626
            lines.append(node.lineno)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute)
                and node.attr in ("QNetworkAccessManager", "create_connection")):
            lines.append(node.lineno)
    return lines


def _top_level_imports(tree: ast.AST):
    """Import nodes outside every function body: the ones that run at import time."""
    stack = list(ast.iter_child_nodes(tree))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            yield node
        stack.extend(ast.iter_child_nodes(node))


def _imports_cryptography(node) -> bool:
    names = ([a.name for a in node.names] if isinstance(node, ast.Import)
             else [node.module or ""])
    return any(n == "cryptography" or n.startswith("cryptography.") for n in names)


def main() -> int:
    check("the oneup/ package exists", PKG.is_dir())
    check("oneup/gui/paths.py is where paths live", PATHS_MODULE.is_file())
    if not PKG.is_dir():
        print(f"\n  {harness.tally()}")
        return 1

    # --- INV-2: a path constant is read THROUGH its module, never bound by name.
    offenders = []
    for path, tree in _modules(PKG):
        if path == PATHS_MODULE:
            continue
        for mod, name, node in _imported_names(tree):
            if name is not None and mod.endswith("paths"):
                offenders.append(f"{_rel(path)}:{node.lineno} from {mod} import {name}")
        offenders += [f"{_rel(path)}:{line} copies paths.{name}"
                      for line, name in _path_copies(tree)]
    check("ONEUP-0034 INV-2: no module binds a name out of paths.py "
          f"({'; '.join(offenders) or 'none'})", not offenders)
    planted = ast.parse("A = paths.RUN_STATE\n"
                        "class C:\n    b = paths.HERE / 'x'\n"
                        "def f(d=paths.STATE_DIR):\n    return paths.HISTORY\n"
                        "from . import paths as p\nD = p.LOG_DIR\n")
    check("ONEUP-0034 INV-2: the rule flags an import-time copy and spares a read inside a "
          "function",
          sorted(_path_copies(planted)) == [(1, "RUN_STATE"), (3, "HERE"), (4, "STATE_DIR"),
                                            (7, "LOG_DIR")])

    # --- INV-3: no engine module imports from oneup.gui.
    offenders = [f"{_rel(path)}:{line} imports {mod}"
                 for path, tree in _modules(ENGINE)
                 for line, mod in _gui_import_offenders(tree)]
    check("ONEUP-0034 INV-3: no module under oneup/engine/ imports oneup.gui "
          f"({'; '.join(offenders) or 'none'})", ENGINE.is_dir() and not offenders)
    planted = ast.parse("from oneup import gui\nfrom .. import gui\n"
                        "from ..gui import paths\nimport oneup.gui.paths\n"
                        "from oneup import guide\n")
    check("ONEUP-0034 INV-3: the rule sees every spelling of an import from oneup.gui",
          sorted(line for line, _ in _gui_import_offenders(planted)) == [1, 2, 3, 4])

    # --- the shared harness, which every Python suite counts with.
    planted = ast.parse('"""m"""\ndef f():\n    """f"""\n    return "code"\n')
    strings = [n for n in ast.walk(planted) if isinstance(n, ast.Constant)]
    check("harness: docstring_ids names the docstrings and no other string",
          sorted(n.value for n in strings if id(n) in docstring_ids(planted)) == ["f", "m"])
    probe = subprocess.run(
        [sys.executable, "-c", "import harness; harness.check('a', False, 'seen'); "
         "harness.check_equal('b', 1, 2); harness.check('c', True); print(harness.tally())"],
        cwd=REPO / "tests", capture_output=True, text=True, check=False)
    check("harness: a failed check and a failed comparison are each counted",
          "Passed: 1   Failed: 2" in probe.stdout and "got: 'seen'" in probe.stdout,
          probe.stdout + probe.stderr)

    # --- INV-4: HERE is computed in exactly one place.
    offenders = []
    for path, tree in _modules(PKG):
        if path == PATHS_MODULE:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == "__file__":
                offenders.append(f"{_rel(path)}:{node.lineno}")
    check(f"ONEUP-0034 INV-4: __file__ is used only in oneup/gui/paths.py "
          f"({'; '.join(offenders) or 'none'})",
          not offenders)
    check("ONEUP-0034 INV-4: paths.py defines HERE",
          any(isinstance(n, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == "HERE" for t in n.targets)
              for n in ast.walk(ast.parse(PATHS_MODULE.read_text()))))

    # --- ONEUP-0054: every engine launch goes through paths.engine_argv. The tell is
    # either engine's NAME in a string outside paths.py, since a launch that builds its
    # own argv has to name what it launches. Docstrings are prose and are skipped.
    offenders = []
    for path, tree in _modules(GUI):
        if path == PATHS_MODULE:
            continue
        docstrings = docstring_ids(tree)
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and id(node) not in docstrings
                    and ("update_system.sh" in node.value or "oneup.engine" in node.value)):
                offenders.append(f"{_rel(path)}:{node.lineno}")
    check("engine launches go through paths.engine_argv: no engine named outside paths.py "
          f"({'; '.join(offenders) or 'none'})", not offenders)

    # --- INV-12: nothing under oneup/ imports the entry point.
    offenders = []
    for path, tree in _modules(PKG):
        for mod, _name, node in _imported_names(tree):
            if mod == "updater" or mod.startswith("updater."):
                offenders.append(f"{_rel(path)}:{node.lineno} imports {mod}")
    check(f"ONEUP-0034 INV-12: nothing under oneup/ imports updater "
          f"({'; '.join(offenders) or 'none'})",
          not offenders)

    # --- ONEUP-0112 INV-15: app_update.py alone makes network requests.
    app_update = GUI / "app_update.py"
    offenders = [f"{_rel(path)}:{line}" for path, tree in _modules(PKG) if path != app_update
                 for line in _network_offenders(tree)]
    check("ONEUP-0112 INV-15: no module but app_update.py reaches the network "
          f"({'; '.join(offenders) or 'none'})", not offenders)
    check("ONEUP-0112 INV-15: the rule sees one — a planted `import urllib.request` and "
          "`socket.create_connection` are flagged",
          _network_offenders(ast.parse("import urllib.request")) == [1]
          and _network_offenders(ast.parse("import socket\nsocket.create_connection(a)")) == [2]
          and _network_offenders(ast.parse("from socket import create_connection")) == [1])
    check("ONEUP-0112 INV-15: app_update.py does make them (the rule is not vacuous)",
          bool(_network_offenders(ast.parse(app_update.read_text()))))

    # --- ONEUP-0112 INV-17: cryptography only ever imported inside a function.
    offenders = [f"{_rel(path)}:{node.lineno}" for path, tree in _modules(PKG)
                 for node in _top_level_imports(tree) if _imports_cryptography(node)]
    check("ONEUP-0112 INV-17: nothing under oneup/ imports cryptography at import time "
          f"({'; '.join(offenders) or 'none'})", not offenders)
    planted = ast.parse("from cryptography.exceptions import X\n"
                        "def f():\n    import cryptography\n")
    check("ONEUP-0112 INV-17: the rule flags a module-level import and spares a function's",
          [n.lineno for n in _top_level_imports(planted) if _imports_cryptography(n)] == [1])

    print(f"\n  {harness.tally()}")
    return 1 if harness.FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
