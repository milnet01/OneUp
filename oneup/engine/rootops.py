"""Every command the engine runs as root, defined once.

`docs/specs/ONEUP-0249-system-service.md` §4.2. Each operation is a name, the
typed arguments it accepts, and a builder that returns the argv. Both routes to
root build from here: the sudo route prefixes `sudo`, and the system service
runs the argv itself. So the two cannot drift (INV-4).

The download differs by route. On the sudo route, `system-download` keeps the
guard or stop-wrapper argv `transaction._download_pass` builds, because there the
engine cannot signal a root child. Its row here is the service route's.

The validators here check SHAPE, and every one fails closed (`security.md`
§4.2). The checks that need state live in the service, which holds it: that an
alias names a repository in `/etc/zypp/repos.d`, that `repo-enable` undoes this
session's own disable, that every name `orphans-remove` gets is one zypper
just called unneeded (§4.2, §4.5), and that every unit `service-restart` gets is
one `zypper ps` names now (ONEUP-0459).

Standard library and engine siblings only, so the AppImage's copied-out engine
imports it on a machine without the service (INV-12).
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable, Mapping
from typing import NamedTuple

from . import privilege, repos, steps, transaction


class Invalid(ValueError):
    """An operation or argument the table refuses. Nothing is run."""


# §4.5's limits. Anything larger is refused rather than truncated.
MAX_NAMES = 5000
MAX_STRING_BYTES = 255

_ALGORITHMS = ("number", "timeline")

# How long the check's dry run may take, refresh included, before `timeout` ends it
# (ONEUP-0329 §4.1). Read where the argv is built: on the service route, the service.
# `privilege.BUSY_WAIT_SECONDS` is this plus a margin; change the two together.
# Whole seconds above zero, else the default: `timeout 0` is no limit at all, and a
# malformed value used to raise at import, in the service too (ONEUP-0419).
_DRY_RUN_RAW = os.environ.get("ONEUP_CHECK_DRY_RUN_SECONDS") or ""
CHECK_DRY_RUN_SECONDS = (int(_DRY_RUN_RAW) if _DRY_RUN_RAW.isascii() and _DRY_RUN_RAW.isdecimal()
                         and int(_DRY_RUN_RAW) > 0 else 180)


def _now() -> str:
    """The snapshot description's clock. The engine passes no text (§4.2)."""
    return time.strftime("%Y-%m-%d %H:%M")


def _txn(args: Mapping[str, object], cdn_dir: str, held: bool = False) -> list[str]:
    """`env LC_ALL=C` + the system transaction, against the CDN copy when asked.

    The locale is an ARGV PREFIX because sudo resets the environment, and the
    drop-in grants the literal words `env LC_ALL=C zypper *`.
    """
    if args["cdn"] and not cdn_dir:
        raise Invalid("cdn asked for with no CDN directory")
    return ["env", "LC_ALL=C", *transaction.system_txn_argv(cdn_dir if args["cdn"] else "",
                                                            held=held)]


def _gpg(args: Mapping[str, object]) -> list[str]:
    return ["--gpg-auto-import-keys"] if args["import_keys"] else []


def _timeout() -> str:
    """The same `timeout` path the drop-in grants (ONEUP-0092 §4.2), and the bare
    name only where none was found, as the refresh call site did before this table."""
    granted = privilege.REFRESH_SUDO_ARGV
    return granted[0] if granted else "timeout"


def _refresh(args: Mapping[str, object], _cdn_dir: str) -> list[str]:
    return [_timeout(), str(args["budget"]), "zypper", "--non-interactive", *_gpg(args),
            "refresh", str(args["alias"])]


def _check_dry_run(_args: Mapping[str, object], _cdn_dir: str) -> list[str]:
    """The update's own transaction, solved but not run, as XML (ONEUP-0329 §4.1).

    `--xmlout` is a global option, so it goes straight after `zypper`. No
    `--no-refresh`: the check refreshes first, as the update does. Bounded by
    `timeout` rather than by the service, which never stops a job its caller left.
    """
    zypper, *rest = transaction.system_txn_argv("", held=False)
    return [_timeout(), str(CHECK_DRY_RUN_SECONDS), "env", "LC_ALL=C", zypper, "--xmlout",
            *rest, "--dry-run"]


def _plan_dry_run(_args: Mapping[str, object], _cdn_dir: str) -> list[str]:
    """The run's own transaction, solved but not run, as XML (ONEUP-0335 (d)).

    The run, or a check just before it, has refreshed, so `--no-refresh`: no network,
    so it needs no `timeout`. The `env LC_ALL=C zypper` prefix is the drop-in's grant.
    """
    zypper, *rest = transaction.system_txn_argv("", held=False)
    return ["env", "LC_ALL=C", zypper, "--xmlout", "--no-refresh", *rest, "--dry-run"]


def _cache_size(_args: Mapping[str, object], _cdn_dir: str) -> list[str]:
    if privilege.CACHE_DU_ARGV is None:
        raise Invalid("du is not installed")
    return list(privilege.CACHE_DU_ARGV)


def _snapshot_list(args: Mapping[str, object], _cdn_dir: str) -> list[str]:
    if args["csv"]:
        return ["snapper", "--machine-readable", "csv", "list",
                "--columns", "number,date,description"]
    return ["snapper", "--no-headers", "list"]


# A service unit, written out with its suffix: `reboot.target` passes a bare name
# check, and root's `systemctl restart reboot.target` reboots (ONEUP-0401). The
# first character class keeps a leading `-` out (`security.md` §4.2).
_UNIT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9:@._-]*\.service")

# Restarting one of these ends the user's graphical session, so a reboot is the
# honest advice (`security.md` §4.6, ONEUP-0111). The window keeps its own copy
# (`gui/banners.py`); `tests/gui-smoke.py` feeds both the same names (ONEUP-0490), so
# change both together.
_SESSION_CRITICAL = re.compile(
    r"^(display-manager|sddm|gdm|gdm3|lightdm|xdm|kdm|lxdm|greetd|dbus|dbus-broker"
    r"|systemd-logind|polkit|polkitd|user@[0-9]+)$")


# The system service's own unit, as `zypper ps` names it. Its restart waits for the
# running job, and that job would be the restart (ONEUP-0599).
OWN_UNIT = "oneup-service"


def display_manager_unit() -> str:
    """The unit `display-manager.service` points at, without its suffix."""
    try:
        target = os.path.realpath("/etc/systemd/system/display-manager.service")
    except OSError:
        return ""
    base = target.rsplit("/", 1)[-1]
    return base[:-len(".service")] if base.endswith(".service") else base


def session_critical(unit: str) -> bool:
    """Would restarting `unit`, with or without its `.service`, end the session?"""
    base = unit[:-len(".service")] if unit.endswith(".service") else unit
    dm_unit = display_manager_unit()
    return bool(_SESSION_CRITICAL.match(base)) or bool(dm_unit and base == dm_unit)


def _fixed(*argv: str) -> Callable[[Mapping[str, object], str], list[str]]:
    return lambda _args, _cdn_dir: list(argv)


class Op(NamedTuple):
    args: dict[str, str]     # name -> D-Bus signature: b, s, u or as
    build: Callable[[Mapping[str, object], str], list[str]]


_HELD = transaction.HELD_OP
OPS: dict[str, Op] = {
    "size-dry-run": Op({"cdn": "b"}, lambda a, d: [*_txn(a, d), "--dry-run"]),
    "check-dry-run": Op({}, _check_dry_run),
    "plan-dry-run": Op({}, _plan_dry_run),
    "system-download": Op({"cdn": "b"}, lambda a, d: [*_txn(a, d), "--download-only"]),
    "system-commit": Op({"cdn": "b"}, _txn),
    # The same three, leaving stuck packages as they are (ONEUP-0592).
    "size-dry-run" + _HELD: Op({"cdn": "b"}, lambda a, d: [*_txn(a, d, True), "--dry-run"]),
    "system-download" + _HELD: Op(
        {"cdn": "b"}, lambda a, d: [*_txn(a, d, True), "--download-only"]),
    "system-commit" + _HELD: Op({"cdn": "b"}, lambda a, d: _txn(a, d, True)),
    "repo-refresh": Op({"alias": "s", "import_keys": "b", "budget": "u"}, _refresh),
    "repo-refresh-all": Op(
        {"import_keys": "b"},
        lambda a, _d: ["zypper", "--non-interactive", *_gpg(a), "refresh"]),
    "repo-disable": Op(
        {"alias": "s"},
        lambda a, _d: ["zypper", "--non-interactive", "modifyrepo", "--disable", a["alias"]]),
    "repo-enable": Op(
        {"alias": "s"},
        lambda a, _d: ["zypper", "--non-interactive", "modifyrepo", "--enable", a["alias"]]),
    "release-lock": Op({}, _fixed("systemctl", "stop", "packagekit")),
    "snapshot-create": Op(
        {},
        lambda _a, _d: ["snapper", "create", "--description", "OneUp pre-update " + _now(),
                        "--cleanup-algorithm", "number", "--print-number"]),
    "snapshot-list": Op({"csv": "b"}, _snapshot_list),
    "snapshot-thin": Op({"algorithm": "s"},
                        lambda a, _d: ["snapper", "cleanup", a["algorithm"]]),
    "restart-list": Op({}, _fixed("zypper", "ps", "-sss")),
    # The service route's only (ONEUP-0459): the sudo route's restart is the window's
    # pkexec, so the drop-in grants no `systemctl restart`.
    "service-restart": Op({"units": "as"},
                          lambda a, _d: ["systemctl", "restart", "--", *a["units"]]),
    "flatpak-system-update": Op({}, _fixed("flatpak", "update", "--system", "-y")),
    "flatpak-system-unused": Op({}, _fixed("flatpak", "uninstall", "--system", "--unused",
                                           "-y")),
    "orphans-unneeded": Op({}, _fixed("zypper", "--non-interactive", "--no-refresh",
                                      "packages", "--unneeded")),
    "orphans-orphaned": Op({}, _fixed("zypper", "--non-interactive", "--no-refresh",
                                      "packages", "--orphaned")),
    "orphans-remove": Op(
        {"names": "as"},
        lambda a, _d: ["zypper", "--non-interactive", "remove", "--clean-deps", *a["names"]]),
    "cache-clean": Op({}, _fixed("zypper", "--non-interactive", "clean")),
    "cache-size": Op({}, _cache_size),
}

# The run's ops that run zypper, where exit 7 means another program held the package
# lock and nothing ran (ZYPPER_EXIT_ZYPP_LOCKED, man zypper). `privilege.root` waits
# that out and runs the op again (ONEUP-0458). Not `check-dry-run`: a check never
# waits for the lock (ONEUP-0329 §6). `service-restart` runs no zypper, but the service
# asks `zypper ps` first and answers as a held lock does. The suite checks this set.
LOCK_RETRY_OPS = frozenset({
    "size-dry-run", "plan-dry-run", "system-download", "system-commit",
    "size-dry-run" + _HELD, "system-download" + _HELD, "system-commit" + _HELD,
    "repo-refresh", "repo-refresh-all", "repo-disable", "repo-enable", "restart-list",
    "service-restart",
    "orphans-unneeded", "orphans-orphaned", "orphans-remove", "cache-clean",
})


# The download pass, the one job a Stop may signal (`security.md` §12.6).
DOWNLOAD_OPS = frozenset({"system-download", "system-download" + _HELD})


def _short(text: str) -> bool:
    return len(text.encode("utf-8", "surrogateescape")) <= MAX_STRING_BYTES


def _check_type(name: str, sig: str, value: object) -> None:
    """The D-Bus signature, checked exactly: a bool is not a `u`, and vice versa."""
    if sig == "b":
        ok = type(value) is bool
    elif sig == "s":
        ok = type(value) is str and _short(value)
    elif sig == "u":
        ok = type(value) is int and 0 <= value <= 0xFFFFFFFF
    else:   # "as"
        ok = (type(value) is list and len(value) <= MAX_NAMES
              and all(type(v) is str and _short(v) for v in value))
    if not ok:
        raise Invalid(f"argument {name} is not a valid {sig}")


def _check_value(name: str, value: object) -> None:
    """Each argument's own validator (§4.2). Shape only; see the module docstring."""
    if name == "alias" and not repos.valid_alias(value):
        raise Invalid("unsafe repository alias")
    if name == "budget" and value <= 0:
        raise Invalid("budget must be a positive number of seconds")
    if name == "algorithm" and value not in _ALGORITHMS:
        raise Invalid("unknown snapper cleanup algorithm")
    if name == "names" and (not value or not all(steps.valid_package(n) for n in value)):
        raise Invalid("names must be a non-empty list of package names")
    if name == "units" and (not value or not all(_UNIT_RE.fullmatch(u) for u in value)):
        raise Invalid("units must be a non-empty list of .service unit names")
    if name == "units" and any(session_critical(u) for u in value):
        raise Invalid("a unit's restart would end the desktop session")
    if name == "units" and f"{OWN_UNIT}.service" in value:
        raise Invalid("OneUp's own service cannot restart itself")


def build(op: str, args: Mapping[str, object] | None = None, *, cdn_dir: str = "") -> list[str]:
    """The argv for `op`, before any `sudo`, or `Invalid` and nothing to run.

    `cdn_dir` is where the caller's own CDN copy of the repository files lives.
    It is never a client's argument: the service passes the directory it built
    for the session, and the sudo route the one the engine built (§4.2, `cdn`).
    """
    spec = OPS.get(op)
    if spec is None:
        raise Invalid(f"unknown operation {op!r}")
    args = dict(args or {})
    if set(args) != set(spec.args):
        raise Invalid(f"{op} takes {sorted(spec.args)}, got {sorted(args)}")
    for name, sig in spec.args.items():
        _check_type(name, sig, args[name])
        _check_value(name, args[name])
    return spec.build(args, cdn_dir)
