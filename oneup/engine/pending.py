"""What the system update will change, asked before it runs.

One listing, three askers: `--check` (`system_changes`), the run's own list
(`planned_changes`), and the rootless answer both fall back to (`system_updates`).
Nothing here changes the system; the update itself is `transaction.py`.
"""

from __future__ import annotations

import os
import re
from typing import NamedTuple

from . import markers, parsers, pkgsizes, privilege, proc, repos, route, runstate, steps

# zypper names a repository it had to set aside (exit 106) in this warning.
SKIPPED_REPO = re.compile(r"Skipping repository '([^']*)'")


class Pending(NamedTuple):
    """One pending system update, as the package model carries it (ONEUP-0259 §4.1)."""

    name: str
    old: str
    edition: str
    size: int        # download bytes; 0 = unknown
    repo: str        # the repository's display name, or its alias; "" for a removal
    change: str = "upgrade"   # upgrade | downgrade | new | remove (ONEUP-0329 §4.3)


class SystemListing(NamedTuple):
    rc: int                  # list-updates' exit status
    readable: bool           # its stdout was well-formed XML
    count: int               # every package update zypper listed
    rows: list[Pending]      # those whose name passes `valid_package`, in zypper's order
    skipped: list[str]       # repositories zypper said it set aside
    exact: bool = False      # the update's own dry run answered (ONEUP-0329 §4.2)
    why: str = ""            # when it did not, why, for the terminal line


def system_updates(sizes: bool) -> SystemListing:
    """The pending system updates, read without root. `--check` and the run share it.

    stdout is the XML and is parsed alone, so a warning on stderr cannot make it
    ill-formed; the skipped-repository warning is searched for in stderr and in
    the parsed `<message>` text, because which of the two carries it in XML mode
    has not been measured (ONEUP-0259 §4.3).
    """
    rc, out, err = proc.run_apart(
        ["zypper", "--xmlout", "--no-refresh", "--non-interactive", "list-updates"],
        env={"LC_ALL": "C"},     # keeps zypper's English, which SKIPPED_REPO matches
    )
    listed = parsers.update_list(out)
    texts = [err, *(listed[1] if listed else [])]
    skipped = sorted(set(SKIPPED_REPO.findall("\n".join(texts))))
    if listed is None:
        return SystemListing(rc, False, 0, [], skipped)
    updates = listed[0]
    found = (pkgsizes.download_sizes(
        [(u.alias, u.name, u.edition, u.arch) for u in updates],
        pkgsizes.SIZE_LOOKUP_SECONDS) if sizes else {})
    names = parsers.repo_names(proc.run(["zypper", "--xmlout", "repos"])[1]) if updates else {}
    rows = [Pending(u.name, u.old, u.edition,
                    found.get((u.alias, u.name, u.edition, u.arch), 0),
                    names.get(u.alias) or u.alias)
            for u in updates if steps.valid_package(u.name)]
    return SystemListing(rc, True, len(updates), rows, skipped)


def system_changes(sizes: bool) -> SystemListing:
    """What the update will really change, for `--check` (ONEUP-0329 §4.2).

    On the service route the service runs the update's own transaction as a dry
    run, so the count holds new and removed packages too. Anywhere that cannot
    happen, the rootless `system_updates` answers, `exact` false and `why` saying
    why. Never through `privilege`: its `auto` route falls back to sudo, and a
    check must never ask for a password.
    """
    if runstate.run_state_holder() is not None:
        # A run's root operations must not meet a refresh as root between them.
        return system_updates(sizes)._replace(why="an update is running")
    if route.engine_route(os.environ) != route.SERVICE:
        return system_updates(sizes)._replace(why="needs the system service")
    from . import service_client
    try:
        try:
            # Never a password box, whatever ONEUP_NONINTERACTIVE says (§4.2 step 2).
            service_client.open_session(interactive=False, import_keys=False)
            # The dry run's own refresh passes over a repository whose autorefresh is
            # off, as OBS's .repo files leave it; the update refreshes each by name, so
            # the check does too (ONEUP-0466). A failed refresh leaves that repository's
            # cached list, which the dry run then reads as it would have.
            fetched = True
            for alias in repos.enabled_repo_aliases(manual_refresh=True):
                refresh = service_client.run(
                    "repo-refresh", {"alias": alias, "import_keys": False,
                                     "budget": repos.REFRESH_BUDGET}, merge_stderr=True)
                fetched = refresh.wait() == 0 and fetched
            job = service_client.run("check-dry-run", {}, merge_stderr=False)
            out = job.read()
            rc = job.wait()
        finally:
            service_client.close()
    except service_client.Unreachable:
        return system_updates(sizes)._replace(why="the system service did not answer")
    except service_client.Refused as exc:
        return system_updates(sizes)._replace(
            why=f"the system service refused the check ({exc.code} {exc.reason})".strip())
    listing = _dry_run_listing(rc, out, sizes)
    if isinstance(listing, str):
        return system_updates(sizes)._replace(why=listing)
    if fetched and listing.rc == 0 and not listing.skipped:
        repos.note_checked()       # every list was read, so a run may start from them
    return listing


def planned_changes() -> SystemListing:
    """The run's own list, sizes included: its transaction's dry run, as root.

    Asked after the refresh, so the header counts what the run will change from the
    first line, removals and new packages too (ONEUP-0335 (d)). Where the dry run
    cannot answer, the rootless list, as before; the transaction's own lines then
    add what it lacks.
    """
    rc, out = privilege.root("plan-dry-run", {}, merge_stderr=False)
    listing = _dry_run_listing(rc, out, sizes=True)
    if isinstance(listing, str):
        markers.out(f"  Package list: zypper's update list, which may grow during the run "
                    f"({listing})")
        return system_updates(sizes=True)
    return listing


def _dry_run_listing(rc: int, out: str, sizes: bool) -> SystemListing | str:
    """A dry run's exit and XML as the listing, or why they could not be read."""
    if not steps.zypper_ok(rc):
        return f"the dry run exited {rc}"
    listed = parsers.change_list(out)
    if listed is None:
        return "the dry run's summary could not be read"
    changes, messages = listed
    names = parsers.repo_names(proc.run(["zypper", "--xmlout", "repos"])[1]) if changes else {}
    where = {c: ("", "") if c.change == "remove" else _repo_of(c.repo, names)
             for c in changes}
    found = (pkgsizes.download_sizes(
        [(where[c][0], c.name, c.edition, c.arch) for c in changes if where[c][0]],
        pkgsizes.SIZE_LOOKUP_SECONDS) if sizes else {})
    rows = [Pending(c.name, c.old, c.edition,
                    found.get((where[c][0], c.name, c.edition, c.arch), 0),
                    where[c][1], c.change)
            for c in changes if steps.valid_package(c.name)]
    skipped = sorted(set(SKIPPED_REPO.findall("\n".join(messages))))
    # Only 106 passes through: `actions._check_system` reads any non-zero `rc` as
    # "couldn't read the sources", and the other dry-run exits that reach here
    # (`zypper_ok`) are informational.
    return SystemListing(106 if rc == 106 else 0, True, len(changes), rows, skipped,
                         exact=True)


def _repo_of(value: str, names: dict[str, str]) -> tuple[str, str]:
    """(alias, shown name) for a dry run's `repository` value (ONEUP-0329 §4.4).

    Measured on zypper 1.14.101 it is the alias; a display name naming exactly one
    repository resolves too. Otherwise no alias, so no size, and the value as shown.
    """
    if value in names:
        return value, names[value] or value
    aliases = [alias for alias, name in names.items() if name == value]
    return (aliases[0], value) if len(aliases) == 1 else ("", value)
