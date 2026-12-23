"""What the Python suites share: the pass/fail counter, and reading a module as code.

Not a suite itself. A suite run as `python3 tests/<name>.py` finds it beside itself.
`tests/docs-check.py` keeps its own `check`, which records a file, a line and a rule.
"""
from __future__ import annotations

import ast

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: object = "") -> None:
    """Count one check and print it; `detail` is shown when it fails."""
    global PASS, FAIL
    if cond:
        print(f"  ok   - {name}")
        PASS += 1
    else:
        print(f"  FAIL - {name}" + (f"\n         got: {detail!r}" if detail != "" else ""))
        FAIL += 1


def check_equal(name: str, got: object, want: object) -> None:
    """Count one comparison; a failure shows both sides."""
    global PASS, FAIL
    if got == want:
        print(f"  ok   - {name}")
        PASS += 1
    else:
        print(f"  FAIL - {name}: got {got!r}, want {want!r}")
        FAIL += 1


def tally() -> str:
    """The counts, in the words `local-CI.sh` looks for."""
    return f"Passed: {PASS}   Failed: {FAIL}"


def docstring_ids(tree: ast.AST) -> set[int]:
    """The `id()` of every docstring node in `tree`. A docstring is prose, so a check
    that reads string literals skips these."""
    return {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef))
            and node.body and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)}
