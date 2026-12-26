# Marker Protocol — the engine↔window contract

**In one sentence:** the part of OneUp that does the work and the part you look at are two
separate programs, and this file is the entire vocabulary they share — one line of text at
a time, in one direction.

**Status:** Reviewed
**Kind:** reference
**Roadmap:** ONEUP-0057
**Branch:** main
**Verified at:** `cd14877` — §1, §2, §3, §7 and §8 were re-read against both engines and
`oneup/gui/` on 2026-10-01, not recalled. §1, §3, §4, §5 and §6 were re-read against the
Python engine and `oneup/gui/` again on 2026-10-02, when ONEUP-0072 turned the worded
fields into codes.

**Sections:** 1 the shape of a line · 2 reading order · 3 the markers · 4 the ones with
traps · 5 changing the contract · 6 traps · 7 drift in the engine's header comment ·
8 the four state files · what checks this · 9 cold-eyes log

This is a **reference**, not a standard: it records a contract, not a rule about how to
work. Where it and the engine's own header comment disagree, **this document is right** —
see §7.

## 1. The shape of a line

```
@@NAME@@|field|field|field
```

- The engine writes it to **stdout**. Nothing travels the other way.
- Fields are separated by `|` and are **positional** — there are no names and no defaults.
- Everything the engine prints that is *not* a marker is ordinary log text, and the window
  shows it verbatim in the log pane.
- **A marker is also readable by a human.** The engine is usable standalone in a terminal,
  where these lines are harmless one-liners.

Each side writes or reads it through one helper:

- Engine: `oneup/engine/markers.py`'s `marker(name, *fields)`. It joins the fields with
  `|`, rewrites a `|` inside any field to `/` (§1.1), leaves off trailing `None` fields and
  refuses a `None` before a present one, and folds every line break to a space, so a
  payload cannot fabricate a second marker line (ONEUP-0152). The retained Bash fallback's
  is `update_system.sh`'s `marker()` — `printf '@@%s@@|%s\n' "$1" "$2"`.
- Window: `oneup/gui/run.py`'s `handle_line` sends any line starting with `@@` to
  `handle_marker`, which calls `oneup/gui/markers.py`'s `split_marker` to cut the tag from
  the fields, then hands them to that marker's function in `_MARKER_HANDLERS`. (Both were methods of `Updater` in `updater.py` until ONEUP-0034.)

**A line that starts with `@@` but is not a marker is logged, not dropped.** A diff hunk
header (`@@ -1,4 +1,4 @@`) is the real case that made this necessary.

### 1.1 There is no escaping

A field cannot contain a `|`, and the protocol offers no way to quote one. **The Python
engine's emitter rewrites `|` to `/` in every field of every marker** (ONEUP-0072 INV-2), so
a repository name, a process name or a snapshot description cannot shift the fields after
it. The frozen Bash fallback does it for `SNAPSHOT_ITEM`'s description alone.

### 1.2 Markers arrive spliced, and the parser must survive it

The engine's stdout and stderr are merged, so another program's output can land in the
middle of a marker line. Every parser that unpacks a fixed number of fields or calls
`int()` therefore **checks first and returns quietly on a malformed line**. A throw inside
the read slot would abort parsing and silently drop the rest of the run's markers —
the run would appear to freeze while it was in fact still updating.

Three markers carry that guard explicitly — `STEP_BEGIN`, `PROGRESS` and `REFRESH`, the
three that unpack a fixed shape (see their notes below); the rest read fields defensively
with `len(parts) > n` tests.

## 2. Reading order

These channels use this protocol, and only the first goes through `handle_marker`:

| Channel | How the engine is invoked | Who reads it |
| --- | --- | --- |
| A run | `--steps=…` | `run.handle_marker` |
| Download size | `--size=<step>` | `run._on_size_output` — reads `SIZE` and `HINT`, and copies every non-marker line to the log. For a fetch the user did not ask for, it reads `SIZE` only |
| Authorization state | `--auth-status` | `auth._on_auth_status_finished` — matches `@@AUTH@@\|on` and `@@AUTH@@\|off` in the whole output |
| Authorization change | `--grant-auth` / `--revoke-auth` | `auth._on_auth_finished` — reads `HINT` |
| Snapshot thinning | `--thin-snapshots` | `rollback._on_thin_finished` — reads `SNAPSHOTS\|thinned` and `HINT` |
| Service restart, on the service route | `--restart-services=<unit>,…` | `banners._on_services_restarted` — reads no marker: the exit status, and the output's tail as the reason |
| Tray check | `--check`, the tray's own background check | `tray._parse_tray_line` — reads `CHECK` and `CHECK_UNKNOWN` |
| Weekly check timer | `oneup --check` → `--check --log=…` | `app._headless_check` — reads `CHECK\|TOTAL` and `CHECK_UNKNOWN`, and echoes every line to its own stdout |
| Weekly update timer | `oneup --update` → `--auto-skip-repos --log=…` | `app._headless_update` — reads `INSTALLED`, `REPO_SKIPPED`, `DONE` and `HINT` for the `packages-held` codes, and echoes every line to its own stdout |

This matters when adding a marker: **a marker emitted only on a side channel is not seen
by `handle_marker`**, and one emitted during a run is not seen by the side-channel readers.

## 3. The markers

24 in total. `key` is always a step key — `system`, `flatpak`, `firmware`, `orphans`,
`cache` — except where noted.

| Marker | Fields | Emitted by | Read by |
| --- | --- | --- | --- |
| `@@STEP_BEGIN@@` | `key\|index\|total` | `begin_step` | `handle_marker` |
| `@@STEP_END@@` | `key\|status\|code[\|count]` | `end_step` | `handle_marker` |
| `@@TIMING@@` | `key\|seconds` | `end_step` | `handle_marker` |
| `@@PROGRESS@@` | `key\|done\|total\|phase[\|bytes\|bytes_total]` | `emit_progress`, fed by `stream_filtered` (`progress_filter` in the Bash fallback); `run_flatpak` and its `_flatpak_pass`; `run_orphans` | `handle_marker` |
| `@@REFRESH@@` | `done\|total\|alias` | `refresh_repos`; `find_failing_repos` | `handle_marker` |
| `@@SNAPSHOT@@` | `id` | the pre-update snapshot block | `handle_marker` |
| `@@SNAPSHOT_ITEM@@` | `id\|date\|description` | the same block, once per restore point | `handle_marker` |
| `@@SNAPSHOTS@@` | `warn\|count` *or* `thinned\|removed` | pre-flight; `--thin-snapshots` | `handle_marker`; `_on_thin_finished` |
| `@@CHECK@@` | `key\|count\|label[\|basis]` | `emit_check` | `handle_marker`; `_parse_tray_line` |
| `@@CHECK_ITEM@@` | `key\|name\|from\|to[\|bytes\|repo[\|change]]` | the `--check` pass | `handle_marker` |
| `@@PKG@@` | `key\|state\|name\|edition[\|bytes[\|from\|repo[\|change]]]` | `run_system`, `stream_filtered` and `run_flatpak`, during a run | `handle_marker` |
| `@@CHECK_UNKNOWN@@` | `key\|code[\|name…]` | `emit_check` | `handle_marker`; `_parse_tray_line` |
| `@@SIZE@@` | `key\|download` | the `--size` pass | `_on_size_output` |
| `@@FREED@@` | `cache\|human` | the cache step | `handle_marker` |
| `@@AUTH@@` | `on` *or* `off`; not sent when the system service gave no answer | the auth actions | `_on_auth_status_finished` |
| `@@DISK@@` | `warn\|mount\|free` | pre-flight | `handle_marker` |
| `@@REPO@@` | `warn\|duplicate\|urls` | pre-flight | `handle_marker` |
| `@@REPO_SKIPPED@@` | `alias\|reason` | the skip path | `handle_marker` |
| `@@HINT@@` | `code[\|arg…]` | `markers.hint`, anywhere a step outcome needs explaining — **either** outcome | `handle_marker`; the size, thinning and authorization-change readers (§2) |
| `@@REMEDY@@` | `import-keys` *or* `skip-repo\|alias` | the system step; `refresh_repos` | `handle_marker` |
| `@@SERVICES@@` | `svc1 svc2 …` | the summary | `handle_marker` |
| `@@INSTALLED@@` | `count\|sys_changed\|fw_changed` | the summary | `handle_marker` |
| `@@REBOOT@@` | `yes[\|codes]` *or* `no` | the summary | `handle_marker` |
| `@@DONE@@` | `ok` *or* `errors` *or* `stopped` | the exit paths | `handle_marker` |

**The fields the window words are codes, since ONEUP-0072**: `STEP_END`'s code, the first
field of `CHECK_UNKNOWN`'s reason, of `HINT` and of `REMEDY`, and `REBOOT`'s reason. A code
matches `^[a-z0-9-]+$`; the fields beside it are data — a name, a count, an exit status. The
window's tables are the code register: `STEP_BADGES`, `HINTS`, `CHECK_UNKNOWN`,
`REBOOT_COMPONENTS` and `REBOOT_STANDALONE` in `oneup/gui/markers.py`, and the step
captions in `oneup/gui/steps.py`'s `IN_PROGRESS`. A code is allocated with the engine
branch that sends it and never reused for another meaning; a retired one is commented out
in its table, not deleted. A code with no entry, or arguments that do not fit it, renders
the readable fallback `docs/specs/ONEUP-0108-window-wording.md` §4.3 defines.

**The frozen `update_system.sh` still sends the English it always did**, so against this
window it renders that fallback in every worded place. It is no longer a drop-in engine for
the window, only a terminal tool.

**Every marker the engine emits is read, and every marker the window reads is emitted.**
Checked both directions at `58ea3bc`; the two side-channel markers (`SIZE`, `AUTH`) are the
only ones absent from `handle_marker`, and that is by design.

## 4. The ones with traps

### 4.1 `STEP_BEGIN|key|index|total`

`index` is 1-based and `total` is the number of steps *this run* selected, not five. The
window sets the progress bar to `index - 1` and takes the step's caption from
`IN_PROGRESS` by `key`, so `PROGRESS` can rebuild the bar's caption without re-deriving it.
A key with no entry shows the key itself in the caption and the long fallback in the status
line.

**Guarded:** fewer than three fields, or a non-numeric `index`, and the line is ignored.

### 4.2 `STEP_END|key|status|code[|count]`

`status` is exactly one of **`ok`**, **`skip`**, **`fail`**. `code` names the row's badge —
`installed`, `not-installed`, `up-to-date` and the rest of `STEP_BADGES` — and is **never
empty**: every step end carries one. `count` follows only the codes whose badge shows a
number (`installed`, `removed`). A failed step badges *Failed* whatever its code. An
unknown code, or a count where none fits, shows the bare code in the badge, which has no
room for a sentence. The engine's terminal line keeps its English detail.

`skip` is not a failure. A step for a tool that is not installed is skipped cleanly, and
the run's verdict is unaffected.

`TIMING` follows immediately, always, as a separate marker — deliberately, so the
step-end layout never had to grow a timing field.

### 4.3 `PROGRESS|key|done|total|phase[|bytes|bytes_total]`

The marker that stops a working download looking like a hang (ONEUP-0040/0048).

- **`phase` is `download` or `install`**, except for the `flatpak` key and the two phases
  below. The window announces a *change* of phase to a screen reader, never each package —
  announcing all 141 would bury everything else.
- **`finish` is zypper's post-transaction scripts** (ONEUP-0363): the system step sends
  `0|0|finish` at zypper's `Running post-transaction scripts` line, after the last install.
- **`remove` is the `orphans` key's only phase** (ONEUP-0366). It opens with `0|0|remove`
  before zypper prints anything, then sends `done|total` from each `( N/M)` counter of
  zypper's removal. Only the counter is read, because the removal runs in the user's
  locale.
- **`install`, `remove` and `finish` are rpm mid-transaction**, so the window greys Stop in
  all three.
- **For the `flatpak` key, `phase` is `user`, `system` or `unused`** (ONEUP-0336): which
  of the Flatpak step's three passes is running. Each pass opens with `done` and `total`
  of 0. In the `user` and `system` passes, `done` is then the update Flatpak has started,
  read from its `Updating 3/12…` line; the `unused` pass sends only its opening marker.
  These phases carry no byte fields. `docs/specs/ONEUP-0239-fixed-layouts.md` §4.1.4 holds
  the design.
- **`total` of 0 means "unknown", and must be rendered as a running tally** —
  "Downloading packages — 37 so far" — never as an invented denominator. Zypper's parallel
  prefetch (`Preloading:`) reports no counter at all.
- **The two byte fields are optional**, present only in the download phase once zypper has
  printed a size. A Flatpak pass never carries them: Flatpak says only what each app may
  download (§4.12, ONEUP-0465). **`bytes_total` of 0 means "not known yet."** Throughout the download phase the
  window also weighs `/var/cache/zypp/packages` itself — world-readable, so no root is
  involved — and shows whichever figure is larger, never more than `bytes_total`.
- The engine derives all of this by parsing zypper's own output, which is why `LC_ALL=C` is
  pinned on the transaction: the three wordings (`Preloading:`, `Retrieving: … (12/77)`,
  `( 7/77) Installing:`) would otherwise change on a non-English desktop.
- The transaction total is printed once as **`Package download size:` *or* `Overall
  download size:`** depending on the backend, and **both wordings are parsed**. The first
  is what `classic_rpmtrans` prints.
- **When part of the transaction is already cached, that line carries no number.** zypper
  prints a table under it instead, and the total is the first column of its `already in
  cache` row: the bytes still to fetch. A parser reading only the one-line form reports
  the total as unknown, and `--size` as nothing to fetch (ONEUP-0223).

**Guarded:** fewer than four fields, or a non-numeric `done`/`total`, and the line is
ignored.

### 4.4 `REFRESH|done|total|alias`

Note the field order: **this marker leads with the counter, not the key** — it is not
scoped to a step. It exists because the metadata fetch is otherwise *completely invisible*:
zypper reports it as dots with no line ending, so a line-based reader draws nothing at all
and a mirror trickling at 930 B/s looks identical to a frozen app.

**Byte figures are impossible here** and no field should be added for them: zypper's
metadata staging directory is root-only, so the window's cache-weighing fallback — which
needs no root — cannot see it.

The engine refreshes **one repository at a time** precisely so this marker, a per-source
time budget and a stop check can exist. A run begun within ten minutes of a check that
read every list sends none: `refresh_repos` does not fetch again (ONEUP-0384).

`find_failing_repos` sends it too, for each source it tests after a failed transaction, so
the window shows the same line then (ONEUP-0442).

**Guarded:** fewer than three fields, or non-numeric counters, and the line is ignored.

### 4.5 `SNAPSHOT` and `SNAPSHOTS` are different markers

A documented trap, because the names differ by one letter and mean unrelated things:

- **`SNAPSHOT|id`** (singular) — the restore point taken *before* this run. It is the
  rollback target.
- **`SNAPSHOT_ITEM|id|date|description`** — one recent restore point for the rollback
  **picker**; the engine emits up to the 12 newest, oldest-first, skipping snapshot 0 (the
  live "current" pseudo-entry, which is not a rollback target).
- **`SNAPSHOTS|warn|count`** (plural) — a pre-flight advisory that restore points have
  piled up and may be using disk. Threshold: `SNAP_WARN_COUNT` in the engine.
- **`SNAPSHOTS|thinned|removed`** — how many a `--thin-snapshots` pass removed. Read by
  `_on_thin_finished`, **not** by `handle_marker`. A `HINT` follows it when one of
  snapper's two cleanups failed; the window then warns and keeps the banner up.

**Only the `id` is trusted downstream.** The window re-validates it as a bare number before
it can reach a root `snapper rollback`; `date` and `description` are display-only, and the
description has had any `|` rewritten to `/` (§1.1).

### 4.6 `CHECK|key|count|label[|basis]` and `CHECK_UNKNOWN|key|code[|name…]`

The pair that exists because of ONEUP-0056 — OneUp once reported "Everything is up to date"
while eight updates waited.

- **`CHECK_UNKNOWN` means this step's count is a floor, not an answer.** A source could not
  be read. The window records the reason and refuses the "up to date" summary.
- **Its reason is one of four codes.** `sources-unreadable` and
  `flatpak-remotes-unreachable` carry one source name per trailing field, so a name with
  spaces stays one name. Where a whole Flatpak installation's sources could not be listed,
  its field is the installation as Flatpak names it, `user` or `system` (ONEUP-0400);
  `sources-unknown-error` carries zypper's exit status;
  `fwupd-unreachable` carries nothing. The tray check reads the marker only as a flag.
- **A step's bare zero is withheld when something was unreadable.** The engine emits a
  step's `CHECK` only when everything was readable *or* the count is greater than zero:
  knowing about 7 updates beats knowing about none while a repository is broken.
- **`key` of `TOTAL`** carries the run-wide total rather than a step's. A check always
  emits it, zero included; a `CHECK_UNKNOWN` before it is what makes it a floor. A check
  asked only for `orphans` or `cache`, which have no check, is refused instead: exit 2 and
  no marker.
- `label` is a human phrase (`"firmware update(s)"`). The window **does not use it** — it
  builds its own badge text. It is there for the terminal reader.
- **`basis` is the code `at-least`, or absent.** `at-least` means the count is the rootless
  list, which misses new and removed packages, because the update's own dry run did not
  answer (`docs/specs/ONEUP-0329-exact-update-count.md` §4.2). Only `CHECK|system` and
  `CHECK|TOTAL` carry it. It is not `CHECK_UNKNOWN`: an `at-least` zero still reads "up to
  date".

`CHECK_ITEM|key|name|from|to[|bytes|repo[|change]]` carries one changed package for the
package model (ONEUP-0259). **`from` is empty for Flatpaks** — the Flatpak path knows the new
version only. `bytes` is the download size, `0` when unknown: always `0` for a Flatpak,
and for a system package unless the check was given `--sizes`. `repo` is the repository's
display name, or a Flatpak remote. A line carrying only `key` and `name` is still valid.

`change` is `upgrade`, `downgrade`, `new` or `remove`; absent means `upgrade`. Only a
system row from the update's own dry run carries it (ONEUP-0329 §4.5). For `new`, `from` is
empty. **For `remove`, `from` and `to` are both the removed edition** and `bytes` is `0`,
so the run's `PKG|system|removed|name|edition` lands on the same row. The window drops a
row whose `change` is any other word.

### 4.7 `INSTALLED|count|sys_changed|fw_changed`

`count` is empty when there is no figure to give, as after a run that only removed
packages. `sys_changed` and `fw_changed` are the literal strings `yes` or `no`. The window reads
`count` and `sys_changed`; the update timer's reader reads all three, since either flag
turns its notification into *"Updates were installed"* (ONEUP-0077). A positional
regression test pins all three.

### 4.8 `REBOOT|yes[|reason]` or `REBOOT|no`

The payload is `yes` or `no`, and **`no` never carries anything after it**. The trailing
`reason` is **optional** and appears only alongside `yes`. It holds either **component
codes**, space-separated, read from the run's system transaction log — `kernel-new`,
`graphics-driver-nvidia`, `graphics-driver-generic`, `kernel-modules` — or **one
standalone code**, `core-packages-updated` or `firmware-updated`. The two sets are
disjoint. `core-packages-updated` is sent only when the run installed packages; a reboot
an earlier update left pending, on a run that installed nothing, carries no reason. The window words them by `docs/specs/ONEUP-0108-window-wording.md` §4.4 —
*"a new kernel and your NVIDIA graphics driver were installed"*, agreeing *was* or *were*
with what the sentence lists — and falls back to generic wording when the reason is
absent.

It is cosmetic by design: it *names* a decision the engine has already made and can never
change it. The invariant it must not break — **reboot advice fires only when something was
actually installed, or when `zypper needs-rebooting` says so; never merely because a step
errored** — belongs to the engine, not to this field.

### 4.9 `DONE|ok|errors|stopped`

- **`stopped` means the user asked to stop**, and the window must claim **neither success
  nor failure**. A stop never interrupts a transaction; it takes effect at a safe boundary.
- Normally the window takes success or errors from the engine's **exit code**, which agrees
  with `DONE`. `stopped` comes from `DONE` alone: a stopped run with no errors exits 0.
- **The exception is a run the window merely *followed***
  (`Updater._attach_to_running_engine`): there is no exit code to read, so `DONE` is the
  only verdict there is. **A followed run that never printed one is reported as errors,
  never as success.**
- **The update timer's reader has both, and `DONE` wins** (`app._headless_update`,
  ONEUP-0077 §6). The two disagree on exactly the case that matters: a stopped run exits
  zero. So `DONE` decides whenever it arrives, and a run that never printed one is
  reported as errors on either exit status.

### 4.10 `REMEDY` — the one-click fixes

Two forms, and they arm buttons in the warning banner rather than doing anything
themselves:

- **`REMEDY|import-keys`** — a repository signing key has rotated or expired. The banner
  offers *"Import signing key & retry"*, which re-runs the engine with `--import-keys`
  **after a warned confirmation**. It is opt-in per run for a reason: it changes what the
  machine trusts.
- **`REMEDY|skip-repo|alias`** — one source is broken. The banner offers *"Skip &lt;source&gt;
  & update the rest"*. `REPO_SKIPPED|alias|reason` is the matching report that a source
  *was* set aside for this run.

An action the window does not know arms no button, and neither does a `skip-repo` whose
alias fails the window's own check (`docs/standards/security.md` §4). The banner says this
version has no fix for it, beside the run's hint.

**`--no-gpg-checks` is never a remedy** and no marker will ever offer it.

### 4.11 `SERVICES|svc1 svc2 …` — the units are **bare**, with no `.service` suffix

The field is a space-separated list of systemd unit names, and every name arrives
**without a type suffix**: `sshd dbus NetworkManager user@1000`, never `sshd.service`.

That is not the engine's choice. It runs `zypper ps -sss`, and libzypp derives the name by
matching the process's cgroup path against
`(0::|[0-9]+:name=systemd:)/system.slice/(.*/)?(.*)\.service(/.*)?$` — capturing the text
*before* `.service`. The suffix is gone before zypper prints anything. A name may contain
`@`, `-`, `_`, `:` and `.` (`user@1000`, `getty@tty1`, `systemd-logind`), so a dot in the
middle is possible while a trailing `.service` is not.

**The trap, and it cost a real bug (ONEUP-0110).** The window validates every token before
it reaches a root `systemctl` (`docs/standards/security.md` §4.1). That guard required a
`name.suffix` shape — which no real token has — so it rejected the entire list, the handler
returned early, and *Restart services* did nothing at all: no dialog, no error, no log line.
The banner still appeared, because it is drawn from the raw field. **A guard on this field
must match a bare name.** `systemctl` resolves one to the `.service` unit itself, which is
why the engine's own printed advice works.

**Do not add the suffix in the engine to make a consumer's guard pass.** The field is what
`zypper ps -sss` prints; a consumer that wants a suffix appends one.

**The field carries every affected service, including ones no consumer should act on.**
That is deliberate and the contract does not change (§5.1 freezes it during 2.0), but a
consumer that *restarts* what it reads has a second obligation the field does not express:
after a glibc, systemd, Qt or dbus update this list names the longest-running processes on
the machine, which are the ones running the user's session. Restarting the display manager,
`user@<uid>`, the system `dbus`, `systemd-logind` or `polkit` ends the session, and
`user@<uid>` takes the window with it. **The window filters those out before it restarts
anything** (`docs/standards/security.md` §4.6, ONEUP-0111) and the engine's printed advice
routes them to a reboot; neither changes what this field contains.

**A consumer that reads this field decides what to OFFER, not just what to run**
(ONEUP-0115). Where every name in the payload is one the consumer refuses to act on, the
advice left is a reboot — so the window draws its reboot banner rather than a services
banner, and the engine prints *"A REBOOT is recommended"*. `@@REBOOT@@` is untouched on that
path: `zypper needs-rebooting` did not ask for one, the presentation did, and §5.1 freezes
this contract during 2.0.

### 4.12 `PKG|key|state|name|edition[|bytes[|from|repo[|change]]]`

One package's place in a run, for the package model (ONEUP-0259). `state` is one of
`queued`, `downloading`, `downloaded`, `installed` and `removed`.

- **`queued` opens the list, and carries the first seven fields.** The system step sends one per
  package its own dry run will change, after its refresh; the Flatpak step one per app
  before updating. The later states need only the first four fields; `downloading` adds
  `bytes`.
- **A Flatpak's `bytes` is an upper bound**, on its `queued` line and on its `CHECK_ITEM`
  alike: `flatpak remote-ls --updates`'s `download-size`, the whole app's compressed size,
  0 where the remote gave none. Flatpak often fetches far less (ONEUP-0241 measured about
  a twenty-fifth), so the window shows it as *"up to"*, and so does any total holding one
  (ONEUP-0465).
- **`change` is `CHECK_ITEM`'s field (§4.6), with the same words and the same
  removal layout.** Only a system `queued` line carries it, and only when the run's dry
  run answered (ONEUP-0335). Where it did not, the list comes from `list-updates` and no
  line carries it. The window drops a line whose `change` is any other word. A line
  with no `change` leaves the package's change as it was; a package first seen on such a
  line is an upgrade.
- **A state never moves backwards.** The commit pass reprints `Preloading: … [already in
  cache]` for packages already `installed`; the window keeps the later state.
- **`installed` and `removed` are sent only for an action that completed** — a zypper
  action line ending in `done]`, on its own line or a later one when a package's script
  split it; for a Flatpak, only when the update of every scope that listed it exited 0.
- **A Flatpak is `downloading` while Flatpak updates it** (ONEUP-0364), named from the
  numbered table Flatpak prints before a pass, and `downloaded` once the next ref starts
  or the pass ends. Its `downloading` line carries `bytes` of 0, and comes before the
  `PROGRESS` that starts it, because the window counts started apps when it redraws.
- **The window never infers them.** After a step's `STEP_END`, a package that reached
  neither reads "not changed", whatever the step's status.
- **A package can arrive with no `queued` line.** Where the list came from
  `list-updates`, `dup` changes more than it lists; the window adds such a package on its
  first line.

## 5. Changing the contract

**A marker's name and field layout are a contract between the files below.** Changing one
means changing all of them **in the same commit**:

1. the emitters — every call to `oneup/engine/markers.py`'s helpers that builds that
   marker's payload, wherever under `oneup/engine/` it sits. `update_system.sh` is frozen
   at the switch-over and is not converted with them (`docs/design/oneup-2.0.md` §4),
2. the window's parser — the marker's function in `oneup/gui/run.py`'s
   `_MARKER_HANDLERS`, which `handle_marker` calls, and every side-channel
   reader §2 lists for that marker. It was `Updater.handle_marker` in
   `updater.py` until ONEUP-0034; that file is now the shim and holds no parser,
3. `tests/run-tests.sh` — the engine assertions,
4. `tests/gui-smoke.py` — the window assertions.

Then this document, in the same commit.

**Adding a trailing optional field is the cheap change**; the window's functions test
`len(parts) > n` before reading. One reader breaks: `_on_thin_finished` takes
`SNAPSHOTS\|thinned`'s count as the *last* field, so a field appended there must change it. **Reordering or renaming is the expensive one** and needs
a reason better than tidiness.

### 5.1 During 2.0 the contract is frozen

The engine rewrite (ONEUP-0054) shipped with this contract **byte-identical**, English
hint prose included, and was measured against it: gate **G2** compared v1's and v2's marker
streams under identical mocks and required them to be equal.

**One exception, sequenced after the rewrite had passed its gate:** ONEUP-0072 turned every
payload the window renders as its own wording from English prose into stable codes, so the
window can translate them — `docs/specs/ONEUP-0072-marker-codes.md` §3.1 names which. It
landed as one change touching every file §5 lists, plus this document
(`docs/standards/wording-and-translation.md` §5). The two engines' payloads now differ by
design, so G2's harness was retired with it (ONEUP-0072 §7). **The contract is frozen again
for the rest of 2.0.**

**The second exception, approved by the user on 2026-10-12:** ONEUP-0259 added `PKG` (§4.12)
and two trailing fields on `CHECK_ITEM` (§4.6), so the window can show each package's size
and source, and its progress during a run. It landed as one change touching every file §5
lists, plus this document. Nothing else was opened: the contract is frozen again.

**The third exception, approved by the user on 2026-10-23:** ONEUP-0336 added three
`PROGRESS` phases for the `flatpak` key (§4.3), so the window can say which Flatpak pass is
running. It landed as one change touching every file §5 lists, plus this document. Nothing
else was opened: the contract is frozen again.

**The fourth exception, approved by the user on 2026-10-23:** ONEUP-0329 added `basis` on
`CHECK` and `change` on `CHECK_ITEM` (§4.6), so the check can count and list what the
update will really change, and say "at least" where it cannot. It landed as one change
touching every file §5 lists, plus this document. Nothing else was opened: the contract is
frozen again.

**The fifth exception, approved by the user on 2026-10-26:** ONEUP-0335 added `change` on
`PKG` (§4.12), so a run's list shows a removal and a new package as what they are from its
first line. It landed as one change touching every file §5 lists, plus this document.
Nothing else was opened: the contract is frozen again.

**The sixth exception, approved by the user on 2026-11-04:** ONEUP-0363 and ONEUP-0366
added the `finish` and `remove` phases to `PROGRESS` (§4.3), and ONEUP-0364 added
`downloading` and `downloaded` lines for Flatpak apps (§4.12). All three came from the
user's host update of 2026-11-04. It landed as one change touching every file §5 lists,
plus this document. Nothing else was opened: the contract is frozen again.

Never a rewrite and a contract change at once. In the same step, a failing test cannot tell
you which one broke it.

### 5.2 What the codes define

The three questions this section reserved are answered in ONEUP-0072's two specs:
`docs/specs/ONEUP-0072-marker-codes.md` for the engine side and
`docs/specs/ONEUP-0108-window-wording.md` for the window side. §3 states the result.

1. **The shape of a code** — `^[a-z0-9-]+$`: ASCII, no spaces or `|`, never translated and
   never prose. `REBOOT`'s reason is the one field holding several, space-separated.
2. **Where the code→sentence map lives** — in the window, per
   `docs/standards/wording-and-translation.md` §5. **A code with no entry renders as
   something readable**, never as the raw token in a place with room for a sentence and
   never as an empty banner; it is a bug in the window, not in the run.
3. **Who allocates one** — the change that adds the engine branch sending it. A shipped
   code is never reused for a different meaning — the same discipline as a roadmap ID.

## 6. Traps

- **Adding a field in the middle.** Positions are the whole protocol. Append, or rename.
- **Free text that bypasses the emitter.** There is no escaping (§1.1). The emitter's
  guard is what stops a `|` in a name from silently shifting every field after it; a line
  printed some other way has none.
- **A shape check on a code field.** Ordinary lowercase English passes `^[a-z0-9-]+$` word
  by word, so a half-converted space-separated field passes it. Check membership of the
  code set (ONEUP-0072 INV-1).
- **Reading a field without checking it is there.** Markers arrive spliced (§1.2); an
  exception in the read slot drops the rest of the run.
- **Treating `total: 0` as a denominator.** `PROGRESS` and only `PROGRESS`: zero means
  unknown, and dividing by it invents a percentage out of nothing.
- **Confusing `SNAPSHOT` with `SNAPSHOTS`** (§4.5).
- **Assuming a new marker reaches the window.** If it is emitted on a side channel, only
  that channel's reader sees it (§2).
- **Running `sudo` anywhere but the engine's one privileged runner.** Not a protocol rule,
  but it bites here: every privileged call goes through `privilege.sudo`, so each shares the
  one authentication (`docs/standards/security.md` §2.3). In the Bash fallback the same rule
  is `sudo_capture`, never `$(sudo …)`.

## 7. Known drift in the fallback's header comment

The Python engine carries no marker list: `oneup/engine/markers.py` names this document as
the contract (ONEUP-0066). The retained `update_system.sh` still carries an abbreviated
list in its header, frozen at the switch-over, and **these entries are inaccurate**, so a
reader who trusts them writes a wrong parser:

| Entry | The header says | Actually |
| --- | --- | --- |
| step end | `key\|ok\|skip\|fail\|detail` | three fields — `key\|status\|detail`, where `status` is one *of* `ok`/`skip`/`fail` |
| repo warning | `warn\|reason` | three fields — `warn\|duplicate\|urls`, and the window reads the third |
| done | `ok\|errors` | `stopped` is a third value, and the one with a behaviour rule attached (§4.9) |
| reboot | `yes\|no[\|reason]` | `yes[\|reason]` *or* `no` — the reason follows `yes` only (§4.8) |

Left as-is rather than patched: the fallback is frozen at the switch-over, and none of them is a defect in running code. This
document is the authority.

**The fallback's payloads also predate ONEUP-0072.** A step end can carry prose, or an empty
code, where §4.2 expects a badge code; `CHECK_UNKNOWN` and the `REBOOT` reason carry prose
where §4.6 and §4.8 expect codes. Its `hold.state` line 1 is `$$`, the re-exec'd engine,
where §8 expects the `systemd-inhibit` wrapper's pid, so a window never adopts its hold.
A window following a fallback run through `run.state` reads these by this document's rules.
Left as-is for the same reason: the fallback is fixed only where a run from a terminal
meets a defect (ONEUP-0404).

## 8. The four state files — a contract this protocol does *not* cover

`<state>/oneup/run.state`, `stop.request`, `hold.state` and `go.request` — where
`<state>` is `XDG_STATE_HOME` or
`~/.local/state`, see below — are also a contract between the two
halves, and none is a marker: the window **writes** two of them, which nothing in §1 permits.
They are named here because the obvious place to look for "how do the halves agree" is
this file, and finding nothing would suggest there is nothing to agree on.

- **`run.state`** — written by the engine when a run commits, cleared on exit. Carries the
  pid, the log path and the selected steps, so a window opened mid-run can find that run
  and follow its log (`Updater._attach_to_running_engine`). It appears whole or not at
  all, never truncated mid-write (ONEUP-0177). An engine that finds it owned by another
  live engine refuses to run rather than take it over, because the first to exit would
  delete it and leave the other's Stop dead (ONEUP-0145). Both engines' claim and the
  window's delete of a stale record hold `run.state.lock`, an `flock` on a file beside it
  (ONEUP-0394); `docs/specs/ONEUP-0054-python-engine.md` §4.1.1 has the rules.
- **`stop.request`** — created by the *window* to ask for a stop. The engine reads it only
  at safe boundaries (`docs/standards/security.md` §6). A request not newer than `run.state`, or
  with no `run.state` at all, is a leftover and is ignored; so is one dated in the future
  (`docs/specs/ONEUP-0054-python-engine.md` §4.1.1). The exception is a `--hold` wait,
  which writes no `run.state`: there both engines judge it against `hold.state`, and a newer
  one is the window's Cancel.
- **`hold.state`** — written by the engine when a `--size --hold` preview begins waiting
  for a go-ahead, and deleted on every exit from that wait (ONEUP-0044), unless a later
  hold has replaced it. It is written
  whole, never truncated mid-write (ONEUP-0177). Line 2 is the log path, which the
  window reads when it tidies old logs. Line 1 is the pid the window started: the engine's own pid, or, where the
  engine re-exec'd itself under `systemd-inhibit` (ONEUP-0086), the wrapper's: the real
  tool forks its command rather than exec'ing it, so the engine is the wrapper's child
  (ONEUP-0238). Line 1 is how a live hold is told
  from one a `SIGKILL`ed engine left behind, and it is also what stops a second window
  adopting a hold it did not start.
- **`go.request`** — created by the *window* to tell a held engine to proceed, written
  whole so the engine never reads it empty. Line 1 carries a comma-separated step list
  and nothing else, and is the only line the engine reads. A file that was already there
  before the hold was written is a leftover and is ignored, whatever its time says
  (`docs/specs/ONEUP-0044-one-authentication.md` §4.3). **Every key must
  resolve in the engine's `LABEL` map or the whole go-ahead is refused** — stricter than
  `--steps=`, which drops an unknown key with a warning, because this file is an authorisation
  read by a root process rather than a flag a person typed. A refused go-ahead ends the
  hold with `@@DONE@@|errors`, never as a Cancel (ONEUP-0150).

**The marker contract is deliberately untouched by that pair.** An earlier framing of
ONEUP-0044 assumed a new "waiting for your go-ahead" marker; §5.1's freeze forbids one
until the Python rewrite has passed its gate, and it turned out to be unnecessary. A
go-ahead is the same shape as `stop.request` — a file the window creates to ask the
engine for something — so it lands here rather than in §1–§5. What `--hold` does change
is stream **ordering**, which is not field layout: it withholds `run_size`'s own
`@@DONE@@` so a held process still emits exactly one, at its true end. Two — the first
saying `ok` before a single step had run — would break a window that merely *followed*
the run, for which §4.9 makes `DONE` the only verdict there is.

**The layouts only ever grow at the end** (ONEUP-0201, the user, 2026-12-26). A run
outlives its window, so one version's file can meet another version's reader, and copies
already released check no version number. So:

- a line these files have keeps its place and its meaning for good;
- a new line goes after the last one, and a reader ignores lines it does not know;
- a change that cannot be made that way gets a new file name.

Every path is overridable — `ONEUP_RUN_STATE`, `ONEUP_STOP_FILE`, `ONEUP_HOLD_STATE`,
`ONEUP_GO_FILE` — in the **engine only**.

**Where the directory itself is, both halves must agree, and since ONEUP-0059 that is not
`Path.home()`.** Each resolves it from `XDG_STATE_HOME` when that is set to an ABSOLUTE
path, and falls back to `~/.local/state` when it is unset, empty or relative — the engine in
`update_system.sh`'s `ONEUP_STATE_DIR`, the Python engine in `oneup/engine/runstate.py`'s
`_state_home`, the window in `oneup/gui/paths.py`'s `_state_home`.
**Change one side alone and Stop stops working with nothing failing anywhere**: the window
writes `stop.request` where the engine never looks. `tests/gui-smoke.py` asserts both
engines' answers equal the window's over the same three inputs — the Python engine's by
importing its own state module, the Bash fallback's by running its own resolution lines.

The window is still isolated in tests by rewriting `HOME` as well
(`docs/standards/files-and-naming.md` §5), because that is what covers the paths with no
XDG equivalent.

**Their field layout is pinned in `docs/specs/ONEUP-0054-python-engine.md` §4.1.1**, and
nowhere else. It is not part of this protocol — these are files, not markers — but the
Python engine must reproduce the layout exactly or run-following breaks silently, so it had
to be written down somewhere before the rewrite. That subsection is the place; it records
the four lines, which three the window reads, and how each half deletes the files.

## What checks this

| Rule | What catches a breach |
| --- | --- |
| the engine emits each marker | `tests/run-tests.sh`, for every marker (`DISK` since ONEUP-0069); `tests/docs-check.py` fails if any marker loses its scenario |
| the window reacts to each marker | `tests/gui-smoke.py` — that `_MARKER_HANDLERS` holds exactly the markers §3 gives to `handle_marker`, and what the window does with the markers its scenarios feed, which is not the whole table |
| §3's table matches the markers the engine emits | `tests/docs-check.py`, both ways: a marker the engine emits and this table omits, and a marker this table names that the engine never emits. It reads the `marker NAME` **call sites**, not the `@@NAME@@` literals in the engine's header comment — §7 records inaccuracies in that comment, so comparing against it would validate one stale list against another |
| §1.1 a payload contains no `\|` | `tests/run-tests.sh` — a lock holder whose process name carries a `\|` still yields a three-field `HINT` (ONEUP-0072 INV-2). A line printed without the emitter is caught by nobody. The field-layout check (row below) also fails on a stray `\|` in mock-produced text |
| §3 the worded fields hold codes | `tests/run-tests.sh`'s `check_codes`, over one scenario per family — shape for the single-code fields, membership for `REBOOT`'s reason; `tests/gui-smoke.py` for each table's unknown-code fallback |
| §3 each marker keeps its field count | `tests/run-tests.sh`, *every marker keeps its field layout* (ONEUP-0126). It reads every marker line the suite's `run_engine` scenarios produce and checks each against a pinned count, so a field appended to an existing marker fails. `HINT` and `CHECK_UNKNOWN` get a floor, not an exact count. It also fails when a marker in its table is never produced |
| §1.2 a marker read must survive being spliced with stderr | nothing automatic — the three guards are in the window's `_on_step_begin`, `_on_progress` and `_on_refresh`, and nothing checks a fourth has one |
| §5.1 the contract is frozen during 2.0 | nothing automatic |
| §8 a reader ignores lines added at the end | `tests/run-tests.sh` for the engine's readers, `tests/gui-smoke.py` for the window's. That a line keeps its place and meaning: nothing automatic |

**The gap left is in the GUI half.** Both sides' marker names are compared against this
table on every push, but what the window *does* with a marker is asserted only for the
markers `tests/gui-smoke.py` happens to feed it — not the whole table.

## 9. Cold-eyes loop log

The rows are in [`docs/reviews/marker-protocol-loop-log.md`](../reviews/marker-protocol-loop-log.md).
