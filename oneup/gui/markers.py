"""Reading what the engine said, and saying it in English.

`docs/reference/marker-protocol.md` is the contract; this module holds the
splitting of a marker line into its name and fields, and the functions that turn
a payload into the words the window shows: the hint, check, reboot-reason and
notification sentences, the step badge, and the duration and size figures.
"""
from __future__ import annotations

import codecs
import re
from collections.abc import Callable

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication

from . import i18n


def utf8_decoder():
    """A decoder for one process's output stream. Incremental, because a read can end
    part-way through a multi-byte character, and decoding each chunk on its own turns
    both halves into replacement characters (ONEUP-0343)."""
    return codecs.getincrementaldecoder("utf-8")(errors="replace")


def split_lines(buf: str, chunk: str) -> tuple[list[str], str]:
    """Append `chunk` to the partial line `buf`; return the complete lines and the new
    partial line. Carriage returns become line breaks, so a tool's \\r progress output
    cannot prepend text to a marker and hide it. A trailing \\r is held back: it may be
    the first half of a CRLF split across two reads, which would otherwise add a
    spurious blank line."""
    text = (buf + chunk).replace("\r\n", "\n")
    held = "\r" if text.endswith("\r") else ""
    if held:
        text = text[:-1]
    *lines, rest = text.replace("\r", "\n").split("\n")
    return lines, rest + held


def fallback_long(*codes: str) -> str:
    """What a site with room for a sentence shows when it cannot word what the engine
    sent (ONEUP-0108 §4.3): a code it has no entry for, a known code whose arguments
    do not fit, an unknown step key. Readable, never the bare token, never empty; it
    names what it could not word, for a bug report, and points at the log."""
    return QCoreApplication.translate(
        "markers", "This version of OneUp has no wording for what the update reported "
        "({codes}). The log has the details.").format(codes=i18n.join_names(codes))


# Two failures each have a Tumbleweed code and a Leap one. Only the command filled in
# differs (`HINT_COMMANDS`), so each pair shares its sentence.
_FINISH_IN_TERMINAL = QT_TRANSLATE_NOOP(
    "markers",
    "The update stopped part-way, so your system is only partly "
    "updated. Do not restart yet. Run the update again; if it fails "
    "again, finish it in a terminal with: {command}")
_NO_PASSWORD_BOX = QT_TRANSLATE_NOOP(
    "markers",
    "The password box could not start, so OneUp cannot get "
    "administrator rights. This can happen after an update stopped "
    "part-way; finish the update in a terminal with: {command}")

# @@HINT@@'s codes (ONEUP-0072 §4.2): one per sentence, allocated with the engine
# branch that sends it, and its sentence carried across from the engine unchanged
# (§3.2). Each entry is the argument names, in the order they arrive, and the
# sentence. A shipped code is never reused for another meaning; a retired one is
# commented out here, not deleted — this table is the register. A hint that tells
# the user to run a command names it as {command}, filled from HINT_COMMANDS.
HINTS: dict[str, tuple[tuple[str, ...], str]] = {
    "flatpak-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "One or more Flatpak apps could not be updated. "
        "The log has the reason; run the update again.")),
    "firmware-check-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "OneUp could not ask the firmware service about updates. "
        "The log has the reason; run the update again later.")),
    "firmware-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "A firmware update failed. The log has the reason.")),
    "orphans-list-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "OneUp could not list the leftover packages, so it removed none. The log has the reason.")),
    "orphans-unreadable": ((), QT_TRANSLATE_NOOP(
        "markers",
        "OneUp could not read the list of leftover packages, so it removed none. "
        "The log has the reason.")),
    "orphans-versions-unknown": ((), QT_TRANSLATE_NOOP(
        "markers",
        "OneUp could not check which leftover packages have more than one version "
        "installed, so it removed none. The log has the reason.")),
    "orphans-remove-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "The leftover packages could not be removed. The log has the reason.")),
    "cache-clean-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "The package cache could not be cleaned. The log has the reason.")),
    "system-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "The system update failed. The log has the reason; run the update again.")),
    "flatpak-cleanup-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "OneUp could not remove the Flatpak runtimes no app needs any more. "
        "Your apps are not affected. The log has the reason; the next update "
        "tries again.")),
    "package-script-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "The update was installed, but a script inside one of its packages "
        "failed, so that package may not work properly. The log has the "
        "details; if something misbehaves, reinstall that package.")),
    "downloads-kept": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Kept the already-downloaded packages, so retrying the update "
        "doesn't fetch them all over again.")),
    "refresh-failed-cached": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Couldn't refresh one or more repositories — upgraded from "
        "cached metadata. A future run should refresh cleanly.")),
    "source-skipped": ((), QT_TRANSLATE_NOOP(
        "markers",
        "One or more software sources could not be read, so any updates they "
        "hold are missing. The log names them. Run the update again later.")),
    "progress-unrecognised": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Packages were installed, but OneUp couldn't follow the "
        "progress — zypper has probably renamed the lines it reports "
        "progress on. The update itself was fine; please report this so "
        "the progress display can be updated.")),
    "packages-held": (('packages',), QT_TRANSLATE_NOOP(
        "markers",
        "Not updated this time: {packages}. Their newest versions do not fit the "
        "rest of the system yet, so OneUp left them as they are and will try "
        "again next time.")),
    "packages-held-unnamed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Some packages were not updated this time. Their newest versions do not "
        "fit the rest of the system yet, so OneUp left them as they are and will "
        "try again next time.")),
    "repos-set-aside": (('aliases',), QT_TRANSLATE_NOOP(
        "markers",
        "Updated everything except: {aliases} — set aside this run "
        "(temporary problem); OneUp will retry next time.")),
    "download-recovered": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Recovered from a failed download — some packages were fetched "
        "from openSUSE's content delivery network instead of the mirror "
        "that failed.")),
    "repos-failing-systemic": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Several repositories are failing at once — likely a network or "
        "system problem, not a single bad source. Check your connection "
        "and retry.")),
    "download-failed-package": (('package',), QT_TRANSLATE_NOOP(
        "markers",
        "Could not download {package} — openSUSE's servers are still "
        "catching up with this update. Nothing was installed and "
        "everything already downloaded has been kept; try again later.")),
    "download-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "A package could not be downloaded — openSUSE's servers are "
        "still catching up with this update. Nothing was installed and "
        "everything already downloaded has been kept; try again later.")),
    "disk-full": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Ran out of disk space — free some room (clear the package "
        "cache, delete old snapshots) and retry.")),
    "repo-key-still-rejected": ((), QT_TRANSLATE_NOOP(
        "markers",
        "A source's signing key is still rejected even after "
        "importing keys — check the log for the source that failed, "
        "or run: {command}, then retry.")),
    "repo-key-expired": ((), QT_TRANSLATE_NOOP(
        "markers",
        "A source's signing key is out of date. Use \"Import signing "
        "key & retry\" to fix it, or run: {command}, then retry.")),
    "network-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "A download failed — check your internet connection, then "
        "retry.")),
    "firmware-list-stale": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Couldn't download the latest firmware list, so the firmware "
        "check used the last one downloaded. Check your internet "
        "connection, then retry.")),
    "system-incomplete": ((), _FINISH_IN_TERMINAL),
    "system-incomplete-leap": ((), _FINISH_IN_TERMINAL),
    "askpass-unavailable": ((), _NO_PASSWORD_BOX),
    "askpass-unavailable-leap": ((), _NO_PASSWORD_BOX),
    "sources-failing": (('sources',), QT_TRANSLATE_NOOP(
        "markers",
        "These software sources could not be read: {sources}. You can skip "
        "them and update the rest.")),
    "install-failed": (('package',), QT_TRANSLATE_NOOP(
        "markers",
        "The package {package} could not be installed, so nothing was "
        "changed. The log has the reason; run the update again, and if "
        "it fails the same way, check the log before trying anything "
        "else.")),
    "package-conflict": ((), QT_TRANSLATE_NOOP(
        "markers",
        "A package conflict — often a third-party source. Check the log; "
        "you may need to turn off a conflicting source.")),
    "go-ahead-unverified": ((), QT_TRANSLATE_NOOP(
        "markers",
        "OneUp could not verify the request to start the update, so "
        "nothing was changed. Press Update again.")),
    "package-manager-busy": (('pid', 'name'), QT_TRANSLATE_NOOP(
        "markers",
        "Something else is installing or removing software right now — "
        "{name} (process {pid}). That is often OneUp's own earlier run "
        "still finishing in the background; it clears on its own. "
        "Nothing was changed, so just run the update again in a minute.")),
    "package-manager-busy-unnamed": (('pid',), QT_TRANSLATE_NOOP(
        "markers",
        "Something else is installing or removing software right now — "
        "another program (process {pid}). That is often OneUp's own "
        "earlier run still finishing in the background; it clears on "
        "its own. Nothing was changed, so just run the update again in "
        "a minute.")),
    "oneup-already-running": (('pid',), QT_TRANSLATE_NOOP(
        "markers",
        "Another OneUp update is already running (process {pid}). "
        "Nothing was changed. Open OneUp to follow it, or run the "
        "update again once it has finished.")),
    "passwordless-unsupported": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Passwordless authorization can't be set up on this machine: "
        "zypper, timeout or du was not found, or the refresh budget is "
        "not a whole number of seconds.")),
    "size-busy": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Couldn't work out the download size: another program is using "
        "the package manager (PackageKit, or a zypper you have open "
        "elsewhere) — close it and try again.")),
    "size-cancelled": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Couldn't work out the download size: OneUp wasn't allowed to "
        "run the check as administrator — the password prompt may have "
        "been cancelled.")),
    "size-no-sources": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Couldn't work out the download size: no software sources are "
        "enabled, so there is nothing to weigh up.")),
    "size-failed": (('code',), QT_TRANSLATE_NOOP(
        "markers",
        "Couldn't work out the download size: the package manager "
        "reported an error (code {code}) — see the lines below.")),
    "auth-rule-invalid": ((), QT_TRANSLATE_NOOP(
        "markers",
        "The generated authorization rule failed validation — nothing "
        "was changed.")),
    "guard-write-failed": (('path',), QT_TRANSLATE_NOOP(
        "markers",
        "Could not write the download helper ({path}).")),
    "auth-write-failed": (('path',), QT_TRANSLATE_NOOP(
        "markers",
        "Could not write the authorization rule ({path}).")),
    "guard-remove-failed": (('path',), QT_TRANSLATE_NOOP(
        "markers",
        "Could not remove the download helper ({path}).")),
    "auth-remove-failed": (('path',), QT_TRANSLATE_NOOP(
        "markers",
        "Could not remove the authorization rule ({path}).")),
    "snapper-missing": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Snapper isn't installed, so there are no snapshots to thin.")),
    "snapshots-unreadable": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Couldn't read the list of restore points, so OneUp can't tell "
        "whether any were removed.")),
    "snapper-cleanup-failed": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Snapper's cleanup failed, so no restore points were removed.")),
    "snapper-cleanup-partial": ((), QT_TRANSLATE_NOOP(
        "markers",
        "One of snapper's two cleanups failed, so some old restore points may remain.")),
    "stopped": ((), QT_TRANSLATE_NOOP(
        "markers",
        "Stopped at your request. Anything already installed stays "
        "installed — a stop never interrupts an install half-way, "
        "because that can leave programs broken. Run the update again "
        "whenever you like.")),
    "repo-skip-failed": (('alias',), QT_TRANSLATE_NOOP(
        "markers",
        "OneUp could not set aside the '{alias}' source, so it installed nothing. "
        "The log has the reason; run the update again.")),
    "repo-slow": (('alias',), QT_TRANSLATE_NOOP(
        "markers",
        "The '{alias}' source is serving updates too slowly to wait "
        "for, so OneUp moved on. Use \"Skip {alias} & update the rest\" "
        "to leave it out of the next run, or try again later.")),
}


# The command a hint tells the user to run, by code (ONEUP-0235). It is data, not
# prose: the sentence carries it as {command}, so a translation moves the slot and
# never retypes it, and the warning banner's Copy command button copies it from
# here rather than finding it by an English cue in the sentence. Never translated —
# it is what the user types.
HINT_COMMANDS: dict[str, str] = {
    "repo-key-still-rejected": "sudo zypper --gpg-auto-import-keys refresh",
    "repo-key-expired": "sudo zypper --gpg-auto-import-keys refresh",
    "system-incomplete": "sudo zypper dup",
    "system-incomplete-leap": "sudo zypper update",
    "askpass-unavailable": "sudo zypper dup",
    "askpass-unavailable-leap": "sudo zypper update",
}


def _hint_entry(fields: list[str]):
    """The code and its table entry, or None where the sentence cannot be worded."""
    code, args = (fields[0] if fields else ""), fields[1:]
    entry = HINTS.get(code)
    if entry is None or len(args) != len(entry[0]):
        return None
    return code, entry, args


def render_hint(fields: list[str]) -> str:
    """The sentence for a @@HINT@@'s fields — the code, then its arguments. A code
    the table does not know, or whose arguments do not fit, gets the long fallback
    (ONEUP-0108 §4.3) rather than a bare token or an exception in the read slot."""
    found = _hint_entry(fields)
    if found is None:
        code = fields[0] if fields else ""
        return fallback_long(code or QCoreApplication.translate("markers", "an empty hint"))
    code, entry, args = found
    values = dict(zip(entry[0], args, strict=True))
    if code in HINT_COMMANDS:
        values["command"] = HINT_COMMANDS[code]
    # Marked at definition, translated here: the language can change without the
    # table being rebuilt (ONEUP-0032 §4.3).
    return QCoreApplication.translate("markers", entry[1]).format(**values)


def hint_sentence(line: str) -> str:
    """The sentence for a whole `@@HINT@@` line, or '' for any other line. For the
    side processes, whose output is read here and not through `run.handle_marker`."""
    return render_hint(line.split("|")[1:]) if line.startswith("@@HINT@@|") else ""


def hint_command(fields: list[str]) -> str:
    """The command the hint for these fields tells the user to run, or '' — also ''
    where the sentence fell back, since that sentence names no command."""
    found = _hint_entry(fields)
    return HINT_COMMANDS.get(found[0], "") if found else ""


def fallback_remedy(code: str) -> str:
    """What the banner says beside the run's hint when the engine offers a fix this
    window does not know: no button is armed, since there is no action it can
    perform (ONEUP-0072 §4.1, ONEUP-0108 INV-1)."""
    return QCoreApplication.translate(
        "markers", "This version of OneUp has no fix for what the update reported ({code}). "
        "The log has the details.").format(code=code)


# @@CHECK_UNKNOWN@@'s codes (ONEUP-0072 §4.1): why a --check could not read a source.
# Each entry is its fixed argument count — None for a variable tail of names, where
# any count is valid data (ONEUP-0108 §4.1) — and the function that words it. The
# two lists join with the language's separator — ", " in English, as the engine
# wrote them (§4.2) — and keep their tails; zero names is an engine defect and
# renders the sentence with an empty list (§4.3).
CHECK_UNKNOWN: dict[str, tuple[int | None, Callable[[list[str]], str]]] = {
    "sources-unreadable": (None, lambda names: QCoreApplication.translate(
        "markers", "OneUp couldn't read these software sources: {names} — this list may "
        "be incomplete. Running an update refreshes them.").format(
            names=i18n.join_names(names))),
    "sources-unknown-error": (1, lambda a: QCoreApplication.translate(
        "markers", "OneUp couldn't read the software sources (zypper exited {status}) — "
        "this list may be incomplete. Running an update refreshes them.").format(
            status=a[0])),
    "flatpak-remotes-unreachable": (None, lambda names: QCoreApplication.translate(
        "markers", "OneUp couldn't reach these Flatpak sources: {names} — this list may "
        "be incomplete.").format(names=i18n.join_names(names))),
    "fwupd-unreachable": (0, lambda _a: QCoreApplication.translate(
        "markers", "OneUp couldn't ask fwupd.")),
}


def render_check_unknown(fields: list[str]) -> str:
    """The sentence for a @@CHECK_UNKNOWN@@'s fields after the step key — the code,
    then its arguments. An unknown code, or a fixed-arity one whose arguments do not
    fit, gets the long fallback (ONEUP-0108 §4.3)."""
    code, args = (fields[0] if fields else ""), fields[1:]
    entry = CHECK_UNKNOWN.get(code)
    if entry is None or (entry[0] is not None and len(args) != entry[0]):
        return fallback_long(code or QCoreApplication.translate("markers", "an empty reason"))
    return entry[1](args)


# @@REBOOT@@'s reason (ONEUP-0072 §4.1): component codes joined into one sentence, or
# one standalone code with a sentence of its own. The two sets are disjoint. Each
# component is a fragment joined into "… was/were installed" — the one carve-out from
# wording-and-translation.md §6.2 — and its English is the engine's, unchanged.
# The reason opens the reboot banner's sentence, so each component carries the form
# it takes there first and the form it takes after it: a sentence-start form written
# into the source rather than derived by a case change, which a language without
# case cannot do (ONEUP-0032 §4.5).
REBOOT_COMPONENTS: dict[str, tuple[str, str]] = {
    "kernel-new": (QT_TRANSLATE_NOOP("markers", "A new kernel"),
                   QT_TRANSLATE_NOOP("markers", "a new kernel")),
    "graphics-driver-nvidia": (QT_TRANSLATE_NOOP("markers", "Your NVIDIA graphics driver"),
                               QT_TRANSLATE_NOOP("markers", "your NVIDIA graphics driver")),
    "graphics-driver-generic": (QT_TRANSLATE_NOOP("markers", "Your graphics driver"),
                                QT_TRANSLATE_NOOP("markers", "your graphics driver")),
    "kernel-modules": (QT_TRANSLATE_NOOP("markers", "Kernel driver modules"),
                       QT_TRANSLATE_NOOP("markers", "kernel driver modules")),
}
REBOOT_STANDALONE = {
    "core-packages-updated": QT_TRANSLATE_NOOP("markers", "Core system packages were updated"),
    "firmware-updated": QT_TRANSLATE_NOOP("markers", "Firmware was updated"),
}
_INSTALLED = "{items} were installed"     # the plural sentence's source, see i18n


def _join_items(items: list[str]) -> str:
    """The engine's English join (ONEUP-0108 §4.2): one bare, two with " and ",
    three or more as "a, b, and c" with the serial comma. Each connective is the
    language's to word (ONEUP-0032 §4.5)."""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return QCoreApplication.translate("markers", "{first} and {second}").format(
            first=items[0], second=items[1])
    separator = QCoreApplication.translate(
        "markers", ", ", "separator between the things a reboot reason lists")
    return QCoreApplication.translate("markers", "{items}, and {last}").format(
        items=separator.join(items[:-1]), last=items[-1])


def render_reboot_reason(field: str) -> str:
    """The sentence for @@REBOOT@@'s reason field, by ONEUP-0108 §4.4's rows in
    order, in the form that opens a sentence. "" when the field is absent: nothing
    was reported, so there is nothing the window failed to word."""
    elems = field.split()
    if not elems:
        return ""
    if len(elems) == 1 and elems[0] in REBOOT_STANDALONE:
        return QCoreApplication.translate("markers", REBOOT_STANDALONE[elems[0]])
    unknown = [e for e in elems if e not in REBOOT_COMPONENTS and e not in REBOOT_STANDALONE]
    if any(e in REBOOT_STANDALONE for e in elems) or len(unknown) == len(elems):
        # Both vocabularies, or neither: never the join (§4.4). Name what it could
        # not recognise, or every element when it recognised them all (§4.3).
        return fallback_long(*(unknown or elems))
    # Unknown codes appear as themselves; known ones in their first or later form.
    rendered = [QCoreApplication.translate("markers", REBOOT_COMPONENTS[e][0 if i == 0 else 1])
                if e in REBOOT_COMPONENTS else e for i, e in enumerate(elems)]
    n = len(rendered)
    sentence = i18n.counted("reboot-installed", n)
    if sentence == _INSTALLED and n == 1:
        # No catalogue answered, and a verb has no "(s)" idiom: English agrees with
        # what the sentence lists, unknown codes included (ONEUP-0108 §4.2, INV-2).
        sentence = "{items} was installed"
    return sentence.format(items=_join_items(rendered))


# The weekly timers' desktop notification (ONEUP-0077 §4): a title and a body per case.
# The engine raised it until this item, with the English carried across from there;
# `run.stopped` and the two `check.partial` cases are new. Selected from the markers a
# run already emits by `run_notification` and `check_notification` below. A body that
# carries a count is a plural, so it lives in `i18n.counted` and is None here.
NOTIFICATIONS: dict[str, tuple[str, str | None]] = {
    "run.failed": (QT_TRANSLATE_NOOP("markers", "Update failed"),
                   QT_TRANSLATE_NOOP("markers", "One or more steps failed — see the log: {log}")),
    "run.stopped": (QT_TRANSLATE_NOOP("markers", "Update stopped"),
                    QT_TRANSLATE_NOOP("markers", "The update was stopped before it finished. "
                                                 "The steps that ran are in the log: {log}")),
    "run.installed": (QT_TRANSLATE_NOOP("markers", "Update complete"), None),
    "run.changed": (QT_TRANSLATE_NOOP("markers", "Update complete"),
                    QT_TRANSLATE_NOOP("markers", "Updates were installed.{skipped}")),
    "run.uptodate": (QT_TRANSLATE_NOOP("markers", "Already up to date"),
                     QT_TRANSLATE_NOOP("markers", "No updates were needed.{skipped}")),
    "run.held": (QT_TRANSLATE_NOOP("markers", "Updates are waiting"),
                 QT_TRANSLATE_NOOP("markers", "The new versions do not fit the rest of the system "
                                              "yet. OneUp will try again next time.{skipped}")),
    "check.available": (QT_TRANSLATE_NOOP("markers", "Updates available"), None),
    "check.available_at_least": (QT_TRANSLATE_NOOP("markers", "Updates available"), None),
    "check.partial": (QT_TRANSLATE_NOOP("markers", "Couldn't check for updates"), "{reasons}"),
    "check.partial_count": (QT_TRANSLATE_NOOP("markers", "Updates available"), None),
    "run.not_started": (QT_TRANSLATE_NOOP("markers", "Update failed"), "{reason}"),
    "check.not_started": (QT_TRANSLATE_NOOP("markers", "Couldn't check for updates"), "{reason}"),
    "run.lost": (QT_TRANSLATE_NOOP("markers", "Weekly update problem"),
                 QT_TRANSLATE_NOOP("markers", "The weekly update couldn't start, or ended without "
                                              "saying how it went. Open OneUp to update now. "
                                              "If you removed OneUp, stop these messages with: "
                                              "{command}")),
    "check.lost": (QT_TRANSLATE_NOOP("markers", "Weekly check problem"),
                   QT_TRANSLATE_NOOP("markers", "The weekly check couldn't start, or ended without "
                                                "saying what it found. Open OneUp to check now. "
                                                "If you removed OneUp, stop these messages with: "
                                                "{command}")),
}
_COUNTED = {"run.installed": "notify-installed", "check.available": "notify-available",
            "check.available_at_least": "notify-available-at-least",
            "check.partial_count": "notify-partial-count"}


def _notification(key: str, n: int, **fields: str) -> tuple[str, str]:
    title, body = NOTIFICATIONS[key]
    text = (i18n.counted(_COUNTED[key], n) if body is None
            else QCoreApplication.translate("markers", body))
    return QCoreApplication.translate("markers", title), text.format(**fields)


def is_held(code: str) -> bool:
    """Does this hint say packages were left for a later update (ONEUP-0592)?"""
    return code in ("packages-held", "packages-held-unnamed")


def run_notification(done: str | None, count: str, changed: bool,
                     skipped: list[str], log: str, held: bool = False) -> tuple[str, str]:
    """The end-of-run notification, by the engine's fall-through plus the stopped case.

    `@@DONE@@` decides, never the exit status (ONEUP-0077 §6, INV-7): a stopped run
    exits zero, so reading the exit first would call it a success. With no DONE at all
    the run did not finish, which is a failure on either exit status — so the status
    never changes the answer and is not taken. `stopped` comes straight after a
    failure, so it is never reported as a success; whatever it installed before the
    stop is in the log (INV-1, INV-7). `held` says packages were left for a later
    update, so a run that installed nothing is not up to date (ONEUP-0592).
    """
    failed = done not in ("ok", "stopped")   # errors, absent, or a verdict it can't read
    # Appended to the three run texts the engine appended it to — never to a failure.
    # The names are space-separated, as the engine wrote them.
    note = QCoreApplication.translate(
        "markers", " (skipped: {aliases} — will retry next time)").format(
            aliases=QCoreApplication.translate(
                "markers", " ", "separator between source names in a notification")
            .join(skipped)) if skipped else ""
    if held and (changed or count not in ("", "0")):
        note = QCoreApplication.translate(
            "markers", " Some packages wait for a later update.") + note
    if failed:
        key = "run.failed"
    elif done == "stopped":
        key = "run.stopped"
    elif count and count != "0":
        key = "run.installed"
    elif changed:
        key = "run.changed"
    elif held:
        key = "run.held"
    else:
        key = "run.uptodate"
    return _notification(key, int(count) if count.isdecimal() else 0,
                         log=log, skipped=note)


def check_notification(total: int, reasons: list[str],
                       at_least: bool = False) -> tuple[str, str] | None:
    """The `--check` notification, or None for silence. Silent only when nothing is
    waiting AND every source was read: an unreadable source makes the total a floor,
    so it fires whatever the total (ONEUP-0077 INV-3, ONEUP-0056). `at_least` is the
    TOTAL's `at-least` basis: the count is the rootless floor (ONEUP-0329 §4.6)."""
    if reasons:
        key = "check.partial_count" if total > 0 else "check.partial"
    elif total > 0:
        key = "check.available_at_least" if at_least else "check.available"
    else:
        return None
    between = QCoreApplication.translate(
        "markers", " ", "separator between whole sentences in a notification")
    return _notification(key, total, reasons=between.join(reasons))


def not_started_notification(path: str, reason: str) -> tuple[str, str]:
    """A timer's run that could not start its engine at all (ONEUP-0502). `path` is
    "run" or "check"; `reason` is one whole sentence saying why."""
    return _notification(f"{path}.not_started", 0, reason=reason)


def lost_notification(path: str, command: str) -> tuple[str, str]:
    """A timer's run that left no word of its own (ONEUP-0593). `path` as above;
    `command` ends the timer."""
    return _notification(f"{path}.lost", 0, command=command)


_TAG = re.compile(r"[A-Z_]+")   # every tag in marker-protocol.md §3's table


def split_marker(line: str) -> tuple[str, list[str], str] | None:
    """Split an `@@TAG@@|payload` line into (tag, fields, raw payload).

    None for a line that starts with `@@` but is not a marker: a diff hunk
    header ("@@ -1,4 +1,4 @@") is ordinary output and must be logged rather
    than dropped. So is a line whose tag is not a tag's shape, `@@ x @@|y`.
    """
    try:
        tag, rest = line[2:].split("@@|", 1)
    except ValueError:
        return None
    if not _TAG.fullmatch(tag):
        return None
    return tag, rest.split("|"), rest


def check_count(parts: list[str]) -> tuple[int, bool]:
    """A `@@CHECK@@|key|count|text[|basis]` line's count and whether it is a floor.

    The count is 0 where the field is not a number. `at-least` in the basis field
    means the rootless floor, not the update's own count (ONEUP-0329). The window,
    the tray and the headless check all read the marker through this."""
    count = parts[1] if len(parts) > 1 else ""
    return (int(count) if count.isdecimal() else 0,
            len(parts) > 3 and parts[3] == "at-least")


# @@STEP_END@@'s codes and the badge each one shows (ONEUP-0072 §4.1's closed set;
# ONEUP-0108 §4.1). The second value is how many arguments the code carries — a
# step with no number sends a different code, never the same one without it — and
# the badge's {count} is filled from that argument. A shipped code is never reused
# for another meaning; a retired one is commented out here, not deleted, because
# this table is the register (ONEUP-0072 §4.2).
STEP_BADGES: dict[str, tuple[int, str]] = {
    "up-to-date": (0, QT_TRANSLATE_NOOP("markers", "Up to date")),
    "installed": (1, QT_TRANSLATE_NOOP("markers", "{count} installed")),
    "removed": (1, QT_TRANSLATE_NOOP("markers", "{count} removed")),
    "updated": (0, QT_TRANSLATE_NOOP("markers", "Updated")),
    "done": (0, QT_TRANSLATE_NOOP("markers", "Done")),
    "not-installed": (0, QT_TRANSLATE_NOOP("markers", "Not installed")),
    "skipped": (0, QT_TRANSLATE_NOOP("markers", "Skipped")),
    "failed": (0, QT_TRANSLATE_NOOP("markers", "Failed")),
}


def step_badge(status: str, code: str, args: list[str]) -> str:
    """A short per-row badge for a finished step, from its @@STEP_END@@ status,
    code and arguments — e.g. '3 installed', 'Up to date', 'Failed', 'Skipped'.

    `status` decides a failure before the code is read, as it always has: a
    failed step badges "Failed" whatever its code (ONEUP-0072 §4.1). A code the
    table does not know, or whose arguments do not fit it, shows the bare code —
    the short fallback, since a badge has no room for a sentence (ONEUP-0108
    §4.3) — and never raises out of the read slot.
    """
    if status == "fail":
        return QCoreApplication.translate("markers", "Failed")
    # ONEUP-0190: the status field is exactly one of ok / skip / fail. Anything
    # else earned no success badge, so say we cannot tell rather than "Done".
    if status not in ("ok", "skip"):
        return QCoreApplication.translate("markers", "Result unknown")
    entry = STEP_BADGES.get(code)
    if entry is None or len(args) != entry[0] or not all(a.isdecimal() for a in args):
        # An empty code has no token to show — the frozen Bash fallback sends one
        # for the cache step's success (ONEUP-0072 §6) — so it reads like any
        # other outcome the window cannot tell.
        return code or QCoreApplication.translate("markers", "Result unknown")
    badge = QCoreApplication.translate("markers", entry[1])
    return badge.format(count=args[0]) if args else badge


def format_duration(secs: int) -> str:
    """A compact human duration: '<1s', '42s', '1m 5s'."""
    if secs < 1:
        return "<1s"
    if secs < 60:
        return f"{secs}s"
    return f"{secs // 60}m {secs % 60}s"

# The widest text `format_size` prints: just under a unit's top rounds up to "1024.0".
# The one sample anything sizes a size's place by (ONEUP-0403); a narrower one clipped a
# leading digit, the misreading ONEUP-0356 set out to prevent.
WIDEST_SIZE = "1024.0 MiB"


def format_size(n: int) -> str:
    """A compact human size: '900 B', '57.6 KiB', '1.0 MiB', '1.4 GiB'.

    Binary units, labelled as such (ONEUP-0190) — the same MiB zypper prints in
    the log pane, so the two figures agree. One decimal place above bytes, a whole
    number included, as every sketch prints them (ONEUP-0239 §4.3.1).
    """
    if n >= 1 << 30:
        return f"{n / (1 << 30):.1f} GiB"
    if n >= 1 << 20:
        return f"{n / (1 << 20):.1f} MiB"
    if n >= 1 << 10:
        return f"{n / (1 << 10):.1f} KiB"
    return f"{n} B"
