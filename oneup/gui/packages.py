"""The package model: every package an update touches, with its versions, size and state.

`docs/specs/ONEUP-0259-package-model.md` §4.6. One instance per window, filled from
the engine's `@@CHECK_ITEM@@` and `@@PKG@@` lines; every view of the packages reads
it and none writes it. Plain Python, with no Qt, so a test can drive it without a
window.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

# The order a package moves through. A state never moves backwards: the commit
# pass reprints `Preloading: … [already in cache]` for packages already installed.
# A state is also a key of `package_views.GROUP`, `steps.STATE_WORDS` and
# `symbols.STATE_SHAPES`: a new state goes into all four.
_ORDER = {"queued": 0, "downloading": 1, "downloaded": 2, "installed": 3, "removed": 3}
STATES = tuple(_ORDER)
# What a check's dry run says the update will do to a package (ONEUP-0329 §4.5).
CHANGES = ("upgrade", "downgrade", "new", "remove")


def whole_number(text: str) -> int | None:
    """The number `text` writes in decimal digits, or None. isdecimal, not isdigit: "²"
    passes isdigit and int() refuses it (ONEUP-0397). int() also refuses more digits than
    Python's limit, which no honest size or timestamp reaches (ONEUP-0514)."""
    if not text.isdecimal():
        return None
    try:
        return int(text)
    except ValueError:
        return None


@dataclass
class Package:
    key: str
    name: str
    edition: str
    old: str = ""
    size: int = 0
    repo: str = ""
    state: str = "queued"
    change: str = "upgrade"


class PackageModel:
    """Packages keyed by (step key, name, edition), kept in the engine's order.

    Given `defer`, a function that runs its argument later (the window's is a
    zero-delay timer), the model tells its subscribers once per step key changed
    since the last pass, not once per line: every subscriber redraws or recounts
    every package, so a notice per line made a large run's cost grow with the square
    of its size (ONEUP-0412). Without `defer` it notifies at once."""

    def __init__(self, defer: Callable[[Callable[[], None]], None] | None = None) -> None:
        self._packages: dict[tuple[str, str, str], Package] = {}
        self._finished: set[str] = set()
        self._callbacks: list[Callable[[str | None], None]] = []
        self._defer = defer
        self._pending: dict[str, None] = {}     # changed step keys, in order of change
        self._armed = False

    def reset(self) -> None:
        """Empty the model and say so at once: a reset is one notice, never deferred,
        and replaces any still pending, which described packages now gone."""
        self._packages.clear()
        self._finished.clear()
        self._pending.clear()
        self._send(None)

    def add_check_item(self, parts: list[str]) -> None:
        """`key|name|from|to[|bytes|repo[|change]]`. Only key and name are required;
        an absent change is an upgrade, and one not in `CHANGES` drops the row. An
        empty size or change is absent, as on `apply`."""
        if len(parts) < 2 or not parts[0] or not parts[1]:
            return
        size = whole_number(parts[4]) if len(parts) > 4 and parts[4] else 0
        change = parts[6] if len(parts) > 6 and parts[6] else "upgrade"
        if size is None or change not in CHANGES:
            return
        key, name = parts[0], parts[1]
        edition = parts[3] if len(parts) > 3 else ""
        self._packages[(key, name, edition)] = Package(
            key, name, edition, old=parts[2] if len(parts) > 2 else "", size=size,
            repo=parts[5] if len(parts) > 5 else "", change=change)
        self._notify(key)

    def apply(self, parts: list[str]) -> None:
        """`key|state|name|edition[|bytes[|from|repo[|change]]]`. A package not yet seen
        is added, whatever its state: `dup` can change more than the list named. A
        change not in `CHANGES` drops the line, as on `CHECK_ITEM`. A size of 0, like an
        absent one, means "not known", so the size already held stays."""
        if len(parts) < 4 or not parts[0] or not parts[2] or parts[1] not in _ORDER:
            return
        size = whole_number(parts[4]) if len(parts) > 4 and parts[4] else 0
        change = parts[7] if len(parts) > 7 else ""
        if size is None or (change and change not in CHANGES):
            return
        key, state, name, edition = parts[0], parts[1], parts[2], parts[3]
        package = self._packages.get((key, name, edition))
        if package is None:
            package = self._packages[(key, name, edition)] = Package(key, name, edition)
        if size:
            package.size = size
        if len(parts) > 5 and parts[5]:
            package.old = parts[5]
        if len(parts) > 6 and parts[6]:
            package.repo = parts[6]
        if change:
            package.change = change
        if _ORDER[state] >= _ORDER[package.state]:
            package.state = state
        self._notify(key)

    def end_step(self, key: str) -> None:
        self._finished.add(key)
        self._notify(key)

    def packages(self, key: str | None = None) -> list[Package]:
        return [p for p in self._packages.values() if key is None or p.key == key]

    def finished(self, key: str) -> bool:
        return key in self._finished

    def shown_state(self, package: Package) -> str:
        """The state a view shows: after its step ended, a package that was not
        installed or removed reads `unchanged` — never inferred from the step's
        status (INV-7)."""
        if self.finished(package.key) and package.state not in ("installed", "removed"):
            return "unchanged"
        return package.state

    def subscribe(self, callback: Callable[[str | None], None]) -> None:
        """Called with the step key that changed; `reset()` calls it once with None."""
        self._callbacks.append(callback)

    def unsubscribe(self, callback: Callable[[str | None], None]) -> None:
        """The inverse of `subscribe`. A view about to be deleted calls it, or the
        next change calls into a deleted widget (ONEUP-0239 §4.1)."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def flush(self) -> None:
        """Send every pending notice now. The deferred pass calls it; so does a test
        that reads a view straight after a marker."""
        self._armed = False
        pending, self._pending = list(self._pending), {}
        for key in pending:
            self._send(key)

    def _notify(self, key: str) -> None:
        if self._defer is None:
            self._send(key)
            return
        self._pending[key] = None
        if not self._armed:
            self._armed = True
            self._defer(self.flush)

    def _send(self, key: str | None) -> None:
        for callback in self._callbacks:
            callback(key)
