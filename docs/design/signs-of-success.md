# Signs of success

**Status:** Implemented
**Kind:** programme-design — what it means for OneUp to work, chosen by the user on 2026-12-23.
**Roadmap:** ONEUP-0121
**Branch:** main
**Verified at:** `cb1edc0` — the commands and checks named below were read in that tree on 2026-12-23.

**In one sentence:** three things that must be true of OneUp for as long as it exists, each with
a way to tell whether it is true today.

## S1 — Follows openSUSE's advice

**Each of the five tasks runs what openSUSE's own documentation recommends.** Where openSUSE says
nothing, the task follows the tool's own documentation, and the table says so. Where OneUp does
something else, the table gives the reason.

**How to tell:** before each release (`docs/standards/workflow.md` §8), open each source, compare
it with the command, and correct the row and its date. The commands are in
`oneup/engine/transaction.py` (`system_txn_argv`), `oneup/engine/rootops.py` (`OPS`) and
`oneup/engine/steps.py`.

| Task | What OneUp runs | What the advice is | Checked |
| --- | --- | --- | --- |
| System packages, Tumbleweed | `zypper dup --no-allow-vendor-change`; where that has no solution, `zypper update --no-allow-vendor-change` for that run | openSUSE: `zypper dup`, and its news of 2017-07-13 recommends it without vendor change. **Differs** on a stuck day only: `update` leaves the stuck packages as they are, and the next run's `dup` catches up. Measured on ONEUP-0592 | 2026-12-26 |
| System packages, Leap | `zypper update` | openSUSE's Leap 15.6 reference: `zypper update` or `zypper patch`. Not found stated for 16.0 | 2026-12-23 |
| Flatpaks | `flatpak update`, then `flatpak uninstall --unused` | openSUSE's Tumbleweed documentation: `flatpak update`. Removing unused runtimes: found only in Flatpak's own documentation | 2026-12-23 |
| Firmware | `fwupdmgr refresh`, `get-updates`, `update` | found only in fwupd's own README | 2026-12-23 |
| Leftover packages | `zypper packages --unneeded` and `--orphaned`, then `zypper remove --clean-deps` | zypper's manual describes the commands; no advice to run them routinely was found | 2026-12-23 |
| Cache | `zypper clean` | zypper's manual describes it; no advice to run it routinely was found | 2026-12-23 |

The openSUSE wiki refuses automated readers, so its pages were not read. Open them in a browser; they
may settle the rows where nothing was found: `Portal:Tumbleweed`, `SDB:Vendor_change_update` and
`SDB:System_upgrade` on `en.opensuse.org`.

## S2 — The weekly update never fails quietly

**The weekly automatic update finishes, or tells you that it did not and why.**

**How to tell:** every way it can end is told to the user.

| How it ends | What tells you | Check |
| --- | --- | --- |
| finished, nothing to do, or stopped | a notification | `tests/gui-smoke.py`, the `_headless_update` checks |
| a step failed, or the engine died before its verdict | "Update failed", naming the log | the same |
| OneUp's engine or log folder is missing | a notification saying which | `tests/gui-smoke.py`, the `run.not_started` check |
| a software source is broken | it is set aside, the rest is updated, and the notification names it | `tests/run-tests.sh`, the `--auto-skip-repos` scenarios |
| the computer was off at the time | the timer runs later (`Persistent=true` in `install_user_timer`) | nothing |
| OneUp itself could not start, or died before it could say | a notification from the timer's own last step, which needs no OneUp | `tests/gui-smoke.py`, the ONEUP-0593 checks |
| the notification could not be shown | the window's warning banner, the next time it is opened | the same |

## S3 — Works without the window

**All five tasks run from a terminal with the same results as from the window.**

**How to tell:** the window starts the engine and reads what it prints, so each task is written once.
`tests/run-tests.sh` runs the engine with no window.

## What checks this

| Rule | What catches a breach |
| --- | --- |
| S1, the table is true | nothing: a person re-checks it before each release |
| S2, every ending is told | the checks named in its table; the rows saying *nothing* have none |
| S3, the engine runs with no window | `tests/run-tests.sh` |

## Cold-eyes loop log

Not reviewed: global rule 14 keeps the automatic review for new specs.
