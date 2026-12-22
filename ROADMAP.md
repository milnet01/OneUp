<!-- ants-roadmap-format: 1 -->
<!-- Generated from the Ants Terminal roadmap store. Edit it with roadmap_log; hand edits are discarded by the next write. -->
<!-- ants-roadmap-id-high-water: ONEUP=587 -->

# OneUp Roadmap

Deferred work, follow-ups, and ideas for OneUp. Shipped items move to
`CHANGELOG.md`; this file tracks what's still open.

## Backlog

- ✅ [ONEUP-0001] **Add `set -uo pipefail` strict mode to update_system.sh.**
  Deferred from the audit: -e must NOT be added (it fights the deliberate `|| ok=false` continue-on-failure design). Add `-uo pipefail` only, after auditing every expansion is `:-`/`:+` guarded (REBOOT, SERVICES, SYS_COUNT, etc.), and run the full tests/run-tests.sh suite to confirm no pipeline regressions.
  **Layman:** Make the update script fail fast on typos/unset variables instead of silently continuing.
  Kind: refactor.
  Source: indie-review-2026-07-21 engine-lane LOW.
  Resolved (2026-07-21): `set -uo pipefail` added to update_system.sh (commit 675cf47). The empty/unknown --steps regression it introduced was fixed under ONEUP-0013 (declare -a RUN_KEYS=()). Full suite green at 34/34.

- ✅ [ONEUP-0002] **Add a CI test gate that runs tests/run-tests.sh before the release build.**
  Only release.yml exists and it builds the AppImage on a v* tag without running the suite. Add a push/PR workflow (or a step before the build job) that runs tests/run-tests.sh. Note the §6 CI-minutes policy when choosing triggers.
  **Layman:** Right now a release can ship without the engine tests ever running in CI.
  Kind: test.
  Source: indie-review-2026-07-21 packaging-lane INFO.
  Resolved (2026-07-21): release.yml now runs tests/run-tests.sh before the AppImage build, and local-CI.sh runs the same suite pre-push.

- ✅ [ONEUP-0003] **Close remaining engine test-coverage gaps from the indie review.**
  Not covered yet: orphans step (autoremove + report-only orphan count); --check performs NO privileged auth (sudo-sentinel test); keep-alive cleanup on SIGINT/SIGTERM leaves no orphan process; needs-rebooting returning a non-102 non-zero (e.g. lock held) must NOT advise reboot; @@INSTALLED@@ field layout pinned positionally by the GUI. (Firmware fail/success, continue-on-failure, empty-steps, and locale were added in the 2026-07-21 audit.)
  **Layman:** A few update behaviours still have no automated test.
  Kind: test.
  Source: indie-review-2026-07-21 engine-lane.
  Resolved (2026-07-21): added three engine tests — (1) --check invokes sudo zero times (sentinel sudo mock exits 99 if called); (2) the sudo keep-alive leaves no orphaned process after a run (before/after `pgrep -xf 'sleep 50'` diff); (3) @@INSTALLED@@ keeps its positional count|yes/no|yes/no layout. Writing (2) surfaced a real orphan leak: cleanup did `kill <subshell>` which orphaned the loop's `sleep 50` (reparented to init ~50s). Fixed by running the keep-alive under setsid in its own process group and tearing it down with `kill -- -PGID`. Red/green verified. Orphans/non-102/firmware/locale/continue-on-fail were already covered by the 2026-07-21 audit. Suite 32→38.

- ✅ [ONEUP-0004] **Refresh the dependencies; chiefly bump CI's Python to 3.14.**
  release.yml pins python-version 3.13 (not 3.14) pending confirmation that PySide6 publishes 3.14 wheels — see docs/standards/dependencies.md ledger. When newer wheels exist, bump and delete the ledger row.
  **Layman:** We're one Python version behind on purpose until the GUI toolkit supports the newest one.
  Kind: chore.
  Source: dependency-standard 2026-07-21.
  Progress (2026-07-26): the premise was checked and is wrong. PySide6
  ships STABLE-ABI wheels (pyside6-6.11.1-cp310-abi3-manylinux_2_34_x86_64.whl,
  requires_python <3.15,>=3.10), so there is no per-version wheel to wait
  for — cp310-abi3 installs on 3.14 today, and manylinux_2_34 is satisfied
  by the ubuntu-22.04 runner (glibc 2.35). Nothing is broken and nothing
  is blocking. The ledger row in docs/standards/dependencies.md has been
  removed (a suspicion is a backlog item, not a documented breakage); this
  bullet is now the sole tracker. The actual one-line bump of
  release.yml's python-version 3.13 -> 3.14 is deferred to the 2.0
  dependency refresh on the v2 branch, because main is frozen at 1.4.0 and
  takes only qualifying bug fixes.
  Resolved (2026-08-19): `release.yml`'s `python-version` reads 3.14 on `v2`
  (commit e6d77b6). `main` stays 3.13 under the freeze; the two converge at the
  2.0.0 merge. oneup-2.0.md §6.3's Complete-when bar is met — the bump is on v2
  and ./local-CI.sh is green against it (engine 289/0, GUI 327/0, bump 12/0).
  Re-verified at the bump rather than recalled, as dependencies.md's snapshot was
  dated 2026-07-26: Python 3.14 is the current stable series (3.14.7); PySide6
  6.11.2 still ships cp310-abi3 wheels at requires_python <3.15,>=3.10, so the
  2026-07-26 sweep's reasoning holds; and actions/checkout v7.0.1,
  actions/setup-python v7.0.0 and softprops/action-gh-release v3.0.2 are all
  still current. The floor is unmoved — coding.md §1 keeps it at 3.13.
  dependencies.md's snapshot row now names both branches.

- ✅ [ONEUP-0005] **Decide refresh-failure semantics for the system step (dup on stale metadata).**
  update_system.sh: when `zypper refresh` fails, `ok=false` but `dup` still runs; a dup that then succeeds is recorded fail with SYS_CHANGED unset, so real changes get no reboot/service advice. Errs on the SAFE side (never a false reboot), hence deferred. Options: abort the step before dup when refresh failed, or evaluate change-detection on the dup exit code independently of the refresh result. Pick one and add a test.
  **Layman:** If the repo refresh fails but the upgrade still installs things, the app currently says the step failed and skips the reboot advice.
  Kind: enhancement.
  Source: indie-review-2026-07-21 loop2 engine-lane LOW.
  Resolved (2026-07-21): chose option (b) — the dup/update transaction's exit code decides step success, not the refresh. refresh is now tracked in a separate refresh_ok; a failed refresh with a successful upgrade records the step ok, keeps SYS_CHANGED/reboot/rollback advice, and emits a non-fatal "upgraded from cached metadata" @@HINT@@. Rejected (a) abort-before-dup: it would deny a working update over a transiently flaky mirror. Red/green: added a refresh-fail-but-dup-succeeds test (4 asserts, red before). Caught + fixed a PIPESTATUS-clobber I introduced (an `ok=true` assignment must sit BEFORE the dup pipe, not between the pipe and the exit-code check) — that had broken the two existing dup-failure tests; suite green at 43/43.

- ✅ [ONEUP-0006] **Add a version-lockstep guard (bump recipe or CI grep) for the six version sites.**
  No .claude/bump.json (the /bump skill expects one) and no CI check that APP_VERSION, spec Version:+%changelog, _service versionformat+revision, metainfo <release>, and CHANGELOG all agree. A forgotten APP_VERSION would make the self-update check nag every user. Add a bump.json recipe with a post-check, or a tiny CI grep asserting all six agree.
  **Layman:** The version number lives in six files that must match; nothing stops one being forgotten on a release.
  Kind: chore.
  Source: indie-review-2026-07-21 loop2 packaging-lane LOW.
  Resolved (2026-07-21): local-CI.sh includes a version-lockstep gate that fails if any of the six version sites disagree (run pre-push via githooks/pre-push).

- ✅ [ONEUP-0007] **Add a headless GUI smoke test (QT_QPA_PLATFORM=offscreen).**
  updater.py has zero automated coverage. Add a test that runs Qt offscreen, constructs Updater(), and feeds representative @@MARKER@@ lines through handle_marker (STEP_BEGIN/STEP_END/CHECK/INSTALLED/REBOOT/SERVICES/DISK/REPO/HINT + a malformed line) asserting no exception and expected state (badges, banners). Wire into local-CI.sh.
  **Layman:** Automatically catch crashes in the app window that the current checks can't see.
  Kind: test.
  Source: suggestion 2026-07-21.
  Resolved (2026-07-21): added tests/gui-smoke.py — constructs Updater() under QT_QPA_PLATFORM=offscreen and drives handle_line/handle_marker/on_finished with representative marker sequences (STEP_BEGIN/STEP_END across ok/skip/fail, CHECK, INSTALLED, SNAPSHOT, SERVICES, REBOOT, DISK, a malformed '@@ diff' line, plain log). Asserts row badges, the reboot/services/rollback/retry banner logic, and the --check summary path; 23 checks. Hermetic (HOME/XDG redirected to a tempdir so save_last_run can't touch real state); exits 77 = skip when PySide6 is absent. Wired into local-CI.sh (skip-aware) and .github/workflows/release.yml (installs PySide6 + Qt offscreen libs; exit 77 tolerated, a real failure blocks the tag).

- ✅ [ONEUP-0008] **Show per-step timing and what changed on each task row.**
  The engine already tracks SECS per step and the package count. Surface e.g. 'took 42s · 3 packages' on the row or an expandable detail, so a run reads more clearly. Consider a marker or reuse STEP_END detail + a TIMING marker.
  **Layman:** See how long each task took and a bit more detail about what it did.
  Kind: ux.
  Source: suggestion 2026-07-21.
  Resolved (2026-07-21): engine emits a new additive @@TIMING@@|key|seconds marker from end_step (SECS was already tracked; STEP_END's status|detail contract untouched). GUI TaskRow keeps outcome and timing apart (_badge_text/_timing, re-rendered together as "3 installed · 42s") so a duplicate/spliced marker can't stack; handle_marker gained a TIMING branch and a _format_duration helper (<1s / 42s / 1m 5s). Tests: engine asserts @@TIMING@@|system|<n>; GUI asserts the combined badge + _format_duration. Marker documented in update_system.sh header + CLAUDE.md list. Engine 38→39, GUI 26→29.

- ✅ [ONEUP-0009] **Add an About dialog (version, license, GitHub/OBS links, check-for-update).**
  Now that the version is shown, add a small About dialog reachable from the header — APP_VERSION, MIT licence, links to the GitHub repo + OBS package, and a manual 'check for updates' button (reuses _check_app_update).
  **Layman:** A small 'About OneUp' window with the version, licence and links.
  Kind: feature.
  Source: suggestion 2026-07-21.
  Resolved (2026-07-21): added an "About" GhostBtn to the header opening show_about() — a QMessageBox with the icon, APP_NAME + version, MIT licence, clickable GitHub + OBS links (openExternalLinks), and a "Check for updates" button. Reuses _check_app_update, now with a manual flag: the manual path reports the result either way (up-to-date / newer available / couldn't reach GitHub) while the automatic startup check stays silent unless a newer release exists. gui-smoke.py opens+auto-dismisses the modal (QTimer) to prove it doesn't crash; 26 checks.

- ✅ [ONEUP-0010] **Fire a desktop notification when a manual (foreground) run finishes.**
  Today only the weekly --check notifies. On on_finished, send a notify-send summary (done / N installed / errors) so a foreground run you walked away from still tells you when it's done.
  **Layman:** Get a notification when an update you started finishes, in case you tabbed away.
  Kind: enhancement.
  Source: suggestion 2026-07-21.
  Resolved (2026-07-21): added Updater._notify_when_away(), fired from both branches of on_finished (real run: "All done — …" / "Finished — some steps had errors", critical urgency on error; --check: availability summary). Gated on `not self.isActiveWindow()` so it only pops when you've switched away, and best-effort (skipped if notify-send is absent, like the engine). gui-smoke.py grew a mock notify-send on PATH and asserts a finished run notifies (24 checks).

- ✅ [ONEUP-0011] **Add openSUSE Leap as an OBS build target.**
  OneUp supports Leap (engine uses `zypper update` on Leap). Add openSUSE_Leap_15.6 under the project's Repositories in the OBS web UI so Leap users can `zypper install oneup`. Update packaging/obs/README.md + README install repo URL note.
  **Layman:** Publish the zypper package for Leap users too, not just Tumbleweed.
  Kind: package.
  Source: suggestion 2026-07-21.
  Resolved (2026-07-21): repo + docs side complete. OneUp already supports Leap at runtime (engine runs `zypper update` on Leap vs `dup` on Tumbleweed) and the RPM is noarch, so serving Leap is only adding the openSUSE_Leap_15.6 build target in the OBS web UI (documented click-path in packaging/obs/README.md). Documented the one real caveat: the RPM Requires python3-pyside6, which is in Tumbleweed's repos but may be older/absent on Leap — verify with `zypper info python3-pyside6`, and steer Leap users to the self-contained AppImage if the RPM dep is unsatisfiable. The build-target add itself is the user's OBS click.

- ✅ [ONEUP-0012] **Wire up the fully hands-off OBS rebuild (token + webhook / SCM-CI).**
  Set up OBS's GitHub token + webhook (or .obs/workflows.yml) so a pushed tag triggers a rebuild from the git checkout, removing release.sh's osc step and the manual _service re-upload. One-time OBS account setup (token + repo webhook); needs building from git rather than an uploaded _service. See packaging/obs/README.md 'fully hands-off' note.
  **Layman:** Make OBS rebuild the package on its own whenever a new version tag is pushed — no local osc, no re-upload.
  Kind: enhancement.
  Source: suggestion 2026-07-21.
  Progress (2026-07-21): scaffolded + documented, awaiting user OBS activation. Added .obs/workflows.yml (a rebuild_on_tag workflow firing trigger_services on tag_push; inert until wired) and a concrete token+webhook setup section in packaging/obs/README.md. Honest framing recorded: release.sh ALREADY retriggers the OBS rebuild via osc, so the webhook only adds value for a bare `git push --tags` that bypasses release.sh — and even then, trigger_services rebuilds whatever _service pins as <revision>, so true hands-off for arbitrary tags needs converting the OBS package to build directly from the git ref (SCM-linked model), a bigger one-time restructure. Left planned: needs the user's OBS workflow token + GitHub webhook + a verification tag push (can't be tested from here).
  Resolved (2026-07-21): user activated it. OBS workflow token created (home:milnet, id 11691, type workflow, path .obs/workflows.yml) with an SCM Token = a GitHub public_repo PAT; GitHub webhook added (payload = the token trigger URL https://build.opensuse.org/trigger/workflow?id=11691, secret = the OBS token secret, event = push) and its ping delivered green. Corrected packaging/obs/README.md to the verified flow — my earlier draft guessed at the SCM-Token-is-a-GitHub-PAT step and the trigger-URL/secret mechanics. Standing caveat unchanged: trigger_services rebuilds whatever _service pins as <revision>, so NEW versions still go via release.sh (which updates the revision + rebuilds); the webhook is a redundant poke for the common path and a handy manual rebuild trigger.

- ✅ [ONEUP-0013] **Fix set -uo pipefail regression on the empty/unknown --steps path.**
  After adding `set -uo pipefail` (ONEUP-0001, commit 675cf47), `update_system.sh --steps=` (or an all-unknown list) exits 1 on an unset variable BEFORE the intended `exit 2` guard, so the 'No valid update steps selected' message is suppressed. The empty-steps test only asserts a non-zero exit, so it masked the change (exit 1 still passes). FIX: find the empty-RUN_KEYS/unbound expansion (likely an empty-array reference under -u between building RUN_KEYS and the TOTAL==0 guard), and TIGHTEN tests/run-tests.sh to assert exit code == 2 AND the 'No valid' message, for both --steps= and --steps=bogus. Reproduce: `bash update_system.sh --steps= --log=/tmp/x.log; echo $?` -> currently 1, want 2 with the message. Verify normal runs still 32/32.
  **Layman:** A mistyped or empty --steps now fails less helpfully than intended.
  Kind: fix.
  Source: in-session-2026-07-21 (self-caught after ONEUP-0001, commit 675cf47).
  Resolved (2026-07-21): root cause was `declare -a RUN_KEYS` (no =()) — under `set -u` an array declared but never assigned counts as unset, so ${#RUN_KEYS[@]} aborted with exit 1 before the TOTAL==0 guard. Fixed with `declare -a RUN_KEYS=()`. Tightened tests/run-tests.sh to assert exit == 2 AND the 'No valid update steps selected' message for both --steps= and --steps=bogus (was -ne 0, which masked the exit-1 regression). Red/green verified: 4 assertions fail without the fix, 34/34 pass with it.

- ✅ [ONEUP-0014] **Name the duplicate repository in the pre-flight warning.**
  The engine already computes the duplicate URL(s) ($dupe) but the @@REPO@@ marker only carries a generic "duplicate" flag, so the GUI banner can't name the culprit and "Show details" merely expands the full run log (the URL is printed at the top, during pre-flight, and scrolled off). Pass the URL(s) through the marker (@@REPO@@|warn|duplicate|<urls>) and show them in the banner with the removerepo hint.
  **Layman:** When OneUp warns about a duplicate repo, it should say which one — right now "Show details" just shows the log and you can't tell what to fix.
  Kind: enhancement.
  Source: user-report-2026-07-21 (screenshot: generic warning, Show details unhelpful).
  Resolved (2026-07-21): engine flattens the computed duplicate URL(s) and passes them through the marker (@@REPO@@|warn|duplicate|<space-joined urls>); the GUI banner now reads "Duplicate repository URL(s): <url> — remove the extra with 'sudo zypper removerepo <alias>'." instead of a generic message. Tests: engine asserts the marker carries the URL; GUI asserts the banner names the URL + the removerepo hint. Engine 43→44, GUI 29→31.

- ✅ [ONEUP-0015] **Fix a duplicate repository from the app, not just name it.**
  Engine identifies, per duplicated URL, the redundant alias(es) to remove (keep one, prefer an enabled copy) and passes them in the marker (@@REPO@@|warn|duplicate|<urls>|<removable-aliases>). GUI turns the warn-banner button into 'Fix it…' for a repo duplicate: a confirm dialog naming the exact aliases, then pkexec zypper removerepo (alias-validated, mirrors the rollback/service guards). Reversible + confirmed.
  **Layman:** The duplicate-repo warning should have a button that removes the redundant repo for you (after confirming), instead of only telling you to run a command.
  Kind: feature.
  Source: user-request-2026-07-21 (follow-up to ONEUP-0014: 'tell me how to resolve it too or fix it via the app').
  Resolved (2026-07-21): scope grew (user follow-up) from a one-off "fix duplicate" button to a full Repositories manager. Added read_repos()/_parse_repos() (read-only `zypper lr -u`, LC_ALL=C) and RepoManagerDialog — a scrollable list with reused ToggleSwitch on/off per repo, ⚠ + a Remove action only on repos whose URL duplicates another's. Changes apply together via one validated pkexec call (_build_apply_command: modifyrepo --disable/--enable + removerepo; returns [] for no-change, None for an unsafe alias so it never reaches the root shell — mirrors the rollback/service-name guards). Reached from a new header "Repositories" button and from the duplicate-repo warning banner (its button becomes "Manage repositories…"). Tests: 14 GUI checks (parse, duplicate flag, apply-command incl. no-change/unsafe cases, banner dispatch). Superseded the narrower ONEUP-0014 "Fix it" idea. GUI 31→43.

- ✅ [ONEUP-0016] **Polish the Repositories manager: wider, remembers size, centered popups, per-repo descriptions.**
  Widened the dialog (min 720, default 780x560) so repo URLs aren't clipped; it now remembers its size across opens (repos_geometry in QSettings, saved in done()). Both the About and Repositories popups open centered over the main window (RepoManagerDialog.showEvent centres over parent; show_about centres the QMessageBox via QTimer + Updater._center_child). Added _repo_purpose(): a plain-English one-liner per repo derived from alias/name/URL patterns (debug/source/non-oss/update/oss/packman/nvidia/chrome/OBS-community/…), shown as a description line in each row. Tests +6 (GUI 43→49).
  **Layman:** Follow-up tweaks to the Repositories popup so it's easier to read and use.
  Kind: ux.
  Source: user-request-2026-07-21 (follow-ups to ONEUP-0015).

- ✅ [ONEUP-0017] **Preview what will change (package list + download size) before running.**
  Extend the read-only Check pass to parse `zypper dup --dry-run` (and flatpak/fwupd equivalents) and surface the package list, version deltas and total download size in an expandable panel per task. Reuses the existing CHECK marker plumbing.
  **Layman:** Before you hit Update, see the actual packages that will change (old to new version) and the total download size, not just a count.
  Kind: feature.
  Source: user-request-2026-07-21.
  Resolved (2026-07-21): --check now emits @@CHECK_ITEM@@ per changed package (name, old→new version), shown in an expandable per-task panel; system row has an on-demand "Show download size" link that runs the new --size=system engine mode (authenticates, parses zypper dup --dry-run). Rootless list stays password-free.

- ✅ [ONEUP-0018] **Add a system-tray icon that goes 'ready' when updates are waiting.**
  QSystemTrayIcon reflecting the weekly background check result; right-click menu to run now / open the window / dismiss. Tolerate desktops without a tray.
  **Layman:** A small icon near the clock that quietly turns amber when updates are waiting, with right-click run/launch, instead of relying on catching a weekly popup.
  Kind: feature.
  Source: user-request-2026-07-21.
  Resolved (2026-07-23): shipped. Optional system-tray icon that turns amber when updates are waiting, with a Check now / Update now / Open OneUp / Quit right-click menu and an opt-in "Start at boot". The tray runs its OWN independent read-only --check every ~6h (silent — no --notify), superseding this bullet's "reflect the weekly check result" gloss and its "dismiss" menu wording. All in updater.py (no engine/marker change); a single _ensure_tray() owns all resident setup (icon, single-instance QLocalServer, check timer, quit-behaviour). Built via a 4-loop cold-eyes spec (docs/specs/ONEUP-0018-system-tray-icon.md), a 7-task subagent-driven TDD plan (docs/plans/ONEUP-0018-system-tray-icon.md) with per-task reviews, and a final whole-branch review whose one Important finding (an unparented QMenu that could be garbage-collected) was fixed. local-CI green: engine 75/0, gui-smoke 120/0.

- ✅ [ONEUP-0019] **Call out kernel and graphics-driver updates by name in the reboot advice.**
  Detect kernel / DKMS / graphics-driver packages in the installed set and pass a reason string through the REBOOT/INSTALLED marker so the banner can name them.
  **Layman:** When a reboot is advised, say why in plain English - e.g. a new kernel and your NVIDIA driver were installed - instead of a generic 'reboot advised'.
  Kind: enhancement.
  Source: user-request-2026-07-21.
  Resolved (2026-07-24): engine scans the system transaction log for kernel (kernel-default/preempt/…), graphics-driver (NVIDIA, Mesa, xf86-video-, libvulkan/libdrm) and DKMS/KMP module names and builds a plain-English reason phrase (reboot_reason_from_log). It rides through a new optional third field on the marker — @@REBOOT@@|yes|<reason> — with the no-reboot marker left byte-identical (@@REBOOT@@|no). The GUI names it in the reboot banner (NVIDIA casing preserved), falling back to the generic wording when absent. Reason is read while $SYS_LOG still exists (it is rm'd before the reboot check) and only ever NAMES a reboot the engine already earned — never invents one. Firmware-triggered reboots now surface their existing "firmware was updated" reason for free. Marker doc updated in CLAUDE.md; engine + GUI-smoke regression tests added (108 + 145 green), incl. an honesty guard that a reason-less 102 reboot does NOT falsely name a kernel.

- ✅ [ONEUP-0020] **Let the user pick which snapshot to roll back to, not just the last one.**
  Enumerate recent Snapper snapshots (snapper list) in a dialog; roll back to the chosen one. Builds on the existing rollback path.
  **Layman:** List recent restore points with dates so you can undo a problem that started two updates ago, not only the most recent run.
  Kind: feature.
  Source: user-request-2026-07-21.
  Resolved (2026-07-24): engine emits up to the 12 newest restore points as @@SNAPSHOT_ITEM@@|id|date|description (machine-readable CSV `snapper list`, skipping snapshot 0), alongside the existing pre-update @@SNAPSHOT@@. The GUI captures them into Updater._snapshots and Updater.rollback now opens RollbackDialog — a QListWidget picker (newest-first, pre-update snapshot pre-selected) — then confirms and runs `pkexec snapper rollback <chosen> && systemctl reboot`. The chosen id is re-validated as a bare number before it reaches the root shell. Falls back to the single pre-update snapshot when no items were enumerated (older engine / listing failed). Tests: run-tests.sh asserts the SNAPSHOT_ITEM emission + snapshot-0 skip; gui-smoke.py asserts capture, non-numeric-id drop, newest-first ordering, pre-select, and selected_id. Marker documented in update_system.sh header + CLAUDE.md. local-CI green (117 engine / 175 gui).

- ✅ [ONEUP-0021] **Warn when Btrfs snapshots are eating the disk, and offer to thin them.**
  Measure /.snapshots usage in the pre-flight/DISK check; when high, surface a HINT and offer a guarded snapper cleanup. Extends the existing disk-space warning.
  **Layman:** Snapshots quietly fill the disk on Tumbleweed; warn when they are using a lot of space and offer a one-click cleanup - like the existing low-disk warning.
  Kind: feature.
  Source: user-request-2026-07-21.
  Resolved (2026-07-24): engine pre-flight now counts Btrfs snapshots (root, after the low-disk check) and emits @@SNAPSHOTS@@|warn|count once >= SNAP_WARN_COUNT (25). Count is the honest signal — CoW extent-sharing makes a byte figure overcount and per-snapshot quotas are usually off. New --thin-snapshots engine action runs snapper's own guarded cleanup (number/timeline — retention-policy only, never a hand-pick), reports @@SNAPSHOTS@@|thinned|removed via before/after count. GUI: warn banner retargets its button to "Thin snapshots…", which after a confirmation runs the engine as a dedicated privileged process (_thin_snapshots/_on_thin_finished), guarded against firing mid-run (_run_active). Tests: 5 new engine cases (warn >=25, no-warn below threshold, cleanup invoked, thinned count, zero-removed no-false-claim) + 5 gui-smoke assertions. local-CI green (engine 114, gui-smoke 170, lint/validate/lockstep).

- ✅ [ONEUP-0022] **Add an optional unattended (scheduled full-update) mode, off by default.**
  Systemd timer that runs the engine (not just --check) on a schedule, reusing the snapshot/rollback safety. Off by default; opt-in from the GUI alongside the weekly-check toggle.
  **Layman:** A true set-and-forget option: run the whole update on a schedule with the existing snapshot + rollback safety net, for people who never want to think about it.
  Kind: feature.
  Source: user-request-2026-07-21.
  Resolved (2026-07-23): weekly unattended full-update timer (oneup-update.{service,timer}, OnCalendar=weekly, Persistent=true), off by default, gated on ONEUP-0023 passwordless. Engine skips the interactive sudo -v bootstrap when the drop-in is active and notifies with the outcome at the end of a full run; GUI groups the three background toggles (weekly check, passwordless, automatic updates) behind a Settings popup and couples auto-update on/off to passwordless via a single async-settle install gate (timer can never be enabled while passwordless is off). Built subagent-driven from docs/plans/ONEUP-0022-unattended-updates.md; per-task + opus whole-branch review clean. Local CI green (75 engine + 81 GUI). Not yet released (separate bump).

- ✅ [ONEUP-0023] **Add an opt-in "remember my authorization" mode (no password stored).**
  Deliberately does NOT store the sudo password (encrypting a password the app must itself decrypt is obfuscation, not security, and a stored root password breaks OneUp's 'GUI never touches root' design). Instead install a scoped, revocable sudoers drop-in (/etc/sudoers.d/oneup) that lets the user run OneUp's update commands (zypper, snapper, systemctl stop packagekit) without a password. Toggle on = install the drop-in (validated with visudo -c) after one authenticating prompt; toggle off = remove it. This is also the mechanism the unattended-updates mode (ONEUP-0022) needs. Consider session-only vs permanent scoping.
  **Layman:** An opt-in setting so OneUp stops asking for your password every time - the operating system remembers the decision, not the password. Off by default; leave it off and it prompts as it does now. Turn it off to revoke instantly.
  Kind: feature.
  Source: user-request-2026-07-21.
  Design decided (2026-07-21): mechanism = scoped, revocable sudoers drop-in (NOT password storage, NOT keyring). Duration = "Always" only — dropped the session-only sub-option (sudoers is persistent). Single opt-in toggle: on = install /etc/sudoers.d/oneup (validate with `visudo -c` before moving into place), off = delete it (instant revoke). Present with an explicit warning that this ≈ passwordless root for OneUp's update commands (zypper can run arbitrary root code; env can launch anything) — scoped to the union of binaries only: zypper, snapper, `systemctl stop packagekit`, flatpak, and `env LC_ALL=C zypper` (the engine forces the locale via `sudo env`, so the rule must cover that exact form). Never store the password. Build steps: engine gains --grant-auth / --revoke-auth / --auth-status actions (grant needs one authenticating prompt); GUI Settings toggle drives them + shows the warning; tests assert the drop-in content is visudo-valid and revoke removes it. Enables unattended updates (ONEUP-0022).
  Resolved (2026-07-21): implemented as designed. Engine gained --grant-auth / --revoke-auth / --auth-status (update_system.sh): grant builds a scoped sudoers drop-in from command -v real paths (zypper any-args, snapper, flatpak, `systemctl stop packagekit`, and the `env LC_ALL=C zypper *` wrapper the engine uses), validates it with `visudo -cf` before install -m0440, and stores NO password; revoke deletes it (instant); status probes with `sudo -k -n zypper --version` (cache-immune) and emits @@AUTH@@|on/off. AUTH_FILE overridable via $ONEUP_AUTH_FILE for hermetic tests. GUI: a "Passwordless" header toggle (updater.py) that shows an explicit ≈passwordless-root warning before granting, drives the engine actions, and re-probes real state on finish (a cancelled prompt reverts the switch). Window min-width raised 560→720 so the 5th header control doesn't crowd the title. Tests: 60 engine (grant is visudo-valid incl. real-visudo check, revoke removes the file, status can't be fooled by a cached credential) + 54 GUI smoke. Marker contract, CLAUDE.md, CHANGELOG [Unreleased] updated. local-CI green.

- ✅ [ONEUP-0024] **Cap or roll the tray-check log files so a long resident session doesn't accumulate them.**
  Each _tray_check() writes LOG_DIR/<stamp>.traycheck.log; a resident tray runs ~4/day indefinitely, so the files accumulate. Flagged Minor (acceptable-for-merge) by the ONEUP-0018 final whole-branch review. Fix: point the tray check at a single rolling traycheck.log (overwrite each run) — its output is silent/not user-facing, so no history is lost.
  **Layman:** When the tray runs for weeks, each background check leaves a small log file; reuse one rolling log instead of piling up new ones.
  Kind: enhancement.
  Source: final-review-2026-07-23 ONEUP-0018.
  Resolved (2026-07-24): _tray_check now writes one rolling LOG_DIR/traycheck.log via the new _traycheck_log() helper, which mkdir's and truncates the file each run. The engine's `tee -a` resumes from the truncated file, so reusing the fixed name still overwrites (silent output, no history lost) — a resident tray no longer piles up a timestamped file ~4x/day. Regression test added in tests/gui-smoke.py (4b): asserts one fixed filename and truncation-each-run. local-CI green (engine 108, gui-smoke 147).

- ✅ [ONEUP-0025] **Survive a single broken software source instead of failing the whole update.**
  Context-aware: a manual run offers "Skip <source> & update the rest" in the warn banner; an unattended run (weekly/tray) auto-skips the culprit, finishes, and notifies. Never weakens the signature check — the source is temporarily disabled via zypper's on/off switch and always re-enabled (trap-restored). Safety cap: refuse to silently skip more than a couple of sources at once. New engine flag --skip-repo=<alias> (repeatable) + an unattended auto-skip mode + markers @@REPO_SKIPPED@@|alias|reason and @@REMEDY@@|skip-repo|alias. Keeps the existing import-keys remedy for a genuinely expired key. Alias validated before it reaches the privileged zypper modifyrepo call.
  **Layman:** When one repository (e.g. Google Chrome) serves a bad signature or is unreachable, OneUp now sets just that source aside, updates everything else, and retries it next time — instead of the whole update failing.
  Kind: feature.
  Source: user-request-2026-07-23.
  Spec written (docs/specs/ONEUP-0025-repo-resilience.md) and cold-eyes converged in 2 loops (loop 1: 3 HIGH / 2 MED / 3 LOW fixed — alias-regex divergence, false _launch call-site, lr-parse claim, reason-enum derivation, REPO_SKIPPED routing; loop 2: polish only, all citations verified accurate). Ready to implement on branch anthony/ONEUP-0025-repo-resilience.
  Resolved (2026-07-23): shipped via subagent-driven development (6 TDD tasks) on branch anthony/ONEUP-0025-repo-resilience, merged to main (ff). Engine: --skip-repo=<alias> (disable→full dup→trap-restore, alias-validated fail-closed), --auto-skip-repos (probe failing repos individually, classify reason, skip up to MAX_SKIP_REPOS=2, retry on the healthy set), markers @@REPO_SKIPPED@@|alias|reason + @@REMEDY@@|skip-repo|alias; never --no-gpg-checks; happy path unchanged. GUI: _launch skip_repos, _headless_update passes --auto-skip-repos (unattended auto-skip), a "Skip <source> & update the rest" banner action (+ genuine 2nd button when an expired-key import remedy is also armed). Spec cold-eyes converged (2 loops). Whole-branch opus review caught 2 Important engine↔GUI integration bugs — metadata-source failure showed no skip banner (banner gated on HINT); multiple broken repos overwrote a scalar remedy — both fixed (commit 536343c) with regression tests. Final: engine 99/0, gui-smoke 142/0, local-CI green. CHANGELOG [Unreleased] carries the entry; no version bump (batched into the next release).

- ✅ [ONEUP-0026] **Adopt a popup/dialog standard: theme-matched and always centered on the app.**
  Write a short standard (docs/standards/) covering OneUp dialogs: (1) inherit the app palette so light/dark matches the main window; (2) always open centered over the parent window via the existing _center_child / showEvent-centring helper. Then bring the outlier into line: the signing-key import confirmation (a QMessageBox) currently opens at the compositor's default spot, not centered — route it through the same centring helper the About/Repositories popups use. Audit all dialogs for both properties. Reuses ONEUP-0016's _center_child machinery; no new mechanism.
  **Layman:** Make every popup window look and behave consistently — matching the app's light/dark theme and always opening centered over the main window. Right now the About and Repositories popups center correctly, but the signing-key warning doesn't.
  Kind: doc.
  Source: user-request-2026-07-23.
  Resolved (2026-07-24): Wrote docs/standards/dialogs.md (merged into
  docs/standards/ui-and-accessibility.md §6 on 2026-07-26, ONEUP-0057) codifying the two popup properties (theme-matched via the app-wide QSS inherited by all children; centered via the showEvent override for QDialog subclasses and QTimer.singleShot(0, _center_child) for hand-built QMessageBoxes). Audited all dialogs: RepoManagerDialog/SettingsDialog centre via showEvent; show_about already centred. Fixed the two outliers that built a QMessageBox and exec'd it without centring — _confirm_key_import (the named signing-key box) and _confirm_passwordless — by routing both through _center_child exactly as show_about does. Theme-matching needed no work: apply_theme() sets the stylesheet app-wide and re-applies on colorSchemeChanged, so every child popup inherits it. Static convenience QMessageBox.* calls left as-is (parent-relative default, documented as acceptable for transient notices). local-CI green (108 engine + 165 GUI smoke tests).

- ✅ [ONEUP-0027] **Offer additional themes beyond following the system light/dark scheme.**
  Today OneUp follows the desktop light/dark palette and switches live. This item adds a small set of selectable themes (a Settings picker) layered on that. Should coordinate with ONEUP-0026 (dialog standard) so any new theme applies consistently across the main window AND all popups/dialogs. Design open: how many themes, whether "Follow system" stays the default, and where the picker lives.
  **Layman:** Let people choose from a few built-in colour themes for OneUp, instead of only matching the desktop's light or dark setting.
  Kind: feature.
  Source: user-request-2026-07-23.
  Confirmed by the user (2026-07-26): themes are REQUIRED for 2.0, not
  optional — the item's place in the release is settled and it appears in
  docs/design/oneup-2.0.md section 1. The three design questions in the
  bullet above (how many themes, whether "Follow system" stays the
  default, where the picker lives) are still open and are asked together
  when the spec is written (ONEUP-0057 plan, Task 15). Every theme must
  satisfy the contrast and colour-never-alone rules from ONEUP-0028; a
  theme that cannot is not shipped.
  Measured (2026-07-26, gotcha sweep): the theme machinery does not reach
  every colour. 116 hex literals live in updater.py; most sit inside the
  _QSS Template (254-394, 451) and so follow build_theme(), but ten do
  not and a new theme cannot touch them: GREEN/RED (222-223),
  TRAY_ATTENTION_COLOR (141), and seven QColor() calls inside paintEvent
  overrides — the ToggleSwitch painter (691, 719, 722, 725) and the tray
  icon painter (2072, 2078, 2090). Painted widgets bypass QSS entirely,
  so the switch and tray badge would keep their current colours under
  every new theme. The spec (ONEUP-0057 plan, Task 15) must therefore
  define theme tokens the painters read, not only QSS variables, and the
  per-theme WCAG-AA contrast check must cover the painted surfaces too —
  they are exactly the ones carrying state meaning.
  Spec written (2026-07-27): docs/specs/ONEUP-0027-themes.md, Status
  Reviewed after four cold-eyes loops (9 findings, then 9, 3, 1). The three
  open design questions are answered by the user: eight themes to start,
  "Follow system" stays the default, the picker lives in Settings. A named
  theme is one fixed palette, so choosing one is choosing not to follow the
  desktop; the two shipped palettes are two of the eight.
  Measured while writing the check ui-and-accessibility.md section 7 asks
  this item for: nine pairs fail today, not one. The worst is the switch's
  white state shape at 2.10:1 against its own green track - that shape is
  the colour-blind cue, so the weakest thing on screen is the one carrying
  meaning. Also light lastrun 3.07:1, light amber 3.87:1, and the ghost
  button's border at 1.62:1.
  The gotcha-sweep note above undercounted: ten literals sit in the two
  painters, and THIRTY MORE inside the _QSS template itself, twelve
  distinct, including #4aa3ff written out in eight places. Substitution
  does not touch them, so a theme could set the accent and leave the Run
  button azure. Every one becomes a token.
  Two ordering facts the spec depends on: ONEUP-0034 creates
  oneup/gui/theme.py, and ONEUP-0076 lands BEFORE this item, so the focus
  measurement is inherited rather than built here.
  Gate re-run (2026-08-24) before implementation, because ONEUP-0064 and
  ONEUP-0076 shipped on 2026-08-21 and spec_query mode:"gate_drift" reported the
  spec stale against its 2026-07-27 stamp. review-contract, genre spec, 3 cold
  lanes per loop, 2 loops (the spec cap). Loop 5: Q1 7 · Q2 1 · Q3 3 · Q4 0, 11
  verified. Loop 6: Q1 3 · Q2 3 · Q3 3 · Q4 1, 10 verified. 21 verified, 0
  dismissed, all fixed. Calm cap — 3 of loop 6's 10 were loop 5's collateral.
  Status stays Reviewed; implementation is unblocked.

  The finding with teeth, found independently by all three lanes: §4.3 claimed
  GREEN/RED had one call site. ONEUP-0076's focus derivation reads them too, so an
  implementer would have moved the tracks into the palette, repointed paintEvent,
  and left the FOCUSED switch deriving its colour from a green no theme paints —
  with INV-12 staying green throughout, since the derivation still clears 3:1
  against whatever it started from.

  Two deliverables turned out already built: _QSS has carried the QDialog
  background rule since 0064 (§8's "one code change that is not a theme" is
  deleted), and half the contrast check exists — contrast(), composite() and
  focus_report() in theme.py, driven from gui-smoke — so §2's "the check does not
  exist" invited a second WCAG implementation.

  Loop 6 settled the coverage universe: 53 keys reach _QSS (29 authored + 3
  injected gradients + 15 derived focus + 6 font metrics), so INV-4 covers the 47
  colours and INV-1 keeps the authored set. Previously INV-4 could never fire on
  the 18 derived tokens. Also added INV-13: a theme whose focus pair cannot be
  derived falls back to Follow system, keeps the stored id, and says so — the
  branch had no invariant and nothing else can reach it.
  Started 2026-08-24, after the re-gate. Build order is the spec's own: the check
  lands and passes against the two shipped palettes before the first new palette
  is authored (§7).
  Resolved (2026-08-24). Eight themes, a picker in Settings, and a whole-palette
  contrast check that gates every one of them. Built in five stages, each with its
  own green gate: tokenise (byte-identical stylesheet, proved by comparison), the
  check, the eight themes, the picker and fallback, then INV-5's gate and the docs.

  The check earned its place on the first run by finding three failing pairs no
  section had listed — the Run button's white label at 2.63:1 on its own fill, the
  Restart button's at 3.06:1, and the tray badge at 1.79:1 on a light window. §2
  had measured the accent gradient against `win` and never the LABEL against the
  gradient. All three fixed rather than excepted, decided with the user: both
  button fills darken at their top stop only, since both bottom stops cleared.

  §4.8's "fixed by tokenising" worked exactly as written: the white bar-and-circle
  stays white and the TRACK moved, per palette — #26a95e dark, #239b56 light, from
  one shared #2ecc71. Light needed a darker green than dark did, which is the whole
  argument for the token.

  Two defects the invariants caught in my own work. INV-8 found that the six new
  palettes had all kept one tray badge, because they were generated by tinting
  surfaces only — a theme that cannot recolour the badge makes the "tray stays in
  the old palette" failure undetectable. And INV-5's grep gate was written with \b,
  which awk's ERE does not support, so its Qt.white branch matched nothing while
  the gate looked complete and tested two of its three cases; found by seeding a
  literal and running it, which is CLAUDE.md §6's shape-check trap in a second
  place.

  Measured at close: 8 themes x 52 reference keys, 0 missing and 0 extra; 3656
  focus pairs clearing their floors; every pair in the table passing base and
  overlay, dark and light; 0 colour tokens uncovered; 0 colour literals outside a
  palette. run-tests.sh 305/0, gui-smoke.py 442/0 (was 385 before this item),
  docs-check.py 20896/0.

  Spec Status: Implemented, with §10a recording what the build proved.

- ✅ [ONEUP-0028] **Make OneUp usable for blind, partially-sighted, and colour-blind users.**
  Cover the three groups: (1) blind — full screen-reader (Orca/AT-SPI) support: accessible names/roles on every control, the live log and progress announced, focus order sane, no unlabelled icon-only buttons; (2) partially sighted — scalable/large text, honour the desktop font scale, a high-contrast option, keyboard operability throughout; (3) colour-blind — never signal state by colour alone (the amber tray icon, red/green step badges) — pair every colour cue with text/shape/icon. Coordinates with ONEUP-0026 (dialog standard) and ONEUP-0027 (themes: any theme must keep WCAG-AA contrast). Likely warrants its own spec + an audit pass with Orca.
  **Layman:** Design OneUp so people who can't see well — or at all — can still use it: screen-reader support, large/scalable text and high-contrast options, and never relying on colour alone to convey status.
  Kind: accessibility.
  Source: user-request-2026-07-23.
  Progress (2026-07-25): spec drafted at docs/specs/ONEUP-0028-accessibility.md and
  run through /cold-eyes. Loop 1 surfaced 8 HIGH / 10 MEDIUM / 9 LOW (28 verified,
  1 dismissed); all verified findings fixed in the spec. Notable: the HC overlay
  must restate every pseudo-state selector (CSS2 specificity — a bare rule cannot
  beat #RunBtn:hover), the font-scale base needs a clamp (Qt's -1 sentinel is
  truthy, so `or 10.0` misses it), and two draft invariants could not fail against
  today's code. Verified along the way that a checkable QAbstractButton already
  maps to Role.CheckBox with checked state, so no custom accessible interface is
  needed for the roadmap's "roles" requirement.
  Resolved (2026-07-25): implemented per docs/specs/ONEUP-0028-accessibility.md
  (cold-eyes converged, 2 loops). Screen reader: accessible names on every focusable
  control (task switches, disclosure arrows, detail lists, progress bar, log,
  banners, repo switches, rollback list) — a nameless focusable widget now FAILS
  gui-smoke; announcements via one _announce helper (step begin/end, warnings, final
  summary) using Qt 6.8's QAccessibleAnnouncementEvent with an Alert fallback for
  older PySide6. Roles needed no work: a checkable QAbstractButton already maps to
  an accessible CheckBox carrying the checked state. Low vision: the twelve
  hard-coded px font sizes are gone, derived from the desktop's default point size
  times a new Settings "Text size" control (Normal/Large/Larger); badge padding and
  progress-bar height scale with it; a "High contrast" option appends an overlay that
  restates every :hover/:checked/[attr] rule (Qt follows CSS2 specificity, so a bare
  rule cannot beat #RunBtn:hover). Colour-blind: bar/circle shape on the switches, a
  "!" glyph in the tray badge, "⚠ overdue" in words. Tab order follows visual order.
  36 new GUI assertions (211 total). DEVIATION from the spec: no focus ring — the
  user rejected focus borders/outlines on sight (an outline renders as a square
  around the rounded buttons because Qt ignores outline-radius), so focus reuses the
  hover look instead. That trades away WCAG 2.4.7's visible-focus requirement for
  sighted keyboard-only users; the roadmap's Orca audit pass remains the open
  follow-up, and a subtler cue could revisit it.

- ✅ [ONEUP-0029] **Report how much disk space the cache clean actually freed.**
  Measure /var/cache/zypp (du) before and after `zypper clean --all` in update_system.sh (~line 813) and print/emit the delta. The cache step is the only task whose benefit the user can't currently see. Small, no risk. Natural lead-in to ONEUP-0021 (snapshot thinning).
  **Layman:** After clearing the package cache, show 'Reclaimed 1.4 GiB' so the least-visible step has a visible payoff.
  Kind: enhancement.
  Source: in-session-2026-07-23.
  Resolved (2026-07-24): engine measures /var/cache/zypp before/after `zypper clean --all` and emits @@FREED@@|cache|<human>; GUI shows it as the cache row's "Reclaimed <size>" badge. New FREED marker documented in CLAUDE.md; engine + GUI-smoke tests cover the reclaim path and the already-empty (no-marker) case.

- ✅ [ONEUP-0030] **Show a 'last updated N days ago' nudge on launch.**
  Derive from the existing run history in ~/.local/state/oneup/history.json. Surface 'Last updated N days ago' on the dashboard; amber-tint past ~2 weeks. Ties into the existing tray icon so a resident session nudges without a popup.
  **Layman:** On opening OneUp, remind the user how long since their last update, and gently flag it once it's been a couple of weeks.
  Kind: feature.
  Source: in-session-2026-07-23.
  Resolved (2026-07-24): refresh_last_run() now appends a relative day-count (today / yesterday / N days ago) to the existing 'Last run: …' line, and ambers the whole line via a dynamic stale property + QLabel#LastRun[stale="true"] QSS rule once a run is STALE_AFTER_DAYS (14) old. New per-theme `amber` palette token (brighter on dark #f5a623, darker on light #b5730a for 12px legibility). Counts any real run (OK or errors); --check never writes history so background checks don't reset the clock. Tray left unchanged per user choice (dashboard-line-only nudge). 8 new gui-smoke checks (today/yesterday/N-days/threshold-boundary/never). local-CI green: engine 108/0, GUI smoke 165/0.

- ✅ [ONEUP-0031] **Add a one-click 'copy diagnostics for a bug report' button.**
  Bundle the latest run log, OneUp version, openSUSE version, and enabled toggles onto the clipboard. Makes GitHub issues actionable for non-technical users without pointing them at ~/.local/state/oneup/logs.
  **Layman:** One button that copies the run log plus version info to the clipboard, so filing a bug report doesn't mean hunting through hidden folders.
  Kind: feature.
  Source: in-session-2026-07-23.
  Resolved (2026-07-24): Added a 'Copy diagnostics' button to the Settings dialog (updater.py). It bundles the OneUp version, openSUSE PRETTY_NAME, the enabled/disabled tasks, and the most-recent real run log onto the clipboard, with a light scrub (home path -> ~, hostname -> <host>) so a public paste doesn't leak the username/machine. Oversized logs are trimmed to their last 200 KB (errors sit at the tail). GUI-only, no engine changes; /etc/os-release read directly. Logic split into pure helpers build_diagnostics / _latest_run_log with 10 new gui-smoke.py regression checks (157 pass). local-CI green.

- ✅ [ONEUP-0032] **Wrap UI strings for translation (i18n groundwork).**
  Wrap user-facing strings in updater.py with self.tr() and keep a Qt .ts/.qm workflow ready. openSUSE has a large European base. Doing it before the string count grows keeps the door open even if no second locale ships initially.
  **Layman:** Prepare the app so its text can be translated into other languages later (German, etc.) — cheap to do now, expensive once the wording grows.
  Kind: enhancement.
  Source: in-session-2026-07-23.
  Scope settled by the user (2026-07-26), now a 2.0 item — see
  docs/design/oneup-2.0.md section 5.1. Three decisions: (1) 2.0 ships the
  GROUNDWORK ONLY, English alone; additional languages arrive after 2.0 is
  released, because wrapping strings touches every file that shows text
  while translating them touches no code at all. (2) RIGHT-TO-LEFT
  languages (Hebrew, Arabic) are in scope and land with the groundwork —
  a layout built the wrong way has to be rebuilt, not translated.
  (3) Gate G10 tests the machinery rather than a translation: the GUI
  suite must pass with the layout direction forced RTL.
  Measured at ff4f4a7, the starting position is good: 0 hard-coded
  AlignLeft/AlignRight, 0 existing RTL handling to unpick, and of the
  directional QSS properties only one — #LinkBtn's text-align: left
  (corrected 2026-07-27, cold-eyes batch 2; the earlier "0 directional
  QSS properties" counted only margin/padding/border). So Qt's automatic
  layout mirroring does most of the work.
  The one exception is custom painting, which Qt cannot mirror: the
  toggle's paintEvent (updater.py:699) computes its knob position from
  the left edge (line 712) and must apply the direction itself; its
  the painted state shape is NOT symmetric either — `_paint_state_shape` picks its edge from the state (checked measures from the left, unchecked from `self.width()`), so there are two handed sites in `ToggleSwitch`, not one, and they need different fixes (corrected 2026-07-27, ONEUP-0032 spec review; `docs/standards/ui-and-accessibility.md` §8.3). Also
  10 string-concatenation sites to convert to whole sentences with named
  placeholders — a glued sentence cannot be reordered by a translator and
  renders unpredictably in RTL.
  Spec written and reviewed (2026-08-03): docs/specs/ONEUP-0032-i18n.md,
  Status Reviewed. Seven cold-eyes loops. It was SPLIT at loop 5: the item held
  two contracts, and every finding in loops 4 and 5 sat on one side of a clean
  seam, so the engine-to-window payload conversion left for ONEUP-0072 and this
  item kept the catalogue machinery and right-to-left. Loop 7 reviewed the split
  document in its own right (20 verified, 2 dismissed) and most of what it found
  was the split's own unswept blast radius.

  Ordering settled by the user the same day: this item lands AFTER ONEUP-0072
  and stays last in 2.0, which is where docs/design/oneup-2.0.md section 5.2 had
  always put it. The dependency runs one way — ONEUP-0072 builds the sentence
  tables and puts sentence-rendering on the two headless paths; this item then
  marks those tables and gives those paths the QCoreApplication they need to
  render a translated one. No change to its section 4.1 or 4.2 was needed; both
  were already written for this order.

  Scope confirmed with the user: 2.0 ships the machinery and English only. No
  second-language catalogue is written, reviewed or shipped in 2.0 — that is a
  data file contributed afterwards, not a project. Right-to-left IS in 2.0,
  because a layout built the wrong way has to be rebuilt rather than translated.
  Re-confirmed by the user 2026-08-12 ("add support for multiple
  languages, including RTL"). Nothing new is owed: this bullet already carries
  both halves, and right-to-left has been in scope since 2026-07-26. Where each
  half lives, so a later session does not open a duplicate item: the machinery
  (string wrapping, .ts/.qm workflow, RTL mirroring, gate G10) is this item,
  inside 2.0; a translated catalogue for a specific language is a data file
  contributed after 2.0 ships (docs/design/oneup-2.0.md section 5.1), which is
  why no bullet exists for "ship German" and none should be opened.
  User 2026-10-02: pull this forward — the groundwork goes in now, before more
  features add strings; no second language ships. Order: after ONEUP-0146 and
  ONEUP-0226, do ONEUP-0072 then this item, ahead of the other 2.0 features. This
  supersedes the 2026-08-03 "stays last in 2.0" placement; the dependency on
  ONEUP-0072 is unchanged. Scope ADDED the same day: preparation for East Asian
  languages (Chinese, Japanese, Korean) alongside right-to-left — no hard-coded
  font families that block CJK fallback, no fixed widths that clip wider glyphs,
  no logic that assumes words are space-separated. The reviewed spec
  (docs/specs/ONEUP-0032-i18n.md) does not yet say this, so the spec is amended
  and re-gated before building.
  Progress (2026-10-02): spec amended for the CJK scope and re-gated.
  New §4.5 (no NoFontMerging, no fixed or maximum size on a control with
  text, no wording built by a case change or a literal-separator join) and
  INV-10 to INV-12, measured first: Qt falls back per glyph whatever the
  stylesheet names, and wraps CJK with no spaces. review-contract ran two
  loops (10 and 11), 12 verified, 12 fixed, cap reached calmly; Status is
  Reviewed. Build order is 0072, then 0077, then this item, because INV-9
  retires 0077's INV-5; 0072 is blocked on ONEUP-0054 stages 8 and 9.
  Handed on from ONEUP-0182 (2026-10-02): oneup/gui/task_row.py builds a
  sentence with title.lower(), which is locale-naive (Turkish dotted and
  dotless I) on a fragment this item makes translatable. Settle it when
  that string is wrapped.
  Shipped 2026-10-02 on v2 in five commits: the catalogue loader and an
  app object on every path (INV-2, INV-4, INV-9); tests/i18n-check.py
  (INV-1, -3, -6, -7, -8, -10, -11, -12); right-to-left for the toggle
  switch, the disclosure arrow and the link button, with a second
  -reverse window pass that first asserts it is mirrored (INV-5); every
  sentence wrapped, plurals through i18n._Counted, lists through
  translated separators; and the documents. The task_row title.lower()
  handed on from ONEUP-0182 is settled: the names are written out per
  step. Spec §4.6 records what the build settled; ONEUP-0235 files the
  Copy-command cue.

- ✅ [ONEUP-0033] **bump.py: advance the CHANGELOG [Unreleased] compare-link base to the new tag.**
  bump.py rewrites the six version sites and adds a new `[x.y.z]: .../releases/tag/vX.Y.Z` reference link, but leaves the `[Unreleased]: .../compare/vPREV...HEAD` link pointing at the PREVIOUS tag. After releasing 1.2.0 the link still reads `compare/v1.1.0...HEAD` (CHANGELOG.md:207) — it should read `compare/v1.2.0...HEAD`. Fix: in bump.py, when moving `## [Unreleased]` to `## [X.Y.Z]`, also rewrite the `[Unreleased]:` compare base from the old tag to `vX.Y.Z`. Cosmetic (the link 404s on the stale range only until the next commit), pre-existing since at least 1.1.0. Add/adjust a bump.py test to assert the Unreleased compare base advances. No version-lockstep impact (local-CI's lockstep gate doesn't check this link).
  **Layman:** When we cut a release, the changelog's 'Unreleased' comparison link keeps pointing at the previous version instead of the one just released, so it shows the wrong range. Fix the release tool to update it automatically.
  Kind: fix.
  Source: in-session-2026-07-24.
  Resolved (2026-07-24): bump.py step 6 now runs a third CHANGELOG edit that rewrites the `[Unreleased]: .../compare/vPREV...HEAD` base to `vX.Y.Z` (regex `(\[Unreleased\]: \S+/compare/)v\d+\.\d+\.\d+(\.\.\.HEAD)`). Also fixed the already-stale committed footer (v1.1.0 → v1.2.0). Added tests/bump-test.py — a stdlib-only functional test that runs a real bump in a throwaway repo copy (5 real version files + a synthetic CHANGELOG) and asserts the compare base advances; wired into local-CI.sh and .github/workflows/release.yml. Reproduced the bug first (test failed on the compare-base assertion pre-fix), then fixed. Full local-CI green (108 engine + 165 GUI + 5 bump).

- ✅ [ONEUP-0034] **Break up updater.py — six times the 600-line ceiling — into focused modules.**
  updater.py is a single ~2,150-line module holding the main window, several dialogs (Settings, Repository manager, About), the @@MARKER@@ protocol parser, the QProcess engine-launch plumbing (run/check/size/auth/thin), banner/remedy state, tray + autostart, and pure helpers (diagnostics, os-release, log discovery). Candidate seams, cohesion-first and behaviour-preserving: (a) pull the pure/stateless helpers into a small module; (b) split the dialogs out; (c) consider isolating the marker-parsing + engine-launch layer from the widget layer. Constraints: keep the marker contract and step-key lists intact (they mirror update_system.sh + the tests), keep the privilege split (GUI never root), and keep local-CI green at every step — gui-smoke imports symbols from updater.py, so preserve public names or update the tests in lockstep. Not urgent; do it opportunistically, in small reviewable commits, only where it genuinely aids the six-month-reader test. Source: user-request-2026-07-24.
  **Layman:** The app's main code file has grown very large. Split it into smaller, well-named pieces so it's easier to find and change things, without altering how the app behaves.
  Kind: refactor.
  Source: user-request-2026-07-24.
  Progress (2026-07-25): the figure in the headline is stale — updater.py is
  now 3,680 lines, not ~2,150, so this is overdue rather than optional. Raised
  by the user in the same session as ONEUP-0048/0049, alongside the wider
  question of rewriting the Bash engine in Python; see ONEUP-0052, which
  records why the two are worth keeping separate.
  Measured (2026-07-26, gotcha sweep): two concrete obstacles the bullet
  above does not yet name. (1) tests/gui-smoke.py:62 loads the GUI with
  importlib.util.spec_from_file_location("updater", REPO/"updater.py") —
  a single-FILE loader. It cannot load a package: the moment updater.py
  becomes updater/ with relative imports, the loader fails outright, so
  the split's first commit breaks the whole 283-check GUI suite, not just
  the symbol names. The test harness has to move to a path-based package
  import before any code moves. (2) The GUI's repo parsing depends on a
  locale pin that no test exercises: read_repos passes
  env={**os.environ, "LC_ALL": "C"} (updater.py:988) because
  _parse_repos reads zypper's human table and decides enabled/disabled
  from cols[3][:1].lower() == "y" — on a German desktop "Ja" gives "j"
  and every repository would read as disabled. The engine has a
  non-English locale regression test (tests/run-tests.sh:1360); the GUI
  has none, so dropping that env kwarg while moving code stays green in
  CI and only breaks for non-English users. Add the GUI-side locale check
  before the split starts.
  Spec written (2026-07-27): docs/specs/ONEUP-0034-gui-modules.md, Status
  Reviewed after four cold-eyes loops (11 findings, then 6, 3, 1; none
  resurfaced). It settles the module list, the import direction, what the
  tests reach for, and twelve invariants. Three things the bullet above does
  not say. The harness moves first, in its own commit: gui-smoke.py's loader
  never puts the repo root on sys.path, so it raises ModuleNotFoundError the
  moment the root updater.py imports the package. A test that patches a
  re-exported name silently stops patching, which is how the suite could stay
  green while the window deleted a live run's run.state — so path constants
  are read through their module, never bound by name. And window.py will not
  fit the 600-line ceiling; the spec says so rather than pretending, and
  ONEUP-0064 is where that is attempted. ONEUP-0059 rides along, in one
  commit across both halves.
  Started (2026-08-20): implementation on v2, under docs/specs/ONEUP-0034-gui-modules.md.
  The harness moved first and alone, as §4.7 requires — tests/gui-smoke.py now
  puts the repo root on sys.path (INV-1), proved green at 327/0 before any
  symbol was extracted.
  Resolved (2026-08-20, on v2 at f0d13e7): updater.py is a 21-line shim over an
  oneup/ package of 20 modules. Bodies were extracted verbatim rather than
  retyped; a subsystem method became a module-level function taking the window,
  so the window's own attributes -- and every test that reaches for one -- are
  untouched. Qt slots use functools.partial, the one semantic difference, safe
  because every sender is parented to the window.
  Judged by the assertions written before it: the GUI suite's 327 pre-existing
  checks all still pass, and the engine suite is unchanged at 289/0. Eight new
  assertions cover the invariants nothing reached, each verified red by breaking
  what it guards. Beyond the gate: the app was launched through the shim, and
  frozen with PyInstaller and launched again, because neither the suite nor the
  compiler reaches main().
  Five deviations from the spec are recorded in the commit body -- chiefly
  _app_icon, which the spec places where it would invert the import direction
  rule 2 exists to keep one-way.

- ✅ [ONEUP-0035] **Fix "Show download size" always reporting 0 B, and never report a size the dry run didn't earn.**
  Two defects, one symptom. (1) Stale parse: run_size grepped zypper's
  old "Overall download size: 1.3 GiB. Already cached: 0 B." wording.
  Current zypper (1.14.98 / libzypp 17.38.14) prints "Package download
  size:   371.4 MiB" and no longer contains the old strings at all
  (verified absent from /usr/bin/zypper). No match fell through to the
  "nothing to fetch" branch, so a 371.4 MiB upgrade was reported as 0 B.
  The parse now accepts BOTH wordings — Leap may still ship the older
  zypper. The engine test mock encoded the old wording too, which is why
  CI stayed green; a second mock now pins the current wording.
  (2) A FAILED dry run (cancelled password prompt, held package lock,
  network down) was indistinguishable from "nothing to fetch" and was
  also answered as a confident "0 B" — the exact never-claim-what-you-
  didn't-earn class the suite exists to prevent. run_size now checks the
  exit status, treats zypper's informational 100-103 codes as success,
  and on real failure emits @@HINT@@ + returns non-zero so the GUI
  re-arms its "Show download size" link. The GUI also logs that hint
  (it was previously swallowed, making the re-arm look like a dead
  button). Verified end to end against real zypper: @@SIZE@@|system|371.4 MiB.
  **Layman:** The "Show download size" link said "0 B to download" even with 137 updates waiting — it now shows the real figure, and says so plainly when it can't work the size out instead of pretending it is zero.
  Kind: fix.
  Source: user-report-2026-07-25 (screenshot: 137 available, "↓ 0 B to download").
  Follow-up (2026-07-25): the failure path's hint was itself a guess ("busy or
  cancelled"). It now names the real cause from zypper's documented exit codes — 7
  ZYPP_LOCKED (another program holds the package-manager lock), 5 insufficient
  privileges, 6 no repositories — and echoes the last 5 lines of what zypper
  actually said, prefixed "zypper:". Previously `out` was captured into a variable
  and discarded on failure, so the log recorded only "unavailable" with nothing to
  act on. Found because a user hit the new failure path live: the cause was the
  ZYPP lock held by a concurrent diagnostic dry run, which the old hint would have
  mis-attributed to a cancelled password prompt. Tests: 126 passed / 0 failed.

- ✅ [ONEUP-0036] **Export SUDO_ASKPASS so privileged commands can raise the password prompt without a terminal.**
  The engine set ASKPASS but never exported SUDO_ASKPASS, so only the
  explicit `sudo -A` calls (sudo_init, auth_status) could reach the
  graphical helper. Every other privileged call — including run_size's
  `out=$(sudo env LC_ALL=C zypper … --dry-run)` — relied purely on
  sudo_init's cached credential. That credential is not always visible:
  `out=$(…)` runs in a subshell, and with no tty sudo keys its credential
  record on the PARENT PID, which the subshell changes. The GUI runs the
  engine through QProcess, so there is no tty to fall back on either, and
  the call died with "sudo: a terminal is required to read the password".
  Symptom: "Show download size" failed even after ONEUP-0035 fixed the
  wording parse — the improved diagnostics from that fix are what made
  this visible (the log now echoes what zypper/sudo actually said).
  Fix: `export SUDO_ASKPASS="$ASKPASS"` at the top, which makes the
  project's documented convention (privileged commands raise the KDE
  prompt, never block on stdin) true for EVERY sudo in the file rather
  than just the -A ones. Worst case is now one graphical prompt instead
  of a hard failure. Regression test asserts the helper is visible in the
  environment of the privileged command itself, via a sudo mock that
  reports whether SUDO_ASKPASS reached it. Tests: 129 passed / 0 failed.
  **Layman:** When OneUp asked for your password from a step launched by the window (rather than a terminal), it had no way to show the prompt and simply failed. It can now always show the KDE password popup.
  Kind: fix.
  Source: user-report-2026-07-25 (log: "sudo: a terminal is required to read the password").

- ✅ [ONEUP-0037] **Stop the download-size check asking for a password twice, and label every prompt.**
  Root cause: `out=$(sudo env … zypper --dry-run)` ran the privileged
  command in a COMMAND-SUBSTITUTION SUBSHELL. Per sudoers(5)
  `timestamp_type`, a credential cached with no terminal present is keyed
  to the PARENT PROCESS ID — "commands run via sudo with a different
  parent process ID … will be authenticated separately" — and the GUI runs
  the engine through QProcess, so there is no terminal. sudo_init's
  up-front credential was therefore invisible to that call: before
  ONEUP-0036 it failed outright, and after it (askpass exported) it
  prompted a SECOND time. Fix: redirect to a mktemp file and read it back
  with `out=$(<"$tmp")`, keeping sudo in the same shell — and hence the
  same parent pid — as sudo_init, so the one up-front prompt covers it.
  Trust hardening in the same change: `SUDO_PROMPT` is now exported with a
  OneUp-labelled message, because sudo's own default under this distro's
  `targetpw` reads "[sudo] password for root" — an unattributable request
  for the root password, which a user should refuse on principle. A
  shellcheck SC2024 disable documents why `| sudo tee` is the wrong
  "fix" here (it would put sudo back in a subshell).
  **Layman:** Checking the download size asked for your password twice in a row, and the second box was an unlabelled request for the root password — which understandably looks suspicious. Now it asks once, and any prompt says it is OneUp asking and why.
  Kind: fix.
  Source: user-report-2026-07-25 (two prompts back to back; second read "password for root").

- ✅ [ONEUP-0038] **Ask for the password once per run, not once per privileged step.**
  A user reported three password prompts in a row, twice in one session, the
  extra ones in sudo's own bare "password for root" wording. Measured cause:
  with no terminal (the GUI runs the engine through QProcess) sudo keys its
  cached credential to the PARENT PROCESS ID, and bash forks a real subshell
  for `$(cmd | other)`, `$(a; b)`, `$(cmd "$(nested)")` and `< <(cmd | other)`
  — so a sudo inside one authenticates separately. Eleven privileged captures
  were shaped that way; an instrumented full run needed SEVEN prompts. Added a
  `sudo_capture` helper (temp file we own, no subshell) and routed every capture
  through it, including `find_failing_repos`, whose caller read it through a
  process substitution. Regression test models sudo's per-parent-pid credential
  cache and fails if a full run needs more than one prompt.
  **Layman:** OneUp now asks for your password a single time per update run instead of popping the box three or more times.
  Kind: fix.
  Source: user-report-2026-07-25.

- ✅ [ONEUP-0039] **Name the program holding the package lock instead of failing every step through it.**
  A user quit OneUp mid-download; the engine's zypper kept installing in the
  background (by design — killing a transaction half-way can break the package
  database), so the next run printed zypper's own words twice ("System
  management is locked by the application with pid 447150 (zypper)"), took a
  pointless snapshot, and reported two failed steps whose single cause was
  "OneUp is already busy". The engine now reads the holder's pid from the
  world-readable /run/zypp.pid before touching anything, names it in plain
  English, and stops. A stale entry whose pid is gone does not block a run, and
  a Flatpak- or firmware-only run ignores the lock entirely.
  **Layman:** If something else is already installing software, OneUp now says so in one clear sentence and changes nothing, instead of reporting a pile of failures.
  Kind: fix.
  Source: user-report-2026-07-25.

- ✅ [ONEUP-0040] **Show live per-package progress so a long download can't look like a hang.**
  A user watched a working run sit on "Updating system packages…" for minutes
  while zypper fetched 379 MiB, concluded it was stuck, and quit the app — which
  left the transaction running in the background and blocked the next two runs.
  The engine now parses zypper's own counters (`Retrieving: … (12/77)` and
  `( 7/77) Installing:`) plus the uncounted `Preloading:` prefetch and emits a
  new `@@PROGRESS@@|key|done|total|phase` marker; the GUI puts it in the status
  line, the progress-bar caption and the step's badge. A total of 0 means zypper
  gave no denominator, so the GUI shows a running tally rather than inventing
  one. Screen readers hear a phase change, not 141 packages.
  **Layman:** While OneUp downloads and installs, it now says "Downloading 12 of 141 packages" instead of sitting on one line for minutes.
  Kind: feature.
  Source: user-report-2026-07-25.

- ✅ [ONEUP-0041] **Stop the sudo keep-alive outliving a killed run.**
  Two keep-alive loops were found on the reporter's machine still validating
  sudo every 50 seconds forty minutes after the runs that spawned them had been
  killed. `cleanup`'s trap handles the normal exit but cannot run on SIGKILL, so
  the loop now also watches the engine's pid and exits on its own; it carries an
  `oneup-keepalive` tag in $0. Those orphans were also why the anti-orphan test
  was flaky one run in six: it matched every `sleep 50` on the machine, and a
  leaked loop respawns one every 50 seconds. It now diffs the tagged loop shells,
  whose pids are stable, and a new test asserts the pid guard directly.
  **Layman:** An interrupted update no longer leaves a background helper running for hours.
  Kind: fix.
  Source: in-session-2026-07-25.

- ✅ [ONEUP-0042] **Never abandon an update half-way when the app is closed.**
  The engine's stdout is a pipe to the GUI. Quitting killed `tee`, which SIGPIPEd
  the engine on its next line — killing it without running its cleanup trap, so
  the keep-alive leaked and zypper was left orphaned mid-transaction. A
  half-applied rpm transaction can leave programs broken, and the abandoned lock
  blocked the next two runs. The logging redirect now uses `tee -a -p`
  (--output-error=warn-nopipe, probed not assumed) so tee keeps writing the log
  and the engine finishes the job; a PIPE trap is the fallback. The GUI warns
  before quitting mid-run — the safe "Keep OneUp open" is the default button —
  and closing to the tray is left alone, since it isn't a quit. Verified
  falsifiable: without the flag the engine dies after five log lines and never
  reaches @@DONE@@.
  **Layman:** Closing OneUp during an update now warns you first, and the update itself finishes safely in the background instead of being cut off.
  Kind: fix.
  Source: user-report-2026-07-25.

- ✅ [ONEUP-0043] **Close an orphaned password dialog instead of leaving it on screen.**
  Eleven password dialogs had piled up on the reporter's machine since 10:19,
  and a live verification run left one still open 5.7 hours after it had
  finished cleanly. A dialog whose sudo has exited is one nobody is waiting on,
  and a stack of unexplained password boxes is exactly what makes an updater
  feel untrustworthy. cleanup now closes any askpass process carrying one of
  OneUp's own prompts whose parent is not a waiting sudo. Two false starts worth
  remembering: a "parent is pid 1" orphan check never fires (systemd reparents a
  user session's orphans to `systemd --user`), and matching the helper by a
  leading path misses a script helper, which ps shows as "bash <script>". A live
  dialog with a waiting sudo parent is explicitly left alone, and tested.
  **Layman:** OneUp no longer leaves stray password boxes sitting on your desktop after a run.
  Kind: fix.
  Source: in-session-2026-07-25.

- ✅ [ONEUP-0044] **Find out why the single up-front authentication raises two password dialogs.**
  Measured on a real run: one engine invocation, one `sudo -A -p ... -v` call,
  and yet TWO ksshaskpass processes 16 seconds apart, both carrying sudo_init's
  -p text, both then waiting hours. Confirmed not a fork (one invocation of the
  helper by hand = one process) and not a retry (they overlapped, so both were on
  screen together). Journal shows the run's three privileged commands needed no
  authentication at all, so this is confined to the up-front validate. Suspicion
  falls on `sudo -v` with verifypw=all against multiple password-requiring
  sudoers entries; a scoped `sudo -A -p ... true` may avoid it. Attempts to
  reproduce in isolation raised no dialog at all, so a working harness is the
  first task. ONEUP-0043 removes the visible harm; this is the cause.
  **Layman:** One password request sometimes shows two boxes; only one needs answering. Worth understanding.
  Kind: investigate.
  Source: in-session-2026-07-25.
  Located (2026-08-21, by `locate-defect` run from ~/.claude; one file read).
  Not fixed, not reproduced — this is a location and a hypothesis.

  THE REPORT'S PREMISE IS WRONG. It says "one engine invocation". There are
  two engine PROCESSES. `oneup/gui/run.py:89` starts the engine a second time
  for the download-size query — `p.start("bash", [ENGINE, f"--size={key}",
  f"--log={size_log}"])` on its own `win._size_proc`, separate from the run's
  `win.proc` at run.py:208 — and `--size` dispatches to `run_size`, which calls
  `sudo_init` at update_system.sh:563. The main run calls it again at
  update_system.sh:1053. Two processes, each doing its own up-front validate.

  That is what makes the two dialogs OVERLAP, which a single process cannot do:
  `sudo_init` blocks on its own dialog, so a second sequential call could never
  be on screen beside the first. The 16-second gap fits a size fetch and a run
  started shortly after it.

  WHY BOTH DIALOGS CARRY sudo_init's TEXT — checked rather than assumed.
  `SUDO_PROMPT` is exported globally at update_system.sh:48 with DIFFERENT
  wording ("OneUp needs administrator rights to update this system."), so a
  dialog carrying the `-p "System Updater: authenticate to update the system"`
  string can only have come from the `sudo -A ... -v` at update_system.sh:643.
  The report's inference from the prompt text holds.

  CONFIRM BY: with no passwordless drop-in installed, fetch a download size and
  start a run within ~20s. Or log `$$` and `date +%s` at update_system.sh:643
  and look for two entries with different pids in one session. That is the
  working harness the bullet says is the first task — and it needs two
  processes, which is why reproducing it against a single engine invocation
  raised no dialog at all.

  SECOND DEFECT, SAME FUNCTION, ALREADY EVIDENCED. `sudo_init` has five call
  sites (563, 942, 970, 1007, 1053) and NO re-entry guard — its only early
  return is `auth_current`. Each entry overwrites `SUDO_KEEPALIVE=$!`, so the
  earlier keep-alive's pid is lost and `cleanup` can only kill the later one.
  That is the mechanism behind ONEUP-0041's orphaned keep-alives, which the
  function's own comment records as measured ("two of them were found still
  calling `sudo -n -v` every 50 seconds, 40 minutes after the runs that spawned
  them were killed"). `thin_snapshots` at 1007 is reachable in an ordinary run
  after 1053 has already fired.

  Next step is `write-test` for the harness, not a fix.
  Second-defect hypothesis CHECKED AND DISPROVED (2026-08-22). Not filed.

  The paragraph above headed "SECOND DEFECT, SAME FUNCTION" claims
  `thin_snapshots` at 1007 "is reachable in an ordinary run after 1053 has
  already fired". It is not, and no second `sudo_init` entry is reachable in
  one process on this tree.

  Four of the five call sites sit inside dispatch blocks that exit, and all
  four blocks precede line 1053. The `AUTH_ACTION` case ends `exit $?`, so
  `grant_auth` (942) and `revoke_auth` (970) — each with exactly one caller,
  at 1026 and 1027 — cannot fall through. `if $THIN_SNAPSHOTS; then
  thin_snapshots; exit $?; fi` is the ONLY caller of `thin_snapshots`, so
  passing the flag exits before 1053 and not passing it never calls the
  function at all. `if [[ -n "$SIZE_STEP" ]]; then run_size; exit $?; fi`
  does the same for 563. So at most one call site executes per process,
  SUDO_KEEPALIVE is assigned at most once, and cleanup's group kill covers
  it. The `systemd-inhibit` re-exec is not a route either: it runs at 220,
  before `sudo_init` is even defined, and is skipped outright when SIZE_STEP
  or AUTH_ACTION is set.

  What is true is that the protection is STRUCTURAL, not stated — mutually
  exclusive dispatch that exits — and nothing in `sudo_init` records that it
  may be entered only once. A call site added inside a run, which is exactly
  the mid-run re-auth the hypothesis imagines, would make the overwrite
  reachable immediately and silently. That is a hardening note, not a defect,
  and it is recorded here rather than filed.

  ONEUP-0041's orphaned keep-alives keep the single documented cause: a
  SIGKILLed engine, which no trap can survive, which is why the loop watches
  the engine pid itself.
  REPRODUCED (2026-08-22). The harness the bullet asks for exists and is red.

  `tests/run-tests.sh`, scenario "a size preview and a run that overlap cost
  exactly one password prompt". It stages a `--size=system` engine and a full
  run so both are provably live at once — a rendezvous file and bounded polls,
  no sleep — and counts authentications across both processes at the mock sudo,
  keyed per parent pid the way `sudoers(5)` `timestamp_type` keys them with no
  terminal. Full suite: 289 passed, 1 failed, the new scenario the only failure,
  counting 2 prompts where 1 was expected, with both pids and both argv printed.

  This closes the bullet's "attempts to reproduce in isolation raised no dialog
  at all" — a single engine invocation cannot show it, which is the whole point.
  It also closes the design note in `docs/design/oneup-2.0.md` §6.2 that "no
  existing gate can see this bug"; that section still states the disproved
  one-invocation premise and needs correcting when the fix lands.

  The contract locked is the observable count only. Nothing is asserted about
  how one prompt is achieved, because the fix is not designed yet: whether the
  size preview needs root at all is still open, and `sudo_init` already returns
  early through `auth_current` where the ONEUP-0023 drop-in covers what the run
  needs. The suite stays red until that lands.
  Spec gate CLOSED (2026-08-23). review-contract loop 2, three cold lanes,
  genre spec: Q1 2 · Q2 2 · Q3 2 · Q4 1 — 7 verified, 0 dismissed, all fixed.
  Cap reached (2 for a spec), so the run ships; implementation is the third
  reviewer. Status Draft -> Reviewed. 21 findings across both loops.

  THE RED TEST DOES NOT TEST THE FIX, and this is the one to carry forward.
  The committed scenario "a size preview and a run that overlap cost exactly
  one password prompt" starts TWO engines by hand and counts prompts across
  both. No engine-side change can satisfy it — nothing in a held engine stops
  a separately launched second engine calling sudo_init. It reproduced the
  defect, which is what it was for, but it must be REWRITTEN to drive one
  `--size=system --hold` engine plus a go.request, and that form owes its own
  red run. Do not read the committed red as a pass-when-fixed.

  Also settled by the loop, each of which changes what gets built:
  - Adopting a go-ahead must re-derive RUN_KEYS, TOTAL and STEP_INDEX and
    re-apply the TOTAL == 0 rejection. Setting STEPS alone is inert, and
    because request_size passes no --steps=, a go-ahead saying `cache` would
    have run all five steps.
  - The departed-window check is `kill -0 "$WINDOW_PID"`. Watching $PPID for a
    change is dead code: bash sets PPID once at shell start and never
    refreshes it on reparenting (measured).
  - `--hold` suppresses run_size's @@DONE@@ — for a run another window merely
    FOLLOWED, marker-protocol §4.9 makes DONE the only verdict there is.
  - _log_path is excluded from the factored reset block.
  - The adopt row keys on the window's own _size_proc pid, not bare liveness.
  - run_engine needs ONEUP_HOLD_STATE and ONEUP_GO_FILE defaults, and
    files-and-naming.md §5.1's override table needs two rows, or every hold
    scenario reads the developer's real state directory.

  Next step is the build: engine --hold + hold_for_go_ahead, the window adopt
  path, and the test rewrite. Not started in this session.
  Resolved (2026-08-23): implemented to the spec, on `v2`. The engine gains `--hold`:
  after `--size` has quoted the size, `hold_for_go_ahead` writes `hold.state` and polls
  for a `go.request` newer than it, so ONE process spans the preview and the run and sudo
  sees one parent pid instead of two. `adopt_go_ahead` re-derives `RUN_KEYS`, `TOTAL` and
  `STEP_INDEX` rather than only assigning `STEPS`, and refuses the whole go-ahead unless
  every key is in `LABEL`. `HELD_AUTH` suppresses the second `sudo_init`. The window
  passes `--hold`, waits for `hold.state`, and adopts the process when line 1 is its own
  `_size_proc` pid.

  Verified: local-CI green — run-tests 302 passed / 0 failed (was 289/1 with the old
  two-engine scenario red), gui-smoke 385/0, docs-check 20734 checked / 0 failed.

  The evidence that matters is the mutation probes, not the green run. Four parts of the
  fix were each broken deliberately and the suite went red for the right reason: dropping
  the `RUN_KEYS` re-derivation produced `@@STEP_BEGIN@@|cache|1|5`; dropping the `LABEL`
  membership check ran the cache step from a tampered list; not withholding `run_size`'s
  `@@DONE@@` produced two in one stream; removing the `HELD_AUTH` guard leaked a
  keep-alive, which is ONEUP-0041's orphan measured rather than assumed.

  One measured limitation worth carrying forward: INV-1's prompt count CANNOT see a
  re-entered `sudo_init`, because the mock keys its timestamp to `$PPID` and both calls
  come from one process. INV-9 is what covers it. Recorded in CLAUDE.md §6.

  Two things deliberately NOT done here, filed separately: INV-5a's full per-marker
  field-count table, and the `review-contract` gate that ONEUP-0054 now owes.

- ✅ [ONEUP-0045] **Pick up and follow a run that is already in progress when the window opens.**
  Runs deliberately outlive the window (ONEUP-0042), so a relaunched OneUp used
  to look idle and offer a Run button whose only possible outcome was the
  package-lock message — exactly the trap the reporter fell into. The engine now
  records a run in flight (pid, log path, steps) in ~/.local/state/oneup/run.state
  and clears it on exit; a --check or --size run never touches another run's
  record. On startup the GUI finds it, locks the controls, and replays the log
  through the same marker parser the live stream uses, so progress, badges and
  banners all rebuild — then follows new lines every second. A stale record whose
  pid is gone is deleted rather than locking the app out. With no exit code
  available for someone else's process, the run's own @@DONE@@ line is the
  verdict, and a run that never printed one is reported as errors, not success.
  **Layman:** If an update is already running when you open OneUp, it now shows you that run's live progress instead of looking idle.
  Kind: feature.
  Source: user-request-2026-07-25.

- ✅ [ONEUP-0046] **Warn when zypper's wording changes instead of silently showing no progress.**
  The progress display reads zypper's own wording, so an upstream rename makes it
  silently stop — and silence is exactly how the "download size: 0 B" bug hid for
  weeks (ONEUP-0035: zypper renamed "Overall download size" to "Package download
  size", and the test had the old wording baked in so CI stayed green). A
  transaction that installs packages but produces no recognisable progress line is
  the signature of that, so the engine now emits a plain-English hint saying the
  update itself was fine but the progress display needs updating. Tested both
  ways: unknown wording warns and invents no progress, recognised wording raises
  no false alarm.
  **Layman:** If a future zypper renames its output, OneUp says so rather than quietly showing no progress.
  Kind: feature.
  Source: user-request-2026-07-25.

- ✅ [ONEUP-0047] **Add a Stop button that never interrupts an install half-way.**
  There was no way to stop a run, so quitting the app was the only option — which
  is what started this whole incident. Stop is deliberately COOPERATIVE: the GUI
  creates ~/.local/state/oneup/stop.request and the engine honours it only at safe
  boundaries (between steps, and after the repo refresh but before a transaction
  starts), then skips the remaining steps and still prints its summary. Signalling
  the engine instead would either leave rpm half-applied or orphan a zypper that
  carries on regardless — the exact failure of ONEUP-0039/0042. The button, its
  tooltip and the status line all say "after the current step" rather than
  implying an instant abort. A stopped run reports @@DONE@@|stopped, and the GUI
  claims neither success nor failure. A request older than run.state is a
  leftover and ignored — judged by mtime, because deleting stale requests at
  startup would swallow a stop clicked a moment earlier.
  **Layman:** You can now stop an update. It finishes the step it is on first, so nothing is left half-installed.
  Kind: feature.
  Source: user-request-2026-07-25.

- ✅ [ONEUP-0048] **Make a slow mirror legible instead of indistinguishable from a hang.**
  Measured, not assumed: one mirror served an 18 MB repository index at
  930 B/s and another 86 MB of packages at ~18 KB/s, and the app showed
  nothing at all through either. zypper prints a metadata fetch as dots
  with no line ending (no complete line for the GUI to draw) and its
  package prefetch as one line per FINISHED package, ten minutes apart at
  that speed. zypper has no timeout of its own, so left alone it would
  have waited hours.

  Engine: refresh_repos refreshes one repository at a time under
  `sudo timeout $REFRESH_TIMEOUT` (root, so it can kill its own zypper
  child), emits REFRESH|done|total|alias, checks for a stop between
  sources, and offers the existing REMEDY|skip-repo when it gives up.
  Falls back to one bulk refresh if the repository list can't be parsed,
  rather than silently skipping the refresh. PROGRESS gained two optional
  byte fields; both of zypper's total wordings are parsed.

  GUI: a liveness line under the progress bar naming what is being waited
  on, for how long, the size and the rate. The stall clock is stamped on
  the raw chunk before line splitting, because a partial line is the only
  proof of life during a metadata fetch. Where zypper reports no bytes,
  the package cache is weighed against a run-start baseline (world-readable,
  no root; already-cached packages stay inside the baseline).
  **Layman:** OneUp now shows which source it is fetching, the download size and speed, and how long it has been waiting — and gives up on a source that is too slow rather than waiting hours.
  Kind: fix.
  Source: user-report-2026-07-25.

- ✅ [ONEUP-0049] **Open dialogs over the app window on Wayland, where move() is ignored.**
  Every dialog centred itself with widget.move(), which Wayland accepts
  and silently ignores — the compositor owns placement. The same file
  already said so in recenter()'s comment, but the dialogs predated it.

  center_on_parent() now takes the X11 path directly and asks KWin on
  Wayland, matching on transientFor so every dialog is covered including
  the message boxes that have no title of their own, and clamping to the
  screen. Three duplicated showEvent bodies and _center_child collapse
  onto it; run_kwin_script is shared with recenter().
  **Layman:** Settings, Repositories and the message boxes now appear in the middle of the OneUp window instead of wherever the desktop felt like putting them.
  Kind: fix.
  Source: user-report-2026-07-25.

- ✅ [ONEUP-0050] **Stop the test suite reading, and damaging, real machine state.**
  Found while validating the work above, and both halves bit for real in
  the same session:

  * the package-lock probe defaults to /run/zypp.pid, so 40 scenarios
  failed merely because the machine happened to be running zypper —
  precisely when someone is working on an update tool;
  * run.state defaults to the user's own and cleanup() deletes the file
  it owns, so running the suite during a live update DELETED that
  run's record and the window could no longer follow it (ONEUP-0045).

  run_engine now redirects ONEUP_ZYPP_PID_FILE, ONEUP_RUN_STATE and
  ONEUP_STOP_FILE into the mock dir unless the scenario sets them itself.
  The one scenario that invokes the engine directly (the broken-pipe test)
  repeats the overrides by hand.
  **Layman:** The tests no longer depend on what the computer happens to be doing, and can no longer disturb a real update that is running.
  Kind: test.
  Source: in-session-2026-07-25.

- 💭 [ONEUP-0052] **Consider rewriting the Bash engine in Python for finer process control.**
  Raised by the user after ONEUP-0048. Recorded rather than actioned,
  because the evidence cuts both ways and the decision should be made on
  purpose rather than in the middle of a bug fix.
  Decided (2026-07-25): rewrite, on a long-lived `v2` branch. The user
  overruled the "keep separate, don't rewrite" recommendation above, on the
  grounds that difficulty is a cost rather than an objection: v1 already
  exists and keeps shipping from `main`, so building v2 on a branch and
  switching when it is ready carries no delivery risk. That reasoning is
  sound and answers the "what makes it risky" paragraph directly — the risk
  was of shipping a regression, and a branch plus the unchanged 197-test
  suite as the acceptance gate removes it. Design recorded in
  docs/specs/ONEUP-0054-python-engine.md; build tracked as ONEUP-0054. The
  technical caveats above still stand and are restated in the spec's §2 so
  the rewrite is not justified by claims that were never true.

  Not a reason to rewrite: none of that session's faults were Bash's.
  zypper's silence, the mirror's speed and sudo's per-parent-pid
  credential cache are all identical from Python (we would still be
  shelling out to zypper), and the dialog placement bug was in the Python
  half already.

  A real reason to rewrite: supervising the child process. Timeouts,
  reading output as it arrives, cancellation and byte accounting are all
  fiddly in Bash — the per-repository budget had to be routed through
  `sudo timeout` because the shell cannot kill a root child itself, and
  34 privileged call sites each have to stay out of a subshell or they cost
  another password prompt.

  What makes it feasible: the engine suite asserts on the @@MARKER@@
  output, not on Bash internals, so a Python engine could be validated
  against the same suite unchanged.

  What makes it risky: those same tests encode painful, hard-won
  behaviour — the seven-prompt bug, orphaned keep-alives, surviving a
  broken stdout pipe, cooperative stop, lock detection. A rewrite risks
  re-introducing exactly what was just fixed, for a moderate payoff.

  Keep separate from ONEUP-0034 (splitting updater.py). That refactor is
  overdue, independently valuable and far lower risk; it does not need
  this decision made first.
  **Layman:** Weighing whether the part of OneUp that does the actual updating would be better written in Python, like the window is.
  Kind: investigate.
  Source: user-question-2026-07-25.

- ✅ [ONEUP-0055] **Stop the GUI liveness test weighing the machine's real zypper package cache.**
  The same class as ONEUP-0045/0050, which fixed the ENGINE suite's dependence
  on machine state; the GUI suite still had one and it went red mid-session on a
  docs-only commit.

  `_tick_activity` deliberately falls back to `cache_bytes() - _dl_base` during a
  download, because zypper's prefetch phase reports no byte figures at all
  (ONEUP-0048). The liveness test fed `@@PROGRESS@@|…|41943040|397410304` and
  asserted "40 MB of 379 MB", but never called `_reset_activity()`, so `_dl_base`
  stayed at its `__init__` value of 0 while `cache_bytes()` read the real
  /var/cache/zypp/packages. With 44,722,488 bytes of leftovers there from a real
  update, `max(41943040, 44722488 - 0)` won and the line said "44 MB of 379 MB".

  Sharp edge worth remembering: it passed twice earlier in the same session and
  then failed consistently, on identical code. The cache step runs
  `zypper clean --all`, so a real run empties the cache and then refills it — the
  test's verdict tracked which side of that the machine happened to be on.

  Fix: point `updater.ZYPP_PACKAGE_CACHE` at an empty temp dir for the block
  (the neighbouring prefetch-fallback block already did this) and call
  `_reset_activity()`, which every real run does before markers arrive. Both,
  deliberately: the baseline call makes the test match the real code path, the
  temp dir makes the assertion independent of the machine either way.
  Audited the rest of the GUI suite for other real-machine reads — none.
  **Layman:** A test was accidentally reading the real folder where downloaded updates are kept, so it passed or failed depending on what happened to be in there. Now it uses an empty folder of its own.
  Kind: test.
  Source: in-session-2026-07-25.

- ✅ [ONEUP-0056] **Never report "up to date" for a source the check couldn't read.**
  Reported with two screenshots: OneUp's check said "Everything is up
  to date. 🎉" while Discover listed 8 (finbreak, six 32-bit packman
  libs, and a Discord Flatpak). Root cause was one flaw with three
  faces — the check could not tell "nothing to update" from "I could
  not read the sources", because it discarded stderr (2>/dev/null) and
  never looked at an exit code, then rendered the resulting empty
  answer as a confident all-clear.

  Three independent defects, each able to produce the false all-clear
  on its own, all measured on the reporter's box:

  1. Flatpak: `flatpak remote-ls --updates` abandons the WHOLE listing
  (exit 1, empty stdout) when any one remote lacks a summary file —
  and a local `--no-enumerate` origin, which `flatpak install
  ./app.flatpak` leaves behind, never has one. Six such leftovers
  hid the real Discord update. Now queried per remote, so one dead
  source costs only itself; a no-enumerate origin failing is not
  counted as a failed check, since it serves no listing by design.

  2. System: zypper exits 106 (ZYPPER_EXIT_INF_REPO_SKIPPED) and warns
  on stderr when it sets a repository aside. Both were thrown away,
  so a skipped repo silently contributed zero updates. Verified live:
  microsoft-prod is being skipped on this machine right now for
  "No permission to write repository cache", and nobody was told.

  3. The cache step was wiping the metadata its own check depends on.
  `zypper clean --all` cleans metadata AND packages; the rootless
  --check reads that metadata and cannot rebuild it. So the first
  check after any successful run answered "up to date" regardless
  of truth — which is exactly what happened here: the 22:05 run
  cleaned the cache, and the 10:18 tray check reported 0 into an
  empty directory. Now cleans packages only, matching the step's
  own label ("the downloaded-package cache"). The metadata was
  93 MB of purely re-downloadable data.

  New marker `CHECK_UNKNOWN|key|reason` carries "this answer is not
  trustworthy" to the GUI, which now shows "couldn't check" on the row,
  names the unreadable source in the warning banner, and withholds the
  🎉. The tray tooltip gets the same guard. A count is still emitted
  alongside the warning when updates WERE found — knowing about 7 beats
  knowing about none while a repository is broken.

  Verified end to end against the real machine: the check now reports
  8, exactly matching what Discover found, and names microsoft-prod.
  Regression tests: 3 engine scenarios + 5 GUI assertions (205 and 283
  green).
  **Layman:** OneUp said "Everything is up to date" while 8 updates were waiting — it now says when it couldn't check something instead of guessing.
  Kind: fix.
  Source: user-report-2026-07-26 (screenshots: OneUp "up to date" vs Discover "8 updates").

- ✅ [ONEUP-0058] **Stop the test suite creating ~/Documents/update-logs on the real machine.**
  update_system.sh:149 runs `mkdir -p "$LOG_DIR"` before checking whether
  --log= was passed, and LOG_DIR ($HOME/Documents/update-logs, line 55) has NO
  environment override. tests/run-tests.sh's run_engine (lines 56-72) redirects
  ONEUP_ZYPP_PID_FILE / ONEUP_RUN_STATE / ONEUP_STOP_FILE but not HOME, so every
  engine scenario creates that directory on whatever box the suite runs on.
  Nothing is written there (--log= is always supplied), but it still breaks the
  standing rule that a test must never depend on, or damage, the state of the
  machine it runs on. Fix in the 2.0 Python engine (ONEUP-0054): either give the
  directory an ONEUP_* override, or create it only immediately before writing to
  it. Do not fix on main, which is frozen at 1.4.0.
  **Layman:** Running OneUp's tests currently creates a folder in your Documents, even if you have never used the app.
  Kind: fix.
  Lanes: engine, tests.
  Source: in-session-2026-07-26 (writing docs/standards/files-and-naming.md).
  Resolved (2026-08-25) by ONEUP-0054 stage 2, on `v2`. Both engines now create the log directory only when the run is about to default into it: `update_system.sh`'s `mkdir` moved inside the `--log=` check, and the Python engine's `runstate.py` applies the same rule from the start.

  The scenario is "a run given --log= creates no log directory of its own", which redirects `HOME` and asserts nothing appears. A fix nothing checks is a wish, and this one could not be caught by the existing suite: the directory it created was on the developer's own machine, so nothing failed.

  Frozen `main` keeps the old shape. testing.md's two passages and files-and-naming.md's Trap 2 are reworded to read true from either branch, and landed on `main` per workflow.md §9.

- ✅ [ONEUP-0059] **Honour XDG_STATE_HOME instead of hard-coding ~/.local/state.**
  updater.py:117 builds STATE_DIR from Path.home() / ".local" / "state" /
  "oneup" and never reads XDG_STATE_HOME; tests/gui-smoke.py:31-32 exports both
  XDG_CONFIG_HOME and XDG_STATE_HOME into its sandbox, so those two lines read as
  protection they do not actually provide -- the isolation works only because
  line 30 also rewrites HOME. Two things to fix together: make the app follow the
  XDG base-directory specification, and make the sandbox's exports meaningful
  (or drop them). Lands with the GUI split (ONEUP-0034), whose module-level path
  constants this touches.
  **Layman:** OneUp ignores the standard setting that tells apps where to keep their working files.
  Kind: fix.
  Lanes: gui.
  Source: in-session-2026-07-26 (writing docs/standards/files-and-naming.md).
  Started (2026-08-20): riding along with ONEUP-0034, as docs/design/oneup-2.0.md
  §6.5 requires — the window's XDG_STATE_HOME support and the Bash engine's
  RUN_STATE_FILE / STOP_FILE land in the same commit, because moving one side
  alone makes Stop quietly stop working with nothing failing anywhere.
  Resolved (2026-08-20, on v2 at f0d13e7): both halves honour XDG_STATE_HOME when
  it is set to an ABSOLUTE path, and fall back to the specification's default when
  it is unset, empty or relative.
  The agreement between the two halves is now a test rather than an intention: the
  GUI suite reads the engine's own resolution lines out of update_system.sh, runs
  them and the window's against the same three inputs, and asserts the answers are
  equal. Verified red -- reverting the engine half alone fails that check and
  nothing else, which is the failure the design warned would otherwise ship
  silently (Stop writing where the engine never looks).
  The suite's own XDG_STATE_HOME export is now load-bearing rather than decorative,
  which is the second half of what the bullet asked for.

- ✅ [ONEUP-0063] **Add pyproject.toml so local lint and CI check the same rules.**
  Verified 2026-07-26: the repo has no pyproject.toml, no requirements
  file and no setup.py. local-CI.sh:78 runs `ruff check . --select F,B
  --exclude screenshots -q`, so the rule set lives only in that one
  script. Consequences: a contributor running plain `ruff check .` gets
  ruff's defaults and disagrees with CI in both directions, with no
  warning; and the six `# noqa: S` comments at updater.py 580, 583, 585,
  985, 1925 and 3333 currently suppress nothing at all, because S
  (bandit/security) is not among the selected rules — they read as
  evidence that a security review happened when none is enforced.
  docs/standards/coding.md §2.1 already settles the exact contents
  (target-version py313, line-length 100, select F,B,S,E,W,I,UP,RUF) and
  §10 records both as traps. Work: add the file, drop the --select and
  --exclude flags from local-CI.sh, and fix whatever the newly-enabled
  rules surface — measured as 13 over-long lines tree-wide at 100 columns.
  Not landable on frozen main; part of the 2.0 opening pass.
  **Layman:** Running the code checker yourself gives different answers than the build server does, and six safety comments in the code silence a rule that isn't switched on — one small config file fixes both.
  Kind: chore.
  Source: in-session-2026-07-26 (ONEUP-0057 Task 3).
  Resolved (2026-08-19): `pyproject.toml` is at the repo root on `v2` carrying
  coding.md §2.1's rule set verbatim, and `local-CI.sh` calls a bare `ruff check`
  (commit 1cdf361). oneup-2.0.md §6.4's Complete-when bar is met on all three
  clauses: the file exists, the gate runs bare, and it is green.

  Re-measured before acting, as §2.1.1 requires: 48 errors with ruff 0.15.11,
  against the 47 that section measured at 58ea3bc — the breakdown matches row for
  row bar one extra RUF005. All 48 cleared, and no line was rewritten for any
  reason other than the error on it.

  §2.1.1's predicted trap was real, and it is why RUF100 fired three times: ruff
  anchors S607 to the line carrying the executable literal, which is the line
  after the subprocess.run( / Popen( the noqa sat on — so the directive suppressed
  nothing and the S607 beneath it fired unsuppressed. Re-anchored at all three
  sites, keeping S603 on the call line where it does bind. None of the six
  existing noqa comments was deleted.

  Suite tallies identical to the pre-change baseline on the same branch, which is
  what says the wrapping and splitting changed no behaviour.

- ✅ [ONEUP-0064] **Redesign the interface around ergonomics, plain-language clarity and accessibility.**
  Requested by the user (2026-07-26) as part of 2.0, not as polish
  afterwards. Three stated priorities, in the user's order: ergonomics,
  user-friendliness, accessibility.

  HARD CONSTRAINT, stated by the user and CLARIFIED 2026-07-26: no
  FOCUS borders. Ordinary borders are fine and always were — a button
  may look like a button, a card may have an edge. What must not appear
  is a border/outline drawn to mark the focused or highlighted control.
  This is the existing no-focus-ring decision (2026-07-25, CLAUDE.md:
  the app deliberately draws no focus ring; focus reuses the hover
  look), restated, not widened. An earlier revision of this bullet read
  it as "no borders on buttons or links at all" — that was my
  over-reading of the original wording, corrected by the user the same
  day.

  The accessibility consequence still has to be answered head-on rather
  than waived, because it is the focus indicator specifically that is
  off the table: WCAG 2.2 SC 2.4.11 wants focus not obscured and SC
  1.4.11 wants a visible non-text indicator. The spec must show how a
  keyboard-only user can tell where they are without a ring — the hover
  treatment (fill and contrast shift) is the existing answer and the
  likely one, and whatever is chosen must be MEASURED, not asserted.

  Two further decisions from the user (2026-07-26):
  - FREE REIN on the redesign itself. No layout question needs to be
  asked up front; propose and build, and we tweak afterwards. This
  removes the "how far may the layout move" question the spec task
  was going to ask.
  - KEEP the phone-style on/off switches. The user has always preferred
  them to checkboxes, specifically because on/off is easy to see at a
  glance. They are a fixed point of the design, not a candidate for
  replacement — and their state must stay readable without relying on
  colour alone (ONEUP-0028), which the current high-contrast property
  already handles.

  Interacts with three other 2.0 items and the sequencing matters:
  - ONEUP-0034 (GUI split) comes FIRST — redesigning a 3,719-line module
  and splitting it at the same time makes both unreviewable.
  - ONEUP-0027 (themes) comes AFTER — theming a layout that is about to
  change means doing it twice.
  - ONEUP-0032 (translation) comes after both, unchanged: the redesign
  rewrites user-facing strings, and wrapping them for translation
  before that means wrapping them twice.

  Governed by docs/standards/ui-and-accessibility.md (ONEUP-0057 plan,
  Task 6) and specced at Task 17. ONEUP-0028's three groups (blind,
  partially sighted, colour-blind) remain the accessibility floor: every
  existing guarantee — accessible name on every focusable widget, never
  signalling state by colour alone, font sizes derived from the desktop
  point size — is a regression test the redesign must still pass, not a
  starting position to renegotiate.
  **Layman:** Rework the window so it is easier and more comfortable to use — clearer wording, less reaching, everything usable by keyboard and screen reader — without drawing boxes around buttons and links.
  Kind: ux.
  Source: user-request-2026-07-26.
  Ringless focus cue — measured 2026-08-03, before the spec is written, because
  it changes what the spec can propose. ui-and-accessibility.md section 5.4
  records the gap (SC 2.4.13 wants 3:1 between focused and unfocused states;
  three of four shipped controls measure 1.14-1.62:1) and assigns closing it to
  this item. Reproduced those four figures exactly, then measured the candidate
  space, and the result rules out the obvious answer:

  rest #4aa3ff -> #5cb0ff   1.14:1   (today: focus lightens, like hover)
  rest #4aa3ff -> #ffffff   2.63:1   FAILS -- pure white is the limit
  rest #4aa3ff -> #0d4d8c   3.24:1   passes
  rest #4aa3ff -> #0a4278   3.86:1   passes

  So a focus cue on the blue buttons CANNOT be built by lightening: white
  itself is only 2.63:1 against the rest fill, so no lighter shade reaches 3:1
  at any saturation. The cue must darken, or the rest colour has to change.
  That inverts the current instinct, where focus lightens exactly as hover
  does — and it means "focus reuses the hover look" (CLAUDE.md, the 2026-07-25
  decision) cannot survive contact with SC 2.4.13 on these palettes. The
  no-focus-BORDER constraint is untouched by this; darkening a fill draws no
  ring.

  The spec has to settle it across all eight themes ONEUP-0027 ships, not just
  the default, and add the ratio computation to the suite rather than asserting
  it -- section 5.4 already says the measurement is what was missing.

  Method: WCAG relative-luminance formula, sRGB, computed rather than eyeballed.

  SPLIT 2026-08-03. The focus cue left this item for ONEUP-0076 after the spec
  converged by cap rather than clean at three cold-eyes loops and 762 lines,
  with fix collateral outrunning draft defects two loops running (24 -> 13 -> 8
  draft against 0 -> 21 -> 27 collateral). Across three loops and nine lanes
  essentially every finding fell in the focus half. This item keeps the LAYOUT
  redesign -- header, Settings grouping, action row, the whole-row click target,
  tab order and target sizes -- at docs/specs/ONEUP-0064-interface-redesign.md,
  now 268 lines with five invariants. The measurement recorded above is
  ONEUP-0076's and is restated there; it is kept here because it is the reason
  the split happened. Neither half's gate has run against its own bytes yet:
  both enter Task 18 of the ONEUP-0057 plan from loop 1.
  Spec written and gated 2026-08-03: docs/specs/ONEUP-0064-interface-redesign.md,
  Status Draft, converged BY CAP after three cold-eyes loops rather than clean
  (24, 34, 35 verified). Not blocked -- nothing verified is left unfixed -- but
  its section 11 recommends a split before implementation, and that
  recommendation is the main output of the run.

  The measurement on this bullet held and became the design. Because lightening
  cannot reach 3:1 on the accent at any shade, the app DERIVES a focus colour
  instead of authoring one per theme: the smallest blend toward black, or toward
  white where black cannot get there, clearing 3:1 against every one of the
  control's rest pixels. That is total for a single surface -- max(contrast vs
  black, vs white) never drops below 4.58:1 -- so a palette nobody has written
  yet still gets a working cue, which is what ONEUP-0027's six new themes need.
  The same bound gives the label colour for free.

  What the loops changed most: the totality claim was single-surface while the
  rule was multi-surface, and multi-surface is NOT always satisfiable (#000000
  and #989898 admit no fill; 192 such grey pairs). The search now fails loudly.

  Two corrections to OTHER documents came out of it, both verified:
  ui-and-accessibility.md 5.4 says "SC 2.4.7 (Focus Visible) is still met" and
  that is false -- 16 of the window's 34 focusable widgets have no cue at all,
  including all five toggle switches -- and ONEUP-0028 section 5 promises :focus
  rules for eight styled controls when three of them have none, and specifies a
  2px accent outline the no-focus-ring decision forbids. ONEUP-0028's own
  section 2 had already recorded the absence as a "WCAG 2.4.7 failure", which
  corroborates it. Both edits are listed in the spec's section 8 and land with
  implementation, not now (main is frozen; this is v2 work).

  Split recommendation: the focus-cue contract (4.1-4.4, INV-1..5, 8, 11, 13) and
  the layout redesign (4.5, INV-6, 7, 10, 12) are a clean seam. Across three
  loops and nine lanes essentially every finding fell in the focus half. Trend:
  draft defects 24 -> 13 -> 8, fix collateral 0 -> 21 -> 27, document 495 -> 762
  lines. Awaiting the user's decision.
  Cold-eyes gate (2026-08-04): three loops on this document's own
  bytes, 30 / 28 / 23 verified, all fixed, 3 dismissed. Converged by the
  --max-loops 3 cap; Status: Reviewed. Added INV-6 (the moved controls
  are where the spec says) and INV-7 (every object name styled in _QSS
  has an _HC_QSS counterpart, less two named exemptions). Corrected
  oneup-2.0.md §5.2 and ONEUP-0076 §10 on the 0064-before-0076 order.
  Fix collateral outran draft defects two loops running (30/0, then
  8/20, then 4/19) — both of loop 3's criticals were invariants loop 2
  had itself written — so the cap and the trend agree. No verified
  finding is outstanding.
  Progress (2026-08-13): three more review-contract loops on the spec —
  loops 4, 5 and 6 in its own log — under the four-question gate. Q totals
  Q1 7 · Q2 5 · Q3 6 · Q4 2, 20 verified, 2 dismissed out of scope, 19 fixed.
  The gate had re-armed: ONEUP-0090 rewrote §7 on 2026-08-07, after the
  Reviewed stamp, and that paragraph had never been read cold.

  Worth naming, because each would have shipped: §4.1 gave #StopBtn one
  literal #e0553f "in both palettes" where ONEUP-0076 §4.3 had measured the
  rest colour as per-palette — #e0553f on the light card is 3.79:1 against a
  4.5:1 bar. INV-7's Test clause had the high-contrast overlay backwards,
  calling a base-only rule "unstyled" when build_theme APPENDS the overlay, so
  it is mis-coloured; the exception criterion rested on the same wrong model.
  And a loop-4 fix nearly deleted live coverage by telling an implementer two
  dialogs "stay out" of a sweep that already covers all three.

  Status: Reviewed -> Draft. No loop came back empty, and §4.1 now carries the
  one open decision: the :hover colours for QToolButton#Disclose (its ink) and
  #StopBtn (its border and label). Both rules are required and their property
  is pinned; only the values are the user's call.

  The document is 626 lines, up from 556, and still yielding build-changing
  findings on its sixth cold read. Splitting §4.1 — layout narrative, string
  table, target-size table — is the call to make before a seventh.
  Progress (2026-08-19): the two hover colours — the only thing this
  spec had open — were settled by the user and folded in. The disclosure
  arrow rests in tdesc and hovers to tname, both existing palette keys,
  so no palette gains a colour and ONEUP-0027's six themes get it free:
  dark 7.56 -> 14.73 on rowcard and 7.12 -> 13.88 on rowhov, light 5.38
  -> 15.12 and 5.00 -> 14.05. The overlay needs the pair too (_HC_QSS
  collapses both to $text and has no QToolButton#Disclose rule at all),
  resting in $text and hovering to $btnhov — 21:1 -> 14.67:1 dark, 21:1
  -> 11.22:1 light on $card. #StopBtn:hover deepens the danger colour on
  border and label together, fill transparent in both states so
  ONEUP-0076 §4.2 keeps deriving its focus cue from card: dark #e0553f
  4.79 -> #ef6a55 5.93, light #d6412a 4.52 -> #b5321d 6.11. That is a
  second per-palette key, so §8 now records the three rows ONEUP-0027
  §4.7 gains. Two corrections were derivable and made first: §4.1's
  claim that the hover rule was "required rather than optional" rested
  on a ui-and-accessibility.md §5.1 sentence ONEUP-0076 §3.1 deletes
  (0076 §8 owed the fix, 0064 lands first, so it was made here), and the
  OPEN block asked for a #StopBtn:checked colour while §4.1 says four
  paragraphs above that stop_btn is never setCheckable(True) — verified
  in updater.py. Status stays Draft: the gate reached its cap without an
  empty loop. docs-check 19364 claims / 0 failed.
  Resolved (2026-08-21): implemented on v2, with ONEUP-0076, which it
  shares a slot with. The header carries two buttons; Repositories and
  Recenter moved into Settings, now three headings with a new intro line.
  The action row reads Run then Check, and Stop REPLACES Check in place
  during a run rather than sitting beside it wearing the same #GhostBtn as
  the button that opens a version dialog — it is #StopBtn now, a ghost
  outline in a per-palette danger colour over a transparent fill, with a
  full rule set in both sheets. A whole task row toggles its task; the
  switch, badge, disclosure and detail panel each keep what they had. Every
  pointer target clears 24x24 from a stylesheet minimum, and the tab chain
  is stated for every control rather than the first eleven.

  The one behaviour change, and it was a real defect rather than a
  consequence of the move: Retry was revealed for ANY failed step while the
  end-of-run banner was raised only for a failure carrying a hint or an
  armed remedy. So a run whose steps failed with neither showed Retry with
  the banner hidden — and reparenting Retry into that banner unchanged
  would have left the user no way to retry at all. The banner's rule now
  matches Retry's own. A stopped run is untouched.

  Settled by the build rather than by the spec: the two hover colours the
  user chose on 2026-08-19 both landed as-is, and §4.1's target-size table
  was exhaustive — every control in its "in" column reached 24x24 with no
  per-widget call.

- ✅ [ONEUP-0067] **Stop the GUI smoke suite making live GitHub requests.**
  Updater.__init__ calls _check_app_update() unconditionally, which issues
  a QNetworkAccessManager GET to api.github.com/repos/<slug>/releases/latest.
  tests/gui-smoke.py constructs updater.Updater() 49 times and stubs
  nothing — no monkeypatch of _check_app_update, no QNetwork fake — so a
  suite run makes 49 live requests.

  Three costs, in order: the suite is silently network-dependent, so it
  fails differently offline than on; GitHub rate-limits unauthenticated
  calls, so a loop of runs can start failing for a reason unrelated to the
  code; and docs/standards/testing.md 2.3 states "no test may reach the
  network" as an absolute, which was false when it was written.

  The standard now names this as a known exception rather than pretending
  the rule holds. Fix belongs on v2 (main is frozen): either stub the check
  in the suite, or give _check_app_update a skip when a test environment is
  detected — the suite already rewrites HOME before importing, so a
  sentinel is available.
  **Layman:** The window's test run quietly phones GitHub 49 times to ask whether a newer OneUp exists.
  Kind: test.
  Source: cold-eyes-2026-07-26 batch 1, testing-standard lane CRITICAL.
  Resolved (2026-08-07): fixed, but not under this ID — the same defect was
  re-filed as ONEUP-0090 when it bit for real (four suite runs exhausted the
  user's own 60/hour GitHub budget), and 0090 carries the fix. tests/gui-smoke.py
  now sets Updater._check_app_update to a no-op before its first window, so the
  count this bullet worried about (49 then, 56 now) is zero. The "fix belongs on
  v2" line above was overtaken: the stub landed on main inside a6b08b2 and shipped
  in 1.4.1. Closed as a duplicate rather than deleted, because two IDs described
  one defect and the record should say which one paid.

- ✅ [ONEUP-0070] **Cover the absent-tool skip path in the engine test suite.**
  Found while revising the ONEUP-0054 spec (2026-07-27, verified at b6d37ed).
  update_system.sh guards the Flatpak and firmware steps with `command -v
  flatpak` and `command -v fwupdmgr`, and both CLAUDE.md and the spec state
  the rule that an absent tool is skipped cleanly, never errored. No
  scenario in tests/run-tests.sh arranges an absent tool: every mock
  directory provides both, so the skip branch has never run under test.

  Worth one scenario per tool: a mock PATH without the binary, asserting the
  step reports skipped rather than failed and the run still ends ok. It is
  also the branch a real user on a Flatpak-less machine takes on every run,
  so it is not an edge case for them.

  Carried into 2.0 as INV-9 of docs/specs/ONEUP-0054-python-engine.md, where
  it is recorded honestly as having no test. Fix it on `v2`, at that spec's
  §4.6 stage 2, before G1 — the freeze's one exception names a different
  change (docs/standards/workflow.md 1.2), and the rewrite must not inherit
  an untested branch it is expected to reproduce byte-identically.
  **Layman:** Prove that OneUp quietly skips the Flatpak and firmware steps on a machine that doesn't have those tools, instead of reporting a failure.
  Kind: test.
  Source: in-session-2026-07-27 (ONEUP-0057 Task 12).
  Resolved (2026-08-25) by ONEUP-0054 stage 2, on `v2`. INV-9's first test ever: "a step whose tool is absent is skipped, not failed" runs with `flatpak` and `fwupdmgr` hidden and asserts each step ends `skip` rather than `fail`, with the run's verdict unaffected.

  Deleting the two mocks was not enough — `run_engine` puts the mock directory FIRST on the real `PATH`, so `command -v flatpak` would have found the developer's own. The scenario supplies its own `PATH`: the mock directory, then a farm of symlinks to everything on the real `PATH` except those two. It asserts the hiding worked before trusting the result, so a farm that quietly kept the real binary cannot pass this as a skip that never happened.

- 💭 [ONEUP-0071] **Publishing OneUp on Flathub, or packaging it for other distributions — considered and declined.**
  The user's decision, 2026-07-27. Recorded as considered rather than
  planned so the reasoning is findable, and so the question has a dated
  answer instead of looking like nobody thought of it. The rule itself lives
  in docs/standards/workflow.md 8.1, which owns it; this bullet is the
  record, not the rule.

  Nothing had proposed it. Raised by the user unprompted, and worth writing
  down for exactly that reason.

  Two independent reasons, either sufficient. (1) A Flatpak is sandboxed and
  every one of OneUp's five steps acts on the host: zypper and
  `flatpak update --system` go through sudo, and fwupdmgr reaches the same
  host state via fwupd's system daemon. A sandboxed build would have to hole
  its own confinement to do its job. (2) The other distributions do not need
  it — the user tested them and their update paths are already fine. OneUp
  exists because Tumbleweed's graphical tools get the system update wrong;
  that is an openSUSE problem, so the answer is an openSUSE app.

  Does NOT touch the `flatpak` STEP. OneUp still updates the Flatpaks
  installed on the user's machine; that is unaffected and unrelated beyond
  sharing a word.

  Reopen on a new reason, not a new opinion: a distribution whose own update
  path is broken the way Tumbleweed's was, or a confinement technology that
  can grant host package-manager access without pretending to be a sandbox.
  The three shipping paths stay the AppImage, the RPM and the OBS repo.
  User remark 2026-10-26 (answering ONEUP-0339's app-ID question):
  Flathub's stance on AI-made apps rules it out for now; publish on the
  Snap Store instead if it has no such issue. Not acted on: workflow.md
  §8.1's first reason is a property of OneUp, not of Flathub (every step
  acts on the host, outside any sandbox), so it holds for a strictly
  confined snap too. Whether Snap's classic confinement could carry
  OneUp, and whether the Snap Store accepts AI-made apps, is unverified.
  Reopening this item is the user's call.
  **Layman:** OneUp stays an openSUSE app, installed the three ways it already is. It won't be put on Flathub, because the app needs to change the whole machine and a Flathub app is deliberately walled off from doing that — and the other Linux systems already update themselves fine.
  Kind: package.
  Source: user-request-2026-07-27.

- ✅ [ONEUP-0073] **Skip the cache clean when an earlier step failed.**
  The cache step is guarded by `step_selected cache && ! stop_pending` only —
  it never consults whether an earlier step failed. So a `zypper dup` that
  aborts mid-transaction is followed immediately by a clean that discards
  every package the failed run had successfully downloaded.

  Observed on a real run: the system step failed after preloading 73.2 MB,
  and the cache step then reported `Reclaimed 74M from the package cache`.
  The retry re-downloaded all of it.

  The engine header states the deliberate intent that "the end-of-run summary
  and cache cleanup still happen" after a step fails. That reasoning holds for
  a flatpak or firmware failure; it does not hold when the *system* step failed,
  because the cached packages are exactly the retry's input. Narrow the rule
  rather than reversing it: skip the clean when the system step failed, and say
  so in the summary so the skip is not mistaken for the step not running.
  Resolved (checked 2026-10-01): already shipped by ONEUP-0086/0087
  (d3b44d6), in exactly the form proposed here. Both engines skip the
  clean when RESULT[system] is fail. They end the cache step `skip` with
  "kept the downloads for a retry" and send a HINT saying why: on main
  and v2 in update_system.sh's cache step, on v2 also in
  oneup/engine/steps.py. Locked by the run-tests.sh scenario asserting
  @@STEP_END@@|cache|skip and "retrying the update" after a failed
  system step. This item was never flipped when that landed.
  **Layman:** If the update fails, OneUp should keep the packages it already downloaded so retrying is quick, instead of deleting them.
  Kind: fix.
  Source: in-session-2026-07-31 (real run 2026-07-31_074230).

- ✅ [ONEUP-0076] **Derive a ringless focus cue that measures, in every theme.**
  Split out of ONEUP-0064 on 2026-08-03, after that item's spec converged by cap
  rather than clean at three cold-eyes loops and 762 lines. Across three loops and
  nine lanes essentially every finding fell in this half; the layout half stayed
  quiet. Draft defects fell 24 -> 13 -> 8 while fix collateral rose 0 -> 21 -> 27,
  which is the documented signal that a document is past the review's design
  point. ONEUP-0064 keeps the layout redesign and its own bullet unchanged.

  The measurement that forces the design, reproduced at d18fbf2: a focus cue on
  OneUp's blue buttons CANNOT be built by lightening. Pure white is only 2.63:1
  against the rest fill #4aa3ff, so nothing lighter reaches SC 2.4.13's 3:1 at any
  saturation. The cue must darken. That kills "focus reuses the hover look"
  (CLAUDE.md, the 2026-07-25 decision), because hover lightens -- while leaving
  the no-focus-BORDER constraint untouched, since darkening a fill draws no ring.

  Rather than author a focus colour per theme, the app DERIVES one: the smallest
  blend toward black -- or toward white where black cannot get there -- clearing
  3:1 against every one of the control's rest pixels. Total for a single surface,
  because max(contrast vs black, vs white) never drops below 4.58:1 for any sRGB
  colour. So a palette nobody has written yet still gets a working cue, which is
  what ONEUP-0027's six new themes need, and the same bound gives the label colour
  for free. NOT total for a SET of surfaces -- #000000 and #989898 admit no fill
  at all, and 192 such grey pairs exist -- so the search fails loudly rather than
  returning a colour that does not clear.

  Two other documents are wrong about this and are corrected when this lands:
  ui-and-accessibility.md section 5.4 claims "SC 2.4.7 (Focus Visible) is still
  met" when 16 of the window's 34 focusable widgets have no cue at all, including
  all five toggle switches; and ONEUP-0028 section 5 promises :focus rules for
  eight styled controls when three of them have none, and specifies a 2px accent
  outline the no-focus-ring decision forbids. ONEUP-0028's own section 2 already
  logged that absence as a "WCAG 2.4.7 failure".

  Lands in the same slot ONEUP-0064 occupies in oneup-2.0.md section 5.2: after
  the GUI split (0034), before themes (0027), which inherits the check and owes it
  six passing palettes.

  Test: the ratio computation ships in the suite rather than being asserted --
  every derived pair measured against every rest pixel colour, in every theme,
  with the high-contrast overlay on and off.
  **Layman:** Make it always obvious which control the keyboard is on — without drawing a box round it — and have the app prove it rather than claim it.
  Kind: accessibility.
  Source: split-from-oneup-0064-2026-08-03.
  Resolved (2026-08-21): implemented on v2, with ONEUP-0064. Every hex
  this spec published in §4.3 reproduces exactly from the shipped code —
  checked before a line of it was written, which is what proved the
  derivation was understood rather than approximated. 910 measured pairs
  across both palettes and both overlay states all clear their floor.

  Sixteen of the window's thirty-four focusable widgets had no cue at all,
  five of them the on/off switches, which are painted rather than styled;
  that is an SC 2.4.7 (AA) failure and ui-and-accessibility.md said the
  opposite. The switches take theirs through the same qproperty- seam
  highContrast already uses. Panels holding their own scrolling content
  take mechanism B — a 2px rest border whose colour moves — because
  recolouring their fill would recolour the content.

  The gate found two defects in this item's own code that no test caught.
  apply_app_theme's fallback rebuilt the sheet without the user's text
  scale and high-contrast setting, silently turning high contrast off for
  the one user who cannot do without it — the exact failure this item
  exists to end — and its retry passed the palette that had just raised, so
  it could only raise again. And derive_focus_gradient returned the first
  direction that cleared rather than the smaller blend fraction, so a pale
  future accent would darken where the rule prescribes lightening. Both
  fixed; §6 amended to record what was built, since it described neither.

  Also closed here because they were measured and failed: the light link
  text (2.63:1 rest, 2.14:1 hover), the ghost button's rest border (1.62:1
  light, 1.76:1 dark) and its hover ink. _QSS gained QMainWindow, QDialog
  { background: $win; }, which stops every dialog painting Qt's platform
  grey in dark mode and gives the derivation a surface a palette controls.
  RepoManagerDialog's scroll area, RollbackDialog's list and each dialog's
  button strip are named, so no widget OneUp builds sits outside the sweep.

- ✅ [ONEUP-0078] **Bound and show the repository refresh the leftover-packages step triggers.**
  zypper auto-refreshes any stale repository before answering a `packages`
  query, so the orphans step's two `sudo_capture` queries could trigger a
  full metadata fetch. That fetch got neither of ONEUP-0048's defences:
  its output went into a shell variable instead of the log pane, and it
  ran outside refresh_repos' per-source `REFRESH_TIMEOUT` budget — so a
  crawling mirror hangs the run with the window drawing nothing, which is
  the exact failure ONEUP-0048 exists to prevent. Reachable whenever the
  system step is deselected, because nothing has refreshed by then.

  Measured 2026-08-03 on `--steps=flatpak,orphans,cache`: the step took
  1m41s, of which ~81s was one repository (`games`), the whole phase
  silent, and the GUI's 45s stall warning fired on a run that was working.
  Cache timestamps under /var/cache/zypp/{raw,solv} carry the evidence;
  re-run warm, both queries take 1.5s.

  Fix: call refresh_repos (guarded, named, stoppable) before the queries
  when the run has not already refreshed, and pass --no-refresh to both
  so the implicit one cannot happen. Same metadata, same cost, now
  visible and bounded.
  **Layman:** A run with "System packages" switched off could sit silent for minutes on "Removing leftover packages" — it was quietly downloading update lists, with nothing on screen and no time limit.
  Kind: fix.
  Source: user-report-2026-08-03 (screenshot: run appeared hung on step 2 of 3).
  Resolved (2026-08-03): commit ae0b857. refresh_repos runs before the two
  queries when REPOS_REFRESHED is still false, and both carry --no-refresh
  so the implicit fetch cannot happen; a stop between sources now ends the
  step instead of falling through to a removal. Three regression tests in
  tests/run-tests.sh, each verified red against the pre-fix engine. Local
  CI green (210 engine / 283 GUI). Not released — main stays at 1.4.0
  until the user calls a 1.4.1.

- ✅ [ONEUP-0079] **Give the GUI smoke suite a partial tally when it aborts part-way.**
  tests/gui-smoke.py runs its ~300 checks inside one unbroken main(). A real
  exception anywhere aborts every check after it and the run ends on a bare
  traceback instead of the "Passed: N Failed: M" summary at the foot, so the
  output cannot say how many checks never ran. CI still correctly goes red —
  this costs diagnosis, not correctness: a crash near the top and a crash near
  the bottom look identical from the summary.

  Raised INFO by the 2026-08-03 /test-audit sweep, so it is recorded rather
  than fixed. The cheap version is a try/finally around main()'s body printing
  the running tally plus "aborted after N checks" on the way out; the thorough
  version is splitting main() into sections, which is the same change 2.0's
  package split forces anyway (docs/design/oneup-2.0.md).
  Resolved (2026-09-27, v2): the cheap version. The suite's entry point
  catches a crash, prints the traceback and "ABORTED after N checks —
  Passed: P Failed: F", and exits 1. Red: a copy raising before the
  summary printed no tally at all; green: it now prints "ABORTED after
  479 checks", and the real suite is 479/0.
  **Layman:** If the window's test run crashes half way, the summary at the end can't tell you how many checks never got to run.
  Kind: test.
  Source: test-audit-2026-08-03.
  Lanes: tests.

- ✅ [ONEUP-0080] **Close the 2026-08-03 test-audit findings across all four suites.**
  A /test-audit sweep over the four test programmes, triaged against source.
  Two HIGH, ten MEDIUM and five LOW fixed; one INFO filed as ONEUP-0079; one
  finding dismissed as already-tracked (ONEUP-0062). Five pre-pass pattern hits
  were logged as false positives rather than dropped.

  The two that mattered:

  - tests/docs-check.py ran its disposition pattern over every bold span in a
  loop-log row joined together, so a number ending one span could pair with a
  disposition word starting the next — a bolded timing figure beside a bolded
  "Dismissed" read as 69 outcomes and failed a row that balanced. This is the
  second failure mode recorded on 5df0703, which documented it for authors but
  did not fix the check. Now matched per span.
  - tests/run-tests.sh never mocked `df`, so the engine's pre-flight low-disk
  check read the real machine in every system-step scenario. On a box under
  the 2 GiB threshold that injected a real @@DISK@@|warn line into every one
  of them — the same class as the /run/zypp.pid and run.state defaults that
  §2 of the testing standard exists to prevent. It also unblocks ONEUP-0069.

  Also: bump-test.py asserted only the CHANGELOG and trusted bump.py's exit
  code for the other five sites, which proves its regexes matched but not that
  they wrote the right value — it now reads every site back, against a target
  version no shipped file contains (1.3.0 collided with real history, which
  made two of the read-backs unfalsifiable). Two @@HINT@@ checks named a
  specific hint while asserting only the bare marker. check_eq was defined
  inside one scenario body and used by two others. Four copies of one sudo mock
  became setup_cached_sudo. In the GUI suite: an unrestored dialog stub, a tray
  setting leaked into shared QSettings, a day-count block reading the clock
  twice, a temp-dir block missing the try/finally its sibling has, and a
  teardown check that proved a reference was dropped rather than a timer
  stopped. New GUI coverage for four paths that had none: the download-size
  channel, the CHECK_ITEM package preview, the three snapshot-thinning
  outcomes, and the engine failing to start.

  Verified by re-audit: all fixes held, and the pass caught three vacuous
  assertions among the newly-written GUI checks (a progress-bar range, a status
  string and a button visibility that each matched their constructor default).
  All three were rewritten and then sabotage-tested — removing the production
  line each guards makes exactly those three fail and nothing else.

  Resolved (2026-08-03): local-CI green at 210 / 301 / 12 engine, GUI and bump
  assertions and 14,828 documentation checks. Landed on main under the second
  freeze exception, recorded in docs/standards/workflow.md §1.2; owes a 1.4.x.
  **Layman:** A review of OneUp's own tests found some that could not fail, and some that quietly depended on the machine they ran on. Both are fixed.
  Kind: test.
  Source: test-audit-2026-08-03.
  Lanes: tests, docs.

- ✅ [ONEUP-0081] **Add the GitHub funding file, the only Ants project that lacked one.**
  `.github/FUNDING.yml`, copied byte-identical from the eleven other Ants
  projects that carry one (RetroArch's is upstream libretro's and is not a
  sibling). Repository metadata rather than application code, so the 1.4.0
  freeze in `docs/standards/workflow.md` §1.2 does not reach it — nothing
  in the app, the engine or the packaging changes, and no version site
  moves.
  **Layman:** The repository page now shows a Sponsor button, like every other Ants project does.
  Kind: chore.
  Source: user-request-2026-08-03.

- ✅ [ONEUP-0084] **Enforce one instance unconditionally, and stop the guard deleting its own lock.**
  The single-instance QLocalServer is armed only inside _ensure_tray, so it exists
  only when the tray setting is on; and _arm_single_instance calls
  QLocalServer.removeServer(name) unconditionally before listen(), which unlinks the
  socket of a copy that is already running. At login KDE starts two copies -- the
  autostart entry (oneup --tray) and Plasma's session restore of the window that was
  open at logout -- and neither sees the other. Confirmed on the user's machine:
  app-...OneUp-tray@autostart.service and app-...OneUp@<id>.service both live, two
  tray icons.
  Fix: arm the guard on every GUI launch (not just tray); connect-as-client first,
  listen second, and removeServer only after a connect has PROVEN the socket stale.
  A --tray client must not force the resident copy's window open.
  **Layman:** Two OneUp icons appeared in the tray because two copies were running at once.
  Kind: fix.
  Source: user-report-2026-08-07.
  Resolved (2026-08-07): shipped in 1.4.1 and cited in that release's CHANGELOG entry; the bullet was left at in-progress. Flipped during the 1.4.2 release sweep, same slip as ONEUP-0085.

- ✅ [ONEUP-0085] **Make Stop work during the package download, not only between steps.**
  stop_pending is checked between steps, between repositories, and once more just
  before the transaction (update_system.sh, the `if stop_pending` guard above
  run_system_upgrade). The download happens INSIDE zypper dup, so a stop asked for
  during it cannot land until the whole step ends -- which on a stalled mirror is
  never. Meanwhile _tick_activity prints "the server may have stalled. Stopping now
  is safe.", which in that phase is false.
  Fix: split the transaction into `zypper dup --download-only` (nothing is installed,
  so it is genuinely interruptible) then a stop boundary then the commit, which runs
  from cache. Preserves ONEUP-0047: the rpm transaction itself is still never
  interrupted. Needs a spec + cold-eyes gate before implementation (global rule 14).
  **Layman:** Stop did nothing while packages were downloading, even though the screen said stopping was safe.
  Kind: fix.
  Source: user-report-2026-08-07.
  Resolved (2026-08-07): shipped in 2622c18 and released in 1.4.1 — CHANGELOG's
  [1.4.1] carries it ("Stop now works while packages are downloading"). The bullet
  was left at in-progress when the release went out; flipped here by the ONEUP-0094
  session, which found it while reading the download path. No code changed.

  The GUI half is deliberately NOT part of this item: Stop is still enabled during
  the commit, where it cannot work. That is ONEUP-0095, and it is 2.0 work under the
  freeze because people can still update.

- ✅ [ONEUP-0086] **Hold a shutdown inhibitor for the length of a run.**
  Evidence, journal boot -1 on the user's machine:
  systemd[1285]: Failed to kill control group /user.slice/.../OneUp-tray@autostart.service,
  ignoring: Operation not permitted
  zypper runs as root inside the user's app cgroup, so systemd --user cannot kill it.
  A logout or reboot requested mid-run therefore waits on a process it has no
  permission to stop, after plasmashell has already gone -- the user sees a black
  screen and must hard-reset, which is the worst possible moment to cut power to an
  rpm transaction.
  Fix: wrap the run in systemd-inhibit --what=shutdown:sleep with a --why string, so
  the desktop reports "OneUp is installing updates" and offers the choice instead of
  hanging. Degrade cleanly when systemd-inhibit is absent (same tolerance as a
  missing flatpak/fwupd).
  **Layman:** Rebooting during an update left a black screen that never rebooted, forcing a hard power-off.
  Kind: fix.
  Source: user-report-2026-08-07.
  Resolved (2026-08-07): shipped in 1.4.1 and cited in that release's CHANGELOG entry; the bullet was left at in-progress. Flipped during the 1.4.2 release sweep, same slip as ONEUP-0085.

- ✅ [ONEUP-0087] **Do not clean the package cache when the system step failed.**
  The cache step is gated only on step_selected cache && ! stop_pending, so it runs
  after a FAILED system step and deletes exactly the packages a retry needs. Measured
  on the user's run 2026-08-07 08:35: kernel-default aborted mid-download
  ("end of response with 194225024 bytes missing"), the step failed, and the cache
  step then reported "Reclaimed 424M" -- so the retry re-downloads the full 572.7 MiB
  over the same mirror that just dropped.
  Fix: skip the cache clean when the system step did not succeed, and say why.
  **Layman:** A failed download threw away the 424 MB that had already downloaded, so retrying started from scratch.
  Kind: fix.
  Source: user-report-2026-08-07.
  Resolved (2026-08-07): shipped in 1.4.1 and cited in that release's CHANGELOG entry; the bullet was left at in-progress. Flipped during the 1.4.2 release sweep, same slip as ONEUP-0085.

- ✅ [ONEUP-0088] **Settings and Repositories rows are unreadable in high contrast.**
  The high-contrast overlay paints `#RowBorder { background: $border; }` -- white in
  HC dark -- because in the main window RowBorder is an OUTER frame whose `#RowCard`
  child paints over it, leaving white showing only as the 2px border. Both dialogs
  reuse the RowBorder object name for the row itself with NO RowCard child, so the
  whole row fills solid white (`SettingsDialog._row`, `RepoManagerDialog._row`).
  SettingsDialog's description labels also carry no object name, so the HC rule
  `QLabel#TaskDesc { color: $text; }` never reaches them and they keep the base
  sheet's dim grey -- grey on white, which is the exact combination HC exists to
  prevent (the palette comment says HC deliberately has no dimmed secondary text).
  Fix: nest a `#RowCard` inside the RowBorder frame in both dialogs, matching TaskRow,
  and name the description labels TaskDesc / the intro Tagline. Add a gui-smoke
  assertion that every RowBorder has a RowCard child.
  **Layman:** Turning on high contrast made the Settings rows solid white with near-invisible text.
  Kind: accessibility.
  Source: user-report-2026-08-07.
  Resolved (2026-08-07): shipped in 1.4.1 and cited in that release's CHANGELOG entry; the bullet was left at in-progress. Flipped during the 1.4.2 release sweep, same slip as ONEUP-0085.

- ✅ [ONEUP-0089] **Report what GitHub actually said, instead of "couldn't reach" for every failure.**
  _on_app_update_reply branches on reply.error() != NoError and shows one string,
  "Couldn't reach GitHub to check for a newer OneUp." Qt reports an HTTP 403 as
  ContentAccessDenied, so a perfectly successful round trip that GitHub answered is
  presented to the user as an outage. Measured on the user's machine 2026-08-07:
  HTTP/2 403 ... x-ratelimit-limit: 60, x-ratelimit-remaining: 0
  {"message":"API rate limit exceeded for <ip>"}
  Fix: read the HTTP status attribute; say the check is rate-limited and when it
  resets (the x-ratelimit-reset header) for 403/429, and keep the network wording
  only for genuine transport errors.
  **Layman:** The update check blamed the network when GitHub had answered clearly.
  Kind: fix.
  Source: user-report-2026-08-07.
  Resolved (2026-08-07): shipped in 1.4.1 and cited in that release's CHANGELOG entry; the bullet was left at in-progress. Flipped during the 1.4.2 release sweep, same slip as ONEUP-0085.

- ✅ [ONEUP-0090] **Stop the GUI suite making 56 live GitHub API calls per run.**
  Updater.__init__ calls _check_app_update(), and tests/gui-smoke.py constructs 56
  Updater windows, so one suite run fires 56 unauthenticated requests at
  api.github.com. The unauthenticated cap is 60/hour per IP, so a few runs exhaust
  it -- observed for real: four runs during this session left the user's own "Check
  for updates" button returning 403 until the reset. The suite is also network-
  dependent and slower for it, which docs/standards/testing.md 2 forbids on its own
  terms (a test must not depend on the state of the machine it runs on).
  Fix: stub _check_app_update in gui-smoke before any window is built. Nothing is
  lost -- the suite has no assertion on the update check or its reply handler.
  **Layman:** Running the tests used up the daily allowance that the app's own update check needs.
  Kind: test.
  Source: in-session-2026-08-07.
  Resolved (2026-08-07): tests/gui-smoke.py's main() sets
  Updater._check_app_update to a no-op before its first updater.Updater(), so a
  run makes zero requests to api.github.com instead of 56. The stub landed on main
  inside a6b08b2 and shipped in 1.4.1; what remained, and is what this closure
  did, was the documentation the fix invalidated.

  Verified rather than assumed: each suite was run inside an empty network
  namespace (unshare -rn). GUI 307 passed / 0 failed -- identical to its networked
  result, so nothing in it depended on the connection. Engine 246/0, one below its
  networked 247 because ONEUP-0094's opt-in T-1 SKIPped loudly, which is T-1
  working as designed.

  Docs swept: testing.md 2.3 no longer lists the GUI suite as a no-network
  exception and now records where the stub sits and why that position is the whole
  of it, plus its "What checks this" row; ONEUP-0064 7 and ONEUP-0032 7 dropped
  the live-GET cost they inherited (0064 keeps the one obligation that survives --
  new windows go below the stub, never above); oneup-2.0.md 5 no longer carries
  ONEUP-0067 as an uncovered gap. ONEUP-0067 was the same defect under an earlier
  ID and is closed as a duplicate.

  Not fixed here, filed instead: nothing catches a regression -- a window built
  above the stub line, or a new network call anywhere in the GUI, restores the
  defect silently. The guard that would catch it (fake QNetworkAccessManager,
  assert zero requests) is a tests-only change on frozen main, and workflow.md 1.2
  is explicit that tests-only is a necessary but not sufficient condition and that
  a third exception is the user's decision, not an inference. Also found while
  verifying: ONEUP-0097, the pre-push hook opting into T-1's network check that
  three comments say it opts out of.

- 📋 [ONEUP-0091] **Investigate driving libzypp natively in 2.0 instead of shelling out to zypper.**
  The pull is real: the engine parses zypper's OUTPUT, and that wording is not a
  promised interface -- ONEUP-0035 and ONEUP-0046 are both cases of it changing
  underneath us. A library call returns data instead of prose.
  Four findings from the 2026-08-07 check, all verified with rpm/zypper on the
  build machine, that decide whether this is worth doing:
  * LICENCE IS THE BLOCKER, not feasibility. zypper and libzypp are both
  GPL-2.0-or-later; OneUp is MIT (LICENSE, packaging/rpm/oneup.spec). Linking
  libzypp or vendoring zypper source makes the combined work GPL-2.0-or-later,
  so this item is a decision to RELICENSE OneUp, not just a refactor. That is
  the user's call and nothing else here matters until it is made.
  * IT INVERTS THE DEPENDENCY GOAL. zypper is already present on every openSUSE
  system -- it IS the package manager -- so shelling out costs no dependency at
  all. libzypp is a 9.9 MB C++ library (17.38.14-1.2) whose C++ API carries no
  stability promise, so this ADDS a hard build- and run-time dependency plus
  API churn, rather than removing one.
  * NO PYTHON BINDING EXISTS. python313/314-zypp-plugin is the wrong direction --
  it lets zypp call INTO Python plugins, not Python drive zypp. 2.0's engine is
  Python (docs/design/oneup-2.0.md), so this needs C++, or bindings we would
  then own and maintain.
  * IT WOULD NOT COVER THE OTHER STEPS. Flatpak and fwupd are separate projects
  with their own libraries, so the shell-out and its output parsing stay for
  two of the five steps regardless.
  Cheaper alternative to price first: zypper's machine-readable modes (--xmlout,
  and the ZYPP_ machine interfaces) remove the prose-parsing fragility -- the
  actual problem -- at none of the licence or dependency cost. Measure that before
  pricing a rewrite.
  **Layman:** Use openSUSE's own update code directly inside OneUp, rather than running the zypper command and reading its text.
  Kind: research.
  Source: user-request-2026-08-07.
  Decision (2026-08-07, user): stay with the shell-out and accept that OneUp
  tracks zypper's changes -- "that is fine, we can continue doing that but we
  need to be smart about how we do it." So this item is NOT a rewrite to
  libzypp; it is the narrower question of making the coupling cheap to
  maintain. Two mechanisms already exist and are the shape to build on:
  * the stale-parser canary in the system step -- a transaction that
  installed packages while progress_filter recognised nothing emits a HINT
  saying so, rather than silently showing an empty bar (ONEUP-0046). That
  turns a silent break into a reported one.
  * --xmlout, which removes the prose parsing for the transaction entirely,
  at no licence or dependency cost.
  Price --xmlout first; keep the canary regardless, since Flatpak and fwupd
  output stays prose whatever zypper does.
  Research (2026-08-07) confirms the cheaper alternative is real and shipped.
  `--xmlout` exists to be parsed by exactly this kind of front-end -- upstream
  describes it as letting "scripts, graphical front-ends or other types of
  applications parse zypper's output in a well-defined, standard way" -- and
  its RNC schema is installed on this machine at
  /usr/share/zypper/xml/xmlout.rnc, so the contract can be pinned and diffed
  between zypper versions instead of being rediscovered when wording changes.
  Two limits to price before committing:
  * "Not all (but most of) the output is currently in XML", so some prose
  parsing survives regardless.
  * XML output must be parsed in REAL TIME while zypper runs to keep the
  progress display, which is the same streaming discipline the engine
  already has -- not a new constraint, but not a free one either.
  Neither limit touches the licence or the dependency count, which is what
  made the libzypp route expensive. This stays the thing to try first.
  Sources: en.opensuse.org/openSUSE:Standards_Zypper_Xml ;
  github.com/openSUSE/zypper/issues/126
  Moved to planned (2026-12-22, considered-items review the user asked for).
  The scope is the narrow question the 2026-08-07 decision left: price
  `--xmlout` for the update transaction, against its live progress. Not
  libzypp and not a licence change. Nothing blocks it: the check, the dry
  run and the source names already read zypper's XML
  (oneup/engine/rootops.py, parsers.py), so only the transaction still
  reads prose. Outcome: a measured recommendation, then its own item.

- ✅ [ONEUP-0092] **Passwordless still prompts: the sudoers drop-in misses timeout and du.**
  The drop-in grants NOPASSWD for /usr/bin/zypper, /usr/bin/snapper,
  /usr/bin/flatpak, /usr/bin/systemctl stop packagekit and
  /usr/bin/env LC_ALL=C zypper * -- but two privileged calls in the engine are
  neither:
  * refresh_repos runs `sudo timeout "$REFRESH_TIMEOUT" zypper ... refresh
  "$alias"`, so EVERY repo refresh prompts. Reported with a screenshot at
  "Checking for updates from devel-tools (1 of 10)" -- the first refresh.
  * the cache step runs `sudo_capture CACHE_DU du -sB1 /var/cache/zypp`, so
  step 5 prompts again.
  CARE REQUIRED, this is why it is filed rather than patched in place: a bare
  `/usr/bin/timeout` entry is a privilege-escalation hole, because timeout runs
  an ARBITRARY command -- `sudo timeout 1 /bin/sh` would then be root. The
  entry must pin the wrapped command, and sudoers wildcard matching is
  fnmatch over the whole argument string, so a loose pattern like
  `/usr/bin/timeout * zypper *` can still be satisfied by
  `timeout 5 /bin/sh -c 'zypper x'`. Whatever pattern is chosen must be tested
  against that exact string before it ships.
  Also price the alternative: making the refresh timeout zypper's own (a
  ZYPP_ transfer timeout) removes the need for `sudo timeout` entirely, and
  with it the whole escalation question.
  **Layman:** Turning on Passwordless did not stop the password box appearing during an update.
  Kind: fix.
  Source: user-report-2026-08-07.
  Research (2026-08-07): the escalation question can be DELETED rather than
  solved -- libzypp already owns the facility `sudo timeout` was added for.
  * `download.transfer_timeout` -- "maximum time in seconds that you allow a
  transfer operation to take ... useful for preventing your batch jobs from
  hanging for hours due to slow networks", valid [0,3600], default 180.
  * `download.max_silent_tries` -- media-backend retries before the error
  reaches the application, default 5.
  * Settable per-invocation via `ZYPP_CONF=<path>` (an alternate config file),
  so OneUp can ship its own without touching /etc/zypp/zypp.conf.
  Checked on this machine: neither option is set, so the engine is running the
  180 s default AND wrapping it in its own 120 s `sudo timeout` -- two timeouts
  for one job, and only the outer one costs a sudoers entry.
  If refresh_repos uses ZYPP_CONF instead, `sudo timeout` disappears, the
  sudoers drop-in needs no `/usr/bin/timeout`, and the escalation risk never
  has to be reasoned about. That also matches the sudoers guidance found in the
  same pass: never wildcard a command path; where a wrapper is unavoidable,
  grant a tightly-scoped script rather than a general-purpose binary.
  `sudo du` (the cache step) is the separate half and still needs an entry, but
  `/usr/bin/du` takes no sub-command so it carries no escalation risk.
  Sources: manpages.opensuse.org/Tumbleweed/libzypp/zypp.conf.5.en.html ;
  opensuse.github.io/libzypp/group__ZyppConfig.html
  Measured 2026-08-07 with the drop-in live on the reporter's machine
  (`sudo -k -n <argv>`, which runs the command only if it is password-free):
  zypper, env LC_ALL=C zypper, snapper and flatpak are covered; `timeout 120
  zypper --version` and `du -sB1 /var/cache/zypp` are not -- and neither is a
  THIRD call this bullet did not name, `env LC_ALL=C bash -c` (run_system_download's
  root-side stop wrapper, ONEUP-0085).
  The third one is load-bearing: today's single prompt at the first refresh is
  what warms the credential for the rest of the run, so closing only the two
  filed gaps MOVES the prompt to the download pass rather than removing it.
  Root cause is one level up from the list -- both the drop-in and the
  `sudo -k -n zypper --version` probe that sudo_init and auth_status trust
  enumerate a SUBSET of the engine's privileged calls, so "passwordless is on"
  is decided by something narrower than what a run performs.
  Specced as docs/specs/ONEUP-0092-passwordless-gaps.md, with ONEUP-0099.
  Specced and reviewed (2026-08-07): docs/specs/ONEUP-0092-passwordless-gaps.md, Status Reviewed. Three cold-eyes loops, 9 lanes, 87 findings raised and 80 verified and fixed; converged by cap with an empty deferred tail. Design: one definition per privileged shape shared by the call site and the rule; a root-owned download guard replacing the ungrantable `env LC_ALL=C bash -c` wrapper, which doubles as the drop-in's version stamp; and a currency check that decides passwordless is on from what a run actually needs. The `timeout` pattern was tested against the escalation string the bullet demanded before shipping.
  Implemented (2026-08-07), commit 5567d47 — kept 🚧 only until the 1.4.3
  release the spec's §8 requires; the code is done and pushed. Three
  uncovered call sites, not two: the bullet named `timeout` and `du`, and
  the third — the `env LC_ALL=C bash -c` download wrapper — is the one that
  decided the shape, because sudo's warm credential means closing the two
  filed gaps would have MOVED the prompt to the download rather than
  removed it. That wrapper cannot be granted (a NOPASSWD entry for an
  arbitrary `bash -c` is root), so it became a root-owned guard at
  `/usr/libexec/oneup-download-guard` with a pinned argv, which doubles as
  the drop-in's version stamp. The `timeout` pattern was tested against
  `timeout 120 /bin/sh -c 'zypper x'` before shipping, per the bullet's
  demand: not matched. Engine 280/0, GUI 313/0, local-CI green; both suites
  also pass under `unshare -rn`. Existing users' Passwordless reads off
  until they re-toggle — their live drop-in predates this.
  Resolved (2026-08-12): shipped in 1.4.3 (tag v1.4.3, commit 343e982). GitHub release published with the AppImage attached; OBS home:milnet/oneup committed at revision 19.

- ✅ [ONEUP-0094] **Retry a truncated download with mirror striping disabled.**
  Observed twice THROUGH ONEUP on 2026-08-07 (four reproductions in total --
  ONEUP-0085 section 2.2), both times on kernel-default-7.1.6:
  [Error: "end of response with 194225024 bytes missing", trying next mirror.]
  [Error: "The requested URL returned error: 404"]
  while the SAME file returned HTTP 200 from downloadcontent.opensuse.org.
  This is a known openSUSE failure mode, not a local one: zypper stripes a
  download across several mirrors using HTTP range requests, so one mirror
  holding a stale or absent copy of a just-published snapshot truncates the
  transfer or 404s. Dead mirrors in the routed pool are documented as 404ing
  essentially every current file while MirrorCache still ranks them, and
  Tumbleweed CI hits the same sync-lag on fresh snapshots (systemd/mkosi#4365).
  `ZYPP_MULTICURL=0` is the documented workaround -- it stops the striping and
  follows the primary redirect. Verified on this machine: the run that failed
  twice through OneUp completed under ZYPP_MULTICURL=0.
  Proposal: when the system step fails and the log carries the truncation or
  404 signature, retry ONCE with ZYPP_MULTICURL=0 and say so in a HINT, rather
  than reporting a failed update the user cannot act on. Pairs naturally with
  ONEUP-0087 (the cache is now kept, so the retry is cheap) and with
  ONEUP-0085 (the retry belongs in the download pass, before anything is
  installed).
  Do NOT set it unconditionally -- striping is a real throughput win when the
  mirrors are healthy.
  Sources: github.com/systemd/mkosi/issues/4365 ;
  github.com/openSUSE/zypper/issues/478 ; github.com/Firstyear/mirrorsorcerer
  **Layman:** Updates failed twice on the same package because openSUSE's mirrors were out of sync; OneUp could recover from that by itself.
  Kind: fix.
  Source: user-report-2026-08-07.
  DIAGNOSED (2026-08-07) -- and the earlier hypotheses in this bullet were
  wrong. It is not mirror striping and not a timeout. openSUSE serves packages
  from two hosts, and MirrorCache routes some files to the slow one.
  Measured, same file, same minute, from this machine:
  downloadcontentcdn.opensuse.org  1,013,554 B/s  -- full 30 MB in 30 s
  downloadcontent.opensuse.org       228,452 B/s  --  6.8 MB in 30 s
  The CDN is 4.4x faster and HAS the file (HTTP 200, content-length
  210194084, the correct size). Yet the metalink for kernel-default offers
  exactly ONE source and it is the slow origin:
  curl -s .../kernel-default-7.1.6-1.1.x86_64.rpm.metalink
  -> http://downloadcontent.opensuse.org/...   (1 url, no mirrors)
  while packages that downloaded fine in the same run are routed to the CDN:
  MozillaFirefox-153.0.3  -> downloadcontentcdn.opensuse.org
  git-2.55.0-3.1          -> downloadcontentcdn.opensuse.org
  So "trying next mirror" has no next mirror to try, and a 200 MB file over a
  long-haul link at ~228 KB/s takes ~15 minutes -- long enough that the
  connection is dropped, which is what "end of response with N bytes missing"
  reports. Every other package in the run succeeded because it came from the
  CDN. The user's line is 500 Mbps, so nothing here is client-side.
  This makes the retry proposed above the WRONG fix. The right one is host
  preference: on a truncated download, retry the SAME file against
  downloadcontentcdn.opensuse.org before giving up. Cheap, needs no mirror
  list, and is exactly what a knowledgeable user does by hand.
  Open question for the fix: whether libzypp can be told to prefer that host
  (download.media_preference / a repo baseurl override) or whether OneUp must
  re-fetch and place the file in /var/cache/zypp/packages itself.
  Scope raised (2026-08-07, user): "This should all be seamless -- we are
  offering this to other users and they shouldn't have to struggle through
  this." So the deliverable is NOT advice, a documented workaround, or a
  setting the user has to find. OneUp handles it or it is not handled.
  New measurement that makes the fix bigger than a retry, taken the same day:
  the CDN host is not merely faster per file, it can serve the WHOLE
  repository.
  http://downloadcontentcdn.opensuse.org/tumbleweed/repo/oss/
  repodata/repomd.xml -> HTTP/1.1 200 OK
  package fetch        -> 10,940 KB/s
  http://download.opensuse.org/tumbleweed/repo/oss/
  package fetch        ->    264 KB/s
  41x, on the same file, in the same minute, on a 500 Mbps line. 10.7 MB/s is
  the first figure all day consistent with the user's actual connection.
  So there are two candidate fixes and they are not the same size:
  (a) narrow -- on a truncated download, re-fetch that ONE package from the
  CDN host and place it in /var/cache/zypp/packages. Self-contained, no
  repo changes, invisible to the user.
  (b) broad -- point the repo baseurls at the CDN so MirrorCache routing is
  bypassed entirely and the slow origin is never selected. Much larger
  win, but it edits the user's repo configuration, which OneUp has so
  far only ever done for a repo the RUN itself disabled, and it forfeits
  mirror redundancy.
  Price (a) first: it is reversible, needs no consent, and fixes the observed
  failure. Treat (b) as a separate decision with its own bullet if (a) proves
  insufficient.
  Specced 2026-08-07 as docs/specs/ONEUP-0094-download-recovery.md; converged by cap
  after 3 cold-eyes loops (22 + 22 + 22 verified, 2 dismissed, all fixed).

  Two corrections this bullet owes, both established by that spec's section 2.3:
  * ZYPP_MULTICURL does NOT exist in libzypp 17.38.14 -- `strings /usr/lib64/libzypp.so.*
  | grep -c '^ZYPP_MULTICURL$'` returns 0. The claim above that "the run that failed
  twice through OneUp completed under ZYPP_MULTICURL=0" cannot be a causal one: the
  variable is inert on this libzypp, and ONEUP-0085 section 2.2 independently records
  the same setting failing identically. The measurement is real; the attribution is not.
  The retry-with-striping-disabled proposal is therefore withdrawn.
  * Kind is corrected from `enhancement` to `fix`. Under the freeze (workflow.md 1.2) that
  distinction decides where the work may land, and the 1.1 test is met: the update
  installs nothing at all, so people cannot use OneUp to install system updates.
  * "Observed twice on 2026-08-07" is right for runs through OneUp and undercounts the
  four reproductions ONEUP-0085 section 2.2 records. ONEUP-0096 carries the same
  phrasing.

  What ships instead: on a transfer-shaped download failure, the engine retries the
  download pass ONCE against downloadcontentcdn.opensuse.org, by copying the repository
  definitions to a temporary directory, rewriting only `baseurl=` lines for that one host,
  and pointing zypper at the copy with --reposd-dir. Aliases are untouched, so the package
  cache ONEUP-0087 keeps is reused. This is option (a)'s intent without OneUp ever
  fetching or placing an rpm itself -- zypper does the fetch, so libzypp still verifies
  every checksum and signature.
  Resolved (2026-08-07): shipped in 5b810c9, on main, owing a 1.4.2 release.

  The engine retries the DOWNLOAD pass once against
  downloadcontentcdn.opensuse.org when it fails transfer-shaped, by copying the
  repository definitions to a temporary directory and rewriting only `baseurl=`
  lines for download.opensuse.org, then pointing zypper at the copy with
  --reposd-dir. Aliases are untouched, so the kept package cache is reused; the
  user's own /etc/zypp/repos.d is never written to; zypper does the fetch, so
  libzypp still verifies every checksum and signature.

  Bounded at one attempt, suppressed when a stop is pending, and declined
  entirely when no openSUSE baseurl is present. A recovered run says so; an
  unrecovered one names the package that would not come down, taken from a
  snapshot of the first attempt's log because the retry truncates the live one.

  Engine suite 247 passed / 0 failed (11 new assertions across 6 scenarios);
  local-CI.sh green. INV-4's assertion was watched failing against a
  deliberately-broken engine before it was trusted.

  NOT done here, and deliberately: ONEUP-0093 (the progress bar's numerator),
  ONEUP-0095 (phase-aware Stop) and ONEUP-0096 (heaps) are untouched.

- 💭 [ONEUP-0096] **Commit in heaps, so one unfetchable package cannot sink the whole update.**
  Found by reading PackageKit's zypp backend at the user's request. It is the
  ONE download-related thing that backend configures, in
  zypp_perform_execution():
  ZYppCommitPolicy policy;
  if (only_download) policy.downloadMode(DownloadOnly);
  else               policy.downloadMode(DownloadInHeaps);
  It sets no ZConfig options at all -- no max_concurrent_connections, no
  timeouts, no mirror or MediaSetAccess handling -- so the commit policy is
  the whole of the difference.
  OneUp passes no --download flag, and commit.downloadMode is UNSET on this
  machine (checked /usr/etc/zypp/zypp.conf), so libzypp picks the task
  default. zypp.conf(5):
  DownloadInAdvance: "First download all packages to the local cache. Then
  start to install. This is the safe and preferred default when installing
  packages to the local system."
  DownloadInHeaps:   "Similar to DownloadInAdvance, but try to split the
  transaction into heaps, where at the end of each heap a consistent
  system state is reached."
  Consequence, observed twice through OneUp on 2026-08-07: 82 packages preloaded, ONE
  (kernel-default, routed to the slow non-CDN origin -- ONEUP-0094) could not
  be fetched, and the transaction installed NOTHING. Under heaps the earlier
  heaps would have committed and only the kernel's heap would have failed.
  zypper exposes it directly: `zypper dup --download in-heaps` (modes: only,
  in-advance, in-heaps, as-needed).
  THE TRADE-OFF IS REAL AND MUST BE DECIDED, NOT ASSUMED. openSUSE documents
  in-advance as "the safe and preferred default", and heaps means a failed run
  can leave the system PARTLY upgraded -- consistent at each heap boundary,
  but on Tumbleweed a partial dup is a state the project has so far avoided by
  construction. Weigh that against the current behaviour, which is that a
  single bad mirror route costs the user every update in the set.
  Sequencing: pairs with ONEUP-0085 (the download pass) and ONEUP-0087 (the
  cache is now kept). Prove it with a scenario whose mock zypper fails one
  package and assert the others still install.
  **Layman:** One package that will not download currently stops every other update from installing; it should not.
  Kind: enhancement.
  Source: user-request-2026-08-07 (review PackageKit's download handling).
  Not adopted (2026-08-07, user deferred to recommendation). The reason is
  not the partial-upgrade risk -- it is that in-heaps CONFLICTS with
  ONEUP-0085, which shipped the same day.
  0085's safety rests on there being a phase where only downloading happens:
  no rpm process, so a SIGTERM is provably free, which is the entire basis for
  letting Stop work at all. DownloadInHeaps deliberately INTERLEAVES download
  and install, so that phase stops existing and the engine can no longer tell
  whether a stop is safe. Adopting it would trade a working Stop for partial
  progress.
  It also gains less than it appears to under 0085: the download pass fetches
  everything before any install, so one unfetchable package still blocks the
  set. The failure it was proposed to soften is better addressed at its cause
  -- ONEUP-0094, host routing -- than by salvaging a half-finished upgrade.
  For the record, the trade-off itself, since a future reader will re-ask:
  Tumbleweed ships tested SNAPSHOTS. in-advance leaves you wholly on the old
  or wholly on the new one. in-heaps can leave a mixture -- dependency-
  consistent at every heap boundary, but a combination openSUSE never tested
  as a set.
  Reopen this only if 0085 is ever withdrawn, or if libzypp gains a way to
  distinguish the download and commit phases of a heaps run from outside.

- ✅ [ONEUP-0097] **The pre-push hook opts into the network test it is documented as opting out of.**
  ONEUP-0094 T-1 asks the real openSUSE content CDN for repository metadata
  and is gated on ONEUP_TEST_NETWORK=1 so that somebody else's outage cannot
  fail a run. Three places state the intended split -- local-CI.sh's comment,
  the scenario's comment in tests/run-tests.sh, and
  docs/specs/ONEUP-0094-download-recovery.md 7 -- and all three say the same
  thing: "local-CI.sh sets ONEUP_TEST_NETWORK=1; the pre-push hook and the
  release workflow do not."

  The release workflow genuinely does not; it runs `bash tests/run-tests.sh`
  directly. The pre-push hook does, transitively: githooks/pre-push runs
  `bash "$root/local-CI.sh"`, and local-CI.sh hardcodes
  `ONEUP_TEST_NETWORK=1 bash tests/run-tests.sh`. So every push through the
  hook is gated on downloadcontentcdn.opensuse.org being up -- the outcome all
  three comments say they were avoiding. Nothing has failed yet, which is why
  it went unnoticed: the host has been up.

  Fix shape (one line, but a push-gate behaviour change, so it is not a
  freeze-eligible drive-by): make local-CI.sh honour an override --
  `ONEUP_TEST_NETWORK=${ONEUP_TEST_NETWORK:-1}` -- and have the hook pass 0,
  or drop the opt-in from local-CI.sh and run T-1 from the release workflow
  instead. Whichever is chosen, the three comments and the spec change with
  it; docs/standards/testing.md 2.3 already records the true behaviour and
  points here.
  **Layman:** A push can now be blocked by an openSUSE server being down, which is exactly what the setup was meant to prevent.
  Kind: test.
  Source: in-session-2026-08-07 (found while closing ONEUP-0090).
  Resolved (2026-08-07): two lines. local-CI.sh now writes
  ONEUP_TEST_NETWORK="${ONEUP_TEST_NETWORK:-1}" -- a default rather than a forced
  value -- and githooks/pre-push passes 0 explicitly. So the split the four
  comments describe is now real: ./local-CI.sh typed by hand is the only run that
  opts in, the release workflow leaves it unset, and the hook declines.

  Both halves verified by running them, not by reading the diff. Hook path
  (ONEUP_TEST_NETWORK=0 ./local-CI.sh): engine 246/0 with T-1 printing its loud
  SKIP. Default path (./local-CI.sh): engine 247/0 with T-1 running and passing.
  Docs 16825/0, whole gate green.

  All four sites that stated the intent were corrected to say HOW it holds rather
  than merely that it does, because "the hook does not set it" was true of the
  hook's own text and false of its behaviour: local-CI.sh, tests/run-tests.sh,
  ONEUP-0094 7, files-and-naming.md. testing.md 2.3 keeps the dated record.
  workflow.md 1.2 records this as the freeze's THIRD named exception, granted at
  the user's decision by the route that section requires -- and notes that no
  1.4.x is owed, since nothing user-facing changed.

  The general lesson, written into files-and-naming.md: an inherited default is
  not a decision. A script that calls the owning run inherits its opt-ins
  silently, and no amount of naming the owning run prevents that.

- ✅ [ONEUP-0098] **Nothing stops the GUI suite reaching the network again.**
  ONEUP-0090 stopped the GUI suite firing 56 requests at api.github.com by
  setting Updater._check_app_update to a no-op in gui-smoke.py's main(). The
  fix works -- the suite was measured at 307/0 inside an empty network
  namespace -- but it holds only because that one line sits above the first
  updater.Updater(). Two regressions restore the defect silently: a window
  constructed above the stub, and any NEW network call added elsewhere in the
  GUI, which the stub does not cover at all. Neither reddens anything;
  docs/standards/testing.md 2.3 and its "What checks this" row both say so in
  as many words.

  Fix shape: stop stubbing the method and stub the transport instead. Replace
  updater.QNetworkAccessManager with a fake whose get() records the call, then
  assert at the end of the run that it recorded none. That covers every GUI
  network path rather than the one known caller, and it converts a rule the
  standard can only assert into a gate that fails.

  Deferred, not skipped: this is a tests-only change on frozen main, and
  workflow.md 1.2 is explicit that tests-only is necessary but not sufficient
  -- a further exception is the user's decision, not an inference. It is
  cheap enough (~10 lines) to fold into ONEUP-0064 or ONEUP-0032, both of
  which already rework this suite, or to take on v2 with the rest.
  Resolved (2026-10-11, v2): gui-smoke.py patches every
  QNetworkAccessManager request method on the class first thing in main()
  and its last check fails if any request was recorded. Proved red on two
  mutated copies (stub removed; a new request from another module), green
  668/0. testing.md 2.3 updated. v2 only: tests-only, main frozen.
  **Layman:** The tests no longer phone GitHub, but nothing would notice if that came back.
  Kind: test.
  Source: in-session-2026-08-07 (deferred while closing ONEUP-0090).

- ✅ [ONEUP-0099] **Automatic updates keep running after passwordless stops working.**
  The GUI stands the weekly update timer down when the user CLICKS Passwordless
  off -- on_auth_toggled's "coupling rule 3" arm removes the timer, unchecks
  the toggle and says why. It does NOT stand it down when the app merely
  DISCOVERS passwordless is off: _query_auth_status -> _on_auth_status_finished
  -> _set_auth_checked reflects the switch under blockSignals, precisely so the
  reflect cannot fire grant/revoke -- so the coupling arm never runs.
  Reachable two ways. (1) The drop-in is removed outside OneUp (`sudo rm
  /etc/sudoers.d/oneup`, a reinstall, another admin). (2) After ONEUP-0092, a
  drop-in installed by an OLDER OneUp is live but incomplete, so passwordless
  does not actually work.
  Either way oneup-update.timer stays enabled and fires weekly into a password
  dialog nobody is looking at, installing nothing -- the silent wrong answer of
  workflow.md 1.1, once a week, forever. The user's rule, stated 2026-08-07:
  if Automatic Updates requires Passwordless, Automatic Updates must switch
  itself off whenever Passwordless is off.
  Specced with ONEUP-0092 (docs/specs/ONEUP-0092-passwordless-gaps.md): the two
  share a cause -- the app deciding passwordless is "on" from something narrower
  than what the run actually needs.
  **Layman:** If the passwordless setting stops working, the weekly automatic update should switch itself off instead of silently doing nothing every week.
  Kind: fix.
  Source: user-request-2026-08-07.
  Specced with ONEUP-0092 (2026-08-07): docs/specs/ONEUP-0092-passwordless-gaps.md 4.7 owns it; no spec of its own, per documentation.md 2. Review found the stand-down must key on an explicit @@AUTH@@|off rather than a missing @@AUTH@@|on -- otherwise a crashed probe would delete a working weekly timer -- and that the pending-enable check belongs at the call site, not inside the shared helper, or a revoke racing an enable would leave the timer standing.
  Implemented (2026-08-07), commit 5567d47 — kept 🚧 only until the 1.4.3
  release ONEUP-0092's spec §8 requires; the code is done and pushed.
  `_stand_down_autoupdate` in `updater.py` is the shared helper; the
  click-path arm of `on_auth_toggled` and the discovery path in
  `_on_auth_status_finished` both call it. Two review findings are load-
  bearing and must not be "simplified" away: the discovery path keys on an
  explicit `@@AUTH@@|off` (a missing `@@AUTH@@|on` would let a crashed probe
  delete a working weekly timer), and the `_pending_autoupdate` guard sits
  at the CALL SITE, not inside the helper — moving it in regresses the
  click-path revoke, which `tests/gui-smoke.py` scenario (d) pins.
  Resolved (2026-08-12): shipped in 1.4.3 (tag v1.4.3, commit 343e982) alongside ONEUP-0092.

- ✅ [ONEUP-0101] **Split ONEUP-0072's §4 — the review keeps repairing its own repairs.**
  The stop condition a previous session wrote down has been met and
  measured. Its rule: run loop 3, and if collateral again outruns draft
  defects, split §4 rather than raise the loop cap.

  Measured 2026-08-12 across two loops. Loop 3: 8 verified, 6 draft
  defects, 0 collateral (2 raised by the packet build). Loop 4: 6
  verified, 2 draft defects, **4 collateral** — every one of them
  loop 3's own fixes. So the condition fired, and this document does
  not get a fifth cold read.

  The size signal agrees: 859 lines, of which §4 is 466 — **54%**. Two
  specs in this project over 1000 lines took nine and eleven loops. A
  cold read stops reliably reaching every part of a document this
  shape, which is why the same seam (`@@REBOOT@@`'s two disjoint
  vocabularies) has now produced findings in three separate loops.

  What the split is: §4 holds three separable contracts — the routing
  rule that decides each field's fate (§4.1), the wire shape of a code
  and its arguments (§4.2), and where the wording lives plus what an
  unknown code renders (§4.3). §4.3 is the one every other section
  points at, and it is the natural first document.

  Status stays **Draft**: the gate never returned an empty loop, so
  calling it Reviewed would be the false-assurance defect this very
  review found twice. No findings are outstanding — all 14 verified
  across both loops are fixed — but the last fix pass has not itself
  been read cold, and the split is how it should be.

  Blocks ONEUP-0072 implementation, and therefore Task 18 of
  docs/plans/ONEUP-0057-documentation-set.md.
  **Layman:** One design document has grown too big to check reliably; splitting it is now cheaper than reviewing it again.
  Kind: doc.
  Source: in-session-2026-08-12.
  Resolved (2026-08-12): split done. The window half — the former §4.3
  and INV-3, plus seven of §6's rows, §7's INV-3 row, §8's
  reading-order edit and two of §9's alternatives — is now
  docs/specs/ONEUP-0108-window-wording.md (ONEUP-0108). ONEUP-0072
  keeps the engine side at 735 lines with §4 at 47%, down from 859 and
  54%; INV-3's number is tombstoned, not reused.

  Only §4.3 moved, not the three-way split the bullet sketched. The
  seam that mattered was engine-side vs window-side, and §4.1 and §4.2
  are both engine-side; splitting them from each other would have put
  the routing rule and the wire shape in separate documents while every
  code in one is defined by the other.

  Evidence the split was the right call rather than a fifth loop:
  ONEUP-0108's own gate then ran three loops and found 17 verified
  findings on content that had passed four loops inside the parent —
  including one sentence that had contradicted ONEUP-0072 §6's own last
  row throughout, and a §6 row illustrating an UNKNOWN reboot element
  with `firmware-updated`, which is a known one.

  Every pointer into the moved text was rewritten in the split commit
  (ONEUP-0077 §4.2 and §6, ONEUP-0032 §4.1, marker-protocol.md §5.2) —
  the class the 2026-08-03 split got wrong. Loop 3 still found four
  residual `INV-3` references the tombstone left behind in ONEUP-0072;
  those are now repaired too.

- ✅ [ONEUP-0102] **Delete a review run-state note when its run finishes.**
  Proposed to the user 2026-08-12; NOT yet accepted, which is why this is
  considered rather than planned. Do not implement it without their say-so.

  What prompted it: docs/reviews/ONEUP-0072-RESUME.md was written to hand an
  unfinished review to the next session. It carried a "Verified source facts
  worth carrying forward" section explicitly telling that session to reuse
  the figures rather than re-derive them — and one of them ("marker HINT x
  14 call sites") had been false since 1.4.3 shipped, which added four. A
  note that presents itself as verified is worse than no note, because it
  buys exactly the trust that stops anyone checking.

  The proposal: docs/reviews/ holds run state only while a run is in flight.
  When the run ends the note is deleted in the closing commit — the loop log
  in the document and the fix ledger are the durable record, and they are
  already checked. A note that outlives its run has no owner and nothing
  gates it.

  Scope check if it is taken up: documentation.md would own the rule, and
  the freeze does not block it (workflow.md 1.2 exempts documentation).
  Deleting the ONEUP-0072 note has already happened as part of that run's
  close; this bullet is about making it the rule rather than one instance.
  **Layman:** Hand-off notes left behind after a job is done go stale and mislead the next session; delete them when the job ends.
  Kind: doc.
  Source: in-session-2026-08-12.
  Resolved (2026-08-12): accepted by the user and written as
  documentation.md §7.1, with their qualifier as the operative distinction —
  delete when the RUN ends, not when the session ends, because a run genuinely
  in flight still needs its note. Three loops of the review gate then hardened
  it: the rule originally called the fix ledger part of the "already checked"
  durable record when nothing in this project scans docs/reviews/ at all; an
  abandoned run had no deletion trigger at all and now ends in the session
  that decides not to resume; and the directory's two file kinds, which have
  opposite lifetimes, are now told apart by name (-run-state.md deleted,
  -fix-ledger.md kept). What-checks-this carries two rows for it, both
  honestly "nothing automatic" — whether a run has ended is not a fact on
  disk.

- ✅ [ONEUP-0110] **Restart services does nothing — the guard rejects every name zypper emits.**
  Reported by the user 2026-08-18. The reboot path works; the lighter
  "restart these services instead" path does not. Clicking the button produces
  no dialog, no error and no log line.

  updater.py's restart_services() filters the service list before handing it to
  a root systemctl, keeping only tokens matching

  re.fullmatch(r"[A-Za-z0-9:@._\\-]+\.[a-z]+", s)

  which requires a dot plus a lowercase suffix, i.e. "sshd.service". The list is
  filled from `zypper ps -sss` (update_system.sh:1880), which prints BARE unit
  names with no suffix. libzypp's own extractor settles it — the regex compiled
  into /usr/lib64/libzypp.so captures the name BEFORE ".service":

  (0::|[0-9]+:name=systemd:)/system.slice/(.*/)?(.*).service(/.*)?$

  So every real token — sshd, dbus, NetworkManager, user@1000 — fails the guard,
  svcs comes out empty, and `if not svcs: return` exits silently. Verified by
  running the guard against both inputs: all seven realistic names rejected,
  only the suite's synthetic "foo.service" accepted.

  The guard is not junk — it landed in 4a8faff ("gui: harden marker parsing,
  validate root commands, fix process lifecycle") to stop a spliced token (a
  leading-dash option) reaching root systemctl. It was written against an assumed
  name shape rather than the observed one, so the hardening silently disabled the
  feature it was protecting. The fix must keep the injection guard and accept a
  bare unit name; dropping the mandatory suffix does that, because a leading "-"
  is rejected by the separate startswith check and "/" is outside the character
  class.

  Why nothing caught it: tests/gui-smoke.py:525 feeds
  "@@SERVICES@@|foo.service bar.service" — a shape the engine never emits — and
  asserts only that the banner appears. No test invokes restart_services or
  services_btn at all. The banner check passes because the visibility branch
  (updater.py:3514) reads the RAW marker string while the handler reads the
  filtered one, so the two can disagree silently. Same family as the CLAUDE.md §6
  trap about shape checks on a field whose real payload never had that shape.

  docs/reference/marker-protocol.md:104 defines @@SERVICES@@|svc1 svc2 … but does
  not say what a token looks like, so the guard contradicted no written contract.
  The protocol gains that grammar with this fix.

  Test: a GUI scenario feeding bare names the way the engine really does, then
  invoking the handler and asserting a restart is attempted — the assertion that
  fails today. Kept separate from the banner-visibility check, which passes now
  and would keep passing.

  Lands on main (1.4.x): the user ruled 2026-08-18 that a fix belongs in v1 and
  only a feature request waits for 2.0.
  Resolved (2026-08-18) in ae3bc04. The guard is now
  [A-Za-z0-9][A-Za-z0-9:@._-]* — the shape _ALIAS_RE already uses in the same
  file, whose leading character class excludes '-' structurally rather than by
  the startswith test alone. That also removed the stray backslash security.md
  §4.5 had recorded as "worth tidying when the file is next touched for another
  reason"; §4.5 now records it resolved.

  The injection guard is preserved, and this was measured rather than argued.
  Diffing the old and new matcher over 33 tokens — 13 real unit names and 17
  hostile inputs — moved 13 verdicts, every one to ACCEPT and every one a real
  unit name; nothing moved to REJECT. Still refused: -f, --now, ../../etc/passwd,
  /usr/bin/rm, foo;rm -rf /, foo$(id), foo`id`, foo&bar, foo|bar, foo>out,
  "quoted", 'a b', the empty string, '.' and '..'.

  Test written first and proved red before the fix existed: three failing
  assertions with the defect live, all four green after. tests/gui-smoke.py
  317/0, engine 280/0, local-CI.sh green.

  Two documentation gaps closed in the same commit, and they are why this
  survived. marker-protocol.md never stated @@SERVICES@@'s token grammar, so the
  guard contradicted no written contract when it was written — it now has §4.11,
  carrying libzypp's own extraction regex as the evidence. And security.md's
  "What checks this" credited §4 solely to the engine's alias guard: the window's
  service-unit half had NO gate at all, so the alias row stayed green for months
  while this guard rejected every real name.
  **Layman:** After an update, the "Restart services" button did nothing at all when clicked. It now restarts them.
  Kind: fix.
  Source: user-report-2026-08-18.

- ✅ [ONEUP-0111] **Restart services must never restart a service that ends the user's session.**
  Asked by the user 2026-08-18, immediately after ONEUP-0110 made this button work:
  what happens if it restarts something that logs the user out?

  It would have. `zypper ps -sss` reports whatever holds a deleted library, and after a
  glibc, systemd, Qt or dbus update that includes the processes that ARE the session.
  ONEUP-0110 restored the button to full function with no exclusion list and no warning
  in the dialog, which listed every name flatly under "Restart these services now?".

  Verified active on the reporting machine at the time of the report:
  display-manager (display-manager-legacy.service), user@1000, dbus, systemd-logind,
  NetworkManager and polkit. Restarting the first tears down the graphical session;
  user@1000 is the user's whole systemd session, which includes OneUp, so the window
  would be killed WHILE its own fire-and-forget restart was still running
  (QProcess.startDetached), leaving no way to see whether it finished. Restarting the
  system dbus breaks a running desktop; polkit is the authorisation agent that just
  authorised the pkexec carrying the command.

  Note the shape: the defect was masked. While the guard was broken the button did
  nothing, so the hazard was unreachable. Fixing the guard is what made it live — the
  case that was the exception became the norm and nothing had been written for it.

  DECIDED with the user 2026-08-18, two questions, both answered:
  1. Restart the safe ones and advise a reboot for the rest. Session-critical units are
  never restarted by this button, on any path — not behind a confirmation, not behind
  a warning. The app already owns a reboot affordance and that is the honest advice.
  2. The engine's terminal advice gets the same distinction, so someone running
  update_system.sh standalone is not handed the same trap.

  Session-critical, and the definition is what matters rather than the list: any unit
  whose restart would end the user's graphical session, kill OneUp itself, or break the
  authorisation agent running the restart. That is the display manager, `user@<uid>`,
  the system dbus, systemd-logind and polkit. NetworkManager and wickedd are deliberately
  NOT in it — disruptive, recoverable, and a legitimate thing to restart.

  The display manager is resolved rather than guessed: /etc/systemd/system/display-manager.service
  is a symlink to the real unit, so its target's basename is added to the set at call time.
  A hardcoded list of display-manager names would be the same class of defect ONEUP-0110
  just fixed — a guard written against an assumed shape — so the list is a fallback for
  when the symlink is absent, not the mechanism.

  Test: a GUI scenario feeding a mixed list of safe and session-critical names, asserting
  the safe ones are restarted, that no session-critical name reaches systemctl on any
  path, and the all-critical case restarts nothing. Plus an engine scenario for the
  printed advice.

  Lands on main (1.4.x) under the user's 2026-08-18 ruling: a fix belongs in v1. This is
  a safety defect in behaviour ONEUP-0110 made live, not a feature request.
  Resolved (2026-08-18) in 4040e00. The window splits the validated list and
  restarts only the safe half; the engine's printed advice makes the same split.
  The @@SERVICES@@ marker is unchanged — §5.1 freezes it during 2.0 and the split
  is advice, not a contract change.

  Session-critical is a definition rather than a list: any unit whose restart
  would end the graphical session, kill OneUp itself, or break the authorisation
  agent running the restart. The display manager is resolved from the
  /etc/systemd/system/display-manager.service symlink at call time, with literal
  names as a fallback — a hardcoded list alone would repeat ONEUP-0110's defect,
  and this machine resolves to display-manager-legacy, which no list of mine
  would have contained.

  Test first and red before green on both halves. The GUI scenario failed on
  three assertions with the hazard live: a mixed list restarts the safe units and
  no critical one, and an all-critical list restarts nothing and leaves the banner
  up. The engine scenario asserts the split in the printed advice, and its mock
  now prints BARE unit names where it printed "foo.service bar.service" — a shape
  no real system produces, and the same fiction that hid ONEUP-0110 for months.

  ONEUP-0110's own scenario had to change: it asserted dbus and user@1000 reach
  systemctl, which is now precisely what must not happen. It feeds safe bare names
  instead and keeps the '@' coverage through getty@tty1. A test written two hours
  earlier was pinning behaviour this item forbids, which is worth remembering the
  next time a fix looks self-contained.

  Wording corrected before commit rather than after: the draft said restarting
  these "would log you out and close this window", which is true of
  display-manager and user@1000, false of polkit, and loose for dbus and
  systemd-logind. All three strings now say "break or end your desktop session".
  wording-and-translation.md §4 treats an unearned claim as a correctness bug.

  Docs: security.md gains §4.6 — a privileged command may be correct and still be
  unsafe to run, with the general rule that a guard checking only shape will pass
  a well-formed command that should never be issued. Its call-site table names the
  exclusion and What checks this gains a row. marker-protocol.md §4.11 records
  that the field carries names a consumer must not act on.

  local-CI.sh green — engine 283/0, GUI 321/0, bump 12/0, docs 18641/0.
  **Layman:** The "Restart services" button could have logged you out and closed the window mid-restart. It now restarts only what is safe and tells you when a reboot is the clean way.
  Kind: fix.
  Source: user-question-2026-08-18.

- ✅ [ONEUP-0113] **Decide whether OneUp's standards owe the global version marker.**
  Raised by a review lane during the 2026-08-18 standards-alignment gate on
  docs/standards/documentation.md, and filed rather than fixed because the gate hit
  its cap (3 loops for a standard) and the fix is a nine-file mechanical change
  with a checker implication.

  The facts, verified: ~/.claude/standards/README.md § Versioning says "Each
  standard carries a version marker in its first-line HTML comment", with the form
  `<!-- ants-coding-standards: 1 -->`. The global standards do carry one —
  coding.md and testing.md both open with theirs. NONE of OneUp's nine standards
  does; docs/standards/coding.md opens with `# Coding Standard`.

  The question is whether that rule reaches a project-owned standard at all.
  documentation.md §1.2 now says the global set governs where this project states
  nothing, and this project states nothing about version markers — which argues it
  binds and all nine are in breach. Against that: § Versioning reads as a rule
  about the global set's OWN files, and the marker's purpose there is that tooling
  reads it. Nothing in OneUp reads one.

  Settling it needs a decision, not a sweep:

  1. If it binds — add the marker to all nine, pick each file's version, and decide
  whether tests/docs-check.py should enforce presence (which would make the
  whole set red until the markers land, so the order matters).
  2. If it does not — say so in documentation.md §1.2's list of what OneUp
  inherits, so the next reader does not re-derive the question. That list
  already names what binds; this would be the first entry recorded as NOT
  binding, and the reason belongs with it.
  3. Or ask upstream whether § Versioning is scoped to the global set, which is the
  cheapest route to a correct answer and the one that fixes it for every project
  rather than for this one.

  Not urgent: nothing is broken today and no check fires either way. It is filed so
  the question is not rediscovered by the next gate, which is what a filed tail is
  for.
  **Layman:** A question the docs review turned up and could not settle in the time it had: whether our rule files need a small version stamp at the top, the way the machine-wide ones do.
  Kind: doc.
  Source: review-contract-2026-08-18 loop 3, filed at the cap.
  Resolved (2026-08-19): it does NOT bind, and option 3's "ask upstream" was
  not needed — the upstream documents answer it between them. Settled on the
  global README's own test, "does a parser bind to it?"

  The only consumer of a first-line marker on this machine is
  .githooks/check-copied-standards, and on a PROJECT file it reads a mirror
  marker or an OWNED-HERE marker, never a version. The version marker is what
  that check strips from the OWNER's side when diffing a mirror
  (README § The public-repo mirror: "It is verbatim, less the owner's
  first-line version marker"). So § Versioning is the global set's own
  bookkeeping.

  Two further facts, both verified rather than reasoned. README § The three
  cases names wording-and-translation.md — OneUp's own file, by name — as an
  example of a standard a project owns outright, and calls that case correct.
  And running the hook against this repo reports "clean": no OneUp standard
  scores as a copy or a partial, so none owes an OWNED-HERE marker either.

  Recorded in docs/standards/documentation.md §1.2, which needed it because
  that section's own displacement rule makes silence mean the global file
  binds — so leaving it unstated was itself an answer, and the wrong one. It
  is the first global rule that section records as NOT binding, so it carries
  its evidence rather than a bare verdict. No marker was added to any of the
  nine, and tests/docs-check.py gained no rule.

- ✅ [ONEUP-0114] **A documentation-only push runs the documentation gates, not the whole suite.**
  Requested by the user 2026-08-18: "That pre-push hook for documents should only
  relate to documents and in theory should be a very quick run."

  githooks/pre-push runs ./local-CI.sh unconditionally. For a markdown-only push
  that spends roughly ninety seconds on the engine suite, the GUI smoke test,
  py_compile, shellcheck, ruff and packaging validation — none of which can read a
  .md file — to reach the one gate that can.

  There is no remote pipeline behind it either: .github/workflows/ holds only
  release.yml, triggered on tags ['v*'], so a push to main fires no GitHub CI at
  all. The whole gate for a branch push is the local one.

  WHAT THE FAST PATH RUNS, and the rule is "every gate that can read a markdown
  file", not "the docs one":

  - tests/docs-check.py — the documentation rules. 0.07 s.
  - The version lockstep — CHANGELOG.md is one of the six version sites, so a
  markdown edit can break it.
  - tests/bump-test.py — bump.py rewrites the CHANGELOG heading and both compare
  links, so a malformed [Unreleased] surfaces here. 0.05 s.

  Measured, all three together are well under a second, which is why none is traded
  away for speed. Skipped: the engine suite, the GUI smoke test, py_compile,
  shellcheck, ruff, desktop/AppStream validation and the AppImage build.

  WHERE THE LOGIC LIVES. local-CI.sh gains a --docs mode and keeps owning what each
  gate is; the hook only decides which mode to ask for. Putting the gate list in
  the hook would be a second copy of a fact local-CI.sh already owns
  (docs/standards/documentation.md §9), and the two would drift.

  FAIL-SAFE DIRECTION. The hook takes the fast path only when it can prove every
  changed path ends in .md. A new remote branch, an unreadable range, a push it
  cannot resolve — all fall back to the full run. A wrong guess must cost time
  rather than coverage, which is the only safe way round for a gate.

  Test: exercise the hook against two real ranges from this repo's history — a
  markdown-only one and one touching updater.py — and assert the first takes the
  fast path and the second does not.
  **Layman:** Pushing a documentation change no longer waits about a minute and a half for the app's tests to run. It checks the documents instead, which takes under a second.
  Kind: chore.
  Source: user-request-2026-08-18.
  Resolved (2026-08-24): the mode selection and the fast path were
  already in place — githooks/pre-push reads the pushed range and asks
  local-CI.sh for --docs when every changed path ends in .md, and
  `docs/standards/workflow.md` §6 documents it. What was missing was the
  test this bullet names, so that is what this change adds.

  tests/run-tests.sh now probes the real hook against the two real ranges
  named above: 090a11b (README.md + ROADMAP.md) takes the fast path,
  16153cc (update_system.sh and two .py files among its markdown) does
  not. A third check locks the fail-safe direction — a new remote branch,
  which has no base to diff, falls back to the whole suite.

  No gate runs during the probe. The hook invokes local-CI.sh at `git
  rev-parse --show-toplevel`, so GIT_WORK_TREE points at a throwaway
  directory holding a stub that echoes the mode, while GIT_DIR still
  points at the real object store — so the ranges resolve against real
  history rather than a fixture, and the assertion is on what the hook
  ASKED for.

  Mutation-checked rather than assumed. Forcing docs_only=false reddens
  the markdown case; treating every path as .md reddens the code case;
  the new-branch case survives either singly because two guards defend
  it, and goes red when both are removed, so it is redundant rather than
  vacuous.

  This is the suite's one scenario that needs git and a full clone. It
  skips loudly when either is absent, and the file header now says so
  rather than claiming no dependencies beyond bash and coreutils.

  Verified: ./local-CI.sh green.

- ✅ [ONEUP-0115] **Offer the reboot instead of naming services the app refuses to restart.**
  Asked by the user 2026-08-19, following ONEUP-0111.

  ONEUP-0111 made the window refuse to restart a session-critical unit and advise a
  reboot in words. Where the whole list is session-critical that leaves a dead end:
  the *Services should restart* banner appears, its button opens an information
  dialog naming units the app will never touch, and the only control is OK. The
  reboot the dialog recommends is a button the user has to notice for themselves —
  and in that state the reboot banner is not even shown, because on_finished
  treats REBOOT and SERVICES as mutually exclusive.

  The rule the user gave: where the honest advice is a reboot, offer the reboot.
  Do not recommend a restart and then make the user find the control.

  What changes, and nothing in the marker contract does — the split stays advice
  (marker-protocol.md §5.1 freezes @@SERVICES@@ during 2.0):

  1. The window splits the service list at banner-drawing time, not only inside
     the button handler. All units session-critical -> the reboot banner is shown
     and the services banner is not. Some safe, some not -> both banners, so the
     safe half can be restarted now and the reboot is one click away for the rest.
     Only-safe -> unchanged.
  2. restart_services()'s all-critical branch stops being an information dead end.
     It asks, and Yes reboots.
  3. The engine's printed advice makes the same recommendation for someone running
     update_system.sh in a terminal: a REBOOT is recommended, rather than a bare
     "Reboot instead:" list under a "no reboot needed" heading.

  Test: GUI scenarios for the all-critical and mixed banner states and for the
  all-critical handler offering a reboot, plus the engine's printed wording.
  ONEUP-0111's own all-critical assertions change — they pin the dead end this
  item removes.

  Lands on main (1.4.x): a fix under workflow.md §1.1's 2026-08-18 widening.
  Resolved (2026-08-19). The window splits the service list when the banners
  are drawn, not only inside the button handler, and offers what the user can
  actually act on: every unit session-critical -> the reboot banner and not the
  services banner; a mixed list -> both, so the safe half restarts now and the
  reboot is one click away. restart_services()'s all-critical branch asks and
  reboots instead of dead-ending in an information dialog. The engine prints
  "A REBOOT is recommended" in the same words the reboot path uses.

  The marker contract is untouched: @@SERVICES@@ still carries every name and
  @@REBOOT@@ still says no, because `zypper needs-rebooting` did not ask for one.
  The new engine scenario asserts both, so testing.md §5's invariant 3 is proved
  still to hold rather than assumed — the change is to the advice, not to what
  the engine claims it earned.

  One reuse rather than a second copy: Updater._service_units is now the single
  filtered list both the banner and the button read. ONEUP-0110 hid for months
  precisely because the banner was drawn from the RAW marker while the handler
  acted on a filtered copy, and the two could disagree with nothing on screen to
  show it. security.md's What-checks-this records that nothing catches a future
  edit re-reading the raw payload in one of them.

  Test first and red before green on both halves: five GUI assertions failed with
  the dead end live (the all-critical banner state, the mixed banner state, the
  safe-only count, and the handler offering a reboot), two engine assertions
  failed on the printed advice. ONEUP-0111's own all-critical assertions changed —
  they pinned the dead end this item removes; what they now assert is the part
  that must never soften, that no session-critical unit reaches systemctl.

  local-CI.sh green: engine 289/0, GUI 327/0, bump 12/0, lint, packaging, version
  lockstep and documentation all pass.
  **Layman:** When the only things left to restart would log you out, OneUp now offers the Restart-computer button instead of listing them and leaving you stuck.
  Kind: fix.
  Source: user-request-2026-08-19.

- ✅ [ONEUP-0119] **Correct oneup-2.0.md's G1/G2 passage, which credits the payload conversion to ONEUP-0032.**
  Found by the ONEUP-0072 gate (loop 6) while verifying that spec's §8 doc-edit
  list. Filed rather than fixed because it is a neighbouring document's defect
  and that run's subject was ONEUP-0072.

  The passage headed "Why that distinction is not pedantry" reads "ONEUP-0032
  lands *after* the engine rewrite (§5.2) and, by §5.1, converts the `@@HINT@@`
  and `@@REMEDY@@` payloads to codes". The payload conversion is ONEUP-0072's,
  not ONEUP-0032's — stale from before the 2026-08-03 split that created
  ONEUP-0072 out of ONEUP-0032. It also carries the narrow HINT/REMEDY framing
  that ONEUP-0072 §3.1 overturns and that §4, §7's G10 row and (as of
  2026-08-19) §3 item 1 of the same document have all been widened past.

  Rule 14: corrected provenance, so the No branch — no gate re-arms.
  Resolved (2026-08-19): the passage now credits ONEUP-0072 and carries
  the wide framing — "**every** engine payload the window renders as its own
  wording", with the narrow `@@HINT@@` / `@@REMEDY@@` pair named as what it is
  wider than, citing ONEUP-0072 §3.1. That matches §5.1, §5.2's build order and
  §7's G10 row, all three of which already read the wide way.
  The two loop-log rows (1 and 8) that also say ONEUP-0032 were left as written:
  a loop log records what each pass found, and back-dating it destroys the thing
  it is kept for (`documentation.md`).
  Rule 14: corrected provenance — the No branch, no gate re-armed. Nobody builds
  a different line from the fix; §5.2 and G10 already named ONEUP-0072.
  **Layman:** One sentence in the 2.0 design plan names the wrong work item as the one that changes the engine's messages.
  Kind: doc-fix.
  Source: review-contract loop 6 on ONEUP-0072, 2026-08-19.

- ✅ [ONEUP-0120] **Drop "(to be written)" from oneup-2.0.md §1's four spec rows — all four exist.**
  Found while picking up §5.2's build order. §1's table annotated
  ONEUP-0034, ONEUP-0064, ONEUP-0027 and ONEUP-0032 as
  *(to be written)*. All four specs exist — ONEUP-0034 and ONEUP-0027
  are Status: Reviewed, ONEUP-0032 and ONEUP-0064 are Status: Draft.

  Nothing caught it because the cited paths resolve: docs-check.py
  checks that a cited path exists, and each of these now does. The
  false part is the parenthetical beside it, which no check reads.

  It matters because documentation.md §3 makes Status the thing that
  decides whether implementation may start, and §1 is the table a
  session reads first. A reader taking it at face value would set out
  to write ONEUP-0034's spec — the next item in §5.2's order — instead
  of implementing against the Reviewed one that is already there.

  Rule 14: corrected status, no instruction changed — the path each row
  cites is unchanged and still correct. The No branch; no gate.

  Resolved (2026-08-19): the four annotations removed, nothing else in
  those rows touched.
  **Layman:** The 2.0 plan's contents table said four design documents still had to be written; all four have existed for a while.
  Kind: doc-fix.
  Source: in-session-2026-08-19, found while starting the 2.0 build order.

- 📋 [ONEUP-0121] **OneUp has no stated signs of success for the two things it exists to do.**
  Filed as considered, not planned: `adopt-project` diagnoses and obliges
  nobody, and whether to act on this is the user's call, not a session's.

  Run twice on 2026-08-19 with independent cold readers and different
  candidate sets (2 files, then 14). Both returned the same verdict:
  purpose YES, signs of success NO — which puts the project in state 1 by
  `~/.claude/workflow.md` §1, against a claim of state 5 (two items in
  flight). Full report, including what the two runs measure about the
  skill itself: `~/.claude/docs/adopt-project-oneup-2026-08-19.md`.

  The second reader enumerated nine product dimensions of the stated
  purpose. Four are covered by real criteria — a subject, a condition and
  a bar the shipped product could be tested against:

    - never claim an outcome it did not earn (`testing.md` §5)
    - the window never becomes root, one authentication
      (`security.md` §1.1, `oneup-2.0.md` G4)
    - usable without sight (`ui-and-accessibility.md` §1, §7)
    - plain language (`wording-and-translation.md` §1 — weakly; a
      pass/fail with no method)

  Three are covered by nothing at all:

    - running the five tasks THE WAY openSUSE documents. README specifies
      what each task runs; no bar says that is right, or that it stays
      right as zypper's output changes — which `workflow.md` §1.1 already
      names as a live risk.
    - working unattended on the weekly timer. The self-disabling failure
      path is specified in detail and judged by nothing.
    - the engine being usable standalone in a terminal.

  And two are partial: the freeze test in `workflow.md` §1.1 is a genuine
  product-level bar but names three of the five tasks (orphans and cache
  have none), and `oneup-2.0.md` G8's packaging bar is scoped to the 2.0
  tag rather than to what users run today.

  The point worth keeping: the supporting qualities are well specified and
  the headline claims are not. README says "It's the knowledge, not the
  GUI, that's the point", and the knowledge is the one dimension with no
  criterion. The documentation is not thin — twelve standards, and the
  accessibility bars are strong enough that the shipped product measurably
  fails them and the document says so. The gap is not volume.

  Not a defect and not a criticism. A project can be shipped, working and
  useful in state 1. What it blocks is `check-queue` (`workflow.md` §5's
  3→4 gate), which matches signs of success to roadmap items on an `S&lt;n&gt;`
  id — and this project has no signs carrying ids, so that gate cannot run
  here at all.

  What would close it is a conversation, not an edit: `workflow.md` §3
  discovery. Deliberately not started — `adopt-project` forbids chaining,
  on the grounds that the project's first real session on this should not
  be one that has already formed a view.
  Moved to planned (2026-12-22, considered-items review the user asked for).
  Nothing technical blocks it. It needs one short conversation with the
  user about how we would know OneUp updated a machine correctly; the
  answers are then written down as signs of success with ids.
  **Layman:** Nothing written down says how we would know OneUp actually updates a machine correctly — which is the whole point of it.
  Kind: investigate.
  Source: adopt-project, two independent runs, 2026-08-19.

- 🚫 [ONEUP-0122] **Decide whether the window parameter crossing every gui module boundary should be type-annotated.**
  ONEUP-0034 turned each subsystem's methods into module-level functions taking the
  window as their first parameter, so that parameter now crosses a real module
  boundary -- and `docs/standards/coding.md` §3 requires an annotation on anything
  that does. Every other parameter and return kept the annotation it already
  carried; `win` has none.

  The reason it is not simply an oversight: annotating it means naming
  `oneup.gui.window.Updater` inside `run.py`, `tray.py`, `auth.py`, `autostart.py`,
  `banners.py`, `rollback.py`, `app_update.py` and `diagnostics.py` -- and
  ONEUP-0034 §4.3 rule 2 says none of those may import `window.py`, precisely so
  the split does not become a ring of files that can only be read together. A
  `typing.TYPE_CHECKING` import is the standard way round it and costs nothing at
  runtime, but it puts the name in every file's import block, which is the
  textual half of what rule 2 is protecting.

  Three options, and this bullet does not pick one: (a) leave it, and say so in
  coding.md §3 as a stated exception rather than a gap; (b) `TYPE_CHECKING`
  imports, accepting the textual coupling; (c) a `Protocol` in a leaf module
  naming only the attributes each subsystem actually touches, which annotates the
  boundary without naming the window at all -- more honest about the real
  contract, and more work.

  Not urgent. It changes no behaviour and nothing is currently wrong; what it
  settles is whether coding.md §3 has an exception or a breach.
  Decided by the user (2026-10-11): no type annotations. With
  ONEUP-0139's mypy trial (229 errors, 0 real defects) the work buys
  no user-visible benefit. Closed with ONEUP-0139.
  **Layman:** A small typing detail the package split left open — worth a decision, not necessarily a change.
  Kind: refactor.
  Source: in-session-2026-08-20 (implementing ONEUP-0034).
  Lanes: gui.

- ✅ [ONEUP-0123] **The ghost button's rest border does not clear 3:1 on the warning banner's tint.**
  Found while implementing ONEUP-0064/0076 and deliberately NOT fixed there,
  because fixing it would have meant authoring a palette key neither spec
  names — which ONEUP-0027 §4.7 would then fail as uncovered.

  ONEUP-0076 §4.3 moves `ghostbd` to clear 3:1 against `card`: #8f959c at
  3.02:1 light and #5e6570 at 3.09:1 dark. Its INV-8 measures it there, and
  §4.3's row and INV-8's own Test clause both name `card` as the surface,
  so the shipped values conform.

  But ONEUP-0064 moved `retry_btn` into #WarnBanner, and that banner's
  ground is a two-stop alpha wash rather than the card. Composited over the
  card at each stop, the same border measures:

    light  #8f959c on #fbf0d9 / #fefcf7   2.67:1
    dark   #5e6570 on #3d3523 / #1b1c1d   2.06:1

  Both below the 3:1 an ink-or-boundary colour is held to. Nothing is red:
  INV-8's surface set is `card`, so the suite is honest about what it
  checked rather than silently passing something it did not.

  Two things this is NOT. It is not a focus defect — the focus cue on that
  button derives from the banner tint correctly (`warnfocusfill`, measured,
  3.08:1 both palettes). And it is not a regression: before ONEUP-0064 the
  same border measured 1.62:1 and 1.76:1 on the card, so every surface it
  lands on is better than it was.

  The fix is a per-surface ghost border, which means a palette key and a
  qualified selector — the same shape ONEUP-0076 §4.2 uses for the focus
  rows. That belongs with ONEUP-0027, which authors six more palettes and
  owns §4.7's key coverage, rather than bolted onto a shipped item.
  Shipped 2026-10-22 (9a19baa test, 503fa77 fix), on v2 alone: on
  main Retry sits on the card. Measured first: only the four dark
  themes still failed (2.36-2.44:1); the light ones cleared 3:1 since
  ONEUP-0027 moved ghostbd. Fixed with a derived key rather than an
  authored one: warnghostbd keeps ghostbd where it clears 3:1 on both
  wash stops, else the smallest blend that does. A banner-qualified
  rule applies it, restating :hover and :disabled, and the overlay
  restates its own colours. contrast.py measures it on the warning
  ground. The gui-smoke check probes real pixels in a fresh process,
  because inside the suite QTest.mouseMove sends the button no Enter.
  **Layman:** The thin outline around the "Retry failed steps" button is fainter than it should be, because that button now sits on the amber warning strip rather than on the plain card behind it.
  Kind: accessibility.
  Source: in-session-2026-08-21.

- ✅ [ONEUP-0124] **A finished auth probe can outlive its window and traceback at interpreter exit.**
  Pre-existing, and confirmed so rather than assumed: `git stash`ed the whole
  ONEUP-0064/0076 change and reproduced it on the untouched tree.

  `_query_auth_status` starts a QProcess and connects its `finished` signal to
  a lambda that reads the process back. At interpreter exit the C++ QProcess
  can be destroyed before the queued signal is delivered, so the lambda runs
  against a deleted object:

    RuntimeError: libshiboken: Internal C++ object
    (PySide6.QtCore.QProcess) already deleted.

  Harmless in the app itself — it needs the object graph to be torn down while
  a probe is still in flight, which is teardown, not use. It shows up in
  `tests/gui-smoke.py` and in any ad-hoc script that builds an Updater and
  exits promptly.

  Why it is worth fixing anyway: it prints AFTER the suite's own
  "Passed: N Failed: 0" banner and the exit code stays 0, so the suite reports
  green with a traceback under it. That is exactly the shape that trains a
  reader to skim past tracebacks, and a real teardown failure would land in the
  same place and read the same way.

  Likely fix is a guard in the slot — `sip`/`shiboken` validity check, or
  disconnect on window close — plus whatever the same pattern needs in
  `run.py`'s `_on_size_finished`, which fails identically (seen once, same
  run: `size_failed()` on a deleted QPushButton).

  Not fixed in ONEUP-0064/0076 because it is unrelated to either — surgical
  changes, and this needs its own regression test that a torn-down window
  emits nothing.
  Resolved (2026-10-01) by ONEUP-0204's fix (main b6469fb, v2 e1a8dfd):
  the auth-status slot, and the size slot this item also named, now
  ignore a destroyed QProcess or window. Same root cause.
  **Layman:** When the test suite finishes, it prints a scary-looking error after the results. Nothing is actually broken — but a real failure could hide behind it, so it is worth silencing properly.
  Kind: fix.
  Source: in-session-2026-08-21.

- ✅ [ONEUP-0125] **Bring README.md up to date with the features it had stopped naming.**
  Checked every claim in README.md against the tree rather than reading it. The
  claims all held: the four Settings labels it cites ("High contrast", "Text
  size", "Passwordless", "Automatic updates") all exist, "two minutes" matches
  REFRESH_TIMEOUT=120, the "Restart" button is the reboot banner's "Restart now",
  and the run history is the last-run line backed by the history file. Nothing
  was stale.

  What was missing was three user-visible features the README had never caught
  up with:

    * "Show download size" on the system task — the button exists in the task
      row and the engine's --size mode backs it, and a user on a metered
      connection had no way to learn it was there.
    * "Retry failed steps" — a real button in the main window.
    * The Repositories dialog, which can enable, disable and remove a source.

  Added as three bullets in the existing voice. No path is backticked, so
  CLAUDE.md §4's rule about v2-only paths in the four documents docs-check.py
  scans is not engaged. Verified with tests/docs-check.py: 20396 checked, 0
  failed.
  **Layman:** The README now mentions three things the app can already do that it never told you about.
  Kind: doc.
  Source: user-request-2026-08-22.

- ✅ [ONEUP-0127] **Re-gate ONEUP-0054 before the Python engine is built — §4.1.1 changed.**
  ONEUP-0044 added `hold.state` and `go.request` to §4.1.1's pinned state-file layout, and
  corrected "the two state files" to four in §4.1 and INV-13. That changes what the Python
  engine's implementer must build, so it re-arms CLAUDE.md rule 14's gate: the document's
  `Reviewed` stamp no longer covers its current text.

  `docs/reference/marker-protocol.md` §8 took the matching change and is part of the SAME
  gate, not a second one: it is one contract described in two places, and gating them apart
  is how the two descriptions drift. Its §8 now names four state files instead of two and
  records that `--hold` changes stream ORDERING (one `@@DONE@@` per process, at the true
  end) while changing no field layout, so §5.1's freeze is intact.

  Not run at the time on purpose. Rule 14 requires the gate BEFORE implementation, and
  ONEUP-0054 is still planned, so nothing has been built under the stale stamp. Running a
  full cold review of an 800-line spec inside a fix for a different item would also have been
  the wrong scope.

  The drift is mechanically visible rather than resting on this bullet: `spec_query`
  mode:"gate_drift" reports the spec as stale with the commit that did it.

  Do this before ONEUP-0054's implementation starts, not before its next edit.
  Resolved (2026-08-24): review-contract, genre pinned spec, two loops, three cold
  lanes each. 15 verified, 15 fixed, 1 dismissed. Commits 068ca74 and b01bd60.

  Loop 1 (8 verified) was drift the intervening items left behind, and all three
  lanes independently found the same four. INV-4 named a scenario ONEUP-0085 had
  renamed, so the invariant pointed at nothing. §4.4 said the suite reaches the
  engine at three places; ONEUP-0044 made it four, and an implementer wiring
  stage 1's two overrides would have left the --hold scenario launching v1
  forever, leaving §4.1.1's whole hold contract untested against v2 with G1
  green. §4.1 assigned the window-side LOG_DIR rename to ONEUP-0034, which had
  shipped without doing it. And §4.2's "the table places every function" was
  false by twelve, the costly pair being hold_for_go_ahead/adopt_go_ahead —
  §4.1.1's own contract with no module. Plus: the privileged-call-site guard had
  no disposition against a Python engine, stage 2's row never mentioned the exit
  codes it was promised to pin, and §4.1.1 said an invalid go.request is "treated
  as absent" when adopt_go_ahead refuses and the refusal ENDS the hold.

  Loop 2 (7 verified) reached the cap, and it is a VIOLENT cap: 5 of the 7
  landed on text loop 1 wrote, every one in text a fix added. The two
  pre-existing ones are the run's most valuable. ONEUP_ENGINE_CMD was pinned by
  name and default but never by encoding, and a Bash array cannot cross a process
  boundary — a harness and a suite settling that differently make G2 diff v1
  against v1 and go green, which is the single failure this gate exists to
  prevent. And §4.1.1's "Two rules v2 must keep" omitted the hold's third exit,
  the kill -0 "$WINDOW_PID" poll, so a Python hold would keep a
  root-authenticated engine waiting to the ceiling after its window died, with
  no marker to show for it.

  Not to be re-gated. At 671 lines it is the smallest of its recent siblings, so
  size is not the problem; a third cold read would be repairing the second. It
  goes to implementation, which exercises the contract against real code.
  ONEUP-0054 stays Status: Reviewed — ready to implement.

  Verified: local-CI green. run-tests 305/0, gui-smoke 442/0, imports 7/0,
  bump 12/0, docs-check 20933 checked / 0 failed.
  **Layman:** A design document was updated, so an independent reviewer should read it again before anyone builds from it.
  Kind: doc.
  Source: in-session-2026-08-23, consequence of ONEUP-0044's implementation.

- ✅ [ONEUP-0131] **Silence the Qt teardown traceback the window suite prints after its summary.**
  `python3 tests/gui-smoke.py` prints `QProcess: Destroyed while process ("bash")
  is still running.` and a `RuntimeError: libshiboken: Internal C++ object
  (PySide6.QtWidgets.QPushButton) already deleted.` AFTER its summary line. The
  suite reports 442 passed / 0 failed and exits 0, so `local-CI.sh` is green and
  nothing is broken.

  Verified pre-existing on 2026-08-25, not introduced by ONEUP-0054 stage 2: run
  against the tree at 2a9e52a (the commit before stage 2's code landed) it prints
  the identical output — 442/0, exit 0, one traceback — as it does at stage 2's
  head. Recorded because the traceback is the last thing on screen after a passing
  run, so it reads as a failure and invites an investigation that has already been
  done.

  The cause is interpreter-shutdown ordering: a QProcess and a widget outlive the
  Python objects that own them. The fix is teardown discipline in the suite — hold
  a reference, or close the process explicitly — not a change to the app.

  Do not chase it as a defect unless the suite starts reporting a non-zero
  Failed count or a non-zero exit.
  Resolved (2026-10-01) by ONEUP-0204 (main b6469fb, v2 e1a8dfd): the
  window suite prints nothing after its summary; it reaps its probes and
  the slots ignore destroyed objects.
  **Layman:** The window tests pass, but print an alarming-looking error after the results. It is harmless; tidy it so nobody wastes time on it.
  Kind: test.
  Source: in-session-2026-08-25 (verified while closing ONEUP-0054 stage 2).
  Lanes: tests.

- ✅ [ONEUP-0135] **The suite's systemctl mock never reports PackageKit inactive.**
  `setup_common`'s mock is `[[ "$1 $2" == "is-active packagekit" ]] && exit 3`
  with the comment `# inactive`, and the engine calls `systemctl is-active
  --quiet packagekit`. `$2` is `--quiet`, so the guard never matches and the
  mock falls through to `exit 0` — ACTIVE. Measured against the mock directly.

  Consequence: every scenario takes `release_zypper_lock`'s active branch and
  pays a `sudo systemctl stop packagekit`, and the inactive branch — the
  ordinary case on a machine with no PackageKit running — is exercised by
  nothing. Found while proving --size parity for ONEUP-0054 stage 4, where a
  by-hand mock keyed on the whole argv drives both branches identically.

  Not fixed here: changing `setup_common` changes every scenario's sudo call
  count at once, which is its own change with its own blast radius.
  Resolved (2026-10-11, v2): setup_common's systemctl mock now keys
  on the words (is-active ... packagekit), not their positions, so it
  answers inactive as its comment always said. A new scenario drives both
  branches through the shared mock: red first (inactive case stopped
  PackageKit), green 427/0 after, and an inverted engine check fails all
  four. No other scenario's counts changed. v2 only: tests-only, main frozen.
  **Layman:** A test stand-in meant to say a background updater is switched off actually says it is running, so the switched-off case is never tried.
  Kind: test.
  Source: in-session-2026-08-25 ONEUP-0054 stage 4 step 9.

- ✅ [ONEUP-0136] **Declare the project's 100-column YAML limit so yamllint stops measuring against its own 80.**
  Added `.yamllint` at the root. Without it the tool used its own 80-column
  default, while `coding.md` §2.1 sets 100 and `pyproject.toml` sets ruff's
  `line-length` to match. Twelve of the fourteen line-length findings were lines
  already inside the project's own limit; the two real breaches were
  `.github/FUNDING.yml:2` (an unbreakable documentation URL, now covered by
  `allow-non-breakable-words`) and `release.yml:50` at 139 columns, wrapped.
  Nothing else is relaxed — `document-start` and `truthy` still fire.
  Registered in `files-and-naming.md` §1, whose closed-root rule this touches.
  **Layman:** A style checker was complaining about YAML lines that were already the right length for this project.
  Kind: chore.
  Source: check-code --tree 2026-08-31.

- ✅ [ONEUP-0137] **Pin the three GitHub Actions to commit SHAs instead of mutable major tags.**
  `actions/checkout@v7`, `actions/setup-python@v7` and
  `softprops/action-gh-release@v3` were all major tags, which a publisher can
  repoint at any commit. Each now carries the SHA with a trailing `# vX.Y.Z`
  comment, and that comment is what the `dependencies.md` sweep compares.
  Verified behaviour-preserving: every one of the three major tags resolved to
  exactly the SHA pinned, so no version moved. Also set
  `persist-credentials: false` on checkout (zizmor `artipacked`) — the workflow
  pushes nothing, so the job token had no reason to sit in `.git/config` for the
  AppImage build to read. Snapshot in `dependencies.md` updated; the `v3.0.2`
  recorded there was already stale, `@v3` having moved to `v3.0.3` upstream.
  **Layman:** The release build now names the exact code it runs, so nobody upstream can swap it out underneath us.
  Kind: security.
  Source: check-code --tree 2026-08-31 (zizmor unpinned-uses, High).

- ✅ [ONEUP-0138] **Stop `self.scroll` shadowing the inherited `QWidget.scroll()` in the repo dialog.**
  `RepoManagerDialog` assigned `self.scroll`, which shadows Qt's inherited
  `QWidget.scroll(dx, dy)`. Nothing read it, so there was no live defect — but any
  later `self.scroll(0, 10)` would have raised TypeError. Renamed to
  `repo_scroll`, matching `detail_scroll` in `task_row.py`. Blast radius was one
  line: nothing in `oneup/`, `tests/` or `docs/` referenced it, and ONEUP-0034
  §4's symbol table for this module does not name it. Also renamed two unused
  lambda varargs in `tests/gui-smoke.py` to `*_ar` (vulture).
  **Layman:** Renamed an internal field that was quietly hiding a built-in Qt function of the same name.
  Kind: fix.
  Source: check-code --tree 2026-08-31 (mypy method-assign).

- 🚫 [ONEUP-0139] **Decide whether OneUp wants a type-checking posture at all — mypy finds 229 errors and 0 real defects.**
  There is no mypy or pyright config, no type-check gate in `local-CI.sh` and
  nothing in `coding.md`. Run unconfigured it returns 229 errors in 16 files.
  All were triaged against source and NONE is a runtime defect: 68 are PySide6
  shorthand enums and `bytes(QByteArray)` the stubs do not model, 20 are
  narrowings that hold by construction (`self.parent()`, `QApplication.instance()`),
  14 are variable-reuse and tuple-arity inference limits, 4 are deferred
  module-level init, and 120 are in `gui-smoke.py`, which monkey-patches methods
  by design. Recorded in `.ants_review_falsepos.jsonl`.
  The question is whether a posture would pay for itself, not whether these
  specific findings should be fixed — they should not.
  Decided by the user (2026-10-11): OneUp takes no type-checking
  posture; mypy is not adopted. Closed with ONEUP-0122.
  **Layman:** A type checker has never been run here; it reports a lot, and every single report turned out to be the tool's limitation rather than a bug.
  Kind: investigate.
  Source: check-code --tree 2026-08-31 (mypy, unconfigured).

- ✅ [ONEUP-0144] **Repository aliases reach a privileged zypper refresh unvalidated, in both engines.**
  security.md §4 requires every value reaching a privileged command to be shape-
  checked at the boundary, and names repository metadata as untrusted. `valid_alias`
  exists and guards `disable_repo` only. Unguarded: `update_system.sh` refresh loops
  (the bulk and per-repo forms), `oneup/engine/repos.py` where the alias reaches a
  marker payload, and `oneup/gui/run.py`'s `@@REMEDY@@` handler, which forwards the
  alias to `--skip-repo=`. Not reachable to root today — both engines fail closed at
  `disable_repo` — so the live effect is the ONEUP-0110 shape: the retry fails
  identically with nothing on screen saying why. The package-name half of this class
  was fixed on 2026-08-31; the alias half was left because it spans three files and
  deserves one deliberate pass.
  Resolved 2026-09-18 (4b1e694): both engines check each alias with valid_alias in
  enabled_repo_aliases, where the list enters, and refuse an unsafe one out loud.
  The window checks a skip-repo remedy's alias before arming it. Scenarios in
  tests/run-tests.sh and tests/gui-smoke.py, each seen red first.
  **Layman:** A software-source name from the system is passed to a root command without being checked first.
  Kind: security.
  Source: review-code 2026-08-31, lanes engine-shell + engine-steps + gui-run.

- ✅ [ONEUP-0145] **Two engines can both own run.state, and the first to exit silently disables Stop.**
  `lock_holder` only catches a live zypper, which does not exist during the
  pre-flight, a flatpak-only run, or between passes. Both engines write `run.state`
  and set the owned flag; whichever exits first deletes it, and the survivor's
  `stop_pending` requires the file to exist, so Stop can never fire again. The
  window following the run also loses it. The machinery to prevent it already
  exists — `lock_holder`'s /proc liveness test — and is simply not applied to
  `run.state`'s own pid. Note the GUI's single-instance guard was tightened on
  2026-08-31, which narrows but does not close this: the engine is also runnable
  standalone in a terminal.
  Resolved (2026-09-19): fixed in both engines. main 8a352ae (Bash)
  and v2 de12a1d (Python). claim_run_state hard-links run.state into
  place and refuses the run when another live engine owns it (pid alive
  and its command line naming update_system or oneup.engine), so a
  second engine can no longer take over and delete the record. Tests:
  the live-owner refusal, and a dead or reused pid not blocking.
  **Layman:** If two updates start at once, the Stop button quietly stops working.
  Kind: fix.
  Source: review-code 2026-08-31, lane engine-shell.

- ✅ [ONEUP-0146] **The bulk flatpak query is used in the run where the check already abandoned it.**
  `flatpak remote-ls --updates` with no remote named abandons the WHOLE listing the
  moment any single remote cannot be summarised, and a local --no-enumerate origin
  never can. The check arm was fixed and records the measurement — six such
  leftovers on one box hid a real Discord update for weeks — and the run arm still
  carries the abandoned form in both engines, under a comment claiming it is the
  "same read-only check --check uses". The fix is to factor the per-remote loop out
  and call it from both, so the comment becomes true.
  Resolved 2026-10-02: both engines count Flatpak updates remote by remote in
  the run too — flatpak_updates in update_system.sh (main 897785a) and
  steps.flatpak_updates in the Python engine (v2). Regression scenario "the
  flatpak run counts updates even when one remote is unreadable", red then green
  against both engines.
  **Layman:** The Flatpak step can say "up to date" right after it updated something.
  Kind: fix.
  Source: review-code 2026-08-31, lanes engine-shell + engine-steps.

- ✅ [ONEUP-0147] **A pre-update snapshot that failed to create is reported as this run's rollback point.**
  The `snapper create` return code is discarded, so a create that failed on a full
  disk or a read-only subvolume falls through to a listing whose last row predates
  the update. `@@SNAPSHOT@@` is contractually the restore point taken BEFORE this
  run, and the window's picker offers it — rolling back to it discards everything
  since. Present in both engines. Keep the fallback for the listing; check the
  create's status and emit no SNAPSHOT marker when it failed.
  Progress (2026-09-25): Bash engine half on main 77a81e7 — the create's
  status is checked; no SNAPSHOT marker after a failed create; the listing
  fallback stays for a create that succeeds without printing a number.
  Two scenarios added to tests/run-tests.sh. Owed: the same fix in
  oneup/engine/__main__.py _pre_update_snapshot on v2, then merge main
  into v2 and run the suite with ONEUP_ENGINE_CMD="python3 -m oneup.engine".
  Resolved (2026-09-25): Python engine half on v2 2e3ae1f,
  same wording as main 77a81e7. Suite green under both engines.
  **Layman:** If taking the safety snapshot fails, the app offers you an older one and calls it this run's restore point.
  Kind: fix.
  Source: review-code 2026-08-31, lane engine-driver.

- ✅ [ONEUP-0148] **getpass.getuser() names the sudoers principal from the environment, not the real uid.**
  `getpass.getuser()` reads LOGNAME/USER/LNAME/USERNAME before consulting the
  password database; the Bash original uses `id -un`. Under `su otheruser` without
  `-`, which preserves the invoking user's USER, `--grant-auth` authenticates as
  otheruser and writes the NOPASSWD rule for the original user — a passwordless
  root-equivalent grant to a principal the operator did not name, while the current
  user's toggle silently reads off. One-line fix: `pwd.getpwuid(os.getuid()).pw_name`.
  Resolved 2026-09-18 (4b1e694): the rule's principal is
  pwd.getpwuid(os.getuid()).pw_name. The --grant-auth scenario now spoofs
  USER, LOGNAME, LNAME and USERNAME and asserts the real account; red first.
  **Layman:** The passwordless setup could write its permission for the wrong user account.
  Kind: security.
  Source: review-code 2026-08-31, lane engine-driver.

- ✅ [ONEUP-0150] **A refused go-ahead is reported as a clean success with no diagnostic anywhere.**
  `_adopt_go_ahead` is an authorisation check on a file a root process reads. A
  `go.request` carrying an unresolvable key collapses into the same arm as Cancel:
  no hint, no stderr line, no log entry, `@@DONE@@|ok`, exit 0. Refusing correctly
  and then reporting it as an ordinary cancel means a tampered or corrupted
  authorisation leaves no trace at all, and the window shows success for a run that
  never started. Emit an error and a hint on the refusal branch so it is
  distinguishable from the hold simply timing out.
  Resolved (2026-09-19, v2 de12a1d): a go-ahead that arrives and is
  refused ends with a stderr line, a HINT and @@DONE@@|errors (exit 1)
  in both engines, never the ok a Cancel ends with. ONEUP-0044 spec
  §4.6 and its failure-mode row were amended to match.
  **Layman:** If the app rejects a tampered instruction, it says the update finished fine.
  Kind: fix.
  Source: review-code 2026-08-31, lane engine-driver.

- ✅ [ONEUP-0151] **The marker-protocol emitter gate scans only the Bash engine, so the Python one is ungated.**
  `marker-protocol.md` claims `tests/docs-check.py` compares §3's marker table
  against the engine's emitter call sites both ways. That scan reads
  `update_system.sh` and has no hits for `oneup/engine`. The two lists agree today
  — the lane enumerated both by hand — so nothing is wrong yet; what is wrong is
  that the only automatic protection the contract claims does not cover the file
  replacing the one it does. Extend the scan to `oneup/engine/*.py` while both
  engines are in the tree. §3's "Emitted by" column and §5's file list still name
  Bash symbols; that half is review-contract's.
  Resolved (2026-09-21, v2 873a84a): `check_marker_table` now scans
  `oneup/engine/*.py` alongside `update_system.sh`, and the directory's
  absence on the Bash-only branch simply contributes nothing.

  It also gained a check this item did not ask for and that nothing else
  performs: a marker one engine emits and the other does not. The G2
  differential runs both engines against one transcript, so it cannot see a
  marker neither was asked to emit. Proven to bite by renaming a marker in
  the Python engine — it failed in both directions.

  The two lists do agree today, as this finding said.

  The documentation half this item explicitly handed to review-contract is
  filed as ONEUP-0206.
  **Layman:** The check that keeps the two halves of the app speaking the same language does not look at the new half.
  Kind: fix.
  Source: review-code 2026-08-31, lane engine-protocol.

- ✅ [ONEUP-0152] **Parser and emitter divergences between the two engines that the G2 differential may not catch.**
  Four, each small and each in the module the protocol calls its single point of
  truth. `parsers.py` uses `splitlines()`, which breaks on \\r, \\v, \\f and the
  Unicode separators where the Bash breaks on \\n alone — one \\r in a transaction
  log can fabricate a reboot reason. `markers.py`'s fraction regex ends in `$`,
  which accepts a trailing newline the Bash rejects. `if got:` drops both trailing
  PROGRESS fields on an integer 0. And the emitter substitutes nothing, so a \\n in
  a payload fabricates a whole line — ONEUP-0072 INV-2 plans an emitter guard and
  names `|` only, which is review-contract's half.
  Resolved (2026-09-21, v2 873a84a). Three of the four were live and are
  fixed; the fourth was not live.

  splitlines() → split("\n") in parsers.py. Proven: a bare \r beside an NVIDIA
  package fabricated "kernel driver modules" in a reboot reason, exactly as
  this finding predicted. \x0b behaves the same way and is also covered.

  The fraction pattern's `$` → `\Z`. `$` matches before a trailing newline, so
  it accepted "1/77\n" where the Bash `case` does not.

  The emitter now folds every line-breaking character to a space. Line breaks
  only: `|` is the field separator and every multi-field payload carries it,
  so rewriting `|` in marker() would destroy them — that guard belongs at
  field-construction level, which is what ONEUP-0072 INV-2 is for. Filed as
  ONEUP-0207.

  NOT live: `if got:` dropping both trailing PROGRESS fields. proc.py passes
  `str(got)`, so the guard sees "0", which is truthy. Changed to an emptiness
  test anyway and the field counts are now asserted, but the finding
  overstates this one.

  Tests: 6 assertions in tests/parsers-test.py, red against the reverted
  source. That suite now covers the emitter too and its docstring says so.
  **Layman:** Small differences between the old and new engines that could make them report different things.
  Kind: fix.
  Source: review-code 2026-08-31, lane engine-protocol.

- ✅ [ONEUP-0153] **isdigit() is not a valid guard for int() — eight marker handlers can throw in the read slot.**
  `"²".isdigit()` is True while `int("²")` raises; `isdecimal()` is the property
  `int()` needs. Because stdout and stderr are merged a spliced field can carry any
  character, and the throw lands inside `readyReadStandardOutput` — which
  `marker-protocol.md` §1.2 names as the thing that must not happen, since it aborts
  parsing and drops every remaining marker while the run carries on. Sites in
  `oneup/gui/run.py`: the STOPPING, CHECK, PROGRESS (counters and both byte
  fields), REFRESH, SNAPSHOTS and on_finished handlers, plus `_adopt_held_engine`.
  Resolved (2026-09-21): isdecimal(), not isdigit(), guards every int().
  Fixed as a class on both codebases rather than at the sites named here —
  main 61036f8, v2 873a84a — because isdecimal() is a strict subset of
  isdigit() and every such guard protects an int() or a numeric identity.

  The finding said eight handlers; there were eleven int-guarding sites in
  the window alone, and nine further modules carried the same pattern.

  One of them was not a crash and is the more serious half: @@SNAPSHOT_ITEM@@
  CAPTURES its id rather than int-ing it, and that id is interpolated into a
  root `snapper rollback`. A superscript digit cleared the capture, the
  picker's re-check and the rollback guard alike, with nothing thrown. It has
  its own assertion.

  Tests: 13 assertions in tests/gui-smoke.py on each branch, red on their
  assertions ("invalid literal for int() with base 10") against the old code,
  green after. Gates green on both branches.

  Collateral filed: ONEUP-0202 (security.md names the old guard — take that
  one first, it would propagate the defect) and ONEUP-0205.
  **Layman:** An odd character from the engine could stop the window following the rest of the update.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-run.

- ✅ [ONEUP-0154] **The warning banner's text and its button role can decouple within one run.**
  `_show_warning` sets the banner text but never resets the button role, so a
  pre-flight snapshot warning that sets the button to "Thin snapshots…" leaves it
  there when a later download failure replaces the text. The user then reads "A
  download failed — check your internet connection" above a button that thins
  snapshots. The remedy paths escape only because `on_finished` happens to re-set
  the text afterwards. Reset the role in `_show_warning` and have the two
  pre-flight callers re-arm it.
  Resolved (2026-10-11): 2402d8e on main, merged (ed9c2f5), then the v2
  half. _show_warning resets the button's role with its text; the two
  pre-flight callers pass theirs. v2 also: the generic "Some steps did not
  finish" banner keyed on isVisible, so a run ending while hidden to the
  tray overwrote the real warning; now isHidden.
  **Layman:** The warning message can end up above a button that does something unrelated.
  Kind: ux.
  Source: review-code 2026-08-31, lane gui-run.

- ✅ [ONEUP-0156] **A failed go.request write produces an unescapable modal-dialog storm.**
  `_adopt_held_engine` shows a warning box and returns False; `_wait_for_hold`'s
  200 ms timer then calls it again, the pid still matches, the write fails again,
  and another box appears. On a full or read-only state directory the user cannot
  dismiss their way out. Latch the failure — stop the wait timer and fall through
  to a fresh launch — rather than retrying a write that has already failed.
  Resolved (2026-09-19, v2 de12a1d): a failed go.request write is
  latched. One warning, the wait timer stops, and the window falls
  back to a fresh engine (INV-7). The gui-smoke test drives it
  through the wait path with an unwritable go.request.
  **Layman:** On a full disk, an error box can reappear faster than you can dismiss it.
  Kind: ux.
  Source: review-code 2026-08-31, lane gui-run.

- ✅ [ONEUP-0157] **Repository-manager and rollback dialogs can leave the machine partly changed and say it was cancelled.**
  `_build_apply_command` chains its three sub-commands with `&&`, so a mid-chain
  failure leaves repos disabled, none enabled and none removed — and pkexec-
  cancelled (126/127) and half-applied land in the same branch, whose wording is
  "they may have been cancelled". Re-read the machine's real state on any non-zero
  exit and rebuild the rows from it. Related, same dialog: the duplicate-URL Remove
  affordance has no floor, so every copy of a URL can be marked and zypper deletes
  the repository outright with its cached packages.
  Resolved (2026-09-25): main 0adb921, v2 af2abdd. A failed
  apply re-reads zypper lr and says what changed; the last copy
  of a URL cannot be removed. Rollback is no longer detached:
  each half exits 3 or 4 and the window explains it.
  security.md's rollback row updated.
  **Layman:** If applying repository changes fails halfway, the app says it was probably cancelled and the switches still show what you asked for.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-services.

- ✅ [ONEUP-0158] **The autostart unit freezes its executable path, so an AppImage upgrade silently breaks it.**
  `autostart.py` resolves the launcher at ENABLE time and writes it into the
  systemd unit and the .desktop entry. The normal AppImage upgrade — download the
  new file, delete the old — leaves ExecStart pointing at a file that no longer
  exists: the weekly update and start-at-boot stop with no error anywhere, and
  `_timer_enabled()` still answers enabled, so the toggle reads on. On startup,
  compare any installed entry's Exec against what would be written now and rewrite
  on a mismatch.
  Resolved (2026-10-02): main ffa0f70, merged to v2 11895e0. At startup the
  window rewrites any installed start-at-boot entry or timer .service whose
  text differs from what this copy would write, reloading systemd once if
  a unit changed; entries not installed are never created. One builder per
  file, shared with the install path. Regression checks in gui-smoke.py on
  both branches, seen red first.
  **Layman:** After updating OneUp itself, the weekly check can stop working while the toggle still says it is on.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-services.

- ✅ [ONEUP-0159] **The diagnostics host scrub is an unanchored substring replace and can corrupt the report.**
  `build_diagnostics` does `report.replace(host, "<host>")` over the whole payload.
  openSUSE hostnames are routinely short generic words, so a machine called `oss`,
  `linux` or `tumbleweed` rewrites `repo-oss`, `linux-firmware` and every matching
  path — corrupting the one artefact that exists to diagnose a failure. Use a
  word-boundary regex and skip the scrub for very short or generic names. Related:
  security.md §7.4 states the goal as not publishing the username, and the scrub
  covers the home PATH rather than a bare username in a log line.
  Resolved (2026-10-02): main 390fb2d, merged to v2. The scrub matches the
  host name only where no word character, `.`, `/` or `-` precedes it and
  no word character, `/` or `-` follows it. Skipping short names was not
  taken: whole-name matching already stops the corruption, and skipping
  would publish the name security.md §7.4 protects.
  **Layman:** On a machine with a short name, the diagnostic report can come out mangled.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-services.

- ✅ [ONEUP-0162] **ONEUP-0028 mandates an accessible NAME on labels that are also announcement sources.**
  §1's table names the banner frame AND its label; § the announcement fallback
  states that an explicit name on a QLabel is permanent and would make every later
  setText invisible to assistive technology. Both cannot hold for a label the
  fallback announces on. The code was changed on 2026-08-31 to carry the role as an
  accessible DESCRIPTION on those labels, keeping the NAME on the banner frame —
  which satisfies both intents but not §1's literal wording. The spec side is
  review-contract's: decide whether §1 should say description for the label half.
  Note `last_run` is NOT an announcement source, so its name is correct as it
  stands.
  Resolved (2026-09-02): decided with the user - the spec follows the
  code. §1 now states that a banner's role text is the accessible NAME on
  the frame and the accessible DESCRIPTION on the label, and says why: the
  label is an announcement source, and a permanent name on it would
  silence every later setText. That is what `banners.py` already does. The
  table now gives the role text rather than naming one call for both
  widgets, which is what made the two passages contradict. `last_run` is
  not an announcement source and its name is unchanged.
  **Layman:** Two rules in the accessibility spec pull in opposite directions.
  Kind: accessibility.
  Source: review-code 2026-08-31, lane gui-window.

- ✅ [ONEUP-0163] **The base progress bar's caption is read on the accent chunk at 1.6:1.**
  The high-contrast half of this was fixed on 2026-08-31 by giving the overlay its
  own `progchunk` token — it was 1.00:1, white on white. The BASE sheet is less
  absolute and still fails: `text-align: center` puts the caption over the chunk,
  and `$accent` measures 1.63:1 against dark `status` at the left gradient stop and
  1.12:1 at the right, 3.86:1 against light. Both are under SC 1.4.3's 4.5:1, on
  live text carrying the download detail. Not fixed here because the honest options
  are a design decision: give the base chunk its own readable token, or set
  `setTextVisible(False)` and move the caption to the adjacent label. Whichever is
  chosen, add the pair to PAIRS so it is measured — today nothing measures it,
  because the `status` row names the trough and stops.
  Resolved (2026-09-02): decided with the user - the words move, not the
  colour. The caption is a label under the bar; the bar paints none of it
  and keeps its full accent fill. `setFormat` stays the only way the
  caption is set, so all eight call sites and the suite are unchanged and
  `bar.format()` still reports it. INV-7 required a high-contrast rule for
  the new object name, which the overlay now has.

  The caption's new ground is `card`, and `status` on `card` is already a
  measured PAIRS row, so it is covered. What this did NOT do is retire the
  now-dead `status` on `progbg` ground or add the fill's own pair: doing
  that truthfully turns the suite red on four themes, because the fill
  measures about 1.4:1 against its trough in the light palettes. Filed as
  ONEUP-0198 with the measurements rather than guessed at here.
  **Layman:** The words on the progress bar are hard to read against the coloured fill.
  Kind: accessibility.
  Source: review-code 2026-08-31, lane gui-theme.

- ✅ [ONEUP-0164] **A theme change called the tray's "Update now" action instead of redrawing the icon.**
  `on_theme_changed` called `tray._tray_update`, which is `_show_window` +
  `run.start_run` — the tray menu's "Update now" action. With a tray icon present,
  picking a theme un-hid the window and began a privileged `zypper dup`; during a
  run it started a SECOND engine, the double-authentication and zypper-lock race
  ONEUP-0044 exists to prevent. Added `tray.refresh_icon`, which rebuilds the icon
  and nothing else, and pointed both the theme picker and the desktop's
  light/dark switch at it — the second route never rebuilt the icon at all, so
  INV-8 was violated there too. Two lanes found this independently; ONEUP-0027
  INV-8's own test could not, because it exercises the icon builder directly and
  never inspects the tray's actual icon.
  **Layman:** Changing the colour theme could start a full system update you never asked for.
  Kind: fix.
  Source: review-code 2026-08-31, corroborated by lanes gui-window and gui-services.

- ✅ [ONEUP-0165] **The shutdown inhibitor was skipped on the --size --hold path, which is the GUI's ordinary Update.**
  Both engines excluded any `--size` invocation from the ONEUP-0086 re-exec. But
  `--size --hold` does not end there: it falls through into the full transaction
  (ONEUP-0044 §4.5), and that is exactly what the window launches when you press
  Update after a size preview. So the whole failure the inhibitor exists for — a
  logout hanging on a root process, ending in a held power button mid-rpm — was
  unguarded on the common path, while a shipped CHANGELOG entry claimed the lock
  worked. Now excluded only when `--size` is used WITHOUT `--hold`. Fixed in
  `update_system.sh` and `oneup/engine/__main__.py` together, per the G2
  differential.
  **Layman:** The safeguard that stops the machine powering off mid-update was off on the path most people use.
  Kind: fix.
  Source: review-code 2026-08-31, found independently in both engines (lanes engine-shell and engine-driver).

- ✅ [ONEUP-0166] **"I couldn't look" was reported as "you're up to date" on five paths.**
  The ONEUP-0056 shape, reappearing wherever `emit_check`'s machinery does not
  reach. fwupdmgr(1) returns 2 for "no actions" and 1/3 for an error, and every
  non-zero was read as "up to date" — in the run AND in `--check`, where it also
  emitted a bare zero with no CHECK_UNKNOWN. The orphans query discarded its exit
  status, so a failed query was indistinguishable from a clean machine. And the
  transaction passes exempted none of zypper's informational exits, so a `dup`
  that installed cleanly and exited 102 or 106 reported as a failed step,
  suppressed the reboot advice for packages that really landed, and made the cache
  step hoard downloads for a retry nobody needed. Added a shared `zypper_ok` /
  `_zypper_ok` in both engines.
  Note (2026-10-01): main still has the firmware path. Its run_check
  does `if fwupdmgr get-updates; then n=1; else n=0; fi`, so an fwupd
  error emits CHECK firmware|0, read as "up to date". Seen while closing
  ONEUP-0132. Whether main takes this fix (workflow.md §1's freeze) is
  undecided; v2 is correct.
  Resolved on main (2026-10-01, 741e9da, user's decision): main's
  firmware check and run now treat fwupd exits 1 and 3 as "couldn't
  check", as v2 does. Exit 3 checked against fwupd 2.1.7's source: no
  devices or no updatable devices is exit 2, so 3 is a real failure. New
  run-tests.sh scenario, red before and green after; merged to v2.
  Residuals from Pressless's cold read are ONEUP-0222.
  **Layman:** Steps said your system was current when the tool they asked had actually failed.
  Kind: fix.
  Source: review-code 2026-08-31, lanes engine-shell, engine-driver, engine-steps.

- ✅ [ONEUP-0167] **A stop during the auto-skip retry was reported as a successful install.**
  The third safe boundary is checked BEFORE the repo-scoped probe, so the retry
  that probe triggers had no check after it. Stopping during the retry's download
  left nothing installed, yet the step scraped the solver's package count and
  emitted a success with the reboot advice — INV-1, on the unattended
  `--auto-skip-repos` path. Both engines now re-test the stop flag after the retry.
  **Layman:** Stopping an update at the wrong moment could still report that packages were installed.
  Kind: fix.
  Source: review-code 2026-08-31, lanes engine-shell and engine-steps.

- ✅ [ONEUP-0168] **The high-contrast progress caption was white on white, and two tokens missed their floor.**
  The overlay painted the progress chunk in `text` while the caption was also
  `text` — 1.00:1, measured — and `text-align: center` puts the caption over the
  chunk, so it vanished exactly when the bar filled to show its final wording.
  Given the overlay its own `progchunk` token, which clears 4.5:1 under the
  caption and 3:1 against the trough. Nothing measured that pair; the `status` row
  names the trough and stops, so a check was added. Also widened two PAIRS rows
  after measuring every theme: `ghostbd` failed on `rowcard`/`rowhov` in all eight
  (2.45–2.88:1) and `amber` on `win` in all four light ones (4.01–4.10:1); twelve
  token values re-derived with the project's own blend helper. ONEUP-0027 §4.8 had
  pre-decided a surviving ghostbd failure is a defect in shipped work.
  **Layman:** In high-contrast mode the words on the progress bar were invisible.
  Kind: accessibility.
  Source: review-code 2026-08-31, lane gui-theme.

- ✅ [ONEUP-0169] **A permanent accessible name on the announcement source silenced every screen-reader message.**
  An explicit accessible name on a QLabel permanently replaces its text as the
  accessible Name — a rule `_announce`'s own docstring and ONEUP-0028 both state,
  and which the code then broke on the two labels the announcement fallback reads.
  On the pre-Qt-6.8 path a reader spoke "Current status" for every run summary and
  "Warning" for every warning. Both now carry the role as an accessible
  DESCRIPTION, which leaves the text as the Name. `last_run` was left alone: it is
  not an announcement source, so its name is correct. Also gave the About dialog's
  labels `TextBrowserInteraction` — `setOpenExternalLinks` grants mouse access
  only, so the two links were unreachable by keyboard with no other route to
  either URL (WCAG 2.2 SC 2.1.1, Level A).
  **Layman:** A screen reader said "Current status" instead of reading out what actually happened.
  Kind: accessibility.
  Source: review-code 2026-08-31, lane gui-window.

- ✅ [ONEUP-0170] **The ONEUP-0048 liveness line was dead on the --check path, and a skipped source went unmentioned.**
  `_reset_for_run` sets `_run_active = not check`, and `_tick_activity` gated on
  that flag — so on a check the timer ran and its handler returned immediately,
  behind an indeterminate progress bar that animates whether or not the engine is
  alive. One flag was answering three questions. Split out `_liveness_active`,
  which is true on both paths and false again on finish AND on a start failure
  (`on_error` cleared neither before, leaving the window mid-run for the session).
  The three existing liveness tests were re-fixtured to the new flag and a test
  added for the dimension they cannot see — that a CHECK arms it — proved red
  against the old condition. Separately `_skipped_repos` was written and read by
  nothing, so a run that set a source aside still ended "All done"; it is now named
  in the summary, as ONEUP-0025 promised.
  **Layman:** The "still working" line was missing while checking for updates, the one place it was needed most.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-run.

- ✅ [ONEUP-0171] **Package names parsed from zypper's table reached a root removal unvalidated.**
  security.md §4 requires every value reaching a privileged command to be
  shape-checked at the boundary and names zypper's own output as untrusted. The
  unneeded-package list was awk-parsed from a pipe-delimited table and handed
  straight to `zypper remove --clean-deps` as root, with no guard — while
  `valid_alias` guards the same class three functions away. Added a package-name
  shape test to both engines, failing CLOSED per §4.2: a bad row refuses the step
  rather than removing the rest, since dropping it and continuing is the
  clean-up-and-continue §4.4 forbids on the argv of a removal. The leading
  character class excludes `-`, so a spliced field cannot be read as an option.
  **Layman:** Names read from another tool's output were passed straight to a command that deletes packages as root.
  Kind: security.
  Source: review-code 2026-08-31, lane engine-shell; raised from MEDIUM at threat-model calibration.

- ✅ [ONEUP-0172] **find_failing_repos ran unbudgeted, and two copies of the window could both keep running.**
  `find_failing_repos` re-refreshed every repository with no time limit and its
  output captured to a variable — losing both ONEUP-0048 defences at once, on
  exactly the path taken when a source is already broken or crawling. It now uses
  the same bounded argv as `refresh_repos`, which security.md §5.2 already grants,
  so no new auth_cmnds entry was needed; the suite's drift count moved 3 to 4 and
  was re-fixtured with the reason. Separately `_arm_single_instance` returned
  nothing, so the copy that LOST the socket race carried on to a second tray icon,
  a second check timer and a second engine — ONEUP-0084's simultaneous case, which
  its sequential fix did not close. It now returns a bool and `main` honours it.
  **Layman:** A slow software source could hang the app with nothing on screen; and two copies could start at once.
  Kind: fix.
  Source: review-code 2026-08-31, lanes engine-steps and gui-services.

- ✅ [ONEUP-0173] **`--size=` with an empty value silently performs a full system upgrade.**
  `--size=foo` is refused with exit 2, but `--size=` parses to an empty string,
  reads as falsy at the dispatch test and falls through to the full run. A flag
  whose whole job is a read-only price quote installs packages instead. Present in
  both engines (`oneup/engine/__main__.py:106` and `:182`; `update_system.sh:213`).
  Treat an empty value as an unknown option in the parser, or test for the flag's
  presence rather than its value's truthiness.
  Resolved (2026-09-02): both parsers now route a bare `--size=` into
  their own existing unknown-option arm, so the message and the exit
  code are identical by construction and the G2 differential stays
  green rather than needing a new accepted divergence. Proved red on
  BOTH engines before the fix: unrefused, and the mock's dup/update
  tripwire fired, so the read-only quote really did reach a
  transaction. Covered by a scenario in tests/run-tests.sh and a
  `--size=` pair in tests/differential-test.sh.
  **Layman:** A flag that only asks the price can install everything instead.
  Kind: fix.
  Source: review-code 2026-08-31, lane engine-driver.

- ✅ [ONEUP-0174] **Three raw sudo-headed argvs are built outside privilege.sudo, which security.md §2.3 forbids by name.**
  `oneup/engine/steps.py:363`, `:369` and `:388` build `["sudo", "env", "LC_ALL=C",
  ...]` directly. security.md §2.3: "one runner object owns every privileged child
  process. Do not scatter subprocess.run([\"sudo\", ...]) calls across modules", and
  `privilege.py`'s own docstring says the same. Each site re-remembers
  `install_environment()` by hand, which is the discipline the rule exists to
  remove. The cause is structural: `privilege.py` exposes no streaming-transaction
  route, so `stream_filtered` can only be reached with a hand-built argv. These
  three also carry §5.2's call-site count, so a route around the helper is a route
  around the count. Add a `privilege.sudo_argv()` or a streaming wrapper.
  Resolved 2026-09-18 (4b1e694): privilege.sudo_argv() builds the three
  streaming transaction argvs. The call-site count counts its calls too, and was
  seen to move when a fourth was added.
  **Layman:** A few commands that become root are assembled by hand instead of going through the one place that owns them.
  Kind: security.
  Source: review-code 2026-08-31, lane engine-privilege.

- ✅ [ONEUP-0176] **Two races and an unguarded write in the engine's process and state layer.**
  `proc.py:234` writes to the transaction log inside the read loop with no guard,
  so a full disk kills the engine mid-transaction — `_Mirror.write` guards the
  identical operation. `proc.py:256` cancels the deadline watchdog AFTER the wait,
  so a timer firing in that window reports a completed run as a timeout and
  `killpg`s a pid already reaped, which under pid reuse targets an unrelated group.
  And `runstate.py:128` catches `ValueError` to latch `console_gone` permanently —
  `UnicodeEncodeError` is a `ValueError`, so one non-encodable character in any
  payload silences the whole marker stream for the rest of the run and the window
  sees a live run as frozen. The `proc.py` encoding half of that last one was
  fixed on 2026-08-31; the latch was not.
  Resolved (2026-09-19, v2 de12a1d): stream_filtered guards the
  transaction-log write and close. The deadline watchdog is settled
  after the child exits but before it is reaped (waitid WNOWAIT), and
  skips an exited child. _Mirror substitutes an unencodable character
  instead of latching console_gone. Each part has a run-tests.sh
  check that failed against the old code.
  **Layman:** Three small timing and error-handling gaps in the part of the engine that runs commands.
  Kind: fix.
  Source: review-code 2026-08-31, lanes engine-privilege and engine-protocol.

- ✅ [ONEUP-0177] **State files are written non-atomically and at the process umask.**
  `runstate.py:186` and `:214` (and `update_system.sh:1259`, `:738`) use a bare
  truncate-then-write, so a window reading `run.state` or `hold.state` in that
  window sees an empty file and concludes there is no run. Temp-plus-rename is the
  fix. Separately the state directory and its files are created at the process
  umask: under the common `umask 022` that is safe, but under a permissive one
  another local user could plant a `go.request`, which is an authorisation a root
  process reads. Calibrated LOW on 2026-08-31 because security.md names no
  multi-user adversary — see ONEUP-0185, which is about that absence. Also here:
  log files under ~/Documents/update-logs carry streamed root output at the ambient
  umask, and the state files carry no schema version, so a mixed install misreads
  by position.
  Progress (2026-09-02): the umask half is CLOSED, out of scope.
  ONEUP-0185 settled the absence this bullet defers to - security.md
  now names a threat model, and the user's decision is that a hostile
  local user is not defended against. So "another local user could
  plant a `go.request`" is no longer a defect here, and the section
  names the state-directory permissions as deliberately undefended.

  The rest of this item STANDS and is unaffected. The threat model
  says in terms that being out of scope is about whose input is
  trusted, never about correctness: the non-atomic truncate-then-write
  is a real defect whatever the trust model, because a window reading
  `run.state` mid-write sees an empty file and concludes there is no
  run. Temp-plus-rename is still the fix. The missing schema version
  on the state files is likewise untouched by the decision.
  Resolved (2026-09-19): run.state (main 8a352ae, v2 de12a1d) and
  hold.state (v2 de12a1d) are written whole in both engines, and the
  window now writes go.request whole too. Log-file umask: dismissed on
  the same ONEUP-0185 threat-model decision that closed the state-dir
  half. Schema version: queued as ONEUP-0201, since it changes a
  cross-half contract and 2.0 keeps the layouts identical.
  **Layman:** The small files the two halves of the app use to talk to each other can be read half-written.
  Kind: fix.
  Source: review-code 2026-08-31, lanes engine-privilege and engine-shell.

- ✅ [ONEUP-0178] **A stale auth probe makes the Automatic-updates toggle flip back after the user approves it.**
  `oneup/gui/auth.py:40` returns early when a probe is already in flight, which
  makes the "fresh settle" `autostart.on_autoupdate_toggled` relies on stale. The
  sequence: the window's startup probe is still running when the user enables
  Automatic updates, the grant succeeds, the re-probe returns early, and the
  startup probe's PRE-grant output consumes the latch with `is_on == False` — so
  the timer is never installed and the toggle reverts. The comment at
  `autostart.py:209` claims the install "always waits for a FRESH auth settle".
  Security-coupled state landing silently in the wrong place is worse than a
  visible failure. Set a re-run flag on the early return and re-probe when the
  in-flight one finishes.
  Resolved (2026-10-02): main 457ba2b, merged to v2. A probe asked for while
  one runs is recorded, and the finishing probe discards its stale answer
  and probes again, so the enable latch settles on a post-grant answer.
  **Layman:** You type your password to turn on weekly updates, and the switch quietly turns itself off again.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-services.

- ✅ [ONEUP-0179] **Four rgba colour literals in the stylesheet template make every theme paint Midnight's accent.**
  `oneup/gui/theme.py:274` and `:278` carry `rgba(74,163,255,...)` and
  `rgba(34,211,238,...)` — four colour literals in the QSS template, which INV-5
  forbids in those words. The gate cannot see them: `local-CI.sh`'s awk pattern is
  `/#[0-9a-fA-F]{6}/`, hex only. The consequence is user-visible — `#RowBorder`'s
  ring and hover ring are the same azure-to-cyan in all eight themes, so Forest,
  Plum, Paper and Sand paint every task row with Midnight's accent, which is
  ONEUP-0027 §6's named failure mode verbatim. `theme.py:26` also asserts "nothing
  here holds one any more except _BLACK and _WHITE", which is false. Add
  `rowring*` tokens and extend the gate's pattern with `/rgba\([0-9]/`.
  Resolved (2026-09-02): the four stops are hex per palette and
  composited to rgba() by derived_keys, as the banner washes are.
  Values unchanged, so nothing looks different.

  Two corrections to this finding, both measured. The claimed
  consequence is NOT live: all eight palettes carry the SAME accent
  gradient, so an azure-to-cyan row ring is each theme's own accent
  rather than Midnight's imposed on the rest. The invariant breach
  was real; the mispainting was not.

  The root cause was also larger than the hex-only pattern. The gate
  opens its palette skip on `_NAME = dict(`, and `_FONT_SCALE` is a
  one-line dict above the templates - so the skip ran to the next
  dict's closing paren and _QSS and _HC_QSS were never scanned at
  all. The pattern was not why the literals survived; nothing read
  those lines. Also fixed: the comment rule ate QSS id selectors
  (`#Name {` looks like a comment), and QSS block comments needed
  skipping once the templates became visible.

  Gate proved able to fail on four seeds, not assumed. contrast.py
  gains the tints as decorative rows and the gradients in
  DERIVED_FROM - INV-4 caught that omission during the work. The
  spec's §4.7 records both, and its key census, already wrong by two
  classes, is now named rather than counted.
  **Layman:** Every colour theme draws the task rows in the default theme's blue.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-theme.

- ✅ [ONEUP-0180] **The focus derivation runs twice on every theme change — about 40,000 contrast calls each time.**
  `theme.py:1220` re-runs `derived_keys` in `apply_app_theme` having already paid
  for it inside `build_theme`. One derivation evaluates up to 2 x 100 steps x 101
  samples per gradient, twice, with six pow() calls each and no memoisation. It
  fires on startup, on the desktop's light/dark switch and on all three Settings
  controls, and the fallback path makes it three. Have `build_theme` return the
  resolved palette alongside the QSS, or memoise on the theme id — the input is
  immutable per theme.
  Resolved (2026-10-11, v2): derived_keys remembers its result per
  palette and returns a copy; a raising derivation is not remembered. Two
  re-applies of one theme now run the focus derivation at most once (red:
  it ran four times). Measured here: 7.8 ms first, 0.013 ms repeat. v2
  only: main has no derived_keys.
  **Layman:** Switching themes does the same expensive colour calculation twice.
  Kind: perf.
  Source: review-code 2026-08-31, lane gui-theme.

- ✅ [ONEUP-0181] **Dialog placement: the X11 branch has no screen clamp, and the session type is read from the environment.**
  `placement.py:66-72` and `:82-84` are the same computation and only one has been
  patched: the Wayland branch clamps against the available geometry with the
  comment "a dialog taller than its parent would otherwise hang off it", and the
  X11 branch does not — so that exact defect is live on X11 for the Repositories
  manager (780x560) and long message boxes. Separately `placement.py:19` infers the
  session from `XDG_SESSION_TYPE`, so a Wayland session launched without it takes
  the X11 branch where `move()` is accepted and silently ignored, which is
  ONEUP-0049's failure returning by another door; `QGuiApplication.platformName()`
  is the authoritative answer. Also here: `run_kwin_script` targets `org.kde.KWin`
  only and swallows every failure, so centring is a silent no-op on other Wayland
  compositors — while ui-and-accessibility.md §6.2 calls the helper "the only one
  that handles Wayland" with no KDE qualifier, which is the document's half.
  Resolved (2026-10-02): main b9c37d8, merged to v2. Session from Qt's
  platform plugin; the X11 branch clamps to the screen; §6.2 says the
  helper is KDE Plasma only. run_kwin_script still fails silently off
  KDE, which is now the documented limit rather than a hidden one.
  **Layman:** A tall dialog can open with its title bar off the top of the screen.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-window.

- ✅ [ONEUP-0182] **The last-run line assumes the C locale for its date, which ONEUP-0032 does not cover.**
  `oneup/gui/window.py:767` formats with `%d %b %Y, %H:%M`. Python does not call
  `setlocale(LC_TIME, "")`, so `%b` renders from the C locale regardless of the
  user's; day-month-year ordering and 24-hour time are hardcoded too. This is the
  unconditional half of the i18n dimension — an assumed calendar presentation, not
  a translatable string — so ONEUP-0032 does not reach it: that item is entirely
  about tr() wrapping and right-to-left. `QLocale().toString(..., ShortFormat)` is
  the fix. Related and smaller: `task_row.py:68` and `:100` build a sentence with
  `title.lower()`, which is locale-naive (Turkish dotted/dotless I) on a fragment
  that is meant to become translatable.
  Open question for the user (2026-10-02), not yet decided: QLocale().toString
  (ShortFormat) would turn this machine's "02 Oct 2026, 14:05" into
  "2026/10/02 14:05" (LC_TIME=en_ZA), a visible change. Options: (a) full
  locale format; (b) keep day-month-name-year but take the month name from
  the locale. Recommendation to put: (b), readable for a low-vision user and
  still translated. Ask before building.
  Decision (user, 2026-10-02): option (b). Keep day, month name, year
  order ("02 Oct 2026, 14:05"), with the month name taken from the
  locale. Not the full locale format, which renders all-numeric here.
  Resolved (2026-10-02): v2 5d70ccf. QLocale().toString(..., "dd MMM yyyy,
  HH:mm") — the user's option (b). Red first (German locale, March date:
  528/1), green after (529/0). v2 only; on English locales nothing visible
  changes. The task_row.py title.lower() half is left to ONEUP-0032.
  **Layman:** The date on the last-run line is always in English and always day-month-year.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-window.

- ✅ [ONEUP-0184] **Non-atomic writes and unguarded state access in the window's peripheral services.**
  `autostart.py:94` and `:138` write the systemd unit and the .desktop entry with a
  bare `write_text`, so a failure part-way leaves a truncated unit systemd refuses.
  `window.py:777` does the same for the run history, which then reads as "never".
  `repos.py:118` restores saved geometry without an isinstance check, so a corrupt
  or hand-edited settings value raises in `__init__` and the Repositories dialog
  can never open again. `diagnostics.py:33` puts the `stat` outside the `try` that
  wraps its glob, so a log rotated away mid-call raises out of a button handler.
  And several `mkdir`/`write_text` calls under the state directory are unguarded,
  so a full or read-only disk throws out of a timer or slot rather than degrading.
  Resolved (2026-10-02): main 22601c8, merged to v2. Unit, autostart entry
  and history.json written whole (temp file + rename; now 0600). Saved
  geometry restored only when it is a QByteArray, in the repos dialog and
  the main window, which had the same line. _latest_run_log skips a log
  that vanished mid-call. Every launcher checks the log folder before
  changing state; a failed grant puts both toggles back.
  **Layman:** Several small files the app writes can be left half-written, and one bad saved value can stop a dialog opening.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-services.

- ✅ [ONEUP-0185] **Decide whether a hostile local user is in scope — security.md states no threat model.**
  `docs/standards/security.md` has no threat-model section: no "in scope", no
  "attacker", no "trust boundary" heading. The model has to be derived from §1, §4
  (which names repository metadata and tool output as untrusted) and §7 — giving
  root as the asset and attacker-influenced strings as the surface, with a hostile
  local user named nowhere. Three review lanes reasoned about local-user hostility
  and reached different conclusions, and the 2026-08-31 calibration had to move
  four findings on a model it had inferred rather than read. Three findings hang on
  the answer: the state-directory umask, the predictable QLocalServer socket name
  (`tray.py:195`, a trivial local denial of service at launch), and local-CI's
  fixed temp log paths. Writing the model down decides all three at once.
  Resolved (2026-09-02): security.md gains an unnumbered "The threat
  model" section, first because everything after it derives from it.
  The user's decision: a hostile local user is OUT of scope - OneUp is
  a single-user desktop tool. Two assets are named, root and what
  passes through the logs; the attacker is the data OneUp did not
  write; and the exclusion is explicitly about whose input is trusted,
  never about correctness.

  Unnumbered on purpose, so no section renumbers and no citation
  anywhere in the repo breaks.

  Three loops of review-contract, genre pinned standard, cap reached:
  18 verified, 18 fixed, 6 dismissed. The gate repeatedly caught the
  new section rather than rubber-stamping it - loop 1 found that
  excluding local users had silently removed the only actor §5.2
  defends against, and loop 2 found that the justification I wrote for
  the exclusion was itself false (targetpw changes WHICH password sudo
  demands, not whether root is reachable). The decision never moved;
  its stated reasoning was wrong twice and is now the single-user call
  alone.

  The three findings that hung on this answer: the state-directory
  umask is closed out of scope, recorded on ONEUP-0177 whose
  non-atomic half is unaffected; the predictable tray socket name and
  local-CI's fixed temp paths are named in the section itself as
  undefended, so neither needs re-arguing.

  Nine defects were found in parts of the document the change never
  touched - the audit half of the gate rather than the gate half.
  **Layman:** The security rules do not say who they are defending against, so three reviewers reached three different answers.
  Kind: security.
  Source: review-code 2026-08-31, threat-model calibration.

- ✅ [ONEUP-0188] **Engine polish below the filed items: help text, verbatim log path, and a few dead or misleading lines.**
  `__main__.py:91` drops the Examples block the Bash `--help` prints, and `:87`
  drops the skip-repo ceiling — a user-facing regression on the "fully usable in a
  terminal" contract; `update_system.sh:177` omits `--size=`, `--hold` and
  `--emit-guard` entirely. `__main__.py:151` normalises the `--log=` value, which
  §4.1.1 pins as verbatim in `run.state` line 2. `__main__.py:318`'s fallback
  snapshot id skips the isdigit test its sibling loop applies. `privilege.py:104`
  and `__main__.py:545` both misstate what protects INV-9 (`_start_keepalive`
  returns early; the `held_auth` guard is the real protection). `privilege.py:140`
  says the keep-alive tag rides in `argv[0]`; under `-c` it is `argv[1]`.
  `runstate.py:219` counts sleeps rather than elapsed time, so a suspend leaves a
  root-authenticated engine held past its ceiling. `runstate.py:194` raises at
  IMPORT on a mistyped `ONEUP_HOLD_SECONDS`, killing even `--check`.
  `runstate.py:246` returns False on PermissionError where the window's twin probe
  returns True. `repos.py:283` clears DISABLED before attempting any re-enable, so
  an interrupted cleanup leaves a repository disabled with no retry — a port
  regression, the Bash does not clear it. `steps.py:450` and `repos.py:122` write
  without `encoding=`, so UnicodeEncodeError escapes their OSError handlers.
  `update_system.sh:1048`, `:288`, `:894` and the ASKPASS default round it out. And
  in the theme layer: `contrast.py:144`'s accent exemption gives a reason that no
  longer applies, `theme.py:555` derives the HC focus fill from `btn` while the
  rest fill is `card`, `theme.py:622`'s `focus` token is substituted into nothing,
  and `_ink_for`'s docstring states a guarantee the function does not have.
  Resolved (2026-10-11): main 23566db, v2 merge 12464b0 + a424e7c. Every
  point was re-checked against today's code first. Already fixed before
  this item: the help text's Examples block and the skip-repo ceiling.
  Fixed with a red-then-green test each: the verbatim log path, the
  snapshot fallback's number check (main too), the import-time crash on a
  bad ONEUP_HOLD_SECONDS, the hold ceiling surviving a suspend (both
  engines on v2), PermissionError read as alive, the interrupted
  re-enable, and the CDN copy's encoding. Comment fixes: INV-9's real
  guard, the keep-alive tag's argv slot, the reaper's "parent pid 1"
  header (main too). Theme: the HC theme combo takes the ghost pair; the
  theme list keeps its fill (its selection is btnhov) and focus_report now
  measures it against card; _ink_for's floor is stated for one fill.
  Deliberately not done: --hold and --emit-guard stay out of --help
  (window-only, and hidden by ONEUP-0092's design). The base palettes'
  unpainted `focus` token is a pair ONEUP-0027 and ONEUP-0076 name, so
  removing it is a spec change. The accent exemption's reason still holds.
  update_system.sh's :288, :894's neighbours, :1048 and the ASKPASS
  default came with no description, and nothing wrong was found there;
  :1048 is the download guard, whose text is a re-grant for every user.
  **Layman:** A collection of small inaccuracies and tidy-ups across the engine.
  Kind: chore.
  Source: review-code 2026-08-31, lanes engine-driver, engine-privilege, engine-shell, engine-steps, gui-theme.

- ✅ [ONEUP-0189] **thin_snapshots swallows every failure and reports "already satisfied".**
  In `update_system.sh`'s `thin_snapshots`, both `snapper cleanup` calls end in
  `|| true` and both `sudo_capture list` statuses are ignored, so a snapper that
  cannot run at all leaves the before and after counts at zero and the step reports
  "No snapshots needed thinning — snapper's retention policy is already satisfied"
  plus `@@SNAPSHOTS@@|thinned|0`, exiting 0. That is the same could-not-look shape
  as the firmware and orphans cases fixed on 2026-08-31, on the one path the user
  reaches from a disk-space warning. Check the capture status and report a distinct
  failure rather than reusing the already-satisfied wording.
  Progress (2026-09-25): Bash engine half on main 77a81e7. An unreadable
  list, or a failed cleanup that removed nothing, emits a HINT and exits 1.
  The window needed no change: _on_thin_finished already shows a HINT as
  "Couldn't thin snapshots" and keeps the banner. Owed: the same fix in
  oneup/engine/actions.py thin_snapshots on v2 (_snapshot_count already
  returns None on failure), with the same English wording.
  Resolved (2026-09-25): Python engine half on v2 2e3ae1f.
  The 7 checks main added failed under the Python engine first,
  then passed.
  **Layman:** If tidying old snapshots fails, the app says there was nothing to tidy.
  Kind: fix.
  Source: review-code 2026-08-31, lane engine-shell.

- ✅ [ONEUP-0190] **The window's unknown-status badge and size wording claim more than they know.**
  `oneup/gui/markers.py`'s `_step_badge` treats every status that is not `fail` or
  `skip` as a success and falls through to "Done", where the marker protocol says
  the field is exactly one of `ok`, `skip`, `fail` — a closed vocabulary, so this
  is the shape-versus-membership trap applied to a field that is already codified.
  A spliced status renders a badge claiming a success the step did not earn.
  Separately `_format_size` divides by 1<<30, 1<<20 and 1<<10 and labels the result
  GB, MB and KB, overstating every figure by about 7% at the GB rung, where
  wording-and-translation.md §4 says numbers are what was measured. Either label
  them GiB/MiB/KiB or divide by powers of 1000.
  Decided (2026-09-25): an unrecognised STEP_END status gets the badge
  "Result unknown" instead of falling through to "Done". Sizes keep their
  binary arithmetic and are relabelled GiB / MiB / KiB, matching zypper's
  own MiB in the log pane. tests/gui-smoke.py asserts "MB" strings from
  _format_size and must change with it. The SIZE marker's text comes from
  the engine, not _format_size, so that assertion stays. Not started.
  Resolved (2026-09-25): main 4d27f14, v2 98072a2. Unknown
  status badges "Result unknown"; sizes labelled GiB/MiB/KiB.
  **Layman:** An unrecognised result shows as "Done", and sizes are labelled with the wrong unit names.
  Kind: fix.
  Source: review-code 2026-08-31, lane gui-run.

- ✅ [ONEUP-0191] **OneUp contacts api.github.com on every launch, with no consent and no opt-out.**
  `oneup/gui/app_update.py`'s update check fires from the window's startup path on
  every launch, including the `--tray` autostart at login. There is no setting, no
  prompt and no documented way to decline. Reported raw because nothing in the
  reviewed contracts states a position either way — which is the point: whether a
  desktop updater should phone home unasked is a decision the project has not
  written down. Note the rate-limit handler is also unguarded against an absurd
  `x-ratelimit-reset`, where `int()` can raise `OverflowError`, which is not in the
  handler's except tuple and escapes the network slot.
  Progress (2026-10-11): the OverflowError half is fixed (main 2fb4d47,
  v2 03640f1): an all-digit x-ratelimit-reset past time_t no longer
  escapes the reply slot; the message drops the time instead. gui-smoke
  check red without the fix, green with it. Still open: the user's
  decision on contacting GitHub at launch without asking.
  Decided by the user (2026-10-11): add a Settings switch, "Check for
  new OneUp versions", on by default, on v2 for 2.0. The automatic
  check at start and login honours it; the About button's manual check
  always runs.
  Resolved (2026-10-11, v2 only, for 2.0): Settings > Automatic
  behaviour gains "New-version check" (appcheck_btn, QSettings key
  app_update_check, default on). Updater.__init__ asks GitHub only when
  it is on; About's Check for updates always asks. gui-smoke: four new
  checks, the "does not ask" one red with the gate removed (666/1),
  green with it (667/0); ./local-CI.sh green. README and CHANGELOG
  [Unreleased] Added updated. main keeps the unconditional check: it is
  frozen to bug fixes, and this is a new setting.
  **Layman:** The app checks GitHub for a new version every time it starts, and there is no way to turn that off.
  Kind: security.
  Source: review-code 2026-08-31, lane gui-services.

- ✅ [ONEUP-0195] **The differential harness is a local-only gate, against workflow.md §6.1 step 3.**
  workflow.md §6.1 step 3 says a test gate must also go into
  .github/workflows/release.yml, because "a test gate that runs only locally
  catches its first regression after the tag is pushed". tests/differential-test.sh
  is not added there, deliberately.

  That workflow runs on a `v*` tag. The next one is 2.0.0, and ONEUP-0054 §4.6
  says ONEUP-0072 lands before it and "changes the marker payloads and the
  assertions that read them" — which update_system.sh does not follow. So the
  entry's first CI execution would be a run the spec already expects not to
  match, and there is no tag between now and then for it to protect.

  The harness is transitional. ONEUP-0072 owns retiring it: that spec already
  records that tests/differential-test.sh stops being runnable at that item and
  that testing.md §1's suite table loses the row.

  Cited in tests/differential-test.sh's header comment and beside workflow.md
  §6's table row, so a reader of either finds the reason rather than inferring
  an omission.
  Closed 2026-11-05: moot. ONEUP-0072 removed tests/differential-test.sh
  (156c8cc), as this item expected, so there is no local-only gate left
  to explain. Only past plans, specs and review records still name it.
  **Layman:** One new automated check runs on this machine only, not on GitHub — on purpose, and this records why.
  Kind: chore.
  Source: ONEUP-0054 stage 6 step 6.

- ✅ [ONEUP-0198] **The progress fill is barely visible against its own trough in the four light themes.**
  Measured across all eight palettes with the project's own `contrast.worst`:
  `accent` against `progbg` is about 7.1:1 to 7.4:1 in the four dark themes
  and about 1.4:1 in Daylight, Paper, Sky and Sand. The fill IS the
  information, so under SC 1.4.11 it is a meaningful boundary and wants
  3:1. Four themes are under half that: the bar looks empty however far it
  has got.

  Found while closing ONEUP-0163 rather than filed by a review. That item
  moved the caption OFF the fill, which removes the text-contrast failure
  and leaves this one - a separate defect that was hidden behind it,
  because nothing measured the fill against the trough.

  Two things to do together, and neither is guessed here.
  Add `("accent", ("progbg",), MARK)` to PAIRS so the fill is measured; it
  goes red on the four light themes until their trough or accent moves, so
  the recolour lands in the same change. And retire the `progbg` ground on
  the `status` PAIRS row: with the caption off the bar nothing renders
  `status` on the trough, so that pair no longer exists. It is left in
  place for now only because it is what currently covers `progbg` for
  INV-4, and removing it without the replacement above would fail the
  coverage check.

  Sequence with ONEUP-0197, which gives each theme its own accent: doing
  this first means re-measuring every value that item then changes.
  Resolved (2026-10-13): decided with the user - the fill deepens, the
  trough stays pale. New key `progfill`: the dark themes keep the accent
  (7.1-7.4:1), the light themes take #1e66c8 -> #0e7490 (4.19-4.35:1).
  PAIRS measures `progfill` on `progbg` and no longer lists `status` on
  `progbg`; gui-smoke checks real pixels in all eight themes. When
  ONEUP-0197 gives each theme its own accent, `progfill` is the key the
  bar reads, so re-measure it there. Commit 3010821.
  **Layman:** In the light themes you can hardly see how far the progress bar has filled.
  Kind: accessibility.
  Source: measured 2026-09-02 while closing ONEUP-0163.

- ✅ [ONEUP-0200] **The non-numeric refresh budget check can never fail.**
  ONEUP-0092 INV-4 requires a scenario that grants with
  `ONEUP_REFRESH_TIMEOUT='5 *'` and asserts no drop-in and a `@@HINT@@`. That
  check sits at the end of the "granting is all-or-nothing" scenario in
  `tests/run-tests.sh`, reusing its directory, whose mocks make the install fail
  on purpose. So the grant refuses whatever the budget is. Measured: a change that
  swapped a bad budget for the default, so the grant would have succeeded, left
  the suite green. Give it its own directory with working mocks, and see it red
  against an engine that accepts the value.
  Resolved (2026-10-13): the check has its own scenario in tests/run-tests.sh,
  with mocks a grant succeeds under, a no-drop-in assertion and a control
  that grants with a whole-number budget. Landed on main (7f394f7), merged
  into v2. Proved red on both branches against a scratch copy with
  auth_cmnds' digits guard removed: the three budget checks fail on their
  assertions, the control passes. Under the old placement the same mutant
  left them green.
  **Layman:** A test meant to prove a bad setting blocks passwordless setup passes even when it doesn't.
  Kind: test.
  Source: close-findings 2026-09-18, sweep of ONEUP-0175.

- ✅ [ONEUP-0210] **Twenty-six Backlog items have no version because the branch test needs a read, not a grep.**
  An item's version is the earliest release that carries the fix, so a
  both-codebase defect belongs to `1.4.6` and merges forward. Applying that
  needs to know whether the defect exists in `main`'s single-file window or
  engine as well as in `v2`'s package.

  A symbol search does not answer it. Every symbol these items name is
  present in `main:updater.py` — `_tick_activity`, `_query_auth_status`,
  `_show_warning`, `_build_apply_command`, `ghostbd`, `WarnBanner`,
  `retry_btn`, `thin_snapshots` all resolve there. So presence proves the
  subsystem exists and says nothing about whether the defect does: the
  accessibility items were measured against `v2`'s palette values, and
  deciding them on `main` means re-measuring rather than grepping.

  Left unplaced, each needing its own read: 0032, 0073, 0079, 0093, 0098,
  0123, 0124, 0131, 0135, 0146, 0147, 0154, 0157, 0158, 0159, 0178, 0180,
  0181, 0182, 0184, 0188, 0189, 0190, 0195, 0198, 0200.

  Two things found while sorting them, worth checking before any of that
  work starts. ONEUP-0124, ONEUP-0131 and ONEUP-0204 all describe the same
  shutdown traceback after a green suite — 0204 is already in `1.4.6`, so at
  least two of the three are duplicates. And ONEUP-0182 cannot fully close
  before ONEUP-0032, which it names as not covering the locale assumption;
  0032 is unplaced and 0182 is unplaced, so nothing currently records the
  order.
  Closed 2026-11-05. Read again item by item (each fix commit tested
  with git merge-base --is-ancestor and git tag --contains): 25 of the
  26 had already shipped, and the last, ONEUP-0195, is closed as moot.
  So no open item waits on a version. 0124 and 0131 are duplicates of
  ONEUP-0204 (one fix, b6469fb). Two fixes landed on v2 only while the
  defect is still in main's updater.py: ONEUP-0182 (the Last run date's
  fixed English month, refresh_last_run) and ONEUP-0198 (the light
  theme's progress fill, the accent gradient on the #dfe4ea track).
  Filed as ONEUP-0369. Not done: moving the shipped items out of Backlog
  into release sections; v1.4.9 to v1.4.11 have no section.
  **Layman:** Some open jobs could belong to either the old released app or the rewrite. Telling which needs someone to read the code, not just search it.
  Kind: chore.
  Source: in-session-2026-09-21.

- ✅ [ONEUP-0225] **The window suite hung mid-run three times on 2026-10-01, and the cause is unconfirmed.**
  Three runs of main's tests/gui-smoke.py never finished; the main thread
  sat in poll (wchan poll_schedule_timeout) with one zombie bash child.
  gdb could not attach (ptrace not permitted). Every log stopped at
  17,131 bytes, after "a fresh run is not flagged stale". That is a
  stdout buffering boundary, not where the suite stopped, so the
  location is unknown. One hang had a real ksshaskpass open (before
  ONEUP-0224's mock sudo); two came after it. Four runs since, under
  `faulthandler.dump_traceback_later(240, exit=True)` via runpy, and both
  branches' local-CI, finished clean. Ruled out: the weekly-update stand
  down (this machine has no oneup-update timer). If it recurs, rerun
  under that faulthandler wrapper and read the dumped stacks.
  Resolved (2026-10-01): main 8f9c60e, merged to v2. The cause was
  ONEUP-0204's own end-of-suite reap (b6469fb): waiting on in-flight
  probes ran their `finished` slots. Under the mock sudo every probe said
  "@@AUTH@@|off", and windows carrying the real _stand_down_autoupdate with
  _autoupdate_enabled forced true opened a real QMessageBox after the
  dialog stubs were restored. Reproduced in isolation (faulthandler:
  _on_auth_status_finished -> _stand_down_autoupdate). Fix: blockSignals(True)
  before waiting; finished.disconnect() segfaulted in Qt. It also hung a
  push gate once, before the fix.
  **Layman:** The window tests froze three times in one afternoon and then ran cleanly every time after; nobody yet knows why.
  Kind: investigate.
  Source: in-session-2026-10-01, while proving ONEUP-0204/0224 on main.

- ✅ [ONEUP-0233] **The tampered go-ahead scenario can fail under load: the hold ends "ok" without seeing the request.**
  Seen 2026-10-02 on v2 while two window-suite runs overlapped the engine
  suite: "a tampered go-ahead is refused whole" passed its first check (no
  step ran) for the payload "cache;touch /tmp/…" but the run ended
  @@DONE@@|ok with no "Refused an update request" — the shape of a hold
  that never saw go.request and timed out (the scenario sets
  ONEUP_HOLD_SECONDS=6). The other two payloads in the same loop passed,
  and the suite re-run alone was 398/0. ONEUP-0203's load test (CPU busy
  loops only) did not reproduce it, so that item's "load is not a cause"
  holds for CPU load, not for this. Suspects to measure first: the
  go.request-newer-than-hold.state mtime test at one-second granularity,
  and the 6-second ceiling under load.
  Resolved (2026-10-07): the ceiling, not the timestamps. Measured
  first: with both writers in their real shapes (the engine's
  write_whole for hold.state, a bash printf or the window's
  _write_go_request for go.request, written microseconds after
  hold.state appears) the go-ahead read as newer 750/750 times, so
  the mtime test is sound. Reproduced with the real scenario: a
  5.5 s stall before go.request is written, at ONEUP_HOLD_SECONDS=6,
  ends @@DONE@@|ok with no refusal — the exact failure; at 30 the
  same stall is refused correctly. The scenario's ceiling is a
  safety net only (a refused go-ahead ends the hold at once), so it
  is now 30, under reap_held_engine's 60. Engine suite 418/0.
  **Layman:** One of the update-safety tests sometimes fails when the computer is busy, even though nothing is wrong.
  Kind: fix.
  Source: in-session-2026-10-02.

- ✅ [ONEUP-0235] **The warning banner's Copy command button finds its command by English words.**
  banners._extract_command finds the command in a hint by the English cue
  "run: " and ends it at ", then", ", or" or ";". A translated hint carries
  neither, so the Copy command button would never show. Found while building
  ONEUP-0032, outside its scope. The fix is for the hint table to carry the
  command as data — a separate field per entry — rather than the window
  fishing it out of the sentence. No effect in 2.0, which ships English only.
  Resolved (2026-10-07): markers.HINT_COMMANDS holds each hint's
  command by code, and the two signing-key sentences name it as
  {command}, so a translation moves the slot and never retypes it.
  The window records each hint's command beside its sentence and
  passes the first to the banner; banners._extract_command is gone.
  The English shown is unchanged. Red first: a stand-in Hebrew
  translation reached the banner and Copy command did not appear;
  green after. A table check now refuses a hint that types a command
  into its sentence. Window suite 638/0, i18n-check 13/0. No main
  half: main has no translation, so the English cue still holds there.
  **Layman:** Once OneUp is translated, the button that copies a suggested fix command would stop appearing, because it looks for English words in the message.
  Kind: fix.
  Source: in-session-2026-10-02 ONEUP-0032 build.

- ✅ [ONEUP-0236] **The six project standards carry no marker saying they are this project's own, so the copied-standards check reports each as an undeclared copy.**
  ~/.claude/.githooks/check-copied-standards over the main worktree
  (2026-10-07) reported docs/standards/workflow.md, security.md,
  dependencies.md, coding.md, documentation.md and testing.md as
  UNDECLARED: each wears a global standard's name, overlaps it 0-1%,
  and declares nothing. They are this project's own rules, not
  forks, so the likely fix is an OWNED-HERE marker in each, per
  ~/.claude/standards/README.md. Seen while adding ONEUP-0203's
  exception; not fixed there.
  Shipped 2026-10-22 on main and v2: each of the six standards carries
  an OWNED-HERE marker under its title. check-copied-standards over both
  trees reported all six UNDECLARED before and "clean" after.
  **Layman:** A checking tool mistakes OneUp's own rule documents for out-of-date copies, because they don't say they belong to OneUp.
  Kind: chore.
  Source: in-session-2026-10-07 ONEUP-0203 write-doc.

- ✅ [ONEUP-0242] **Trim main's CLAUDE.md the way v2's was trimmed in 9722f16.**
  claude-config (messages 476 and 501) asked every project to cut
  start-up load. v2 moved the engine traps, the focus-ring trap and the
  v2-only-paths rule into path-scoped .claude/rules/ files, leaving a
  headline per trap in CLAUDE.md §6 (6.9k -> 4.5k tokens). main's CLAUDE.md,
  used by sessions in the main worktree, was not trimmed. Same method:
  verbatim moves, quotation-check per block, a pointer under each moved
  heading. Send claude-config the before/after "Memory files" figure.
  Shipped 2026-11-05 on main (0e2ddc8), merged into v2 keeping v2's own
  copies (98b3c90). main's own wording moved, verbatim per block.
  Measured with claude -p /context, "Memory files": main's CLAUDE.md
  5.3k -> 3.8k tokens (14.3k -> 12.9k in all). Figure sent to
  claude-config.
  **Layman:** Make the project notes that load at the start of every 1.4 session shorter, without losing any rule.
  Kind: chore.
  Source: claude-config-request-2026-10-08.
  Lanes: docs.

- 🚫 [ONEUP-0250] **The "Show download size" link is nearly invisible on an opened System row (blue text on the light-blue tint).**
  Seen 2026-10-10 on main (1.4.7, dark theme, text size Larger) while
  recording trailer footage: the opened row's gradient tint is light
  blue and the link keeps the normal link blue, so it reads as almost
  no contrast (picture: /mnt/Games/Trailers/work/oneup/shot4.png, not
  in the repo). Not yet measured with contrast.py, not yet checked on
  v2 or the light theme. Placement (main for 1.4.x, or v2 only) waits
  on that check: git grep the link's style on main first.
  Dropped 2026-10-13: duplicate of ONEUP-0237 (same link, same opened
  System panel). Its main-branch sighting is copied there.
  **Layman:** When you open the list of system updates, the link to show the download size is so faint it is almost impossible to read.
  Kind: accessibility.
  Source: in-session-2026-10-10.
  Lanes: gui, theme.
  Duplicate-of: ONEUP-0237.

- ✅ [ONEUP-0252] **The engine suite's check count dropped by one between two runs on 2026-10-10 with no engine or suite change.**
  tests/run-tests.sh counted 422 on v2 at 15:42 (local-CI for 73488ab)
  and 421 at 16:22 and 16:31; main went 338 to 337 the same way. The
  commits between touched only oneup/gui, tests/gui-smoke.py,
  CHANGELOG.md and ROADMAP.md. Both runs exit 0, so a check is counted
  on some runs and not others: diff the TEST/ok lines of two runs. A
  421-count log is kept at
  /mnt/Games/Scripts/Linux/oneup-suite-421-2026-10-10.log (outside the
  repo; delete once compared). Not the two pgrep-dependent checks,
  which count on both branches of their if.
  Resolved (2026-10-11), no defect: the count depends on
  ONEUP_TEST_NETWORK. local-CI.sh run by hand sets it to 1, so T-1
  (downloadcontentcdn.opensuse.org) runs and counts; githooks/pre-push
  sets it to 0, so T-1 prints SKIP and counts nothing. The 421 log held
  exactly that SKIP. Measured on v2: network on 422, off 421, and in
  both runs the printed ok lines equal the count; the only line that
  differs is T-1. main uses the same switch (git grep). Comparison logs
  deleted.
  **Layman:** One of OneUp's automatic engine checks seems to run only some of the time; find out which one and why.
  Kind: investigate.
  Source: in-session-2026-10-10.
  Lanes: engine, tests.

- ✅ [ONEUP-0254] **On Wayland, showing any message box re-centres every other open OneUp dialog too, undoing where the user moved it.**
  Found by the demoreel session's cold read of ONEUP-0247 (main 12fced5),
  2026-10-11; not yet seen on the live desktop. center_on_parent's KWin
  script centres every transient window of OneUp's pid, not only the one
  being shown. That was already true for the four hand-built boxes;
  ONEUP-0247's app-wide filter makes every static-helper box trigger it.
  Fix shape to decide: match only the newest transient, or only the one
  whose caption and size match the box. Reproduce first: open
  Repositories, move it, make it show a message box. Also from the same
  read, not filed separately: center_on_parent's X11 branch uses the
  parent's frameGeometry, which is wrong for a child-widget parent (all
  current callers pass a window; parent.window() would guard it).
  Resolved (2026-10-11): main fb9142a, v2 f8c3058. Reproduced live
  first: a test dialog moved to 150,150 jumped to 1770,943 when a
  message box was centred. Measured: one tick after show KWin does not
  yet list the new box, so "newest transient" alone still picked the
  moved dialog. Fix: run a tick after the first Expose (50 ms
  fallback), move only the newest transient of ours whose client size
  is the widget's, then stop. After: the dialog stayed at 150,150 and
  the box was centred, on both branches. gui-smoke check red without
  the fix, green with it. The X11 child-widget note from the same read
  was not changed: every caller passes a window.
  Follow-up (2026-10-11): ut-ants-39's cold read of fb9142a found no
  definite bug and three weak spots, all closed (main a292cf5, v2
  89e1bd0): the script also matches the parent's size, a widget hidden
  before it runs is skipped, and the plain timers take the widget as
  context. Confirmed in KWin's source that windowList() is creation
  order (Workspace::windows() only appends).
  **Layman:** If you moved a OneUp window such as Repositories and a message pops up, that window jumps back to the middle.
  Kind: fix.
  Source: peer-review-2026-10-11 demoreel.
  Lanes: gui.

- ✅ [ONEUP-0258] **main's documentation.md §7 misdescribes its own loop-tally check.**
  Three defects in main's copy, all pre-existing, both lanes found each.
  (1) What-checks-this row "§7 a loop tally balances | tests/docs-check.py"
  and §7's "tests/docs-check.py fails on it": check_loop_tallies skips a
  row with no bolded disposition (`if not counts: continue`), and §7 tells
  current rows to leave it unbolded, so every current-form row is checked
  by nothing. (2) §7's log-format template still shows a severity row
  ("3 high, 2 medium, 3 low") and "a dismissed finding still needs a
  severity", under a gate that emits none. (3) The "do not bold a bare
  number" bullet describes the span-pairing bug check_loop_tallies has
  since fixed (it matches each bold span on its own). v2's copy differs
  here (ONEUP-0100 balanced question tallies there), so check each branch
  against its own checker.
  Added (2026-10-11, loop 14 of the same run, both outside ONEUP-0257's
  change): (4) global CLAUDE.md rule 14 says a landed loop-log row is never
  edited; §7 states the loop-log subject without that clause, and §1.2's
  "read as the whole rule ... do not merge in the global file's extra
  clauses" could be read as dropping it. Say it in §7's "write the log"
  bullet. (5) §7's "every design document ... goes through review-contract"
  does not say whether a later edit to a Reviewed document needs a new
  run; with §1.2's displacement rule a reader may take it as replacing
  rule 14's trigger. Say that rule 14's trigger decides it.
  Resolved (2026-10-13, main 876e971): all five fixed in main's §7 and
  its What-checks-this row. The tally row now says a current-form row is
  checked by nothing; the template shows a Q-tally row; the severity and
  bare-number bullets are gone; §7 adopts global documentation.md §9.1's
  never-edited clauses and defers re-review to global rule 14's trigger.
  v2's §7 differs (ONEUP-0100); its side kept at the merge.
  **Layman:** The rules for writing review records describe the checker wrongly in three places, so a record can be wrong while the check stays green.
  Kind: doc-fix.
  Source: review-contract-2026-10-11 documentation.md (main) loop 13, outside ONEUP-0257's radius.
  Lanes: docs.

- ✅ [ONEUP-0290] **One command that builds the RPM from a commit in scratch space and lists or prints a file inside it.**
  User's decision, 2026-10-16. The recipe today: git archive
  --prefix=oneup-<version>/ into /mnt/Games/.oneup-rpm-scratch/SOURCES/,
  rpmbuild -bb --define "_topdir <scratch>" packaging/rpm/oneup.spec,
  then rpm -qlp / rpm2cpio to inspect, then delete the scratch (/tmp
  is RAM here). The script should do all of it and clean up after.
  Shipped 2026-10-22 as packaging/rpm/inspect-rpm.sh: `[--ref REF] list` or
  `cat PATH`. Builds from the commit (spec included) in a scratch directory
  under .git, removed on every exit, an interrupt included. Checked by hand:
  list, cat (matches git), a missing path, a bad ref, bad usage, --ref main,
  and SIGTERM mid-build leaving no scratch. shellcheck covers it in
  local-CI.sh; no suite runs it, since a build needs rpmbuild and the
  spec's BuildRequires.
  **Layman:** A shortcut for developers to build the installable package and look inside it, instead of a five-step recipe.
  Kind: chore.
  Source: user-decision-2026-10-16.
  Lanes: packaging.

- 📋 [ONEUP-0328] **main's window suite hung twice under heavy load on 2026-10-22, after the Rollback naming check.**
  Two of three runs of main's tests/gui-smoke.py (main d1a7ebe, load
  average 18-25) sat in poll (wchan poll_schedule_timeout) at 0% CPU;
  gdb could not attach (ptrace not permitted). One was inside local-CI
  (buffered log, location unknown); the other ran with python3 -u and
  stopped right after "every focusable widget in Rollback is named",
  before ONEUP-0304's focus-rectangle check, whose loop calls
  processEvents per widget. Nine runs since, at load 8-12, passed.
  Hypothesis, unconfirmed: the ONEUP-0225 class — a late probe's
  finished slot opening a real modal box inside that loop. Next: rerun
  under load with faulthandler.dump_traceback_later via runpy (as
  ONEUP-0225 did) and read the stack. Hung log kept at
  .git/oneup-scratch/gui-smoke-hang-2026-10-22-main.log.
  2026-11-05, main 0e2ddc8, load average 24 on 12 cores: one run of
  main's suite under a wrapper that logs every QMessageBox (exec and the
  four static calls) and every QDialog.exec, with the calling frames.
  Passed 469/0, no hang. It opened two boxes in the whole run, each
  closed by its own timer: "Check for updates" (the ONEUP-0247 centring
  check) and About (show_about). None opened anywhere near the Rollback
  naming check or the ONEUP-0304 focus-rectangle loop, which only shows,
  focuses and grabs. So the ONEUP-0225 hypothesis has no support from
  this run; it is not ruled out, because a hang is timing-dependent.
  Wrapper kept outside the repo:
  /mnt/Games/Scripts/Linux/.oneup-trace/run-smoke-boxes.py <seconds>
  (run from the checkout; it also dumps every stack via faulthandler at
  the deadline). Next: run main's local-CI with that wrapper when the
  load is high again and read the stack if it hangs. Any fix here is
  tests-only on main, so it needs a user grant (workflow.md §1.2).
  Related TS rows: gui-smoke.py:3425/3428/3435 child runs have no
  timeout (a hang with buffered output) and fixed-sleep races at
  4184/5181/4762 (ONEUP-0529).
  **Layman:** The window tests froze twice tonight while the computer was very busy, then passed nine times in a row once it calmed down.
  Kind: investigate.
  Source: in-session-2026-10-22, ONEUP-0236's local-CI on main.
  Lanes: tests.

- ✅ [ONEUP-0369] **main still has two defects v2 fixed: the Last run date's English month, and the light theme's faint progress fill.**
  Found by the ONEUP-0210 audit, 2026-11-05. Both fixes landed on v2
  only, but the defect is still in main:updater.py.
  - ONEUP-0182: refresh_last_run formats {when:%d %b %Y, %H:%M}; main
    never calls setlocale or QLocale, so the month is always English.
    v2 fix: 5d70ccf.
  - ONEUP-0198: QProgressBar::chunk is $accent (#4aa3ff to #22d3ee) on
    the light theme's progbg #dfe4ea, about 2.1:1 and 1.4:1, under 3:1.
    The dark theme passes. v2's fix (3010821) used colours the user
    chose for v2's eight themes; main has two themes.
  By the fix-by-kind rule a defect in both codebases lands on main
  first, but main is frozen to qualifying fixes (workflow.md §1), and
  0198 needs colours chosen for main's palette.
  User's decision, 2026-11-05: port both to a 1.4.12. 0182 is a
  mechanical port of v2's locale-aware date; 0198 takes the nearest
  colour in main's palette that clears 3:1, shown to the user before
  release.
  2026-11-05: both ported on main, 8a57d43 (not pushed). Light fill
  #1e66c8 -> #0e7490 (4.19-4.33:1 on #dfe4ea); main's caption sits on
  the bar, so the light chunk ink turns white (5.36-5.54:1; near-black
  was 3.5:1). Red 469/2, green 471/0, local-CI green. Preview shown to
  the user; release waits on their approval of the colours.
  Shipped in 1.4.12, 2026-11-05 (main 9702976, tag v1.4.12). User
  approved the colour preview. GitHub release has OneUp-x86_64.AppImage;
  OBS home:milnet:oneup and home:milnet built oneup-1.4.12-1.1 on all
  targets. Merged into v2 at 5e07ca9 (local-CI green).
  **Layman:** The released 1.4 app still shows the last-run date in English and draws a hard-to-see progress bar in the light theme; 2.0 already fixes both.
  Kind: fix.
  Source: ONEUP-0210-audit-2026-11-05.
  Lanes: gui.

- ✅ [ONEUP-0460] **release.sh cannot run unattended: its Proceed prompt aborts with no keyboard.**
  Measured 2026-11-30 cutting 2.2.0: run under cc-job, release.sh passed
  local CI, then `read -rp "Proceed ..."` read end-of-input and died
  "aborted", leaving the bump in the tree. Its clean-tree check then
  refused a re-run until the five bumped files were reset, so local CI
  ran twice (about 8 minutes each). Worked round with
  `printf 'y\n' | ./release.sh X.Y.Z`. Fix: a `--yes` option that
  answers the prompt, or a check up front that stdin is a terminal,
  so it refuses before bumping rather than after CI.
  Shipped 2026-11-30: `--yes` answers the Proceed prompt; without it, a
  run with no terminal on stdin refuses before the bump. Proved in a
  stubbed scratch clone: HEAD's script bumped, ran CI, then aborted
  leaving the bump; the new one refuses up front, and with --yes
  commits, tags and pushes (to a scratch remote).
  **Layman:** A release started in the background stops after its checks pass, and has to be undone and run again.
  Kind: enhancement.
  Source: release-2.2.0-2026-11-30.

## Standing — full review 2026-12-07

Every valid finding of the 2026-12-07 full-codebase review (review-tests,
review-code, verify-delivery, review-readability, review-readme, review-ledger),
merged across reports and verified at 59fd8d7. One batch per session, in order:
security, bugs, records, performance, readability.

### Batch 1 — security fixes

- ✅ [ONEUP-0471] **The suite's ONEUP_SYSTEM_PATH override can reach a live sudoers rule, unlike ONEUP_GUARD_FILE.**
  privilege.py:68 reads ONEUP_SYSTEM_PATH and actions.auth_cmnds
  (actions.py:60-76) builds the passwordless rule from it. The only
  live-rule refusal (actions.py:483, _guard_unfit_for_rule) tests the
  guard path alone, so the same class as ONEUP-0419 and ONEUP-0408 is
  still open for the binary lookup. Fix: refuse a live-policy grant when
  the override is set, the way the guard override is refused, and say so
  in security.md. Proof: a test that sets the override, points the
  policy file at the live directory and expects the grant to refuse; red
  before.
  Findings: EC-001.
  Severity: HIGH.
  Review type: Codebase.
  Resolved (2026-12-22, 99543b6): Both engines refuse a live rule
  while ONEUP_SYSTEM_PATH is overridden. Red: the old grant went on to
  install.
  **Layman:** A test-only setting could, if left switched on, change which programs the no-password rule trusts.
  Kind: security.
  Source: full-review-2026-12-07 (security, engine-core).

- ✅ [ONEUP-0472] **The test that no private key is committed can never fail, because git grep reads the pattern as an option.**
  The test that no private key is committed can never fail, because git
  grep reads the pattern as an option. Where:
  tests/self-update-test.py:342.

  Fix: Put -e before the pattern in the git grep call, and fail the test
  on a git exit code of 2 or more.

  Prove: Red: run the probe as written and see exit 129 with empty
  output; then fail it on a planted PEM header in a scratch copy after
  the fix.

  Findings: TS-001.
  Severity: HIGH.
  Review type: Test.
  Resolved (2026-12-22, 99543b6): The pattern is passed with -e and a
  git error raises. Red: a planted key was not found.
  **Layman:** The check that guards against a secret signing key being committed does nothing today, so a leaked key would go unnoticed.
  Kind: security.
  Source: full-review-2026-12-07 (security, tests).

- ✅ [ONEUP-0473] **release.sh signs the AppImage it finds by tag, not the build it waited for.**
  Class: signing step trusts an asset by name. release.sh:122 downloads
  the release asset by tag; nothing ties it to the run waited on at
  :104-119. A stale local tag (:99) is a second way in. This is
  self-update's trust anchor. Fix: fetch the run's own artifact with gh
  run download and refuse to sign unless its sha256 equals the asset's.
  Prove it: a test double for gh whose release asset differs from the
  run artifact must make release.sh stop before signing. Detail is in
  the local ledger.
  Findings: TD-001.
  Severity: MEDIUM.
  Review type: Codebase.
  Resolved (2026-12-22, 99543b6): release.sh compares the release's
  AppImage with the awaited run's artifact (kept 14 days) and signs
  only a match. Red: a planted release file was signed.
  **Layman:** The release script could sign a different file than the one it just built.
  Kind: security.
  Source: full-review-2026-12-07 (security, tooling-docs).

- ✅ [ONEUP-0474] **The AppImage build installs hashed packages without forcing wheels, so a source build could run outside hash checking.**
  Class: dependency integrity (hash checking). release.yml:110 and
  packaging/appimage/build-appimage.sh:30 run pip install -r
  requirements.txt with hashes but no --only-binary, so a pin with no
  wheel would build from source, and its build backend is outside hash
  checking. Decided 2026-12-07: pip download --only-binary :all:
  --require-hashes --python-version 3.14 fetched a wheel for all 12 pins
  (newest tag manylinux_2_34, inside ubuntu-latest), so add
  --only-binary :all: at both sites. Prove: the same pip download, and
  local-CI --full builds the AppImage.
  Findings: TD-002.
  Severity: MEDIUM.
  Review type: Codebase.
  Resolved (2026-12-22, 99543b6): --only-binary :all: at both sites
  and on the jeepney install in release.yml. pip fetched a wheel for
  all 12 pins; local-CI --full built the AppImage.
  **Layman:** A build step might fetch unchecked helper code; one online check settles it.
  Kind: security.
  Source: full-review-2026-12-07 (security, tooling-docs).

- ✅ [ONEUP-0475] **The passwordless-rule installer checks temp files that the user can still replace before they are installed.**
  actions.py:496-525 writes the rule and guard to user-owned temp files
  (_spill, :542), runs visudo -cf on them, then sudo install copies the
  same paths. Only a process of the same user could swap them, and
  security.md trusts that user, so this is hardening. Fix: stage the
  files where only root can write, or install from a root-made copy.
  Proof: a test with a mock sudo that swaps the file between the two
  calls must see the install refuse or install the checked bytes.
  Findings: EC-002.
  Severity: LOW.
  Review type: Codebase.
  Resolved (2026-12-22, 99543b6): visudo and install read the text on
  standard input. Red: a file swapped after the check was installed.
  Also run against real sudo 1.9.17p2 in a container. The frozen Bash
  fallback is unchanged.
  **Layman:** The rule file is checked in a place others could touch before it is installed.
  Kind: security.
  Source: full-review-2026-12-07 (security, engine-core).

- ✅ [ONEUP-0476] **The log scrubber leaves the end of a password visible when the password contains an at-sign.**
  scrub.py:16 `_URL_LOGIN` matches `[^\s/@]+@`, so for a URL login whose
  password holds an at-sign the match stops at the first one and the
  rest stays in diagnostics and the service journal. Fix: let the login
  run to the last at-sign before the path. Proof: add the case to the
  scrub tests (service-test and the gui-smoke diagnostics check); red
  before.
  Findings: EC-003.
  Severity: LOW.
  Review type: Codebase.
  Resolved (2026-12-22, 99543b6): The login runs to the last at-sign
  before the path. Red in the gui-smoke diagnostics checks.
  **Layman:** Text shared for support could still show part of a password.
  Kind: security.
  Source: full-review-2026-12-07 (security, engine-core).

- ✅ [ONEUP-0477] **The diagnostics report can leave the home path prefix or the host name in text a user shares.**
  oneup/gui/diagnostics.py:97 and :109. The privacy scrub is a raw
  substring replace for the home folder and matches only the full host
  name, so a short host label can get through. Fix: match on a path
  boundary and scrub the short label too. Prove with a red test that
  feeds a longer path with the home as prefix and a fully qualified
  host name.
  Findings: GX-004.
  Severity: LOW.
  Review type: Codebase.
  Resolved (2026-12-22, 99543b6): The short host label is hidden, and
  so is a folder beside the home one that starts with its path. Red:
  three diagnostics checks.
  **Layman:** The report a user shares can still show their computer name.
  Kind: security.
  Source: full-review-2026-12-07 (security, gui-extras).

- ✅ [ONEUP-0478] **The AppImage lock pins a setuptools that has a published advisory.**
  Class: known-vulnerable dependency.
  packaging/appimage/requirements.txt pins setuptools 84.0.0 (via
  pyinstaller); GHSA-xmj3-9gf7-h52w, fixed in 84.1.0 (84.2.1 is
  current). The advisory is for a Windows-only path, so the Linux build
  is likely unaffected, but security.md section 9 makes an advisory not
  a choice. Fix: re-resolve the set with the file header command, then
  run the gate and an AppImage build. May share a sitting with
  ONEUP-0385. Prove it: pip-audit on the new lock reports nothing.
  Findings: TD-003.
  Severity: LOW.
  Review type: Debt.
  Resolved (2026-12-22, 99543b6): setuptools 84.2.1 with fresh hashes;
  pip-audit on the lock reports nothing; the AppImage built.
  **Layman:** One tool inside the app build has a known problem notice; updating it clears it.
  Kind: security.
  Source: full-review-2026-12-07 (security, tooling-docs).

### Batch 2 — engine system-update bugs

- ✅ [ONEUP-0479] **A zypper update that installed everything but had a failing package script is reported as part-updated, with reboot advice withheld.**
  oneup/engine/steps.py:855 _zypper_ok accepts 0, 100-103 and 106 but not
  107 (rpm scriptlet failed after the transaction). _commit_pass then
  returns False, :1029 sets SYS_PARTIAL, later steps are skipped and
  __main__.py:474 withholds reboot advice even for a kernel that landed.
  The same informational set is also written in _DRY_RUN_OK (steps.py:648)
  and actions._INF_FIRST/_LAST (actions.py:359, which omits 106).
  Fix: one shared set of informational exits (107 included), used by all
  three, plus a hint that a package script failed. Check zypper(8) first.
  Prove: mock zypper exiting 107 after installing; run must report the
  install, advise the reboot and run later steps. Red before the fix.
  Findings: ES-001.
  Severity: HIGH.
  Review type: Codebase.
  Fixed in 2688345. zypper's 107 (installed, but a package's own script
  failed) counts as installed in zypper_ok (steps.py); the window says a
  script failed.
  **Layman:** If one package's install script complains, OneUp wrongly says the update only half worked and hides the restart advice.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-steps).

- ✅ [ONEUP-0480] **State from the first attempt leaks into the auto-skip retry, giving a wrong failure message and wiping the package cache.**
  oneup/engine/steps.py module globals are not scoped per attempt.
  (1) DL_RETRY_FAILED (set :1021) is never cleared, and the :1165 arm has
  no "not SYS_PARTIAL" guard, so a part-updated system after a good retry
  says "Nothing was installed". (2) SYS_DOWNLOAD_BEGAN is decided at the
  end (:1073) from a log the retry's download pass truncated, so run_cache
  (:603) cleans downloads the first attempt fetched (ONEUP-0087/0228).
  Hits the unattended --auto-skip-repos path.
  Fix: add the guard and clear the flag when a later download succeeds; set
  SYS_DOWNLOAD_BEGAN after each download pass (e.g. in _download_status).
  Prove: two mock scenarios in tests/run-tests.sh (red first), one for each
  symptom.
  Findings: ES-002.
  Severity: MEDIUM.
  Review type: Codebase.
  Fixed in 2688345. The first attempt's download-failed flag is reset
  per attempt, and what it downloaded is kept; a failed commit after the
  retry says part-updated.
  **Layman:** After an automatic retry OneUp can say nothing was installed when it was, or throw away packages it had already downloaded.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-steps).

- ✅ [ONEUP-0481] **The Python engine has no fallback when zypper lacks --download-only, though ONEUP-0085 promises one.**
  oneup/engine/steps.py:1023 returns False on a real download failure, so a
  usage error ("unknown option --download-only") becomes a failed step.
  ONEUP-0085 section 6 and T-2 say the engine falls back to a single
  un-split pass with a hint. rg finds no fallback. ONEUP-0085 section 8
  ports only section 5 to the Python engine, so which side is wrong is a
  decision for the user.
  Fix: implement the fallback, or amend the spec to record that the Python
  engine dropped it. Prove: mock zypper rejecting --download-only; the run
  must complete (if implemented).
  Findings: ES-003.
  Severity: MEDIUM.
  Review type: Codebase.
  Resolved 2026-12-22 by amending the spec, the user's decision: section
  6 of docs/specs/ONEUP-0085-stoppable-download.md no longer promises a
  fallback, and T-2 is withdrawn. Neither engine ever had one; no code
  changed.
  **Layman:** On an old zypper that cannot download first, OneUp fails instead of updating the old way.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-steps).

- ✅ [ONEUP-0482] **Pressing Stop while a download ends with exit 143 can report a clean finish although nothing was installed.**
  oneup/engine/steps.py:1024-1026: when SYS_DL_RC == 143 the function sets
  SYS_STOPPED and returns True, but announce_stop() (called only from
  __main__.py:665) never runs, so with system selected last the run prints
  "All selected steps completed cleanly" and DONE|ok. Verified by the
  step-3 probe. Rare, since real zypper exits 105 which is handled.
  Fix: make the main loop treat SYS_STOPPED as a stop (announce it, DONE
  stopped). Prove: mock zypper that exits 143 under --steps=system; red
  today (DONE|ok), green after (stopped).
  Findings: ES-004.
  Severity: MEDIUM.
  Review type: Codebase.
  Fixed in 2688345. The run loop in __main__.py announces the stop
  whenever the system step was stopped, so exit 143 is never a clean
  finish.
  **Layman:** If you press Stop in an unusual moment, OneUp may say the update finished fine when it did nothing.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-steps).

- ✅ [ONEUP-0483] **The package-size lookup can grow without limit and ignore its time limit on a bad metadata file.**
  oneup/engine/pkgsizes.py:124: with no </package> in the stream the loop
  keeps appending to buf, skips the deadline test (:127), and rescans the
  whole buffer each time. The .gz branch (:171) arms no watchdog (only
  .zst, :183). _tree_pass (:150) skips its time check the same way. Breaks
  ONEUP-0259 INV-4 "the size lookup is bounded".
  Fix: test ends on every read, cap buf (e.g. 8 MiB without a closing tag
  returns {}), check the deadline per iterparse event, arm a timer for
  .gz. Prove: a stream of 100 MiB without </package> returns within the
  budget and under a memory cap (red today).
  Findings: ES-005, ES-029.
  Severity: MEDIUM.
  Review type: Codebase.
  Fixed in 2688345. _Bounded in pkgsizes.py checks the time limit on
  every read and refuses more than 8 MiB with no completed package. .gz
  files get no separate watchdog: they are plain local files read a
  chunk at a time, so the same check covers them.
  **Layman:** A damaged package list could make OneUp use a lot of memory and hang instead of giving up after 15 seconds.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-steps).

- ✅ [ONEUP-0484] **A "|" in a repository name makes OneUp skip refreshing that repository.**
  oneup/engine/parsers.py:278 splits each zypper lr -u row on "|". A name
  like "Main | Extra" shifts the columns: an enabled repo drops out of
  enabled_aliases (never refreshed, update runs on stale metadata), and a
  disabled one whose name holds "| yes" counts as enabled. Probe confirmed.
  ONEUP-0025 step 1 prescribes the same split.
  Fix: count the fixed columns from the right (URI last) or use
  zypper --xmlout lr. First check whether real zypper escapes "|".
  Prove: a table row with the name "Main | Extra" keeps main enabled.
  Findings: ES-006.
  Severity: MEDIUM.
  Review type: Codebase.
  Fixed in 2688345. _enabled_rows in parsers.py takes the column count
  from the header and joins extra fields back into the name. Measured:
  zypper 1.14.103 does not escape the character.
  **Layman:** A repository with a vertical bar in its name can be silently left out of the refresh.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-steps).

- ✅ [ONEUP-0485] **Five small gaps in the system and Flatpak steps: ignored exit statuses, a crash on a bad env value, and a repeat 103 counted as success.**
  oneup/engine/steps.py: (a) :349-350 flatpak unused-runtime cleanup exit
  codes discarded; check both, send a non-fatal hint. (b) :1253 disable_repo
  result ignored, so a part-failed disable still retries; retry only if all
  succeeded. (c) :107 float(os.environ...) raises at import on a bad
  ONEUP_FLATPAK_TIMEOUT; use privilege.env_seconds. (d) :933-937 a second
  103 after the rerun counts as success; treat as not ok. (e) :1273 add the
  comment saying why an empty --skip-repo is skipped. (d) shares
  _zypper_ok with engine-steps-b1: do after it.
  Prove: one red test per (a)-(d) in tests/run-tests.sh.
  Findings: ES-007, ES-008, ES-009, ES-010, ES-027.
  Severity: LOW.
  Review type: Codebase.
  Fixed in 2688345, all five: clean-up exit statuses are checked, a bad
  env value falls back, a repeat 103 is not a success, and the auto-skip
  does not retry when a source would not switch off.
  **Layman:** Several small things in the update steps fail quietly or crash on odd input.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-steps).

- ✅ [ONEUP-0486] **Three small robustness gaps in repository and Flatpak parsing: a odd digit crashes, a temp file is left behind, a comma locale reads sizes as 0.**
  (a) oneup/engine/repos.py:248 "²".isdigit() is True but int() raises:
  use isascii() and isdecimal(). (b) repos.py:428-433 a failed write leaves
  the mkstemp file; unlink it in the error path. (c) parsers.py:217 the
  Flatpak size regex needs "."; pin LC_ALL=C on the flatpak call (check
  real output under a comma locale first). (d) repos.py:474 redirectable
  uses splitlines() but make_cdn_reposd splits on "\n" (:164): use
  split("\n") in redirectable.
  Prove: red test per item (enabled=² file; failing os.replace leaves no
  temp; comma-locale listing; a \v line inside a baseurl line).
  Findings: ES-012, ES-013, ES-014, ES-015.
  Severity: LOW.
  Review type: Codebase.
  Fixed in 2688345. repos.py accepts plain digits only and removes its
  temp file when the write fails; Flatpak is asked in C.UTF-8, because
  1.18.6 prints a comma under de_DE.
  **Layman:** Small fixes so odd characters, failed saves and non-English number formats do not break parts of the update.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-steps).

### Batch 3 — engine plumbing bugs

- 📋 [ONEUP-0487] **When the log cannot be opened, quitting the window mid-update can kill the package transaction.**
  runstate.py:190-194 returns before installing the stdout guard when
  the log will not open. markers.out/err are bare prints, so a closed
  pipe raises. In proc.stream_filtered the except arm prints first
  (proc.py:522), so the drain at :524-526 is skipped and zypper dies
  mid-commit. Also: _pump (proc.py:149-155) has no guard (EC-010);
  stream_job has none where stream_filtered has one (proc.py:560,
  EC-032); after a fault PROGRESS_SEEN is set to 0 (proc.py:527, EC-030)
  and the canary at steps.py:1108 reads it. Fix: install a log-less
  mirror on every path, drain before printing, share one guard. Proof:
  engine-suite scenario with an unwritable log and a closed stdout
  during a mock transaction; red before.
  Findings: EC-009, EC-010, EC-030, EC-032.
  Severity: HIGH.
  Review type: Codebase.
  **Layman:** If the log file cannot be made and the window closes, an update could be cut off half way.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-core).

- 📋 [ONEUP-0488] **The wait for a held package lock skips the download and install steps and is shared badly after one timeout.**
  rootops.py:209 lists system-download and system-commit in
  LOCK_RETRY_OPS, but they run through root_stream or stream_filtered
  (privilege.py:582-607, steps.py:892), never root(), so the entries are
  dead (EC-017). The give-up latch (privilege.py:462) also blocks the
  repository re-enable in cleanup, which then fails at once (EC-016).
  When the service route falls back, _service_root calls root() inside
  root()'s own loop, so retries nest (EC-029, privilege.py:565). Fix:
  give the streamed ops a wait or drop the entries; bypass the latch for
  cleanup; call the sudo path directly on fallback. Proof: engine-suite
  scenarios with a mock zypper exiting 7 once; red before.
  Findings: EC-016, EC-017, EC-029.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** If another program holds the package manager, OneUp waits for it in some places but not others.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-core).

- 📋 [ONEUP-0489] **A stream of progress dots with no line break looks like a dead run to the window.**
  proc.py:150 iterates the child's text pipe by line, so output without
  a newline is not seen until one arrives, against ONEUP-0054 §4.3.3
  (liveness inferred from raw chunks). repos.refresh_repos streams
  through it (repos.py:354). Fix: read raw chunks and split lines in the
  pump. Proof: a mock child that prints dots for longer than the
  window's idle limit; the window must count it alive; red before.
  Findings: EC-011.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** A slow refresh that prints only dots might be shown as stuck.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-core).

- 📋 [ONEUP-0490] **The window and the service keep two lists of never-restart services that can disagree.**
  banners.py:42 and rootops.py:130. Display-manager link target
  without .service: rootops treats the whole name as critical, the
  window ignores it. No test compares them; this copy has no pointer.
  Fix: align and add a test comparing both on sample names plus the
  comment (rootops.py:128 says no test compares them). Prove: red test with such a link.
  Findings: GX-033, EC-059.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** The window could offer to restart the login screen.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0491] **Child-process kill helpers have unchecked corner cases, and their docs hide two of them.**
  proc.py:504-518 (timer is non-daemon, skips killpg once the leader
  exits, catches only Exception), proc.py:281 kill_group uses
  getpgid(pid) where BoundedBatch.kill uses the pid (:219), and can fail
  after a reap. All latent: no privileged call passes a deadline. Docs:
  kill_group does not say the child must have its own session (:273);
  the streamed-with-a-deadline output is held until exit and lost on
  expiry (:72, :254); :60 names a Bash helper that no longer exists.
  Fix: use killpg(pid), make the timer a daemon, widen the except, and
  correct the docstrings. Proof: a unit probe in the engine suite for
  each.
  Findings: EC-012, EC-013, EC-031, EC-053, EC-054.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Rarely used safety code for stopping child programs could misfire.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-core).

- 📋 [ONEUP-0492] **Run-state files can be removed by a later hold, and Stop trusts the wall clock.**
  runstate.py:463-465 unlinks hold.state and go.request whoever wrote
  them (no launch-pid check), and proc.py:336 / runstate.py:452 compare
  wall-clock mtimes with no future-time guard. Also every printed line
  costs four flushes (runstate.py:140-159, :151; proc.py:413). Fix:
  unlink only our own record, clamp a future mtime, flush once per line.
  Proof: engine-suite scenarios with two holds and with a future-dated
  stop.request; red before.
  Findings: EC-014, EC-015, EC-033.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Small timing and clean-up slips in the files that tell the window what the engine is doing.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-core).

- 📋 [ONEUP-0493] **Cleanup can hang on the keep-alive and can signal a reused process id.**
  privilege.py:364 runs `sudo -n -v` with no timeout, so the 5 s join at
  :692 can give up on a live thread. privilege.py:662-683 reaps askpass
  dialogs from an earlier ps snapshot, tests the parent by substring
  "sudo", and kills without a re-check. Fix: add a timeout, re-read the
  pid and parent just before the kill. Proof: a probe where the pid is
  replaced between snapshot and kill.
  Findings: EC-018, EC-019.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Clean-up at the end of a run might wait too long or stop the wrong helper.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-core).

- 📋 [ONEUP-0494] **Engine entry reports wrong counts or all-clear in four corners.**
  (1) __main__.py:442 counts snapper row 0, the live pseudo-entry the
  csv path skips (rootops.py:118). (2) __main__.py:187 refuses only when
  no step name is valid, so --steps=sytem,flatpak runs flatpak silently.
  (3) --check --steps=orphans,cache prints CHECK TOTAL 0 and DONE ok
  (actions.py:338-350), the all-clear the comment at :182 forbids. (4)
  actions.py:265 counts invalid flatpak rows it does not list. (5) Early
  returns skip --notify (:242, :667, :683, :703), only for a hand-typed
  flag. Fix each; proof: engine-suite scenarios, red before.
  Findings: EC-008, EC-020, EC-025, EC-026, EC-034.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** A few terminal-run corners give a count or an all-clear that is not true.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-core).

- 📋 [ONEUP-0495] **The system service has four small gaps in audit and failure handling.**
  server.py:359, :584 and jobs.py:78 start threads with no try;
  _save_paused failure is only audited on error (:434, spec §4.5 says
  write before the job); an Invalid refusal from option parsing (:332)
  writes no audit line, against INV-14; and a failed Job start rewrites
  the paused record when pending and alias are both None (:440). Fix:
  guard, audit, test pending is not None. Proof: service-test scenarios,
  red before.
  Findings: EC-021, EC-022, EC-023, EC-065.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** The root helper service might miss writing an audit line, or fail untidily, in rare cases.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, engine-core).

### Batch 4 — window bugs

- 📋 [ONEUP-0496] **The window restores its position with a private copy of the placement helper that lacks its guards.**
  window.py:1018-1046 hand-writes "wait 300 ms after Expose, else fall
  back at 1 s". Its 1 s fallback (window.py:1031) fires unconditionally,
  even after an Expose, and has no isExposed() check; placement._fall_back
  has both. A replay can therefore come before the 300 ms KWin settle time.
  Also placement.py:120-121,133-134 swallow errors with no why-comment and
  :117-118 never reads Scripting.start's return code.
  Fix: use placement._when_exposed; comment each catch; check start's rc.
  Keep gui-smoke's w._placement_pending waits (5028, 5052, 5205) working.
  Prove: pump events with Expose at 900 ms; assert one replay, after 300 ms.
  Note: S1 reports gui-smoke.py:5063 cannot catch this (test area).
  Findings: GC-010, GC-011.
  Severity: HIGH.
  Review type: Codebase.
  **Layman:** The window may move itself before the desktop is ready, so it lands in the wrong place.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0497] **A damaged run.state or hold.state file can stop OneUp starting or leave its buttons locked.**
  window.py:877 reads run.state strictly inside "except OSError", so a
  non-UTF-8 file raises UnicodeDecodeError (a ValueError) out of
  Updater.__init__; the record is cleared only after parsing, so every
  later launch fails. run.py:248 does the same with hold.state in
  _hold_wait_tick, leaving the controls disabled.
  Fix: catch (OSError, ValueError) in both, and clear the bad run.state.
  Prove: gui-smoke scenario writing b"\xff\xfe" to run.state and to
  hold.state; red before (window fails to build / controls stay
  disabled), green after.
  Findings: GC-001, GC-002.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** If a state file is damaged, OneUp could refuse to open until someone deletes it by hand.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0498] **A Check started beside a held size preview wipes the size, so the window later says nothing to download.**
  run.py:532 calls size_link.reset() on the check-beside-hold path
  (_reset_for_run, run.py:565-566). The preview keeps running; when its
  hold ends with exit 0 and no new SIZE, run.py:423-428 shows
  nothing_to_download() although updates exist.
  Fix: do not reset the size link when the preview is still the owner of
  the size (beside_hold), or re-ask on hold exit.
  Prove: gui-smoke scenario: hold running, press Check, let the hold exit
  0 with no SIZE; assert the size line is not "nothing to download".
  Findings: GC-003.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** Pressing Check while a size preview waits can make OneUp wrongly claim there is nothing to download.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0499] **The Recenter button does nothing off KDE, and on X11 can move a large window off screen.**
  window.py:1167 calls placement.kwin_recenter(), which drops
  run_kwin_script's False (placement.py:339); the button is always shown
  (window.py:359), so on Wayland desktops other than KDE it silently does
  nothing. window.py:1172 (X11 branch) does not clamp as
  placement.py:198-199 and :344-345 do, so an oversized window goes to a
  negative offset.
  Fix: return the bool and hide or disable the button or tell the user;
  clamp the X11 branch the same way.
  Prove: unit-style gui-smoke check with run_kwin_script stubbed False
  (button state or message), and a frame larger than the screen on the
  X11 path (top-left not negative).
  Findings: GC-004, GC-005.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** A visible Recenter button can do nothing without saying so, and may push a big window off screen.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0500] **The About box has two nameless Tab stops, breaking the accessibility floor.**
  window.py:1511 gives Qt.TextBrowserInteraction to every QLabel in the
  About box, which makes the pixmap icon label and the title label focusable
  (V3 offscreen probe: focusPolicy 0 -> 11). A focusable widget with no
  accessible name breaks ui-and-accessibility.md section 2; no sweep covers About.
  Fix: set the flags only on the label whose text contains "<a ".
  Prove: add About to the accessible-name sweep in gui-smoke; red now.
  Findings: GC-006.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** Keyboard and screen-reader users land on unnamed things in the About box.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0501] **Closing the window can freeze it for about 10 seconds, and a failed position query leaves a stale saved position.**
  placement.main_frame_position runs on the GUI thread from
  window._remember_geometry (window.py:1007): three dbus-send calls with
  timeout 3 (placement.py:113-118,132) surround the 1.5 s journal poll
  (:378-404), so the bound is about 10.5 s. When the query fails,
  window.py:1008 keeps an older frame_pos and the next show replays it.
  Geometry is also saved only on close paths (window.py:264, unsettled:
  needs a real logout to know whether closeEvent arrives).
  Fix: run the query off the GUI thread or under one deadline; clear
  frame_pos when the query fails; also save in aboutToQuit.
  Prove: stub dbus-send to sleep; assert close returns within the
  documented bound; assert frame_pos cleared on a failed query.
  Findings: GC-007, GC-008, GC-009.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** Closing OneUp can hang on some desktops, and it may reopen in an old spot.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0502] **A headless check or update that cannot find its engine or log folder fails with no notification.**
  app.py:89-94 and :117-122 return 1 when paths.engine_available() is
  false or the log cannot be opened, with stderr only. The weekly timer
  user sees nothing. The run-fails row of ONEUP-0022 covers an engine
  failure, not a missing engine (S2 verification: PARTLY).
  Fix: call the notifier (or journal) before returning 1.
  Prove: run the headless entry with a missing engine and assert a
  notification (or logged line) in the gui-smoke headless scenario.
  Findings: GC-012.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** If the weekly update cannot start, OneUp fails silently instead of telling you.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0503] **The theme list highlight can fall under 3:1 in high contrast, and two surfaces are not measured.**
  theme.py:411 and :750 recolour the open theme list's whole fill on focus,
  so the current item shows only as selection-background (rowhov) on the
  focus fill: about 2.6:1 by hand, 2.12 and 1.68:1 in high contrast
  (computed, not rendered; UNSETTLED). theme.py:501-504 and :700 set no
  selection colours for RollbackList. contrast.py:98 measures tag on
  win/logbg only though Tagline sits on card.
  Fix: render offscreen and measure first; then stop recolouring the list
  fill on focus, add selection colours for RollbackList (both sheets), add
  card to the tag row and a focus_report row for the list selection.
  Prove: focus_report row red before, green after.
  Findings: GC-021, GC-022, GC-023.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** Some highlights in low-vision modes may be too faint to see.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0504] **Two runs in one second can share a log file, and a half-copied engine folder blocks the AppImage for good.**
  paths.py:131 names logs by a one-second stamp with no existence check,
  and the engine opens the log for append, so two runs interleave.
  paths.py:376 os.replace onto a non-empty incomplete dest fails; the
  OSError is swallowed and the incomplete dest is never removed, so every
  launch reports "engine not found".
  Fix: suffix on collision (or O_EXCL); remove an incomplete dest first.
  Prove: unit checks: same-second call twice gives two names; an empty
  dest folder is replaced.
  Findings: GC-014, GC-015.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Rare file-name clashes can mix two runs' logs or leave the AppImage unable to start.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

- 📋 [ONEUP-0505] **Two banner texts are wrong: one sentence lacks its full stop, and a refused skip-repo remedy vanishes.**
  markers.py:348-349 "OneUp couldn't ask fwupd" has no full stop and is
  joined with whole sentences in the check banner (run.py:1376-1384).
  run.py:1167-1176: a skip-repo remedy whose alias fails repos.alias_ok
  reaches neither _remedy_skips nor _remedy_unknown, so it is dropped
  silently.
  Fix: add the stop (and update the catalogue string); route a refused
  alias to _remedy_unknown.
  Prove: render the check banner with the fwupd hint; feed a REMEDY with a
  bad alias and assert the banner says something.
  Findings: GC-016, GC-017.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Small wording and silence bugs in the warning banner.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-core).

### Batch 5 — dialog, tray and self-update bugs

- 📋 [ONEUP-0506] **The Passwordless consent box says firmware updates run without a password, but they may still ask.**
  oneup/gui/auth.py:183-184 lists firmware among the commands that
  run without a password. ONEUP-0092 says the firmware step runs
  fwupdmgr with no sudo and may still prompt. Fix: reword the text and
  its translation. Prove: a smoke check on the dialog text, or review
  of the string against ONEUP-0092:33.
  Findings: GX-001.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** The permission box promises more than it delivers.
  Kind: review-fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0507] **Starting OneUp turns a start-at-boot entry the user disabled back on.**
  oneup/gui/autostart.py:127 rewrites any existing entry whose text
  differs, using text that holds X-GNOME-Autostart-enabled=true, so a
  Hidden=true or enabled=false entry is re-enabled. _startboot_enabled
  tests only exists() (:66). Fix: keep the user-set keys when
  refreshing. Prove: red test with a disabled entry that must stay
  disabled.
  Findings: GX-002.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** Switching the tray off in the desktop settings does not stick.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0508] **Stopping the weekly timer unit can send SIGTERM to a running update.**
  oneup/gui/autostart.py:56-58: the unit has no KillMode, so systemd
  signals the whole group when the unit stops; the engine exits on
  SIGTERM (privilege.py:754). security.md 6.1: never signal the engine
  to stop a transaction. Fix: needs a decision (KillMode=process, or do
  not stop a running unit); measure the zypper child first. Prove: a
  test with a running mock engine while the unit is disabled.
  Findings: GX-003.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** Turning off the weekly update during a run could kill the update half way.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0509] **Clicking Roll back twice can start a second rollback over a running one.**
  oneup/gui/rollback.py:113 creates a new QProcess with no state
  check (compare :170-172); the button is hidden only at run.py:516.
  Fix: return if the process is running. Prove: red test that
  triggers the action twice.
  Findings: GX-010.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** A double click could start two rollbacks.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0510] **The release check can crash on a nested reply and never times out.**
  oneup/gui/app_update.py:161 catches ValueError, but deeply nested
  JSON raises RecursionError (INV-19: never raises out of the network
  slot). :142 sets no transfer timeout (Qt default 0 = none). Fix:
  catch RecursionError; setTransferTimeout. Prove: red tests with
  100000 nested brackets and a stalled mock reply. Annotate ONEUP-0112.
  Findings: GX-006, GX-007.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** A bad reply from the update server could hang or crash the check.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0511] **A killed self-update leaves temp files, and the restart waiter may wait on the wrong parent.**
  oneup/gui/self_update.py:156-166 cleans only on exceptions, so
  SIGKILL leaves .OneUp-update-* (INV-8). :234 adds a python3 parent
  with no sys.frozen test; the waiter polls up to 60 s (matches spec
  ONEUP-0112:281, a design gap). Fix: sweep stale temps at start;
  decide the parent rule. Prove: red test with a stale temp file.
  Findings: GX-008, GX-009.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Leftover update files can pile up beside the app.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0512] **A few window sentences are untranslated or glued together from fragments.**
  rollback.py:57 untranslated "snapshot"; settings_dialog.py:130-131
  leading-space fragment used at 170,174,179; i18n.py:131 " %n
  source(s) set aside" joined at run.py:1489; i18n.py:149 hard-coded
  "days". Fix: whole translatable sentences; comment or (s) form.
  Prove: i18n-check plus a smoke check for each string.
  Findings: GX-011, GX-012, GX-013, GX-014.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Some text cannot be translated properly.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0513] **The reboot and service-restart handlers ignore a crashed helper.**
  banners.py:339 and :449 discard the QProcess status, so a crash
  reads as an exit code (ONEUP-0420 rule held only in repos and
  rollback). Fix: one shared exit-status helper. Prove: red test with
  CrashExit and code 3.
  Findings: GX-017.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** A crashed helper can be reported as the wrong failure.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0514] **The details dialog and package parsers raise on odd input.**
  packages.py:68,85 and flatpak_details.py:115 int() on a very long
  digit string raises (3.13 limit); details_dialog.py:350 bare gmtime;
  :317 marks ids asked before a catalogue exists; :432 remove fallback
  only via change=remove; :294 daemon thread open design question.
  Fix: bound lengths, share the guard, mark asked later. Prove: red
  tests with 5000 digits and an out-of-range time.
  Findings: GX-019, GX-020, GX-021, GX-022, GX-023.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** A strange package record could break the details window.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0515] **The weekly-check switch and the tray check can disagree with reality.**
  autostart.py:261-264 ignores whether the timer installed (switch
  reads on, no timer); tray.py:136 _tray_check never tests
  win._run_active (a second engine during a run, harm unverified);
  window.py:1244 contrast toggle skips tray.refresh_icon (effect
  unverified). Fix: revert on failed install, add the guard, call
  refresh_icon. Prove: red tests for each.
  Findings: GX-030, GX-034, GX-035.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** A switch can say on when nothing is scheduled.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0516] **Thinning snapshots with a failed cleanup shows a false all-clear, and Skip can hit a missing offer.**
  rollback.py:253-268: removed==0 with a hint shows "No old snapshots
  needed thinning" and clears the banner. app_update.py:278,398: the
  offer can become None with the pop-up open, then version_text(None)
  raises. Fix: treat hinted as failure; guard None. Prove: red tests.
  Findings: GX-031, GX-036.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** The window can say all is fine after a cleanup failed.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0517] **Services that are no longer running are dropped from the restart box without saying so.**
  banners.py:386 filters safe to running services and later text
  relies on the narrower meaning. Fix: name the narrowed list and say
  what was left out. Prove: test with a stopped service.
  Findings: GX-032.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** The restart message hides services it skipped.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, gui-extras).

- 📋 [ONEUP-0587] **The theme list shows white bands when a dark theme is used on a light desktop.**
  Settings > Appearance, the theme combo: with the Midnight theme and Qt's
  light colour scheme, the open list has a white band above and below its
  rows. Seen in v2.2.2 on a private X display with the Fusion style.
  Likely cause, not yet checked: the stylesheet colours the list
  (QListView#ThemeList in oneup/gui/theme.py) but not the popup frame
  around it, which keeps the desktop's palette. Check the high-contrast
  overlay too.
  Cause narrowed 2026-12-22: the bands come from the application
  palette. On the same private display, giving the app a dark QPalette
  removed them; setColorScheme(Dark) alone did not. So the popup frame
  needs the theme's own colour.
  **Layman:** On a light desktop with a dark OneUp theme, the drop-down list of themes has white strips at its top and bottom.
  Kind: fix.
  Source: seen while filming the v2.2.2 trailer clips, 2026-12-22.

### Batch 6 — engine-suite tests that touch the machine or cannot fail

- 📋 [ONEUP-0518] **Engine-suite scenarios that start the engine by hand skip most of run_engine's redirects, so they can touch the real machine.**
  Engine-suite scenarios that start the engine by hand skip most of
  run_engine's redirects, so they can touch the real machine. Where:
  tests/run-tests.sh:2324, tests/run-tests.sh:1599 (4402),
  tests/mock-env.sh:197, tests/run-tests.sh:6003 (1837),
  tests/run-tests.sh:5875, tests/run-tests.sh:5554 (5598-5600).

  Fix: Give run_engine and start_held_engine one shared env builder so
  every ONEUP_* path is redirected; route the broken-pipe run through
  it; use run_bash_engine at 6003; prepend the repo root to the
  PYTHONPATH at 5875; kill and wait for the leaked runner on the 5554
  failure path.

  Prove: Red: run each scenario with the real default paths made
  unwritable (or under strace -e openat) and show it opens the defaults;
  green after.

  Findings: TS-002, TS-003, TS-004, TS-005, TS-006, TS-007.
  Severity: HIGH.
  Review type: Test.
  **Layman:** A few tests start the updater without all the safety redirects, so they could read or lock things on the real computer.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0519] **Engine-suite checks that cannot fail: the download-order needle, a run.state check aimed at the Bash script, and others.**
  Engine-suite checks that cannot fail: the download-order needle, a
  run.state check aimed at the Bash script, and others. Where:
  tests/run-tests.sh:1037, tests/run-tests.sh:2180,
  tests/run-tests.sh:3137, tests/run-tests.sh:3590,
  tests/run-tests.sh:6891, tests/run-tests.sh:6776 (7056) and more (see
  the ledger).

  Fix: 1037: check_eq on the exact two lines. 2180: check
  oneup/engine/runstate.py or the write behaviour, not $ENGINE. 3137,
  3590, 6891, 6776/7056, 5882, 6505, 3827, 2001, 1834: pin what each
  name claims (full-path entries, a non-English LC_ALL, https? lines,
  recorder installed before the first import, no skip on Invalid).

  Prove: Red: mutate the engine (swap the two PKG lines; write run.state
  in place; grant /bin/bash) and show the old check stays green and the
  new one fails.

  Findings: TS-020, TS-021, TS-022, TS-023, TS-024, TS-025, TS-026, TS-027, TS-028, TS-029, TS-030.
  Severity: HIGH.
  Review type: Test.
  **Layman:** Some engine tests pass no matter what the engine does, so a real regression there would slip through.
  Kind: test.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0520] **Second-half engine checks pass when nothing ran or on any hint, and one setup line can give a false failure.**
  Second-half engine checks pass when nothing ran or on any hint, and
  one setup line can give a false failure. Where:
  tests/run-tests.sh:3355, tests/run-tests.sh:3472 (3345),
  tests/run-tests.sh:4184, tests/run-tests.sh:4669,
  tests/run-tests.sh:4693, tests/run-tests.sh:5299 and more (see the
  ledger).

  Fix: Add a positive anchor to 3355, 3472, 4184, 4669, 4693 (order of
  enable lines), 4730, 4946/4983/5167/5187 and assert reposd-path
  non-empty at 5299. Pin hint codes at 3388/3429/5034/5049/6129. At 4274
  filter out the -n -v line before taking the first, as 4310 does.

  Prove: Red: crash the engine at start-up and show these stay green; at
  4274 log a -n -v line first and show the false setup FAIL.

  Findings: TS-039, TS-040, TS-041, TS-042, TS-043, TS-044, TS-045, TS-046, TS-047, TS-048, TS-049.
  Severity: MEDIUM.
  Review type: Test.
  **Layman:** More engine tests pass when the engine does nothing or reports the wrong problem, and one can fail for no real reason.
  Kind: test.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0521] **First-half engine checks only test that something is absent, so an engine that crashes at start-up passes.**
  First-half engine checks only test that something is absent, so an
  engine that crashes at start-up passes. Where: tests/run-tests.sh:212,
  tests/run-tests.sh:1185, tests/run-tests.sh:835,
  tests/run-tests.sh:1018, tests/run-tests.sh:1251,
  tests/run-tests.sh:1477 and more (see the ledger).

  Fix: Add one positive anchor per scenario: @@DONE@@, a STEP_END, or
  the mock's call log. 1018: assert zstdcat.pid exists. 1251: record the
  clean argv. 835: add *clean* to the guard.

  Prove: Red: make the engine exit on its first line and show these
  scenarios stay green; green after the anchors.

  Findings: TS-031, TS-032, TS-033, TS-034, TS-035, TS-036, TS-037, TS-038.
  Severity: MEDIUM.
  Review type: Test.
  **Layman:** Several engine tests only check that bad things did not happen, so an engine that does nothing would still pass.
  Kind: test.
  Source: full-review-2026-12-07 (other, tests).

- 📋 [ONEUP-0522] **Engine-suite fixed sleeps and wall-clock bounds race under load, so a correct engine can fail the suite.**
  Engine-suite fixed sleeps and wall-clock bounds race under load, so a
  correct engine can fail the suite. Where: tests/run-tests.sh:3296,
  tests/run-tests.sh:5558 (5604), tests/run-tests.sh:5698,
  tests/run-tests.sh:6076, tests/run-tests.sh:7303 (7308, 7267),
  tests/run-tests.sh:7316 and more (see the ledger).

  Fix: Wait on the event, not a duration: poll SigCgt before signalling
  (6076); mock touches stop.request itself (3296); poll kill -0 (5558);
  hold jobs on a release file (7303/7308/7267); a holder the test kills
  (7316); a 7276 bound well under the mock's 30 s; SKIP 6018 as root.

  Prove: Red: run the scenario under heavy load or inject a stall before
  the raced point and see it fail; green after.

  Findings: TS-050, TS-051, TS-052, TS-053, TS-054, TS-055, TS-056, TS-057, TS-058.
  Severity: MEDIUM.
  Review type: Test.
  **Layman:** Some engine tests wait a fixed time, so on a busy computer they can fail even when nothing is wrong.
  Kind: test.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0523] **Some tests print ok or nothing when they cannot run, so a skipped check looks like a pass, and a 1.x-only scenario never runs.**
  Some tests print ok or nothing when they cannot run, so a skipped
  check looks like a pass, and a 1.x-only scenario never runs. Where:
  tests/run-tests.sh:3161, tests/run-tests.sh:6349,
  tests/self-update-test.py:266, tests/gui-smoke.py:3187,
  tests/gui-smoke.py:3705, tests/gui-smoke.py:846 and more (see the
  ledger).

  Fix: Print the harness's " SKIP - why" line and do not bump PASS for:
  no visudo (3161), root (6349, self-update 266), no locale (gui 3187),
  the 11-M4 branch (3705). Patch APP_VERSION to a 1.x value for the 846
  scenario or delete it. Delete the dead SKIP guards at 5422, 6580, 6748
  (oneup/engine always exists).

  Prove: Red: run as root or hide the tool from PATH and show "ok" or
  silence; green: a SKIP line.

  Findings: TS-100, TS-101, TS-102, TS-103, TS-104, TS-105, TS-106.
  Severity: MEDIUM.
  Review type: Test.
  **Layman:** Tests that cannot run on a machine should say so, not count as passed.
  Kind: test.
  Source: full-review-2026-12-07 (bug, tests).

### Batch 7 — window, service and checker tests that race or cannot fail

- 📋 [ONEUP-0524] **The service suite races under load: its Stop test sleeps 0.5 s before the mock sets its trap, and other checks use fixed waits.**
  The service suite races under load: its Stop test sleeps 0.5 s before
  the mock sets its trap, and other checks use fixed waits. Where:
  tests/service-test.py:771, tests/service-test.py:841,
  tests/service-test.py:502, tests/service-test.py:602,
  tests/service-test.py:878, tests/service-test.py:824 and more (see the
  ledger).

  Fix: 771: read the job output until "Retrieving:" appears, then Stop.
  841: wait_for NoSession before the late OpenSession. 502: drop the
  wall-clock bound. 602: wait_for the why=closed line, then count. 878:
  widen the margin. 824: record log length per scenario. 530: regex on
  enable_fds.

  Prove: Red: delay the mock's trap (line 102) by 1 s and see 771 fail;
  green after.

  Findings: TS-059, TS-060, TS-061, TS-062, TS-063, TS-064, TS-065.
  Severity: HIGH.
  Review type: Test.
  **Layman:** The service tests can fail on a busy computer because they wait a fixed time instead of waiting for the event.
  Kind: test.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0525] **Window-suite theme checks that cannot fail: identity compare on a rebuilt dict, a scheme that never changes, test-set inputs read back.**
  Window-suite theme checks that cannot fail: identity compare on a
  rebuilt dict, a scheme that never changes, test-set inputs read back.
  Where: tests/gui-smoke.py:6614, tests/gui-smoke.py:6577,
  tests/gui-smoke.py:6428, tests/gui-smoke.py:6992,
  tests/gui-smoke.py:7764, tests/gui-smoke.py:7823 and more (see the
  ledger).

  Fix: 6614: compare values. 6577-6580: monkeypatch theme.system_theme
  between the applies. 6428: apply at 1.0 and compare. 6992: drop the
  manual reset. 7764/7823: feed real markers; start the toggle opposite
  to the likely answer. 7588: require hasFocus. 6653/6519/7373: sample
  one live switch; assert the spy sees a cold call; match palette[...]
  reads only.

  Prove: Red: mutate the code (apply a broken theme fully; follow the
  system under a named theme; ignore text_scale; delete the
  last_theme_error clear) and show each old check stays green.

  Findings: TS-072, TS-073, TS-074, TS-075, TS-076, TS-077, TS-078, TS-079, TS-080, TS-081.
  Severity: HIGH.
  Review type: Test.
  **Layman:** Several theme tests pass whatever the theme code does.
  Kind: test.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0526] **Other window-suite checks that cannot fail: a shared notify log never cleared, a pump shorter than the replay timers, and weak name-only checks.**
  Other window-suite checks that cannot fail: a shared notify log never
  cleared, a pump shorter than the replay timers, and weak name-only
  checks. Where: tests/gui-smoke.py:1793, tests/gui-smoke.py:5063,
  tests/gui-smoke.py:2179, tests/gui-smoke.py:1554,
  tests/gui-smoke.py:5037 (5048), tests/gui-smoke.py:6244 and more (see
  the ledger).

  Fix: 1793: truncate _NOTIFY_LOG before scenario 3. 5063: pump past
  PLACEMENT_FALLBACK_MS. 2179: feed @@REBOOT@@|yes. 1554: assert the
  ok-verdict summary and add an errors case. 5037: assert over every
  captured script. 6244: compare log offsets. 9057: literal percentage.
  8112: activateWindow and require hasFocus. 9945: poll idle first.
  3800/4264/4284: assert header-layout placement. 3191: assert
  TEXT_LOCALE is inserted.

  Prove: Red: revert the named behaviour (e.g. restore an immediate KWin
  send) and show the old check stays green.

  Findings: TS-082, TS-083, TS-084, TS-085, TS-086, TS-087, TS-088, TS-089, TS-090, TS-091, TS-092.
  Severity: HIGH.
  Review type: Test.
  **Layman:** More window tests pass no matter what the window does.
  Kind: test.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0527] **The window suite's 1.x-settings child process reaches the real network, and the rollback checks rely on PATH lookup to avoid pkexec.**
  The window suite's 1.x-settings child process reaches the real
  network, and the rollback checks rely on PATH lookup to avoid pkexec.
  Where: tests/gui-smoke.py:3451, tests/gui-smoke.py:6363.

  Fix: Write app_update_check=false into the 1.x fixture (or stub
  _check_app_update in the child); replace QProcess in the rollback
  modules with the _NeverStarts fake already at 6300.

  Prove: Red: run the child under strace -e connect and see the DNS
  lookup and port 443 connect (S1 did); green: no connect.

  Findings: TS-008, TS-009.
  Severity: MEDIUM.
  Review type: Test.
  **Layman:** The window tests quietly contact the internet during every run, which the project rules forbid.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0528] **Several tests leave files in /tmp or leak settings and patches into later scenarios.**
  Several tests leave files in /tmp or leak settings and patches into
  later scenarios. Where: tests/gui-smoke.py:9163 (9307),
  tests/run-tests.sh:5699, tests/run-tests.sh:6219,
  tests/gui-smoke.py:645 (660), tests/gui-smoke.py:4599 (4661),
  tests/gui-smoke.py:4950 and more (see the ledger).

  Fix: Create temp dirs under the sandbox and remove them; set TMPDIR
  into the sandbox in the gui-smoke header; save and restore APPIMAGE,
  tray_enabled, jobs.CAPTURED_SECONDS, paths.engine_argv and
  polkit.check in try/finally; keep the _notify_when_away stub across
  _unpatch_all.

  Prove: Red: ls /tmp before and after a run shows new files; a probe
  reading each value after the offender shows the stale one. Green
  after.

  Findings: TS-010, TS-011, TS-012, TS-013, TS-014, TS-015, TS-016, TS-017, TS-018, TS-019.
  Severity: MEDIUM.
  Review type: Test.
  **Layman:** Some tests leave clutter in memory-backed temp space and change settings that later tests then inherit.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0529] **Window and self-update suite waits are fixed durations that race under load, and three child runs have no timeout.**
  Window and self-update suite waits are fixed durations that race under
  load, and three child runs have no timeout. Where:
  tests/gui-smoke.py:4184, tests/gui-smoke.py:5181,
  tests/gui-smoke.py:4762, tests/gui-smoke.py:3425 (3428, 3435),
  tests/gui-smoke.py:1669 (1688), tests/self-update-test.py:326.

  Fix: 4184: wait on _authstat_proc for every window in _BUILT. 5181:
  raise the patched fallback well above the pre-show pump. 4762: pump
  until hasPendingConnections with a deadline. 3425/3428/3435:
  timeout=60. 1669/1688: read /proc state (not Z). self-update 326: take
  started before Popen.

  Prove: Red: run under load or add a 100 ms stall at the raced point;
  green after.

  Findings: TS-066, TS-067, TS-068, TS-069, TS-070, TS-071.
  Severity: MEDIUM.
  Review type: Test.
  **Layman:** Some window tests can fail or hang on a busy computer because they wait a fixed time.
  Kind: test.
  Source: full-review-2026-12-07 (bug, tests).

- 📋 [ONEUP-0530] **Parser, import, translation, docs and self-update checks accept wrong results: partial line matches and AST rules that miss common spellings.**
  Parser, import, translation, docs and self-update checks accept wrong
  results: partial line matches and AST rules that miss common
  spellings. Where: tests/parsers-test.py:887,
  tests/parsers-test.py:876, tests/imports-test.py:152,
  tests/imports-test.py:139, tests/i18n-check.py:376,
  tests/docs-check.py:377 and more (see the ledger).

  Fix: parsers 887/876: compare the whole line, one payload per break
  char. imports 152: also flag from oneup import gui and from .. import
  gui; 139: flag module-level assignments from paths.X. i18n 376: check
  keyword args and attribute-form constructors. docs-check 377: count
  only check/check_re/check_eq lines. self-update 391: delete the .sig
  first and assert main()==0.

  Prove: Red: plant the missed form in a scratch copy (the repo's
  planted-case pattern) and show the check stays green; green after.

  Findings: TS-093, TS-094, TS-095, TS-096, TS-097, TS-098, TS-099.
  Severity: MEDIUM.
  Review type: Test.
  **Layman:** The smaller checker scripts have gaps that let some mistakes through.
  Kind: test.
  Source: full-review-2026-12-07 (other, tests).

### Batch 8 — release and gate tooling bugs

- 📋 [ONEUP-0531] **release.sh gives no recovery instructions when a release stops after the push, and misreports a watch failure.**
  Three places in release.sh where the user is left without the next
  step. (1) :66 trap exits 130 silently on Ctrl-C after the push at
  :187: the release is public and unsigned. Set a pushed flag after :187
  and have the handler print --sign-only and the OBS step. (2) :187 a
  failed push (including the pre-push hook refusing) leaves the local
  commit and tag, and a re-run dies at :146; name the undo from
  workflow.md:335-337 in the message. (3) :119-120 any gh run watch
  failure is reported as "Release workflow failed"; say "could not
  confirm" and point at --sign-only. Prove it: tests/run-tests.sh or a
  release dry run with gh and git doubles checks each message.
  Findings: TD-005, TD-006, TD-007.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** When a release stops half way, the script now says what to do next.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tooling-docs).

- 📋 [ONEUP-0532] **The release workflow lets a skipped window suite (exit 77) pass even after the toolkit was installed.**
  release.yml:111 (GUI) and :143 (service) pass on exit 77 after the
  pinned set, dbus and jeepney are installed, so a release can ship with
  the window never tested; this contradicts :101 and workflow.md section
  6 "never silently passed". The skip is a stated design (:99-100,
  :134-135), so this is a decision: once the install has run, make 77
  fail the job as the self-update leg does (:118-121), and fix the
  comments and workflow.md:217-218; or keep it and emit ::error::. Prove
  it: a workflow lint or a dry read that the three suite legs share one
  rule.
  Findings: TD-004.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** A release could go out without the window having been tested.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tooling-docs).

- 📋 [ONEUP-0533] **local-CI.sh names the wrong cause when its log folder cannot be made.**
  local-CI.sh:58-59: mkdir -p and mktemp -d are unchecked under set -uo
  pipefail (no -e). If the state directory is unwritable, LOGS is empty,
  every suite writes /tests.log and fails, and show_failure reads a
  missing file. The gate stays red, so no bad push passes, but the cause
  is hidden. Fix: check both and exit 2 with "cannot create log dir
  under $ci_state". Prove it: run local-CI.sh with XDG_STATE_HOME
  pointing at an unwritable absolute path and read the message.
  Findings: TD-008.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** The push check would say what is really wrong instead of blaming the tests.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tooling-docs).

- 📋 [ONEUP-0534] **The colour-rule scan in local-CI.sh can skip later files after one unclosed comment.**
  local-CI.sh:283-317: the INV-5 awk program keeps incom and inpal
  across files, so an unclosed /* or palette in one file skips the start
  of the next ones and the check still reports ok. Latent: a probe over
  oneup/gui/*.py found no carry-over today. Fix: add FNR == 1 { inpal =
  0; incom = 0 } as the first rule. Prove it: a red test with two
  fixture files where the first leaves a comment open and the second
  holds a hard-coded colour; it must fail now and pass after.
  Findings: TD-009.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** A safety check on colours could silently look at fewer files than it claims.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tooling-docs).

- 📋 [ONEUP-0535] **The pre-push hook runs no gate when git gives it no refs, against what workflow.md promises.**
  githooks/pre-push:52 reads stdin with mapfile; tips fills per ref line
  and the gate loop at :116 runs per tip. With empty or unreadable
  stdin, tips is empty, nothing runs and the hook exits 0.
  workflow.md:200-202 says an unreadable stdin runs the full suite. Git
  normally always feeds stdin, so this is likely unreachable, but a gate
  that fails open should say so. Fix: if reflines is empty, run the full
  gate on HEAD (a delete-only push has refs, so it stays allowed). Prove
  it: tests/run-tests.sh's hook probe with empty stdin must show the
  full mode chosen.
  Findings: TD-010.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** The push check would never quietly do nothing.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tooling-docs).

- 📋 [ONEUP-0536] **A relative XDG_CACHE_HOME puts release and pre-push scratch folders inside the repository.**
  release.sh:74 and githooks/pre-push:125 take XDG_CACHE_HOME as given.
  local-CI.sh:54-57 (and the app) accept only an absolute value. A
  relative value makes scratch folders relative to the repository,
  leaving untracked files that block the next clean-tree check. Fix:
  copy local-CI.sh's absolute-only case into both. Prove it: run the
  hook probe with XDG_CACHE_HOME=rel and see no folder appear under the
  repo.
  Findings: TD-011.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Scratch folders stay out of the project folder.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tooling-docs).

- 📋 [ONEUP-0537] **sign-release.py ignores ONEUP_SIGNING_KEY and silently picks one of several mode flags.**
  packaging/sign-release.py:38 sets DEFAULT_KEY to
  ~/.config/oneup-release/signing.key and never reads ONEUP_SIGNING_KEY,
  which release.sh:70 honours and its error message recommends, so
  --generate can write a key where release.sh does not look. At :107 the
  modes (--generate, --check-key, --verify, sign) are an if-chain:
  --check-key --verify only checks the key. Fix: one default rule for
  the path (env var first), and an argparse mutually exclusive group for
  the three modes. Prove it: with the variable set, --generate writes
  there; two mode flags exit non-zero. Check the ONEUP-0112 spec lines
  314 and 326 still read true.
  Findings: TD-012.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** The release signing tool would put the key where the release script looks.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tooling-docs).

- 📋 [ONEUP-0538] **bump.py and hash-requirements.py: a misleading error, no file encoding, and a non-atomic write.**
  bump.py:74-76: the [Unreleased] regex needs a later "## [" heading, so
  a CHANGELOG with only that section fails with "no non-empty section",
  the wrong reason; end the pattern at "\n## \[|\Z". bump.py:33,43 and
  hash-requirements.py:35,47 read and write with no encoding, so a
  non-UTF-8 named locale could mis-decode the UTF-8 CHANGELOG; pass
  encoding="utf-8" (and consider PLW1514 in ruff select).
  hash-requirements.py:47 rewrites requirements.txt in place; reuse
  bump.py's temp file plus os.replace. Prove it: tests/bump-test.py
  scenario with a CHANGELOG holding only [Unreleased], red now.
  Findings: TD-013, TD-014, TD-015.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Small release-tool robustness fixes.
  Kind: fix.
  Source: full-review-2026-12-07 (bug, tooling-docs).

### Batch 9 — records and documents

- 📋 [ONEUP-0539] **Fix the roadmap and spec records: the ONEUP-0110 sha, four spec Status lines, ONEUP-0112 status, and two release-note lines.**
  User rulings (2026-12-07): fix ONEUP-0110's "ae3bc04" to 8d5e1d2 with
  a store write (ROADMAP.md is generated); fix the ONEUP-0025 and
  ONEUP-0028 spec Status lines; add a "Release note: no CHANGELOG entry"
  line to ONEUP-0468 and ONEUP-0470 only, no back-fill. Also in the same
  class, not in the rulings: ONEUP-0018 and ONEUP-0022 specs still say
  "design" while shipped; ONEUP-0112 is 🚧 in the store though CHANGELOG
  2.1.0 shipped it and its spec says Implemented (read the body tail
  before flipping to ✅). Prove it: roadmap_query shows the new text;
  tests/docs-check.py green; review-ledger's Q3/Q5 re-run shows nothing.
  Findings: TD-021, TD-022, TD-023, TD-024.
  Severity: MEDIUM.
  Review type: Document.
  **Layman:** The project records get their wrong statuses and commit ids corrected.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0540] **The README says four things the app does not do, and keeps history in an entry document.**
  README.md:38 names zypper clean --all; the engine runs zypper clean on
  purpose (steps.py:594). :70 "Roll back ... in one click": it takes a
  picker, a confirm and a password. :90-91 "and a run history": only the
  last run is kept (window.py:1301-1306). :208-210 "From the next
  release on, the AppImage updates itself" and "Version 2.0.0 has no
  updater" are stale since 2.1.0; :191 "Its last OneUp update is 2.0.0"
  needs checking against the repo. :115-116 and :123-124 keep history
  ("used to look frozen", "from a later 2.0 change"); CLAUDE.md:22 says
  the Bash fallback is kept "through 2.0" while 2.2.2 still ships it.
  Fix each in present tense. Prove it: tests/docs-check.py green (it
  reads README and CLAUDE.md), then re-run review-ledger on the README
  claims.
  Findings: TD-027, TD-028, TD-029, TD-030, TD-031.
  Severity: MEDIUM.
  Review type: Document.
  **Layman:** The README would describe what the app really does today.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0541] **Two records are wrong or fragile: a spec names the wrong file, and four readers parse APP_VERSION.**
  ONEUP-0239 spec line 755 says cache_bytes lives in run.py; it is in
  diagnostics.py:121. self_update.py:267 anchored regex vs bump.py:66,90
  and local-CI.sh:352 unanchored; an annotation on the line silently
  hides the restart banner. Fix: edit the spec; one reader or a test
  of all readers.
  Findings: GX-039, GX-040.
  Severity: MEDIUM.
  Review type: Document.
  **Layman:** A document points at the wrong file and a version check is brittle.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, gui-extras).

- 📋 [ONEUP-0542] **README terms are used before they are explained, and from-source prerequisites come after the steps.**
  From review-readme (S5), not covered by ONEUP-0374: README.md:47
  "system service" first explained at :96-98; :59 "Passwordless" has no
  place in the window until :79-83; :57-58 "that" does not say what;
  :123 gives no path for update_system.sh; :226 git clone and :239
  Python 3.13 floor appear in the opposite order to need. Fix: define or
  link at first use; put prerequisites before the clone step. Prove it:
  a fresh review-readme pass raises none of these.
  Findings: TD-034.
  Severity: LOW.
  Review type: Document.
  **Layman:** A newcomer would meet each word after it is explained.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0543] **workflow.md and dependencies.md "What checks this" rows contradict the scripts they describe.**
  workflow.md:310-311 and :342 say only --no-obs may follow the version
  and a release is not unattended; release.sh:42 takes --yes.
  workflow.md:477 says nothing builds the RPM;
  packaging/rpm/inspect-rpm.sh builds it on demand. workflow.md:468
  names three gates that use the skip helper; local-CI.sh:127,142 also
  skips the service and self-update suites. dependencies.md:154 says
  nothing runs zizmor; local-CI.sh:259 does. Fix the four passages.
  Prove it: tests/docs-check.py green; the lanes' read of each script
  matches.
  Findings: TD-035, TD-036, TD-037, TD-038.
  Severity: LOW.
  Review type: Document.
  **Layman:** The rule documents would match what the scripts do.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0544] **Six contract documents describe code that has since changed.**
  Each was confirmed by the S2 verification pass. ONEUP-0259 :262 says
  iterparse (the pattern pass runs first) and its Package class (:274)
  lacks change. ONEUP-0249 section 4.6 says the service adds no
  deadline; ONEUP-0424 shipped a 60 s bound. marker-protocol.md:77 says
  the size fetch copies every non-marker line; run.py:390 drops HINT and
  plain lines while the size is unasked. ui-and-accessibility.md:434,444
  say the knob is left-anchored; toggle_switch.py:147 mirrors under RTL.
  ONEUP-0076 section 4.2 table has no ThemeCombo or ThemeList rows.
  ONEUP-0239:755 names run.py for cache_bytes (it is
  diagnostics.py:121). Fix the documents, not the code. Prove it:
  docs-check green; each passage re-read against its code line.
  Findings: TD-040, TD-041, TD-042, TD-043, TD-044, TD-045.
  Severity: LOW.
  Review type: Document.
  **Layman:** Design documents would match the code again.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0545] **Four documents have table, heading or quote slips.**
  testing.md:433 and marker-protocol.md:78,80 hold an unescaped pipe in
  a code span, which splits the table row (5 pipes against a 2-cell
  header). Escape as \|; docs-check and run-tests read both files, so
  run them after. security.md:834 "## 11. Cold-eyes loop log" sits after
  sections 12 and 13; no document cites section 11, so renumber or move
  it. oneup-2.0.md:589 quotes G7 with words found nowhere; G7 (:551)
  reads "Every item on the section 1 list is complete"; gui-smoke.py
  reads this file, so run it. Prove it: docs-check green; a table render
  shows the right column count.
  Findings: TD-046, TD-047, TD-048.
  Severity: LOW.
  Review type: Document.
  **Layman:** Tables and a quotation in the docs would show correctly.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0546] **The system-service spec says it sets no deadline; the code deliberately sets 60 seconds.**
  docs/specs/ONEUP-0249-system-service.md §4.6 (lines 372-375) says "The
  service adds no other deadline"; jobs.py:152 uses CAPTURED_SECONDS =
  60, shipped on purpose by ONEUP-0424. Fix: amend the spec. Proof:
  check-doc-facts on the spec, and the sentence matches jobs.py.
  Findings: EC-024.
  Severity: LOW.
  Review type: Document.
  **Layman:** A design document says the opposite of what the code deliberately does.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, engine-core).

- 📋 [ONEUP-0547] **ONEUP-0259 section 4.5 describes an older size parser, and ONEUP-0025 repeats the "|" column split.**
  docs/specs/ONEUP-0259 section 4.5 says the parse is
  xml.etree.ElementTree.iterparse; pkgsizes.py:113 reads a byte pattern
  first (ONEUP-0386) and iterparse only as the fallback (:114-115).
  Update the spec text. Also amend ONEUP-0025 "Identifying the culprit(s)"
  step 1 once engine-steps-b6 changes the split. Use write-doc; no
  automatic review (rule 14). Check: check-doc-facts on both specs.
  Findings: ES-016.
  Severity: LOW.
  Review type: Document.
  **Layman:** Two design documents describe how the code used to work, not how it works now.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, engine-steps).

- 📋 [ONEUP-0548] **marker-protocol.md says the window logs every non-marker line, but an unasked size fetch drops them.**
  run.py:390-391 (getattr win _size_unasked: continue) drops HINT and
  plain lines by design (ONEUP-0300). marker-protocol.md s2 says the
  reader copies every non-marker line to the log. The code is right; the
  reference is wrong (S2 verification).
  Fix: add the unasked exception to s2 of the reference.
  Prove: check-doc-facts clean.
  Findings: GC-026.
  Severity: LOW.
  Review type: Document.
  **Layman:** A reference document describes the log wrongly.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, gui-core).

### Batch 10 — performance, measured first

- 📋 [ONEUP-0549] **Several steps of an update wait one after another that could overlap: repository refresh, Flatpak remote listing, orphan queries and the size decode.**
  Measure first, then fix. oneup/engine/steps.py:674 --check refreshes
  manual-refresh repos one service job at a time; repos.py:354 every run
  refreshes each repository in series (13 round trips); steps.py:147 two
  flatpak remotes listings run serially; :577 orphans runs two zypper
  packages queries (the second only feeds a count); :313 the Flatpak query
  starts only at its step. pkgsizes.py:135 decodes all 53,080 packages when
  about 400 are wanted: test name bytes before decoding. Record the
  count of round trips and the share of wall time per item before
  changing anything. Do not run privileged calls concurrently without
  checking sudo credential and service job limits.
  Findings: ES-017, ES-018.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** The update spends time on steps that run one at a time and could be sped up; measure first.
  Kind: perf.
  Source: full-review-2026-12-07 (other, engine-steps).

- 📋 [ONEUP-0550] **Each progress line makes the window redraw twice and rescan the package list.**
  run.py:1107-1112: _tick_activity already calls step_progress.download
  and _show_status, then the branch calls both again. step_progress.py:142
  show_figures -> Spotlight (layout_spotlight.py:181-190, _latest 225-230)
  rescans packages linearly; layout_rows.py:111-119 builds four lists per
  flush; run.py:640-644 appends lines singly. Base 1.06 ms a PKG line at
  3000 packages (2026-11-15).
  Fix: measure first with the ONEUP-0412 offscreen timing at 2000-3000
  packages per layout plus cProfile; then drop the duplicate call, cache
  the latest package, count without building lists, batch log appends.
  Prove: timing before and after.
  Findings: GC-028.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** Updates with thousands of packages make the window do needless work on every line.
  Kind: perf.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0551] **Several window calls block the screen thread: info parsing, sudo -l, systemctl.**
  details_dialog.py:257 parse_info on the GUI thread, :209 list built
  to count; package_views.py:1164 per-block pen changes; auth.py:337
  sudo -n -l (10 s) at startup, flag not stored when absent;
  auth.py:71 QProcess never freed; autostart.py:228 and :186 blocking
  systemctl, two probes at start. Fix: move off-thread or batch.
  Prove: timing probes on a large package list.
  Findings: GX-024, GX-025, GX-027, GX-028, GX-029.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** The window can feel stuck while it reads package details or starts.
  Kind: perf.
  Source: full-review-2026-12-07 (other, gui-extras).

- 📋 [ONEUP-0552] **The release gate runs twice per release and many gates run one after another; measure, then decide.**
  Perf, all UNMEASURED except where noted. (1) release.sh:153 runs
  local-CI, then the pre-push hook runs it again on the same tree at
  :187 (about 6m23s per run at load 11, ONEUP-0265). A tree-hash stamp
  could let the hook skip only local-CI.sh, never the secret scan;
  whether that is skipping a hook under the global hard line is the
  user's call. (2) local-CI.sh:186-345: static gates run serially after
  the long suites; overlap them with the GUI pair, engine suite stays
  alone (ONEUP-0263). (3) release.yml:75-150 runs everything serially in
  one job while release.sh waits. (4) build-appimage.sh:30 installs the
  pinned set a second time. Measure first: time -v per step, serial
  against overlapped, on a quiet machine, checking load. Dropped:
  shellcheck of update_system.sh (1.15 s).
  Findings: TD-016, TD-017, TD-018, TD-019, TD-020.
  Severity: MEDIUM.
  Review type: Codebase.
  **Layman:** Releases and pushes wait longer than they need; first measure where.
  Kind: perf.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0553] **Start-up and idle work in the window is heavier than needed in five places.**
  theme.py:184-194 recomputes contrast for 101 rest samples at up to 100
  steps x 2 targets at start-up. window.py:921-948 replays a whole attached
  log before show. window.py:1029 installs an event filter never removed.
  app.py:196-198 re-applies the stylesheet for a named theme that ignores
  the signal. run.py:1134-1141 REFRESH calls _tick_activity with
  reweigh=True against the ONEUP-0155 docstring.
  Fix: precompute rest luminance; batch the replay; remove the filter
  after restore; early return for named themes; reweigh=False.
  Prove: measure each before changing (offscreen timing); keep suites green.
  Findings: GC-029, GC-030, GC-031, GC-032, GC-033.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Small avoidable delays at start-up and during a run.
  Kind: perf.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0554] **The window runs zypper lr on its own thread, once per skipped repository.**
  banners.py:273 read_repos() (15 s timeout) is called from run.py:1519
  per skipped alias and 1548. Fix: read once and reuse. Prove: count
  calls in a test with three skipped aliases.
  Findings: GX-016.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** The window can freeze briefly after an update with skipped repos.
  Kind: perf.
  Source: full-review-2026-12-07 (other, gui-extras).

- 📋 [ONEUP-0555] **The diagnostics scrub runs over the whole log before trimming it.**
  diagnostics.py:88-90: _scrub on the whole log, then trim to the
  cap. Fix: trim first. Prove: test with a log far over the cap.
  Findings: GX-005.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Building the report is slower than needed.
  Kind: perf.
  Source: full-review-2026-12-07 (other, gui-extras).

- 📋 [ONEUP-0556] **About 45 s of the engine suite and 8 s per gate of the window suite are fixed sleeps the tests do not need.**
  About 45 s of the engine suite and 8 s per gate of the window suite
  are fixed sleeps the tests do not need. Where:
  tests/run-tests.sh:4215, tests/run-tests.sh:3280,
  tests/run-tests.sh:6147, tests/run-tests.sh:7267,
  tests/run-tests.sh:4664, tests/gui-smoke.py:1707 and more (see the
  ledger).

  Fix: 4215: sleep 0.5 on the real dup call only. 3280: exec sleep 10 in
  the mock. 6147: mock sudo logs and exits on the stop wrapper. 7267:
  end the hold on a release file. 4664: sleep 1. gui 1707: limit about
  0.2 s. service 1033: idle 0.5 s.

  Prove: Time the scenarios before and after with the S1 timing method;
  the listed seconds drop.

  Findings: TS-107, TS-108, TS-109, TS-110, TS-111, TS-112, TS-113.
  Severity: LOW.
  Review type: Test.
  **Layman:** The test run is slower than it needs to be because of fixed waits.
  Kind: perf.
  Source: full-review-2026-12-07 (other, tests).

### Batch 11 — engine readability

- 📋 [ONEUP-0557] **Comments and names in the engine entry and run-state files mislead a reader, one of them about a lost fsync.**
  runstate.py:230 says write_whole moves with the window's twin, but the
  window fsyncs (ONEUP-0423) and this does not (EC-035; state why none
  is needed, as run.state means nothing after a power cut). Also:
  __main__.py:643 tells a reader to edit the frozen Bash (:036), :220
  counts three hold exits where five exist (038), :467 hides three
  markers (040), runstate.py:180 and :327 and :502 are inexact (041,
  042, 046), :671 and :31 are poorly named (043, 044). Proof:
  check-doc-facts and a read-through; no behaviour changes.
  Findings: EC-035, EC-036, EC-038, EC-040, EC-041, EC-042, EC-043, EC-044, EC-046.
  Severity: MEDIUM.
  Review type: Debt.
  **Layman:** Notes in the code say things that are no longer true.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, engine-core).

- 📋 [ONEUP-0558] **Two lists in the engine are kept by hand in several places.**
  __main__.py:23 ALL_STEPS, the help line, needs_sudo/needs_zypper and
  _DISPATCH repeat the step names; derive ALL_STEPS from steps.LABEL and
  keep the name (versioning-overrides.md:54 pins it).
  actions.download_guard_src and steps._STOP_WRAPPER repeat a
  stop-and-reap loop; do not merge them (a guard-text change forces
  every user to re-grant, security.md §5.7), cross-reference both
  instead. Proof: engine suite and imports-test stay green.
  Findings: EC-037, EC-048.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Some lists are written twice and could drift apart.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, engine-core).

- 📋 [ONEUP-0559] **Docstrings in privilege.py and actions.py describe code that has moved or hide how it behaves.**
  privilege.py:9-11 points callers at sudo() and never root(); :126-130
  explains a reaper target that no longer applies; :176-179 uses terms
  defined in __main__; :305-325 and :502 under-describe the abort and
  session behaviour; :755 omits why SIGHUP is 143. actions.py:412
  describes composing an argv the call no longer builds; :263 says "the
  helper". Fix each docstring. Proof: a read-through; check-doc-facts
  clean.
  Findings: EC-049, EC-050, EC-051, EC-052, EC-055, EC-056, EC-057, EC-058.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Explanations in the privilege code are out of date.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, engine-core).

- 📋 [ONEUP-0560] **The service leans on a private name from steps.py and omits the reasons behind three of its choices.**
  server.py:509 calls steps._package_column as the INV-7 check, so a
  change to its contract in steps.py would not warn anyone (EC-061):
  make it public with a comment. jobs.py:146 lists three callers but
  covers two (062); server.py:466-469 needs status read before output
  and says so only as "First:" (063); server.py:552 does not say why
  only system-download can be stopped (064). Proof: service suite green;
  read-through.
  Findings: EC-061, EC-062, EC-063, EC-064.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Four notes in the helper service would stop a future editor going wrong.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, engine-core).

- 📋 [ONEUP-0561] **Wrong or drifted comments and names in steps, parsers, repos and pkgsizes.**
  Comment and naming fixes, no behaviour change except (a).
  (a) steps.py:1195 vs :940: the two network-failure wording lists have
  drifted; name each wording once. (b) steps.py:898-903 comment says the
  wrapper is the installed guard's text; it is not (:818-823); do NOT touch
  download_guard_src. (c) parsers.py:8 docstring overclaims exact Bash
  copies. (d) repos.py:200-203 describes an argv built in privilege.py.
  (e) repos.py:50 list all four KEY_FAILURE_RE users. (f) pkgsizes.py:44
  rename deadline to a seconds name. (g) pkgsizes.py:185 comment the two
  silent "return {}" cases.
  Check: engine suite and ruff green; the structural counts in
  tests/run-tests.sh (anchors) unchanged.
  Findings: ES-020, ES-021, ES-022, ES-023, ES-024, ES-025, ES-026.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Comments and names that point a future reader at the wrong place are corrected.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, engine-steps).

- 📋 [ONEUP-0562] **steps.py is 1335 lines and holds both the simple step runners and the whole system-update machinery.**
  oneup/engine/steps.py is over coding.md 4.1's 600-line soft ceiling and
  has two reasons to change: the flatpak/firmware/orphans/cache runners,
  and the system transaction (dry run, two passes, stop wrapper, CDN
  recovery, failure classification, about a dozen SYS_*/DL_* globals).
  Split the system part into its own module AFTER engine-steps-b1, b2, b4
  and b7 land, since they all edit it. First read tests/run-tests.sh's
  PYENGINE/py_stripped per-file counts and the specs that name steps.py,
  which the review did not. Prove: engine suite and local-CI green, and
  the marker contract unchanged.
  Findings: ES-030.
  Severity: LOW.
  Review type: Debt.
  **Layman:** One very large file is split by job so it is easier to change safely.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, engine-steps).

### Batch 12 — window readability

- 📋 [ONEUP-0563] **Window and layout code disagree with their spec or docstrings in three places.**
  layout_rail.py:38 has no "This run" heading that ONEUP-0239 s4.3
  names (decide which side is wrong). window.py:978 builds a quit
  QMessageBox without _center_child, which ui-and-accessibility s6.2
  requires (the ONEUP-0247 filter centres it anyway). layout_spotlight.py
  :231 docstring promises a sentence per phase but remove and finish show
  the bare name.
  Fix: decide each side, then align code or text.
  Prove: check-doc-facts on the touched docs; a gui-smoke assertion for
  whichever behaviour is kept.
  Findings: GC-018, GC-019, GC-020.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** Places where the app and its written design say different things.
  Kind: review-fix.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0564] **A theme-failure message is untranslated, and one except clause is wider than it needs to be.**
  theme.py:1522-1523 builds the failure note as a bare English f-string
  with the raw exception (shown in ThemeNote, window.py:1235); ONEUP-0027
  s9 deferred it to ONEUP-0032, which did not take it. theme.py:1559
  catches Exception where only AttributeError is expected.
  Fix: QCoreApplication.translate with a {theme} placeholder and the
  translated label; narrow the except.
  Prove: i18n-check passes with the new string; a stubbed colorScheme
  raising RuntimeError now propagates.
  Findings: GC-024, GC-025.
  Severity: LOW.
  Review type: Codebase.
  **Layman:** An error message appears only in English, and one error guard is too broad.
  Kind: review-fix.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0565] **run.py repeats the same decisions in several places.**
  The hold adoption sequence (run.py:177-184, 305-315), the per-download
  reset (run.py:790, 939; window.py:225-233), and the "is a size preview
  running" test (run.py:176, 244, 293, 336, 564) are copied; the
  go-ahead write failure travels by the side flag _go_write_failed
  (run.py:189); _installed_count means updates waiting in _finish_check.
  Fix: one helper each; return a result instead of a flag; rename or
  comment the field.
  Prove: suites green; no behaviour change.
  Findings: GC-034, GC-035, GC-036, GC-037, GC-038.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Repeated code that could drift apart.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0566] **The marker chain and the finish banner in run.py are hard to change safely.**
  run.py:899-1225 is one if/elif chain of about 20 tags with ordering
  traps and three early returns. _finish_run (run.py:1418-1557) picks the
  banner's text and its buttons by two chains with different priorities;
  the stopped branch repeats the main path.
  Fix: split by marker family (keeping early-return semantics) and produce
  text and buttons from one chain.
  Prove: suites green; no behaviour change.
  Findings: GC-039, GC-040.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Two long pieces of code that are easy to break.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0567] **Ten stale or misleading comments in run, window, app and paths.**
  run.py:512, 632-633, 1361-1365, 1559-1564; app.py:130 (name the
  INSTALLED fields); window.py:11 (ONEUP-0064 is finished), :548, :4;
  paths.py:256 (drop the count), :39-41 (delete history).
  Fix: reword each; no code change.
  Prove: check-doc-facts and ruff clean.
  Findings: GC-041, GC-042, GC-043, GC-044, GC-045, GC-046, GC-047, GC-048, GC-049, GC-050.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Comments that point readers the wrong way.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0568] **Window, layout and marker code has copies and names that mislead.**
  markers.py:148-167 twin sentences; window.py:611,635 reads attributes
  only _build_settings_controls sets; window.py:198-283 two state lists;
  window.py:1391 default layout stated twice; layout_spotlight.py:193 and
  step_progress.py:119,180 read underscore fields of the window;
  three focus_chain copies (layout_rail.py:113, layout_rows.py:123,
  layout_spotlight.py:254); footer/tail_chain parameter names
  (layout_host.py:112,147); half_of (step_progress.py:105) and the
  step_progress name clash; listen() patterns; unexplained padding
  layout_rows.py:37,138,142; centre/center spelling in placement.py;
  dead TaskRow.progress_done (task_row.py:206).
  Fix: one change per item; keep pinned names.
  Prove: suites green; ruff clean.
  Findings: GC-051, GC-052, GC-053, GC-054, GC-055, GC-056, GC-057, GC-058, GC-059, GC-060, GC-061, GC-062, GC-063, GC-064.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Naming and duplication clean-up with no change in behaviour.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0569] **theme.py and contrast.py carry copies and comments that no longer match.**
  theme.py:937-940 shared keys typed eight times with the edit-all warning
  70 lines away; theme.py:250-253 and contrast.py:54-56,264-266 three
  banner washes in two shapes; theme.py:1072-1076 and contrast.py:385-388
  say the caption is read on the fill (not since ONEUP-0163);
  contrast.py:353-354, theme.py:1094-1095, :3, :367-381, :572-594 other
  stale or misplaced comments.
  Fix: move the warning, unify the wash shape, reword the comments.
  Prove: theme and contrast checks green.
  Findings: GC-069, GC-070, GC-071, GC-072, GC-073, GC-074, GC-075, GC-076.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Theme code that is easy to edit wrongly.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, gui-core).

- 📋 [ONEUP-0570] **Rollback and repo edits build pkexec sh -c strings by interpolation.**
  rollback.py:123-125 and repos.py:272. Guards hold today (isdecimal
  checks); this is hardening. Fix: argv form or a comment pinning the
  guard, plus a test that a non-numeric target is refused.
  Findings: GX-015.
  Severity: LOW.
  Review type: Debt.
  **Layman:** The commands are safe now but one edit away from not being.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, gui-extras).

- 📋 [ONEUP-0571] **Package details has a second drifted rpm reader and misleading locale names.**
  details_dialog.py:74 copies package_details._rpm (:207), they differ
  on non-zero exit; locale comments at details_dialog.py:6,
  package_details.py:8 and name c_locale_env say C but it is C.UTF-8.
  Fix: one reader, correct names. Prove: the two existing lenient-
  decoding tests still pass against one function.
  Findings: GX-041.
  Severity: MEDIUM.
  Review type: Debt.
  **Layman:** Two copies of one routine have already drifted.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, gui-extras).

- 📋 [ONEUP-0572] **package_views.py writes label sizing twice and has four stale comments.**
  package_views.py:611 vs 528-532, 684-690 sizing; comments at 785, 60,
  1216; _name at 771 draws size column; packages.py:91 size 0
  meaning uncommented. Fix: share the sizing, fix comments. Prove:
  existing smoke tests plus a sizing test.
  Findings: GX-042.
  Severity: MEDIUM.
  Review type: Debt.
  **Layman:** Code comments no longer match what the code does.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, gui-extras).

- 📋 [ONEUP-0573] **Window module notes, names and dead fields need tidying.**
  rollback._thin_snapshots used outside the file; banners.py:208,3
  docstrings omit branches; banners.py:150 self._banners never read,
  :343 _reboot_proc maybe keep-alive; app_update.py:95 name over;
  auth.py:6 note denies the direct sudo, :247 dangling rule numbers,
  :413 HINT decode three times; diagnostics.py:111-113 stray blank
  lines. Fix: rename, comment, one decode helper.
  Findings: GX-043, GX-044.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Small confusing spots in the window code.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, gui-extras).

### Batch 13 — test-suite readability and gaps

- 📋 [ONEUP-0574] **Behaviour with no test: auth-remove-failed, bump xml_escape, service import_keys success, snapshot warning at 25 and others.**
  Behaviour with no test: auth-remove-failed, bump xml_escape, service
  import_keys success, snapshot warning at 25 and others. Where: tests/
  (various).

  Fix: Add one red-first test each for: Python engine atomic run.state
  write, Copy-command clipboard content, Follow-system re-theme on a
  real scheme change, Flatpak newest-5 cap, bump xml_escape,
  sign-release --verify failure path, service import_keys positive path
  and retry give-up, snapshot warning at exactly 25, auth-remove-failed.

  Prove: Each new test fails against a mutation of the behaviour it
  names.

  Findings: TS-114.
  Severity: LOW.
  Review type: Test.
  **Layman:** A few behaviours that matter are not tested at all.
  Kind: test.
  Source: full-review-2026-12-07 (other, tests).

- 📋 [ONEUP-0575] **The engine suite hand-copies the fake sudo, install, logging wrappers and zypper mocks, so a fix lands in one copy only.**
  The engine suite hand-copies the fake sudo, install, logging wrappers
  and zypper mocks, so a fix lands in one copy only. Where:
  tests/mock-env.sh:60-68, tests/run-tests.sh:2943,
  tests/run-tests.sh:3116, tests/run-tests.sh:5503,
  tests/run-tests.sh:4253, tests/run-tests.sh:4620 and more (see the
  ledger).

  Fix: Move the sudo option-skipping loop, the logging sudo wrapper, the
  install mock, the logging and nothing-to-do zypper, the in-tty script
  and the is-python-engine test into mock-env.sh helpers; keep the
  deliberately different copy at 3379 by name.

  Prove: Suite passes with the same check count before and after; grep
  shows one definition per helper.

  Findings: TS-115, TS-116, TS-117, TS-118, TS-119, TS-120, TS-121, TS-122, TS-123, TS-124.
  Severity: LOW.
  Review type: Debt.
  **Layman:** The test helpers are copied many times, so fixing one copy leaves the rest unfixed.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, tests).

- 📋 [ONEUP-0576] **Window-suite and checker scripts repeat the same blocks: pass/fail counter, scale loops, theme-loop opening, stubs and sweeps.**
  Window-suite and checker scripts repeat the same blocks: pass/fail
  counter, scale loops, theme-loop opening, stubs and sweeps. Where:
  tests/gui-smoke.py:1797, tests/gui-smoke.py:7613,
  tests/gui-smoke.py:8473, tests/gui-smoke.py:8336,
  tests/gui-smoke.py:223, tests/parsers-test.py:527 and more (see the
  ledger).

  Fix: One check/summary helper shared by the Python scripts (argument
  orders now differ: (name, cond), (cond, msg), (name, got, want));
  factor the text-scale save/restore, theme-loop opening, cache stub,
  end-of-run marker feed, arch lookup and docstring-skip set; align the
  INV-1 and ONEUP-0304 sweeps.

  Prove: All suites pass with identical check counts before and after.

  Findings: TS-125, TS-126, TS-127, TS-128, TS-129, TS-130, TS-131.
  Severity: LOW.
  Review type: Debt.
  **Layman:** The same helper code is copied across the test scripts and can drift apart.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, tests).

- 📋 [ONEUP-0577] **Engine-suite comments and headers are wrong or stale: they name the Bash script as the engine under test and keep count histories.**
  Engine-suite comments and headers are wrong or stale: they name the
  Bash script as the engine under test and keep count histories. Where:
  tests/run-tests.sh:6, tests/mock-env.sh:16,
  tests/run-tests.sh:1488-1491, tests/run-tests.sh:5419,
  tests/run-tests.sh:5435, tests/run-tests.sh:5392 and more (see the
  ledger).

  Fix: Rewrite the header (4-8) and the 5419 comment: the default engine
  is python3 -m oneup.engine. Move the 1488-1491 comment to the 0405
  test. Fix the 26/29, +3/+4, three-vs-two mock counts and the 1+/2+
  floor. Replace the count history at 5427-5451 with the current rule.
  Disambiguate INV-11 (1883). Note SNAP_WARN_COUNT (4953). Add
  survivors_of to both header lists. Drop counts in mock-env 155.

  Prove: check-doc-facts and shellcheck still green; each corrected
  statement re-read against its code line.

  Findings: TS-132, TS-133, TS-134, TS-135, TS-136, TS-137, TS-138, TS-139, TS-140, TS-141, TS-142, TS-143, TS-144, TS-145, TS-146.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Comments in the engine tests describe the old engine and would mislead someone fixing a test.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tests).

- 📋 [ONEUP-0578] **Window-suite comments and labels are stale or wrong: a wrong _platform_name owner, a false "all restored" claim, stale counts and duplicate labels.**
  Window-suite comments and labels are stale or misleading: a wrong
  _platform_name owner, a false "all restored" claim, stale counts and
  duplicate labels. Where: tests/gui-smoke.py:3838,
  tests/gui-smoke.py:1317, tests/gui-smoke.py:792,
  tests/gui-smoke.py:2073, tests/gui-smoke.py:7019,
  tests/gui-smoke.py:7943 (8428) and more (see the ledger).

  Fix: Fix the comments at 1317 (names updater._platform_name; the code
  stubs placement._platform_name), 3838 (list the unrestored stubs),
  792/807 (drop the count), 7019/7943/8428, 7431 (step 17), 7235, 7211,
  9354, 661; fix the labels at 2073 (4b twice, 1b before 1a).

  Prove: Each corrected statement re-read against the code; ruff and the
  suite unchanged.

  Findings: TS-147, TS-148, TS-149, TS-150, TS-151, TS-152, TS-153, TS-154, TS-155, TS-156, TS-157.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Comments in the window tests are out of date and could mislead a maintainer.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tests).

- 📋 [ONEUP-0579] **Comments and names in the service, parser and checker scripts are stale: titles that cover more than they say and past-tense notes.**
  Comments and names in the service, parser and checker scripts are
  stale: titles that cover more than they say and past-tense notes.
  Where: tests/service-test.py:885, tests/service-test.py:1071,
  tests/service-test.py:1075, tests/service-test.py:1152,
  tests/service-test.py:926, tests/parsers-test.py:15 and more (see the
  ledger).

  Fix: Retitle test_end_after_bookkeeping (885) and test_bounds (1071;
  rename _base), add the sys.path setup to test_bounds, comment the
  tuple order (1152), give 16 a reason (926), update imports-test
  146/154/177-192, docs-check 197/340, bump-test 9, mark hand-built rows
  in parsers-test, prefix the INV labels in i18n-check and imports-test.

  Prove: Each corrected statement re-read against the code; suites pass
  unchanged.

  Findings: TS-158, TS-159, TS-160, TS-161, TS-162, TS-163, TS-164, TS-165, TS-166, TS-167, TS-168.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Names and notes in the smaller test scripts no longer match what the tests do.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tests).

- 📋 [ONEUP-0580] **The engine suite hand-counts failures in skipped branches, defines helpers mid-file and holds checks that are not about the engine.**
  The engine suite hand-counts failures in skipped branches, defines
  helpers mid-file and holds checks that are not about the engine.
  Where: tests/run-tests.sh:1706, tests/run-tests.sh:1598,
  tests/run-tests.sh:5720, tests/run-tests.sh:7077, tests/run-tests.sh
  (2792/2339, 3947/3973, 4908/4931; titles 116, 419, 3809, 3314, 4767,
  5652, 5719, 6934).

  Fix: Replace FAIL+N with a helper that counts the checks it skips;
  move helpers to the top; give the 7077 block a TEST heading; move the
  pre-push hook, AppImage pin, RPM spec and download-host checks to
  their own script; retitle the misnamed scenarios; consider the merges
  S1 lists.

  Prove: Check totals unchanged; the moved script runs from tests/ and
  from local-CI.sh.

  Findings: TS-169, TS-170, TS-171, TS-172, TS-173.
  Severity: LOW.
  Review type: Debt.
  **Layman:** The engine test script is hard to extend safely: counts are typed by hand and unrelated checks sit inside it.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, tests).

- 📋 [ONEUP-0581] **gui-smoke main() is one huge scope with redefined helpers and a shared window; the checkers mix concerns.**
  gui-smoke main() is one huge scope with redefined helpers and a shared
  window; the checkers mix concerns. Where: tests/gui-smoke.py:1786
  (1801), tests/gui-smoke.py:8881 (8973, 9108, 9629),
  tests/gui-smoke.py:6293, tests/service-test.py:1143,
  tests/parsers-test.py:516, tests/docs-check.py:302 and more (see the
  ledger).

  Fix: Remove the duplicate _dist/_after and the QRect/QCoreApplication
  re-imports; give scenario 3 its own window (1786); rename the second
  _Sig; split parsers-test 516 by subject; unify docs-check's loop-log
  heading test; split i18n-check's inline invariants. F187 (one blank
  line before main) is a tool finding that ruff does not report; fix
  with the file.

  Prove: ruff clean; check counts unchanged.

  Findings: TS-174, TS-175, TS-176, TS-177, TS-178, TS-179, TS-180.
  Severity: LOW.
  Review type: Debt.
  **Layman:** The biggest window test is one huge block that is hard to follow and change.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, tests).

### Batch 14 — tooling readability and dependency drift

- 📋 [ONEUP-0582] **Comments in the release tooling state things that are false or stale.**
  Comment-only edits. local-CI.sh:21 and githooks/pre-push:19 quote "~90
  s" for the full gate (workflow.md says minutes); drop the timings and
  point at workflow.md, whose own :178-180 figures should be one dated
  line. pre-push:20 lists the docs-skipped gates incompletely; point at
  --docs usage. release.yml:72 says the pinned set has no hashes (it
  has); :10 counts suites and installs wrongly; :105 and
  build-appimage.sh:15 say libfuse2 is needed while :115 says it is not
  (settle with a build). requirements.txt:2 says "two" top-level names
  (three). .yamllint:5 buries its rule under audit history.
  local-CI.sh:363 says six sites but checks seven readings.
  local-CI.sh:87 reads as a wish and does not say release.yml mirrors
  the list. Prove it: shellcheck, yamllint and docs-check stay green.
  Findings: TD-039, TD-052, TD-053, TD-054, TD-055, TD-056, TD-057, TD-058.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Notes inside the scripts would stop misleading the next person.
  Kind: doc-fix.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0583] **The release scripts keep the same rule in several hand-kept copies, and local-CI.sh hides its structure.**
  release.sh:49-50, bump.py:90-128 and local-CI.sh:352-360 each keep the
  list of version files; none names the others. The no-leading-zeros
  check is in release.sh:35 and bump.py:58-59. The build timeout is
  spelled 600, "10 min" and "10-min" (local-CI.sh:16,394,399). The pass,
  skip-on-77, fail decision is written three times (:124-130, :139-145,
  :170-176). Two un-indented if ! $DOCS blocks (:95-347) hold a 35-line
  awk program and the reason for the split is 150 lines away.
  build-appimage.sh:18 calls the repo root here. Fix: name the copies or
  derive one list, one variable, one report_suite function, named gate
  functions, rename to repo_root. ONEUP-0027 :640 names local-CI.sh as
  INV-5's home, so keep it there. Prove it: local-CI.sh output unchanged
  on a green run; tests for the hook stay green.
  Findings: TD-059, TD-060, TD-061, TD-062, TD-063, TD-064.
  Severity: LOW.
  Review type: Debt.
  **Layman:** The release scripts would be easier to change without missing a copy.
  Kind: refactor.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0584] **Give doc_facts a way to read OneUp's version with .claude/bump.json.**
  doc_facts reports version_unavailable on every path for OneUp (S5,
  step 5 ledger). A peer note gives the fix: add .claude/bump.json with
  version_source oneup/__init__.py and version_pattern APP_VERSION =
  "([0-9.]+)". The file format was not checked here. Prove it: run
  check-doc-facts on README.md and see a version check run instead of
  "unavailable", and the pattern read 2.2.2.
  Findings: TD-067.
  Severity: LOW.
  Review type: Debt.
  **Layman:** The doc checker would be able to tell which version the project is on.
  Kind: chore.
  Source: full-review-2026-12-07 (other, tooling-docs).

- 📋 [ONEUP-0585] **Review the dependency drift check-dependencies found, and record each hold.**
  From step 0, none decided: cryptography 50.0.2 against 51.0.1 (a
  major); packaging 26.3 against 26.4; pyinstaller-hooks-contrib two
  releases behind; release.yml builds on Python 3.14 while 3.15 is out
  (PySide6 6.12.1 allows it, 6.11.2 does not); ubuntu-22.04 is held as a
  glibc floor and standard support ends 2027-06-01, so plan the
  replacement before then; the developer machine runs PySide6 6.11.0
  from ~/.local against the 6.11.2 pin, so local suites test an older
  toolkit. PySide6 itself and setuptools ride ONEUP-0385 and the
  security bullet. Fix: decide each, update requirements.txt with the
  header command and dependencies.md's ledger. Prove it:
  check-dependencies re-run shows no unexplained gap; full gate and
  AppImage build green.
  Findings: TD-068.
  Severity: LOW.
  Review type: Debt.
  **Layman:** Several build tools are a version or two behind; each needs a decision.
  Kind: chore.
  Source: full-review-2026-12-07 (other, tooling-docs).

## 1.4.6 — fixes to the released app

**Theme:** fixes for the 1.4 app people use today, landed on `main`. No
features: those wait for 2.0 (`docs/standards/workflow.md` §1).

- ✅ [ONEUP-0202] **security.md still states the root-shell rollback guard as str.isdigit(), which is now false.**
  The privileged-call table's `Updater.rollback` row and the worked excerpt
  beside it both name `str.isdigit()`. ONEUP-0153 changed that guard to
  `isdecimal()` on both codebases (main 61036f8, v2 873a84a), so the standard
  now describes a guard the code does not use — and names the WEAKER one. A
  conformer adding a privileged call would copy `isdigit()` and reintroduce
  exactly the hole ONEUP-0153 closed: a superscript digit clears `isdigit()`
  and reaches the interpolated root `snapper rollback`.

  Take this before the other queued doc items. It is the only one whose
  staleness actively propagates a defect.

  A gated edit — it changes what a conformer writes, so `CLAUDE.md` rule 14
  applies: `review-contract docs/standards/security.md --genre standard`.
  Resolved (2026-09-25): main c0935b1, merged to v2. The table row and the
  §4.1 excerpt now name isdecimal() and say why isdigit() is weaker. Not
  gated: rule 14's existing-code exception applies, because the guard
  already ships on both branches.
  **Layman:** A security rule still describes the old, weaker check, so the next person could copy it back in.
  Kind: doc-fix.
  Source: close-findings sweep 2026-09-21, collateral of ONEUP-0153.

- ✅ [ONEUP-0203] **local-CI.sh cannot be run twice at once, and a concurrent run reports a false failure.**
  Two `local-CI.sh` runs overlapping produced `tests/run-tests.sh` "Passed:
  299 Failed: 1" on a tree whose engine suite passes 300/0 in isolation. The
  failing run was a `git push`, whose pre-push hook runs the gate — so it
  aborted a push over a defect that was not there.

  The visible cause is the log paths: `local-CI.sh` redirects each suite to a
  fixed `/tmp/local-ci-<suite>.log`, so a second run overwrites the first's
  output. Whether the suites themselves also collide is unverified and is the
  thing to establish first; `CLAUDE.md` §6 already records that a scenario
  invoking the engine outside `run_engine` must redirect `/run/zypp.pid` and
  `run.state` by hand, which is the same class.

  Also observed and unexplained: the engine suite's assertion total varies
  between runs on one tree (300 and 301 both seen). A varying denominator
  makes "N passed" unreadable as evidence.
  Refined (2026-09-21), and it is worse than first filed. The overlapping runs
  were not both OneUp's. `cc-job status` shows another project's `v630-build`
  started at 10:57:39 and its `v630-localci` at 11:12:18, inside the window where
  OneUp's gate reported its phantom failure.

  So the interference is MACHINE-WIDE, not per-repository. A OneUp session cannot
  avoid it by serialising its own jobs, because the colliding run belongs to a
  different session working on a different project.

  That makes the fixed `/tmp/local-ci-<suite>.log` paths the more likely cause
  rather than a merely untidy one: they are not namespaced by repository OR by
  process, so any two gate runs on this machine share them. Candidate fix is a
  per-run directory (mktemp -d) rather than fixed names.

  Still unverified, and it is the thing to establish first: whether the SUITES
  collide as well as their logs. `CLAUDE.md` §6 records that a scenario invoking
  the engine outside `run_engine` must redirect `/run/zypp.pid` and `run.state` by
  hand — both machine-global, and neither namespaced per repository either. If
  those are the real collision, a log-path fix would hide the symptom and leave it.
  Progress (2026-10-02): fixed on v2 (e133caf). Cause measured: the suites
  collide, not only their logs — both keep-alive leak checks diffed the
  machine-wide pgrep, so another run's keep-alive read as this run's leak
  and was then killed (reproduced with two suites side by side). Fixed by
  counting only keep-alives carrying the scenario's own ONEUP_RUN_STATE;
  local-CI.sh logs now go in a per-run mktemp directory. CPU load is not a
  cause (393/0 under 12 busy loops); the 300/301 totals were the network
  check (on in local-CI, off in the hook). Red/green on both branches.
  DECISION FOR THE USER: main's half (its run-end check plus local-CI.sh)
  needs a workflow.md §1.2 exception, which only the user grants. It is
  saved as `git stash` in the main worktree (OneUp-main-wt). Recommendation:
  grant it, for ONEUP-0224's reason — main's own pre-push gate runs this
  suite on every push of main. No 1.4.x is owed (nothing user-facing).
  Resolved (2026-10-07): the user granted main's half as workflow.md
  §1.2's sixth exception. Landed on main as 4762c34 (gate: engine
  337/0, window 393/0, docs-check clean) and merged to v2 as 642b5e0,
  keeping v2's side of both files. No 1.4.x is owed.
  **Layman:** Running the test gate twice at the same time makes it report a failure that is not real.
  Kind: fix.
  Source: close-findings sweep 2026-09-21, found during the run.

- ✅ [ONEUP-0204] **The window suite leaves QProcess auth probes running, and dumps tracebacks at interpreter shutdown.**
  `tests/gui-smoke.py` ends with repeated `RuntimeError: libshiboken:
  Internal C++ object (PySide6.QtCore.QProcess) already deleted` out of
  `_on_auth_status_finished`, each preceded by `QProcess: Destroyed while
  process ("bash") is still running`. Measured on main at the same count with
  and without ONEUP-0153's change, so it predates it and is not that fix's
  damage.

  The suite still exits 0, which is why it has survived: the noise arrives
  after the summary line. It costs a reader the tail of every run and it
  leaves `bash` children behind, which `CLAUDE.md` §6's "nothing the engine
  spawns may outlive it" is the same principle for.

  Each `Updater()` a scenario builds starts an `--auth-status` probe nothing
  waits on. Either wait for it or never start it under test.
  Resolved (2026-10-01): main b6469fb, v2 merge e1a8dfd. The five probe
  slots return when shiboken6 says the window or process is gone; the
  window suite reaps every probe before its summary. Main: 31 tracebacks
  and 32 'Destroyed while process' warnings went to 0 and 0. Red/green on
  both branches. Mock sudo is ONEUP-0224.
  **Layman:** The window tests print a wall of harmless-looking errors after they finish, and leave stray processes.
  Kind: fix.
  Source: close-findings sweep 2026-09-21, found next door.

- ✅ [ONEUP-0205] **ONEUP-0018's spec and plan quote isdigit() for code that now uses isdecimal().**
  Both documents reproduce the tray's CHECK/TOTAL handling as `int(parts[1])
  if parts[1].isdigit() else 0` and instruct mirroring "the `.isdigit()`
  guard `on_finished` itself uses". ONEUP-0153 changed both sites.

  Low urgency and deliberately separated from the security.md item: these are
  shipped-item records describing what was built, not a rule anyone conforms
  to, and the spec already quotes line numbers that have long since moved. If
  the answer is that these are past-tense records to leave alone, that is a
  fine disposition — but it should be decided rather than left unnoticed,
  because the next reader cannot tell a stale quotation from a current one.
  Resolved (2026-10-02): main be6fc66, merged to v2. Both records now
  quote isdecimal(), with one line saying isdigit() was the guard until
  ONEUP-0153. Decided rather than left: the spec's sentence is an
  instruction, so a stale quote would be copied. Checked against main's
  updater.py: both guards use isdecimal().
  **Layman:** Two older design documents quote the old check; they describe finished work, so this is tidying.
  Kind: doc-fix.
  Source: close-findings sweep 2026-09-21, collateral of ONEUP-0153.

- ✅ [ONEUP-0208] **Move CLAUDE.md's pedigree to docs/history/claude-md.md and leave a pointer.**
  A rule reads faster without its own pedigree wrapped around it. What
  stays: the rule, and the measurement that makes a trap believable — this
  file is mostly trap, and a trap stripped of its evidence becomes advice
  the next session argues with. What moves: dated corrections, superseded
  wording, and the argument that settled a rule.

  Lands on `main` and merges forward. `workflow.md` §1.2 admits
  documentation during the freeze, and §1.2's ONEUP-0097 precedent means a
  change with nothing user-facing owes no 1.4.x.

  Leaves one thing undone, filed separately: `documentation.md` §1's table
  has no row for a history file, and adding one is a direction change that
  owes its own gate.
  Resolved 2026-09-21: landed on `main` (bfbd783), merged to `v2` (7cbff5e),
  and `v2`'s own pedigree moved in 9a0b5ee. `docs/history/claude-md.md` holds
  the file's ranking restatement, the roadmap store's migration evidence, the
  gate-drift incident, the re-taken HELD_AUTH measurement and the focus-ring
  wording it replaced. A pointer sits at CLAUDE.md §7.

  Measured: `main` 14,410 to 14,363 bytes; `v2` 18,052 to 17,840. Small on
  both, as expected — the file was already mostly trap and measurement rather
  than pedigree, and a trap's evidence stays. local-CI green, docs-check
  21,376 checks 0 failures.
  **Layman:** CLAUDE.md keeps the rules and the traps; the dated story of how each rule got there moves to its own file, linked from the foot.
  Kind: doc.
  Source: user-request-2026-09-21.

- ✅ [ONEUP-0209] **documentation.md §1's table has no row for a history file, and now one exists.**
  ONEUP-0208 created `docs/history/claude-md.md`. `documentation.md` §1's
  table names every document class and what each holds; it has no row for
  a history file, and §1.1's ranking does not place one. `docs/reviews/`
  is already in the same position, so the row should cover both.

  A conformer wanting to move a rule's pedigree out of a document today
  cannot tell from the standard where it goes. Adding the row changes what
  they write, so it re-arms the gate and runs `review-contract` before it
  lands — which is why it is not folded into ONEUP-0208.

  Both are descriptive, not authoritative: a history file records why a
  rule says what it says and binds nobody, so it ranks with `README.md`,
  `CHANGELOG.md` and `ROADMAP.md` rather than in the table above them.
  Resolved (2026-10-14): main c318b0c. documentation.md §1 gains rows for
  docs/history/ and docs/reviews/; §1.1 lists both as descriptive. On v2
  the docs/reviews/ row also names an outside loop log. Gated with 0109
  and 0128: review loops 15-17 on main (16-18 in v2's record), capped.
  **Layman:** The rulebook that says which folder each kind of document goes in does not yet mention the new history folder.
  Kind: doc.
  Source: in-session-2026-09-21.

- ✅ [ONEUP-0065] **Convert the remaining line-number citations in the older documents to symbol names.**
  docs/standards/documentation.md 6a (added 2026-07-26, the user's
  decision) requires a citation to name a symbol or quote a searchable
  anchor, never a bare line number. All seven standards were swept in the
  same commit (0812d81).

  Not yet swept, measured at 0812d81: ONEUP-0022 plan (30), ONEUP-0018
  spec (27), ONEUP-0022 spec (18), ROADMAP.md (10), ONEUP-0028 spec (10),
  ONEUP-0025 spec (10), ONEUP-0018 plan (9), ONEUP-0057 plan (8),
  the 2.0 design doc's three (updater.py:699, line 712, lines 692-697 —
  added to this bullet's scope by the cold-eyes batch-1 sweep),
  ONEUP-0054 spec (7), the 2.0 design doc (1) — 130 in total.

  Two of those counts are absorbed elsewhere rather than by this item:
  ONEUP-0054's 7 were rewritten by ONEUP-0057 Task 12 on 2026-07-27 — done,
  leaving 62 across four specs —
  and the ONEUP-0057 plan's 8 are verification commands rather than prose
  citations, which the standard permits.

  Deliberately deferred rather than done in the sweep: the 0018/0022/0025
  documents describe already-shipped work, so their citations are read
  rarely and rot harmlessly. The ones that matter are the documents 2.0 is
  built from, and those are now clean. Do this before the GUI split
  (ONEUP-0034) lands, since that is what turns every remaining line number
  into a pointer at a file that no longer exists.
  Resolved (2026-10-01, 6759f03 on main, merged to v2 at 9dfddbe):
  the ONEUP-0018, 0022, 0025 and 0028 specs and plans now cite code by
  symbol. The 2.0 design doc's three were already gone. Left on purpose:
  the 0022 plan's verbatim quotation of an engine comment; the 0057
  plan's verification commands (§6a permits them); state-file "line N"
  in the 0044 and 0054 specs, which describe a file format, not a code
  location. Not done: the line numbers inside ROADMAP item notes. They
  are dated records of what was seen at the time, and rewriting them
  would change the record, not fix a pointer.
  **Layman:** Make the older design notes point at code by name instead of by line number, so they don't go wrong the moment the code shifts down a few lines.
  Kind: doc-fix.
  Source: user-request-2026-07-26.

- ✅ [ONEUP-0075] **No OneUp spec's invariant list can be read by spec_query.**
  Found by /doc-lint's structure check while writing
  docs/specs/ONEUP-0064-interface-redesign.md. Its checks.md calls this exact
  signature a finding: invariants_count 0 together with a non-zero
  possible_untabled_invariants means the parse failed, and "a doc whose
  contract list no tool can read is not implementable".

  It is not one spec. Measured 2026-08-03 against every spec in docs/specs/:
  ONEUP-0064 reports invariants_count 0 with possible_untabled_invariants 10,
  and ONEUP-0027 -- Status Reviewed after four cold-eyes loops -- reports 0 and
  12. The verb reads title, status and kind correctly in both cases, so it is
  the invariant list specifically that it cannot see.

  Not caused by the specs being wrong. documentation.md section 5 mandates the
  bullet form deliberately, on the stated grounds that "a table cell cannot hold
  the detail a real invariant needs", and every spec follows it:

  - **INV-1** Every theme supplies every key in the reference set, and no extra.
  *Test:* ...

  spec_query's own description names a bullet form of "- **INV-N** - body" with
  an em-dash separator. That is NOT the cause: a scratch copy of ONEUP-0064 with
  the em-dash inserted on all ten bullets still parses to 0. So the mismatch is
  deeper than the separator and was not diagnosed further -- diagnosing it is
  part of this item, not a precondition for filing it.

  Three ways out, and picking one is the work: teach the parser this project's
  form; add a machine-readable line per invariant alongside the prose; or accept
  the gap and stop treating spec_query as a gate for this project, recording that
  in documentation.md so the next session does not re-find it.

  Costs nothing today because no gate depends on it -- tests/docs-check.py does
  its own parsing and passes. It costs later, when a spec's invariants are meant
  to be cross-checked against tests by anything other than a person reading both.

  Test: spec_query on any file in docs/specs/ returns invariants_count equal to
  the number of INV-N bullets it contains, rather than 0.
  Resolved (2026-09-27): fixed on the Ants MCP side; nothing in OneUp
  changed. Re-measured on v2 at 2d544b6: for all 14 specs carrying `-
  **INV-N**` bullets, spec_query's invariants_count equals the number of
  distinct bullet ids (e.g. ONEUP-0027 now 13, was 0; ONEUP-0064 7, was
  0). So this item's own Test passes. Residual, advisory only:
  possible_untabled_invariants is still non-zero on ONEUP-0032 (1),
  ONEUP-0064 (3) and ONEUP-0108 (2) even though their counts are right.
  It gates nothing.
  **Layman:** The tool that is supposed to list a spec's promises reads zero of them, for every spec we have — so nothing automated can check that list.
  Kind: doc.
  Source: write-spec-doc-lint-2026-08-03.

- ✅ [ONEUP-0083] **Record the third loop-log tally trap in documentation.md §7.**
  tests/docs-check.py's DISPOSITION_RE matches only `verified`,
  `dismissed` and `info`. A row written as `28 verified, 1 dismissed,
  1 carried` therefore offers 28 outcomes against 29 findings and
  fails, because `carried` is not a word the check knows. A carried
  INFO belongs INSIDE the verified number — ONEUP-0064's parent
  loop-3 row is the precedent, `35 verified, 2 dismissed` with
  `34 actionable fixed, 1 info carried` in the prose — or it is
  written as `N info`.

  §7 already documents two tally traps: a dismissed finding still
  needs a severity, and a bare number must not be bolded in the
  Outcome cell. This is the third, and it cost a red local-CI.sh on
  2026-08-04 while writing ONEUP-0064's loop-2 row.

  Editing documentation.md is a standards edit and so runs the
  rule-14 /cold-eyes gate; that is why this is filed rather than
  applied inline mid-review.
  Resolved (2026-09-27, main): documentation.md §7 now lists the third
  trap. The check counts only verified/dismissed/info, so write a
  carried finding inside `verified` or as `N info`. No gate: it records
  how DISPOSITION_RE already behaves (rule 14's existing-code
  exception).
  **Layman:** A rule about how to write review-log rows so the automated check stops rejecting them.
  Kind: doc.
  Source: in-session-2026-08-04.

- ✅ [ONEUP-0095] **Disable Stop while stopping is not possible, instead of accepting a click that does nothing.**
  Today Stop is enabled for the whole of a real run (set_controls_enabled shows
  it whenever `_run_active and not _check_mode`), so during the rpm transaction
  the user can press a button that is guaranteed to do nothing until the step
  ends. That is what happened on 2026-08-07: pressed, "Stopping..." appeared,
  and nothing followed.
  ONEUP-0085 makes stopping genuinely possible during the DOWNLOAD and still
  impossible during the COMMIT -- by design, because interrupting rpm is the
  one thing this project refuses to do (security.md 6.1). So after 0085 the
  honest control is phase-aware:
  * download phase  -> Stop enabled, and it works within a poll interval.
  * commit phase    -> Stop DISABLED, with a tooltip saying installation
  cannot be interrupted safely and will finish shortly.
  The GUI already tracks this: `_progress_phase` carries download/install from
  the @@PROGRESS@@ marker, so no new marker is needed.
  This also settles a contradiction cold-eyes loop 1 found in the 0085 spec --
  6 said the liveness line must stop claiming "Stopping now is safe" during
  the commit, while 8 said no updater.py change was needed. Both are answered
  by gating the CONTROL rather than rewording the sentence: `_tick_activity`'s
  stall message is not gated on phase either, so it can currently promise a
  safe stop mid-install.
  Sequenced AFTER ONEUP-0085: until the download pass exists there is no phase
  in which Stop works, and disabling it everywhere would be worse than the
  current state.
  Decided (2026-09-18, user): a fix, 1.4.6 + 2.0.0. A Stop button that accepts
  a click and does nothing is broken behaviour, so it lands on main too.
  Resolved (2026-10-07): main 468caca, v2 merge d7fc104. Stop is disabled while
  the PROGRESS phase is install, with a tooltip and accessible description
  saying why, and re-enabled at the next STEP_BEGIN; a stop already asked for
  is never re-offered. The stall line's "Stopping now is safe" was already
  gated to download by ONEUP-0232. Five gui-smoke checks, proved red on both.
  **Layman:** The Stop button should go grey while the installer is running, so it never looks like it will work when it cannot.
  Kind: ux.
  Source: user-request-2026-08-07.

- ✅ [ONEUP-0100] **The loop-log tally check cannot balance a four-question review row.**
  Found 2026-08-12 writing ONEUP-0072's loop-3 row. `check_loop_tallies`
  in `tests/docs-check.py` balances SEVERITY_RE (`N critical|high|medium|
  low|info`) against DISPOSITION_RE (`N verified|dismissed|info`) inside
  bold spans. The review gate was rewritten on 2026-08-08 to ask four
  questions with NO severity scale, so a conforming row has no severities
  to balance and fails with "0 findings against 8 outcomes" — while a row
  that simply leaves its disposition clause unbolded is skipped entirely
  (`counts` empty, `continue`). So the check now either fails a correct
  row or silently ignores it, and neither is a check.

  What it should do: recognise a Q tally (`Q1 a · Q2 b · Q3 c · Q4 d`) as
  the finding count and balance it against verified+dismissed exactly as
  it does severities, keeping the old form working for the historical
  rows above it — every existing row in this project predates the rewrite.

  Blocked by the v1 freeze: this is `tests/`, and `workflow.md` §1.2 is
  explicit that tests-only is a necessary and NOT a sufficient condition.
  Needs either the freeze to lift or a fourth exception, which is the
  user's call. Loop-3's row is worded to skip the check meanwhile, and
  says so in the row itself rather than looking like a row that balanced.

  Related: ONEUP-0083 records an earlier trap in the same check.
  Resolved (2026-09-27, v2): check_loop_tallies now balances a
  four-question row's Q counts against its `N verified`, whether the
  clause is bolded or not. It compares with verified alone, not verified
  + dismissed as proposed above: measured over every Q-row in docs/, the
  counts equal verified in 47 of 47 and verified + dismissed in none.
  Red and green shown with a throwaway spec; real tree 0 failed. It
  lands on v2, where tests may change, so the freeze question does not
  arise. Older rows that say "nothing here for §7's tally check to
  balance" stay as written (landed rows are not edited); they are now
  simply checked.
  **Layman:** Our documentation checker was written for the old review scoring and quietly skips rows written under the new one.
  Kind: test.
  Source: in-session-2026-08-12.

- ✅ [ONEUP-0103] **Every document still sends the reader to /cold-eyes, which no longer exists.**
  Raised as a lane open question during documentation.md's review gate
  2026-08-12, then verified: /home/ants/.claude/skills/cold-eyes does not
  exist. The global rules record that `review-contract` replaced it on
  2026-08-12 and that each predecessor was deleted in the commit that
  promoted its replacement. 25 files under docs/, CLAUDE.md and ROADMAP.md
  still name it.

  Why it is a real defect and not cosmetics: documentation.md §7 IS the
  review gate, and it instructs a conformer to run a skill that is not on
  the machine. Every "goes through /cold-eyes" is now a false claim about
  a tool. A reader who follows it gets nothing and has no way to know what
  to run instead, because the replacement's name appears nowhere here.

  Not fixed in that review because it is a policy choice with a wide blast
  radius, not a sentence: the section headings ("## 10. Cold-eyes loop
  log"), the Status vocabulary ("Cold-eyes converged"), and every loop-log
  title share the name. `tests/docs-check.py` matches the heading string
  "Cold-eyes loop log" to find those sections, so a rename touches tests/
  and is FREEZE-BLOCKED under workflow.md 1.2 — tests-only is explicitly
  not sufficient grounds.

  Two ways to take it, and the choice is the user's. Rename everything to
  `review-contract` (correct, needs a freeze exception for the one string
  in docs-check.py); or keep "cold-eyes" as this project's internal name
  for the gate and say ONCE, in documentation.md §7, which skill actually
  implements it now. The second is much cheaper and needs no exception.

  Recommend the second.
  Resolved (2026-09-27, main, 2bffce1): the user chose the cheaper
  option. "Cold-eyes" stays as this project's name for the gate, and
  documentation.md §7 now says once that the review-contract skill runs
  it, and that older text saying /cold-eyes means review-contract.
  Loop-log rows and the headings docs-check.py matches are unchanged.
  **Layman:** Our docs tell you to run a review tool that has been renamed and deleted; anyone following them hits nothing.
  Kind: doc-fix.
  Source: in-session-2026-08-12.

- ✅ [ONEUP-0104] **Gate a tree-derived count written in the present tense with no command beside it.**
  documentation.md §6b forbids most code-derived counts in a document, and
  nothing automatic catches a breach. The standard itself has said since
  2026-07-26 that this check is worth building; §4 requires a roadmap id in
  any What-checks-this cell whose gap is a defect rather than a limit, and
  this is the id for §6b's row.

  That it is a real defect and not a theoretical one was demonstrated twice
  on 2026-08-12, both times by a cold reader rather than a gate: ONEUP-0072
  said the engine had 14 `marker HINT` call sites when 1.4.3 had made it 18,
  and §6a's own row said the older specs carry 62 `path:line` citations when
  the tree has 65.

  Shape: flag a bolded or bare integer in prose that sits next to a code
  identifier or a path, with no command, no past-tense date and no commit
  beside it. §6b.5 lists what is exempt. An approximation — it will have
  false positives, and §6b.4's measured form is the escape hatch.

  Freeze-blocked: this is tests/, and workflow.md 1.2 makes tests-only a
  necessary and not a sufficient condition.
  Resolved (2026-09-28): check_counts in tests/docs-check.py on v2,
  over standards, reference and design; proved red. Its two real hits
  fixed on main in d3046f6 (wording-and-translation.md §6, coding.md
  §2.1) and merged.
  **Layman:** Catch numbers copied out of the code into a document, which quietly go wrong the moment the code changes.
  Kind: test.
  Source: in-session-2026-08-12.

- ✅ [ONEUP-0105] **Gate the same figure appearing in two documents at once.**
  documentation.md §9's one-owner-per-fact rule has nothing automatic behind
  it, and the standard calls it "the most expensive one to leave uncovered".
  §4 requires a roadmap id in a What-checks-this cell whose gap is a defect;
  this is the id for that row.

  The failure it catches is the one every review loop in this project keeps
  paying for: a fact stated in N places, one of which is updated. ONEUP-0072's
  loop 2 deleted a rule that had been stated in four places for exactly this
  reason, and its loop 3 still found a figure that had been fixed in one
  sentence and left three lines away in another.

  Shape: collect integers appearing next to the same identifier across two
  documents and report disagreement. Cheaper and narrower than it sounds,
  because §6b should be keeping most counts out of documents in the first
  place — the two gates are complements.

  Freeze-blocked, same as its sibling: tests/ is not an automatic exception.
  Resolved (2026-09-28): check_figures_agree in tests/docs-check.py on
  v2 — same backticked name and unit, same number, within or across
  documents; dated measurements skipped. Passes today (19 figures in
  scope, none repeated); proved red with a planted pair.
  **Layman:** Catch a number stated in two places, because the two will disagree the moment one is updated.
  Kind: test.
  Source: in-session-2026-08-12.

- ✅ [ONEUP-0106] **Every standard breaches documentation.md §4's bold-nothing form.**
  Found by a cold lane during documentation.md's gate 2026-08-12. §4
  requires a What-checks-this cell with no gate to write "**`nothing`, in
  bold**, followed by why". Not one row in the project did, across every
  standard: files-and-naming, dependencies, coding, testing, security,
  ui-and-accessibility, wording-and-translation, workflow.

  documentation.md's own six rows were fixed in that review, on the ground
  that the document stating a rule should obey it. That leaves the other
  standards inconsistent with it, which is why this is filed rather than
  swept: each is a contract with its own review gate, and editing eight of
  them inside a review of a ninth is the blast radius that rule exists to
  prevent.

  The decision to take first, because it changes which way the fix runs: a
  rule that EVERY document breaches is usually the wrong rule, not eight
  wrong documents. §4's reason for the bold is that the gate and no-gate
  cases "never blur" — worth asking whether bolding one word achieves that,
  given the cells already begin with the word "nothing" either way.

  So: either bold it in the remaining eight, or drop the bold from §4 and
  let documentation.md's rows go back. Nothing gates the form either way
  (docs-check.py checks the section exists, not its cell shape), which is
  itself part of the answer.
  Resolved (2026-10-02): main f277d93, merged to v2. The rule changed,
  not eight documents: §4 now asks for nothing as the cell's first word,
  bold allowed and not required. Its own purpose (gate and no-gate never
  blur) is met by the leading word. Decided in-session; no tool checks
  the form, so it is cheap to reverse if the user prefers bold
  everywhere.
  **Layman:** A formatting rule that no document actually follows — decide whether to follow it or drop it.
  Kind: doc-fix.
  Source: in-session-2026-08-12.

- ✅ [ONEUP-0107] **Re-gate the standards set under the four-question review, one document at a time.**
  Evidence, measured 2026-08-12. documentation.md had been through seven
  review loops and was long settled. Amending it for ONEUP-0102 triggered
  the gate, and two loops found 13 verified findings, of which only three
  were the amendment's own collateral. The rest were pre-existing, and they
  were not cosmetic: a worked example whose arithmetic was wrong in the
  section that teaches the tally check; prose saying "one exemption" over a
  table of two; two sections prescribing different document layouts; a rule
  whose scope list omitted a document class the gate has always scanned,
  such that a maintainer reading the rule could have narrowed the check and
  un-gated the highest-ranked class in the set; and seven rules with no
  What-checks-this row at all, which §4 itself calls "a rule nobody has
  thought about". The table went from 12 rows to 20.

  Why that is a claim about the OTHER standards and not just this one: the
  earlier loops were run under the fifteen-dimension severity gate, which
  was replaced on 2026-08-08 by four questions (is a claim false; do two
  passages contradict; is a required behaviour unspecified; is a test clause
  unfalsifiable). Those questions look for a different class of defect, and
  the eight remaining standards plus the marker-protocol reference have
  never been read under them.

  Scope: one document per run, genre "standard", each with its own loop-log
  rows. Do NOT batch them — the measured lesson from ONEUP-0072 is that a
  document's own size and a fix pass's collateral are what drive these runs,
  and a batch hides both.

  Cost is real and should be taken deliberately: this one document cost six
  cold lanes across three loops. Nine documents at that rate is a project,
  not a tidy-up. Order by what is most built-against: coding.md, testing.md,
  security.md first; wording-and-translation.md and dependencies.md last.

  Two findings already filed against the set from this run, and either may
  be folded into the first document's pass rather than done separately:
  ONEUP-0106 (the bold-nothing form, breached by every standard) and
  ONEUP-0103 (every document names /cold-eyes, which no longer exists).
  Progress (2026-09-28): coding.md done on v2 — loops 7-8 in its
  log, 10 verified, all fixed (3d6b46d, d11c141; the one both-branch
  [Q2] on main e8818e2). Still owed, in this order: testing.md,
  files-and-naming.md, wording-and-translation.md, dependencies.md,
  marker-protocol.md (security.md, ui-and-accessibility.md, workflow.md
  and documentation.md already carry four-question rows). Measured
  cost: two neutral-lane lanes per loop, ~$0.55-0.62 each. The
  dominant defect class on v2 copies is text still describing main's
  tree (ONEUP-0215 files security.md's).
  Progress (2026-09-28): testing.md done on v2 — loops 7-9 in its
  log, 11 verified, all fixed; cap reached, calm (355253a, 92624f9,
  933da3d). Still owed, in this order: files-and-naming.md,
  wording-and-translation.md, dependencies.md, marker-protocol.md.
  Method that worked: build the packet by RUNNING each claim on v2
  (half the findings surface there), scrub the loop log, two
  neutral-lane lanes per loop, fix v2-only unless main's copy is also
  wrong (then main first, merge).
  Progress (2026-10-01): files-and-naming.md done on v2 — loops 5-7 in
  its log, 23 verified (12 found building the packet, 11 by lanes), all
  fixed; cap reached, calm (17 -> 3 -> 3). Still owed, in this order:
  wording-and-translation.md, dependencies.md, marker-protocol.md.
  Carried into wording-and-translation.md's run: its §7 Install row
  (/usr/share/oneup/translations/) disagrees with the RPM's cp -a layout
  and files-and-naming.md §4's HERE/oneup/translations/; it also says .qm
  is git-ignored (no rule exists). Filed ONEUP-0217. Lanes cost
  $0.76-0.84 each this run, above the earlier $0.55-0.62.
  Progress (2026-10-01): wording-and-translation.md done on v2 — loops
  5-7 in its log, 10 verified (4 found building the packet, 6 by lanes),
  1 dismissed, all fixed; converged at loop 7 (8 -> 2 -> 0). Eight of the
  ten were true of main too and landed there first (896420e, then
  merged). Lanes cost $3.36 for six ($0.45-0.73 each). Filed ONEUP-0218,
  ONEUP-0219, ONEUP-0220. Still owed, in this order: dependencies.md,
  marker-protocol.md. Carried into marker-protocol.md's run: its §5.1 and
  §5.2 limit ONEUP-0072 to HINT and REMEDY, where design §5.1 and
  ONEUP-0072 §3.1 convert every payload the window renders.
  Progress (2026-10-01): dependencies.md done on v2 — loops 7-9 in its
  log, 8 verified (2 found building the packet, 6 by lanes), all fixed;
  converged at loop 9 (5 -> 3 -> 0). Most were true of main too and
  landed there first. Dated history moved to docs/history/dependencies.md
  per the user's document rules. Lanes $2.50 for six. Filed ONEUP-0221
  (move every loop log out of its document). Still owed:
  marker-protocol.md, with the HINT/REMEDY scope carried from
  wording-and-translation.md's run.
  Progress (2026-10-01): marker-protocol.md loop 10 done on v2 (row 6
  in its log): 12 verified (5 packet, 7 lanes), all fixed; both-branch
  fixes on main (cd14877, 9e4cecf) then merged. RESUME: dispatch the
  next cold loop (log row 7) — rebuild the packet from disk with
  review-contract's packet-build.sh/brief-build.sh, two neutral-lane
  lanes, --genre standard; the cap is row 8 (3 loops for a standard).
  Lanes cost $1.58 for loop 10 (large packet, ~86 KB).
  Resolved (2026-10-01): marker-protocol.md done on v2 — rows 7-8 in its
  log; row 7 had 4 verified (§8's Cancel during a hold, §4.3's cache
  weighing, §1.1's free-text-last rule, §5's Python emitters), row 8
  had 1 (§5's cheap-change claim missed _on_thin_finished). All fixed.
  The cap was reached and it was calm: 0 of the final loop's findings
  landed on this run's own text. Both-branch fixes landed on main first
  (ff33349, d957636), then merged. Lanes $3.35 for four. Every standard
  in the set has now had the four-question review; ONEUP-0107 complete.
  **Layman:** A stricter review found a dozen real errors in a document we thought was finished; the others have not had that review yet.
  Kind: doc-fix.
  Source: in-session-2026-08-12.

- ✅ [ONEUP-0109] **Extend documentation.md §6a from code citations to citations inside a document.**
  §6a says cite code by name, never by line number, because a line
  number rots on the next edit. **A row ordinal inside a document rots
  exactly the same way, and §6a does not cover it.**

  Measured, not assumed. ONEUP-0108's §4.4 render table was edited in
  all three of its review loops, and an ordinal pointer into it broke
  three separate times:

  - loop 1 added a row, which invalidated "§4.4's second row" and
  "§4.4's third row" elsewhere in the document, plus a "three-row
  render table" phrase in the loop log;
  - loop 2 added a row at the TOP, which shifted every ordinal again and
  turned "the sentence row 1 exists to prevent" — correct when written
  in loop 1 — into a pointer at the wrong row;
  - the fix each time was mechanical, but it consumed findings in a
  cold-review loop at lane prices.

  The remedy already applied inside that document is the rule worth
  promoting: **name the row by its content** ("the standalone row",
  "§4.4's last row, the one for a field matching neither vocabulary"),
  never by its position. Same for a numbered list item or a bullet
  someone else points at.

  Where it goes: `docs/standards/documentation.md` §6a, as a short
  paragraph beside the existing line-number rule — the two are the same
  rule about two kinds of address. §6a.1 already covers "when there is
  no symbol to name", which is the shape this needs.

  **Not done in-session because it is an authoring edit to a standard**,
  and rule 14 sends that through the review-contract gate. Filing it is
  the cheaper habit; the gate is a real cost and this is not urgent.

  Second, smaller item for the same edit or its own: `spec_lint`'s
  tombstone exemption (`*withdrawn — moved to X*`) only matches when the
  emphasis span sits on ONE physical line. Every spec here hard-wraps,
  so the natural way to withdraw an invariant during a split reports a
  bare `invariant_no_test` — indistinguishable from an untested
  invariant. Cost three attempts on ONEUP-0072's INV-3. Reported to the
  Ants MCP maintainers in
  /mnt/Games/Scripts/Linux/OneUp_Ants_MCP_Feedback.md; worth a line in
  `files-and-naming.md` or the trap list only if it bites a second time.
  Resolved (2026-10-14): main c318b0c. documentation.md §6a now says a
  row, list item or bullet is cited by its content, never its position,
  with ONEUP-0108's measurement; What checks this records that nothing
  automatic catches it. Gated with 0209 and 0128 (loops 15-17, capped).
  The spec_lint tombstone note stays unfiled: it has not bitten twice.
  **Layman:** A rule that stops one kind of stale cross-reference already exists; the same mistake keeps happening in a place the rule does not cover.
  Kind: doc.
  Source: in-session-2026-08-12, measured across ONEUP-0108's three review loops.

- ✅ [ONEUP-0116] **The release workflow has no timeout, so a stuck runner hangs the release indefinitely.**
  Found while releasing 1.4.5 on 2026-08-19. Two consecutive attempts of the
  v1.4.5 tag workflow hung inside `sudo apt-get update` in the "GUI smoke test
  (offscreen)" step — the runner's Ubuntu mirror was refusing every request
  (`Ign: http://azure.archive.ubuntu.com/...` repeating), apt fell back to
  archive.ubuntu.com and then stopped producing output entirely. Measured:
  attempt 1 sat 27 minutes and attempt 2 about 10, both cancelled by hand;
  attempt 3 ran clean in ~6 minutes once the mirror recovered. A normal run of
  this workflow is 4-5 minutes (1.4.4 was 4m19s, 1.4.3 4m33s).

  .github/workflows/release.yml sets no `timeout-minutes` on the `appimage` job,
  so GitHub's 6-hour default applies. Nothing fails, nothing retries, and the
  release simply never publishes — the state is indistinguishable from a slow
  build unless somebody opens the log. The AppImage, and therefore the in-app
  update check that points users at it, wait on a person noticing.

  The failure is not ours and cannot be fixed here — an Ubuntu mirror outage on a
  GitHub-hosted runner is somebody else's infrastructure. What is ours is how long
  it takes to find out. A `timeout-minutes` in the low tens on the job turns a
  silent hang into a red run a re-run clears.

  Two things to settle when this is picked up, rather than assumed now:

  1. Whether the number goes on the job or per step. A step-level timeout on the
     two apt-bearing steps is more precise and fails faster; a job-level one is a
     single line and cannot be forgotten when a step is added. The engine tests
     took 2m27s of the 4-5 minute total on this runner, so the whole job has real
     headroom to allow for.
  2. Whether the apt calls are worth making resilient at all (a retry loop, or
     dropping `apt-get update` where the runner image already carries the four
     libraries). That is a bigger change than a timeout and may not be worth it —
     a timeout plus a re-run is the cheap answer, and this has happened once.

  A fix cannot be proved against a live outage, so the verification is that the
  workflow still passes on a healthy runner and that the value is above the
  slowest observed good run. Note that a workflow edit only takes effect for tags
  pushed AFTER it lands: re-running an existing tag uses the workflow file from
  that tag's commit.
  User, 2026-10-12: main's owed 1.4.x release goes out with
  the next batch of main fixes, not on its own.
  Resolved (2026-10-13, main 4b8c134, merged into v2): job-level
  timeout-minutes: 30 on both branches. v1.4.6 also stalled, in "Run
  engine tests" (cancelled at 6h00m), so a job-wide limit rather than
  per-step apt limits. Proved only by the next tag's run.
  User, 2026-10-13: 1.4.x releases may go ahead where something is worth
  releasing. Plan: cut 1.4.9 from main as a proving release for this
  item, ONEUP-0271 (release page shows the CHANGELOG section) and
  ONEUP-0255 (does main's OBS step work).
  Proved in part (2026-10-13, v1.4.9): run 38429805535 finished
  normally in 5m10s under timeout-minutes: 30, AppImage attached. The
  limit itself firing is proved only by a stalled run.
  **Layman:** If GitHub's build machine gets stuck, the release just sits there instead of failing quickly so it can be retried.
  Kind: chore.
  Source: in-session-2026-08-19 (v1.4.5 release).

- ✅ [ONEUP-0118] **Correct the catalogue Extract command in wording-and-translation.md §7.**
  §7's workflow table gives Extract as "`pyside6-lupdate` over the
  `oneup/` package". Measured on PySide6 6.11: given a directory,
  `pyside6-lupdate` reports `Found 0 source text(s)` — with or without
  `-recursive`, and for a nested directory too. Only a file list extracts
  anything. So a conformer writing the CI extraction step §7 requires gets
  a catalogue with no messages in it and no error to explain why.

  Filed rather than fixed during ONEUP-0032's loop 8, which found the same
  command in that spec's INV-8 and repaired it there. Correcting a standard
  changes what a conformer runs, so this edit re-arms that document's own
  review gate and is not a passing fix.
  Resolved (2026-09-27, main): §7's Extract row now gives
  pyside6-lupdate every .py file under oneup/, never the directory, and
  the rules list carries the re-measurement (PySide6 6.11.0, one-file
  fixture: directory 0, directory -recursive 0, file list 1). No new
  gate: it writes back review-contract loop 8's decision on ONEUP-0032
  INV-8, and the commit names that run and the Q2 grep terms (rule 14's
  write-back exception).
  **Layman:** The instructions for pulling OneUp's translatable sentences out of the code name a command that quietly finds nothing.
  Kind: doc-fix.
  Source: review-contract loop 8 on ONEUP-0032, 2026-08-19.

- ✅ [ONEUP-0126] **Give ONEUP-0044 INV-5a the per-marker field-count table it names.**
  INV-5a's test surface is "harvest every `@@NAME@@|…` line a full mocked run emits, and
  assert each name's field count against a pinned table". That harness does not exist. The
  marker-name census (INV-5) counts distinct NAMES, so it is blind to a field appended to an
  existing marker and blind to a rename; and gate G2 compares v1's stream against v2's, so a
  change made in both compares equal. Nothing else covers it.

  It was left out of ONEUP-0044 because a straight count-per-name table is WRONG and would be
  flaky: `PROGRESS` is legitimately 4 OR 6 fields (the two byte fields are present only in the
  download phase), and `HINT` and `STEP_END`'s detail carry free English that could contain a
  `|`. So the table needs a design — an allowed-SET per marker, exact for the structured ones
  and a floor for the prose-bearing ones — which is a second contract and did not belong in
  that commit.

  ONEUP-0044 shipped the part of INV-5a its own change actually needed: a held run's stream
  carries exactly one `@@DONE@@` and it is last, asserted in `tests/run-tests.sh`. That is the
  ordering property `--hold` introduced; the field-layout half is still uncovered.

  The harvest must cover the held stream as well as an ordinary run's.
  Resolved (2026-10-14): main 55e1493, merged to v2 83c0898.
  run_engine hard-links each run's log into a suite-wide harvest; a last
  scenario checks every harvested marker line's field count against a
  pinned table, and fails if a table marker is never seen. Exact counts,
  except a floor where a trailing field is a variable list. Each branch
  carries its own table from its own marker-protocol.md §3. Red on both
  engines: a third TIMING field failed it. Landed on main under the
  user's grant, recorded in workflow.md §1.2. Found on v2: §4.12's
  heading bracket does not show PKG's 5-field downloading form.
  **Layman:** A safety net that would notice if a future change quietly altered the messages the update engine sends to the window.
  Kind: test.
  Source: in-session-2026-08-23, deferred from ONEUP-0044's implementation.

- ✅ [ONEUP-0128] **Gate CLAUDE.md's new gate-drift trap, and decide whether documentation.md §7 should own it.**
  ONEUP-0127 added a §6 trap to `CLAUDE.md`: a spec's `Reviewed` stamp does not
  survive another item editing it, and `spec_query mode:"gate_drift"` is what
  reports it.

  Rule 14's test was applied rather than assumed, and it came out **Yes**. A
  conformer would now do something different — run `gate_drift` before trusting a
  stamp, and before starting an item whose spec is more than a few items old.
  That is new direction, not a record of what was built, so the gate is owed.

  Not run inside ONEUP-0127 for the same reason ONEUP-0044 did not run this one:
  rule 14 wants the gate before anything is built under the rule, nothing has
  been yet, and a cold read of `CLAUDE.md` is not a spec re-gate's scope.

  The second half is the more interesting question and should be settled in the
  same pass. `docs/standards/documentation.md` §7 owns the cold-eyes gate and
  says nothing about it re-arming — the whole reason the trap had to go in
  `CLAUDE.md` at all. §7 is where a conformer looks. If the rule belongs there,
  `CLAUDE.md` keeps a pointer and the standard takes the rule, which is
  `documentation.md` §2.1's own consolidation rule applied to this file.

  Measured on 2026-08-24: `spec_query mode:"gate_drift"` reported 6 stale, 7
  current, 4 ungated. Stale is the normal state of a busy branch, so a rule that
  treats it as an incident would fire constantly and stop being read.
  Resolved (2026-10-14): documentation.md §7 owns the rule now. A later
  edit can leave a Reviewed stamp over unread text; check gate_drift for
  a spec or git log for any other gated document, ask rule 14's trigger
  (quoted) of each commit, and re-run where it says yes. Reviewed stands
  until the re-run starts. Gated on main, loops 15-17, capped; 10
  verified, all fixed. v2's CLAUDE.md trap is now a pointer, gated
  separately (docs/reviews/claude-md-loop-log.md, converged loop 2).
  **Layman:** A note was added telling future sessions how to spot a design document whose review has gone stale. An independent reader should check it, and decide whether it belongs in the standard rather than the notes file.
  Kind: doc.
  Source: in-session-2026-08-24, consequence of ONEUP-0127.

- ✅ [ONEUP-0129] **`tests/docs-check.py` never walks `docs/plans/`, so no plan has ever been checked.**
  Found 2026-08-25 while gating the ONEUP-0054 build plan. Every `docs(...)`
  call in the checker names the same set — `docs/standards`, `docs/reference`,
  `docs/design`, `docs/specs`. `docs/plans` appears in none of them, so every
  plan in the tree is unchecked: links, backticked paths, citations, quotations
  and table integrity alike.

  Nothing in the repo says the omission is deliberate. `documentation.md` and
  `files-and-naming.md` both list `docs/plans/` as a first-class document class
  beside the four that ARE walked, which is the argument that this is an
  oversight rather than a decision.

  Not blocking anything today. The ONEUP-0054 plan was checked by hand instead
  — doc_integrity for links and anchors, doc_citations for quotations, plus a
  by-hand resolve of every backticked path and every cited section number — and
  came back clean. That is exactly the manual substitute this item exists to
  remove.

  Worth deciding rather than assuming: adding `docs/plans` to the walk may fire
  on the older plans, which predate the current rules. Check what it reports
  before turning it on, and if the older four need work, that is a separate
  item from the one-word change to the checker.
  Resolved (2026-10-14): main 150cae7, merged to v2 83c0898. docs-check
  now runs its loop-tally and unfinished-marker checks over docs/plans/.
  The header check does not apply (plans are not in documentation.md §3's
  list) and §6a waits with specs on ONEUP-0065: the ONEUP-0057 plan holds
  eight pre-rule path:line citations. Two marker hits were prose saying
  "no TBD", now backticked. Landed on main under the user's grant,
  recorded in workflow.md §1.2.
  **Layman:** The script that checks our documents for broken links and wrong file paths skips the build-plan folder entirely, so nothing has ever checked those files.
  Kind: test.
  Source: in-session-2026-08-25.

- ✅ [ONEUP-0130] **Name the third binding that sends a documentation edit to `v2`.**
  docs/standards/workflow.md §9 says documentation goes to `main` unless a
  rule binds it to code that cannot, names two such rules — a marker change,
  and a docs-check-walked document that must NAME a file 2.0 creates — and
  closes with "a third would need naming here before it counted".

  A third case is already live and neither rule reaches it: a passage whose
  TRUTH depends on v2-only code state, without naming any v2-only path. The
  window's log constant is the example ONEUP-0054 stage 2 hits —
  files-and-naming.md Trap 1 and its §5.1 constants list both name `LOG_DIR`,
  which after the rename exists under that name only on `main`, and no
  both-branch wording is available. files-and-naming.md already diverges
  between the branches, so the practice exists and the standard does not
  describe it.

  Found by two of three cold lanes gating ONEUP-0054's stage-2 build plan.
  The plan routes those two passages to `v2` and says §9 does not cover it,
  rather than amending a standard from inside a build stage — amending §9 is
  a direction change and re-arms its own review gate (CLAUDE.md rule 14),
  which is this item.

  Decide whether the third binding is worth naming, or whether §9 should
  instead say it routes a CHANGE and is silent where one branch needs none.
  Resolved (2026-09-27, main 026b5cd, gated in loops 18-20): workflow.md
  §9 names the third binding. A passage whose truth depends on code only
  v2 has goes to each branch's own copy, main keeps what is true of
  main, and a merge of main into v2 keeps v2's side. The gate hit a calm
  cap (findings 4 → 4 → 2): eight fixed, two filed (non-atomic push on
  ONEUP-0186, and ONEUP-0213). NEXT under this rule: ONEUP-0133, 0193
  and 0194, plus the v2 half of ONEUP-0211, are corrections to v2's OWN
  copies of workflow.md §6 and testing.md §1 and land on v2 only. main's
  text is true of main.
  **Layman:** The rule that decides which branch a documentation fix goes to is missing a case we keep hitting, so write that case down.
  Kind: doc.
  Source: in-session-2026-08-25 (review-contract loop 4 on the ONEUP-0054 build plan).
  Lanes: docs.

- ✅ [ONEUP-0132] **Marker protocol §4.6 states the bare-zero withholding rule too widely.**
  §4.6 reads "The engine emits `CHECK` only when everything was
  readable *or* the count is greater than zero". That describes
  `emit_check`, which only the system and Flatpak arms use. The firmware
  arm calls `marker CHECK` directly and the run-wide `TOTAL` is emitted
  unconditionally, so both send a bare zero the rule says is withheld.
  Found by a cold lane during the ONEUP-0054 stage-3 plan gate and filed
  rather than fixed: the reference outranks both halves of the app
  (`CLAUDE.md` §4), so narrowing the rule changes what a window
  implementer builds and owes its own review-contract gate.
  Resolved (2026-10-01): §4.6 now scopes the withholding rule to a
  step's CHECK and says TOTAL is always emitted, with a preceding
  CHECK_UNKNOWN marking it a floor (main c332761, merged to v2). On v2
  the Bash firmware arm now goes through emit_check, so only TOTAL was
  an exception there; on main firmware was one too, but it has no
  unreadable case at all. Rule 14: an amendment recording existing code,
  exempt. Also corrected v2's Python firmware comment, which gave a
  false reason for not using emit_check (8b2c15d).
  **Layman:** The engine↔window contract says OneUp hides a "0 updates" answer when a source could not be read — but two of those markers are always sent, so the rule as written is wrong about them.
  Kind: doc-fix.
  Source: review-contract-2026-08-25 ONEUP-0054 stage-3 plan gate, lane 1.

- ✅ [ONEUP-0133] **workflow.md §6's gate table is missing its Package structure row.**
  local-CI.sh runs `step "Package structure (oneup/)"` between the GUI
  smoke test and the compile step, and §6's table has no row for it — so
  the table's own closing line, "Listed in the order local-CI.sh runs
  them, so the table can be read against the script", is false on v2.
  Found by two cold lanes reviewing ONEUP-0054's stage-4 plan, whose
  step 11 verify would have collided with it. Not repaired from inside a
  build stage: it is a standards edit with its own §9 branch decision.
  The gate arrived with ONEUP-0034 and the row never followed.
  Branch settled 2026-09-27 by ONEUP-0130's third binding (workflow.md
  §9): v2 only. main's §6 is true of main; fix v2's own copy, and keep
  v2's side when main is merged in. Fix with ONEUP-0193 and 0194 in one
  v2 commit.
  Resolved (2026-09-28): 3a3bbf2 on v2 — the Package structure row, in
  local-CI.sh order.
  **Layman:** One of the checks that runs before every push is not listed in the document that is supposed to list them all.
  Kind: doc-fix.
  Source: review-contract-2026-08-25 ONEUP-0054 stage 4 loop 2.

- ✅ [ONEUP-0134] **Spec §4.6's stage-4 row gives the wrong reason for excluding the --hold scenario.**
  §4.6 says the --hold scenario "falls through into a full run and so
  cannot pass before stage 5's run driver exists". Several of that family
  never reach a run at all: a hold nobody answers, a go-ahead left over
  from an earlier session, a tampered go-ahead, and the SIGKILLed engine
  of INV-7. The real barrier is the hold itself — start_held_engine waits
  for hold.state, which stage 4 never writes. A builder reading the run
  driver as the whole barrier would build the hold at stage 4 to turn
  those green. The plan now states the barrier correctly; the spec still
  does not, and editing it re-arms its own review gate.
  Resolved (2026-10-11, v2): §4.6's stage-4 row now names the
  hold itself as the barrier (start_held_engine waits for hold.state) and
  says several --hold scenarios never reach a run. main's copy of the spec
  has no such row (it is behind; ONEUP-0199), so v2 only. No gate: stage 4
  is built, so no conformer builds anything differently from the row.
  **Layman:** A note in the design says why one test cannot pass yet, and the reason it gives is not the real one.
  Kind: doc-fix.
  Source: review-contract-2026-08-25 ONEUP-0054 stage 4 loop 2.

- ✅ [ONEUP-0140] **Give the four remaining yamllint warnings a position: `document-start` x3 and `truthy` on `on:`.**
  Left standing deliberately rather than switched off. `document-start` wants a
  leading `---` on `FUNDING.yml`, `release.yml` and `.obs/workflows.yml`; the
  project has never adopted that convention. `truthy` fires on the workflow's
  `on:` key, which YAML 1.1 reads as a boolean and which the GitHub Actions
  schema requires spelled exactly that way — a genuine false positive, recorded
  in `.ants_review_falsepos.jsonl`. Nothing gates on either: `local-CI.sh` does
  not run yamllint.
  Resolved (2026-10-13): .yamllint now disables document-start (no file
  uses `---`) and sets truthy check-keys: false, so `on:` passes while a
  truthy value still warns. yamllint over every tracked YAML file: no
  findings. v2 only: main has no .yamllint.
  **Layman:** Four minor style warnings in the config files that nobody has decided about yet.
  Kind: chore.
  Source: check-code --tree 2026-08-31 (yamllint).

- ✅ [ONEUP-0141] **zizmor: `softprops/action-gh-release` duplicates functionality the runner already provides.**
  The `Attach AppImage to the release` step could use `gh release upload`
  directly, dropping a third-party dependency from the release path entirely —
  which also removes one of the three pins ONEUP-0137 just had to SHA-pin.
  Informational severity; not urgent. Worth weighing against
  `generate_release_notes: true`, which the action provides and a bare
  `gh release upload` does not.
  Progress (2026-10-13): ONEUP-0271 replaced generate_release_notes
  with body_path: release-notes.md, so the trade-off above is gone.
  `gh release create --notes-file release-notes.md` plus `gh release
  upload` would do the same job without the action.
  Decided (2026-10-14, user): stays on hold. The release step can only be
  tested by a real release, and 1.4.9 proved the current one works.
  2026-10-17, user: revisit at the first 2.0.x patch release. Still on
  hold until then.
  User confirmed 2026-11-11: the hold stands. Do it in the first 2.0.x
  patch release, the same one as ONEUP-0112's first signed release.
  Shipped 2026-11-25 in e77ff61, with ONEUP-0430's job split: the
  publish job uses the runner's gh (create, or edit and upload --clobber
  for a moved tag). The user's hold said the first patch release after
  2.0.0; 2.1.0 came first without it. First real run: the next tag.
  **Layman:** The release step uses a third-party action for something the built-in tooling can already do.
  Kind: chore.
  Source: check-code --tree 2026-08-31 (zizmor superfluous-actions, Informational).

- ✅ [ONEUP-0143] **`screenshots/` is missing from the audit exclusion set, so typos scans two PNG binaries.**
  145 of the audit run's 462 findings — 31% — came from `screenshots/oneup.png`
  and `oneup-light.png`. The default exclusion set names `static/images/` and not
  `screenshots/`, and the project has no `audit-config.json` of its own.
  A project config declaring the exclusion would drop about a third of the noise
  from every future run. Note the same set excludes `data/`, which here holds the
  desktop file, AppStream XML and icon rather than a data dump — so user-facing
  strings are currently NOT spell-checked. Both are one file to fix.
  Resolved (2026-10-13): the PNG half was fixed upstream, as check-code
  keeps binaries out by extension since 2026-09-01. The data/ half:
  .claude/audit/audit-config.json names .claude/audit/scope.txt, the
  default exclusion set minus data/, so the desktop entry and metainfo
  are spell-checked. typos on both today: clean. v2 only: audit tooling,
  not a defect in main's code.
  **Layman:** The spell-checker was reading the screenshot image files and reporting nonsense from inside them.
  Kind: chore.
  Source: check-code --tree 2026-08-31.

- ✅ [ONEUP-0155] **cache_bytes() walks the package cache on the GUI thread, once per progress marker.**
  `_tick_activity` is called from the 5-second timer AND from the PROGRESS handler
  on every marker carrying a byte field — potentially several times a second
  through a large download — and each call rglobs `/var/cache/zypp/packages` with a
  stat per entry, by then thousands of RPMs. That is an event-loop stall in the
  module whose stated job is stopping the app from looking hung. Cache the last
  weight with a monotonic stamp and re-weigh at most once per stall interval.
  Decided (2026-09-18, user): a fix, 1.4.6 + 2.0.0. The effect is the window
  freezing during a download, in main's updater.py and in v2's package alike.
  Resolved (2026-10-11, main e2812a6 + v2): the PROGRESS handler
  redraws with reweigh=False and reuses the growth the last 5 s timer tick
  measured; only the tick weighs the cache. Not "once per stall interval":
  in the prefetch phase the cache weight is the only figure shown, and 45 s
  between updates would look like the stall it rules out. Red first on both
  branches (ten markers, ten weighs); green main 410/0, v2 671/0.
  **Layman:** The window can stutter during a big download because it keeps re-measuring a folder.
  Kind: perf.
  Source: review-code 2026-08-31, lane gui-run.

- ✅ [ONEUP-0160] **bump.py writes an unescaped % into the RPM %changelog, and cannot detect a downgrade.**
  Two independent defects in the release path, neither caught locally because
  nothing in this repository builds the RPM. `%` is the spec-file macro sigil and
  the escape is `%%`; CHANGELOG.md has already shipped bullets containing a bare
  `%`, so this lands at OBS build time — the unattended half. Separately there is no
  monotonicity check: `./bump.py 1.3.0` on 1.4.5 succeeds, all six sites agree and
  the lockstep gate passes, leaving the AppStream releases list and the CHANGELOG
  out of newest-first order and every existing user never offered an update again,
  since the in-app check reads APP_VERSION.
  Resolved (2026-10-11, main f240af6, v2 f5e24e6): bump.py writes release
  notes into the RPM %changelog with '%' escaped as '%%', and refuses any
  version not above the current APP_VERSION before touching a file.
  rpmspec -P showed the premise: a bare "%{name}" note came out "oneup".
  bump-test.py red 12/5, green 17/0 on both branches.
  **Layman:** A percent sign in a release note can break the package build, and nothing stops a version going backwards.
  Kind: fix.
  Source: review-code 2026-08-31, lane tooling.

- ✅ [ONEUP-0161] **local-CI's lockstep gate passes vacuously when grep has no -P, and two gates report ok on an empty result.**
  `local-CI.sh` reads the six version sites with `grep -oP`. Without PCRE support
  all six variables are empty, all six compare equal, and the gate prints
  `ok "all six version sites = "` — a green tick on the check every other version
  guarantee in the project rests on, which workflow.md §6's own design point
  forbids. The INV-5 colour-literal gate has the same shape: it reports ok whenever
  its hit list is empty, which is true both for "no violations" and for "the glob
  matched nothing". Assert the inputs are non-empty before comparing.
  Resolved (2026-10-11, main 12fa8c8, v2 f5e24e6 + the INV-5 commit): the
  lockstep gate names any site it read as empty and fails before comparing
  (red: a grep lacking -P printed a green tick over seven empty reads).
  The INV-5 colour gate (v2 only) now fails unless its glob found files and
  awk exited 0 (red: run with no oneup/gui/, awk could not open the file
  and the gate said ok).
  **Layman:** A safety check can report a green tick while having checked nothing.
  Kind: fix.
  Source: review-code 2026-08-31, lane tooling.

- ✅ [ONEUP-0175] **REFRESH_TIMEOUT reaches a privileged argv unvalidated, and the file says so.**
  `oneup/engine/privilege.py:58` takes `ONEUP_REFRESH_TIMEOUT` straight from the
  environment; the comment above concedes it is "pinned to digits where it reaches
  the sudoers rule rather than trusted here". The digit pin exists at
  `actions.py:68` on the GRANT path only, so the run path issues
  `sudo timeout <unvalidated> zypper ...` unchecked. security.md §4 admits no such
  exception. Not exploitable — argv form, no shell, and `timeout` rejects a
  non-numeric duration — but the same file validates the UNPRIVILEGED
  KEEPALIVE_SECONDS twelve lines later, which is the asymmetry §5.2 warns about.
  The shell engine has the same shape at `update_system.sh:817`, where a
  non-numeric keep-alive interval makes the watcher busy-spin for the whole run.
  If the deviation is deliberate, §4 needs the carve-out written down — that half
  is review-contract's.
  Progress 2026-09-18 (4b1e694): the keep-alive half is fixed. The Bash engine
  now checks ONEUP_KEEPALIVE_SECONDS where it reads it, as Python already did; a
  two-second run went from 1231 validations to 1. The REFRESH_TIMEOUT half was
  NOT changed, on purpose. docs/specs/ONEUP-0092-passwordless-gaps.md §6 decides
  that a non-numeric budget refuses at grant time and fails the refresh at run
  time, and falling back to the default would break that. What remains is the
  finding's own second half: security.md §4 does not write that exception down.
  That is a standard edit, so it goes through review-contract.
  Decided (2026-09-18, user): write the exception down. security.md §4 gains
  a sentence naming the refresh budget as the one value ONEUP-0092 §6
  deliberately leaves unchecked on the run path, and why it is safe. No code
  change. The standard edit goes through review-contract.
  Resolved (2026-09-27, 00007fd): security.md §4.7 now records the
  refresh budget as the one value deliberately left unchecked on the run
  path. It says why that is safe (argv form; `timeout` exits 125 on a
  non-numeric or option-shaped duration, checked by running both) and
  where the digit pin does apply (`auth_cmnds`). No code change, as
  decided. No review-contract gate: the amendment only records shipped,
  verified code (ONEUP-0092 §6), which is rule 14's exception.
  **Layman:** A setting read from the environment is passed to a root command without being checked.
  Kind: security.
  Source: review-code 2026-08-31, lane engine-privilege.

- ✅ [ONEUP-0183] **Text formats, default buttons and dialog lifetimes across the window layer.**
  Five small classes, grouped because each is a one-line fix in the same layer.
  Labels fed by the engine keep Qt's AutoText, so text containing a known HTML tag
  renders as rich text — `window.py:383`, `:398`, `:501`, `task_row.py:52`, `:108`
  and `banners.py:75`, where repository names and URLs reach it; `task_row.py:92`
  already sets PlainText for the same class of value. The reboot and
  restart-services confirmations (`banners.py:222`, `:258`) set no default button,
  so Enter activates Qt's automatic choice on a dialog that reboots the machine —
  three sibling dialogs set it deliberately. `run.py:228` never deleteLater's its
  QProcess and omits the final-buffer flush, so a SIZE marker without a trailing
  newline yields an unearned "Nothing to download". `repos.py:255`,
  `rollback.py:147` and `auth.py:156` connect only `finished`, so a missing pkexec
  leaves the button disabled forever with nothing said. And `window.py:607` reads
  the log then checks the pid, so a run finishing in that gap records a false
  failure.
  Decided (2026-09-18, user): a fix, 1.4.6 + 2.0.0. Its contents are defects,
  most of them in main's updater.py (e.g. no default button on the reboot
  confirmation).
  Progress (2026-09-25): ONEUP-0157 moved the rollback onto a
  QProcess that connects only `finished`, like repos.py, so the
  missing-pkexec case here now covers rollback.py's rollback too.
  Seen in both window suites: after "Passed", callbacks such as
  _on_size_finished and _on_auth_status_finished run on a QProcess
  or button already deleted ("Internal C++ object ... already
  deleted"). The exit code stays 0; it is the same lifetime class.
  Resolved (2026-10-11): all five defects were live on both branches.
  main 545f6df, v2 c877acc (merge fc3b314). Engine-fed labels are now
  PlainText; the reboot and restart-services questions default to No;
  the size probe reads a final unterminated line and is deleteLater'd;
  repos, rollback and auth handle FailedToStart (button back, message
  shown); _poll_attached_run probes the pid before reading the log.
  Red then green on both suites (main 414/14 -> 428/0, v2 687/16 ->
  703/0). The "already deleted after Passed" note no longer reproduces
  (ONEUP-0204). Ships in 1.4.6 and 2.0.0.
  **Layman:** A set of small window defects: text that could render as markup, dialogs where Enter picks the wrong button, and objects that are never released.
  Kind: chore.
  Source: review-code 2026-08-31, lanes gui-window, gui-run, gui-services.

- ✅ [ONEUP-0186] **Release-script and gate defects below the ones already filed.**
  `release.sh:27` checks the clean-tree precondition, then runs the full local CI
  and an unbounded interactive prompt before `git add -A` — so anything created by
  the suites or edited while the prompt waits is swept into the release commit,
  which workflow.md §8 says the precondition makes safe. `release.sh:77` prints
  "Released" and exits 0 even when the whole OBS block failed. `release.sh:60`
  leaves the checkout behind if interrupted, and `rm -rf "$work"` is unguarded
  against an empty variable. `bump.py:92` inserts the CHANGELOG link before the
  first line anywhere starting `[` plus a digit, unanchored. `bump.py:31` truncates
  before writing, nine times across five files, so an interruption can leave
  `CHANGELOG.md` or `oneup/__init__.py` empty. And both scripts read one flag only,
  so `./local-CI.sh --docs --full` silently ignores the second.
  Added 2026-09-27 (review-contract loop 19 on workflow.md, both lanes):
  release.sh pushes with `git push origin main "v$ver"`, which is not
  atomic. If the remote rejects main, the tag can still land and
  release.yml then publishes it. workflow.md §8's failed-push undo (tag
  -d, reset HEAD~1, checkout, re-run) is only right when nothing reached
  the remote. Fix in the script: `git push --atomic origin main
  "v$ver"`, which makes §8's recovery true as written. Code, so filed
  here rather than fixed by the doc review.
  Resolved (2026-10-11, main 750112b, v2 875140b): release.sh commits the
  five version files by name and refuses any other change; pushes
  --atomic; a failed OBS step ends "OBS was NOT updated", exit 3; the OBS
  checkout is removed by a guarded EXIT trap; every option is read. A
  successful --no-obs release used to exit 1 (last line `$do_obs && echo`);
  fixed too. bump.py anchors the release link to the first version link
  and writes each file via a temporary renamed over it, keeping its mode.
  local-CI.sh reads every option and refuses --docs --full. Proved by
  running old and new release.sh in a throwaway clone with a local remote
  and fake osc. Follow-up: ONEUP-0255.
  **Layman:** Smaller problems in the release scripts that can let a bad release through quietly.
  Kind: fix.
  Source: review-code 2026-08-31, lane tooling.

- ✅ [ONEUP-0187] **Nine document claims the review found false against the code they describe.**
  Reported by lanes and judged document-side, so they are for review-contract or a
  docs pass rather than a code fix. `workflow.md` §6's gate table has no row for
  Package structure or the INV-5 gate while claiming to list them in run order;
  §6 and §7 say `release.yml` runs three suites and it runs five, which also makes
  "every gate other than the three test suites has never run in GitHub CI" false;
  the Lint row's label differs from the script's own; "three of the eight gates"
  against ten. `files-and-naming.md` §6 says six `edit()` calls (there are nine),
  still says the lockstep gate greps `updater.py` by name (it greps
  `oneup/__init__.py`), and still says the spec installs two source files by name.
  `ONEUP-0034` §4.2 pins `LOG_DIR` to `paths.py` where the code has
  `STATE_LOG_DIR`, leaves `HOLD_STATE`/`GO_REQUEST` unplaced, and pins `_app_icon`
  to `app.py` where it lives in `theme.py`. `security.md` still cites `updater.py`
  for `_ALIAS_RE`, `Updater.rollback` and `Updater.restart_services`.
  `marker-protocol.md` §2 says `_on_size_output` reads SIZE only; it also handles
  HINT and appends non-marker lines.
  Resolved (2026-10-11): main 2a9e0c6 fixes the three claims false on
  main (workflow.md skip-gate count, files-and-naming.md edit() count,
  marker-protocol.md §2 size reader). v2 4978ecc fixes those plus
  security.md's updater.py/Updater.* citations and records the later
  paths.py renames in ONEUP-0034 §12; merged 3ff605a. Already fixed on
  v2 before this item: the gate table, release.yml suite list, Lint
  row, lockstep and RPM-spec sentences. Main's updater.py wording is
  true for main and was left alone.
  **Layman:** Nine places where a document describes the code inaccurately.
  Kind: doc-fix.
  Source: review-code 2026-08-31, lanes tooling, gui-services, gui-run, engine-protocol.

- ✅ [ONEUP-0193] **workflow.md §6 says release.yml runs the three test suites "and nothing else", and it runs more.**
  Found while building the stage-6 review packet. §6's closing block reads
  "release.yml runs the three test suites and the AppImage build — and nothing
  else", and the workflow also runs the bump.py functional test and the package
  structure check. The sentence after it enumerates the gates it says have never
  run in GitHub CI and correctly omits bump.py, so the two disagree with each
  other as well as with the workflow.

  Adjacent to ONEUP-0133 (the same table has no row for the package structure
  gate) but not the same defect: that one is a missing row, this is a false
  claim about the workflow. Left unfixed deliberately — ONEUP-0054 stage 6
  step 6 edits this table, and an orthogonal repair in that commit is what
  coding.md §1.7 forbids.
  Branch settled 2026-09-27 by ONEUP-0130's third binding: v2 only.
  main's release.yml really does run three suites and nothing else. Fix
  together with ONEUP-0133 and 0194.
  Resolved (2026-09-28): 3a3bbf2 on v2 — §6 names the six test gates
  release.yml runs; §7 and coding.md stopped saying three.
  **Layman:** A rule about our automated build checks says it runs three things; it actually runs five.
  Kind: doc-fix.
  Source: in-session-2026-09-02 (ONEUP-0054 stage 6 gate, packet build).

- ✅ [ONEUP-0194] **testing.md §1 says the suite is three programmes and names three; five ship.**
  §1 opens "Three programmes, each runnable on its own" and its table names
  run-tests.sh, gui-smoke.py and bump-test.py. The tree also ships
  parsers-test.py (added by ONEUP-0054 stage 4, gated by local-CI.sh and run by
  release.yml) and imports-test.py. The same paragraph's second claim — that all
  three are "the *only* gates GitHub CI also runs on a `v*` tag" — is wrong for
  the same reason, and is the twin of ONEUP-0193 in workflow.md §6.

  Found by a cold lane's open question during ONEUP-0054 stage 6's gate. Left
  unfixed deliberately: stage 6 step 7 adds its own row to this table, and
  repairing the two pre-existing omissions in that commit is the orthogonal edit
  coding.md §1.7 forbids. Whoever closes this should fix ONEUP-0193 with it —
  one wrong belief about release.yml, stated in two standards.
  Branch settled 2026-09-27 by ONEUP-0130's third binding: v2 only. main
  ships three suites, so testing.md §1 is true on main. Correct v2's
  copy together with ONEUP-0133 and 0193.
  Resolved (2026-09-28): 3a3bbf2 on v2 — parser and package-structure
  rows added; the incomplete-table note removed.
  **Layman:** A rule says our test suite has three parts and lists them; there are five.
  Kind: doc-fix.
  Source: in-session-2026-09-02 (ONEUP-0054 stage 6 gate, loop 2).

- ✅ [ONEUP-0196] **Decide whether the grandchild-holds-the-pipe trap belongs in CLAUDE.md §6.**
  The trap: killing only the bounded child left a GRANDCHILD holding our read
  end, so the wait after the kill blocked on a pipe nobody would close and the
  "bounded" call never returned. proc._run_bounded therefore gives a bounded
  child its own session and kills the GROUP on expiry. It cost a real bug during
  ONEUP-0054 stage 5.

  It IS recorded — on proc._run_bounded, in commit 7a19ad0's body, and in
  ONEUP-0054's roadmap note. What is undecided is whether it also belongs in
  CLAUDE.md §6, which is where traps that each cost a real bug live. Two reasons
  it was not added at the time: stage 5 step 12 scoped its documentation to the
  spec amendment and stale docstrings, and CLAUDE.md is a rule-14 gated
  document, so adding a trap is not a free edit.

  Needs the user, not a session. Filed as considered rather than planned so it
  is a decision on the record instead of a paragraph re-typed into every
  handoff — which is how it has travelled for three sessions.
  Decided (2026-09-18, user): add it to CLAUDE.md §6. It cost a real bug, which
  is the list's entry test. CLAUDE.md is rule-14 gated, so the new trap goes
  through review-contract before it lands.
  Resolved (2026-10-14): v2 75f4868. The trap is in
  .claude/rules/engine-traps.md with its headline in CLAUDE.md §6:
  bound an unprivileged child by killing its process group. Review
  narrowed it: a background helper takes a group, never a session
  (security.md §2.4), and a privileged call uses sudo timeout. Gate
  converged in loop 2 (docs/reviews/engine-traps-loop-log.md).
  **Layman:** A hard-won lesson about killing background jobs is written in the code but not in the list of traps; someone should decide whether it belongs there.
  Kind: doc.
  Source: carried in session handoffs since 2026-08-31; filed 2026-09-02 to stop the prose relay.

- ✅ [ONEUP-0199] **Reconcile ONEUP-0054's spec between main and v2 — main's copy is behind.**
  Found while building the stage-7 review packet. `docs/specs/ONEUP-0054-python-engine.md` differs between the branches, and `v2` holds the newer text: §4.6's rows 1, 2, 4 and 5 each carry detail `main`'s copy lacks (the named call sites at stage 1, the window's `STATE_LOG_DIR` rename and the four unpinned exit codes at stage 2, the `--hold` exception at stage 4, the two structural checks at stage 5). §4.6 row 7 and the whole of §4.7 are byte-identical on both, so stage 7's own gate was unaffected.

  Why it matters: the plan's stage 8 amends the spec on `main` and merges, which assumes the two are in step. They are not, so an amendment written against `main`'s text can be written against a passage `v2` has already replaced. A session reading the spec on `main` to learn what stage 7 owes reads an older contract with nothing saying so.

  Decide which branch is authoritative for this spec and make the other match, before stage 8 amends it.
  Decided (2026-09-18, user): v2's copy is authoritative. Copy it whole onto
  main, as stage 1 did for §4.4. A catch-up to already-gated text, so it does
  not re-arm rule 14. Do this before stage 8 amends the spec.
  Resolved (2026-10-11): v2's docs/specs/ONEUP-0054-python-engine.md
  copied whole onto main per the user's 2026-09-18 decision, then merged;
  the file is byte-identical on both branches. No gate: catch-up to gated
  text.
  **Layman:** Two branches hold different versions of the same design document, so a session reading it on the wrong branch builds from stale instructions.
  Kind: doc-fix.
  Source: in-session-2026-09-03 (ONEUP-0054 stage 7 plan gate, Phase 1b).

- ✅ [ONEUP-0211] **files-and-naming.md §5.1 claims every environment override, and misses four.**
  §5.1 opens "Every environment override that exists". Diffed 2026-09-27
  against the env reads in both engines and the window. Missing on both
  branches: ONEUP_STOP_POLL_SECONDS (update_system.sh; oneup/engine/steps.py
  on v2), ONEUP_INSTANCE_NAME (updater.py on main, oneup/gui/tray.py on v2),
  and ONEUP_INHIBITED, the re-exec guard, which the prose neither lists nor
  carves out. Missing on v2 only: ONEUP_FLATPAK_TIMEOUT (oneup/engine/steps.py)
  and XDG_STATE_HOME, which moves every state-path default (ONEUP-0059).
  The doc names nothing the code lacks. The main-branch rows land on main;
  the two v2-only rows land with the v2 copy (workflow.md §9).
  Resolved (2026-09-28): main half 6daf0ed (ONEUP_STOP_POLL_SECONDS,
  ONEUP_INSTANCE_NAME rows; ONEUP_INHIBITED carve-out); v2 half 3a3bbf2
  (ONEUP_FLATPAK_TIMEOUT, XDG_STATE_HOME).
  **Layman:** The list of settings you can change through the environment says it is complete, and it leaves some out.
  Kind: doc-fix.
  Source: in-session-2026-09-27 (CFG-0562 sizing for claude-config).

- ✅ [ONEUP-0212] **ONEUP-0064's loop-5 review row was glued onto the loop-6 row and vanished from the table.**
  Commit b36691f added the loop-6 row by replacing the loop-5 row's
  "| 5 | 2026-08-13 |" prefix instead of inserting a line, so both rows
  shared one line: six cells under a four-cell header, and a Markdown
  renderer drops the extra two. tests/docs-check.py did not notice; the
  machine-wide check-doc.py structure check did. Repaired 2026-09-27 on
  main by restoring the loop-5 row byte-identical to its landed text from
  b36691f^, which restores a landed row rather than editing one.
  **Layman:** One entry in a review history table had been accidentally merged into its neighbour, so it never showed up; it is back.
  Kind: doc-fix.
  Source: in-session-2026-09-27 (check-doc.py run for claude-config, CFG-0493).

- ✅ [ONEUP-0213] **workflow.md never defines a "test gate", so nobody can tell which new checks release.yml must also run.**
  §6.1 step 3 says "If it is a *test* gate, add it to
  `.github/workflows/release.yml` as well", and §10's trap repeats it, but
  neither says what a test gate is. §6 implies "the three test suites",
  yet tests/docs-check.py also lives under tests/ and stays local-only, and
  v2's "Engine differential (v1 vs v2)" gate is local-only on purpose
  (ONEUP-0195). A conformer adding a check under tests/ cannot tell
  whether they breached the rule, and What checks this says nothing does.
  Suggested fix from the lane: "a program that asserts on OneUp's
  behaviour (the suites in testing.md §1); a check on documents, packaging
  or versions is not one". Do not re-review; fold in directly. A standard
  edit, so its own gate decides whether it re-arms.
  Resolved (2026-10-11): on main, merged into v2. §6.1 step 3 defines a
  test gate as a suite testing.md §1 lists; checks that documents,
  packaging metadata or version sites are well-formed or agree are not
  one. The differential gate the item cited was retired by ONEUP-0072.
  **Layman:** A rule says some checks must also run on the release build, but never says which kind, so it can't be followed reliably.
  Kind: doc-fix.
  Source: review-contract loop 20 on workflow.md, 2026-09-27 (filed at the cap).

- ✅ [ONEUP-0214] **The progress bar's text is unreadable where it sits on the filled part.**
  Reported by the Hub website session from the published dark screenshot.
  Measured against build_theme's QSS on main (updater.py) and v2
  (oneup/gui/theme.py); the rule is identical on both branches.
  The label colour is $status, over the chunk's $accent gradient,
  which runs #4aa3ff to #22d3ee.

  Dark ($status #c3ccd9): 1.63:1 on #4aa3ff, 1.12:1 on #22d3ee.
  Light ($status #3a424d): 3.86:1 on #4aa3ff, 5.62:1 on #22d3ee.
  WCAG AA for body text is 4.5:1, so both themes fail on the blue
  end. The light theme only fails there, which is why it looks fine.

  Not a plain colour swap: the centred label straddles the chunk and
  the unfilled track ($progbg). In dark, a dark label that clears the
  chunk (#0c0f13: 7.29:1 and 10.63:1) is 1.0:1 on the #0c0f13 track.
  Options: a text colour that clears both surfaces, a darker chunk,
  or drawing the label outside the bar. Measure every option against
  the chunk ends and the track, in both themes and high contrast.
  Fix on main first, then merge to v2.
  Decided (user, 2026-09-28): two-tone label. Paint the text
  clipped to the chunk in near-black (#0c0f13: 7.29:1 and 10.63:1 on
  the gradient ends) and the rest in the theme's $status colour
  (dark #c3ccd9 on track #0c0f13: 11.85:1; light #3a424d on #dfe4ea:
  7.95:1). No single colour can pass on both surfaces in dark: it
  would need luminance >= 0.197 and <= 0.039 at once. Look and
  layout unchanged, so the published screenshots stay valid.
  High contrast uses its own chunk/track rule; measure it too.
  Resolved (2026-10-08): main 67a4613 — TwoToneBar draws the bar with no
  text and paints the caption twice, clipped per surface: #0c0f13 on the
  fill, $status on the track; high contrast uses $card on the fill and
  $text on the track (it was white on white there too). Inks arrive as
  qproperty- values like ToggleSwitch's; right-to-left handled. Red
  first: gui-smoke 399/1, then 400/0; main local-CI green. v2 merge
  2563a5b changes nothing: v2 already moved the caption under the bar
  (ONEUP-0163), so the two-tone code, its test and the 1.4.6 changelog
  wording stay on main.
  **Layman:** The words on the progress bar, like "Check complete", are pale grey on bright blue and cyan in the dark theme, so they are very hard to read.
  Kind: accessibility.
  Source: hub-website-session-2026-09-28.
  Lanes: gui, theme.

- ✅ [ONEUP-0216] **The pre-push hook scans for secrets and gates the pushed commits, not the working tree.**
  ~/.claude/standards/local-gate.md §2.1 (2026-09-28): a project's own
  pre-push must (1) scan the pushed commits for secrets and (2) gate the
  pushed commits, never the working tree (§5). githooks/pre-push did
  neither: tools/ci-gate reported NO SECRET SCAN, and the hook ran
  local-CI.sh over whatever was on disk, so an uncommitted fix could turn
  a push green, and pushing the other branch gated the checked-out one.
  User decisions 2026-10-01: keep OneUp's own hook rather than hand off to
  the shared one (a clone on another machine keeps its gate), and land it
  on both branches as a granted freeze exception (workflow.md §1.2).
  Resolved (2026-10-01): main e93ab6f (hook + workflow.md §1.2
  fourth exception, §6, What-checks-this row), merged to v2; v2 test
  1de29b2 + 28f4347. Red run: pre-fix v2 worktree, 9 of 10 scenario
  checks fail on their assertions. Q3 mutation probe: 5 of 5 single
  routes killed; the two new-branch guards back each other up and die
  together. Not covered by the suite: the in-place-versus-worktree choice
  sits behind the test seam (verified by hand). ci-gate: OneUp OK, no
  NO SECRET SCAN. No CHANGELOG entry: nothing user-facing changed.
  **Layman:** Before anything leaves the machine, the push check now looks for leaked passwords and keys, and tests exactly what is being sent.
  Kind: security.
  Source: session-message-claude-config-2026-09-28.

- ✅ [ONEUP-0222] **The firmware step trusts fwupd's cached answer offline, and fwupdmgr may prompt invisibly.**
  Two residuals the ONEUP-0166 fix did not introduce, found by a cold
  read. Both engines, unverified on this machine.

  1. Stale answer offline. The run does `fwupdmgr refresh || true`,
  then trusts `get-updates`. If refresh fails, get-updates can still
  exit 2 off cached metadata, so the step reports "up to date" though
  nothing was asked today. Same shape as ONEUP-0166. Suggested: keep
  refresh's status, and when it failed say "up to date as of the last
  check" (or warn) rather than a plain "up to date".

  2. Hidden prompt. `get-updates` runs with stdin attached and output
  sent to /dev/null. fwupdmgr can prompt (metadata age, unreported
  report upload) when stdin is a terminal, which would hang a terminal
  run invisibly. GUI runs use QProcess, so stdin is not a terminal
  there. Suggested: `</dev/null`, or the --no-metadata-check /
  --no-unreported-check flags; check which flags 2.1.x honours first.
  Resolved (2026-10-11): 72b2028 on main, merged (34becaf), 52134dc on
  v2. Every fwupdmgr call reads /dev/null, in both engines and in --check.
  A failed refresh with get-updates at 2 now reports "up to date as of the
  last check" with a hint to check the connection (main: English HINT;
  v2: hint code firmware-list-stale). Proven red then green on both suites.
  **Layman:** With no internet, OneUp can still say your firmware is current using an old copy of the firmware list, and in a terminal run the firmware tool might wait for an answer nobody can see.
  Kind: fix.
  Source: cold read by the Pressless session, 2026-10-01, of the ONEUP-0166 main backport.

- ✅ [ONEUP-0223] **"Show download size" says "nothing to fetch" when some of the update is already downloaded.**
  zypper prints its download size in two shapes (src/Summary.cc,
  since commit 8feea47f, 2024-07; present in 1.14.101 here). With
  nothing cached it is one line:
      Package download size:   99.2 MiB
  With anything cached it is a header plus a table, and the header has
  no number:
      Package download size:
                      |     105.7 MiB  overall package size
            99.2 MiB  |  -    6.4 MiB  already in cache
  Both of OneUp's parsers expect a number on the header line: the --size
  sed and progress_filter in update_system.sh (main and v2), and
  _SIZE_TEXT / _SIZE_BYTES in oneup/engine/parsers.py (v2). So on a
  partly cached update, --size finds no size, takes the "zypper ran fine
  and reported no size" branch, and emits SIZE system|0 B: a confident
  zero, the class testing.md §5 exists to stop. The download pass gets
  want=0, so the window shows no "of N" total. The figure to read is
  the table's first column, the bytes still to fetch, which is also
  what the window measures.
  Resolved (2026-10-01): main d0a9599 (both shell parsers, two
  run-tests.sh scenarios, a marker-protocol.md §4.3 bullet, CHANGELOG),
  merged to v2 at 3e8520e, plus v2's Python parsers in the next commit.
  Red then green in both engines; local-CI green on both branches, the
  differential test included.
  **Layman:** If part of an update is already downloaded, OneUp can wrongly say there is nothing left to download, and its progress line shows no total.
  Kind: fix.
  Source: in-session-2026-10-01, found while checking ONEUP-0093's premise against zypper's source.

- ✅ [ONEUP-0224] **The window suite opens a real password dialog on the desktop every time it runs.**
  tests/gui-smoke.py sandboxes HOME, XDG dirs and PATH, but not sudo. The
  download-size scenario emits size_requested, request_size launches the
  real engine with --size, sudo_init runs `sudo -A -v`, and the user's
  ksshaskpass opens "System Updater: authenticate to update the system".
  Nothing waits on it, so the suite still passes, and the dialog (or an
  orphaned sudo under systemd --user) stays open. Measured 2026-10-01:
  eight such dialogs were open at once, all traced to gui-smoke runs
  from local-CI and pre-push gates (main --size, v2 --size --hold).
  Typing a password would have run `zypper dup --dry-run` as root from a
  test. Against testing.md §2 and CLAUDE.md §6's "a test must never
  depend on, or damage, the machine". Fix: a mock sudo first on the
  suite's PATH that logs and refuses, plus a check that the size probe
  reached it. A tests-only fix on main, granted by the user 2026-10-01.
  Resolved (2026-10-01): main b6469fb, v2 e1a8dfd. A mock sudo first on
  the window suite's PATH (logs and refuses), plus a check that the size
  probe reached it. Recorded as workflow.md §1.2's fifth exception. The
  eight leftover dialogs were closed by hand. Three suite runs hung
  earlier the same day; the cause is unconfirmed, and four runs and two
  gates since were clean.
  **Layman:** Running OneUp's window tests (including before every push) popped up a real "authenticate to update the system" password box, which stayed open until someone closed it.
  Kind: fix.
  Source: in-session-2026-10-01, found while running gui-smoke for ONEUP-0204.

- ✅ [ONEUP-0226] **The leftover-package parser reads zypper's table heading as a package called "Name".**
  `zypper packages --unneeded` / `--orphaned` print `Loading repository data...` and
  `Reading installed packages...` on stdout before the table, so skipping two lines
  lands on the header row, whose third field is "Name" and passes ONEUP-0171's
  name-shape check. Seen in the log of the 2026-10-02 07:33 run: "Removing 2
  leftover dependency package(s): - Name - libschroedinger-1_0-0", then
  `@@STEP_END@@|orphans|fail|removal failed` although libschroedinger was removed.
  The same parse makes the "no active repository" count one too high on every run
  (12 shown, 11 real that day). Sites: the `NR>2` awk filters for UNNEEDED and
  ORPHAN_COUNT in update_system.sh (also on main), and `_package_column`'s
  `splitlines()[2:]` in oneup/engine/steps.py. Fix: take rows only after the
  `---+` separator line. The suite's mocks print the header as line 1, which is
  why nothing caught it; the regression test replays zypper's real output.
  User 2026-10-02: jump this ahead of the oldest-first order.
  Resolved 2026-10-02: both engines read the table from its `---+---` line
  (main 05658ea; Python engine on v2). Regression scenario "the orphans step
  reads zypper's real table, progress lines and all", red then green against
  both engines; it also covers the off-by-one "no active repository" count.
  **Layman:** When there are leftover packages, OneUp tries to remove one called "Name", then marks the step failed although the real removal worked.
  Kind: fix.
  Source: update-log review 2026-10-02.

- ✅ [ONEUP-0227] **A solver failure ("Problem: ... cannot be provided") gets no hint.**
  Three runs (2026-09-22 20:31 and 20:37, 2026-09-23 08:08) failed on a ROCm
  third-party conflict: "Problem: 1: the installed libhipfft0-... requires
  'libamdhip64.so.6()(64bit)', but this requirement cannot be provided". No
  @@HINT@@ was emitted, because the classifier matches only
  `conflict|nothing provides|not installable` — in update_system.sh and in
  oneup/engine/steps.py. Add zypper's solver wording (`cannot be provided`,
  `^Problem:`, `does not belong to a distupgrade repository`) to both, and check
  the same list in the repo-retry exclusion near the top of the system step, which
  shares the pattern.
  Resolved (2026-10-02): main c79485c, v2 1a5d884 (Python port). The
  classifier and the download-recovery exclusion now also match cannot
  be provided, ^Problem: [0-9] and does not belong to a distupgrade
  repository, read off the real logs; the existing conflict hint is
  given. Red on main 332/3, green 335/0; v2 399/0. Ships with 1.4.6.
  **Layman:** When an update stops on a package conflict, OneUp doesn't explain it or suggest what to do.
  Kind: fix.
  Source: update-log review 2026-10-02.

- ✅ [ONEUP-0228] **"Kept the already-downloaded packages" is claimed when nothing was downloaded.**
  The cache step skips cleaning whenever the system step failed (ONEUP-0086/0087)
  and emits that hint. Two runs (2026-09-22 20:31, 2026-09-23 08:08) failed in
  dependency solving, before any download, and still showed it. User 2026-10-02:
  keep the cache and show the message only when the download had actually begun;
  otherwise clean as normal and say nothing about it. Sites: the cache step's
  `RESULT[system] == fail` branch in update_system.sh and `run_cache` in
  oneup/engine/steps.py.
  Resolved (2026-10-02): main c79485c, v2 1a5d884. The system step
  records whether any Retrieving:/Preloading: line appeared (first
  attempt included) before deleting its logs; the cache is kept, and the
  kept message shown, only then. Two older scenarios pinned the old rule
  incidentally and were adjusted with comments. Ships with 1.4.6.
  **Layman:** After a failed update OneUp says it kept downloaded packages for a retry, even when nothing had been downloaded.
  Kind: fix.
  Source: update-log review 2026-10-02.

- ✅ [ONEUP-0229] **Restarting services gives no feedback on whether it worked.**
  Reported by the user 2026-10-02. The "Restart services" banner button
  (`restart_services`; updater.py on main, oneup/gui/banners.py on v2) shows no
  result. User's choice 2026-10-02: a short message box when it finishes —
  success, or failure with the reason — closed with OK.
  Resolved (2026-10-02): main 099df65, v2 1a5d884 (banners.py). The
  restart runs attached and a box reports success, or the reason: pkexec
  126 (prompt closed), 127 (refused), else the command's own output; the
  banner returns on failure. The red run launched one real pkexec prompt
  for ~10 s (old code path outside the new stub); killed unanswered.
  Ships with 1.4.6.
  **Layman:** After clicking "Restart services" you aren't told whether the services restarted or not.
  Kind: fix.
  Source: user-request-2026-10-02.

- ✅ [ONEUP-0231] **A run launched from a terminal loses its credential after five minutes, and the next password-needing call waits five minutes on a prompt nobody sees.**
  Measured on the ONEUP-0054 stage-8 run (2026-10-02, v2 engine,
  launched from Konsole). The journal shows two `pam_unix(sudo:auth):
  conversation failed` lines exactly 300 s after the cache step's two
  `sudo du -sB1 /var/cache/zypp` calls began, and Konsole shows two
  "OneUp needs administrator rights ... Password:" prompts.
  Cause: the keep-alive starts in its own SESSION (`start_new_session`
  in privilege.py, `setsid` in update_system.sh), so it has no
  controlling terminal. With a terminal, sudo keys the cached credential
  to the tty; the keep-alive's `sudo -n -v` refreshes a different record,
  so the tty one expires after sudo's 5-minute timeout. Calls covered by
  the NOPASSWD drop-in never notice; the first that needs the credential
  prompts on the tty. This morning's desktop-launched run (no tty) ran
  the same `du` 10 minutes in without a prompt.
  Both engines share the shape, so the fix lands on main first.
  Likely fix: own process GROUP, not own session (Python
  `process_group=0`), so the group kill still works and the tty stays.
  Order agreed with the user 2026-10-02: this fix first (main, then
  merge to v2), then ONEUP-0054 stage 9, then ONEUP-0232 and the rest of
  the fix list. Bash side: `setsid` drops the tty too; candidate is a
  new process group without a new session (e.g. `set -m` around the
  background launch), keeping `cleanup`'s group kill. Red-first needs a
  scenario with a controlling tty (e.g. `script -qc`). Side note: the
  user's /etc/sudoers.d/oneup is the 2026-08-07 version (no `du`,
  `timeout` or guard entries), which is why `du` needed the credential.
  Resolved (2026-10-02): main a813f1e — sudo_init launches the keep-alive under
  `set -m` (own process group, same session) instead of setsid; v2 25c63f5
  — privilege.py passes process_group=0 instead of start_new_session=True.
  Red first: a new run-tests.sh scenario runs the engine under script(1)
  for a real terminal and fails when the keep-alive's refresh comes from
  another session ("on ?, engine on pts/26"), on both engines; it also
  fails if the keep-alive shares the engine's group. security.md §2.4
  records the rule. Not yet confirmed on a real terminal-launched run.
  Decision (user, 2026-10-07): once the next real Konsole run
  confirms this fix, release 1.4.6 from main without asking again.
  Confirmed on a real run (2026-10-08, v2 Python engine, Konsole, pts/26):
  size check authenticated 09:25:42 and held (ONEUP_HOLD_SECONDS=600);
  the run started 09:35:57 with no prompt, and the cache step's
  `sudo du -sB1 /var/cache/zypp` (not in the user's old drop-in) ran
  09:37:01, 11 min after the only authentication, with no prompt and no
  `conversation failed` in the journal. Main's Bash half not yet seen
  on a real run; user chose one more run on main before releasing 1.4.6.
  Pending: the 1.4.6 (main, Bash engine) real run. Needs updates waiting
  (the size link appears only then; on 2026-10-08 after the run, all up
  to date). Procedure: quit OneUp from the tray; in Konsole
  `cd /mnt/Games/Scripts/Linux/OneUp-main-wt && ONEUP_HOLD_SECONDS=600
  python3 updater.py`; Check for updates; System row arrow, Show
  download size, password once, note the time; press Run 6-9 minutes
  later (hold ends at 10). Pass = no further prompt, and the journal
  shows `sudo du -sB1 /var/cache/zypp` with no `conversation failed`.
  The wait is a test device only. On pass: release 1.4.6 from main
  (./release.sh 1.4.6), user-approved 2026-10-08.
  Main run (2026-10-08, Bash engine, Konsole pts/26, 90 packages):
  one password prompt, all five steps OK, no `conversation failed`
  in the journal. Inconclusive for this fix: main has no size-check
  hold, and the cache step's `sudo du` ran 18:55:40, under 4 min after
  authentication (18:51:50), so the 5-minute expiry was never reached.
  The user chose to release 1.4.6 on this run plus the script(1)
  regression scenario and the v2 confirmation (2026-10-08).
  **Layman:** Started from a terminal, OneUp could quietly ask for your password a second time in that terminal and sit waiting for five minutes.
  Kind: fix.
  Source: user-real-run-2026-10-02.
  Lanes: engine.

- ✅ [ONEUP-0232] **The stall line blames the server while flatpak is installing from a finished download on a busy disk.**
  Seen on the ONEUP-0054 stage-8 run (2026-10-02): flatpak had printed
  100% for Discord and was deploying to /mnt/Games (sdb at ~100% util,
  flatpak in state D, still reading). The window said "nothing received
  for 2m 52s — the server may have stalled". The run then finished
  normally. The line should not name the server as the cause when
  nothing shows a download is in progress. Wording item; check whether
  main's window says the same before choosing the branch.
  Resolved (2026-10-02): main 71165e0, v2 8cdffbb (merge, ported to
  oneup/gui/run.py). The stall line names the server only while a source is
  being fetched before any package phase, or during the system step's
  download phase; otherwise it says the update is still working and makes
  no prompt-stop promise (ONEUP-0085 gives that only while downloading).
  Four gui-smoke checks, red first on main (383/4), green after (387/0;
  v2 510/0). Ships with 1.4.6 when that is cut.
  **Layman:** When the download had finished and the disk was just slow, the window said the server may have stalled, which was wrong.
  Kind: fix.
  Source: user-real-run-2026-10-02.
  Lanes: gui.

- ✅ [ONEUP-0234] **zypper's exit 103 (restart the package manager) is counted as a finished update, but the rest was not installed.**
  Reported by the Groundwork session from `man zypper` EXIT CODES: 103
  ZYPPER_EXIT_INF_RESTART_NEEDED is returned after a successful patch that
  requires the package manager itself to restart, so the rest of the
  transaction is not installed until zypper runs again. Verified 2026-10-02:
  update_system.sh's zypper_ok and oneup/engine/steps.py's equivalent both
  accept 100-103 as success, and neither re-runs the step. Groundwork re-runs
  once on 103. Both engines need the same change (main first, then v2's
  Python engine); a regression scenario with a mock that exits 103 once and 0
  on the second run.
  Fixed 2026-10-02. main (96b3772): the install pass runs once more on
  103; main had read 103 as a failed step, not a success — the
  verification note above was taken on v2, where ONEUP-0166's zypper_ok
  counted it as success. v2 (ea5ba63): both engines loop once and judge
  with zypper_ok. Scenario: mock exits 103 then 0; red on both old
  engines, main 337/0, v2 418/0.
  **Layman:** When zypper updates itself first, OneUp says the update finished, though the other updates still need another pass.
  Kind: fix.
  Source: peer-report groundwork 2026-10-02, verified in-session.

- ✅ [ONEUP-0237] **The "Show download size" link is hard to read on the opened System packages panel, and nearly invisible on hover.**
  Seen by the user on v2 (dark theme, launched from Konsole), screenshots
  2026-10-08. With the system row's panel open, the area behind the
  LinkBtn is a teal-to-cyan fill; the link's blue sits on it at low
  contrast, and on hover the link goes paler still and almost vanishes.
  #RowDetails is transparent on both branches, so the fill comes from
  the card behind it — not yet traced. Main has the same link and the
  same transparent panel; check whether it shows the same fill before
  choosing a branch. Measure the link against both gradient ends, in
  both themes and high contrast, normal and hover.
  Also seen 2026-10-10 on main (1.4.7, dark theme, text size Larger),
  filed as ONEUP-0250 and closed as a duplicate of this item. So main
  shows it too. Picture: /mnt/Games/Trailers/work/oneup/shot4.png
  (not in the repo).
  Shipped 2026-10-13 on main (a9e857c), merged into v2 (7b735c5).
  Cause: TaskRow put #RowDetails beside the RowCard instead of inside
  it, so the transparent panel showed the border gradient. Fix moves it
  onto the card; a gui-smoke pixel check failed on dark and light
  before and passes after. Dark link now 6.28:1 rest, 7.73:1 hover. v2
  needed no change: its link sits on the card in all three layouts.
  main's light-theme link colour is a separate defect, filed apart.
  **Layman:** When you open the System packages list, the blue "Show download size" link sits on a bright teal background and almost disappears when the mouse is over it.
  Kind: accessibility.
  Source: user-real-run-2026-10-08.
  Lanes: gui, theme.

- ✅ [ONEUP-0255] **Does main's release.sh need v2's `osc add || true` OBS fix?**
  v2's release.sh (83e8cb9) took `osc add` out of the && chain: its
  comment says the checkout is of an existing package, both files are
  already versioned, `add` errors on them, and so every release after the
  first reported "osc commit failed" without attempting one. main's
  release.sh still chains it. The 2026-08-07 release-facts memory says
  `osc add` completed unattended at 1.4.2, which contradicts that comment.
  Not settled offline. Since ONEUP-0186 a failed OBS step ends with exit 3
  and "OBS was NOT updated", so the next main release will show which is
  true. If it reports failure, backport v2's line to main.
  Progress (2026-10-13): settle at the 1.4.9 release, cut from main as
  a proving release (see ONEUP-0116's note). Read release.sh's OBS
  outcome there; if it ends "OBS was NOT updated", backport v2's line.
  Settled (2026-10-13, v1.4.9): main's release.sh ended "OBS was NOT
  updated", but NOT because of `osc add`. `osc add` on files already
  tracked only warns and exits 0, so the && chain reached `osc commit`,
  which refused: "Working copy ... is out of date (rev 27 vs rev 28)".
  r28 was made by the GitHub-push webhook token ("Service triggered by
  ... Github push 593ea83 on v1.4.9"), which landed between the script's
  checkout and its commit. A race, so v2's `|| true` does not fix it on
  either branch. Fix to make: `osc up` immediately before `osc commit`
  (or retry the commit once after `osc up`). Finished by hand: fresh
  checkout, commit -> r29, Tumbleweed and Leap 16.0 built.
  Resolved (2026-10-13, main 6bdb6b0, merged into v2): the race's source,
  the GitHub-to-OBS webhook and .obs/workflows.yml, is removed under
  ONEUP-0273. v2 keeps its `osc add || true` guard inside the new loop.
  **Layman:** On the released version, the release script might report the package-repository update as failed every time; one real release would settle it.
  Kind: investigate.
  Source: in-session-2026-10-11 (ONEUP-0186 port to v2).

- ✅ [ONEUP-0269] **On main, every link button uses one blue in all themes, which fails 4.5:1 on the light theme.**
  Found while fixing ONEUP-0237. main's sheet hard-codes
  QPushButton#LinkBtn to #4aa3ff (hover and focus #6fb6ff) for every
  theme. Measured 2026-10-13 on the light card #f4f6f9: rest 2.43:1,
  hover 1.98:1; on the light hover surface #eaeef3: 2.26:1 and 1.84:1.
  Dark theme is fine (6.28:1 and 7.73:1). v2 already solved it with
  per-theme linkfg/linkhov keys (light #326dab, hover #446f9c) and a
  contrast assertion. Porting those to main touches every link button
  and the focus colour, which ONEUP-0076's focus-cue rules govern, so
  it needs that spec read first. Not on v2.
  Resolved (2026-10-13): main 2a04cef. Link colours are palette keys
  linkfg/linkhov. Dark unchanged; light rest #326dab (ONEUP-0076 4.3),
  light hover/focus #234c78, not v2's #446f9c: on main focus reuses
  hover, and #446f9c sits 1.02:1 from rest. #234c78 sits 1.65:1 from
  it and 7.58:1+ on every light surface. New gui-smoke pixel check:
  red 433/3 (light card, row, banner), green 442/0; four mutants
  killed. Merged into v2 (7bdbbce) with v2's side kept; v2 already
  covers it through contrast.short.
  **Layman:** In the released app's light theme, blue links such as "Show download size" are too pale to read comfortably.
  Kind: accessibility.
  Source: in-session-2026-10-13.
  Lanes: gui, theme.

- ✅ [ONEUP-0270] **On main, the ghost button's hover, checked and focus ink is one blue in all themes, which fails 4.5:1 on the light theme.**
  Seen while fixing ONEUP-0269. main's _QSS sets
  QPushButton#GhostBtn:hover, :checked and :focus to border-color and
  color #4aa3ff in every theme: 2.63:1 on the light card #ffffff.
  ONEUP-0076 section 4.3 moved v2's to #326dab, border and ink
  together. Same shape as ONEUP-0269: palette keys, a pixel check
  in tests/gui-smoke.py (pattern: ONEUP-0269's block), and keep
  focus visibly different from rest, since on main focus reuses
  hover. Not on v2.
  Resolved (2026-10-13): main 7830381. Ghost :hover, :checked and :focus
  read palette key ghosthov; dark #4aa3ff, light #326dab (5.37:1 on the
  card; focus border 3.31:1 from rest, was 1.62:1). New gui-smoke pixel
  check red 444/2, green 446/0; five mutations all killed. Merged into
  v2 (8200eb3) with v2's tree kept: v2 already had the fix via
  ONEUP-0076.
  **Layman:** In the released app's light theme, the text on outlined buttons turns a pale blue when pointed at, selected or tabbed to, and is hard to read.
  Kind: accessibility.
  Source: in-session-2026-10-13.
  Lanes: gui, theme.

- ✅ [ONEUP-0273] **Move the OBS package to its own subproject, home:milnet:oneup, keeping the old one updated until 2.0.0.**
  User, 2026-10-13: move OneUp from home:milnet to a subproject like the
  others, with a handover; it may land on main too (recorded in
  workflow.md §1.2 as the eighth exception), since main's release.sh
  publishes every 1.4.x. Also removes the GitHub-to-OBS webhook and
  .obs/workflows.yml (ONEUP-0255's cause). Done on OBS 2026-10-13:
  home:milnet:oneup created with Tumbleweed (i586, x86_64) and Leap 16.0,
  package copied at 1.4.9; GitHub webhook deleted. Still open: OBS
  workflow token 11691 refused deletion from osc (both calls hung), so
  it is deleted by hand in the OBS web UI. At 2.0.0: drop home:milnet
  from release.sh's obs_projects and delete the old package.
  Shipped (2026-10-13, main 6bdb6b0, merged into v2): release.sh updates
  home:milnet:oneup then home:milnet; README, packaging/obs/README.md and
  workflow.md §1.2/§8 updated. release.sh's new loop is unexecuted until
  the next release. Left: token 11691 deleted by hand in the OBS web UI.
  Done (2026-10-13): OBS token 11691 is gone. The hung `osc` delete went
  through server-side; the user's Tokens page and `osc token` both list only
  11768, which is not OneUp's (last triggered 14:49 UTC, before this work).
  Published (2026-10-14): the .repo files for openSUSE_Leap_16.0 and
  openSUSE_Tumbleweed under home:/milnet:/oneup both return HTTP 200.
  `osc results` shows every target succeeded.
  **Layman:** OneUp's openSUSE repository moves to its own folder on the build service, like your other projects, without cutting off anyone using the old address.
  Kind: package.
  Source: user-request-2026-10-13.

- ✅ [ONEUP-0275] **A Stop during the system download is reported as a failed step.**
  Seen twice on 2026-10-14 (logs 2026-10-14_103051 and _103405):
  Stop during the download pass gave "[FAIL] Updating system
  packages (zypper reported an error)", @@STEP_END@@|system|fail and
  the red Failed badge. Cause: the stop wrapper sends zypper SIGTERM,
  zypper catches it ("Trying to exit gracefully...") and exits 105,
  ZYPPER_EXIT_ON_SIGNAL per man zypper. Both engines recognise a stop
  only by 143, so 105 reads as a download failure and the stop
  boundary in _system_upgrade_inner is never reached. The suite's mock
  zypper dies of the signal (143), which is why no test saw it.
  main's update_system.sh has the same 143-only test (SYS_DL_RC).
  Progress (2026-10-14): fixed on main in e384371, released in 1.4.10
  (stop_rc_105 in update_system.sh reads 105 as a stop when one was
  requested; the wrapper/guard text is untouched on purpose). v2 owes the
  port: in oneup/engine/steps.py _download_pass, map SYS_DL_RC 105 to 143
  when proc.stop_pending(). Test: run-tests.sh "a stop that real zypper
  answers with exit 105" (arrives by merge).
  Shipped (2026-10-14): v2 port in 7004878 (steps._download_pass maps
  105 to 143 when a stop is pending). Merge 4c85228 brought main's
  scenario; red 5 on v2's unfixed engine, then green.
  **Layman:** Pressing Stop while packages download makes OneUp say the update failed, though nothing went wrong and nothing was installed.
  Kind: fix.
  Source: user-real-run-2026-10-14.
  Lanes: engine.

- ✅ [ONEUP-0276] **Any failed system step on a machine whose refresh prints "gpg keys" gets the signing-key hint and remedy.**
  _failure's key arm matches signature|GPG|key.*(expired|reject)
  case-insensitively over the whole log. A healthy refresh prints
  "Looking for gpg keys in repository devel-tools", so every failure
  on this machine took the key arm, emitted @@REMEDY@@|import-keys and
  the repo-key-expired hint, and offered "Import signing key & retry"
  (seen on both stopped runs of 2026-10-14). The remedy imports keys
  automatically, so a wrong offer is a trust decision made on bad
  evidence. main's update_system.sh matches signature|GPG|key, wider
  still, in its failure hint and in the repo-scoped-failure test.
  Correction (2026-10-14): the body above names the wrong trigger. The hints
  read only the transaction log (_SYS_LOG / $SYS_LOG), which never holds
  the refresh's "Looking for gpg keys" lines. What matched was the
  PACKAGE NAME gpg2 in zypper's "going to be upgraded" list. Fixed on
  main in e384371 and released in 1.4.10: KEY_FAILURE_RE in
  update_system.sh holds zypper's key-error wording, used at all four
  sites. v2 still owes the port: oneup/engine/steps.py _NOT_TRANSFER and
  _failure's key arm, oneup/engine/repos.py _REPO_SCOPED and _SIGNATURE.
  Test: run-tests.sh "a package NAMED gpg2 or keyutils" (arrives by merge).
  Shipped (2026-10-14): v2 port in 7004878 (repos.KEY_FAILURE_RE, used
  by _REPO_SCOPED, _SIGNATURE, _NOT_TRANSFER and _failure). Red 3, then
  green. v2's ONEUP-0094 spec line now names it; main's copy of that
  line still quotes the old words.
  **Layman:** OneUp blamed an out-of-date signing key and offered to import keys, when the real cause was something else entirely.
  Kind: fix.
  Source: user-real-run-2026-10-14.
  Lanes: engine.

- ✅ [ONEUP-0277] **A run that installed Flatpak updates but no system packages ends "All done — already up to date".**
  Run 2026-10-14_104241.log: Flatpak step "4 installed", yet the
  headline read "All done — already up to date." and the summary
  "Updates installed: none — system was already up to date." The
  window's summary in run.py keys on _sys_changed alone, the engine's
  summary on SYS_COUNT, and the desktop notification on SYS_CHANGED or
  FW_CHANGED, so a Flatpak-only run is reported as having changed
  nothing. Check main's updater.py and update_system.sh for the same.
  Progress (2026-10-14): fixed on main in e384371, released in 1.4.10
  (engine FLATPAK_UPDATED + summary line + notify; window _other_changed
  set from a flatpak/firmware STEP_END badge). v2 owes the port: engine
  __main__.py summary and notify_send; window run.py STEP_END handler
  (codes installed/updated on keys flatpak, firmware) and the summary at
  "All done — already up to date"; reset in run.py and window.py beside
  _sys_changed. Port main's gui-smoke check by hand; v2's gui-smoke
  differs from main's.
  Shipped (2026-10-14): v2 port in 7004878 (engine FLATPAK_UPDATED in
  summary and notify; window _other_changed from flatpak/firmware
  STEP_END codes). Engine red 3, window red 2 (Flatpak-only and
  firmware-only), then green.
  **Layman:** After installing four Flatpak updates, OneUp said everything was already up to date.
  Kind: fix.
  Source: user-real-run-2026-10-14.
  Lanes: gui, engine.

- ✅ [ONEUP-0093] **The download progress bar compares new bytes against the whole transaction.**
  _tick_activity computes what has arrived as `cache_bytes() - self._dl_base`
  -- deliberately, so packages already cached sit inside the baseline and do
  not flatter the rate (the comment says as much). But the total it divides
  by is zypper's `Package download size`, which counts the ENTIRE
  transaction, cached packages included. Measured 2026-08-07 on run
  2026-08-07_093045.log: 21 packages `[already in cache]`, 60 freshly
  `[done]`, screen reading "167 MB of 604 MB".
  So numerator and denominator count different populations, and on a warm
  cache the figure under-reports and can never reach 100%. That is a defect
  in exactly the display ONEUP-0048 added to answer "is this progressing?",
  and it misleads in the direction that matters -- it makes a healthy run
  look stalled.
  Fix: subtract the already-cached bytes from the total, or count arrivals
  rather than bytes. The `[already in cache]` lines are already in the
  stream, so the engine can report the two figures separately rather than the
  GUI inferring one.
  **Layman:** The progress bar showed 167 MB of 604 MB when much of it was already downloaded, so it can never reach the end.
  Kind: fix.
  Source: user-report-2026-08-07.
  Research (2026-08-07): zypper already emits the exact figure the GUI is
  currently inferring. `zypper --xmlout` produces a `<download-result>` node
  for EVERY package zypper tried to download, so "was this one fetched or was
  it already cached" becomes a field rather than something deduced by counting
  `[already in cache]` strings in prose. That is the honest fix for the
  mismatched numerator/denominator, and it removes the guess instead of
  correcting it.
  The schema is on disk here: /usr/share/zypper/xml/xmlout.rnc (9,308 bytes),
  so the contract is inspectable rather than reverse-engineered from output.
  Caveat that decides the scope: upstream says "not all (but most of) the
  output is currently in XML", so this is a targeted use for the download
  phase, NOT a migration of the whole parser -- which keeps it separable from
  ONEUP-0091.
  Sources: en.opensuse.org/openSUSE:Standards_Zypper_Xml ;
  github.com/openSUSE/zypper/blob/master/src/output/xmlout.rnc
  Checked 2026-10-01; the premise does not hold as written. zypper's
  src/Summary.cc prints "Package download size" as _todownload plus
  _incache only when _incache is 0, so the one-line figure is bytes
  still to fetch, the same population the window measures. With
  anything cached it prints a table whose first column is _todownload.
  The cited run (2026-08-07_093045.log) FAILED: kernel-default and
  others returned 404, and the system step ended fail. So "167 MB of
  604 MB" was a stalled download, not a healthy one under-reported. One
  thing is still unexplained: that run's preload printed 21
  "[already in cache]" lines, yet zypper's summary counted nothing
  cached. The parser defect this check exposed is ONEUP-0223. Re-measure
  this item on a run that SUCCEEDS from a warm cache before changing the
  window's arithmetic.
  Progress (2026-10-11): the user agreed to run OneUp normally the next
  time updates are waiting and then say so, so a session can read that
  run's log. Until they report, keep skipping this item.
  Re-measured (2026-10-14) on a run that SUCCEEDED from a warm cache
  (2026-10-14_103652.log): 53 packages (165.7 MiB) were in the cache from
  a stopped run, and the preload printed 53 "[already in cache]" lines,
  yet zypper's download-only summary still said "Package download size:
  695.5 MiB", the one-line form, counting nothing as cached. The machine
  received about 555 MiB in that step. The liveness line (run.py
  _tick_activity) showed "357 MiB of 696 MiB" with 113 of 115 packages
  fetched: its numerator excludes the cached baseline, its total does
  not. So the premise holds after all. The figures row ("Download: X of
  693 MiB") tracked correctly. main's updater.py has the same arithmetic.
  Progress (2026-10-14): fixed on main in e384371, released in 1.4.10:
  while the total is known, the liveness numerator is
  min(_dl_base + _dl_grown, _dl_total); the rate anchor already holds the
  baseline. main's gui-smoke check "already-cached packages are excluded"
  encoded the defect and was replaced. v2 owes the same edit in
  oneup/gui/run.py _tick_activity and _reset_activity's comment, and the
  same test change in v2's tests/gui-smoke.py.
  Shipped (2026-10-14): v2 port in 7004878 (run._tick_activity counts
  the cached baseline, capped at the total). v2's gui-smoke check that
  asserted the defect is replaced; red 4, then green.

- ✅ [ONEUP-0278] **main's ONEUP-0094 spec still lists the bare signature|GPG exclusion that ONEUP-0276 replaced.**
  docs/specs/ONEUP-0094-download-recovery.md, the "transfer-shaped" condition's
  exclusion list, ends in `signature|GPG` on main. main's e384371 replaced
  those words with KEY_FAILURE_RE in update_system.sh. v2 fixed its copy in
  7004878; copy that wording to main. Not urgent: the code is right, only
  the document is stale. Fold it into the next main commit rather than a
  commit of its own (user decision pending; recommendation 2026-10-14).
  Shipped 2026-10-15 on main (62c58c8), as its own commit rather than
  waiting for the next main fix; merged into v2 with no change there.
  **Layman:** One line in a design document on the 1.4 branch still describes the old signing-key check.
  Kind: doc-fix.
  Source: in-session-2026-10-14.
  Lanes: docs.

## 1.4.7 — release-build fix

- ✅ [ONEUP-0243] **Make the keep-alive terminal test run on Ubuntu 22.04, so the release build finishes.**
  The 1.4.6 tag's Release workflow (run 37813657203) hung in "Run engine
  tests" on the scenario "the keep-alive shares the engine's terminal
  session but has its own group" (added by ONEUP-0231) and was cancelled
  at the six-hour job limit. No GitHub release or AppImage exists for
  1.4.6; OBS built it from source.

  Cause, reproduced in an ubuntu:22.04 container: util-linux 2.37's
  `script` ignores a command after `--` and opens an interactive $SHELL,
  which never exits. The `script -qec "<command>" /dev/null` form runs
  the command there. Fix: the scenario wraps the engine in a helper that
  passes the quoted command to `script -c`, under `timeout 60`. The
  engine suite then ran 336 passed, 0 failed in ubuntu:22.04.

  The same scenario exists on v2 and gets the same fix after the merge.
  Shipped 2026-10-10 in 1.4.7 (main 4df1778, release 1b737ac, tag
  v1.4.7; OBS revision 25). The Release workflow (run 38035662291)
  finished and published the v1.4.7 release with OneUp-x86_64.AppImage.
  Merged into v2; v2's local-CI green (run-tests 422/0, all six version
  sites 1.4.7). v1.4.6 stays a tag with no GitHub release.
  **Layman:** GitHub's 1.4.6 release build froze on one test, so no 1.4.6 release page or AppImage was published; this fixes the test and ships them as 1.4.7.
  Kind: test.
  Source: in-session-2026-10-10.

## 1.4.8 — fixes to the released app

- ✅ [ONEUP-0251] **Button labels with a lone "&" draw an underline instead: "Roll back _reboot", "Import signing key _retry", "Skip … _update the rest".**
  Reported 2026-10-10 by the website session from OneUp's trailer
  footage. In a Qt button a lone "&" marks the next character as the
  keyboard shortcut and is not drawn; "&&" draws one "&". Affects the
  restore-point dialog's button, the signing-key remedy button (both
  banner slots) and both forms of the skip-source remedy, on main and
  v2. The source name in "Skip <name> && update the rest" is escaped
  too, so a name holding "&" shows it. Engine hint prose shown in a
  QLabel is not affected and stays as written.
  Fixed on main: gui-smoke checks the labels as drawn (_shown); red
  396/5 before, green 401/0 after; main local-CI green. Owed: the same
  fix on v2 (oneup/gui/rollback.py, run.py) through the merge, and a
  re-shot trailer clip5 for the website session.
  Done 2026-10-10: v2 d5367f9 (gui-smoke red 652/5, green 657/0),
  merged main into v2 at 7e2d108; both branches pushed with local-CI
  green (main gui-smoke 401/0, v2 657/0 and 658/0 right-to-left).
  Trailer clip5 re-shot from the fixed code and handed to the website
  session. Ships to users with 1.4.8.
  Owed on release (2026-10-10): the ants-projects-hub-website session
  keeps the current trailer and will re-render it with the re-shot
  clip5 once 1.4.8 is published. Tell that session when 1.4.8 is out.
  Decided (user, 2026-10-11): do not cut 1.4.8 yet; wait for more
  1.4.x fixes, as with the 2026-09 batching decision.
  **Layman:** Three buttons showed a stray underline where an "&" belongs, such as "Roll back _reboot".
  Kind: fix.
  Source: peer-report-ants-projects-hub-website-2026-10-10.
  Lanes: gui.

- ✅ [ONEUP-0271] **The release workflow publishes GitHub's auto-generated notes, not the version's CHANGELOG section.**
  release.yml's softprops/action-gh-release step sets
  generate_release_notes: true, so v1.4.7 and v1.4.8 shipped with a
  body of one compare link. 1.4.8's body was replaced by hand on
  2026-10-13 with gh release edit. Fix: extract the tag's dated
  CHANGELOG section and pass it as the release body. Check v2's
  release.yml too. Interacts with ONEUP-0141 (zizmor on that action).
  Resolved (2026-10-13): main 0a6b649, merged into v2 081e3f2. A first
  step in release.yml extracts the tag's dated CHANGELOG section into
  release-notes.md, passed as body_path; a tag with no section fails
  before the build. Proved without tagging: the step run from the YAML
  on v1.4.8 is byte-identical to the live 1.4.8 notes, on both branches.
  First real proof is the next tag's release page.
  Proved (2026-10-13, v1.4.9): `gh release view v1.4.9 --json body`
  returns the [1.4.9] CHANGELOG section verbatim, no compare link.
  **Layman:** The GitHub release page shows only a "Full Changelog" link instead of the list of what changed.
  Kind: fix.
  Source: in-session-2026-10-13.
  Lanes: ci, release.

## 2.0.0 — the rewrite

**Theme:** the Python engine, the split window and the rest of
`docs/design/oneup-2.0.md` §1's list, plus fixes to that new code. Ships only
when complete (that document's §7).

- ✅ [ONEUP-0206] **marker-protocol.md's Emitted by column and its file list name only the Bash engine.**
  The marker table's "Emitted by" column and the numbered file list that
  follows both name `update_system.sh` as the emitter. The Python engine
  emits every one of those markers through `oneup/engine/markers.py`, and
  neither passage says so.

  This is the half ONEUP-0151's lane handed to review-contract rather than
  fixing: the code half — extending the emitter gate to scan the Python
  engine — shipped in 873a84a, and that gate now also reports any marker one
  engine emits and the other does not. So the contract is enforced against
  both engines while still describing one.

  Note the constraint before editing: `CLAUDE.md` §4 forbids a document
  `tests/docs-check.py` scans from backticking a path that exists only on
  `v2`, and `docs/reference/` is scanned. A bare directory or a bare filename
  does not match that check's pattern; a path carrying both a separator and
  an extension does.

  A gated edit — `review-contract docs/reference/marker-protocol.md`.
  Resolved (2026-10-01) by ONEUP-0107's marker-protocol.md run on v2.
  §5's file list names the Python engine's markers.py call sites
  (f7e5e41, e3a61a2). The Emitted-by column names no file; checked
  that every function it names (begin_step, end_step, emit_check,
  emit_progress, progress_filter, refresh_repos) exists in both
  update_system.sh and oneup/engine/.
  **Layman:** The message contract still says only the old engine sends these messages; the new one sends them too.
  Kind: doc-fix.
  Source: review-code 2026-08-31, lane engine-protocol (doc half of ONEUP-0151).

- ✅ [ONEUP-0207] **ONEUP-0072 INV-2 plans an emitter guard for the pipe alone, and a line break needs one too.**
  INV-2 reads "No marker field contains a `|`: the emitter rewrites it to `/`
  before the line is emitted". ONEUP-0152 found the neighbouring hole — the
  emitter substituted nothing at all, so a line break in a payload fabricated
  a whole second marker line the window then parsed as real — and 873a84a now
  folds every line-breaking character to a space in `markers.marker`.

  The two guards are not interchangeable and the spec should carry both. The
  line-break guard belongs in `marker()`, where it now is. The `|` guard
  cannot: `|` is the field separator and every multi-field payload is built
  with it, so rewriting it there would destroy each one. It belongs at
  field-construction level, which is what INV-2 is actually specifying.

  Amend INV-2 to name the line-break guard alongside it, and to say why the
  two sit at different levels — otherwise the next implementer reads one
  invariant, puts the `|` rewrite in `marker()`, and breaks every marker that
  has more than one field.

  A gated edit — it changes what the implementer builds.
  Resolved (2026-10-11): 260caaf on main, merged into v2. INV-2 names both
  guards and why they sit at different levels inside the emitter: the pipe
  rewrite per field before the join, the line-break fold on the joined line.
  The premise that the pipe guard cannot sit in the emitter was wrong for
  the shipped design (section 4.2 moved the join there). No gate: the code
  already exists and is tested.
  **Layman:** A planned rule covers one bad character; we just fixed a second one and the rule should mention both.
  Kind: doc-fix.
  Source: review-code 2026-08-31, lane engine-protocol (spec half of ONEUP-0152).

- ✅ [ONEUP-0054] **OneUp 2.0 — replace the Bash engine with a Python one, on the `v2` branch.**
  Decided in ONEUP-0052. Design: docs/specs/ONEUP-0054-python-engine.md
  (draft — must go through /cold-eyes before any code, global rule 14).

  Shape: update_system.sh (34 privileged call sites) becomes nine
  Python modules under oneup/engine/, keeping the @@MARKER@@ protocol and
  all 13 CLI flags byte-identical. The point of freezing the contract is
  that the existing engine suite then PROVES the rewrite instead of
  being rewritten for it.

  Switch-over gate (all six): G1 engine suite green, no existing assertion weakened; G2 v1 and
  v2 emit the same marker stream under identical mocks (new differential
  harness); G3 GUI suite green driving v2; G4 still exactly one password
  prompt per run; G5 engine imports no Qt and runs with PySide6 absent;
  G6 a real run on the user's machine.

  What the rewrite actually buys, and nothing else is claimed: the
  seven-prompt bug class becomes structurally impossible (one parent pid
  for every privileged child, instead of a discipline 34 call sites must
  each observe); timeouts and cancellation become bookkeeping in one
  runner; the metadata fetch becomes measurable at last, because Python
  can read bytes as they arrive and zypper's dots have no line ending;
  parsers become unit-testable; and two fragile dependencies go away
  (`tee -a -p` and the orphan-prone keep-alive loop). Python does NOT gain
  the ability to kill a root child — `sudo timeout` stays.

  Nine stages; stage 1 (an ONEUP_ENGINE_CMD indirection in the test
  harness) lands on `main` first and ends green there, and every stage
  after it ends with local-CI green on `v2`. `main` ships 1.x throughout; the switch is a 2.0.0
  major bump. Keep ONEUP-0034 (splitting updater.py) separate — it is
  independent and must not be entangled with this gate.
  **Layman:** Rewrite the part of OneUp that does the actual updating in Python, the same language as the window, so the app has finer control over what it is running. Built on a side branch so the current version keeps working until the new one is provably better.
  Kind: implement.
  Source: user-decision-2026-07-25.
  Known and declined at the ONEUP-0127 re-gate (2026-08-24), recorded so the next
  gate does not spend a lane rediscovering it: the spec cites four window symbols
  under their pre-ONEUP-0034 names. §4.1 has `Updater.on_finished`, §4.3.3 has
  `Updater.on_output`, §4.7 has `Updater.start_run`, and §4.1.1 measures from
  "`updater.py`'s `_read_run_state`". After the split, three of those are
  module-level functions in `oneup/gui/run.py` taking the window as their first
  argument — reached as `run.on_finished(self, ...)` from `oneup/gui/window.py`,
  never as methods — and `updater.py` is a 21-line shim. `_read_run_state` and
  `_poll_attached_run` ARE still methods, on `Updater` in `oneup/gui/window.py`.

  A loop-2 lane found it and set it aside as symbol resolution, which its brief
  excludes. The orchestrator checked it against the tree and agreed for a
  different and better reason: every one of the four describes what the WINDOW
  does with the engine's output, and this item builds the ENGINE. No line of
  `oneup/engine/` is written differently, so it fails the materiality test that
  governs what a gate may fix.

  Worth correcting when something else opens those sections — ONEUP-0065 is the
  nearest existing home, since it converts stale citations in the older
  documents. Not worth a commit of its own.
  Progress (2026-08-25): stage 1 of nine is built and green on both branches.
  The build plan is docs/plans/ONEUP-0054-python-engine.md, written now rather
  than up front — documentation.md §2 forbids writing later stages before they
  start, so it covers stage 1 only and grows a stage at a time. Gated with
  review-contract --genre plan: 2 loops, 3 cold lanes each, 10 verified, 10
  fixed. The cap was VIOLENT — five of loop 2's six findings landed on text
  loop 1 itself wrote — so the plan routes to implementation rather than a third
  cold read.

  The harness change: ONEUP_ENGINE_CMD is a scalar env var word-split into argv
  by the suite, built with `read -r -a` (an unquoted expansion globs as well as
  splits) and defaulting to a quoted array literal so the absolute $ENGINE path
  survives a space. Both of main's invocation sites moved; the three readers
  that treat $ENGINE as a FILE are untouched, per §4.4's stage assignments.

  Two things worth carrying forward. First, main's §4.4 still said "an
  ONEUP_ENGINE_CMD ARRAY override" — the scalar correction landed on v2 with the
  ONEUP-0127 re-gate and was never merged back, so the contract an implementer
  reads on the branch stage 1 is built on prescribed the very defect the re-gate
  removed. Step 1 crossed §4.4 whole, which also made the step-9 merge conflict-
  free. Second, the gate's best finding, reproduced: against a stub engine the
  whole suite goes red the moment run_engine alone is converted, so suite
  redness is evidence about that one site. Leaving the broken-pipe site on v1
  and re-running, its own three checks PASS while the suite stays red — a
  half-done stage 1 that reads as complete, and at stage 6 would have shown up
  as G2 diffing v1 against v1. The verify is now site-specific.

  On v2 one direct `bash "$ENGINE"` invocation remains on purpose: the --hold
  scenario ONEUP-0044 added, which §4.4 assigns to stage 2.
  Progress (2026-08-25): stage 2 of nine is built and green on `v2`. `oneup/engine/`
  now holds `markers.py`, `proc.py`, `privilege.py`, `runstate.py`, `actions.py` and
  `__main__.py` — enough to answer `--help`, `--auth-status` and `--emit-guard`, and
  nothing more. Driven with `ONEUP_ENGINE_CMD='python3 -m oneup.engine'`, every check
  in the `--auth-status` scenario passes against the Python engine, including the last,
  which is reachable only through `--emit-guard`.

  The stage-2 steps were gated first (review-contract --genre plan, 2 loops x 3 cold
  lanes, 20 verified, 20 fixed). A calm cap this time: four of the last loop's ten
  landed on text the run itself wrote, against five of six on stage 1's run.

  Three things worth carrying forward.

  The two engines' `--emit-guard` output is byte-identical, measured rather than
  assumed. This is the one divergence G2 cannot see: the harness compares marker
  streams and that flag emits none, so a guard body differing by a byte would make
  every v1-granted guard read as stale to v2 and stand those users' toggles down.

  The gate's best finding was a check of mine that could not fail. A verify ran
  `python3 -c '…markers…' | cat` to prove the emitter flushes; CPython flushes at
  interpreter shutdown, so a one-shot prints either way. Measured before fixing: the
  unflushed emitter does print when the process exits, and never arrives while it
  stays alive — which is the only case the window sees.

  `--log=` is why the engine parses flags it cannot act on. `run_engine` appends it to
  every invocation, so a stage-2 engine that refused unbuilt flags wholesale could not
  be reached by a single scenario. Modifier flags are parsed and stored; only a flag
  selecting unbuilt work refuses.

  Also landed with it: ONEUP-0058 and ONEUP-0070 (both closed), Trap 1's `LOG_DIR`
  rename in both halves in one commit, the `--hold` scenario's `ONEUP_ENGINE_CMD`
  override, INV-7's SIGKILL leg re-expressed as the property rather than the Bash
  source, INV-13's `run.state` fourth-line assertion, and spec §4.1.2 pinning the four
  exit codes nothing else pinned. ONEUP-0130 files the `workflow.md` §9 gap the
  branch routing exposed.
  Progress (2026-08-25): stage 3 of 9 done on `v2` — `actions.py`'s
  read-only `--check`. Every `--check` scenario in the engine suite passes
  against `python3 -m oneup.engine`, and eight mock sets compared by hand
  give byte-identical whole output from both engines, exit status included.
  `proc.run` gained a per-child environment overlay (`LC_ALL=C` must reach
  zypper alone); `Options` carries the step predicate and is passed to
  `actions`, never imported back. Stage 3's steps were gated first:
  review-contract --genre plan, 2 loops x 3 cold lanes, 13 verified, 13
  fixed, cap. The gate's best catch was unstated in the draft and would
  have shipped: a step whose read FAILED still contributes its partial
  count to `@@CHECK@@|TOTAL`, and the natural `if rc == 0` passes every
  stage-3 check while diverging at G2. Not stage 3's, recorded so a green
  is not read as evidence: the log mirror, the shutdown inhibitor and the
  run-state file each pass vacuously because the code that could break
  them does not exist yet — all three are stage 5's, and stage 5 must
  cover `--check` as well as a full run. local-CI green on `v2`.
  Progress (2026-08-25): stage 4 of 9 done on `v2` — `parsers.py`, `repos.py`,
  `tests/parsers-test.py` and `actions.py`'s `--size=`. All 15 check lines of the
  six `--size` scenarios plus the no-tty askpass scenario pass against
  `python3 -m oneup.engine`, and ten mock sets give byte-identical whole output
  from both engines, exit status included. local-CI green on `v2`: engine 312/0,
  parsers 57/0, gui-smoke 442/0, imports 7/0, bump 12/0, docs 20979/0.

  Gated first: review-contract --genre plan, 2 loops x 3 cold lanes, 19 verified,
  19 fixed. A VIOLENT cap — seven of loop 2's nine landed on text loop 1 wrote,
  four of those on the one step loop 1 added — so the plan routed to
  implementation rather than a third cold read.

  Five things worth carrying forward.

  The download-size wording is TWO parsers, not one. `run_size`'s sed wants a
  single space and any alphabetic unit and returns TEXT (that text is what
  `@@SIZE@@` carries); `progress_filter`'s regex is anchored, allows any spacing,
  admits only `[KMG]?i?B` and feeds `to_bytes`. Measured: `1.3 TiB` parses for the
  first and not the second, `Package download size:371.4MiB` for the second and
  not the first. One function serving both changes what the window is told.

  `valid_alias` is a `re.fullmatch`, never an anchored `re.match`. Python's `$`
  matches before a trailing newline, so `re.match` accepts `oss\n` where Bash
  rejects it — and this is the shape guard `security.md` §4 puts in front of a
  privileged command.

  `sudo_init`'s validate STREAMS. The Bash redirects that call nowhere, so sudo's
  own message reaches the run's stderr and its log; capturing it silently swallows
  the one message a user who cancelled the dialog has to go on. Caught by running
  the suite, not by reading it.

  `refresh_repos`' privileged call streams too — `proc.run` gained an
  inherit-stdout mode, because the Bash `sudo timeout … refresh` writes straight to
  the run's stdout and a capturing form sends it nowhere.

  `stop_pending` tests THREE things, and §4.1.1 states the one a natural
  translation drops: with no `run.state` at all no stop is ever honoured. A
  `stat()` with a `FileNotFoundError` fallback of `0` inverts it, and a leftover
  request then aborts the next run before it starts.

  Not stage 4's, recorded so a green is not read as parity: the keep-alive (it is
  `cleanup`'s to kill, and `cleanup` is stage 5's), the hold itself, and the log
  mirror. Filed with the stage: ONEUP-0133, ONEUP-0134, ONEUP-0135.
  Progress (2026-08-25): stage 5's build steps appended to docs/plans/ and
  gated. review-contract --genre plan, 2 loops x 3 cold lanes, 20 verified,
  20 fixed, cap reached with an empty tail. Loop 1 found 13 (all three lanes
  led with the shared privileged argv being the whole argv, not the budget);
  loop 2 found 7, three of them loop 1's own over-corrections — most
  notably a re-expressed call-site check that could never move when a new
  privileged call landed. Scope measured rather than described: at 8d715ad
  the engine suite reports 112 passed / 199 failed against
  ONEUP_ENGINE_CMD='python3 -m oneup.engine', across 81 of its 103 TEST
  blocks. Building next.
  Progress (2026-08-31): stage 5 of 9 done on `v2` — the run driver, `steps.py`,
  the rest of `actions.py`, and the hold. The engine suite reports 316 passed /
  0 failed against `ONEUP_ENGINE_CMD='python3 -m oneup.engine'`, from 112/199 at
  `8d715ad`, so G1 is earned and G4 with it (the one-prompt scenario is an
  engine-suite scenario). local-CI green on `v2` with `ONEUP_ENGINE_CMD` unset.

  Both live divergences the gate found are closed. `--check --steps=sytem`
  printed `@@CHECK@@|TOTAL|0` and exited 0 where the Bash refuses and exits 2;
  the selection and its rejection now sit above every dispatch, as the Bash's
  do. And the privileged-call-site check is now a UNION of sudo-headed argvs and
  `privilege.sudo` call sites, because that function prefixes `sudo` itself — the
  narrow count could not move when a new privileged call landed, which is the
  whole failure the check exists to catch.

  Six things worth carrying forward.

  The best find came from BUILDING step 11's scenario, not from reading step 7.
  The per-call deadline killed only its child, so a mock whose `flatpak` shell
  ran `sleep` left the sleep holding our read end and the wait after the kill
  blocked on a pipe nobody would close — the bounded call never returned. A
  bounded call now gets its own session and expiry kills the group. A scenario
  written to exercise a feature is a better reader of it than a review is.

  The deadline landed on the flatpak update-count queries, and the choice is
  forced rather than convenient: security.md §2.2 means a root child is not ours
  to signal, so a budget on a privileged call could only ever be bookkeeping.
  An unprivileged read the step already degrades without is the one place a real
  budget both fires and costs nothing when it does.

  Steps 5 to 10 landed as one commit on purpose. The run driver's dispatch loop
  calls the system step, so a split leaves an intervening tree that does not run.

  `_not_built` and `EXIT_NOT_BUILT` are gone: every flag the engine parses is now
  built, so the refusal path was dead code claiming a behaviour that no longer
  existed.

  The checks no scenario can reach were each driven by hand and each held: the
  broken-pipe write AND the exit status behind it (a reader closing early leaves
  the engine at 0, not 120, and the mirror keeps writing); `emit_progress`
  returning False on `( 1/77` and on `( 1/77)` while `  1/77` emits;
  `release_zypper_lock`'s inactive branch taking no privileged call at all; and
  the log mirror covering `--check`, `--size`, `--auth-status` and `--emit-guard`
  alike, stderr included.

  Step 12's spec amendment landed on `main` and merged, per workflow.md §9's
  default — a spec is not one of the four genres §9 binds to `v2`. It records
  work already done, so rule 14's amendment bullet exempts it and the gate did
  not re-arm.

  Not stage 5's, recorded so a green is not read as parity: `update_system.sh`
  is not retired (stage 9), the differential harness is stage 6's, and the window
  still points at the Bash engine (stage 7). The three filed suite defects were
  run past rather than repaired — ONEUP-0135, ONEUP-0133, ONEUP-0134.
  Progress (2026-09-02): stage 6 of 9 done — the differential harness, gate
  G2. tests/mock-env.sh holds the mock sandbox both engine suites now source;
  tests/differential-test.sh drives both engines through it and diffs whole
  output and exit status across 19 scenarios. 23 of 23 markers in the reference
  table are produced by a scenario, none excused as unreachable. G2 met.

  Three divergences settled rather than waved through: the banner's position
  (v2 printed it before the PackageKit stop and the pre-update snapshot, v1
  after), and two places --help had quietly lost text the Bash carries — the
  repository-skip cap, and v1's whole Examples block. One accepted, with a test
  pinning both engines' text: --help names the program, and the program's name
  changed.

  Two things the build measured rather than predicted, both now in the spec and
  plan. The elapsed seconds have two renderings and normalising only the marker
  left the gate flapping — the harness reported that itself. And workflow.md §6's
  "34-38 seconds" was a main-era figure stale by roughly six times: the pipeline
  is 4m10s-4m25s, the engine suite alone 2m44s, the harness 49s.

  The plan's stage-6 steps took a two-loop review-contract gate (18 verified, 18
  fixed) and reached its cap violently — seven of loop 2's nine findings landed
  on text loop 1 wrote — so the document went to implementation rather than a
  third loop, which is what the cap's own routing prescribes. It was the right
  call: the build then found three defects no lane had.

  Filed rather than fixed in-stage: ONEUP-0193 and ONEUP-0194 (two standards
  claiming release.yml runs three test suites), ONEUP-0195 (this gate is
  local-only against workflow.md §6.1 step 3, and ONEUP-0072 owns retiring it).

  Next: stage 7 — the window pointed at v2 behind an environment switch, plus
  INV-11's scenario. G3 and G5.
  Progress (2026-09-03): stage 7 of 9 done — the window launches either engine behind `ONEUP_ENGINE`, and gates G3 and G5 are earned.

  The plan's stage-7 steps were gated with `review-contract` to its cap: two loops, 14 verified, 14 fixed. All three lanes of loop 1 found the same three defects, and all three of loop 2 found the same one.

  Built: `paths.engine_argv()` and `engine_available()`, resolved per call; all eight launch sites and eight guards repointed, so `paths.ENGINE` appears nowhere outside `paths.py`. A structural check in `tests/imports-test.py` holds that, as an AST walk. `tests/gui-smoke.py` gains the G3 pairing scenario — it reads the ambient switch and runs only in `local-CI.sh`'s second window pass. `tests/run-tests.sh` gains INV-11, a full mock run with PySide6 unimportable. `release.yml` gains the matching leg, so neither gate is local-only.

  Each new check was seen to fail before being trusted. Two defects in the drafts were caught that way: the G3 scenario read a buffer the window's own handler had already drained, which made an empty payload read as agreement; and the INV-11 scenario reached the real `zypper` because `setup_common` ships no mock for it.

  `./local-CI.sh` green on `v2`: 322/0 engine, 57/0 parsers, 31/0 differential, 447/0 and 452/0 window, 8/0 structure, 21354 documentation checks. Re-measured for `workflow.md` §6: 5m25s total, engine suite 2m52s, differential 50s, window pass ~32s each.

  Stage 8 is next: a real run on the user's own machine, which earns G6.
  Progress (2026-10-02): stage 8 run done by the user, v2 engine confirmed
  by process list (`python3 -m oneup.engine`), launched from Konsole.
  All five steps OK, one password prompt, snapshot #3183 taken, no
  reboot advised (correct), nothing left running afterwards. Two defects
  found, neither v2-only: ONEUP-0231 (keep-alive loses a tty-keyed
  credential; both engines) and ONEUP-0232 (stall line blames the server
  during a disk-bound flatpak deploy). G6 judged met pending 0231's fix.
  Decision (2026-10-02, user, stage 9): the AppImage runs the Python engine
  from a copy written OUTSIDE the bundle, using the machine's own python3
  (3.11+), and says so plainly when no such Python exists. Measured first: a
  throwaway type-2 AppImage whose launcher exits while a child keeps running
  from the mount — with inherited descriptors kept, the mount stays up until
  the child ends; with them closed (Python's subprocess default) the mount
  goes at once and the child's later read fails. So an engine run from inside
  the bundle could lose its own files mid-transaction when the window closes,
  which breaks INV-5. Rejected: running from inside the bundle (relies on that
  inheritance), and keeping the AppImage on the Bash fallback (stops working
  with the window once ONEUP-0072 lands).
  Progress (2026-10-02): stage 9's build steps appended to docs/plans/ and
  gated, with spec §4.7's AppImage amendment as an admitted pair.
  review-contract --genre plan, 2 loops x 2 cold lanes (neutral-lane), 16
  verified, 16 fixed, cap reached, calm (3 of loop 2's 6 on loop 1's text).
  Lane spend 1.64 + 1.61 + 2.07 + 1.75 USD. Best catch, measured on the
  lanes' request: a PyInstaller one-file bundle points LD_LIBRARY_PATH at
  its own _MEI directory and children inherit it, so the AppImage's
  copied-out engine must have it restored. Plan rows 15-16 (main abbc009).
  Building next.
  Progress (2026-10-02): stage 9 built on v2 (6ecdf53) — the switch-over.
  The window launches only the Python engine; ONEUP_ENGINE, _find_engine
  and ENGINE are gone; a resolver reports what it tried (Trap 4 closed).
  The AppImage copies the engine out of its bundle and runs it on the
  machine's python3 with LD_LIBRARY_PATH restored; verified on a real
  AppImage build (engine = /usr/bin/python3.13 from the copy, no _MEI in
  its maps, exit 0). RPM gains /usr/bin/oneup-engine. The engine suite
  defaults to the Python engine (393/0, same as the explicit override);
  local-CI green in 346 s. ONEUP-0149 closed with no change (measured).
  Left 🚧 on purpose until the user's next real run from the window,
  which is the first real run with the Python engine as the default and
  also confirms ONEUP-0231 from a terminal. G1-G6 stand as earned at their
  stages; stage 9 is the commit they are measured against.
  Decision (user, 2026-10-07): once the next real Konsole run
  confirms ONEUP-0231, flip this item shipped without asking again.
  Real run 2026-10-08: the Python engine ran all five steps cleanly from
  Konsole and confirmed ONEUP-0231's v2 half. The same run found
  ONEUP-0238 (Update after Show download size never adopts the held
  engine). User decided 2026-10-08: keep this item open until 0238 is
  fixed and a run goes through the hold properly; this replaces the
  2026-10-07 decision to flip it on the next good run.
  Real run 2026-10-10 (v2, 24 Packman updates): Show download size
  (17.5 MiB, one prompt, log 143920) then Update installed all 24, all
  five steps OK, no second prompt. NOT the confirming run: Update was
  pressed about 4.5 minutes after the size check, past the hold's
  HOLD_SECONDS ceiling (120 s), so a fresh engine ran (its own log,
  144351) and sudo's still-warm credential is why no prompt came. The
  hold was never adopted. Still owed: Update pressed within two minutes
  of the size result; an adopted run continues in the size check's log
  file. Stays open until then.
  Shipped 2026-10-30 on v2: the owed run had already happened and was
  recorded only on ONEUP-0249. Run log 2026-10-16_082648.log (installed
  RPM from v2 a3c73cd): one engine, one log file, with
  @@SIZE@@|system|669.8 MiB ahead of the snapshot and all five steps,
  Update pressed within two minutes. That meets the user's 2026-10-08
  condition (ONEUP-0238 fixed, a run through the hold). Re-read in the
  log 2026-10-30.

- ✅ [ONEUP-0057] **Write the OneUp 2.0 documentation set before any 2.0 code is written.**
  Agreed with the user 2026-07-26. Deliverables, in order: nine standards
  (documentation, coding, security, files-and-naming, testing,
  ui-and-accessibility, wording-and-translation, workflow, plus the existing
  dependencies.md), a marker-protocol reference, the programme design
  (docs/design/oneup-2.0.md, written first), and one spec each for
  ONEUP-0054/0034/0027/0032/0064 (0064 added 2026-07-26 with Task 17). Cold-eyes in three batches, each looped until
  clean (global rule 14); implementation is blocked until then. Build plans
  (docs/plans/) are deliberately NOT written now — each is written when its
  item starts.
  Decision (2026-07-26, superseding the same day's earlier call): v1 freezes.
  main ships 1.4.0 first — the eight finished-but-unreleased improvements from
  ONEUP-0045/0046/0047/0048/0049/0050/0055/0056 — then takes a change ONLY when
  1.x cannot do its job, i.e. people can no longer install system, Flatpak or
  firmware updates (user's definition; a silent wrong verdict and a machine left
  damaged both count, as does zypper changing its output and blinding 1.x).
  With main near-idle, the merge-pain argument for landing the GUI split
  (ONEUP-0034) on main is gone, so the split moves back to v2 as its first
  substantial work. See docs/design/oneup-2.0.md §5.3/§5.4.
  Progress (2026-07-26): the standards set gained three structural rules
  and the gate that enforces the countable half of them — a rule with no
  check is a wish (every standard now ends with a "What checks this"
  table, naming honestly the rules nothing catches); §6b, which keeps
  most code-derived counts out of a document altogether; and one-owner-
  per-fact plus the blast-radius rule. `tests/docs-check.py` runs in
  `local-CI.sh` with eight checks, each proved to fail on a seeded fault.
  Progress (2026-07-27): Task 13 done — cold-eyes batch 2 over the 2.0
  design, the engine spec and workflow.md. Nine loops to convergence
  (eight full, one cheap closing pass); ~380 findings raised, ~330
  verified and fixed. Nothing a loop fixed ever resurfaced. All three
  flipped Draft to Reviewed, so ONEUP-0054 is unblocked.

  The four that mattered were each a document claiming cover it did not
  have: _paint_state_shape called "symmetric by construction" when it is
  handed like the knob; the engine spec citing the marker reference as
  owning a state-file contract that reference had delegated TO the spec,
  so it existed in neither; workflow.md crediting bump-test.py with
  proving all six version sites when five of its six assertions read the
  CHANGELOG; and G4 said to gate ONEUP-0044 while its scenario counts
  authentications and the bug is two dialogs from one.

  Two gaps closed rather than reworded: nothing said how 2.0.0 is
  released (release.sh refuses any branch but main), and the retained
  Bash fallback stops being a drop-in once ONEUP-0072 converts the
  payloads to codes, which is inside 2.0.

  Two decisions with the user: update_system.sh stays through 2.0 and
  goes in 2.1; workflow.md 1.2 gains one narrow freeze exception, for the
  ONEUP_ENGINE_CMD harness change only.

  Lesson for Tasks 14-19: loops 5-8 mostly reviewed the previous loop's
  edits, not the documents. Every critical from loop 5 on was introduced
  by an earlier fix. Fix by deleting and pointing; sweep every citation
  of a changed fact in the same pass; never answer a finding with a new
  paragraph.

  Still open: Task 14 (the GUI-split spec) through Task 19.

  Cold-eyes: 4 loops, 6 lanes, converged on polish. 27 findings raw, 22
  verified, 5 dismissed. The two that mattered most were both false
  assurances: the marker gate was comparing the contract table against
  the engine's own header comment — which the contract document records
  as stale — and `testing.md`'s new table stated the opposite of the
  truth about which suite redirects HOME. Also found: README said OneUp
  does "four things" and listed five; `workflow.md` claimed the version
  lockstep covered the CHANGELOG links and it did not (ONEUP-0033's
  failure mode, ungated). Filed ONEUP-0069 for the DISK marker.

  Still open: Task 11 (rewrite CLAUDE.md as a map) through Task 19.

  Decisions taken with the user in the same session, recorded in the design:
  2.0 is a full feature release (engine rewrite + GUI split + themes + i18n +
  the double-prompt fix + a dependency refresh, list open); nothing ships as
  2.0 until it fully replaces v1; main keeps shipping 1.x meanwhile; the GUI
  split (ONEUP-0034) lands on main first, because it changes no behaviour and
  branching v2 from already-split code is what keeps months of merges sane;
  CLAUDE.md shrinks to a map that still carries the hard-won traps.
  **Layman:** Write down the design and the rules for version 2 before building it, so every piece is built to the same standard.
  Kind: doc.
  Source: user-request-2026-07-26.
  Progress (2026-08-03): ONEUP-0064 gated — loop 1 done (30 verified, all fixed, Status still Draft), loop 2's findings verified but NOT yet fixed. Loop 2's 27 verified findings are written up at docs/reviews/ONEUP-0064-loop-2-findings.md — fold them in directly rather than re-running a loop to rediscover them. Loop 1 also corrected oneup-2.0.md §5.2 (it now carries ONEUP-0076) and repointed ONEUP-0076's three stale §4.5 citations at §4.1. Task 18 still owes: 0064 loops 2-3, then ONEUP-0072, ONEUP-0076, ONEUP-0032, and a cheap citation pass on ONEUP-0027.
  Progress (2026-08-12): Task 18's ONEUP-0072 gate ran two more loops
  (the document's 3rd and 4th) under the rewritten four-question gate. 14
  verified findings, all fixed, 0 dismissed. The two worth the run were both
  false assurances that would have shipped a green suite over a real defect:
  INV-1's shape check does not catch a half-converted @@REBOOT@@ reason —
  every word of "core system packages were updated" matches ^[a-z0-9-]+$, so
  element-wise the prose passes, proved by running the regex rather than
  reading it — and §4.2 claimed a test for the emitter's middle-None raise
  that no invariant provisioned. Also: §4.3's render table sent every
  firmware-only reboot to the no-wording fallback, because it keyed on known
  *components* and a standalone reason holds none.

  The was/were OPEN block is closed — the user chose the explicit English
  branch (2026-08-12); §9 records the two rejected.

  STOPPED, not converged, and the reason is measured: loop 4's collateral (4)
  outran its draft defects (2), which is exactly the condition the loop-2 run
  state named as the signal to split §4 rather than loop again. §4 is 466 of
  859 lines. Filed as ONEUP-0101; Status stays Draft. docs/reviews/
  ONEUP-0072-RESUME.md is deleted — its run is finished, and it carried the
  stale "14 marker HINT call sites" as a fact to carry forward when 1.4.3 had
  already made it 18.

  Task 18 still owes: ONEUP-0101 then ONEUP-0072's close, ONEUP-0076,
  ONEUP-0032, and a cheap citation pass on ONEUP-0027.
  Progress (2026-08-18): Task 18's ONEUP-0076 gate ran its first two loops —
  the document's own, since the 0-split row transfers none of the parent's
  assurance. 22 verified findings, 0 dismissed; 20 fixed, 2 surfaced as open
  decisions. Cap reached (2 for a spec), so the run filed and shipped;
  Status stays Draft.

  Loop 1 (14) and loop 2 (8). Both loops had both lanes independently leading
  with the same defect, which is the strongest signal either produced.

  Loop 1's was a recurrence, not a new defect: §4.1's boxed rule preferred black
  ("or toward white, when black cannot get there") while the procedure two
  paragraphs below took "the smallest t in either direction". They agree on all
  eleven surfaces the shipped palettes use — each has one viable direction — and
  diverge on any mid-luminance one, where #5c5c5c derives #070707 under the rule
  and #aeaeae under the procedure. ONEUP-0027 authors six more palettes. The
  parent's own parent-3 row records fixing "the rule box stated two different
  algorithms" on 2026-08-03; it survived the split. That is the argument for
  gating a split document from loop 1 rather than inheriting the parent's loops.

  Loop 2's was mine: loop 1's INV-4 fix asserted the focused switch render
  "introduces no colour the unfocused one does not already contain", which is red
  against the design this spec mandates (#2ecc71 -> #186c3c is a new colour) and
  blind to a ring drawn in a colour already on screen. The 4a-min pattern exactly
  — the fix added assertive text and that text was loop 2's strongest finding.

  Five findings came from RUNNING what the document only describes, which the
  lanes correctly raised as open questions rather than guessing (they have no
  Bash). INV-1's dialog sweep is red on day one: 21 focusable widgets across the
  three dialogs and the About box, six matching no §4.2 row. The overlay's
  #LinkBtn:focus moves text alone at 1.65:1 / 1.87:1, below 3:1, so that control
  had no workable cue at any colour. _HC_QSS carries no DetailScroll rule, so
  "both overlay rules are widened" named one that exists and one to be created.
  §4.3's light link ink was measured on card alone and fails on rowcard (4.19),
  rowhov (3.89) and the banner tint (4.01) — both inks now derive against the
  worst surface, #326dab and #446f9c. And five size_btn objects exist, one per
  TaskRow, but only the system row's is parented, so the census of 34 is right
  while §2.1's "whether or not they are showing" was not: the sweep cannot see an
  unparented widget, which is a hole in INV-1's guarantee.

  TWO OPEN DECISIONS FOR THE USER, both carrying their measurement in a ⚠ OPEN
  block, both reaching ONEUP-0064 and ONEUP-0027, and neither takeable by the
  gate. (1) How one object name carries three rest-pixel sets, when §4.4 matches
  by object name and ONEUP-0064 §4.1 answered the same question by renaming Stop:
  rename per surface, or descendant selectors. (2) Whether INV-1 covers the six
  uncovered dialog widgets with rows, or excludes unstyled Qt-supplied chrome by
  a stated rule with §10 recording it.

  Task 18 still owes: ONEUP-0076's two decisions and its close, then ONEUP-0072
  from loop 5, ONEUP-0032 (a real loop 1, not a citation pass), and the cheap
  citation pass on ONEUP-0027. ONEUP-0064 still owes a decision rather than a
  loop — the :hover colours for QToolButton#Disclose and #StopBtn.

  Separately, spec_query mode:"gate_drift" now answers "has this gated document
  been edited since its last review loop?" in one call. It reports ONEUP-0027,
  ONEUP-0054 and ONEUP-0077 as stamped Reviewed while carrying post-review edits
  of 4 to 11 lines, all citation repoints from the two splits rather than the §7
  rewrite that made ONEUP-0064 dangerous. Worth a look before trusting those
  stamps, but none looks like a re-gate.
  Progress (2026-08-18): Task 18's ONEUP-0076 owed two decisions rather than a
  loop, and the user settled both. They are folded in; the document carries no
  ⚠ OPEN block outside its loop-log rows.

  (1) One object name on three surfaces resolves by an ANCESTOR-QUALIFIED
  selector, not by a rename. #WarnBanner QPushButton#LinkBtn:focus and
  #RowDetails QPushButton#LinkBtn:focus; the unqualified row stays the default
  (card). Nothing is renamed, so ONEUP-0064's object names and ONEUP-0027's
  palette keys are untouched. The cost is that §4.4's matcher now resolves a row
  by name AND surface — a parent walk to the first ancestor a qualified row
  names, falling back to the unqualified row. The qualifier must be the nearest
  container unique to the surface: #Card holds all three #LinkBtn surfaces and is
  useless, #WarnBanner and #RowDetails hold exactly one each. The Stop rename
  stands — that control's whole appearance differs, not only its surface.

  (2) The six uncovered dialog widgets SPLIT by who built them. The two OneUp
  builds are covered: RepoManagerDialog's QScrollArea becomes #RepoScroll and
  RollbackDialog's QListWidget becomes #RollbackList, both mechanism B from
  logbd, and §8 names them. The About QMessageBox's four are excluded by a stated
  rule — no object name, built by a Qt convenience class, no rule in either sheet
  — recorded in §10. Covering those would mean styling Qt's private internals by
  name; excluding the other two would have reintroduced §2.1's failure by
  exemption. Nothing in 2.0 rebuilds that box (ONEUP-0034 §4.2 keeps hand-built
  QMessageBox call sites outside its split), so the exclusion is not a deferral.

  Collateral: ONEUP-0064's two "0076 matches by object name" statements now say
  "qualified by surface where one name rests on several"; the false claim that
  ONEUP-0032 §4 rebuilds the About box was caught and replaced with ONEUP-0034
  §4.2, which says the opposite.

  Task 18 still owes: ONEUP-0076's close, then ONEUP-0072 from loop 5,
  ONEUP-0032 (a real loop 1, not a citation pass), and the cheap citation pass on
  ONEUP-0027. ONEUP-0064 still owes a decision rather than a loop.
  Progress (2026-08-18, later): the decision fold-in above changed direction, so
  ONEUP-0076 was gated again — loop 3, first of a fresh run, 2 cold lanes,
  --max-loops 1. Q1 2 · Q2 3 · Q3 2 · Q4 1 — 8 verified, 0 dismissed, 7 fixed,
  1 surfaced. Status stays Draft. Full row in that spec's §11.

  ONE NEW OPEN DECISION, and it is the run's strongest finding — measured, not
  read. §4.2 said SettingsDialog's surface "is card — the sheet is set on the
  application, so the dialog inherits it". A dialog inherits the SHEET, not a
  background declaration written for QMainWindow, and _QSS carries no QDialog
  rule at all. Built offscreen through build_theme and read at the centre pixel:
  a bare QDialog paints #efefef in BOTH themes under the base sheet; only
  _HC_QSS's "QMainWindow, QDialog { background: $win; }" pins it. The light
  #GhostBtn focus fill #949494, derived from card #ffffff, measures 2.64:1 there
  against this spec's own 3:1 floor. Dark passes by accident at 5.25:1 — which is
  how a dark-mode-only check would miss it — and adding the missing QDialog rule
  does not rescue light either (2.68:1 on win). ONEUP-0064 §4.1 moves nine
  #GhostBtn into that dialog, so it is bound by whichever route is chosen:
  (a) give _QSS the QDialog background rule _HC_QSS already has and derive from
  win — a code edit plus a new §4.3 row and a value ONEUP-0027 keys a palette
  entry to; or (b) leave _QSS alone and name Qt's painted default as the rest
  pixel — no code change, but a surface no palette controls. Only (a) keeps every
  rest pixel a palette token, which is §4.1's premise. NOT decided here.

  Fixed this loop: a fourth #LinkBtn surface no row covered (RepoManagerDialog's
  Remove button, one per duplicate-URL repo, inside #RowCard — ONEUP-0064 §4.2's
  out-of-scope table corroborates it); the census of 21 is machine-dependent and
  now says so; INV-1's surface clause could never fail because the fold-in's
  fallback was unconditional (this run's own collateral, and what let the
  uncovered button read as covered); §8 left ui-and-accessibility.md §5.3's two
  worked examples saying a :focus rule is "same as hover", which §4.3
  contradicts at 1.43:1; §8 omitted ONEUP-0064, whose §4.1 blocks the
  disclosure's :hover rule on a §5.1 sentence this item deletes; §4.1 never said
  which rest pixel the blend starts from (rowcard t=0.35 gives #6a6d73, rowhov
  gives #6d7177, both clearing); INV-2's justification said ghostbd and the fill
  are "both the smallest blend from card" where §4.3 publishes different hexes;
  and §4.3's light ghost hover moved the ink and not the border-color set beside
  it in the same rule.

  FILED, NOT FIXED — two, both in documents with their own gates ahead of them,
  both resting on the same refuted model:
  - ONEUP-0027-themes.md line ~37: "ui-and-accessibility.md §6.1 is why dialogs
  need no work of their own: the sheet lives on the application, so every
  QDialog and QMessageBox inherits it." Measured false in dark mode.
  - docs/standards/ui-and-accessibility.md §6.1 "Theme comes free — do not fight
  it". True that the sheet reaches every child; misleading that a dialog is
  therefore themed, since no base-sheet rule paints its background. Pick up
  with 0027's citation pass.

  Task 18 still owes: ONEUP-0076's dialog-surface decision, then ONEUP-0072 from
  loop 5, ONEUP-0032 (a real loop 1), and the ONEUP-0027 citation pass — which
  now also carries the filed finding above. A second cold loop on ONEUP-0076 is
  available and unspent; the run stopped on its --max-loops argument, not on the
  document's cap of 2.
  Progress (2026-08-18, third): the dialog-surface decision loop 3 surfaced was
  settled by the user the same session and folded in. ONEUP-0076 carries no open
  decision; it is Draft only because no loop has come back empty.

  DECIDED: _QSS gains "QMainWindow, QDialog { background: $win; }" — the rule
  _HC_QSS already carries. Two reasons: every rest pixel in ONEUP-0076 is a
  palette token, which is §4.1's premise and what lets ONEUP-0027 author six more
  palettes against a check rather than a screenshot; and it closes a defect of
  its own, since every dialog is light grey (#efefef) in dark mode today. It is a
  one-line base-sheet edit and belongs to whichever of ONEUP-0064 or ONEUP-0027
  lands the sheet edit first; ONEUP-0076 owns only the derivation.

  The fold-in found the lane's picture was too coarse, by opening the
  constructor. SettingsDialog._row nests each of its EIGHT buttons in a #RowCard
  inside a #RowBorder, so those rest on rowcard AND rowhov — the disclosure's
  pair — and only close_btn sits on the dialog. So #GhostBtn has FOUR surfaces,
  not three: card (header + action row), #WarnBanner (retry_btn), rowcard/rowhov
  (the eight SettingsDialog rows), and win (each dialog's own Close/Cancel).
  RepoManagerDialog's and RollbackDialog's primary buttons are #RunBtn, whose
  rest pixels are its own gradient, not the surface. This is the clearest case
  yet for the ancestor-qualified selector scheme over a rename — four rows under
  one object name.

  Derived per §4.1 and executed, not asserted:
  - dialog Close/Cancel, light: win #eef1f5 -> #88898c at t=0.43, 3.09:1,
  black ink 6.00:1
  - dialog Close/Cancel, dark:  win #0f1216 -> #616365 at t=0.34, 3.11:1,
  white ink 6.03:1
  - the eight SettingsDialog rows reproduce the disclosure's published values
  exactly (#868789 light, #6a6d73 dark), which is independent confirmation
  that the derivation in §4.1 is reproducible.

  §8 gains two bullets: the _QSS rule, and ONEUP-0027 §4.7 gaining win as a
  measured 3:1 surface — its current list has the danger family's banner borders
  against win but no focus pair there, because until this item nothing rested on
  it. That bullet also carries the ONEUP-0027 correction filed earlier today, so
  the filed finding now has a named home rather than only a roadmap note.

  Task 18 still owes: ONEUP-0072 from loop 5, ONEUP-0032 (a real loop 1), and the
  ONEUP-0027 citation pass. ONEUP-0076 has a second cold loop available and
  unspent — the run stopped on --max-loops 1, not on the document's cap of 2, and
  this fold-in added assertive text, which 4a-min says is where the next loop's
  findings come from.
  Infrastructure (2026-08-18): ROADMAP.md is migrated to the Ants roadmap store,
  which is now the source of truth for this project's roadmap. Recorded here
  rather than as a bullet of its own because it changes no file in this repo.

  roadmap_migrate reported: 112 elements written, 0 inserted, 106 unchanged,
  6 updated, 0 orphaned, 0 ids allocated, 1 section, 11 history rows.
  export_slug "oneup", project_id 6, store at
  ~/.local/share/ants-terminal/roadmap.sqlite (machine-global, not per-project).
  Verified against a pre-migration count of the markdown: 40 planned + 2
  in-progress + 66 shipped + 4 considered = 112. roadmap_query now answers with
  source:"store" and its section index reconciles to the same 112.

  Two consequences a later session needs.

  1. roadmap_log op:"amend_headline" NO LONGER WORKS here. It refuses with
     unsupported_format: the headline is a store column and its locate key, so a
     markdown-only patch would be reverted by the next render. Verified by dry
     run. Status flips and body annotations are unaffected. To change a headline,
     edit the store.
  2. Every roadmap_log write now RENDERS all 112 items from the store over
     ROADMAP.md. So a hand edit to that file is not durable — it survives only
     until the next write. Treat ROADMAP.md as generated output.

  The migration itself did NOT rewrite ROADMAP.md: the file was byte-identical
  afterwards (sha256 11a66b2f…1bd42 before and after), because roadmap_migrate
  imports the markdown into the store and does not re-render on the way back.
  Progress (2026-08-19): review-contract loop 5 on ONEUP-0072 — the
  first cold read since the ONEUP-0101 split. 2 lanes, --max-loops 1.
  Q1 1 · Q2 2 · Q3 0 · Q4 0; 3 verified, 1 dismissed, 3 fixed, 1 filed to
  ONEUP-0108. Both lanes independently found INV-1 selecting @@REBOOT@@'s
  vocabulary by element COUNT, which §4.1 rules out — a kernel-only
  transaction is a one-element components field, so the prescribed
  assertion would have gone red on the commonest reboot there is. Also
  fixed: §4.1's "@@REMEDY@@ needs no call-site change" against §4.2's
  "touches every marker call site" — the live pre-joined payload emerges
  from the mandated emitter as one field, so the Skip-this-source button
  silently stops arming. Filed to ONEUP-0108: the retained Bash engine's
  empty cache code field, which INV-1's fallback there cannot word.
  ONEUP-0072 stays Draft with no open decision; a second cold loop is
  available and unspent. Next: ONEUP-0032 loop 1.
  Progress (2026-08-19): ONEUP-0032 gated — review-contract loop 8, 2 cold
  lanes, --max-loops 1. Q1 2 · Q2 3 · Q3 1 · Q4 2, 8 verified, 1 dismissed,
  8 fixed, 1 filed as ONEUP-0118. The first read since the ONEUP-0101 split
  reshaped its siblings; all eight were pre-existing draft defects. Both lanes
  led with §4.2 resolving OneUp's catalogue "beside" rather than inside the
  package. INV-8 was wrong twice over and running it settled both halves:
  pyside6-lupdate given a directory extracts nothing, and pyside6-lrelease
  drops every unfinished message, so its "non-empty catalogue" criterion
  passed on a 33-byte file that translates nothing. A second cold loop is
  available and unspent; the document stays Status: Draft. Next is the
  ONEUP-0027 citation pass; ONEUP-0064 owes a decision rather than a loop.
  Progress (2026-08-19, second entry): ONEUP-0032 converged by cap — loop 9
  ran, 2 cold lanes. Q1 1 · Q2 3 · Q3 1 · Q4 1, 6 verified, 1 dismissed, 6
  fixed. Both loops of a spec's cap are now spent.

  Loop 9's Q1 is a test that would have gone red on a correct implementation
  and that eight loops walked past: §7 rests the whole RTL gate on the pixel
  sample gui-smoke already takes, and shape_pixels picks its sampled third
  from `checked` alone, so a correctly mirrored switch puts the state shape in
  the third it does not inspect. §7 and §8 now take that third from
  QApplication.isRightToLeft().

  Three of the six landed on loop 8's own text: the packaging bullet
  instructed an install over a path that does not exist, INV-2's "one present"
  named neither of two materially different cases, and the deletion of
  ONEUP-0077's INV-5 replaced the guard with nothing — INV-9 now asserts both
  headless paths build a QCoreApplication.

  Collateral went 0/8 then 3/6, which is the documented stop signal as well as
  the cap; at ~450 lines size is not the cause, so the document is filed and
  shipped rather than split. Status stays Draft — no loop has come back empty
  — with no open decision and nothing verified and unfixed.

  Next: the ONEUP-0027 citation pass. ONEUP-0064 owes a decision, not a loop.
  Progress (2026-08-19): the ONEUP-0027 citation pass ran and Task 18
  has no gate left. Not a loop, so ONEUP-0027 stays Status: Reviewed
  and §11 gains no row. All three filed findings applied. The two from
  ONEUP-0076 loop 3 were one wrong model in two documents: _QSS carries
  QMainWindow { background: $win; } and no QDialog rule, so a dialog
  inherits the sheet and not that declaration and paints Qt's platform
  grey — #efefef in BOTH palettes, per 0076's measurement; only _HC_QSS
  pins it. ONEUP-0027 §2 and ui-and-accessibility.md §6.1 both now state
  the gap and name ONEUP-0076 §8 as the rule's owner, with §6.1's
  Do/Don't unchanged. The third was the _QSS edit itself: 0076 §8 hands
  it to whichever of ONEUP-0064 or ONEUP-0027 reaches the sheet first
  and neither had recorded owing it, so ONEUP-0027 §8 gains the bullet.
  The pass found a fourth of its own, and it is the one that would have
  cost an implementer: 0076 §8 declares focusfill and focusink to this
  spec as a class MEASURED ELSEWHERE, while §4.7 and INV-4 admitted only
  three routes to coverage and fail a key in none of them — 0076 lands
  first, so its own keys would have failed 0027's check on day one. §4.7
  and INV-4 now carry the fourth route. Also repointed ONEUP-0076 §8's
  citation of the dialogs note from §4.8 to §2. docs-check 19308 claims
  / 0 failed. Next: ONEUP-0064's open decision (the disclosure arrow's
  hover ink), and the unspent second cold loops on ONEUP-0072 and
  ONEUP-0076 whenever the user wants them spent.
  Progress (2026-08-19): ONEUP-0072 second cold loop run (document row 6, loop 2 of the run) — 3 lanes, Q1 1 · Q2 3 · Q3 0 · Q4 0, 4 verified and fixed, 3 dismissed. The spec cap of 2 binds and it is a CALM cap: none of the four findings landed on text this run wrote. The Q1: §4.1's "The engine keeps its English" claimed three of the five families and it is four — $REBOOT_REASON feeds both the marker and the summary's own echo, and REBOOT is the family §4.1 most tells the implementer to convert. All three Q2s were missing entries in §8, the commit-time doc-edit list: oneup-2.0.md §3 item 1 (the protocol-freeze clause, still narrow), testing.md §1's suite-table row for the retired differential-test.sh, and the scoping of marker-protocol.md §5.2's "never as the raw token". ONEUP-0072 stays Status: Draft — the run reached its cap without an empty loop. Filed not fixed: oneup-2.0.md's G1/G2 passage credits the payload conversion to ONEUP-0032. Commit e7436c4.
  Progress (2026-08-19): ONEUP-0076 second cold loop run (document row 4, loop 2 of the run) — 3 lanes, Q1 2 · Q2 3 · Q3 3 · Q4 1, 9 verified and fixed, 0 dismissed. Spec cap of 2 binds and it is a CALM cap: two of the nine landed on text a gate loop of this run wrote. The document is now 954 lines, past the range two cold reads comfortably cover — the number to weigh if it is ever gated again. Every published contrast figure was recomputed against the tree before the lanes ran and not one is wrong, including all twelve derived fills hex-for-hex and the §2.1 census (34 focusable / 18 with a :focus rule / 16 without). Both Q1s were scoping failures: INV-6 required the switch's state shape to clear 3:1 against the RESTING track, where white on #2ecc71 is 2.10:1 (red on day one), and §8 claimed ONEUP-0027 §4.7 has no focus pair on win when it measures the authored focus token there. The three Q2s were internal contradictions (the ghost hover border's owner, the matcher's fallback, and where the win pairs live). The best Q3, reached by all three lanes: §4.2's qualifier scheme left two surfaces with no unique ancestor, so the RepoManagerDialog Remove button would have taken a card-derived fill over rowcard — the 2.83:1 shape §4.2 warns about; #DialogButtons is named to close the second. ONEUP-0076 stays Status: Draft — the run reached its cap without an empty loop. Commit c91d089.
  Closed 2026-10-15 (Task 19 of
  docs/plans/ONEUP-0057-documentation-set.md). Step 1: every docs/*.md
  path named in docs/, CLAUDE.md and README.md resolves, except
  docs/standards/dialogs.md, which only the plan and this roadmap name
  as deliberately deleted; every item in oneup-2.0.md section 1 has its
  spec or a stated no-spec reason; tests/docs-check.py green. NOT run: a
  whole-set contradiction sweep (review-contract-set). The user chose to
  close without it, 2026-10-15. Step 2: findings were filed as found
  (the plan lists them). Step 4: CHANGELOG [Unreleased] entry added.

- ✅ [ONEUP-0060] **Pin PySide6 and PyInstaller in the AppImage build.**
  packaging/appimage/build-appimage.sh:22 runs `pip install --quiet
  pyinstaller PySide6` with no version constraint, inside a fresh venv, on
  every tagged release. Three consequences, all measured against the file
  on 2026-07-26: (1) the AppImage attached to a tag is NOT reproducible —
  rebuilding v1.4.0 tomorrow can bundle a different PySide6 than the one
  users downloaded; (2) a broken or compromised upstream release lands in
  users' AppImages automatically, with no gate; (3) it contradicts
  docs/standards/dependencies.md, whose known-incompatibility ledger
  assumes a version can be pinned away from — you cannot pin away from a
  bad version if you never pin at all. The RPM path is unaffected (it
  Requires python3-pyside6 and takes the distro's). Fix: pin both to an
  exact version in the build script (or a requirements file it installs
  from), and treat the bump as ordinary ledger-governed dependency work.
  Not fixable on frozen main; lands with the 2.0 packaging pass.
  Resolved (2026-10-01, v2; user chose pinning over tracking latest):
  packaging/appimage/requirements.txt pins the whole resolved set
  (PySide6 6.11.2 + parts, pyinstaller 6.22.3 + deps, all latest);
  build-appimage.sh and release.yml's window suite both install it
  (cefce46, 23cd819). A local build installed the set and froze the
  app; packing stalled on appimagetool's runtime download, so CI's
  first tag build is packing's first run. dependencies.md updated;
  its re-armed gate converged on loop 10 with no findings.
  **Layman:** The downloadable app is rebuilt against whatever version of its toolkit is newest that day, so two builds of the same release can differ — pin the versions so a release is reproducible.
  Kind: security.
  Source: in-session-2026-07-26 (ONEUP-0057 Task 3 gotcha sweep).

- ✅ [ONEUP-0061] **Migrate QSettings if 2.0 renames the settings organisation.**
  updater.py constructs QSettings("OneUp", "OneUp") at four sites (522,
  1008, 1299, 3698), which writes ~/.config/OneUp/OneUp.conf — verified
  present on this machine, holding geometry, repos_geometry, log_shown and
  tray_enabled. Every other artefact uses the app ID
  za.co.antsprojectshub.OneUp (desktop file, icon, metainfo) and runtime
  state uses ~/.local/state/oneup/, so the settings path is the one
  outlier. docs/standards/files-and-naming.md makes that inconsistency
  visible, and the natural 2.0 tidy-up is to switch the organisation to
  the app ID. Doing so with no migration silently resets every existing
  user's preferences: the tray toggle turns itself off, window geometry
  is forgotten, the text-size choice reverts. Requirement for 2.0: either
  leave the organisation string alone and document why, or copy the old
  keys across on first run before reading them. Whichever is chosen, the
  GUI suite needs a regression check that an old-format config is still
  honoured.
  Resolved (2026-10-12, v2 343c6d0): the organisation stays "OneUp", so
  the 1.x file is read unchanged; files-and-naming.md says why. Two
  gui-smoke checks lock it: a fresh process loads a 1.x OneUp.conf and the
  window honours every key, and every QSettings in oneup/gui names that
  file. Renaming it in window.py, theme.py or repos.py fails the suite.
  **Layman:** The app's saved preferences live under a folder name that doesn't match the app's official ID; tidying that up in 2.0 would silently wipe everyone's settings unless we copy them across first.
  Kind: implement.
  Source: in-session-2026-07-26 (ONEUP-0057 Task 3 gotcha sweep).

- ✅ [ONEUP-0062] **Silence the teardown tracebacks the GUI suite prints while passing.**
  Measured 2026-07-26: `QT_QPA_PLATFORM=offscreen python3 tests/gui-smoke.py`
  printed 56 Traceback / RuntimeError lines and exited 0. That figure was one
  observation — the count varies run to run and drifts as the suite grows, so
  `docs/standards/testing.md` §7 owns the measurement and how to take it. All of them are
  `RuntimeError: libshiboken: Internal C++ object (QProcess) already
  deleted`, raised from the lambda at updater.py:2461 (and the same shape
  at the other six QProcess sites). Cause: the QProcess is parented to the
  window, so when a test drops the window while a probe is still running,
  Qt deletes the child C++ object but the pending `finished` connection
  still fires into Python. The docstring at 2448 shows the author already
  considered teardown for incremental reads — the `finished` slot itself is
  the gap. Two reasons to fix rather than tolerate: (1) a passing suite
  must be silent, or a genuine regression hides in the noise, which is the
  rule docs/standards/testing.md will carry (ONEUP-0057 plan, Task 5); (2)
  the same ordering can bite in production if the user quits while an
  auth-status probe is in flight. Likely fix: disconnect (or guard the slot
  with a shiboken.isValid check) in closeEvent, plus a test assertion that
  stderr is empty. Not fixable on frozen main.
  **Layman:** The window tests print 56 alarming error reports and then say everything passed — which trains us to ignore errors, so a real one would slide straight past.
  Kind: test.
  Source: in-session-2026-07-26 (ONEUP-0057 gotcha sweep).
  Note (2026-07-26): the headline's "56" is a single observation, not a
  stable figure. Measured four times at `58ea3bc` the count was 30, 30,
  30, 31 — it varies run to run, because the tracebacks come from
  parented QProcess objects torn down in a non-deterministic order.
  `docs/standards/testing.md` §7 owns the measurement and its derivation;
  treat this bullet's number as the symptom that opened the item.
  Resolved (2026-10-01) by ONEUP-0204 (main b6469fb, v2 e1a8dfd), the
  guard-in-the-slot fix this item proposed, applied to all five probe
  slots. Production quit-mid-probe is covered by the same guard.

- ✅ [ONEUP-0066] **Correct the engine's abbreviated marker list when the Python engine replaces it.**
  update_system.sh's header comment lists the markers for a reader's
  convenience. Measured at b3ede2d while writing
  docs/reference/marker-protocol.md, three entries are wrong, and each
  would make somebody write a broken parser:

  - STEP_END is listed as `key|ok|skip|fail|detail`, implying five
  fields. It is three: `key|status|detail`, where status is one OF
  ok/skip/fail.
  - REPO is listed as `warn|reason`. It is `warn|duplicate|urls`, and
  the GUI reads that third field.
  - DONE is listed as `ok|errors`. `stopped` is a third value — and the
  one with a behaviour rule attached (the GUI must claim neither
  success nor failure).

  Not fixed at discovery: main is frozen (workflow standard 1), and none
  of the three is a defect in running code — the emitters and the parser
  agree; only the comment is stale. ONEUP-0054 replaces this file
  outright, so the fix belongs to the rewrite: the Python engine carries
  the corrected list, or drops the comment and points at the reference.
  Until then docs/reference/marker-protocol.md 7 records the drift and is
  the authority.
  Resolved (2026-10-01): delivered by the rewrite. The Python engine
  carries no marker list. oneup/engine/markers.py names
  docs/reference/marker-protocol.md as the contract and is the only
  emitter, which is this item's "drops the comment and points at the
  reference" option. The shell engine's comment is still wrong on both
  branches, in four entries rather than three (REBOOT too). It is not
  patched: on main, a comment edit in a shipped script is neither
  documentation nor a qualifying fix under workflow.md §1. On v2 that
  file is the fallback 2.1 removes. marker-protocol.md §7 already names
  all four and stays the warning until then.
  **Layman:** The update script has a quick summary of its own progress messages at the top, and three lines of it are out of date.
  Kind: doc-fix.
  Source: in-session-2026-07-26 (ONEUP-0057 Task 9, writing the marker reference).

- ✅ [ONEUP-0068] **Replace the orphaned-dialog scenario's sleep with a poll, and make its SKIP branch loud.**
  The scenario "an orphaned password dialog is reaped when the run ends"
  stages two background processes, then does a bare `sleep 0.5` IN THE
  SCENARIO BODY before pgrep-ing for their children. docs/standards/
  testing.md 6 forbids exactly this — poll for a condition, never sleep for
  a duration — and the scenario is the only place in either suite that
  breaks it.

  The second half is worse than the first: when the race is lost it prints
  "SKIP - could not stage the dialogs" and increments NEITHER pass nor
  fail. So a run that reports a green 205 can silently have made 203
  assertions, and nothing says so. A skip that costs coverage must be as
  visible as a failure.

  Fix: poll for the child pid with a ceiling (the pattern the rest of the
  suite uses), and make the give-up path a FAIL — if the fixture cannot be
  staged, the test cannot prove what it claims.
  Resolved (2026-09-27, v2): the scenario now polls up to 5 s for the
  staged dialog instead of sleeping, and a fixture it cannot stage
  counts as a FAIL instead of a silent SKIP. Red first: with the fixture
  sabotaged, the old code ended "Failed: 0" and the new code ends
  "Failed: 1". Green: Bash engine 359/0, Python engine 361/0. Test-only,
  so it stays on v2 (workflow.md §1.2).
  **Layman:** One test waits half a second and hopes; when the guess is wrong it quietly skips instead of failing.
  Kind: test.
  Source: cold-eyes-2026-07-26 batch 1, testing-standard lane HIGH.

- ✅ [ONEUP-0069] **Cover the DISK marker in the engine test suite.**
  The engine emits 23 markers via the `marker NAME "payload"` helper.
  `tests/run-tests.sh` asserts on 22 of them; **DISK** is the exception.
  It fires only from the pre-flight low-disk check, which no scenario
  arranges, so nothing proves the engine still produces it. The GUI half
  IS covered — `tests/gui-smoke.py` feeds `@@DISK@@|warn|/|512 MiB` and
  asserts the banner — which is what made the gap easy to miss: the
  marker looks tested when you grep the suite as a whole.

  Add a scenario whose mock puts a mount under the pre-flight threshold
  and assert the `@@DISK@@|warn|<mount>|<free>` line. Then delete DISK
  from `KNOWN_UNTESTED_MARKERS` in `tests/docs-check.py`, which fails the
  build if any other marker ever loses its coverage.

  Found by the cold-eyes pass on the documentation set, checking the
  claim in `docs/reference/marker-protocol.md`'s "What checks this" table
  that `tests/run-tests.sh` proves the engine emits each marker. It did
  not, for one of the 23.
  **Layman:** One of the messages the updater can send — the warning that your disk is nearly full — is never exercised by the automated tests, so a change could break it without anything noticing.
  Kind: test.
  Source: cold-eyes-2026-07-26 lane-6 (ONEUP-0057 documentation set).
  Progress (2026-08-03): the blocker is gone. This item needed a scenario to
  arrange a mount under the pre-flight threshold, which was impossible while
  `df` was unmocked — the engine read the real machine. The /test-audit sweep
  added a `df` mock to `setup_common` (reporting ample space) for a different
  reason: unmocked, a developer's nearly-full disk injected a real @@DISK@@|warn
  line into every system-step scenario. A DISK scenario can now overwrite that
  mock the way scenarios overwrite `zypper`, then drop DISK from
  KNOWN_UNTESTED_MARKERS in tests/docs-check.py. Still open.
  Resolved (2026-09-27, v2): the up-to-date scenario asserts no DISK
  line with ample space, then a df mock reporting 1 GiB free makes both
  engines warn for / and /var. KNOWN_UNTESTED_MARKERS is now empty, and
  marker-protocol.md's What-checks-this row matches. Bash 362/0, Python
  364/0, docs-check 0 failed.

- ✅ [ONEUP-0072] **Turn the engine's prose marker payloads into stable codes the window words itself.**
  Split out of ONEUP-0032 at its fifth cold-eyes loop: the item held two
  contracts, and every finding in loops 4 and 5 sat on this side of the seam.
  ONEUP-0032 keeps the catalogue machinery and right-to-left; this item takes
  the engine-to-window payload conversion.

  Every payload field the window renders as words becomes a stable code, and
  the wording moves to the window. Wider than
  docs/reference/marker-protocol.md section 5.1 currently reserves, and for a
  reason that is not translation: the window already re-derives STEP_END's
  meaning by matching English substrings in the engine's sentence, so the
  coupling is a live defect on its own.

  Also in scope: the desktop notification the two systemd timers raise, which
  the engine composes in English today and which never travels as a marker at
  all.

  Spec to be written; the cold-eyes log in docs/specs/ONEUP-0032-i18n.md
  loops 1 to 5 records what was already found and settled for it.
  **Layman:** Right now the update engine writes the English sentences you see on screen. Move that wording into the app so it can be translated — and so a reworded engine message stops silently changing what a task's badge says.
  Kind: refactor.
  Source: split out of ONEUP-0032 during its cold-eyes review, 2026-07-27.
  Spec written and reviewed (2026-08-03): docs/specs/ONEUP-0072-marker-codes.md,
  Status Reviewed. Three cold-eyes loops of its own (24, 22, 20 verified;
  1, 0, 1 dismissed), on top of loops 1-5 taken as part of ONEUP-0032 before
  the split. Loop 3 converged BY CAP, not clean — section 11 carries the tail
  and recommends splitting section 4 rather than running a fourth loop, since
  the document reached 654 lines.

  Ordering settled by the user the same day: this item lands BEFORE ONEUP-0032,
  between the engine rewrite and translation. Both specs had claimed the other
  must land first. docs/design/oneup-2.0.md section 5.2 owns the order and now
  places this item in its diagram, which it had never done.

  Three contract decisions an implementer needs and would otherwise invent:
  the REBOOT reason carries two disjoint vocabularies (four joinable components
  from the transaction log, plus two standalone reasons), status still decides
  the badge for fail and skip while the code decides it only for ok, and the
  marker emitter must take its fields as separate arguments — today's takes a
  pre-joined payload, so the one-place pipe guard INV-2 requires is otherwise
  unimplementable. That last one touches every marker call site.

  Scope is wider than docs/reference/marker-protocol.md section 5.1 reserves;
  that reference, oneup-2.0.md section 5.1 and testing.md section 5 are all
  amended in the same commit as the code.
  Progress (2026-08-05): cold-eyes gate two loops in, session ended cleanly, still Draft. Loop 1: 24 verified, all fixed (3 criticals — INV-4 asserted ONEUP-0077's contract and was false on landing day; §4.1 misread _step_badge's skip branch; the only table of concrete REBOOT codes held English prose). Loop 2: 25 verified, 24 fixed, 1 surfaced, 0 criticals. Run state and both loops' fix ledger are committed at docs/reviews/ONEUP-0072-RESUME.md and docs/reviews/ONEUP-0072-fix-ledger.md — read the RESUME before re-reviewing anything; do NOT re-run a loop to rediscover what is written there. ONE OPEN QUESTION FOR THE USER, written into §4.3 as a marked block: §4.3 routes @@REBOOT@@'s was/were agreement through Qt's plural form, and measured against PySide6 6.11 that works only where a catalogue exists — with none loaded translate() returns the source verbatim, and 2.0 ships English only, so as written this item would regress wording the engine gets right today. Three ways out are stated; the choice is the user's. Loop 3 is owed, but 597->812 lines across two loops and a 15-collateral-vs-10-draft split mean splitting §4 may beat looping again.
  User 2026-10-02: pulled forward with ONEUP-0032, which depends on it — do this
  next after ONEUP-0146 and ONEUP-0226, ahead of the other 2.0 features.
  Blocked (2026-10-02): needs ONEUP-0054 stages 8 and 9 first. The window
  still launches the Bash engine by default (paths.engine_argv, ONEUP_ENGINE
  unset), and spec §6's last row has that engine frozen emitting prose, so
  converting now puts ONEUP-0108's fallback on every badge of an ordinary run.
  Spec §3's first row says the same: the conversion follows the rewrite's gate.
  User chose to do the stage-8 real run (G6) now; stage 9 then this item.
  Status note (2026-10-02): this spec and ONEUP-0108's both still read Draft
  after their review runs ended at the cap. documentation.md §3 says Draft
  forbids implementation; review-contract says a capped spec takes the ready
  value (ONEUP-0032 was set Reviewed on that ground today). Set both to
  Reviewed, or ask the user, before building them after ONEUP-0054 stage 9.
  Shipped 2026-10-02 on v2 with ONEUP-0108, in one commit per the gated
  plan: every worded marker field is a code, the window holds the
  English, the differential harness is retired. Engine 416/0, window
  590/0, local-CI green in 4m25s.

- ✅ [ONEUP-0074] **A run the user stopped notifies "Already up to date".**
  Found while writing docs/specs/ONEUP-0072-marker-codes.md; filed by that
  spec's section 10 as out of its scope, because section 3.2 forbids it
  re-wording anything it converts — its gate is that behaviour did not
  change, so it carries the wrong sentence across unchanged.

  The engine already knows. update_system.sh emits marker DONE "stopped"
  when STOP_HONOURED is true, deliberately claiming neither success nor
  failure. Twenty lines further on, the end-of-run notification block
  falls through four cases -- errors, a non-zero installed count, either
  changed flag, else "Already up to date" -- and has no stopped branch at
  all. So an interrupted run that installed nothing before it stopped is
  announced as needing nothing.

  Small, because nothing needs discovering: the verdict exists at the
  point the notification is built (the same function has STOP_HONOURED in
  scope), and the window holds @@DONE@@'s verdict in _done_status. It
  needs one more branch and its sentence -- something on the order of
  "Update stopped -- the steps that ran are in the log."

  FOLDED INTO ONEUP-0077 on 2026-08-03. That decision went the way this
  bullet anticipated: ONEUP-0072's section 4.4 was split out, and the new
  item rebuilds the same four-case fall-through in the window, so the
  stopped branch is written there rather than twice. This bullet stays as
  the record of the defect and its measurement; the work is ONEUP-0077's
  and its INV-1 is the test named below. main is frozen and this does not
  qualify (nobody is blocked from updating), so it is 2.0 work either way.

  Test: a scenario in tests/run-tests.sh that stops a run at a step
  boundary and asserts the notification text is not "Already up to date";
  today the suite's _notify_case coverage checks the three reachable
  texts and never exercises the stopped path.
  Fixed 2026-10-02 by ONEUP-0077: a stopped timer run notifies 'Update
  stopped' and names its log, and @@DONE@@ outranks the exit status.
  **Layman:** If you stop an update part-way, the desktop notification says everything was already up to date — which is not what happened.
  Kind: fix.
  Source: oneup-0072-cold-eyes-loop-3-2026-08-03.

- ✅ [ONEUP-0077] **The window builds the timer notification, instead of asking the engine for it.**
  Split out of ONEUP-0072 on 2026-08-03, on the user's decision. That spec's
  section 11 recommended splitting section 4.4 rather than running a fourth
  cold-eyes loop: it had converged by cap at 654 lines, and every collateral
  critical in its loop 3 landed in section 4.4 or the ordering paragraph beside
  it. ONEUP-0072 keeps the payload conversion -- the three fates, the shape of a
  code, where the wording lives.

  This is a different job that happens to touch the same code. The conversion
  turns engine payloads into codes; this item stops the two headless entry points
  passing --notify and has the window compose the notification itself, from
  @@CHECK@@, @@INSTALLED@@, @@REPO_SKIPPED@@ and @@DONE@@. Three consequences the
  parent spec had already worked out and that come across intact: both paths must
  start passing --log= (they are the only engine runs the window starts without
  one, and the failed-run text names the log file); both must capture the
  engine's output, which today they do not -- they read only its exit status; and
  the firing rules travel with the text, because they are not in the markers.

  ONEUP-0074 folds in here. A run the user stops notifies "Already up to date",
  because the end-of-run fall-through has no stopped branch even though the
  engine emits marker DONE "stopped" twenty lines above it. ONEUP-0072 section
  3.2 forbade itself repairing that -- its gate was that behaviour did not change
  -- but this item is rebuilding the same four-case fall-through in the window,
  so fixing it here costs one branch instead of writing that code twice.

  Needs no application object, which is what made it cheap to land early: nothing
  on either headless path touches Qt. The sentences are ordinary Python tables
  until ONEUP-0032 marks them, and the notification is notify-send. Same slot in
  oneup-2.0.md section 5.2 as ONEUP-0072: after the engine rewrite, before
  translation.

  Test: a scenario asserting a stopped run's notification is not "Already up to
  date" -- today the suite's _notify_case coverage exercises the three reachable
  texts and never the stopped path.
  **Layman:** The weekly background check and update currently let the engine write their desktop notification; the window will write it instead, so there is one place that turns results into sentences.
  Kind: implement.
  Source: split-from-oneup-0072-2026-08-03.
  Cold-eyes gate run 2026-08-03: three loops on this document's own bytes
  (the split's provenance row carries no assurance), 20 → 23 → 20 verified,
  all fixed. `Status: Reviewed`, converged by cap rather than clean — draft
  defects fell 21 → 8 → 6 while collateral ran 0 → 15 → 12, so it was filed
  and shipped rather than looped a fourth time. At 377 lines size was not
  the cause and no split was warranted. Nothing is left verified and
  unfixed; the only carried item is INFO (no numeric streaming budget).
  Two invariants were added by the review — INV-6 (capturing the engine's
  output must not stop it reaching the terminal and the journal) and INV-7
  (`@@DONE@@` outranks the exit status, because a stopped run exits zero).
  ONEUP-0082 was filed from it.
  Shipped 2026-10-02 on v2: both timer paths drop --notify, pass a
  --log= under the window's log folder, echo the engine's output line by
  line and raise the notification from markers.NOTIFICATIONS. INV-1 to
  INV-7 tested and each seen red. The spec's test recipe now names
  paths._resolve_engine, which stage 9 put in place of _find_engine.

- ✅ [ONEUP-0082] **Nothing prunes the run-log directory, and ONEUP-0077 starts adding to it weekly.**
  `~/.local/state/oneup/logs/` is only ever read by `updater.py` —
  `_latest_run_log` globs it and nothing deletes anything. Harmless today
  because a log is written only when the user runs an update from the
  window. `docs/specs/ONEUP-0077-headless-notification.md` gives the two
  headless timer paths a `--log=` under the same directory, so a weekly
  timer starts adding ~52 files a year unattended. Small, but unbounded and
  nobody's job. Decide a retention rule (age or count) and apply it where
  the directory is created. Found while cold-eyeing 0077, which states the
  gap rather than claiming cover it does not have.
  **Layman:** Update logs pile up forever; once the weekly timer writes one each run, they need a tidy-up rule.
  Kind: enhancement.
  Source: cold-eyes-2026-08-03 ONEUP-0077 loop 2.
  Decision (2026-08-07, user): the retention rule this bullet asks for is a
  SETTING, not a hard-coded constant -- "auto-deletes after X number of days
  that the user can specify". So the open question above (age or count) is
  answered: AGE, in days, user-editable.
  Shape it as the other background behaviours are (SettingsDialog rows, a
  QSettings key, a plain-English description), with a sane default so the
  control is a refinement rather than a requirement -- a user who never opens
  Settings must still get pruning. 30 days is the obvious default and covers
  ~4 weekly timer runs plus manual ones.
  Two things to get right, both cheap and both easy to miss:
  * prune where the directory is created, so it runs on EVERY path that
  writes a log (window run, --check timer, --update timer), not only the
  GUI one.
  * never delete the log of a run that is still going, nor the one
  _latest_run_log is about to read; age alone does not exclude either,
  since a long run's log is old by its own start time.
  Measured 2026-08-07 on the reporter's machine: 6,278 bytes of directory
  entries in ~/.local/state/oneup/logs, from a handful of days of manual runs
  -- so the growth is real before the weekly timer adds to it.
  Priority note (2026-08-12, in-session): worth doing EARLY in 2.0
  rather than at its position. ONEUP-0077 starts writing a run log every week
  on machines where nobody opens the app, and nothing prunes the directory —
  so this is a slow leak on real users' disks that gets harder to fix
  politely the longer it runs, because by then people have thousands of files
  and any cleanup has to decide what it is allowed to delete. Raised as a
  suggestion to the user; they have not ruled on the ordering.
  Ordering decided by the user 2026-08-12: this moves EARLY in 2.0,
  ahead of its previous position. The reasoning they accepted is the
  asymmetry, not the severity — pruning written before ONEUP-0077 starts its
  weekly writes is "delete files older than N", while pruning written after a
  year of them has to decide which of a user's thousands of files it may
  delete, on their machine. Same outcome, harder problem. The work still
  waits its turn to be built; what is settled is where it sits in the queue.
  Decided (2026-09-18, user): 2.0.0. ONEUP-0077, on the 2.0 list, is what starts
  filling the log folder weekly, so this goes with that work.
  Resolved (2026-10-12, v2 a457602): paths.log_dir_ready, which every
  log-writing path calls, prunes logs older than the user's choice
  (Settings > This machine > Keep logs: 7/14/30/90/365 days, default 30).
  Age is mtime. The log run.state names and the newest update-run log are
  always kept. gui-smoke checks each rule, and each was proven to fail when
  its rule was removed.

- ✅ [ONEUP-0108] **The window's wording tables, and what it shows for a code it has never heard of.**
  The window half of ONEUP-0072, split out on 2026-08-12 under
  ONEUP-0101 because the combined document stopped being reviewable —
  its fourth cold loop spent 4 of 6 findings repairing loop 3's own
  fixes.

  Contract: `docs/specs/ONEUP-0108-window-wording.md`. It owns where
  the English lives (`oneup/gui/markers.py`), the two fallback forms
  and the rule for choosing between them, the arity rule, and every
  reader of a converted marker — including the three side-channel
  `@@HINT@@` readers that sit nowhere near the marker handler.
  ONEUP-0072 keeps the engine half: which field becomes a code (§4.1)
  and the wire shape of one (§4.2).

  **Lands in the same commit as ONEUP-0072, never on its own.**
  `docs/reference/marker-protocol.md` §5 requires the payload
  conversion to be one deliberate versioned change across engine,
  window and both suites; two bullets, one commit, both flip together.
  A window that words codes an engine still sends as prose renders the
  no-wording-for-this fallback on every run.
  **Layman:** The app keeps every sentence a user reads in one place, and always says something readable even when the update engine reports something this version doesn't recognise.
  Kind: refactor.
  Source: in-session-2026-08-12, splitting ONEUP-0101.
  Progress (2026-08-12): spec written and gated the same day.
  review-contract ran three loops, 2 cold lanes each — Q1 5 · Q2 5 ·
  Q3 6 · Q4 1, all 17 verified, 0 dismissed, all fixed, no deferred
  tail. **Status stays Draft: no loop returned empty**, so calling it
  Reviewed would be the false assurance the gate itself caught twice in
  ONEUP-0072.

  The run stopped at the loop cap, and the shape says why that is not
  a size problem: at 473 lines it is well under the parent's 859, and
  four of loop 3's five findings were this run's own collateral, all
  four in one structure — §4.4's render table and the §4.3 bullets
  describing it. An ordinal reference into that table rotted three
  times across three loops; every row is now cited by content instead,
  which is the structural remedy.

  Worth knowing before implementing: three of the invariants are new
  and have never been through a fourth loop. INV-2 pins @@REBOOT@@'s
  was/were agreement on the number of elements RENDERED (known
  components plus inlined unknown codes), not on known components —
  the mixed case is what distinguishes them. INV-3 pins a single known
  standalone reason rendering its own sentence. Both guard seams the
  parent's review kept re-finding.
  Shipped 2026-10-02 on v2 with ONEUP-0072: the window's code tables,
  the two fallback forms, the reboot render rows and was/were branch.
  INV-1 to INV-3 tested and seen red.

- ✅ [ONEUP-0117] **Give ONEUP-0108 INV-1 a case for an empty code field.**
  Filed by ONEUP-0072's loop 5 rather than fixed, because it is a contract
  addition to a document with its own gate, not a sentence that can be
  corrected in passing.

  The facts, verified today. `update_system.sh` has 21 `end_step` call sites
  and exactly one passes no `detail`: `end_step cache ok` (the cache step's
  success). It therefore emits `@@STEP_END@@|cache|ok|` — an EMPTY third
  field. ONEUP-0072 §4.1 rules that out for the converted engine ("an empty
  code field is not a legal payload", the cache step emits `done`), so the
  case only arises in the combination ONEUP-0072 §6's last row describes:
  the retained Bash engine run against a converted window, which is frozen
  at the switch-over and deliberately supported.

  The gap. ONEUP-0108 INV-1 requires a code with no entry to render
  "something readable and non-empty", and its test asserts the rendered text
  "contains every unknown code it was fed". With an empty field there is no
  code to name, so both §4.3 fallback forms — which name the code — are
  unsatisfiable, and the assertion is vacuous rather than failing. Neither
  document says what the badge shows.

  ONEUP-0072 §6's row is already narrowed to state the empty field and to
  name ONEUP-0108 INV-1 as the owner, so the pointer exists; what is missing
  is a decision about what the window renders. Likely shapes: treat an empty
  code field as its own case with a fixed sentence, or fold it into the long
  form with wording that does not depend on naming a code.

  Pick this up with ONEUP-0108's next gate. That document is Status: Draft
  with four loop rows and is not currently queued for one, which is why this
  is a bullet rather than a note in a plan block.
  Resolved (2026-10-12, v2 874b8a6): the window already badged an empty
  code "Result unknown" and the suite already asserted it (156c8cc). The
  spec now says so: ONEUP-0108 §4.3 has the empty-field case and INV-1's
  test line names the check. No gate: the amendment only records shipped,
  tested behaviour.
  **Layman:** The frozen old engine sends one blank answer the new window has no words for. Decide what it should say.
  Kind: doc.
  Source: review-contract-2026-08-19 loop 5 on ONEUP-0072, filed not fixed.

- 🚫 [ONEUP-0142] **Four collections in `oneup/gui` need a type annotation mypy cannot infer.**
  `repos.py:216` (`enable`, `disable`) and `banners.py:60` (`safe`, `risky`) are
  empty list literals whose element type mypy cannot infer. Harmless today and
  only worth doing if ONEUP-0139's question is answered yes; filed so the two are
  not re-discovered separately.
  Dropped (2026-10-12): this was worth doing only if ONEUP-0139 answered
  yes, and the user decided on 2026-10-11 that OneUp takes no type-checking
  posture. Nothing reads these annotations, so there is nothing to fix.
  **Layman:** Four empty lists that a type checker cannot work out the contents of on its own.
  Kind: chore.
  Source: check-code --tree 2026-08-31 (mypy var-annotated).

- 🚫 [ONEUP-0149] **The Python engine's re-exec target may not resolve, turning "no inhibitor" into "no run".**
  `_reexec_under_inhibitor` re-execs `sys.executable -m oneup.engine`, which
  resolves only if `oneup` is importable from the re-exec'd interpreter's path.
  Nothing packages it that way yet, and QProcess gives the engine the window's cwd.
  The probe two lines above proves `systemd-inhibit` works and proves nothing about
  the re-invocation — while the block's own docstring says a failure here must
  degrade to "no inhibitor", never to "no run". This became reachable on more paths
  when the --size --hold exclusion was fixed on 2026-08-31, so it is worth closing
  before stage 9's packaging. Guard with `importlib.util.find_spec` and set
  PYTHONPATH to the package root before the exec.
  Closed without a code change (2026-10-02, ONEUP-0054 stage 9 step 5):
  the re-exec loses the package in no launch shape the switch leaves. Every
  shape carries the package root in the ENVIRONMENT (env PYTHONPATH=...),
  which the re-exec inherits. Measured with the suite's own inhibitor
  scenarios (a mock systemd-inhibit that execs its command): the checkout
  default, env PYTHONPATH=<repo> python3 -m oneup.engine, all pass (393/0);
  the AppImage's copied-out tree, env -u LD_LIBRARY_PATH PYTHONPATH=<copy>
  python3 -m oneup.engine with the suite run from /, both inhibitor
  scenarios pass. The RPM's oneup-engine wrapper uses the same env
  PYTHONPATH=<dir> form and was not driven through the suite separately.
  A guard for a path nothing reaches is not owed.
  **Layman:** A safety step could stop the update from starting at all.
  Kind: fix.
  Source: review-code 2026-08-31, lane engine-driver.

- ✅ [ONEUP-0192] **Two dead or misleading guards left over from the Bash engine.**
  `update_system.sh` sets `WINDOW_PID=$PPID` and documents it as "the window". That
  holds only because `--size` skipped the shutdown-inhibitor re-exec; now that the
  `--size --hold` path IS inhibited (ONEUP-0165), `$PPID` on that path is the
  `systemd-inhibit` parent, which forks rather than execs. Latent rather than live,
  but the comment is now wrong and the value is used for the hold. Separately
  `oneup/engine/repos.py`'s `FAILING` module global is vestigial: the Bash needed it
  to avoid a subshell, which Python does not have, and the function returns it
  anyway with every caller using the return value. Neither is a zombie under
  review-code's own test — no contract promises either as an entry point — so they
  are filed here rather than reported as dead code.
  Resolved (2026-10-11): FAILING is a local list in find_failing_repos.
  WINDOW_PID's comment now states the --size --hold exception; the code is
  kept as is, because the ONEUP-0238 scenario records that the Bash
  fallback keeps that defect on purpose (the window never starts it).
  **Layman:** Two leftovers that read like safety checks but are not doing anything.
  Kind: chore.
  Source: review-code 2026-08-31, lanes engine-shell and engine-steps.

- ✅ [ONEUP-0215] **v2's security.md names the window's methods as Updater.* that now live in oneup/gui modules.**
  Found by ONEUP-0107's review-contract run on coding.md (loop 1),
  which fixed the same class in coding.md on v2. security.md on v2
  still names Updater.restart_services, Updater.rollback,
  Updater.restart_now and Updater._service_units (its §1 table, the §4
  code block and §5), and §4's block says "updater.py, the
  module-level _ALIAS_RE". On v2 updater.py is a 21-line shim: the
  functions are module-level in oneup/gui/banners.py and
  oneup/gui/rollback.py, and _ALIAS_RE lives with repos.py. main's
  copy is true of main (workflow.md §9 third binding): fix v2's copy
  only. testing.md carries the same class (Updater._check_app_update,
  Updater._query_auth_status) and is next in ONEUP-0107's queue, so
  its own review takes it.
  Resolved (2026-10-11): already fixed by 4978ecc (ONEUP-0187, v2 half).
  Re-checked on v2: security.md names banners.restart_services,
  banners.restart_now, banners._service_units, rollback.rollback and
  oneup/gui/repos.py's _ALIAS_RE, each found at that home; the only
  Updater.* left is a dated loop-log row, a record left as written.
  **Layman:** A security rule points at code by names from before the window was split into parts, so a reader looks in the wrong file.
  Kind: doc-fix.
  Source: review-contract-2026-09-28 coding.md loop 1 (out of scope).

- ✅ [ONEUP-0217] **v2's CLAUDE.md §4 forbids backticking a v2-only path in a scanned document, which every v2 standard does.**
  Found by a cold lane on files-and-naming.md (ONEUP-0107, loop 7) as an open
  question. CLAUDE.md §4 on v2 says no document tests/docs-check.py scans may
  backtick a path that exists only on v2, because its §9 check fails an
  unresolvable path. On v2 those paths resolve, so the check passes, and
  coding.md, testing.md, files-and-naming.md, ui-and-accessibility.md and
  workflow.md on v2 all backtick oneup/ paths. The paragraph is main's text,
  merged in unchanged. Fix on v2 only: say the rule binds main's copies, and
  that v2's copies may name the package (workflow.md §9 decides the branch).
  Resolved (2026-10-11): c1340de on v2 only. CLAUDE.md §4's pointer and
  .claude/rules/docs-v2-paths.md now say the rule binds main's copies;
  v2's copies name package files freely, and the rule bites on v2 only
  for an edit workflow.md §9 sends to main.
  **Layman:** A rule in v2's guide for Claude says the standards may not name the new package's files, but on v2 they all do and the checker is happy — the rule was written for main.
  Kind: doc-fix.
  Source: review-contract-2026-10-01 files-and-naming.md loop 7.

- ✅ [ONEUP-0218] **The signing-key hint shows users "repository", which wording-and-translation.md §2.1 forbids.**
  Both engines emit "A repository signing key is out of date…" (update_system.sh,
  oneup/engine/steps.py) and tests/gui-smoke.py asserts that text. The
  standard's model message now reads "A source's signing key…". The natural
  place to fix it is ONEUP-0108's code-to-sentence map, which rewords every
  hint in the window anyway; changing the engines' prose before ONEUP-0072
  would break gate G2's byte-identical marker stream. main is frozen, so a
  1.4.x fix there is the user's call.
  Decided (user, 2026-10-01): fix in 2.0 only, through ONEUP-0108's
  code-to-sentence map. No 1.4.x change; main keeps the old wording.
  Resolved (2026-10-11): 5d1177c on v2. Both signing-key hints and the
  key-only banner say "source"; gui-smoke 5c asserts it, proven red
  then green. The dialog and the package-conflict hint are filed
  separately.
  **Layman:** One error message uses a technical word our own wording rules say to replace with "source".
  Kind: fix.
  Source: review-contract-2026-10-01 wording-and-translation.md loop 5 (surfaced).

- ✅ [ONEUP-0219] **ONEUP-0032's spec §4.2 cites wording-and-translation.md §7 for a claim §7 no longer makes.**
  §4.2 says the catalogue directory is resolved "from the package's own
  location", which makes every layout find it "by the same relative path
  (wording-and-translation.md §7)". §7 now defers to files-and-naming.md §4,
  which says the loader finds HERE/oneup/translations/ through paths.py,
  and tests/imports-test.py fails on __file__ anywhere under oneup/ but
  paths.py. Fix at the spec's own gate, before ONEUP-0032 is built.
  Resolved (2026-10-11): a7be0e2 on v2. §4.2 now names the built
  loader's default, paths.py's TRANSLATIONS_DIR (HERE/oneup/translations/),
  defers each layout's placement to files-and-naming.md §4, and ties the
  no-__file__ rule to imports-test.py INV-4. No gate: code already exists.
  **Layman:** A plan document points at a rule that has since moved, and disagrees with where the rule now lives.
  Kind: doc-fix.
  Source: review-contract-2026-10-01 wording-and-translation.md loop 5 (out of scope).

- ✅ [ONEUP-0220] **testing.md §5 invariant 2 requires a plain-English @@HINT@@, which ONEUP-0072's codes make false.**
  Once ONEUP-0072 lands a HINT payload is an identifier, not text
  (wording-and-translation.md §5). Check that testing.md is on ONEUP-0072's
  list of files the codes change updates, or reword invariant 2 to "a hint".
  Resolved (2026-10-11): already fixed by 156c8cc (ONEUP-0072 + ONEUP-0108),
  which reworded v2's invariant 2 to "emits a @@HINT@@ the window words in
  plain English". main's "plain-English @@HINT@@" is true of main's engine
  and stays (workflow.md §9 third binding).
  **Layman:** A test rule still expects English text in a message that a planned change turns into a short code.
  Kind: doc-fix.
  Source: review-contract-2026-10-01 wording-and-translation.md loop 7 (out of scope).

- ✅ [ONEUP-0221] **Move every document's review loop log into its own file, as the user's history rule requires.**
  The user's document rules (2026-10-01) say history that does not serve a
  document's purpose moves to its own file, linked. A Cold-eyes loop log is
  review history. documentation.md §4 currently requires every standard to
  carry one, and tests/docs-check.py enforces it and balances its counts.
  Doing this means amending documentation.md §4 (a standard: rule 14 gate),
  teaching docs-check to read the log from docs/reviews/<doc>-loop-log.md,
  and moving the logs. The global documentation.md §9.1 already defines the
  pointer form: heading plus one-line pointer, rows in the record.
  Resolved (2026-10-11): 7c952e8 and de5a695 on v2. The nine standards and
  the marker reference keep their loop-log heading and a one-line pointer;
  rows moved verbatim to docs/reviews/<name>-loop-log.md. documentation.md
  §4 requires the form, docs-check reads the records and fails a section
  with neither rows nor a resolving pointer. Gated: review-contract loop
  13, converged; its one out-of-radius finding filed as ONEUP-0257. v2
  only (a tests/ change); main keeps inline logs until the 2.0.0 merge.
  Specs keep their rows inline.
  **Layman:** Each rule document carries a long record of past reviews that readers do not need; it should live in a separate file instead.
  Kind: doc-fix.
  Source: user-request-2026-10-01.

- ✅ [ONEUP-0230] **Thinning backups gives no feedback on whether it worked.**
  Reported by the user 2026-10-02. `_thin_snapshots` / `_on_thin_finished` in
  oneup/gui/rollback.py (v2 only). User's choice 2026-10-02: a short message box
  when it finishes — success, or failure with the reason — closed with OK.
  Resolved (2026-10-11): on v2. Every thinning outcome ends in one message
  box closed with OK: the count, "none needed thinning", the engine's hint,
  or a warning naming the likely causes and the log folder. gui-smoke 5e
  asserts all four, proven red then green.
  **Layman:** After choosing to thin out backups you aren't told whether it worked or how many were removed.
  Kind: fix.
  Source: user-request-2026-10-02.

- ✅ [ONEUP-0238] **Update after "Show download size" never adopts the held engine on v2, so it waits out the hold and asks for the password again.**
  Measured on the user's real run, 2026-10-08, v2 from Konsole with
  ONEUP_HOLD_SECONDS=600. Size check authenticated at 09:25:42 and held;
  Update pressed at 09:32 stayed on "Working out the download size
  first" until the hold expired at 09:35:57, then a fresh engine started
  and prompted again. No go.request was ever written.
  Cause: _reexec_under_inhibitor (oneup/engine/__main__.py) re-execs a
  `--size --hold` engine under systemd-inhibit on purpose, so the window's
  QProcess pid (1850086) is systemd-inhibit and the engine that writes
  hold.state is its child (1850112). run._adopt_held_engine requires
  hold.state line 1 == proc.processId(), so it never matches and
  _wait_for_hold polls until the engine exits.
  v2 only: main's update_system.sh skips the re-exec whenever
  SIZE_STEP is set, so its held engine keeps the window's pid.
  Fix needs a choice against marker-protocol.md §8 and ONEUP-0044 §6
  (what hold.state line 1 means): the window accepting its own pid or
  that pid's direct child keeps both impostor refusals; the engine
  writing its parent's pid when ONEUP_INHIBITED changes the contract.
  Red first: the suites evidently run without a working systemd-inhibit
  or with ONEUP_INHIBITED set; find which before writing the test.
  Blocks the ONEUP-0054 flip (the confirming run goes through the hold).
  User, 2026-10-08: users must never be left watching a window where
  nothing seems to happen ("they will think nothing is happening and
  close the app"). Promised with the fix: whenever the window waits, it
  says what it is waiting for and roughly how long. Next item to work
  on after 0214 (user not yet asked to confirm the order).
  Resolved (2026-10-08, v2 17a978f): the re-exec passes on its own pid
  and the window's; hold.state line 1 is the pid the window started, and
  the hold watches the window (spec ONEUP-0054 §4.1.1, review-contract
  loops 12-13, converged). Why the suites missed it: every scenario
  pre-set ONEUP_INHIBITED, the ONEUP-0086 mock exec'd instead of forking,
  and the window suite faked the pid. New scenario red 419/2 at 7deb4f8,
  green after. The wait now shows "… 1m 5s so far." (gui-smoke). Still
  owed: a real run through the hold, which also confirms ONEUP-0054.
  Decided (user, 2026-10-08): the Update wait keeps "1m 5s so far",
  matching the app's other times, not the mock-up's "0:25 so far".
  The real Konsole run (size check, then Update) is still owed: on
  2026-10-08 the 94 waiting updates went to the 1.4.6 test on main
  instead, so it waits for the next batch of updates.
  2026-10-10: the attempted confirming run missed the hold (Update
  came about 4.5 minutes after the size check, past the 120 s ceiling);
  see ONEUP-0054. Next try: press Update within two minutes, and check
  that the run continues in the size check's log file.
  **Layman:** If you check the download size and then press Update, OneUp sits on "Working out the download size first" for up to two minutes and then asks for your password a second time.
  Kind: fix.
  Source: user-real-run-2026-10-08.
  Lanes: engine, gui.

- ✅ [ONEUP-0259] **One package model for the window: each update's name, versions, size and live state, shared by every layout.**
  Part 1 of 3 split from ONEUP-0239 (user, 2026-10-12), built first.
  Holds the data the three layouts show; no layout of its own.
  User decisions, 2026-10-12: live per-package states are wanted,
  which needs one new engine marker: a second, named exception to
  the 2.0 marker freeze (marker-protocol.md section 5.1), landed in
  its own commit with both suites. Flatpak sizes stay blank until
  ONEUP-0241 has measured a real update.
  Measured 2026-10-12 without root: the cached repository data
  (/var/cache/zypp/raw/<alias>/repodata, primary.xml) carries each
  package's download size as <size package=...>, and is refreshed
  together with zypper's own index. Spec next (write-spec).
  Spec: docs/specs/ONEUP-0259-package-model.md, Reviewed 2026-10-12
  (review-contract, two loops to the spec cap, 17 findings fixed). Next:
  build it with write-code. Two measurements stay open and the spec
  says so: where zypper puts the skipped-repository warning in XML
  mode, and whether flatpak update -y can exit 0 after one app fails.
  Resolved (2026-10-12, 52325d4): built to its spec. CHECK_ITEM gains
  bytes and repo, a new PKG marker carries each package's state, and
  oneup/gui/packages.py holds the model ONEUP-0239's layouts will read.
  Sizes come from zypper's cached repository data under --sizes. Still
  unmeasured, as the spec says: zypper's XML-mode warning stream, and
  whether flatpak update -y can exit 0 after one app fails.
  **Layman:** Every package waiting to update is listed with its old and new version and its download size, and each one shows waiting, downloading or installed as the update runs.
  Kind: feature.
  Source: split-from-ONEUP-0239-2026-10-12.
  Lanes: engine, gui.
  Splits-from: ONEUP-0239.

- ✅ [ONEUP-0239] **Nothing in the window moves or resizes: a fixed layout with per-step progress, one tabbed details area, and a status line.**
  User feedback, 2026-10-08: buttons and boxes move and resize as detail
  appears (a row's package list opening pushes everything down), which
  reads as unprofessional. Rule wanted: everything fixed in place, and
  the layout caters for any extra detail.
  User's idea: steps side by side, each with its own log and progress
  bar, plus a status bar saying exactly what is happening.
  Recommended to the user instead (not yet decided): keep the five
  rows, fixed height, each with a thin progress bar of its own; one
  fixed-size details area below with a tab per step (All, System,
  Flatpak, ...) that replaces both the per-row package lists and the
  log; a status line at the bottom. Five columns leave each about
  phone-width, so package names and versions wrap or clip, worse with
  large text. Offered to sketch both for comparison.
  Spans the window's layout, the run view, theming and accessibility,
  and has a real design choice: apply spec-format.md section 1 first.
  User direction, 2026-10-10: for 2.0.0, move away from the log-style
  view altogether. Show the updates the way Discover does (each package
  with its versions and size, a total), but not Discover's layout,
  which the user finds boring. This replaces the tabbed-log idea above:
  the details area becomes a structured package view, with the raw log
  kept behind a link. Open for the design: where per-package download
  sizes come from (zypper's dry run gives only a total; PackageKit and
  libzypp know each package's size), and what the view shows while a
  run is in progress. Sketches next, before any spec.
  Decided (user, 2026-10-10): build all three sketched layouts and
  let the user pick one in Settings. Sketches:
  https://claude.ai/artifact/Hyayn8bEhpqa3TFzRqHZXm (private). A, rows
  plus a tabbed package list; B, a step rail with a package board and a
  size-weighted bar; C, a big-type "now" spotlight with Up next and
  Done lists. All three keep the toggles, the palette, a fixed layout
  and the raw log behind a link. Design note: the three should share
  one package-and-progress model so each layout is only a view of it,
  and every layout carries the same accessibility and theme checks.
  Spec next (spec-format.md section 1).
  User, 2026-10-10: clicking a package shows its details in a modal
  dialog (Discover's inline panel moves things, which the user does not
  want): what it is (About) and what changed (changelog), where
  available. A package with neither shows no info button at all.
  Measured here without root: zypper --no-refresh info gives summary,
  description, upstream URL and installed size (libavcodec62 from
  Packman). rpm --changelog gives the INSTALLED version's notes for
  openSUSE packages (zypper has them) but nothing for Packman's
  libavcodec62. The NEW version's notes are not cached (no other.xml in
  /var/cache/zypp/raw); they need the downloaded rpm or the repo's
  other.xml. The design must say which. Also: Discover's per-package
  figures are INSTALLED sizes (libavcodec62: 14.8 MiB, matching
  zypper's Installed Size), which explains its 48.5 MiB total against
  zypper's 17.5 MiB download.
  Split (user, 2026-10-12) into three, built in order: ONEUP-0259
  the package model and its data (first), this item the three
  fixed layouts plus the Settings choice, ONEUP-0260 the package
  details dialog. Same day the user chose: live per-package states
  (one new marker, a named freeze exception, owned by ONEUP-0259);
  What changed only once downloaded or installed. This item's spec
  waits for ONEUP-0259's.
  Spec: docs/specs/ONEUP-0239-fixed-layouts.md, Reviewed
  2026-10-12 at the cap (two loops, 21 verified, all fixed). The
  user settled four calls the same day: one fixed message strip,
  the log swaps in place, a layout change applies at once, Rows is
  the default. Ready to build with write-code.
  Progress (2026-10-12): build started on branch oneup-0239-wip (commit
  9c823f5), v2 untouched. Done: PackageModel.unsubscribe, ElidedLabel,
  SizeLink, package_views (in-place item model, LinesDelegate, counts,
  SizeStrip), TaskRow forms and per-row bar, MessageStrip, LayoutHost,
  RowsLayout. The window does not start yet: window.py and run.py still
  call TaskRow's removed pieces. Next: wire window.py and run.py, then
  RailLayout, SpotlightLayout, layout_btn, stylesheets, tests, docs.
  Measured: Qt's default item drawing shows two of a card's three lines,
  so spec §9's reason for rejecting custom card painting is false;
  LinesDelegate hands each line to Qt's own drawing. Record it as a
  write-spec Step 8 amendment in the finishing commit. INV-1 seen red on
  today's window (35 movements); INV-2 was green there and still needs a
  break-and-restore red.
  Progress (2026-10-12, later): commit 7ef45f8 on oneup-0239-wip
  (local; v2 untouched). The window starts and runs in Rows, Rail and
  Spotlight; switching mid-run keeps the run's state (INV-6 green).
  gui-smoke.py forward: 787 passed, 6 failed, all INV-1. Rows/Rail: the
  status column narrows 178 -> 91 px at the "finished with every banner"
  stage (something in the action bar or footer widens). Spotlight: 36
  movements from the check stage, the large-type status growing 15 ->
  23 px (font applied late?). "Stages showed every banner and Stop" fails
  in all three; the test's own staging may be at fault. Not yet run: the
  -reverse pass since _fit_minimum, i18n-check.py (INV-12 will flag the
  "\n".join card text; INV-11 needs MessageStrip's setFixedHeight added and
  task_row.py's entry dropped), run-tests.sh, local-CI. Still to do: INV-2
  break-and-restore red, spec §8 doc edits, §9 amendment (LinesDelegate),
  CHANGELOG line, merge to v2, push, flip. Noted, outside this item: the
  theme styles no scrollbars, so the log and package views show the
  platform's plain ones.
  Built (2026-10-12): pushed to v2 at 0f1dd00; spec Implemented;
  CHANGELOG line written. INV-1 fixed in the window: Check is no longer
  shown before Stop is hidden; the empty-page sentence no longer turns
  on height-for-width. Rail cards now stay inside their grid cell.
  local-CI green: gui-smoke 794/0, -reverse 795/0, run-tests 466/0, i18n
  13/0. The planned §9 amendment was not made: Qt's default drawing
  measured 3 of 3 card lines, so §9's claim holds. Not flipped to
  shipped: roadmap_log refuses while ONEUP-0260, split from this item,
  is open.
  Shipped (2026-10-12): its last open part, ONEUP-0260 (the
  package details dialog), shipped in 119c802.
  **Layman:** Buttons and boxes stay put however much detail appears; each step gets its own progress bar and its own log tab.
  Kind: ux.
  Source: user-real-run-2026-10-08.
  Lanes: gui, theme.

- ✅ [ONEUP-0240] **The Check for updates button shrinks when it becomes Stop; keep its width and keep the red.**
  User feedback, 2026-10-08: the button narrows to fit "Stop" during a
  run, and the big Run button widens to fill the gap. Keep one width for
  both texts (the wider of the two, in every language and at large
  text); keep the red Stop colouring, which the user liked. Same rule
  as the fixed-layout item filed with it.
  Resolved (2026-10-12, v2 37bd741): Check and Stop share one minimum
  width, the widest of "Check for updates", "Stop" and "Stopping…",
  re-measured on any style or font change. Run no longer resizes during a
  run; Stop keeps its red. gui-smoke checks the widths at normal and
  doubled font size.
  **Layman:** While an update runs, the Check for updates button turns into a smaller red Stop button; it should stay the same size.
  Kind: ux.
  Source: user-real-run-2026-10-08.
  Lanes: gui.

- ✅ [ONEUP-0260] **Package details dialog: About and What changed for one package, opened from any layout.**
  Part 3 of 3 split from ONEUP-0239 (user, 2026-10-12), built after
  the layouts. A modal dialog (user, 2026-10-10), never an inline
  panel. A package with neither About nor What changed shows no
  info button. User decision, 2026-10-12: What changed shows only
  once the package has downloaded (from the downloaded package
  file) or installed (rpm --changelog); no repository change notes
  are fetched. About comes from zypper --no-refresh info (no root).
  See ONEUP-0239's body for what was measured.
  Progress (2026-10-12): spec docs/specs/ONEUP-0260-package-details.md
  written and gated (review-contract, 2 loops, 22 findings fixed;
  Status Reviewed). Build step 1 of 5 done in 6c56860: the Qt-free
  oneup/gui/package_details.py plus tests in tests/parsers-test.py
  (129/0, red seen first). Remaining, in order: (2) details_dialog.py
  with DetailsStore (baseline rpm -q first and synchronous, then
  zypper info via QProcess; notifies subscribers) and
  PackageDetailsDialog (#Log text box, Close in #DialogButtons);
  window owns the store, kills its fetch on quit only. (3) wire the
  three layouts: the mark in each name callable (Rows: Package
  column), AccessibleTextRole in PackageItems, activated opens the
  dialog, layouts also subscribe to the store; current-item focus
  fill in LinesDelegate. Plan for the fill colours: QSS
  selection-background-color/selection-color on the three views,
  derived in theme.focus_keys (source logbg) and hc_focus_keys
  (source card), plus a focus_report row. (4) gui-smoke scenarios
  for INV-1, 4-8 with mock zypper/rpm on _BIN; docs per spec §8;
  CHANGELOG line. (5) ./local-CI.sh green, push, then flip this and
  ONEUP-0239.
  Shipped (2026-10-12) on v2: 5f988f2 DetailsStore and
  PackageDetailsDialog; 22fb14a the mark, activation and current-item
  focus fill in all three layouts, with gui-smoke scenarios for INV-1
  and INV-4 to INV-8 (red seen first: six deliberate breaks, each
  targeted check red); 119c802 docs per spec §8 and the CHANGELOG
  line. Pushed with local CI green: engine 465/0, parsers 129/0,
  gui-smoke 827/0 and 828/0 right-to-left.
  **Layman:** Clicking a package opens a window saying what it is and, once it has downloaded, what changed in the new version.
  Kind: feature.
  Source: split-from-ONEUP-0239-2026-10-12.
  Lanes: gui, engine.
  Splits-from: ONEUP-0239.

- ✅ [ONEUP-0241] **Flatpak apps show no download size; find out whether Flatpak can report one.**
  User feedback, 2026-10-08: the system row has Show download size, the
  Flatpak row has none. Check whether flatpak can report a download
  size for pending updates without root and without downloading (e.g.
  remote-ls --updates with a size column), and how reliable it is,
  before promising anything.
  Progress (2026-10-12, Flatpak 1.18.4, measured without root):
  `flatpak remote-ls --user|--system --updates --columns=application,
  branch,download-size` lists pending updates with a size and downloads
  nothing. But that column is the WHOLE app's compressed size, not the
  update's: com.brave.Browser shows 221.1 MB download, 518.3 MB installed.
  Flatpak fetches only changed objects (or a static delta), so a sum is an
  upper bound, often far above the real download. The real figure should be
  in the transaction table `flatpak update` prints before it asks to
  proceed; not verified, because nothing was pending here. Open: whether to
  show "up to N MB", or measure that table on a machine with pending
  Flatpak updates first. Asked the user.
  User, 2026-10-12: measure first. The next time Flatpak updates
  are pending, compare remote-ls download-size with what flatpak
  update really downloads, then decide. Until then the package
  view (ONEUP-0259) shows no size for a Flatpak app.
  Measured (2026-10-14, Flatpak 1.18.4, run 2026-10-14_104241.log):
  flatpak update's own transaction table prints each size as "< N MB",
  the same upper bound remote-ls gives, so Flatpak itself knows no real
  figure before it downloads. It also lists Locale refs remote-ls
  --updates omits. The bounds summed to 2906.8 MB (user 950.2, system
  1956.6); the machine received 115.4 MB over the whole Flatpak step
  (rx_bytes, all interfaces, appstream refresh included), so the bound
  was about 25 times the real download. Outcome: no usable pre-download
  size exists, so OneUp keeps showing none ("Download: not known"). No
  code change.
  **Layman:** OneUp tells you how much the system update will download, but not how much the Flatpak apps will.
  Kind: investigate.
  Source: user-real-run-2026-10-08.
  Lanes: engine, gui.

- ✅ [ONEUP-0244] **Run v2's full suites on Ubuntu 22.04 before the 2.0 release build.**
  The release workflow builds and tests on ubuntu-22.04. 1.4.6's build
  hung there for six hours because a test drove a tool (util-linux
  `script`) whose older version behaves differently (ONEUP-0243). v2
  has no CI on push, so its Python engine and window suites have never
  run on 22.04. Run them in an ubuntu:22.04 container (the same way
  ONEUP-0243 was proved) before tagging 2.0.0, and fix anything that
  assumes a newer tool or Python.
  Shipped 2026-10-15 (b5c8e7c). v2 at 3051e6b in
  catthehacker/ubuntu:act-22.04 with Python 3.14.8: every suite green
  (engine 510, gui-smoke 859 and 860 reversed, service 76, the rest
  170), no fixes needed. release.yml gained the system service suite it
  had been missing. Run again only if a later v2 change adds a tool
  dependency.
  **Layman:** Check the new 2.0 app passes its tests on the older Linux that GitHub builds releases on, so the 2.0 release doesn't stall the way 1.4.6 did.
  Kind: test.
  Source: in-session-2026-10-10.

- ✅ [ONEUP-0245] **Put Recenter back in the main window's header on v2 until the window opens centred after a reboot.**
  User request, 2026-10-10: ONEUP-0064 moved Recenter from the header
  into Settings (spec docs/specs/ONEUP-0064-interface-redesign.md,
  "This machine" row), on the grounds that it is a Wayland workaround.
  The user needs it often because the window is off-centre after every
  reboot (ONEUP-0246), so one click in the header beats two via Settings.
  Temporary: once ONEUP-0246 is fixed, ask whether it goes back.
  Touches window.py's header row, settings_dialog.py's This-machine
  row and focus chain, and gui-smoke's INV-1/INV-6 checks that place
  recenter_btn in SettingsDialog. main already has it in the header.
  Resolved (2026-10-10, v2): header is Settings, Recenter, About;
  Recenter's row left SettingsDialog and its focus chain. gui-smoke red
  645/2 on the two new checks before the header line, green 647/0 after.
  CHANGELOG's ONEUP-0064 entry corrected (three buttons, not two).
  Departs from spec ONEUP-0064's This-machine row by the user's request;
  the spec is left as written, since this is temporary.
  **Layman:** The Recenter button goes back on the main window, so putting the window back in the middle is one click again.
  Kind: ux.
  Source: user-request-2026-10-10.
  Lanes: gui.

- ✅ [ONEUP-0246] **The window is not centred when it first opens after a reboot.**
  User report, 2026-10-10: after every reboot the window has to be
  recentred by hand. Not yet investigated: which branch, whether it is
  the autostart launch or any first launch, and where KWin puts it.
  First step: ask the user what they see, then locate-defect.
  See memory: Qt cannot place its own window on Wayland; Recenter uses
  KWin scripting (placement.kwin_recenter).
  Research (2026-10-10), four sibling projects read; checked here:
  v2's window.py has no showEvent and calls restoreGeometry in
  __init__, so nothing places the main window at start (a normal
  launch, or the first show from the tray after an autostart
  `--tray`). On Wayland that leaves KWin's own placement.
  Model to copy: LocalWebServerManager src/lwsm/mainwindow.py
  (showEvent, eventFilter, _restore_position) and src/lwsm/placement.py,
  which says it was transcribed from OneUp's placement.py. Measured
  there on real KWin: a KWin script run 0 ms after show is ignored;
  first Expose plus one event-loop tick works; 50 ms fallback. It also
  hardens run_kwin_script (one 3 s deadline, private state dir, unload
  before load, checks org.kde.KWin is on the bus). Ants_Terminal
  instead centres on every first show after 150 ms. No project records
  a reboot-specific cause. Open choice for the user: always centre
  (Ants_Terminal) or restore the last position (LWSM).
  Decided (user, 2026-10-10): open where it was last left, size
  included. On Wayland the app cannot read its own position (LWSM
  ADR-0007; Qt reports 0,0), so the chosen route is a KWin window rule
  for OneUp with position and size set to Remember, written once by
  OneUp (kwinrulesrc, then KWin reconfigure). Rejected: OneUp asking
  KWin for the position at hide/close and replaying it (more code, a
  new D-Bus channel); size only (not what was asked). Test the rule by
  hand on the user's machine before building it in. Also: geometry is
  saved only in closeEvent, so Quit from the tray (QApplication.quit)
  never saves it.
  Measured 2026-10-10 on the live Plasma 6.7.5 Wayland session, no user
  needed (LWSM's method: run a window, ask KWin by script, read the
  journal). A OneUp rule already exists in ~/.config/kwinrulesrc
  (position and size = Remember, written by hand 2026-07-21,
  position=100,100). A probe window with OneUp's desktop file name,
  moved by script to 333,222 and closed, reopened at 333,222, and a
  fresh process opened there too: KWin remembers, but only in memory.
  kwinrulesrc was not written on close, on destroy or on exit, and has
  not changed since 2026-07-21. After a reboot KWin reads 100,100 from
  disk, which is the off-centre spot the user reports. Size was not
  applied either (500x428 window, rule says 560x760). So the chosen
  rule route does not survive a reboot here. Back to the user with the
  alternative: OneUp asks KWin for its frame at hide and quit, saves
  it, and replays it at show (LWSM's timing: first Expose plus one
  tick, 50 ms fallback).
  Decided (user, 2026-10-10, replacing the same day's KWin-rule choice
  after the measurement above): OneUp remembers its own place. At hide
  and quit it asks KWin by script for its frame and reads the answer
  from the journal (proven here: the 2026-07-23 probe and today's),
  saves it, and at show asks KWin to put it back. Correction to what
  the user was told: LWSM only does the PLACING half (showEvent, first
  Expose plus one tick, 50 ms fallback, size in the script, clamp to
  clientArea); it never reads a position under Wayland
  (placement.position_is_readable) and keeps size and maximised state
  only. The read-back half is OneUp's own and needs its own tests.
  Also still owed: Quit from the tray saves nothing (closeEvent only).
  Built 2026-10-10 (v2): placement.main_frame_position (KWin script
  print, read back from the journal by a per-call marker, 1.5 s cap)
  and placement.kwin_restore_position (clamped to the target screen's
  KWin.PlacementArea, size kept); Updater._remember_geometry from
  closeEvent and _quit_requested (Quit from the tray now saves), and a
  replay on every show (first Expose plus one tick, 50 ms fallback).
  gui-smoke red 650/6 with only the placement half in, green 656/0;
  local-CI green. Live KWin probe, same functions, plain test window:
  replay landed exactly (400,300 and 700,350), off-screen 9000,9000
  clamped to 3240,1636, read-back about 10 ms, None once hidden.
  Found: kwin_recenter and center_on_parent pass workspace.PlacementArea,
  undefined on Plasma 6 (works only because undefined acts as 0).
  Research (2026-10-10, KWin v6.7.5 source): Remember values never
  reach kwinrulesrc since KWin 6.1 (commit d2d92cdf removed the
  setRules() save path; RuleBook::save writes RuleBookSettings, which
  Rules::update never touches); no bugs.kde.org report found. Size
  Remember fails when position is Remember too: bug 526560. Wayland
  xdg-session-management is in KWin 6.7, but Qt 6.11.2 here speaks
  only the older xx protocol (needs Qt 6.12) and the restore id is
  private Qt API, out of PySide6's reach.
  Left open until the real app is seen reopening in place after a
  restart. The hand-written OneUp rule in ~/.config/kwinrulesrc still
  exists and will place the window first; removal is the user's call.
  2026-10-11: user chose to delete the hand-written OneUp rule. Removed
  from ~/.config/kwinrulesrc (Konsole rule kept; copy of the file
  before the edit at ~/.config/kwinrulesrc.oneup-bak-2026-10-11) and
  KWin reconfigured. User will restart OneUp from Konsole and report
  after the next reboot whether it reopened in place.
  2026-10-11, the KWin side: user chose to report the Remember bug
  and send a fix. Work tree /mnt/Games/Scripts/Linux/kde-kwin (outside
  this repo), branch fix-remember-persist off Plasma/6.7. New
  integration test testPositionRememberPersists: red on unchanged code
  (config kept 42,42 after a move to 50,42), green with the fix
  (WindowRules::update copies an updated rule into its RuleSettings).
  testShortcutApply and testShortcutApplyNow fail here with and without
  the fix (machine setup). Developer packages installed for the build
  are listed in kde-kwin/installed-for-kwin.txt, for removal later.
  2026-10-11: KWin fix committed locally (kde-kwin/kwin, branch
  fix-remember-persist). State, decisions and next steps for filing
  the KDE bug and merge request: /mnt/Games/Scripts/Linux/kde-kwin/SUBMISSION.md.
  Still owed by the user: restart OneUp from Konsole, then report
  after the next reboot whether it reopened in place.
  Progress (2026-10-11): KDE bug 526933 filed; the KWin fix opened as
  merge request plasma/kwin!10090 (ported to master; master needs newer
  Plasma libraries than Tumbleweed ships, so KDE's CI tests it there).
  State and next steps: kde-kwin/SUBMISSION.md.
  Progress (2026-10-11): patched KWin installed from OBS repo
  home_milnet_kde-fixes (priority 80): kwin6 and libkwin6 6.7.5-3.1;
  the rules code is in libkwin6. Verified after a re-login: a test
  Remember rule for KCalc wrote the dragged position to kwinrulesrc on
  close; test rule removed. Still owed: after the next reboot, ask the
  user whether OneUp reopened in place; if yes, flip shipped.
  Resolved (2026-10-11): after a reboot at 13:11 with the patched
  KWin installed, the user reports OneUp (v2 checkout, tray autostart)
  opened in the middle of the screen without being moved. KWin probe:
  main frame at 1448,482, size 945x1151, equal to the saved frame_pos
  in ~/.config/OneUp/OneUp.conf. That saved spot is itself the centre,
  so this reboot does not tell the replay apart from KWin's own
  centring; the replay itself was proven by the 2026-10-10 live probe.
  **Layman:** After a restart, OneUp should open in the middle of the screen without you having to move it.
  Kind: fix.
  Source: user-report-2026-10-10.
  Lanes: gui.

- ✅ [ONEUP-0247] **Message boxes opened with QMessageBox's static helpers skip centring, so on Wayland they land in the screen's corner.**
  User screenshot, 2026-10-10: About, then Check for updates, showed
  "You're on the latest version (1.4.7)." at the top-left of the screen,
  away from the window. app_update.py calls QMessageBox.information(win,
  ...) directly, so center_on_parent never runs; only boxes built by hand
  (window.py show_about's box) go through _center_child. The static
  helpers are used on both branches (git grep for
  QMessageBox.information/warning/question/critical in updater.py on
  main and oneup/gui on v2). gui-smoke's ONEUP-0034 INV-6 check covers
  QDialog subclasses only, which is why it stayed green.
  Fix on main first if it qualifies under workflow.md section 1, then
  merge (memory: a fix goes to main by kind).
  Resolved (2026-10-11): an application-wide event filter, installed in
  main(), centres every QMessageBox that has a parent as it is shown, so
  all the static-helper call sites are covered without touching them.
  main 12fced5 (updater.py), v2 f5a8099 (placement.py, app.py), merged in
  70ebbf7. gui-smoke check red on its own assertion before (main 401/1,
  v2 657/1), green after; local-CI green on both. Not yet seen on the
  live Wayland desktop.
  **Layman:** Small pop-up messages should appear over the OneUp window, not in the corner of the screen.
  Kind: fix.
  Source: user-screenshot-2026-10-10.
  Lanes: gui.

- 🚫 [ONEUP-0248] **Check for updates and show the download size without a password, the way Discover does, through PackageKit.**
  User question, 2026-10-10: Discover checks automatically and shows
  sizes (Flatpak too) with no password; OneUp asks for one.
  Research (2026-10-10, upstream source plus this machine): Discover
  never runs zypper. It asks packagekitd (root) over D-Bus.
  PackageKit's GetUpdates, GetDetails and GetUpdateDetail run no polkit
  check (src/pk-transaction.c), and SIMULATE transactions skip
  authorisation. openSUSE's standard polkit profile allows
  system-sources-refresh for the active user. Measured as the user, no
  prompt: pkcon get-updates found 24 Packman updates; a simulated
  update_packages via PackageKitGlib summed download-size to
  18,336,450 bytes. On Tumbleweed the zypp backend's update is a dup
  (doUpgrade). Flatpak: flatpak remote-ls --updates
  --columns=application,branch,download-size needs no root.
  Found on the way: OneUp's --check reads zypper --no-refresh, so it
  said 0 updates today until PackageKit's refresh updated the shared
  cache; the check can be stale by days.
  Catches: PackageKit's dup does not allow vendor change, OneUp's does,
  so the quoted size can differ; packagekitd holds the zypp lock while
  it works (idle exit 15 s here); a timer with no active session cannot
  RefreshCache. Needs a design choice (and spec-format.md section 1):
  it touches the engine's check and size actions, the hold (ONEUP-0044),
  markers and the window.
  User, 2026-10-10: also show each package's size, as Discover
  does, not only the total. Asked whether Discover needs a password to
  INSTALL updates. Measured on this machine (pkaction, polkit-default-
  privs profiles): org.freedesktop.packagekit.system-update is
  auth_admin_keep:auth_admin_keep:yes in the standard and easy
  profiles (this machine runs "easy local"), so the active local user
  updates with NO password; only the restrictive profile asks.
  package-install (new packages) asks (auth_admin_keep). So a
  passwordless Update through PackageKit is in scope too, for the
  system step; orphans, cache, firmware and Flatpak need their own
  checks. Discover's 48.5 MiB against zypper's 17.5 MiB for the same
  24 updates is not yet explained (guess: full package size against
  delta downloads; unverified).
  User asked 2026-10-10: does PackageKit lack things OneUp works
  around? What OneUp's system step does (oneup/engine/steps.py,
  repos.py, __main__.py): dup --allow-vendor-change on Tumbleweed;
  ONEUP-0094's CDN retry when mirror routing fails a download; a
  per-repository refresh bounded by timeout, with a broken repository
  skipped for the run and restored after; a named snapper snapshot
  with its rollback number; reboot advice and services to restart;
  plain hints for disk full, GPG keys and conflicts. Known PackageKit
  gap: no vendor change. The rest not yet measured against
  PackageKit. Leaning (to confirm in the design): PackageKit for the
  check and the size, where nothing is installed; keep OneUp's own
  path for the install so none of the above is lost.
  Superseded (user, 2026-10-10) by ONEUP-0249: OneUp's own system
  service instead of PackageKit. The research above carries over.
  **Layman:** OneUp checks for updates and shows how big the download is without asking for your password, like openSUSE's own updater.
  Kind: feature.
  Source: user-request-2026-10-10.
  Lanes: engine, gui.

- ✅ [ONEUP-0249] **A OneUp system service, installed with OneUp, that checks, sizes and installs updates for authorised users without a password prompt.**
  Decided (user, 2026-10-10): build our own root service rather than
  use the existing Passwordless setting (ONEUP-0023) or PackageKit,
  after both were offered. PackageKit stays installed for Discover.
  The service must keep everything OneUp's system step does today
  (vendor change for Packman, ONEUP-0094 download rescue, repository
  skip-and-restore, named snapshot, reboot advice, plain failure
  hints; see ONEUP-0248's notes) and may refresh the update lists in
  the background so Check is never stale.
  User's security brief: only authorised individuals may update, plus
  whatever hardening the design finds. Starting points: polkit action
  per operation (query, size, install) with a OneUp-owned group;
  a narrow D-Bus API with no arbitrary package names or commands;
  systemd sandboxing; audit log of who ran what; shares the zypp lock
  with packagekitd.
  Needs a spec (spec-format.md section 1: security boundary, several
  subsystems, hard to reverse) and review-contract before building.
  Open: AppImage cannot install a system service by itself; the
  design must say how that path gets it. First placed in 2.1 by the
  2026-09-18 rule; moved to 2.0.0 the same day (below).
  Supersedes ONEUP-0248.
  Decided (user, 2026-10-10): a second service beside PackageKit, not
  a replacement. Offered the replacement; declined after the cost was
  shown (Discover and its notifier, PackageKit-gstreamer-plugin and
  simple-scan depend on it here; 46 members on its main D-Bus object).
  The service serves OneUp only. To apply updates it stops packagekit
  first, as the engine does today (repos.release_zypper_lock, systemctl
  stop packagekit). Design must note packagekitd is D-Bus activated, so
  Discover can start it again mid-run; the zypp lock should then make
  it wait, which the spec should confirm.
  Decided (user, 2026-10-10): moved to 2.0.0. "v2.0.0 is supposed to
  be a whole new way of running the app and the service falls within
  that." This overrides docs/design/oneup-2.0.md section 1, whose list
  closed when the engine rewrite started, and changes section 3 item 4
  (the privilege split: the engine authenticates once). That design
  document owes an amendment adding this item and the new boundary,
  gated by review-contract, alongside this item's own spec. G7 then
  waits on this item too.
  Progress (2026-10-14): spec docs/specs/ONEUP-0249-system-service.md
  written and Reviewed (review-contract, 2 loops, 27 verified and fixed,
  cap reached; the user waived a further review). User decisions that
  day: Discover's polkit rule (org.freedesktop.packagekit.system-update)
  for the whole run, replacing the earlier approved-group idea; the
  AppImage keeps sudo; the service replaces the Passwordless setting on
  packaged installs; background refresh split out as ONEUP-0279.
  oneup-2.0.md amended (section 1, section 3 item 4, section 5.2). Next:
  the spec's section 4.12 measurements, then building.
  Decided (user, 2026-10-14): no separate review-contract run on the
  oneup-2.0.md amendment (dc5cbd4). It restates decisions the spec's own
  two-loop review already read. Recorded as no gate under CLAUDE.md rule 14.
  Progress (2026-10-14): build slice 1 landed. oneup/engine/rootops.py
  holds the §4.2 table; every root call site but the spec's exclusions
  now goes through privilege.root / root_argv. INV-4's scenario is in
  tests/run-tests.sh, seen red on a drifted row and on a call site
  hand-building its argv again. Sudo route unchanged except one thing:
  a non-digit ONEUP_REFRESH_TIMEOUT is now refused by the table instead
  of by timeout(1); security.md §4.7 updated. Next: route.py (§4.7).
  Progress (2026-10-14): build slice 2. oneup/engine/route.py's
  engine_route(environ) answers spec §4.7's table, and privilege.sudo_init
  now chooses the route once, before the first root command
  (privilege.chosen_route). Until the service client lands, the service
  route is unreachable: an interactive auto run says so in one line and
  falls back to sudo; ONEUP_BACKEND=service or ONEUP_NONINTERACTIVE=1 ends
  the run. run_engine pins ONEUP_BACKEND=sudo so the suite never reaches a
  real installed service. Next: the service and its client (§4.3-§4.9),
  tests/service-test.py, and §4.12's measurements.
  Progress (2026-10-14): slice 3 landed. oneup/service/ (sessions, polkit check, caps, job
  files under /run/oneup/, relay, Stop, idle exit, SIGTERM, audit) and its client,
  oneup/engine/service_client.py, behind privilege.root(), root_stream() and
  actions.auth_status. tests/service-test.py (private dbus-daemon, fake polkit, mocks)
  locks INV-1/2/3/5/6/7/9/14/15 and joins ./local-CI.sh; run-tests.sh adds INV-8, 11,
  12 (every engine module), 13 and 16's engine half. Unit, D-Bus policy and activation
  files are in data/, the launcher in packaging/rpm/. Still owed: the RPM installing
  them, the window (§4.10, INV-10, INV-16's window half), README and CHANGELOG, and
  §4.12's three measurements on a real install.
  Gotcha for the RPM slice (2026-10-14): data/oneup-service.service hard-codes
  ExecStart=/usr/libexec/oneup-service, and run-tests.sh's INV-13 case pins that string.
  On Leap 15.x %{_libexecdir} is /usr/lib, so the spec must install the launcher at the
  path the unit names, or rewrite the unit's ExecStart at build time (and the INV-13
  check with it). The launcher also hard-codes /usr/share/oneup.
  Progress (2026-10-15): slice 4. The window (§4.10): the AppImage's
  engine gets ONEUP_BACKEND=sudo (INV-10); timer runs pass
  ONEUP_NONINTERACTIVE=1 (INV-16); on a service install Settings shows one
  line instead of Passwordless, automatic updates follow CanUpdate, and the
  window offers once to remove an old drop-in. Its sudo -n -l check is the
  window's one sudo call; security.md §1.1 now names it. The RPM installs
  §4.8's four files (launcher at the literal /usr/libexec path, owning that
  directory only where %{_libexecdir} differs), Requires python3-jeepney and
  dbus-1, and never stops or restarts the service: no %preun, because a stop
  waits on the running job, which could be the zypper removing OneUp.
  README and CHANGELOG updated. Still owed: §4.12's three measurements and
  the by-hand runs in §7, on a real install.
  Measured (2026-10-15), spec §4.12 item 1: holds. RPM built from v2
  582c909 and installed. Over SSH to localhost (logind session
  Remote=yes Type=tty Active=yes, no polkit agent), the engine's
  service_client.open_session(interactive=True) was refused
  NotAuthorized with reason `challenge`, not `dismissed`; CanUpdate
  answered `no` there and `yes` from the desktop session. §4.7's sudo
  fallback can tell the two apart.
  Blocked (2026-10-16) by ONEUP-0282: on SELinux the service route fails at its
  first Run. §4.12 items 2-3 and §7's by-hand runs wait for that fix.
  Unblocked (2026-10-16): ONEUP-0282 shipped. §4.12 item 4 holds on
  the real system bus with the RPM rebuilt from v2 a3c73cd: three Runs
  in one session, all status 0, output pulled with Read. Next: one
  combined by-hand run (§4.12 items 2-3, §7) from the installed app.
  Measured (2026-10-16, run 2026-10-16_082648.log, installed RPM from
  v2 a3c73cd, app menu, desktop session): §7 holds. No password box at
  Show download size or at Run selected updates. ONEUP-0054's hold
  adoption held: one engine (--size=system --hold, pid 991059) sized
  at 08:27:09 and ran the update after the user pressed within two
  minutes, one log. All five steps ok; 126 packages including
  kernel-default 7.2.10; REBOOT yes (kernel-new graphics-driver-generic).
  §4.12 item 2: the kernel update passed (ESP holds the 7.2.10 entry and
  initrd) but ProtectHome=yes did not (filed separately). §4.12 item 3
  (Discover mid-commit) not measured: the commit finished before the
  user was asked to open Discover; owed on the next run with a commit.
  §4.12 item 3 attempt 2026-10-30 in the VM, inconclusive: Discover
  opened 13:30 during the commit and showed its own box "Update Issue:
  There was an issue during the update or installation process". The
  OneUp run kept installing afterwards (356, then 541 of 826), but the
  VM froze before the run ended and PackageKit's journal was never read,
  so whether PackageKit waits on zypp's lock is still not measured. See
  ONEUP-0283's note for the freeze.
  §4.12 item 3 measured 2026-11-01 in the VM: Discover opened at
  10:50:13 during a real commit (669 of 881). packagekitd started, its
  get-updates and resolve transactions failed within 4 ms each, and it
  quit at 10:50:38. It does not wait on zypp's lock, and it did not
  disturb the run, which finished clean. Journal:
  /mnt/Games/oneup-vmtest/real-new/j.log.
  2026-11-01: all four §4.12 measurements now hold, and the window run
  without a password box is recorded. One thing stays owed from spec §7:
  a real run from an SSH session on a packaged install, taking the sudo
  route and its password request. Item 1 measured only polkit's refusal,
  not that run. Do it in the VM, then flip.
  2026-11-01: the owed SSH run was made in the VM. The route falls back
  to sudo as §4.7 says, then the password request fails because no box
  can open there: filed as a new item on the 2.0.0 list, headed "From an
  SSH login with no desktop". Flip this once that item's real run over
  SSH passes.
  2026-11-03: the last owed check from spec §7 passed: a real run from
  an SSH session on a packaged install took the sudo route and its
  password request (ONEUP-0360's VM run,
  /mnt/Games/oneup-vmtest/ssh-0360.log).
  **Layman:** OneUp gets its own background helper, set up once when you install it, so authorised people can check for and install updates without typing a password each time.
  Kind: feature.
  Source: user-decision-2026-10-10.
  Lanes: engine, gui, packaging, security.
  Supersedes: ONEUP-0248.

- ✅ [ONEUP-0256] **The key-import dialog and the package-conflict hint still show users "repository" and "repo".**
  wording-and-translation.md §2.1 says a repository is a "source" to the
  user. ONEUP-0218 fixed the signing-key hints and banner. Still wrong on
  v2: banners._confirm_key_import's title and text ("Import the
  repository's signing key?", "A repository's signing key has changed…",
  "only do this for repositories you set up"), and oneup/gui/markers.py's
  package-conflict hint ("often a third-party repo … disable a
  conflicting repository"). v2 only, the same way as ONEUP-0218.
  Resolved (2026-10-11): the key-import dialog's title and text and the
  package-conflict hint now say "source". v2 only, following the
  2026-10-01 decision on ONEUP-0218. Two gui-smoke checks, red then green.
  User, 2026-10-12: the 2026-10-01 decision stands. The
  word changes in 2.0 only; 1.4.x keeps "repository".
  **Layman:** Two more messages use the technical word "repository" where the app elsewhere says "source".
  Kind: fix.
  Source: in-session-2026-10-11 (found while fixing ONEUP-0218).
  Lanes: gui.

- ✅ [ONEUP-0257] **documentation.md §7 says to fix every actionable severity, which a question-tagged review cannot apply.**
  §7's bullet "Fix every actionable severity — critical, high, medium, low.
  Only informational findings are left" sits two bullets below the one
  saying review-contract emits no severity scale; its findings carry
  [Q1]-[Q4] instead. A conformer running the current gate cannot tell
  which verified findings it lets them leave, and the "1 info" outcome
  word below invites writing one off. Global CLAUDE.md rule 14 says every
  verified finding is fixed. Both lanes found it. Also check §7's "Polish
  only ... stop" against that rule (a lane's open question). A direction
  change to a standard: rule 14 gate.
  Resolved (2026-10-11): main e4b0797 (amendment), 7728075 and 1556161
  (review-contract loops 13-14 on main's copy, converged on the change),
  merged into v2. §7 now says when a run stops is review-contract's rule
  (no verified finding, or the cap), and every verified finding is fixed;
  the "polish only" exit and the "or write it as 1 info" escape are gone.
  The gate also moved §3's Reviewed to cover a cap exit and dropped §1.2's
  claim that rule 14 owns the loop caps. Five findings outside the change
  are filed as ONEUP-0258.
  **Layman:** A review rule sorts problems by severity grades the current review no longer gives, so nobody can tell which problems it lets them leave unfixed.
  Kind: doc-fix.
  Source: review-contract-2026-10-11 documentation.md loop 13 (out of radius, filed).
  Lanes: docs.

- 📋 [ONEUP-0261] **Reshoot the OneUp trailer once 2.0.0 is released.**
  User, 2026-10-12: the current trailer (https://youtu.be/QNPvuABx4AQ,
  published 2026-10-12) shows the 1.x window. Once v2.0.0 is out it
  needs reshooting. Waits for the 2.0.0 release; the record-demo skill
  records on a private virtual display, never the real desktop.
  User, 2026-10-12: no trailer link yet, in the README or
  on the website. Both wait for this reshoot.
  Progress (2026-10-13): the user confirmed the trailer and the
  website's OneUp page stay as they are until 2.0.0. On release,
  message the ants-projects-hub-website session; it will ask for
  footage of the new look and one clip per layout (Rows, Rail,
  Spotlight; ONEUP-0239). Its earlier brief: 1920x1080, demo data
  only, no personal data, clips into /mnt/Games/Trailers/incoming/oneup/
  with an updated notes.md.
  **Layman:** After 2.0.0 ships, make a new trailer that shows the new window.
  Kind: marketing.
  Source: user-request-2026-10-12.
  Lanes: marketing.

- ✅ [ONEUP-0262] **The window's scrollbars use Qt's unstyled default look and do not follow the eight themes.**
  Seen while building ONEUP-0239 and kept out of its scope. Style
  them from the theme tokens, as the other controls are, and check
  the 3:1 contrast rule in docs/standards/ui-and-accessibility.md
  for the handle against its trough in all eight themes.
  Resolved (2026-10-12, f50f01e): handle takes ghostbd / ghosthov on a
  transparent trough, text / focus with the overlay; no new palette keys.
  contrast.py measures both on logbg and win; gui-smoke samples the
  rendered handle in all eight themes, overlay off and on.
  **Layman:** The scroll bars look plain and out of place next to the rest of the themed window.
  Kind: ux.
  Source: user-request-2026-10-12.

- ✅ [ONEUP-0264] **Two window suites at once fail ONEUP-0260's no-leftover-process check on each other's helper.**
  Seen 2026-10-13: two tests/gui-smoke.py runs started together each
  failed one ONEUP-0260 INV-7 check ("and leaves no mock process
  running" in one, "closing a window with no tray ends its fetch" in
  the other). `_sleepers()` runs `pgrep -fx "sleep 29.17"`, which is
  machine-wide, so each run counts the other's mock sleeper. Same class
  as ONEUP-0203: two gates at once - two sessions pushing - report a
  failure that is not there. Fix: a sleep length unique to the process,
  `29.<pid>`, so the pattern matches this run's helper only and a real
  leak is still found (an ancestry filter would miss a sleeper that
  reparented to systemd --user).
  Resolved (2026-10-13): the sleeper's duration is 29.<pid>, so pgrep finds
  this run's only. Two passes side by side: 829/0 and 830/0. Commit 0d31f11.
  **Layman:** Running the window tests twice at the same time made each one report a stuck background process that actually belonged to the other.
  Kind: fix.
  Source: in-session-2026-10-13.
  Lanes: tests.

- ✅ [ONEUP-0265] **Make local CI and the release workflow faster without making either less reliable.**
  Asked by the user 2026-10-13: no flaky or risky speed-ups, and mind
  the machine's resources. Measured: local-CI about 13 min, of which
  the window suite is about 4 min per pass, twice. cProfile: 225 of
  278 s in 50 QApplication.setStyleSheet calls, about 4.5 s each,
  because by then 18k widgets are alive (2,011 hidden top-levels) and
  an app-wide sheet re-polishes all of them. The engine suite is 144
  scenarios at about 1.4 s each with no single hot spot.
  Resolved (2026-10-13): probes use widget-local sheets (a pass 3m53s ->
  ~2m32s), the two window passes run side by side in local-CI.sh, and
  release.yml refreshes apt once. Push gate measured 6m23s on a machine at
  load 11, against ~13 min before. A pip cache was rejected: zizmor rates it
  high cache-poisoning on the publishing job. The engine suite still runs
  alone (ONEUP-0263). The remaining big win is ONEUP-0267. Commit 358cb3f.
  **Layman:** The checks that run before every upload take about 13 minutes; make them quicker without making them unreliable or hogging the computer.
  Kind: perf.
  Source: user-request-2026-10-13.
  Lanes: tests, ci.

- ✅ [ONEUP-0266] **Check for updates says the size is still being worked out after it has been, for up to two minutes.**
  Reported by the user 2026-10-13 with a screenshot: the bar read
  "104.5 MiB to download" and Check for updates still showed "Just a
  moment - OneUp is working out the download size". `_launch`'s guard
  in oneup/gui/run.py blocks while `_size_proc` is running, and after
  ONEUP-0044 that process stays alive in its hold (up to HOLD_SECONDS,
  120 s) once the size is known, so Run can adopt its credential. The
  guard cannot tell calculating from holding. Its reason - a second
  engine means a second password - does not apply to Check: the
  engine's `check` action never authenticates. Fix: while held, Check
  runs; while still calculating it waits (both use zypper); Retry still
  waits, with wording that is true in each state. v2 only: main has no
  hold and no such guard.
  Resolved (2026-10-13): `_holding()` tells a held size from one still
  being worked out; Check runs beside a hold, Retry waits and says why.
  Red 832/2 on the old run.py; push gate 834/0 and 835/0. Commit 8ee5c68.
  **Layman:** After OneUp has shown the download size, pressing Check for updates wrongly says it is still working the size out and refuses to check.
  Kind: fix.
  Source: user-report-2026-10-13.
  Lanes: gui.

- ✅ [ONEUP-0267] **The window suite never closes the windows it builds, so every theme re-apply restyles 18,000 hidden widgets.**
  Measured 2026-10-13 with a wrapper around theme.apply_app_theme: at
  the first app-wide re-apply 18,253 widgets are alive, 2,011 of them
  top-level and only 2 visible (127 Updater windows; each also holds
  about 12 parentless settings controls - GhostBtn buttons, ThemeCombo,
  ThemeNote, a QFrame - that it lends to the Settings dialog). Each
  QApplication.setStyleSheet then takes about 4.5 s; ~22 such calls
  remain after ONEUP-0265 moved the pixel probes to widget-local sheets.
  workflow.md section 6 recorded the suite at ~32 s a pass on 2026-09-03;
  it is ~2.5 min now. Fix shape, not yet chosen: dispose each scenario's
  window when it is done (close, deleteLater, drop the reference) - about
  125 sites in one main(), so do it in batches, and the suite must stay
  829/0 both directions. Deferred from ONEUP-0265 because it changes what
  those scenarios hold on to; deterministic, but too wide for that item.
  Resolved 2026-10-13 in 1b67f12: gc frees none (PySide holds each
  connected partial from C++), so the suite tracks every Updater and
  deletes the unreachable ones before each app-wide theme apply, plus
  one del of 16 finished names. Widgets at an apply 18,392 -> ~7,200;
  one pass 145 s -> both passes side by side 60 s; same checks.
  **Layman:** The window tests leave about 125 test windows open in the background, which makes them several times slower than they need to be.
  Kind: perf.
  Source: in-session-2026-10-13, measured under ONEUP-0265.
  Lanes: tests.

- 📋 [ONEUP-0268] **About 30 window-suite windows still survive every theme apply, because a later name or a closure holds them.**
  After ONEUP-0267 the first theme apply sees ~7,200 widgets (48
  Updaters before the del, ~30 after) at ~1.6 s an apply, ~24 applies a
  pass. What is left is held by names read after the theme section
  (wA, w, wR, wC, wM, wL, wD, wS, wT ...) or captured by a closure
  (wZ, win, wSF), which _reap_windows rightly treats as reachable.
  Releasing them means a del per scenario or narrowing each closure -
  smaller gain than ONEUP-0267's, so filed as considered, not planned.
  Re-measured 2026-11-15 (cProfile of tests/gui-smoke.py, 1255 checks):
  the 63 theme applies take 81.9 s of the suite's 146.7 s. Before the
  first apply of the theme section, 177 Updater windows are alive: 52
  bound to local names, the rest held through about 370 closure cells.
  So the gain is larger than this item assumed, and the fix is a
  restructure (each scenario in a function of its own, so its windows go
  when it returns), not a del per name. Probe:
  /mnt/Emulators/.claude/Scratchpad/OneUp/0402/find-live.py. Left for
  the user to schedule.
  Moved to planned (weekly considered review, 2026-12-07): the fix is a
  known restructure measured on 2026-11-15 (81.9 s of 146.7 s in theme
  applies), needs no decision, and joins the test-suite batch of the
  2026-12-07 full review.
  Scheduled in the 2026-12-07 full review's Batch 13 (test-suite
  readability), beside ONEUP-0581 (gui-smoke main() as one huge scope),
  which shares its fix.
  **Layman:** The window tests still keep about 30 old test windows alive; releasing them would make the tests a little faster again.
  Kind: perf.
  Source: in-session-2026-10-13, measured after ONEUP-0267.
  Lanes: tests.

- ✅ [ONEUP-0272] **The v2 dev copy's version label should say "2.0 preview", not the last 1.4.x number.**
  The app-menu OneUp (~/.local/bin/oneup) runs the v2 checkout, and
  its label is v2's oneup/__init__.py APP_VERSION, which each release
  merge sets to main's number (1.4.9 as of the 2026-10-13 merge).
  Settle when picked up: APP_VERSION is one of the six lockstep sites
  (workflow.md §5.1) and feeds the in-app update check, so the
  "preview" text may need to be a display suffix rather than the
  version string itself. The release-merge memory note sets
  APP_VERSION by hand; it changes with this item.
  Resolved (2026-10-14, c453770): APP_VERSION_LABEL in
  oneup/__init__.py reads "2.0 preview" while APP_VERSION is 1.x and
  equals it from 2.0.0 on, so no release step retires it. Title,
  tagline and About show the label; diagnostics show both. APP_VERSION
  stays main's number, so the release-merge note's hand-set of it is
  unchanged. gui-smoke check proven red on the old code.
  **Layman:** The OneUp you start from the app menu is the unfinished 2.0, but it calls itself 1.4.9, so you can't tell which one you're running.
  Kind: ux.
  Source: user-request-2026-10-13.

- ✅ [ONEUP-0280] **Removing the old Passwordless rule on a service install says nothing when it succeeds.**
  Found in ONEUP-0249's by-hand run (RPM installed from v2 582c909). The
  user pressed Remove in auth.offer_old_dropin_removal and gave the
  password: the guard was removed and `sudo -n -l zypper` now fails, but
  the user saw "nothing happened". _on_auth_finished only resets the
  status to "Ready." and re-probes; on the sudo route the switch flipping
  is the feedback, and on the service route there is no switch. Fix: after
  a --revoke-auth from the offer, re-check _old_dropin_present() and say
  removed or not removed in a message. Add a gui-smoke check for each.
  Shipped 2026-10-15 in 49a4ca2: the removal's finish re-checks
  _old_dropin_present() and says removed or still there (unless an
  @@HINT@@ already explained it). Four gui-smoke checks; two were seen
  red first. Not yet seen by hand on the installed RPM.
  **Layman:** After you press Remove and type your password, OneUp should say the old setting is gone, or say it failed.
  Kind: ux.
  Source: user-report-2026-10-15.
  Lanes: gui.

- ✅ [ONEUP-0281] **The engine suite fails 20 checks on a machine with OneUp's RPM installed, because not every scenario pins the sudo route.**
  Found 2026-10-15 running ./local-CI.sh after the RPM from v2 582c909
  was installed here: tests/run-tests.sh failed 20 checks, at load 45 and
  again at load 12. Cause: run_engine (tests/mock-env.sh) pins
  ONEUP_BACKEND=sudo, but start_held_engine, py_case and other direct
  launches do not. With the D-Bus activation file present and jeepney
  importable, route.engine_route answers service, so the mocked sudo
  never runs (INV-4 "ran []", the hold scenarios "could not stage the
  hold", restore_disabled). Breaks CLAUDE.md's first trap: a test must
  never depend on the machine it runs on.
  Fix: tests/run-tests.sh exports ONEUP_BACKEND=sudo for the whole suite;
  a scenario wanting the service still sets it on its own command. New
  check: an engine started outside run_engine still takes sudo with the
  activation file present. Seen red unpinned (took service), green pinned.
  Shipped 2026-10-15 in 27961d7. ./local-CI.sh green on this machine
  with the RPM installed.
  **Layman:** OneUp's own tests broke on a computer that has OneUp installed from the RPM; they now ignore what the computer has installed.
  Kind: fix.
  Source: in-session-2026-10-15.
  Lanes: tests.

- ✅ [ONEUP-0282] **The system service's Run hands the client pipe descriptors, which SELinux stops the system bus from passing, so every service-route run fails.**
  Found 2026-10-16 from the user's failed run of 2026-10-15 15:31
  (log 2026-10-15_153120.log, RPM 1.4.10 from v2 582c909).
  Reproduced 2026-10-16 07:41 with read-only restart-list through
  oneup/engine/service_client.py: Run answers NoReply "Remote peer
  disconnected", then every call is NoSession.
  Chain, each link checked: the unit runs as unconfined_service_t
  (sesearch: type_transition init_t bin_t:process
  unconfined_service_t). Run's "hh" reply carries two pipe read ends
  (server.py _run). The policy has no allow for system_dbusd_t on
  unconfined_service_t:fifo_file, and has `dontaudit domain
  unconfined_service_t:fifo_file {... read ...}`, so the audit log
  is empty. The kernel drops the descriptors; dbus-broker treats the
  truncated message as a protocol violation and disconnects the
  service. The journal shows ConnectionResetError in jeepney's
  receiver, then SIGTERM (Type=dbus lost its name) and a fresh
  instance with no sessions. Not reproduced on the session bus
  (dbus-broker without SELinux confinement), and tests/service-test.py
  cannot see it: private dbus-daemon, no SELinux.
  A fold-back to docs/specs/ONEUP-0249-system-service.md (§4.12's
  rule): §4.3 "Run returns two file descriptors" is the contradicted
  fact.
  Decided (user, 2026-10-16): no descriptor passing; the client pulls
  the job's output from the service over D-Bus. Declined: shipping an
  SELinux policy module (OneUp would change system security policy,
  and the allow reaches every unconfined_service_t pipe).
  Decided (user, 2026-10-16): keep the 129 pending updates (kernel
  7.2.9 to 7.2.10 among them) for one combined real run once fixed:
  ONEUP-0054's hold adoption, ONEUP-0249 §4.12 items 2 and 3, and
  §7's no-password window run.
  Order: amend the spec, review-contract it, then build.
  Progress (2026-10-16): spec amended (d6e83c8) and re-gated with
  review-contract, loops 3-4 of the ONEUP-0249 spec (b33cada, ac58ff4):
  10 verified, 10 fixed, 1 dismissed; calm cap. Beyond Read itself, the
  gate settled: SIGTERM refuses Run and keeps a session only until its
  job's final status is returned; the job file lives until its session
  ends or runs again; a session with no job gets Invalid; the final status
  comes on a reply with no bytes; clean-ups wait for no job in the service.
  Next: build server.py, jobs.py, service_client.py and
  tests/service-test.py (INV-17) against §4.3, then §4.12 item 4 on the
  installed RPM.
  Built (2026-10-16, d09565f): Read(offset) in oneup/service/server.py and
  jobs.py, the pull client in oneup/engine/service_client.py, INV-17 in
  tests/service-test.py. Red first: INV-17 failed 11 of 12 against the
  unfixed service. Green: service-test 89/0; local-CI passed (run-tests
  511/0, parsers 129/0, gui-smoke 859/0 and 860/0 RTL, docs-check 31309/0).
  Still owed before flipping shipped: §4.12 item 4, restart-list through
  service_client on the real system bus with the RPM rebuilt from v2 and
  installed. The installed 1.4.10 (from 582c909) still has the broken Run.
  Measured (2026-10-16 08:23), spec §4.12 item 4: holds. RPM rebuilt
  from v2 a3c73cd (git archive, rpmbuild) and installed with rpm -Uvh
  --replacepkgs; the service was inactive, so the new code started fresh.
  From the desktop session, through the installed
  /usr/share/oneup/oneup/engine/service_client.py on the real system bus:
  CanUpdate yes; open_session(interactive=True, import_keys=False) with
  no prompt; then in one session restart-list status 0 (0 bytes: zypper
  ps -sss names nothing to restart), cache-size status 0 (26 bytes),
  snapshot-list csv status 0 (520 bytes). Before the fix the first Run
  answered NoReply "Remote peer disconnected".
  **Layman:** On a computer with SELinux switched on, OneUp's background helper is cut off the moment it starts its first job, so a packaged 2.0 update fails every time.
  Kind: fix.
  Source: in-session-2026-10-16.
  Lanes: engine, security, packaging.

- ✅ [ONEUP-0283] **The system service's ProtectHome=yes makes /root and /run/user read-only, so systemd's post-transaction trigger fails during a real update.**
  Seen in run 2026-10-16_082648.log (service route, RPM from v2
  a3c73cd): %transfiletriggerin(systemd-261.3-1.1) printed "Unable to
  fix SELinux security context of /root: Read-only file system",
  "Failed to create directory or subvolume /root/.ssh", "fchmod() of
  /run/user failed", then "error: lua script failed". flatpak --system
  update printed dconf-CRITICAL: unable to create /root/.cache/dconf.
  The step still reported ok, and the kernel's boot entry and initrd
  were written (checked on the ESP). Cause: ProtectHome=yes in
  data/oneup-service.service. Spec ONEUP-0249 §4.8 and the unit's own
  comment: a directive stays only if a real Tumbleweed update including
  a kernel passes under it (§4.12 item 2). This one did not.
  Fix: drop ProtectHome= from the unit and from §4.8's list.
  Built 2026-10-16 in 6f7e0bf: the unit drops ProtectHome=, spec
  §4.8 lists it as left out, and INV-13's scenario checks it stays out
  (red 510/1 before the fix, green 512/0 after). RPM rebuilt from
  6f7e0bf and installed; systemctl show reports ProtectHome=no. Owed:
  the next real update on the service route shows no read-only error
  from %transfiletriggerin or dconf.
  Attempt 2026-10-30 in the VM (RPM from 8f01a14): inconclusive. A real
  update of 826 on the service route reached at least 561 installed,
  then the VM froze before the post-transaction scripts could be read,
  and its log died with it. Suspected cause, not measured: the test
  setup, which grew the Live overlay (held in RAM) to 6 GB of 8 GB with
  Discover open. Host logs since 6f7e0bf show no read-only error, but no
  oneup-service journal lines either, so they do not count as the
  service route. Next attempt: boot the VM with more memory, no overlay
  growth by hand, and copy the log out over ssh while the run goes.
  Passed 2026-11-01 in the VM, RPM from 692dca3, 14 GB RAM, no overlay
  growth: a real update of 881 on the service route (service journal:
  system-commit, flatpak-system-update, repo-refresh and more) finished
  clean. No read-only error, dconf-CRITICAL or lua failure in the run
  log or the service's journal. Kernel 7.3.0 installed; dracut ran. The
  freeze of 2026-10-30 did not recur.
  **Layman:** OneUp's background helper is fenced off from a few system folders that installing updates needs to write to, so one of systemd's after-install scripts fails.
  Kind: fix.
  Source: user-real-run-2026-10-16.
  Lanes: packaging, security.

- ✅ [ONEUP-0284] **During download and install the liveness line keeps naming the last repository refreshed, as if it were still fetching it.**
  Seen 2026-10-16 (screenshots in the session): through download and
  install the line under the status read "Fetching science_GPU_ROCm —
  2m 15s · 670 MiB of 670 MiB · still working". science_GPU_ROCm is
  the last repository the refresh named (log line @@REFRESH@@|11|11|
  science_GPU_ROCm); its refresh finished long before. The elapsed time
  and byte counts are the download's, so the label is stale, not the
  clock. Related: ONEUP-0048, ONEUP-0170, ONEUP-0232.
  Located 2026-10-16 (locate-defect, not yet fixed): oneup/gui/run.py
  handle_marker. The REFRESH branch sets win._activity_what ("Fetching
  {alias}") and win._activity_since; the PROGRESS branch sets
  _progress_phase but clears neither, so _tick_activity keeps drawing the
  refresh label. Correction to the body above: the elapsed time is also
  the refresh's, counted from the LAST @@REFRESH@@, not the download's.
  STEP_BEGIN already clears both. Tests that pin activity text:
  tests/gui-smoke.py ("Fetching games", "Fetching repo-oss").
  Fixed 2026-10-16 in 9ae628e (test e2c8bba, red 859/2 before the fix):
  @@PROGRESS@@ clears the label and its clock as STEP_BEGIN does, and
  redraws at once. Gate green. main's updater.py has the same code; a
  port to 1.4.x waits on the user.
  **Layman:** While packages download and install, OneUp shows a line saying it is still fetching one repository, which is no longer true.
  Kind: fix.
  Source: user-real-run-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0285] **Research, online as well as on this machine, whether a real Flatpak download size can be known before downloading.**
  User request, 2026-10-16, after the real run showed no Flatpak sizes
  again. ONEUP-0241 measured (2026-10-14) that remote-ls download-size
  and flatpak update's own table both give only an upper bound, about 25
  times the real download. This item goes further than that measurement.
  Questions to answer, each with a source:
  - Do static deltas (the summary's delta index, or a
    /deltas/ superblock) carry a size that can be read without
    downloading the delta itself?
  - Can libostree (for example, a pull with dry-run or
    --commit-metadata-only, or the commit's ostree.sizes metadata)
    report the bytes of objects missing locally?
  - How do GNOME Software, Discover's Flatpak backend and Bazaar or
    Warehouse get the size they show, and is it a bound or exact?
  - Is there upstream Flatpak work (issues, PRs, release notes) on
    showing an exact update size?
  Done when each answer has a source and the item says whether OneUp
  can show an exact size, a labelled estimate, or still none. Decision
  on what to show goes to the user.
  Researched 2026-10-16 (agent; two claims re-checked here: `ostree pull
  --help` lists --dry-run "requires static deltas"; the cached flathub.idx
  carries ostree.summary.indexed-deltas).
  1. Deltas: yes. Flathub publishes delta-indexes/<to>.index per commit;
  each delta's superblock (a few KB) holds exact per-part compressed sizes
  and fallback-object sizes (ostree-repo-static-delta-private.h). Brave,
  measured: 2 parts 5,256,758 B + 1 fallback 132,699,713 B, against
  xa.download-size 221,264,887 B. Pull skips parts/objects already local
  (ostree-repo-pull.c), and /var/lib/flatpak/repo/objects is world-
  readable, so presence can be checked without root.
  2. libostree: `ostree pull --dry-run --require-static-deltas` prints the
  delta size, but a pull opens the repo for writing (unverified: likely
  root). ostree.sizes: absent on the 40 Flathub refs checked.
  3. GNOME Software, Discover, Bazaar and `flatpak update` all show the
  upper bound (flatpak_*_download_size, "maximum"; the CLI prints "<").
  Discover MR !663 (2023) hid it. Warehouse: no size code found.
  4. Upstream: flatpak#2095 (2018) and #2627 (2019) open; no delta-aware
  size built. PR #6802 (2026-08) only adds extra-data to the bound.
  Verdict: (a) exact where a delta from the installed commit exists, via
  two small HTTPS GETs per app, no root, OneUp parsing the ostree-internal
  superblock format; otherwise (b) "up to" xa.download-size, or none.
  Decision on what to show goes to the user.
  Done 2026-10-16: each question answered with a source (note above);
  user decided exact-else-"up to" for 2.1, filed as ONEUP-0291.
  **Layman:** Look harder, including online, for a way to tell you how much the Flatpak app updates will download before they start.
  Kind: research.
  Source: user-request-2026-10-16.
  Lanes: engine, gui.

- ✅ [ONEUP-0286] **A packaged install on a machine without PackageKit refuses every update, with no password box and no way out a newcomer would find.**
  User, 2026-10-16: someone installing OneUp for the first time must
  get a working service with no help. Checked that day:
  - A plain zypper install needs no extra step. systemd's own
    %transfiletriggerin reloads units, and dbus-broker-launch watches
    its folders (its binary holds "Noticed file-system modification,
    trigger reload."). The service is D-Bus activated: no enable step.
  - The gap: the service's polkit check borrows PackageKit's action
    (ONEUP-0249 §4.4). Measured: pkcheck on an unregistered action
    prints "Action ... is not registered" and fails.
    oneup/service/polkit.py check() maps any error reply to DENIED, and
    spec §4.7 ends a DENIED run with no box. Spec §6's row says the user
    "can still use ONEUP_BACKEND=sudo", which no newcomer would know.
  - Neither suite can see it: tests/service-test.py fakes polkit, and
    this machine has PackageKit installed.
  - Not yet tested: a first install on a clean machine, end to end.
  Fix direction is the user's; it changes §4.7, so the spec is gated
  before building.
  User's decision, 2026-10-16: where PackageKit's action is not
  registered, OneUp asks for the password once on the sudo route, as
  the AppImage does. Not: requiring PackageKit, nor shipping OneUp's own
  polkit action (spec §9 rejects it). Changes §4.7 and §6's row, so
  review-contract runs on the spec before the build.
  Spec amended 2026-10-16: docs/specs/ONEUP-0249-system-service.md
  §4.7 (route.packagekit_registered: the auto route takes the service only
  when polkit's EnumerateActions lists PackageKit's action), INV-18, §6,
  §7, §8, §9. The window follows through engine_route (§4.10), so the
  Passwordless switch stays. review-contract owed before the build.
  review-contract 2026-10-16, loops 5-6 of ONEUP-0249: 7 verified, 7
  fixed, calm cap. Adds: a failed or silent polkit call keeps the service
  route; a non-interactive sudo-route run without Passwordless stands
  down before any sudo -A (INV-19). Gate satisfied; build may start.
  Built 2026-10-16 (tests e7142a9 red, code next commit): the auto
  route takes sudo when polkit lacks PackageKit's action; a timer run with
  no Passwordless stands down before sudo -A. ./local-CI.sh green. This
  machine still takes the service route (PackageKit present). Owed: the
  no-PackageKit run in ONEUP-0287's clean VM, then flip shipped.
  Clean-VM check passed 2026-10-16 (ONEUP-0287 run 2): Tumbleweed KDE
  Live 20261014, v2 b869199 RPM, PackageKit removed, the live CD's
  NOPASSWD rule moved out. pkaction listed no packagekit action. Run
  selected updates showed one password box, then finished "All done";
  the journal shows the run's root commands under sudo, and no
  oneup-service job.
  **Layman:** If your computer doesn't have PackageKit (some people remove it), the installed OneUp would refuse to update anything and wouldn't tell you how to fix it.
  Kind: fix.
  Source: user-request-2026-10-16.
  Lanes: engine, service, packaging.

- ✅ [ONEUP-0287] **Test a first install on a clean Tumbleweed virtual machine, from adding the repository to a finished update, before 2.0.0.**
  User's decision, 2026-10-16: someone installing OneUp for the first
  time must get a working service with no help, and a clean virtual
  machine is how it is checked. This machine cannot show it: it has
  PackageKit (ONEUP-0286) and earlier installs on it. Steps: add the
  OBS repository, zypper install oneup, open the window, run one
  update on the service route. Run once with PackageKit and once
  without, after ONEUP-0286 lands. Walk the user through it one step
  at a time.
  Checked 2026-10-16: this machine has qemu-system-x86_64 only (no
  virt-manager, virsh, GNOME Boxes or VirtualBox) and no openSUSE ISO.
  Proposed, not yet agreed by the user: boot the Tumbleweed KDE Live ISO
  in QEMU instead of a full install; it is a clean desktop with
  PackageKit. Run 1 as booted; run 2 after zypper remove PackageKit in
  the same session. Download the ISO to /mnt/Games, not /tmp (RAM).
  Waiting on the user's go: it needs them at the keyboard.
  User's decision, 2026-10-16: the Live ISO plan, with one change.
  The OBS repository serves oneup 1.4.10 (checked that day), which has
  no service, so it cannot test 2.0. Instead an RPM built locally from
  v2 HEAD b869199 with rpmbuild (it holds oneup-service and its D-Bus
  files) is installed in the VM with zypper, which pulls the
  dependencies from Tumbleweed's own repositories. The OBS repository
  step waits for 2.0.0. ISO: KDE Live Snapshot20261014, sha256-checked,
  in /mnt/Games/oneup-vmtest/. Same approach as Groundwork's VM runs
  (GRND-0076): Live Tumbleweed in QEMU, UEFI.
  Runs 2026-10-16, driven over QMP and ssh as in Groundwork's kit:
  install: zypper took the v2 RPM and 46 dependencies with no extra
  step; the service was D-Bus activatable at once.
  Run 1, PackageKit present: route.engine_route answered service; Run
  selected updates asked no password, installed 2 packages, finished
  "All done"; the journal shows every root job in oneup-service.
  Run 2, PackageKit removed: one password box, then "All done" via sudo.
  Both pass. Still owed: the OBS-repository step, once 2.0.0 is on OBS.
  Findings filed separately: a false "old Passwordless rule" offer, the
  header buttons clipped, restart-list failing without lsof, the
  finished line ignoring removed leftovers, a missing-glyph box in the
  package list, and the askpass title "Enter SSH Credentials".
  User's decision, 2026-11-06: before 2.0.0, repeat the fresh-install
  run with a local RPM of current v2 HEAD (much changed since b869199).
  Claude drives the VM; start when load is under about 8. Then release
  2.0.0, then the OBS-repository step. The "needs them at the keyboard"
  line above is superseded: the VM runs are driven over QMP and ssh.
  Re-run 2026-11-06, local RPM of v2 2484452 (headless VM, 12 GB),
  Live ISO Snapshot20261014. zypper took the RPM and 242 packages with
  no extra step (the rise from 46 is most likely today's PySide6 needing
  Qt 6.12 over the ISO's older Qt; requirements unchanged since b869199).
  Service D-Bus activatable at once; route.engine_route answered
  service. Check: 931 updates. Run: every root job in oneup-service,
  all status 0 except snapshot-create/list (Live has no snapper; the
  log says so). All five steps ok; "All done. 915 system packages
  installed. 14 leftover packages removed." No password asked. Pass.
  Still owed: the OBS-repository step, once 2.0.0 is on OBS.
  Note: a 12 GB VM left the host 4.9 GB free with peers running.
  2026-11-06: 2.0.0 is released and OBS builds it (ONEUP-0373). Still
  owed here: the OBS-repository leg in a CLEAN VM — add
  home:milnet:oneup as README says, zypper install oneup, then one
  finished update run from the window. The host install from the repo
  (ONEUP-0373) is not a clean machine and ran no update.
  OBS leg passed 2026-11-10 in a clean VM (KDE Live Snapshot20261014,
  12 GB, headless, driven over QMP and ssh). README's three commands as
  written: addrepo, refresh (asked once to trust key gpg-pubkey-8c1dcaba,
  answered a), install oneup: oneup-2.0.0-4.1 from home:milnet:oneup plus
  72 new packages, no extra step; the D-Bus activation file present.
  Window: route service; Check found 1060; Run selected updates finished
  "All done. 1045 system packages installed. 14 leftover packages
  removed." in about 8 minutes. Every root job ran in oneup-service with
  status 0, except snapshot-create/list (Live has no snapper config, as
  on 2026-11-06). No sudo during the run; no password asked. Pass.
  **Layman:** Install OneUp on a brand-new test computer, the way a newcomer would, to prove it works without any expert help.
  Kind: test.
  Source: user-decision-2026-10-16.
  Lanes: packaging, service.

- ✅ [ONEUP-0288] **The finished headline counts only upgraded system packages; it should say what was installed from each source.**
  Seen after run 2026-10-16_082648: the headline read "All done — 122
  update(s) installed". The run installed 129 items: 122 upgrades, 4
  new kernel packages and 3 Flatpaks. The user, 2026-10-16: show a
  clear split by source, e.g. system packages, Flathub, firmware.
  Touches the marker contract if the engine must report new counts
  (docs/reference/marker-protocol.md).
  Shipped 2026-10-16. Two causes. The engine's new-package pattern
  "N to install" never matched zypper's "4 new." / "4 new packages to
  install." (no hit in 161 run logs; fixed in 16). And the window gave
  one system-only number. v2 (0d38209): "All done. 126 system
  package(s) installed. 3 Flatpak app(s) updated. Firmware updated." —
  no marker change, the Flatpak count was already on STEP_END. main
  (fa0eed4, 1.4.x): the count fix only, user-approved test change.
  Not counted, still: downgrades and vendor changes ("7 to downgrade").
  **Layman:** When an update finishes, OneUp should say how many things it installed from each place, such as system packages, Flathub and firmware, instead of one number that leaves some out.
  Kind: fix.
  Source: user-request-2026-10-16.
  Lanes: gui, engine.

- ✅ [ONEUP-0292] **The About window and the README say OneUp is an independent project, not an official openSUSE or SUSE product.**
  Wording, unchanged from the site's house style: "OneUp is an
  independent project, not an official openSUSE or SUSE product, and is
  not endorsed by the openSUSE Project or SUSE." v2 42da633 (About window,
  gui-smoke check, README, CHANGELOG); main bddfbf5 (README only; the
  About window is new behaviour, so it ships in 2.0.0, not 1.4.x).
  OWED at the 2.0.0 release: message the ants-projects-hub-website
  session with the version; wording was not changed.
  **Layman:** OneUp now says plainly, in its About window and README, that it is not made or endorsed by openSUSE or SUSE.
  Kind: doc.
  Source: user-request-2026-10-16 (via ants-projects-hub-website session).
  Lanes: gui, docs.

- ✅ [ONEUP-0293] **The offer to remove the old Passwordless rule appears on any machine with a general password-free sudo rule.**
  Seen 2026-10-16 in the ONEUP-0287 VM, a first install: "The Passwordless
  rule from an earlier OneUp is still on this computer". Cause:
  oneup/gui/auth.py _old_dropin_present() also answers yes when
  `sudo -n -l zypper` succeeds, and the live CD's
  /etc/sudoers.d/50-livecd grants `NOPASSWD: ALL`. Any user with such a
  rule sees the same false offer, and Remove would run --revoke-auth.
  Shipped 2026-10-16 on v2 (839c275, 491f51e): the check now reads
  `sudo -n -l`'s listing and counts only a NOPASSWD entry naming zypper's
  path, compared resolved. Re-checked in the VM with a v2 RPM: general rule
  only → no offer; OneUp's rule (with or without the general one) → offer;
  no rule → none. v2-only: main has no service route.
  **Layman:** OneUp tells some people it left an old password setting behind when it never did.
  Kind: fix.
  Source: ONEUP-0287-vm-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0294] **The header buttons clip their text to fragments such as "etti" and ".bou" on a fresh Tumbleweed.**
  Seen 2026-10-16 in the ONEUP-0287 VM (Noto Sans 10, Breeze), at the
  window's opening size and after a relaunch at 1280x960. The user saw
  it too. Likely cause, unconfirmed: theme.py's QPushButton#GhostBtn sets
  `min-width: 24px`, which replaces the text-based minimum, so the header
  row can shrink them. Check/Stop get a text-measured setMinimumWidth;
  these do not.
  Built 2026-10-16 on v2 (4b65258), pushed. Cause confirmed: offscreen
  with the app's sheet, at the 605 px minimum all three buttons were 54 px
  against size hints of 98, 87 and 69. Each is now pinned to its size hint
  and the window's minimum grows to hold them. tests/gui-smoke.py 872/0;
  the new check failed before the fix only at text scale 1.45 (the suite's
  window is wide enough at 1.0). VM check owed: the v2 RPM is installed in
  the VM, but a QMP drag of the window's right edge did not resize it, and
  an offscreen probe run inside the VM hung (timeout 90 s, no output). Next:
  narrow the window in the VM (e.g. via KWin or a working drag) and confirm
  the labels, then flip shipped.
  2026-10-16 VM check: 4b65258 still clipped ("etti", "cent", "bou") at
  the narrowest. The pin ran before root.addLayout reparented the
  buttons, which re-applies the sheet's 54 px min-width; the earlier
  test ran with no app sheet. Fixed in 22e4743 (pin after addLayout; new
  fresh-window check, red 872/1 then green 873/0). VM with the 22e4743
  RPM: window minimum 573 → 653 px, all three labels whole at the
  narrowest (crop /mnt/Games/oneup-vmtest/crop-0294.png).
  **Layman:** The Settings, Recenter and About buttons at the top show cut-off words.
  Kind: fix.
  Source: ONEUP-0287-vm-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0295] **The list of services to restart is skipped without a word when lsof is missing.**
  Seen 2026-10-16 in the ONEUP-0287 VM: the restart-list root op
  (`zypper ps -sss`) exited 4 with "Please install package 'lsof'
  first." The KDE Live ISO has no lsof. oneup/engine/__main__.py
  _reboot_and_services then emits no SERVICES marker. REBOOT is decided
  separately and is unaffected. Options: Requires or Recommends lsof in
  oneup.spec, or a log line.
  Shipped 2026-10-20, both options. The engine logs one line when
  `zypper ps -sss` fails, naming its exit status and lsof; the
  oneup.spec Recommends lsof. Measured in the VM the same day: exit 4,
  "Please install package 'lsof' first." on stderr, stdout empty. The
  suite scenario mocks exactly that and reads the run's log file.
  v2 61e9067 (test), b4acc87 (fix); main 2682246 (test), 3cfc510 (fix).
  **Layman:** After an update, OneUp may fail to say which programs need restarting, and not tell you it couldn't check.
  Kind: fix.
  Source: ONEUP-0287-vm-2026-10-16.
  Lanes: engine, packaging.

- ✅ [ONEUP-0296] **The finished line says "already up to date" when the leftover step has just removed packages.**
  Seen 2026-10-16 in the ONEUP-0287 VM run 2: Leftover packages "3
  removed", finished line "All done — already up to date." ONEUP-0288's
  sentences cover the system, Flatpak and firmware sources only. Whether
  removals earn a sentence is the user's call.
  User's decision, 2026-10-16: removals earn their own sentence, e.g.
  "All done. 3 leftover package(s) removed."
  Built 2026-10-20, v2 only (ONEUP-0288's per-source sentences are
  v2's): the finished line adds "N leftover package(s) removed." and
  the engine summary a "Leftover packages: N removed." line. The
  notification is unchanged. v2 029d1e7 (test), bac6c8f (fix). Waits on
  the by-eye VM check.
  Passed 2026-11-01 on a real run in the VM: "All done. 867 system
  packages installed. 12 leftover packages removed."
  **Layman:** OneUp can say nothing changed right after it removed some packages.
  Kind: ux.
  Source: ONEUP-0287-vm-2026-10-16.
  Lanes: engine, gui.

- ✅ [ONEUP-0297] **The package list's details mark draws as an empty box on a fresh Tumbleweed.**
  Seen 2026-10-16 in the ONEUP-0287 VM: "libopenh264-8 □". The mark is
  U+24D8 ⓘ (oneup/gui/package_views.py MARK, ONEUP-0260 §4.4); Noto
  Sans has no glyph for it. Check the header's ⚙ the same way.
  User's decision, 2026-10-17: replace U+24D8 with U+2139 (ℹ). In the
  VM, fc-list finds U+2139 in Noto Sans and U+24D8 in no font; ⚙
  (U+2699) is in DejaVu Sans, so the header's mark draws.
  Shipped 2026-10-17 in 412d0b9: the mark is U+2139. tests/gui-smoke.py
  checks Noto Sans itself has it (QRawFont, no fallback). Not checked
  visually in the VM.
  **Layman:** A small symbol beside some package names shows as an empty square.
  Kind: fix.
  Source: ONEUP-0287-vm-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0298] **The sudo route's password box is titled "Enter SSH Credentials".**
  Seen 2026-10-16 in the ONEUP-0287 VM run 2: ksshaskpass6 titles the
  box "Enter SSH Credentials"; OneUp's prompt reads "System Updater:
  authenticate to update the system". Find whether ksshaskpass takes a
  title, or whether the prompt should name the password asked for
  (root's, under targetpw).
  User's decision, 2026-10-17: keep ksshaskpass and reword OneUp's
  prompt to name the password asked for, e.g. "OneUp needs the
  administrator (root) password to install updates." No own askpass
  dialog.
  Built 2026-10-20, v2 only (a wording choice, like ONEUP-0296). Both
  prompts read "OneUp needs the password for %p ..."; sudo expands %p
  to whose password it wants (root under targetpw), so the prompt never
  guesses. Reaper matches the new text and still the old prompts, which
  the Bash fallback passes. v2 test and fix commits "ONEUP-0298". Waits
  on the by-eye VM check of the ksshaskpass box.
  Passed 2026-11-01 in the VM, sudo route: the box reads "OneUp needs
  the password for root to install updates." Its title is still
  ksshaskpass's own "SSH Credentials", as the user's 2026-10-17 decision
  to keep ksshaskpass accepts.
  **Layman:** The password window has a confusing title that mentions SSH.
  Kind: ux.
  Source: ONEUP-0287-vm-2026-10-16.
  Lanes: engine.

- ✅ [ONEUP-0299] **Show the technical log and open the log file as small buttons, not links.**
  User, 2026-10-16: smaller than the other buttons, in line at their
  present size; it will look better.
  Built 2026-10-21 (db4cfc3 test, ec4ff63 fix): both are GhostBtn with
  small=true; one rule, QPushButton#GhostBtn[small="true"], cuts the
  padding. 32 px high against Check for updates' 42, checked by eye
  offscreen. Waits on the by-eye VM check.
  Passed by eye 2026-11-01 in the VM, all themes, Normal and Larger.
  **Layman:** Turn the two text links at the bottom of the window into small buttons.
  Kind: ux.
  Source: user-request-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0300] **Show the download size only where it is needed.**
  User, 2026-10-16: on the service route, is the link still needed?
  Could it show only when there is no service? Facts: the link runs
  --size=system --hold, a root `zypper dup --dry-run`, opt-in because it
  authenticates and can take up to a minute (oneup/gui/run.py
  request_size). On the service route it needs no password, so it could
  run after Check for updates. The check's own --sizes already gives
  per-package sizes without root. Design is the user's.
  User's decision, 2026-10-16: on the service route, hide the link and
  show sizes automatically, as Discover does: the full total and each
  package's size. On the sudo route the link stays.
  Built 2026-10-21 (c4ba286 test, 015822e fix). Service route: the link
  starts hidden; a check with system updates starts the held size
  preview with ONEUP_NONINTERACTIVE=1. polkit's restrictive profile wants
  a password, so there the fetch fails quietly and the link returns. Sudo
  route unchanged. Waits on the by-eye VM check (Live ISO has the
  service?).
  Passed 2026-11-01 on a real run in the VM: the service ran
  size-dry-run with no password, and the total shows with no link.
  **Layman:** Hide the 'Show download size' link when OneUp can work the size out without asking for a password.
  Kind: ux.
  Source: user-request-2026-10-16.
  Lanes: gui, engine.

- ✅ [ONEUP-0301] **The old-password-setting question box draws its message in dark grey on a dark background.**
  Seen 2026-10-16 in the ONEUP-0287 VM (Breeze, Noto Sans), while
  re-checking ONEUP-0293: auth.offer_old_dropin_removal's QMessageBox
  shows its text and informative text in dark grey on the app's dark
  dialog background. The title, icon and buttons read fine. Not yet
  known whether other QMessageBoxes the window opens share it; check
  them before fixing, against ui-and-accessibility.md's contrast rule.
  2026-10-16: theme-wide, not one box. Any label with no object name
  took the desktop's text colour onto the theme's dialog ground; every
  QMessageBox and the Settings, Repositories and Rollback intros
  measured 1.12:1 with a dark theme on a light desktop (and the
  reverse). Fixed in 60d09ae: `QLabel { color: $tname; }` in the base
  sheet, and `tname` on `win` in the contrast table. Test red 873/1 (24
  short), green 874/0. VM with the 60d09ae RPM: the old-password
  question and Settings read light on dark (crops
  /mnt/Games/oneup-vmtest/crop-0301-question.png,
  crop-0301-settings.png). v2 only: main's base sheet leaves dialogs to
  the desktop.
  **Layman:** The box asking whether to remove OneUp's old password setting is almost impossible to read.
  Kind: accessibility.
  Source: ONEUP-0287-vm-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0302] **Settings row descriptions that wrap to a third line show only two, cutting the sentence off.**
  Seen 2026-10-16 in the ONEUP-0287 VM (Breeze, Noto Sans, 1280x960),
  v2 at 60d09ae, while checking ONEUP-0301. Clipped: "Install all
  updates automatically ... Needs this computer to allow updates",
  "Colour scheme ... Follow system uses your desktop's light or dark
  setting; the rest", "Ask GitHub ... Check for updates in About
  works", "Copy a bug report ... so filing an issue doesn't mean".
  Crop: /mnt/Games/oneup-vmtest/crop-settings-clipped.png. Not yet
  known whether the row's height or the label's is what is short.
  Shipped 5e9bded (2026-10-16). Cause: the dialog needed 993 px, the
  960-pixel screen gave 886, and the layout squeezed every row. Rows now
  scroll; status and Close stay below. VM check passed: 12 of 12
  descriptions whole, Shift-Tab scrolls the last row into view. Crops:
  /mnt/Games/oneup-vmtest/crop-0302-top.png, crop-0302-bottom.png.
  **Layman:** Some explanations in Settings stop mid-sentence, so you can't read the whole thing.
  Kind: fix.
  Source: ONEUP-0287-vm-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0303] **Split Settings into three tabs, one per group, each scrolling if it does not fit.**
  The user asked 2026-10-16, after ONEUP-0302 made the single column
  scroll. Tabs: Automatic behaviour, Appearance, This machine — the
  groups ONEUP-0064 §4.1 drew as headings. The grouping stays
  exhaustive; only its presentation changes, from headings to tabs.
  ONEUP-0064 is not edited: this item supersedes §4.1's headings.
  Each tab keeps ONEUP-0302's scroll area as a backup for large text
  or a short screen. Tabs need a derived focus cue and measured
  colours in every theme (ui-and-accessibility.md §5).
  Shipped 25e6787 (2026-10-16), VM check passed. Amends
  docs/specs/ONEUP-0076-ringless-focus-cue.md §4.2 (tab row, impl-0303
  log row) and docs/standards/ui-and-accessibility.md §3 (underline
  pairing). Crops: /mnt/Games/oneup-vmtest/crop-0303-final.png,
  crop-0303-tab2.png, crop-0303-tab3.png. Filed ONEUP-0304, ONEUP-0305.
  **Layman:** Settings shows one group at a time, so the window is shorter and rarely needs scrolling.
  Kind: ux.
  Source: user-request-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0304] **Under Breeze, a ghost button focused by keyboard draws a box around its label, the ring the focus design forbids.**
  Seen 2026-10-16 in the ONEUP-0287 VM (Breeze, 1280x960): "Weekly
  check: off" focused by Tab, and "Keep logs: 30 day(s)" focused by
  Shift-Tab, each show a bluish rectangle round the label inside the
  derived focus fill. ui-and-accessibility.md §5 forbids a focus ring.
  The host suite runs Qt's own style offscreen, so it cannot see a
  Breeze-drawn frame. Settings' tabs (ONEUP-0303) show no box.
  Zooms: /mnt/Games/oneup-vmtest/zoom-weekly.png, zoom-keeplogs.png.
  Shipped 2026-10-20. Cause: a sheet rule with no `outline` hands
  the focus rectangle back to the desktop style. The Live VM's PySide6
  runs Fusion, not Breeze, and Fusion draws that rectangle as the
  translucent box. Breeze 6.7.5 is asked too but paints nothing. Fix:
  `outline: none` on QPushButton, QTabBar and QAbstractItemView. The
  tab bar and rollback list asked too. Test: gui-smoke ONEUP-0304 check
  records any PE_FrameFocusRect request. v2 d9308a8 (test), 2697734
  (fix); main 48e3e5d (test), 920bdd5 (fix), 2514922 (changelog).
  Checked in the VM 2026-10-20: Recenter, About and Weekly check
  focused by Tab show no box.
  **Layman:** On a normal KDE desktop, buttons reached with the Tab key show an extra box around their text that OneUp's design says should not be there.
  Kind: accessibility.
  Source: ONEUP-0303-build-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0305] **With high contrast on, a switched-on ghost toggle's focus fill measures 1.43:1 (dark) and 1.87:1 (light) against its own rest fill.**
  Found 2026-10-16 building ONEUP-0303. The overlay's :checked ghost
  button rests on $btn, and its :focus rule paints $btnhov, measured
  against $card only by focus_report's ghost family (HC). btnhov vs btn:
  1.43:1 in _HC_DARK, 1.87:1 in _HC_LIGHT, under the 3:1 floor. Live on
  every checkable Settings toggle that is on (e.g. New-version check).
  ONEUP-0303 solved the same case for the current tab with the primary
  family's pair, derived against $btn.
  Shipped 2026-10-17 in 6f798fa. A switched-on ghost button, overlay on,
  takes the primary family's pair derived against $btn: 3.03:1 dark,
  3.14:1 light. tests/gui-smoke.py measures a focused Settings toggle in
  every theme, on and off. VM (Breeze, RPM of the tree): focused fill
  #949494 midnight, #5c5c5c daylight.
  **Layman:** In high-contrast mode, a setting that is switched on barely changes when you tab to it, so you can lose track of where you are.
  Kind: accessibility.
  Source: ONEUP-0303-build-2026-10-16.
  Lanes: gui.

- ✅ [ONEUP-0306] **Amend ONEUP-0239 so the approved sketches are the target, and gate it before the look work starts.**
  User's decision, 2026-10-17: bring all three layouts up to the
  sketches (docs/design/sketches/) before 2.0.0. ONEUP-0239 §2 and §3
  item 8 say a package description, a per-package percentage and a
  time left cannot be shown. The description is out of date: Rows
  already shows zypper's summary ("Open H.264 Codec") since ONEUP-0260.
  The amendment sets the direction for the items filed with it, so
  review-contract runs before they are built.
  2026-10-17, proposed to the user and not objected to, but not
  explicitly confirmed: keep OneUp's colour themes (not the sketches'
  colours) and the header's Recenter button, which the sketches lack.
  Confirm both with the user while amending. Side-by-side captures:
  /mnt/Games/oneup-vmtest/compare-{rows,rail,spotlight}.png (scratch).
  Confirmed by the user 2026-10-17: keep OneUp's colour themes; the
  layouts take the sketches' shape in whichever theme is chosen. Keep
  Recenter, but as a symbol, so the button is smaller (filed as
  ONEUP-0320).
  User's decisions, 2026-10-17, for the amendment: (1) Progress is per
  step, in two halves: download, then install. The running step is
  highlighted with its own bar; the footer bar follows the running
  step the same way; a mark at the halfway point; the words always
  say which phase ("Downloading · 35%", "Installing · 60%"). This
  replaces a per-package percentage (ONEUP-0319 dropped). Steps with
  no download/install split show movement plus a word. (2) Rows' tabs:
  All, System, Flatpak, with counts; no Firmware tab (it would always
  say 0). (3) Step descriptions: "Packages from your repositories",
  "Flatpak apps and runtimes", "Device firmware (fwupd)",
  "Dependencies nothing needs", "Free up disk space". (4) A step not
  yet started says "Waiting" in every layout; Spotlight's list
  heading stays "Up next". (5) Rows and Spotlight show a package's
  state as a symbol only (tick, arrow, clock; distinct shapes), the
  word in its tooltip and accessible text; Rail's cards keep words.
  2026-10-17: review-contract gate on the amended ONEUP-0239 spec ran
  two loops to the spec cap (9904640, bd61f3f): 24 verified findings,
  all fixed; Status Reviewed. ONEUP-0307 to 0318 and 0320 may now be
  built from it. Deductions the run made that the user may overrule:
  sizes below a GiB print with one decimal, as the sketches do (a
  change to _format_size); Rows keeps its package total at the tab
  strip's end, which the sketch lacks. Open, not fixed: a hovered
  row's accent ring may look like the running row's highlight.
  Confirmed by the user 2026-10-17, after the gate: both review calls
  stand — sizes below a GiB show one decimal ("6.2 of 17.5 MiB"), and
  Rows keeps its total and "some sizes not known" at the tab strip's
  trailing end.
  Shipped 2026-10-17: amendment 20aa600; review-contract loops 1-2
  (9904640, bd61f3f) reached the spec cap, 24 verified and fixed;
  Status Reviewed. ONEUP-0307 to 0318 and 0320 may now be built.
  **Layman:** Update the layouts plan so it aims at the sketches you approved, and have it checked before building.
  Kind: doc.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0307] **During a run the Stop button is cut off at the window's right edge.**
  Seen 2026-10-17 in the VM (Breeze, window 980 px wide, all three
  layouts): Stop shows only its left edge beside "Run selected
  updates". Captures: /mnt/Games/oneup-vmtest/app/lay-t0-*.png.
  Shipped 2026-10-17. Cause: a layout switch re-polishes the buttons, so
  the sheet's min-width replaced Stop's pinned width; the row placed
  Stop narrow, and when the pin came back nothing re-laid the row, so
  Stop grew past the edge. Reproduced in the VM and on the host (Stop's
  right edge 1038 in a 980 window). Fix: the pin re-arranges the row;
  the slot is fixed-width (ONEUP-0239 §4.1.3). Test: ONEUP-0239 INV-13,
  with a mid-run layout switch. Not yet re-seen in the VM: needs an RPM
  rebuild.
  Back to in progress the same day: ONEUP-0239 §7 marks an item shipped
  only after the look is checked by eye in the test VM, in a light, a
  dark and the high-contrast theme. Code and tests are in; the VM check
  is owed.
  Passed by eye 2026-11-01 in the VM, all themes, Normal and Larger.
  **Layman:** While an update runs, the Stop button is partly off the edge of the window.
  Kind: fix.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0308] **"Run selected updates" stays on screen during a run; the sketches show only Stop there.**
  Seen 2026-10-17 in the VM: the disabled Run button keeps its
  place during a run in every layout. All three sketches show one
  filled red Stop in that place.
  Shipped 2026-10-17: during a run Run and Check hide and Stop stands
  alone at the slot's trailing end; the slot keeps one width and height;
  Spotlight's slot is on its footer line. Test: ONEUP-0239 INV-14.
  Stop's red fill is ONEUP-0317's.
  Back to in progress the same day, for the same reason as ONEUP-0307:
  the VM check by eye is owed.
  Passed by eye 2026-11-01 in the VM, all themes, Normal and Larger.
  **Layman:** While updating, only the Stop button should show, as in the sketches.
  Kind: ux.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0309] **The bottom progress bar stays empty while packages download.**
  Seen 2026-10-17 in the VM, Rows: "Downloading 2 of 2 packages",
  "504 KiB of 504 KiB", and the bar under it empty. Find whether
  the download phase sets the bar at all.
  Cause found 2026-10-17: win.bar counts finished steps (oneup/gui/run.py
  sets its range to the step total and moves it at STEP_BEGIN and
  STEP_END), so it sits at 0 through the first step. Direction per
  ONEUP-0306's decisions: the bar follows the running step, half
  download, half install.
  Built 2026-10-17 to ONEUP-0239 §4.1.1: a step's value runs 0-1000
  (download half from _tick_activity's byte figure, else the package
  count; install half from install lines with a total and no byte
  fields), never backwards; the row's bar, win.bar (with a notch at the
  halfway point) and the badge ("Downloading · 18%") all show it. New
  module oneup/gui/step_progress.py. Tests: ONEUP-0239 INV-12, INV-11's
  amended figure. VM check by eye owed (§7) before shipped. Not done
  here: "Waiting" for a step not yet started (ONEUP-0314) and the
  running-step highlight (INV-16).
  Passed 2026-11-01 on a real run in the VM: the bar moves through both
  halves.
  **Layman:** The progress bar at the bottom shows nothing while updates download.
  Kind: fix.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0310] **In Rows the package list is squeezed to about one row, with empty space below it.**
  Seen 2026-10-17 in the VM (window 980x886): the table shows its
  header and one package; the space under it to the status lines is
  empty. The sketch's list fills that space.
  User's decision, 2026-10-17: Rows' package list always shows at least
  3 rows at the window's minimum size, not 6, so the smallest window
  fits a 1080-pixel screen. Measured first: at Noto Sans 10 Rows'
  minimum height is already 912; six two-line rows would add about 200.
  A taller window still gives the list all the spare height. This amends
  ONEUP-0239 §4.2 item 2 and INV-17 for Rows, so review-contract runs on
  the amendment before this is built. Cause of the one-row list: the
  package page's floor is six lines of the log's font
  (LayoutHost.apply_metrics), below the table's header.
  2026-10-17: review-contract gate on the amended ONEUP-0239 spec ran two
  loops to the spec cap (4ec6143 and the commit after it); Status
  Reviewed, so this item may now be built from it. Two fixes in the
  amended text: INV-17 now also holds Rows' table viewport under four
  row heights at the minimum size (a six-row floor no longer passes),
  and §3 item 15's 1080-pixel promise is scoped to the Normal text size,
  with the measured minimum heights (995 Normal, 1037 Large, 1105
  Larger, Noto Sans 10). Five verified findings outside the amendment
  are filed on ONEUP-0322, not fixed.
  2026-10-17 built. Each layout sets its own floor in its own rows
  (package_views.hold_rows): Rows 3 table rows, Rail 3 card rows,
  Spotlight 6 lines in each list; LayoutHost.apply_metrics keeps six
  lines for the log alone. hold_rows also drops cached sizes up to the
  window, because Qt stops passing a size change up at a hidden widget,
  and Spotlight's lists sit in one while the page shows its sentence.
  Test: INV-17's viewport half in tests/gui-smoke.py, red first (Rows 1
  row, Spotlight 2 lines), green after; window minimum at Normal,
  offscreen: Rows 960, Rail 791, Spotlight 676. Rail's floor is latent:
  its step column already makes the board taller than three cards, so
  removing it fails nothing today. Stays in progress for ONEUP-0239 §7's
  check by eye in the VM.
  2026-10-17 follow-up: the pre-push gate for ONEUP-0312 aborted
  gui-smoke (and right-to-left exited 139) inside hold_rows' cache walk:
  `layout.itemAt(i).layout()` returned a QWidgetItem, so `.count()`
  raised AttributeError while a window was built. Not reproduced in six
  full suite runs or 180 stress builds. The walk now finds nested
  layouts as the layout's QObject children (findChildren(QLayout)), so
  that call is gone; minimum sizes are unchanged (Rows 960, Rail 791,
  Spotlight 676) and ./local-CI.sh is green. Never released.
  Passed by eye 2026-11-01 in the VM: at Normal and 980x860 the table
  shows four rows; at Larger's minimum on 1080p, three.
  **Layman:** In the Rows layout the list of updates is only one line tall, even though there is room.
  Kind: fix.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0311] **In Rail the step names are cut off ("System…", "Flatpak…").**
  Seen 2026-10-17 in the VM at 980 px: the rail is too narrow for
  the name beside the switch. The sketch's rail shows the full name
  and a status line under it.
  2026-10-17: cause — RailLayout.apply_metrics added the switch's
  sizeHint().width(), which is -1 (ToggleSwitch is fixed-size with no
  size hint), so the rail was the switch's width short. Now uses the
  switch's real width. gui-smoke INV-17 titles half green in Rail at
  every text size. Stays in progress until the ONEUP-0239 §7 check by
  eye in the test VM.
  Passed by eye 2026-11-01 in the VM, all themes, Normal and Larger.
  **Layman:** In the Rail layout the names of the steps on the left are cut short.
  Kind: fix.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0312] **In Spotlight the Up next lines run off the side, with a sideways scroll bar.**
  Seen 2026-10-17 in the VM: each line holds name, versions, size
  and repository. The sketch shows a clock or tick, the name and the
  size only.
  2026-10-17 built. LinesDelegate.sizeHint gave a plain list's line its
  text's width, so Spotlight's lists scrolled sideways. A plain list's
  line now asks for no width; Qt makes it as wide as the list and the
  line elides. Test: INV-18 in tests/gui-smoke.py, a 200-character name
  in every view; red first (Spotlight's Up next 1307 and Done 1320 px of
  sideways scroll), green after. Rows' table and Rail's board passed
  already. Trimming the lines to symbol, name and size (§4.3) is
  ONEUP-0316's. Stays in progress for ONEUP-0239 §7's check by eye in
  the VM.
  Passed by eye 2026-11-01 in the VM, all themes, Normal and Larger.
  **Layman:** In the Spotlight layout, the waiting list's lines are too long and need sideways scrolling.
  Kind: fix.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0313] **Rows' package table matches the sketch: a status icon, a source label, full versions and tabs with counts.**
  Sketch: docs/design/sketches/rows.png. A tick, download arrow or
  clock per package instead of a State word column; a "Packman"-style
  label for the repository; old -> new versions in full; tabs "All ·
  24 / System · 24 / Flatpak · 0 / Firmware · 0" in place of the
  three filter buttons. A thin bar under the package downloading.
  2026-10-17, user: tabs All, System, Flatpak only; no Firmware tab.
  2026-10-17, user's decision: the app draws the state symbols itself
  (as it draws ToggleSwitch), not as font characters. Measured first:
  Noto Sans (google-noto-sans-fonts 20261001) has no tick (U+2713/2714),
  no down arrow (U+2193, 2B07, 21E9) and no clock (U+23F2, 25F7) by
  QRawFont.supportsCharacter; only Noto Sans Symbols 2, DejaVu or
  Adwaita do. This contradicts ONEUP-0239 §4.3 ("a character") and
  INV-3's QRawFont check, so the symbol half waits for the next
  amendment (ONEUP-0322's batch) and its review. The tabs, source label,
  versions and the downloading row's highlight are already in the
  Reviewed spec and are built first.
  2026-10-17, piece 1 of 4 built: the tabs read "All · N", "System · N",
  "Flatpak · N" (short words in layout_rows' _FILTERS), and follow the
  model; the package total (trailing-aligned) and the size link sit at
  the tab strip's trailing end; Rows' summary line is gone. Each tab's
  minimum width is its label with a count of 9999, so a growing count
  moves no tab (§4.2 item 3; setMinimumWidth, as INV-11 forbids
  setFixedWidth). Tests in tests/gui-smoke.py (ONEUP-0313 checks), red
  first. Left, in order: (2) the tab look in both sheets, the checked
  tab filled with a focus pair derived from that fill as #RunBtn's
  (§4.8, ONEUP-0076); (3) the table: name with a rounded source label on
  the same line, versions old → new in the fixed-pitch font; (4) the
  downloading row of win.latest_package highlighted. The state symbols
  wait for ONEUP-0322's amendment and its review.
  2026-10-17, piece 2 of 4 built: the tab look. The user chose a solid
  fill: the checked tab is filled with the theme's ghosthov blue, its
  label black or white (derived key tabink, 4.5:1); the others are bare
  text with a transparent rest border, so checking a tab resizes nothing.
  A focused checked tab takes tabfocusfill/tabfocusink, derived from
  ghosthov as #RunBtn's pair is from its own fill; an unchecked one keeps
  the card's pair. The overlay keeps its ghost look, restated under
  #PackageFilter. ONEUP-0076's §4.2 table was not amended: ONEUP-0239 §4.8
  states the rule. Left: (3) the table, (4) the downloading row.
  2026-10-17, piece 3 of 4 built: the table. The package cell is one
  line: the name, then the repository in a rounded label (SourceDelegate),
  elided past 16 average character widths; the cell's text still holds
  both, so tooltip and screen reader are unchanged. The label's colours
  are PackageTable properties set by both sheets: the badge's fill and
  ink, and under the overlay the card ringed in border. No new palette
  key. Versions use the desktop's fixed-pitch font (QFontDatabase
  FixedFont: Hack here) in a 28-character column. Rows are one line
  tall. The name's width is asked of the style; a guessed margin elided
  short names. Tests 5ca495f (red first), fix 27b1299; ./local-CI.sh
  green. Left: (4) the downloading row of win.latest_package
  highlighted. The state symbols wait for ONEUP-0322's amendment.
  2026-10-19, piece 4 of 4 built: the row of win.latest_package,
  while its shown state is downloading, is filled in the checked tab's
  pair (ghosthov/tabink; btn/btntext under the overlay), every cell of
  it; the focus fill still wins on a focused current package. No new
  palette key. PackageItems' NOW_ROLE from package_views.downloading_now;
  colours as PackageTable nowFill/nowInk. Test a6dc680 (red first), fix
  02b4430; ./local-CI.sh green; three mutations killed. All four built
  pieces are done. Left: the state symbols, which wait for ONEUP-0322's
  amendment and its review; then the by-eye VM check.
  The symbols, built 2026-10-30: symbols.STATE_SHAPES, a clock, down
  arrow, down arrow onto a line, tick, cross and dash, in the text's
  ink, in Rows' State cell and Spotlight's lines. All of this item's
  pieces are now built; waits on the by-eye VM check.
  By-eye pass 2026-10-30, first half only (VM, Fusion style, fed
  markers, midnight run screens for all three layouts, daylight Rows
  checked screen, high-contrast Spotlight run screen, Larger Rows run
  screen; the other captures in /mnt/Games/oneup-vmtest/look/ were not
  read). Read against docs/design/sketches/. Nothing here is signed off:
  it must be redone on a rebuilt RPM. Failed: ONEUP-0352, ONEUP-0353.
  Differences noted and left alone as the spec's own: the three-line
  message strip's empty band (§4.4), Rail's done/now/to go legend, no
  Firmware tab, Rows' highlighted row (black on blue, measured 7.97:1).
  Not judged yet: "Show technical log" sits one hidden slot short of the
  right edge in Rows and Rail, where the sketch has it flush
  (openlog_btn's kept slot); Rows' versions are all bold where the
  sketch dims the old one; Spotlight's headline is smaller than the
  sketch's; Downloaded and Time left read "not known" with fed markers,
  so they need a real run's screen.
  Passed by eye 2026-11-01 in the VM. The list of differences judged:
  versions are not bold, it is one font, and light on dark draws
  heavier; dimming the old version is in no spec, left. The log button's
  slot and Spotlight's headline went to ONEUP-0355.
  **Layman:** The Rows update list gets the sketch's icons, source labels and counted tabs.
  Kind: ux.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0314] **Every step shows a status label, and step descriptions are short, as in the sketches.**
  Sketches: "Downloading · 35%", "Waiting", "Up next · nothing to
  update"; descriptions such as "openSUSE and Packman packages" and
  "Free up disk space". Today only the running step shows a pill
  ("2/2") and the descriptions are long and technical.
  2026-10-17, user: wording and "Waiting" settled on ONEUP-0306.
  2026-10-19: built — ade4082 (test, red first), 70489b1 (code).
  The rows carry §3 item 13's short descriptions; on a run each
  selected step says Waiting until it starts, and a step the run
  never reached drops it at the end. The badge's Downloading ·
  35% / Installing · 60% words were already built (ONEUP-0306).
  No "Up next" step badge: the spec has none (that phrase names
  Spotlight's list). Stays in progress for ONEUP-0239 §7's check
  by eye in the VM.
  Passed by eye 2026-11-01 in the VM, all themes, Normal and Larger.
  **Layman:** Each step says Waiting, Downloading or Up next, with a short description under its name.
  Kind: ux.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0315] **Rail matches the sketch: package cards in two columns, a coloured progress strip and a large heading with counts.**
  Sketch: docs/design/sketches/rail.png. Cards with a dot, name and
  size, versions, a source label and the state written on the card;
  the strip green / blue / grey and still patterned (colour never
  alone, ui-and-accessibility.md §3); "System packages" large, "24
  updates · 17.5 MiB to download" and "3 done · 1 now · 20 to go".
  2026-10-19, user's screenshot of Rail at idle after a check, beside
  rail.png: still lacking the step title in large type, two card columns
  (three shown), and the sketch's card shape (state dot, name with size
  trailing, fixed-pitch versions, source label, state word trailing).
  Asked the user, unanswered: the empty band between the board and the
  status line is the message strip's fixed height (ONEUP-0239 §3 item 4,
  user 2026-10-12); recommended leaving it unless it looks too tall.
  2026-10-19, user: leave the band between Rail's board and the status
  line at the message strip's fixed height. Question closed.
  2026-10-19, built (test 8093428, code dba0450): large step heading;
  "N updates · S to download" with the size link and the counts at the
  line's trailing end; strip done blocks green (switchon), now hatching
  blue (ghosthov), fills kept, legend line added; cards in two columns
  (PackageBoard, scroll bar always shown), each a dot, name and size,
  fixed-pitch versions, source label and state word, the downloading
  card ringed in blue. Built to §4.3, the newer text; §4.3.1's stale Rail
  bullet is ONEUP-0322 item (2). Sizes still print with no decimal place
  (§4.3.1 asks for one): filed separately. Stays in progress for
  ONEUP-0239 §7's by-eye VM check.
  Passed by eye 2026-11-01 in the VM; a cut word at Larger went to
  ONEUP-0354.
  **Layman:** The Rail layout shows each update as a card, with a coloured strip and a clear heading.
  Kind: ux.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0316] **Spotlight matches the sketch: a large Now panel with three figure boxes, and clean Up next and Done lists.**
  Sketch: docs/design/sketches/spotlight.png. "NOW · SYSTEM
  PACKAGES", the package name in large type, its description and
  versions, a bar, and boxes for Packages, Downloaded and Time left.
  Step tiles with short names and a status word.
  2026-10-19, built (test c320a55, code 4c42a20): tiles with short
  titles on one line; a raised panel with "Now · {step}", the latest
  package as "Downloading {name}" in large type, its description, source
  and versions, the step's percentage large at the trailing end, the bar,
  the status line and three sunk boxes (Packages, Downloaded, Time left);
  the size link at the trailing end of "Up next · N"; "Done · N"; each
  list line the state word, name and size trailing. Time left reads "not
  known" until ONEUP-0318. The state word stands where the drawn symbol
  goes once ONEUP-0322 lands. The footer's three status lines and Run /
  Check showing are ONEUP-0317's and ONEUP-0308's. Stays in progress for
  ONEUP-0239 §7's by-eye VM check.
  Passed by eye 2026-11-01 in the VM; figures read real values on a real
  run; the headline's size went to ONEUP-0355.
  **Layman:** The Spotlight layout shows what is happening now in large type, with three clear figures.
  Kind: ux.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0317] **The footer is one summary line and a filled red Stop, as in the sketches.**
  Sketches: "Downloading 4 of 24 · 6.2 of 17.5 MiB · about 40 s
  left" over one bar, and one "Show technical log" link. Today: three
  lines of status, two log links.
  2026-10-20, built (test 1567906, code in the commit after it): the
  status is one line, "System packages · Downloading 4 of 24 · 6 MiB of
  18 MiB", then "System packages · Installing 7 of 24"; a stall's
  sentence ends it. A refresh, a check and a stop request keep their own
  text, the refresh with its "Fetching {source} — {time}" clock, and a
  total of 0 shows the running tally: ONEUP-0322 items (4) and (5),
  built ahead of their spec wording because the liveness trap and
  marker-protocol.md §4.3 require them. The rate and "still working" are
  off the line. bar_caption and activity are in no layout and never
  shown. "Open log file" shows only while the log is shown, in a slot
  that keeps its size. Stop is filled with btn_danger, its focus cue
  derived from that fill as Restart's is; with the overlay on it takes
  btn. stopfg and stophov now colour nothing: ONEUP-0326. The time left
  is ONEUP-0318's. Stays in progress for ONEUP-0239 §7's by-eye VM check.
  Passed by eye 2026-11-01 in the VM, all themes, Normal and Larger.
  **Layman:** The bottom of the window shows one clear line about progress, and a red Stop button.
  Kind: ux.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0318] **Show an estimated time left while packages download.**
  The engine already reports bytes done and total ("504 KiB of 504
  KiB"), so a rate and an estimate can be worked out. Download only:
  installing has no reliable size to time against. Wording stays an
  estimate ("about 40 s left").
  2026-10-20, built (test 45f72ba, code 27728b2): while the system step
  downloads with a known total, the status line ends with an estimate
  from the whole-download rate, "about 40 s left", "about 3 min left",
  "about 1 h left", and Spotlight's Time left box shows the same. A
  stall's sentence takes its place; the install half and an unknown
  total show none. The wording is three plural sentences in _Counted.
  Stays in progress for ONEUP-0239 §7's by-eye VM check.
  Passed 2026-11-01 on a real run in the VM: "about 50 s left" in the
  line and the Time left box.
  **Layman:** While updates download, OneUp estimates how long is left.
  Kind: feature.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- 🚫 [ONEUP-0319] **Find whether zypper reports per-package download progress, for the sketches' percentage.**
  The sketches show "Downloading · 62%" for one package. ONEUP-0239
  said zypper prints none. Check zypper's machine-readable output
  (--xmlout) for per-file download progress before promising it.
  Investigated 2026-10-17: yes. zypper's XML schema
  (/usr/share/zypper/xml/xmlout.rnc, download-progress-element) gives
  each download's url, percent and rate in bytes per second. The
  engine runs dup without --xmlout today (oneup/engine/steps.py), so
  this needs an engine change and a new marker. User's decision,
  2026-10-17: build it in 2.0.0 ("v2.0.0 is supposed to be the full
  redesign"). That approves a third exception to the marker freeze
  (docs/reference/marker-protocol.md §5.1). It touches the engine, the
  marker contract and the privileged dup call, so it gets its own spec
  at this id, gated by review-contract; ONEUP-0239's amendment
  (ONEUP-0306) cites it.
  Dropped 2026-10-17 by the user: per-step progress in two halves
  (download, then install) replaces a per-package percentage. It
  needs no engine change; reading zypper's XML would have meant
  rebuilding every parser that reads dup's text output (progress,
  PKG states, failures, reboot advice, "Nothing to do."). See
  ONEUP-0306.
  **Layman:** Check whether OneUp can show how far along each package's download is.
  Kind: feature.
  Source: sketch-comparison-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0320] **The header's Recenter button shows a symbol instead of a word, so it is smaller.**
  User's decision, 2026-10-17, while confirming ONEUP-0306's
  defaults. The sketches have no Recenter; the user keeps it, smaller.
  The button keeps "Recenter" as its accessible name and tooltip. The
  symbol must be one the app's font draws (ONEUP-0297: test with
  QRawFont, not inFontUcs4, which counts fallback fonts).
  2026-10-20, user's decision: a crosshair drawn by the app (a circle with
  four ticks), in the theme's text colour, not a font character. Noto
  Sans draws no arrow or geometric symbol (QRawFont, U+2000 to U+2BFF:
  punctuation, letterlike marks and U+25CC only), so no font symbol
  reads as "centre". The spec's QRawFont clause for recenter_btn (§4.1,
  §7) changes with ONEUP-0322's amendment; build after its
  review-contract run. Accessible name "Recenter" and the tooltip stay.
  Built 2026-10-30: symbols.SymbolButton draws the crosshair in the
  label's colour at rest, on hover and on focus, in every theme and the
  overlay. Accessible name Recenter and the tooltip kept. Rows' window
  minimum went from 654 to 630 pixels wide (offscreen, one measurement).
  Waits on the by-eye VM check.
  Passed by eye 2026-11-01 in the VM.
  **Layman:** Recenter stays, but as a small symbol button beside Settings and About.
  Kind: ux.
  Source: user-request-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0322] **ONEUP-0239 spec: settle the badge word past halfway, and Rail's summary wording.**
  Found by the review-contract gate on ONEUP-0310's amendment,
  2026-10-17. Both are verified and outside that amendment's text, so
  they are filed here, not fixed. Fold them in directly; do not
  re-review to rediscover them.
  (1) [Q3] docs/specs/ONEUP-0239-fixed-layouts.md §4.1.1 item 3 and
  §4.1.2 against §3 item 9 ("the words always say which half it is
  in"): the spec does not say which phase word the badge shows once
  the step's value has passed 500 and a later PROGRESS line still says
  download. INV-12 feeds that case (PROGRESS|system|3|4|download|700|1000
  leaves both bars at 750) but checks only the bars. Built code:
  step_progress.download() passes "download" to _set, so the badge reads
  "Downloading · 75%" on a bar in its install half. §4.1.2's "download
  half" has the same two readings, so the time left may return. Proposed
  fix: say the phase word and §4.1.2's download half follow the half the
  value is in, and add a badge check to INV-12 after the 700|1000 line;
  the code in step_progress follows.
  (2) [Q2] §4.3 Rail item 1 has the step's title in large type, then
  "24 updates · 17.5 MiB to download" with the size link, the counts
  sentence at the trailing end; §4.3.1's Rail bullet still says the
  summary reads the title, the package count and total size, then the
  counts. A builder of Rail's look following §4.3.1 keeps one
  summary_sentence. Proposed fix: point §4.3.1's Rail bullet at §4.3,
  or strike it as the other ONEUP-0306 edits do.
  Also noticed, not this spec's: ONEUP-0064 INV-6 and ONEUP-0076 §4.2
  place recenter_btn in SettingsDialog, while window.py adds it to
  header_row.
  Three more from the same gate, 2026-10-17, also verified and outside
  ONEUP-0310's text. Fold them in directly.
  (3) [Q2] §1 "Every package shows its name, versions, size, source and
  state" against §4.3 Spotlight item 3 ("each line a state symbol, the
  name and the size") and §4.3's common paragraph (Spotlight's tooltip
  and accessible text are "the state word, the name and the size").
  layout_spotlight.py still puts versions and source on each line. A
  builder following §4.3 drops them, so Spotlight alone hides them.
  Fix: limit §1's sentence to Rows and Rail, or add versions and source
  to Spotlight's line and its tooltip text.
  (4) [Q2] §4.1.3: during a check or a refresh `status` keeps today's
  text and only `activity`'s stall sentence joins it; `activity` is
  hidden in no host. .claude/rules/engine-traps.md requires "a liveness
  line in the GUI" (ONEUP-0048). The stall sentence fires on silence
  (quiet >= STALL_SECONDS in run._tick_activity), and a mirror trickling
  dots is not silent, so the moving "{what} — {waited}" clock is the
  only signal left and §4.1.3 removes it. Fix: during a check or a
  refresh the status line also carries activity's "{what} — {waited}".
  (5) [Q2] §4.3.1 (*Packages* reads `done` of `total`; "A box whose
  figure is not known reads not known") and §4.1.3 ("each part shown
  only when known") against docs/reference/marker-protocol.md §4.3:
  "total of 0 means unknown, and must be rendered as a running tally" —
  "37 so far". The prefetch sends a known `done` with total 0. Fix: with
  total 0, *Packages* and the status count show the running tally.
  Decided (2026-10-17, user): to keep review cost down, make these spec
  fixes together with the next change that amends ONEUP-0239, so one
  review-contract run covers both. Not a separate review.
  2026-10-17, one more for the same amendment: ONEUP-0310's build makes
  §4.2 item 2's sentence "Today's floor is six lines of the log's font
  (LayoutHost.apply_metrics), which holds one or two table rows" false.
  Each layout now sets its own floor (package_views.hold_rows);
  LayoutHost.apply_metrics keeps six lines for the log alone. Delete the
  sentence.
  2026-10-17, add to this amendment (user's decision on ONEUP-0313):
  state symbols are drawn by the app, not font characters. Rewrite
  §4.3's "state symbol is a character" and INV-3's symbol-table and
  QRawFont checks for drawn shapes: six distinct shapes, the STATE_WORDS
  word still the tooltip and accessible text. This sets direction, so
  the amendment goes through review-contract.
  2026-10-19, found building ONEUP-0316: (3) [Q2] §4.2 item 2 says
  "a tile wraps its title to two lines"; §4.3 Spotlight item 1 (ONEUP-0306)
  gives tiles short titles, built on one line in 4c42a20, never cut short
  (INV-17). Fix: say a tile's short title fits on its line.
  2026-10-20: items (4) and (5) are built, in ONEUP-0317: a refresh's
  status keeps its clock, and a total of 0 shows the running tally. The
  spec wording still owes both; amend it to match the code.
  2026-10-20, add to this amendment (user's decision on ONEUP-0320):
  recenter_btn's symbol is a crosshair drawn by the app, like the state
  symbols, not a Noto Sans character. Rewrite §4.1's "the symbol is one
  Noto Sans ... draws — tested on it with QRawFont" and §7's
  recenter_btn QRawFont bullet: a drawn shape in the theme's text
  colour, the accessible name "Recenter" and the tooltip unchanged.
  Shipped 2026-10-30. Spec amended (loop-log row 0322-amend). No gate:
  the spec is past the two review loops a spec gets (global
  rules/14-contract-gate.md, settled by the user 2026-10-30), so the
  2026-10-17 note asking for a review-contract run no longer applies;
  the build read it. Items (1) to (5), the floor sentence, the tile
  sentence, the drawn state symbols and the drawn crosshair are all
  written. The build also found that Spotlight's Packages box said not
  known with a total of 0, and that INV-17's title check passed on
  labels the paint elided; both fixed, the check now asks elidedText.
  Left as noticed, not this spec's: ONEUP-0064 INV-6 and ONEUP-0076 §4.2
  still place recenter_btn in SettingsDialog.
  **Layman:** Two small unclear spots in the layouts plan, found while checking the Rows list change, need a decision.
  Kind: doc-fix.
  Source: review-contract-ONEUP-0310-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0323] **The package lists keep the same text size whatever Text size is chosen.**
  Found 2026-10-17 while building ONEUP-0310. INV-17's new test reads
  each view's row height at every TEXT_SCALES entry, and it is the same
  at all three: Rows' table 42 px, Rail's card 67 px, Spotlight's line
  25 px (offscreen, Noto Sans 10). Cause: oneup/gui/theme.py gives labels
  and buttons a scaled font-size, but its rules for #PackageTable,
  #PackageBoard and #PackageLists set none, so the views keep the app's
  default font. ONEUP-0239 §4.2 item 1 sizes every area from the current
  font and recomputes on a text-size change, and ui-and-accessibility.md
  §4 covers scaling. Once fixed, the floors (ONEUP-0310) follow on their
  own: they read the views' own row heights.
  Built 2026-10-21 (aa9cb7d). theme.py's three package views and the
  table's headings take fs_list, a new _FONT_SCALE entry at 1.0, so
  Normal is unchanged. gui-smoke reads each view's row height at every
  TEXT_SCALES entry: offscreen, Rows 25/27/31 px, Rail 89/96/108 px,
  Spotlight 25/27/31 px. Red before the fix (6ecdabf); removing the
  font-size again turns it red. Waits on the by-eye VM check.
  Passed by eye 2026-11-01 in the VM, Normal and Larger.
  **Layman:** Making the text larger in OneUp makes every label bigger except the list of updates, which stays small.
  Kind: accessibility.
  Source: ONEUP-0310-build-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0324] **The header's three buttons are one height, whatever their labels hold.**
  Seen by the user on the installed 2.0 preview: Settings is taller
  than Recenter and About. Measured: Noto Sans has no gear (U+2699), so
  Qt draws "⚙" from DejaVu Sans, whose taller line grows that button's
  sizeHint (43 px against 42 offscreen at Normal; about 3 px in the
  user's screenshot). Fix: _pin_header_widths also pins each header
  button's minimum height to the tallest one's sizeHint, re-run on every
  style or font change as the width pin is.
  2026-10-17: built and pushed (6043699 test, red first; 28e3830 fix);
  ./local-CI.sh green. Stays in progress until the user sees it on a
  rebuilt install (the VM check owed for ONEUP-0313 is the moment).
  Open, asked and unanswered: the action row's Run button is about 3 px
  taller than Check for updates (more padding, larger bold text, on
  purpose as the primary action). Recommended leaving it; match only if
  the user says so.
  2026-10-19, user: leave Run about 3 px taller than Check for updates,
  as the primary action. Question closed.
  Measured by eye 2026-11-01 in the VM: the three buttons are one height
  in every theme. 2026-11-01, user: they line up. Closed.
  **Layman:** Settings stood taller than Recenter and About; now all three line up.
  Kind: fix.
  Source: user-report-2026-10-17.
  Lanes: gui.

- ✅ [ONEUP-0325] **Package sizes print with one decimal place for KiB and MiB, as every sketch does.**
  docs/specs/ONEUP-0239-fixed-layouts.md §4.3.1 (ONEUP-0306): _format_size
  in oneup/gui/markers.py "gains one decimal place for KiB and MiB, as
  every sketch prints them". Not built: it prints "15 MiB". No item owned
  it; found while building ONEUP-0315. Shared by every view and the
  size link, so tests quoting sizes need checking.
  2026-10-20, built (test 3324ef1, code 7c0881c): KiB and MiB print
  with one decimal place, a whole number included ("57.6 KiB", "1.0
  MiB"); bytes and GiB unchanged. The extra digit showed that the
  warm-cache test never reached its total (86.0 of 86.4 MiB, both shown
  as "86 MiB"); its fixture now does. Stays in progress for ONEUP-0239
  §7's by-eye VM check.
  Passed by eye 2026-11-01 in the VM.
  **Layman:** Sizes like "15 MiB" will read "14.8 MiB", matching the approved pictures.
  Kind: ux.
  Source: ONEUP-0315-build-2026-10-19.
  Lanes: gui.

- ✅ [ONEUP-0326] **Retire the stopfg and stophov palette keys, which no stylesheet uses since Stop is filled.**
  ONEUP-0317 fills Stop with btn_danger (its label is measured by
  contrast.py's btnfg row), so stopfg and stophov colour nothing. They
  stay in every palette, and contrast.py still measures them on card,
  because docs/specs/ONEUP-0027-themes.md names them as Stop's keys.
  Remove the keys, their contrast rows and ONEUP-0027's lines together.
  Shipped 2026-10-21. Both keys left all eight palettes and their four
  rows left contrast.py; ONEUP-0027 §2 and §4.7 drop them and name Stop's
  label as part of the danger family's. gui-smoke now checks every palette
  key is used by the stylesheet or read by name, outside contrast.py — red
  on stopfg/stophov before the fix. No visible change, so no VM check.
  **Layman:** Tidy away two colour settings the Stop button no longer uses.
  Kind: chore.
  Source: ONEUP-0317-build-2026-10-20.
  Lanes: gui.

- ✅ [ONEUP-0327] **Settings' gear symbol is not in Noto Sans, so it may draw as an empty box.**
  Found while choosing ONEUP-0320's symbol: QRawFont for Noto Sans,
  openSUSE's interface font, reports U+2699 (the gear in "⚙ Settings",
  oneup/gui/window.py) unsupported, as ONEUP-0297 found for U+24D8. It
  draws here only through a fallback font. Measured 2026-10-20 on this
  host; not yet seen on the clean VM.
  Built 2026-10-30: my call, not a user decision: the gear is drawn by
  symbols.gear, as Recenter's symbol is, rather than dropped; the label
  is now the word Settings. Waits on the by-eye VM check.
  Passed by eye 2026-11-01 in the VM: the gear is drawn on the clean
  install.
  **Layman:** The little gear on the Settings button may show as a blank square on a fresh openSUSE install.
  Kind: fix.
  Source: ONEUP-0320-build-2026-10-20.
  Lanes: gui.

- ✅ [ONEUP-0329] **On Tumbleweed, Check counts updates with list-updates, which misses what dup will change.**
  Run log 2026-10-23_074231: --check said 524; zypper dup planned 883 up,
  3 down, 41 new, 26 removed (927 to fetch). steps.system_updates reads
  `zypper list-updates`, whose solver will not remove or add packages, so
  a stack transition (Plasma 6.8) is held back from its count. An exact
  count needs `zypper dup --dry-run`, which needs root; a user-namespace
  run was tried and fails (/run/zypp.pid, key import). Needs a user
  decision on the route.
  User decision 2026-10-23: on the service route, the system service
  runs the real `zypper dup --dry-run`; the AppImage keeps the rootless
  count, worded "at least N". Changes security.md §12, so it needs a
  spec and review-contract first.
  Spec docs/specs/ONEUP-0329-exact-update-count.md gated by review-contract
  2026-10-23: 2 loops (the spec cap), 14 verified, 13 fixed, 1 surfaced;
  Status Reviewed (commits b16636c, 7f1e1e2). Deferred, verified and
  unfixed, needing a user decision before build: a tray (_tray_check has
  no run guard) or weekly timer check can start while a run is between
  root operations, e.g. after system-download and before system-commit.
  Its dry run then refreshes repositories as root mid-run and holds the
  service's one job slot for up to CHECK_DRY_RUN_SECONDS. Proposed fix:
  the engine's --check reads run.state and, while a live run holds it,
  takes the at-least fallback without asking the service. Do not
  re-review to rediscover this; fold it in directly.
  2026-10-23: review-contract loop 3 (continued run, one loop, on baa6d7e) — af8254a. Fixed: INV-12's test now reads the service's own
  `session opened` / `session refused` audit lines; §8 points ONEUP-0249 §4.4 item 4 at the check's flags. Surfaced to the user, not fixed: (1) a run
  started during a check's dry run meets `repos.lock_holder` before any root operation unless PackageKit is active, so it stops as "busy" instead of
  §4.7's wait — against §4.2 step 0's last sentence and §6; (2) zypper 1.14.101's binary carries a `<to-change-vendor>` element §4.3's table lacks,
  so a vendor-changing snapshot (the 23 October one had 3) takes the fallback. Filed here, out of the gated change's radius: INV-4's "count 8, rows 7"
  half sits in tests/parsers-test.py, but §4.3 has `system_changes`, which needs a service session, build the count and rows — the test needs a pure
  helper or a run-tests.sh scenario.
  2026-10-23: review-contract loop 4 (a continued run of one loop on
  b8173a5) on docs/specs/ONEUP-0329-exact-update-count.md: 1 verified, 1
  fixed, 2 dismissed. §4.7's lock wait now names lock_holder's holder
  instead of "another OneUp task". Nothing surfaced or filed. Status
  stays Reviewed; the spec is ready to build.
  Shipped 2026-10-23 on v2, built to
  docs/specs/ONEUP-0329-exact-update-count.md (Status Implemented). The
  engine's --check asks the service for check-dry-run (rootops), reads
  it with parsers.change_list and builds the count in
  steps.system_changes; anywhere that cannot answer, the rootless count
  carries basis at-least on CHECK|system and CHECK|TOTAL. CHECK_ITEM
  gains change. A run waits on Busy (privilege._service_job) and on
  zypp's lock on the service route (__main__._wait_for_lock). The window
  words at-least in the badge, summary, tray and weekly notification,
  and reads new / to be removed in the package list. §4.8 measured:
  repository holds the alias; a removal's edition is the installed one;
  nothing to do prints an empty install-summary (taken on this machine,
  not the VM). Item 4 (vendor-only listing) not yet measurable. By hand
  still owed: one check from the window and one from the tray on a
  packaged install, beside a root dry run; the installed service here
  predates check-dry-run, so it needs a v2 RPM first.
  Hand check 2026-10-30 in the VM (Live ISO, RPM from v2 8f01a14,
  desktop session, service route): the window's check said 826; `sudo
  zypper -n dup --dry-run` said 387 to upgrade, 425 new, 14 to remove,
  also 826. The tray half of the owed check was not run. Also seen, not
  yet judged: during that run's download the status read "Downloading
  812 of 812 · 1017.7 MiB of 1017.4 MiB" (ONEUP-0335 (d) territory).
  Tray half checked 2026-11-01 in the VM, RPM from v2's tip, desktop
  session: tray._tray_check's total said 881; a root `zypper -n dup
  --dry-run` said 439 to upgrade, 428 new, 14 to remove, also 881. The
  hand check is complete.
  **Layman:** Check said 524 updates; the real update changed 927 packages.
  Kind: fix.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0330] **A system update that fails part-way still runs the steps after it.**
  Run log 2026-10-23_074231: rpm aborted at 319/953 (systemd-experimental,
  SELinux lsetfilecon). The driver loop in oneup/engine/__main__.py runs
  every selected step regardless, so orphans would have run on a
  half-updated rpm database.
  Contract gate run 2026-10-23 (review-contract): testing.md §5 item 2
  converged in 2 loops (a348156, a42a5a5); ONEUP-0054 INV-2 reached the
  spec cap of 2, calm (c26fb74, da49809). The fix may be built. INV-2 names
  the test legs it owes: a needs-rebooting 102 leg asserting REBOOT|no, no
  SERVICES and DONE|errors, and a window-suite scenario with an earlier
  repo-slow hint. Open for the user: what INSTALLED's sys_changed says
  after a part-updated run (it decides the rollback button).
  State 2026-10-23: contract gate done (testing.md converged; ONEUP-0054
  calm cap). Red tests committed (c71de9a, 384c681). Decisions taken
  2026-10-23 on the gate's three questions: no rollback button after a
  part-updated run (sys_changed stays no); the WINDOW leads with the
  part-updated hint (insert it first in run.py's HINT handler); no
  service restart either. Fix plan: steps.py SYS_PARTIAL set in _failure
  when the commit log holds a completed '(n/m)
  Installing|Removing|Upgrading: … done]' line; skip the repo-scoped
  probe when partial; __main__ loop breaks on SYS_PARTIAL;
  _reboot_and_services skips needs-rebooting and restart-list when
  partial; _summary prints 'only partly updated'.
  Shipped 2026-10-23: steps.SYS_PARTIAL, set when the commit fails after
  parsers.rpm_changed sees a completed Installing/Upgrading/Removing
  line; the driver loop stops after it, no reboot or service restart is
  advised, the repo-scoped probe is skipped, and the summary says 'only
  partly updated'. Engine suite 544/0.
  Ported to main 2026-10-23 (05344f2, user-approved): the Bash engine's
  rpm_changed and SYS_PARTIAL, and testing.md §5 item 2's exception
  ported verbatim. Owes a 1.4.x. main's other unmerged commits wait for
  the next release merge.
  **Layman:** After the system update broke half-way, OneUp went on to Flatpak and would have removed leftover packages.
  Kind: fix.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0331] **The summary after a half-finished system update does not say the system is half-updated.**
  Same run. REBOOT said no and the hint blamed a package conflict.
  Needs a warning that the system is part-updated, not to restart yet,
  and the next step (run the update again, or zypper dup in a terminal).
  State 2026-10-23: red window test committed (384c681). New HINT codes
  system-incomplete (Tumbleweed, command sudo zypper dup) and
  system-incomplete-leap (sudo zypper update) via HINT_COMMANDS; the
  sentence says the system is partly updated, not to restart, run the
  update again, else finish in a terminal with {command}.
  Shipped 2026-10-23: HINT codes system-incomplete and
  system-incomplete-leap, with sudo zypper dup / sudo zypper update in
  HINT_COMMANDS; run.py's HINT handler puts them first. Window suite
  1035/0.
  Ported to main 2026-10-23 (05344f2): main's window puts the
  part-updated hint first, found by its opening sentence; a check pins
  that sentence to the engine's.
  **Layman:** The window said only 'Finished with 1 error'; it must warn not to restart and say what to do next.
  Kind: fix.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0332] **An rpm install failure is hinted as a package conflict.**
  steps._failure's conflict regex matches 'conflict' anywhere, and every
  commit prints 'Checking for file conflicts: [...done]'. So any commit
  failure not caught earlier reads as package-conflict. Needs an
  install-failed case naming the package ('Installation of X failed')
  and a tighter conflict match.
  State 2026-10-23: red engine test committed. Cause measured: 'Checking
  for file conflicts: […done]' matches the conflict regex in
  steps._failure. Fix: strip that line before the conflict match; new
  code install-failed for 'Installation of X failed' when no package
  changed.
  Shipped 2026-10-23: the 'Checking for file conflicts' line no longer
  matches the conflict arm; new HINT code install-failed names the
  package when rpm failed before changing anything, and the run goes on.
  Ported to main 2026-10-23 (05344f2).
  **Layman:** The hint blamed a third-party repo when rpm itself failed to install a package.
  Kind: fix.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0333] **On the service route the window says to approve a password popup that never comes.**
  oneup/gui/run.py start_run sets 'Authenticating… (approve the password
  popup)' at every run start. On the service route polkit can answer
  yes without asking, and the snapshot and refresh then take a minute
  under that text.
  State 2026-10-23: red window test committed (384c681). Fix in
  run._launch: the popup sentence only when not win._service_route and
  not win.auth_btn.isChecked(); otherwise 'Starting the update…'.
  Shipped 2026-10-23: run._launch says 'Starting the update…' on the
  service route or with passwordless on; the popup sentence only on the
  sudo route with passwordless off.
  Ported to main 2026-10-23 (05344f2): main has no service route, so the
  popup sentence is dropped when Passwordless is on.
  **Layman:** For about a minute OneUp asked you to approve a password popup that never appeared.
  Kind: fix.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0334] **The package details dialog crashes on rpm output that is not UTF-8.**
  2026-10-23_window-stderr.txt: details_dialog._fetch runs rpm with
  text=True and no errors='replace'; UnicodeDecodeError, twice.
  Fixed 2026-10-23: test 18ea290, fix 4e7f283 (errors="replace" in
  details_dialog._fetch and package_details._rpm). Window suite: both
  ONEUP-0334 checks ok. Not pushed yet: v2 carries red tests for
  0330-0333.
  **Layman:** Opening some packages' details threw an error because their text was not plain UTF-8.
  Kind: fix.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0335] **The window's package counts and sizes disagree with zypper during a parallel download.**
  Same run. (a) zypper's parallel preload prints 'Preloading: X [done]'
  then 'Retrieving: X (n/927)' for the same package with no [done], so
  the engine emits PKG downloading after downloaded. (b) parsers.to_bytes
  keeps one decimal: 1.75 GiB becomes 1.7 GiB. (c) package_views.GROUP
  counts downloaded as 'now', so 927 waiting packages read as now.
  (d) the header counts rows as they arrive, removals included.
  User decision 2026-10-23: done = installed/removed/unchanged; now =
  only the one package being downloaded or installed;
  downloaded-but-not-installed stays in to go.
  Not started. Causes measured on the 2026-10-23 log: preload then
  Retrieving re-emits PKG downloading (parsers.PackageLines); to_bytes
  keeps one decimal (1.75 GiB -> 1.7); GROUP puts downloaded in now
  (user decision recorded above). Header count (d) depends on
  ONEUP-0329.
  State 2026-10-23: (b) fixed — to_bytes keeps every fractional digit
  (the run's total read 1825361100 for 1.75 GiB; the per-package sum was
  1879799939). (a) needs no change: every package got Preloading [done]
  then Retrieving, and packages.PackageModel.apply already never moves a
  state backwards (ONEUP-0259 §4.4), so the window keeps it downloaded.
  (c) is pinned by docs/specs/ONEUP-0239-fixed-layouts.md's group table
  (now = downloading, downloaded): the user's decision changes a gated
  spec, so it needs the amendment and review-contract before the code.
  (d) waits on ONEUP-0329. docs/plans/ONEUP-0054-python-engine.md stage
  1 still describes the one-digit to_bytes; left as the done stage's
  record.
  2026-10-23 review-contract on ONEUP-0239's amendment (rows 7-8,
  capped, Status Reviewed; 99811f6, ca886f7): (c) now also needs an
  engine change. parsers.PackageLines reports a Retrieving:-fetched
  package `downloading` and never moves it on, so on a run without
  zypper's parallel preload every fetched package stayed in now. Spec
  §4.3.1: report it `downloaded` at the next package's Retrieving: line,
  the pass's first action line, or the pass's end; proc._filter_lines
  changes with it (one result per line today); INV-21 gains a
  tests/parsers-test.py half. Filed, outside the amendment: the
  download-only mock's line `Retrieving: alpha-2.0-1.1.x86_64.rpm
  [done]` (tests/run-tests.sh) parses as a second package, edition
  `2.0-1.1.x86_64`, left downloading — a phantom package on a no-preload
  run (measured with PackageLines.feed). Every log on this machine
  preloads, so the real no-preload text is unverified. Note for the
  user: with the parallel preload, a package goes queued -> downloaded
  with no downloading state, so now reads 0 through the whole download.
  State 2026-10-23: (c) built to ONEUP-0239 §4.3.1 (Reviewed at
  ca886f7): package_views.GROUP puts downloaded in "to go";
  parsers.PackageLines ends a Retrieving: fetch at the next package's
  Retrieving: line, the first action line or finish, and feed returns a
  list; proc._filter_lines marks finish's rows. Still open: (d), waiting
  on ONEUP-0329, and the filed phantom "Retrieving: x.rpm [done]"
  package.
  User decisions 2026-10-26: (d) the run seeds its list from a root
  dry run of its own transaction, and PKG gains a trailing `change`
  field (the fifth marker-contract exception), so a removal and a new
  package read correctly during the run. Accepted as it is: during
  zypper's parallel preload "now" reads 0 for the whole download.
  2026-10-26 review-contract on docs/reference/marker-protocol.md (the
  fifth exception, 9664a4f): converged in two loops (loop-log rows 9-10;
  725a60a, 0882b1b). Fixed: PKG's bracket now
  edition[|bytes[|from|repo[|change]]]; queued carries the first seven
  fields; a PKG line with no change keeps the package's change; What
  checks this floors CHECK_UNKNOWN, not SERVICES, and exempts no marker.
  Left for the user: tests/run-tests.sh's LAYOUT comment still says the
  heading's bracket does not show `downloading`'s bytes alone (now
  stale); packages.py and run.py comments keep the old bracket.
  State 2026-10-26: (d) built and pushed (9664a4f, 1e4848e). After the
  refresh the run asks rootops' new plan-dry-run (`zypper --xmlout
  --no-refresh … --dry-run`), read by steps._dry_run_listing, and seeds
  PKG queued from it with a trailing `change`; on any failure it falls
  back to list-updates, lines as before. Marker reference gated
  (review-contract rows 9-10, converged). The exit-103 scenario's mock had
  matched list-updates as the transaction, so its 103 never reached the
  commit; fixed in the same commit. Owed by hand: a run on a packaged
  install whose header starts at the dry run's count (needs a v2 RPM with
  plan-dry-run). Still open: the phantom "Retrieving: x.rpm [done]"
  package.
  State 2026-10-26: the phantom package fixed (bb5d6e7).
  parsers.PackageLines drops a Retrieving: name's trailing `.rpm`, as
  Preloading:'s already does, and a line naming the package being
  fetched adds no row; tests/parsers-test.py carries the mock's two
  lines, red before the fix. Still unmeasured: whether real zypper
  prints that line without the parallel preload; the fix holds either
  way. Still owed by hand: one run on a packaged install whose header
  starts at the dry run's count.
  Owed run done 2026-11-01 on a packaged install in the VM: the check
  said 881, the run's list opened at 881 from plan-dry-run, and the
  download read "867 of 867 · 1.0 GiB of 1.0 GiB" with no overshoot.
  **Layman:** The window showed 642, then 927, then 931 updates, '1.8 GiB of 1.7 GiB', and '0 done · 927 now' after everything had downloaded.
  Kind: fix.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0336] **The Flatpak step does not say which pass it is on, or whether it is downloading or installing.**
  steps.run_flatpak runs `flatpak update --user` then the system pass
  as root; nothing tells the window which, or the phase.
  User decision 2026-10-23: open the frozen marker contract for this (a
  third exception, marker-protocol.md §5.1). Flatpak prints one
  'Updating n/m…' line per ref whose percentage covers download and
  deploy together, so the window shows the pass (your apps / system apps
  / cleanup) and its count, never a download/install split. Measured on
  the 2026-10-23_074231 log: 12 user refs, then 20 system refs.
  2026-10-23 review-contract on ONEUP-0239's amendment (rows 7-8,
  capped, Status Reviewed): §4.1.4 now reads counts in the user and
  system passes only (flatpak 1.18.4 carries 'Uninstalling %d/%d…'), and
  INV-19's mock prints Uninstalling 1/1… and expects no counted unused
  marker. Measured: both routes split a carriage return as a line end;
  flatpak under LC_ALL=C still prints the UTF-8 ellipsis. Ready to
  build.
  Shipped 2026-10-23 on v2, built to ONEUP-0239 §4.1.4 (Reviewed at
  ca886f7). The engine sends PROGRESS|flatpak|n|m|user/system and
  0|0|unused (steps._flatpak_pass, parsers.flatpak_count; proc.run,
  privilege.sudo/root/_service_root gain on_line); the window words each
  pass (run._flatpak_part, run._phase_announcement). v2 only: main's 1.4
  engine and window are frozen, and this is not a 1.4.x bug fix.
  **Layman:** Flatpak updates run twice (your apps, then system apps) but the window only says 'Updating Flatpak apps'.
  Kind: ux.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0337] **The sudo route has no way in when a half-finished Qt update breaks the password popup.**
  ksshaskpass failed: Qt_6.11.2_PRIVATE_API missing, after rpm stopped
  half-way through the Qt 6.12 stack. The polkit agent is Qt too.
  Needs a decision: a terminal fallback message, or another route.
  User decision 2026-10-23: terminal fallback — when the popup cannot
  start, say so and give the exact command to finish the update in a
  terminal. No pkexec route.
  Shipped 2026-10-23 on v2: when sudo's validate fails,
  privilege._askpass_cannot_start asks whether the password box is
  missing or ldd reports a library 'not found'; if so the engine sends
  HINT askpass-unavailable (or -leap) with the terminal command from
  steps.finish_in_terminal, and the window shows it with Copy command. A
  cancel keeps 'Authentication failed or cancelled'. Sudo route only;
  the service route's polkit agent is not covered. main's Bash engine
  has the same gap, not ported.
  User decision 2026-10-23: port to main's Bash engine for the owed
  1.4.x.
  Ported to main 2026-10-23 (8edb4cf), owed in the next 1.4.x. Main's
  hint reads "To finish the update, open a terminal and run: <command>"
  so main's _extract_command offers Copy command.
  **Layman:** After a half-finished update, the password popup could not start, so OneUp could not finish the job.
  Kind: fix.
  Source: real-update-test-2026-10-23.

- ✅ [ONEUP-0338] **Review findings outside ONEUP-0330's change, filed from its contract gate.**
  testing.md §5 item 2 says "A failed step is recorded, emits a
  @@HINT@@ the window words in plain English". False for three paths:
  run_cache's "clean failed" exit, both of run_orphans' fail exits, and
  steps._failure when no pattern matches (hint stays empty, the step
  still fails). Decide which side is right: narrow the rule to "where
  the engine can name the cause", or add the hints. The What-checks-this
  §5 row presents the whole item as guarded by tests/run-tests.sh.
  From the ONEUP-0054 half of the same gate: §4.1 ("the differential
  harness asserts it (§4.5)", about exit codes) and §6's failure-mode
  table still lean on the harness ONEUP-0072 deleted at 156c8cc, so
  nothing may now pin the engine's exit codes. INV-2's base wording
  "emits a plain-English hint" predates ONEUP-0072's codes; testing.md
  §5 item 2 says the window words the hint.
  Built 2026-11-01. Decided: add the hints, so testing.md §5 item 2
  stays true as written with no gate. Seven step paths plus _failure's
  no-pattern case; none when SYS_PARTIAL spoke. Engine suite red 615/7,
  green 622/0. ONEUP-0054 §4.1's harness line corrected; §6's table and
  INV-2's wording not touched.
  **Layman:** A review of the half-finished-update rule found older sentences in the testing rules that no longer match the code.
  Kind: doc-fix.
  Source: review-contract-2026-10-23.

- ✅ [ONEUP-0339] **OneUp has no list of the changes that count as breaking, which the global standards expect.**
  align-report (2026-10-23) flags no docs/standards/versioning-overrides.md.
  OneUp's version policy lives in docs/standards/workflow.md §5, which
  names no breaking surfaces; its What-checks-this table says a breaking
  change called a patch is caught by a person or not at all. The user
  chose (2026-10-23) to add the short file: name the breaking surfaces
  (the marker contract, the step keys, the four state files, the six
  version sites, the service's D-Bus interface) and point workflow.md §5
  at it. A new standard goes through review-contract --genre standard.
  2026-10-26: review-contract --genre standard ran on
  docs/standards/versioning-overrides.md: three loops, two cold
  lanes each, capped at a standard's cap (calm by substance).
  6 findings verified and fixed, 4 dismissed. Status is Reviewed.
  Log: docs/reviews/versioning-overrides-loop-log.md. Commits
  90fe647, 68448cd, a2fe97b, ac9c5c1. Open for the user: whether
  any edit to the download guard's text forces a MAJOR release.
  2026-10-26, the user settled the open questions. (1) A
  download-guard text edit is a setting reset, not MAJOR; it is MINOR,
  and the release must warn (CHANGELOG summary now, in-app later).
  (2) The five extra surfaces the lanes noticed stay off the list.
  (3) MAJOR is kept for a large planned release such as 2.0: a break
  either keeps the old form working or waits for the next MAJOR. §2 now
  says both; the gate is re-armed.
  2026-10-26: review-contract gate on 70f2f62 ran three loops
  (loop-log rows 4-6, capped; Status stays Reviewed). The guard bullet
  now defines the guard's text as the engine's --emit-guard output and
  says how to compare it across releases (e6664db, 3da20ec, 48ad212).
  Open for the user: whether a guard edit shipped under the v1 freeze
  stays 1.4.x, since the bullet sets MINOR.
  2026-10-26, later: all six review lanes read "a guard edit is
  MINOR" as departing from versioning.md §2's ladder. The user chose the
  normal ladder instead: a guard edit adds no level of its own, so a
  guard-only release is a PATCH (a 1.4.x under the v1 freeze, as 1.4.3
  was). The CHANGELOG warning stays. This replaces ruling (1)'s MINOR.
  2026-11-01: nothing left owed. docs/standards/versioning-overrides.md
  exists at Status Reviewed, workflow.md §5 points at it, CLAUDE.md §3
  lists it, and the user's rulings are in it (d7ffa37).
  **Layman:** Write down, in one short file, which changes would break things for users and so need a major version number.
  Kind: doc.
  Source: user-decision-2026-10-23.

- ✅ [ONEUP-0341] **A stop during the auto-skip retry download reports 'packages updated'.**
  From PR #1 (ea62a72). main: update_system.sh ended the step ok after
  a stop in the --auto-skip-repos retry. v2's engine already guards it
  (steps.py, after the retry). Owes a 1.4.x.
  State 2026-10-29: on main locally (0682409), not pushed, suites not
  run. v2 already fixed. PR #1 to be closed once main is pushed.
  Shipped 2026-10-30 on main (0682409), pushed; v2 already had it. Owes
  a 1.4.x. PR #1 closed unmerged, its commits re-landed on main.
  **Layman:** Pressing Stop during a retried download could still claim the system was updated.
  Kind: review-fix.
  Source: pr-1-cloud-review-2026-10-27.

- ✅ [ONEUP-0342] **A failed leftover-package query reports 'nothing to remove'.**
  From PR #1 (eb36b14). main: update_system.sh ignored the exit status
  of zypper packages --unneeded. v2's engine already checks it
  (steps.py orphans). Owes a 1.4.x.
  State 2026-10-29: on main locally (7c728c8), not pushed, suites not
  run. v2 already fixed.
  Shipped 2026-10-30 on main (7c728c8), pushed; v2 already had it. Owes
  a 1.4.x.
  **Layman:** If OneUp could not list leftover packages, it said there were none.
  Kind: review-fix.
  Source: pr-1-cloud-review-2026-10-27.

- ✅ [ONEUP-0343] **A multi-byte character split across two reads shows as replacement characters.**
  From PR #1 (febd859, 7d99185). Each output stream now uses an
  incremental UTF-8 decoder and one shared line splitter. main:
  updater.py; v2: oneup/gui run.py and tray.py still decode per chunk.
  Owes a 1.4.x.
  State 2026-10-29: main 25612b1 + b025175; v2 7f7d55f. Neither pushed;
  window suite and red run not done (machine at load 26).
  Shipped 2026-10-30: main 25612b1 + b025175, v2 7f7d55f, both pushed.
  Owes a 1.4.x.
  **Layman:** Dashes and accented letters in OneUp's messages could show up garbled.
  Kind: review-fix.
  Source: pr-1-cloud-review-2026-10-27.

- ✅ [ONEUP-0344] **Any QProcess error is handled as a failed start, which can kill a running engine.**
  From PR #1 (21b3994). on_error deleted the QProcess for ReadError,
  Timedout and Crashed too; deleting a running QProcess kills the
  engine (security.md §6.3). main: updater.py; v2: run.py on_error.
  Owes a 1.4.x.
  State 2026-10-29: main 8220dd9; v2 7f7d55f. Not pushed; suites not
  run.
  Shipped 2026-10-30: main 8220dd9, v2 7f7d55f, both pushed. Owes a
  1.4.x.
  **Layman:** A minor read error could make OneUp abandon an update that was still running.
  Kind: review-fix.
  Source: pr-1-cloud-review-2026-10-27.

- ✅ [ONEUP-0345] **A run or check of only some steps resets the tray to 'up to date'.**
  From PR #1 (86433e4). The tray now changes only when system,
  flatpak and firmware were all covered. main: updater.py; v2:
  run.py. Owes a 1.4.x.
  State 2026-10-29: main 0c225dc; v2 7f7d55f. Not pushed; suites not
  run.
  Shipped 2026-10-30: main 0c225dc, v2 7f7d55f, both pushed. Owes a
  1.4.x.
  **Layman:** Updating only some things could make the tray icon say everything was up to date.
  Kind: review-fix.
  Source: pr-1-cloud-review-2026-10-27.

- ✅ [ONEUP-0346] **Following an earlier run's log can parse a half-written marker.**
  From PR #1 (8b53db7). While the run is alive, a poll reads only up
  to the last newline. main: updater.py _poll_attached_run; v2:
  window.py. Owes a 1.4.x.
  State 2026-10-29: main f31f2fd; v2 7f7d55f. Not pushed; suites not
  run.
  Shipped 2026-10-30: main f31f2fd, v2 7f7d55f, both pushed. Owes a
  1.4.x.
  **Layman:** Reopening OneUp during a running update could misread its progress.
  Kind: review-fix.
  Source: pr-1-cloud-review-2026-10-27.

- ✅ [ONEUP-0347] **Weighing the package cache stats every file twice on the GUI thread.**
  From PR #1 (9b767ab). cache_bytes walks with os.scandir: measured
  25.9 ms to 9.1 ms on 4,800 files. main: updater.py; v2:
  diagnostics.py. Owes a 1.4.x.
  State 2026-10-29: main a7cc911; v2 7f7d55f. Not pushed; suites not
  run.
  Shipped 2026-10-30: main a7cc911, v2 7f7d55f, both pushed. Owes a
  1.4.x.
  **Layman:** The download-size check every few seconds did twice the disk work it needed.
  Kind: perf.
  Source: pr-1-cloud-review-2026-10-27.

- ✅ [ONEUP-0348] **The recovery-host test prints 'HTTP 000000' when the host is unreachable.**
  From PR #1 (9ffd174). tests/run-tests.sh T-1 only; reaches main by
  the user's grant of 2026-10-29 (workflow.md §1.2). No 1.4.x owed.
  State 2026-10-29: main d34b430; grant and CHANGELOG lines in main
  28eacd8 (workflow.md §1.2, twelfth exception). Not pushed.
  Shipped 2026-10-30: main d34b430 and 28eacd8, pushed. No 1.4.x owed.
  **Layman:** A test's failure message showed a doubled error code.
  Kind: fix.
  Source: pr-1-cloud-review-2026-10-27.

- ✅ [ONEUP-0349] **main's window suite hangs when this machine's passwordless rule reads off.**
  Measured 2026-10-29: main's local-CI hung in tests/gui-smoke.py
  for 53 minutes at 0% CPU. A faulthandler trace put it in
  focus_rect_requests, nested _on_auth_status_finished →
  _stand_down_autoupdate → QMessageBox.information.

  Cause: the coupling block's windows (d) to (g) restore the real
  _stand_down_autoupdate and fake an enabled weekly timer. Each also
  starts the REAL startup probe (_query_auth_status). Here main's
  engine answers @@AUTH@@|off (sudo -n zypper fails), and the answer
  arrives after the block restores the real message box. A test that
  depends on the machine — testing.md §2.

  Fix on main (user grant, 2026-10-29, workflow.md §1.2): stub the
  startup probe around those constructions, as v2's suite already
  does. v2's _patch/_unpatch_all scoping already prevents this; no
  v2 change.
  State 2026-10-29 (session end): nothing on main changed yet.
  Owed, in order:
  1. workflow.md §1.2 on main: the thirteenth exception (grant
     2026-10-29, ONEUP-0349's test fix only), modelled on the twelfth.
  2. tests/gui-smoke.py on main: before "(d) revoking passwordless",
     save updater.Updater._query_auth_status and set it to a no-op;
     restore it just before "(h) ONEUP-0178" ((h) needs the real one).
  3. Red: the unfixed suite under the faulthandler helper hangs in
     focus_rect_requests (seen twice). Green: it finishes, 0 failed.
  4. main ./local-CI.sh green, then push main.
  Shipped 2026-10-30: main 7d55b7c, pushed. The hang did NOT reproduce
  on 2026-10-30 at load 4: the unfixed suite passed, also with gc off
  and with the probe delayed 8 to 20 s by a PATH shim. Measured instead:
  a wrapper logging the real QMessageBox.information saw 4 calls from
  _stand_down_autoupdate on every unfixed run, landing in show_about's
  modal loop, whose dismiss timer closes them; 0 after the fix. Why the
  answers landed in focus_rect_requests on 2026-10-29 is unmeasured;
  load is the suspect. No suite check asserts this, so a regression
  shows only as a possible hang.
  **Layman:** On main, the window tests froze on a message box nobody could click, because one test listened to this computer's real passwordless setting.
  Kind: test.
  Source: local-ci-hang-2026-10-29.

- ✅ [ONEUP-0350] **Spotlight's footer cuts "Last run" short while space sits empty beside it.**
  Seen 2026-10-30 in offscreen renders at Spotlight's minimum size, in the
  standard and high-contrast sheets, on v2 and on the commit before ONEUP-0322:
  the footer's last_run reads "Last ru…" or "Last r…" for "Last run: never",
  with empty space between it and Show technical log. Rows shows it whole.
  Cause not looked into; the footer's stretch is the first place to read.
  No check catches it: INV-2 lets an elided label pass when its tooltip holds
  the text.
  2026-10-30 built. Cause measured offscreen: on one line the buttons,
  the hidden Roll back's kept slot (137 px) and the action slot left
  last_run 48 px at Normal; the empty space was Roll back's slot.
  Spotlight's footer now has two lines: last_run and rollback_btn, then
  the log buttons and the action slot (LayoutHost.footer). Longest line
  a run leaves, in px given/needed: Normal 628/348, Large 668/411,
  Larger 724/506. Spotlight's minimum height at Normal went from 720 to
  758. Test in tests/gui-smoke.py, red at all three text sizes before
  the fix. Spec ONEUP-0239 §4.3 Spotlight item 5 amended. Waits on the
  by-eye VM check.
  Passed by eye 2026-11-01 in the VM. Kept, as decided: the sketch has
  the last-run line on Stop's row; its own row costs 38 px of minimum
  height at Normal. The user can ask to change it; crop at
  /mnt/Games/oneup-vmtest/crops/0350-spotlight-footer.png.
  **Layman:** In the Spotlight layout the last-run line can read "Last r…" even though there is room for all of it.
  Kind: fix.
  Source: ONEUP-0322-build-2026-10-30.
  Lanes: gui.

- ✅ [ONEUP-0351] **Rows and Rail cut the real last-run line short at their smallest window size.**
  Measured offscreen 2026-10-30, window at its minimum, the longest line a run
  leaves ("Last run: 15 Sept 2026, 19:00 · 45 days ago — errors · ⚠ overdue"),
  px given/needed. Rows: Normal 191/348, Large 253/411, Larger 342/506.
  Rail: Normal 319/348, Large 398/411, Larger 513/506 (fits). The hidden Roll
  back's kept slot (137 px) sits beside it, as it did in Spotlight (ONEUP-0350).
  The tooltip holds the whole line. Not fixed with 0350: a second footer line
  makes Rows' minimum height, already the tallest, taller.
  Decided by the user 2026-11-15: outcome first. Shipped 2026-11-15
  (a785d2b). At Rows' Large and Larger sizes the word "overdue" is still
  cut after the ⚠ sign; the sign and amber colour carry it.
  **Layman:** In the Rows and Rail layouts, at the smallest window size, the last-run line can stop before saying how the run ended.
  Kind: fix.
  Source: ONEUP-0350-build-2026-10-30.
  Lanes: gui.

- ✅ [ONEUP-0352] **Buttons do not grow with Text size: Stop, Settings, About, the tabs and the log buttons stay small.**
  Seen 2026-10-30 in the VM at Larger (look/midnight-big-rows-3run.png in
  /mnt/Games/oneup-vmtest): Stop, Settings, About, the tabs and Show technical log
  keep Normal's size. Cause read in oneup/gui/theme.py: #GhostBtn, #StopBtn, #LinkBtn
  and #RestartBtn set no font-size, so they keep the desktop's; only #RunBtn has one.
  Built 2026-10-30: `font-size: $fs_list` on the `*` rule at the top of _QSS (fs_list
  is 1.0 x base x scale, so Normal does not change), which also reaches dialogs. Test:
  tests/gui-smoke.py, in ONEUP-0323's block, "ONEUP-0352 every button's text grows";
  red first (every button 9.0 pt at all three sizes), green 1099/0 after. Waits on the
  by-eye VM check: Larger's window widths and header buttons have not been looked at.
  Passed by eye 2026-11-01 in the VM at Larger, on a 1080p screen. On a
  1280x960 screen the Rows and Spotlight minimums at Larger exceed the
  screen and the window squashes; recorded on ONEUP-0357.
  **Layman:** Choosing a larger text size enlarges the labels but not the words on most buttons.
  Kind: accessibility.
  Source: ONEUP-0239-vm-check-2026-10-30.
  Lanes: gui.

- ✅ [ONEUP-0353] **English users read "24 update(s)" where the sketches say "24 updates".**
  Seen 2026-10-30 in the VM: Rail's heading, the status line and the tray wording.
  Cause: oneup/gui/i18n.py's _Counted strings go through self.tr(..., n), and no
  English catalogue exists, so the source text shows. wording-and-translation.md §6.3
  calls "(s)" the English fallback. Planned fix: in i18n.counted, replace "(s)" with
  "" when n is 1 and "s" otherwise; a translation holds no "(s)", so it is untouched.
  The tests/gui-smoke.py lines pinning "update(s)" and "package(s)" change with it,
  and §6.3's sentence. Engine terminal text and the @@CHECK@@ field are not touched.
  Built 2026-11-01 on v2: i18n.counted replaces "(s)". Red 1088/17,
  green 1105/0 in tests/gui-smoke.py. Left on main, whose strings are
  separate f-strings: this item measures against the 2.0 sketches.
  Engine terminal text and @@CHECK@@ unchanged.
  **Layman:** The window writes counts as "24 update(s)" and "3 package(s)" instead of proper English.
  Kind: ux.
  Source: ONEUP-0239-vm-check-2026-10-30.
  Lanes: gui.

- ✅ [ONEUP-0354] **At Larger, Rail cuts off "downloading" on a card and the counts sentence ("3 done · 1 now · …").**
  Seen 2026-11-01 in the VM at Rail's minimum size on a 1080p screen. Cause of the word: card_rects sizes the state slot with horizontalAdvance, a rounded width, and elidedText measures unrounded. Cause of the counts: the summary line's kept size-link slot leaves its third of the line too narrow.
  Passed by eye 2026-11-01 in the VM at Larger on 1080p: "downloading"
  whole. Tests red, then green. The summary and counts both keep room
  for three-figure totals; only "some sizes not known" may elide.
  **Layman:** At the largest text size the Rail layout cuts off a word on the downloading card and the done/now/to go counts.
  Kind: ux.
  Source: ONEUP-0239-vm-check-2026-11-01.
  Lanes: gui.

- ✅ [ONEUP-0355] **Show technical log sits flush at the right as in the sketches, and Spotlight's headline is as large as the sketch's.**
  Judged 2026-11-01 from ONEUP-0313's list, my call as the sketches are the target (ONEUP-0306). The hidden Open log file slot moves to the toggle's leading side in Rows and Rail. Spotlight's headline measured less than half the sketch's width at the same window width, so it takes fs_percent's size.
  Passed by eye 2026-11-01 in the VM at Larger. Spotlight's minimum
  height there went from 904 to 925 px.
  **Layman:** Two small differences from the approved pictures: a button sits slightly off the edge, and Spotlight's main line is too small.
  Kind: ux.
  Source: ONEUP-0239-vm-check-2026-11-01.
  Lanes: gui.

- ✅ [ONEUP-0356] **Spotlight's list cut sizes on a real run: "196.7 K…".**
  Seen 2026-11-01 in the VM, real run, Normal: every three-digit KiB size in Up next. Not reproduced offscreen on this host, with Fusion and Noto Sans 10, nor by fed markers in the VM. The slot is set by view.fontMetrics() while the text is drawn in the item's own font, so the two can differ; that is the suspected cause, not measured.
  Passed 2026-11-01 on a real run in the VM: "196.7 KiB" whole, now
  drawn with no eliding. The view-font guess was wrong: the first fix
  did not cure it, and a measurement in the VM showed view and item
  fonts equal and a slot of 66 px for 56 px of text. Why the style still
  elided there is not known. A wide size may overhang the column by a
  pixel or two.
  **Layman:** In the Spotlight layout some package sizes are cut short during a real update.
  Kind: ux.
  Source: ONEUP-0239-vm-check-2026-11-01.
  Lanes: gui.

- ✅ [ONEUP-0357] **The "has details" mark reads as a stray letter: "7zip i", "Mesa i".**
  Seen 2026-11-01 in the VM on a real run. U+2139 in Noto Sans looks like a plain i, on every package once details arrive. The sketches have no mark; ONEUP-0297 chose U+2139 (user, 2026-10-17). Crop: /mnt/Games/oneup-vmtest/cmp/i.png.
  2026-11-01, user: draw a small circled i, as the app draws its other symbols. This replaces the U+2139 choice of ONEUP-0297.
  Built 2026-11-01: symbols.info draws a circled i, and the three
  package delegates draw it after the name, keeping its room first so a
  long name elides and keeps the mark. A tooltip drops the character;
  the screen reader's words are unchanged. gui-smoke red 1111/15 on the
  old code, green 1126/0. Offscreen renders of all three layouts, old
  and new: /mnt/Games/oneup-vmtest/cmp/0357/. Not yet seen in the VM.
  2026-11-01: seen in the VM on Rows and Rail, Normal and Larger: reads
  as a circled i.
  **Layman:** The small mark saying a package has more details looks like a stray letter i after its name.
  Kind: ux.
  Source: ONEUP-0239-vm-check-2026-11-01.
  Lanes: gui.

- ✅ [ONEUP-0358] **At Larger on a screen under about 1000 px tall, Rows and Spotlight squash below their minimum.**
  Seen 2026-11-01 in the VM at 1280x960, Larger: Rows' minimum is 974 and Spotlight's 904, the desktop offers about 886. The table showed no rows and Spotlight's figures were clipped. At 1080p both fit. ONEUP-0239 §4.2 promises no window too small for its layout at its text size; it says nothing of a screen too small for the window.
  Decided 2026-11-01: fix. Measured wider than the headline: offscreen
  minimum heights at Normal are Rows 828, Rail 748, Spotlight 773, so a
  1366x768 laptop squashes every layout at every text size. Built:
  placement.ScreenFit holds the whole window and scrolls it only where
  the screen cannot show it; the content keeps its full size and Tab
  scrolls to what it reaches. With room, minimums are unchanged at all
  three text sizes and no pixel changes (old and new compared in two
  themes at Normal and Larger, /mnt/Games/oneup-vmtest/cmp/0358/). Red
  on the old code: at a fake 600 px screen the window stays 828. Spec
  ONEUP-0239 §4.2 item 6. Stays in progress for a look on a real short
  screen in the VM, whose title bar the code estimates until it can read
  it.
  2026-11-01, VM at its real 1280x800 screen: all three layouts scroll
  and nothing is squeezed. Found there: Wayland's available size counts
  the panel (800 reported, about 726 given), which brought a small
  sideways bar in Rail. A resizeEvent fix came too late on the VM, so it
  was dropped; screen_room now allows four text lines for title bar and
  panel when the frame is unknown. That last change is NOT yet seen in
  the VM: flip after one look at Rail at Normal shows no sideways bar.
  Captures: /mnt/Games/oneup-vmtest/cmp/0358-vm/.
  2026-11-04, VM at 1280x800, Rail at Normal with settings cleared: no
  sideways bar (hbar hidden, maximum 0). Window 809x726 against a
  minimum of 809x732; the vertical bar scrolls the 22 px the panel
  takes. Capture and probe output: /mnt/Games/oneup-vmtest/cmp/0358-vm2/.
  **Layman:** With the largest text on a small screen, the window cannot fit and parts of it get squeezed.
  Kind: ux.
  Source: ONEUP-0239-vm-check-2026-11-01.
  Lanes: gui.

- ✅ [ONEUP-0359] **Merge main's 1.4.11 into v2, with the Python half of any fix it lacks.**
  Tried 2026-11-01 and aborted cleanly: `git merge --no-commit main` brings 25 commits and conflicts in CHANGELOG.md, docs/standards/testing.md, ui-and-accessibility.md, tests/gui-smoke.py, update_system.sh and updater.py; tests/run-tests.sh auto-merges with about 200 new lines. Those scenarios may fail against v2's Python engine where a fix (ONEUP-0341 to 0347 and others) has only its main half: fix v2's half then. Keep v2's shim in updater.py, and set oneup/__init__.py APP_VERSION by hand. Until it lands, the user's app-menu OneUp still labels itself 1.4.10.
  2026-11-01: merged. v2 already held every 1.4.11 fix in its Python
  halves, so no engine or window code changed. Kept main's new scenarios
  for ONEUP-0341 and 0342 and the T-1 fix (ONEUP-0348); dropped main's
  duplicates of scenarios v2 already words its own way (0288, 0330-0332,
  0337) and of the window checks; ported ONEUP-0349's guard to
  auth._query_auth_status. run-tests 629/0, gui-smoke 1108/0, docs-check
  32817/0. While the merge sat in the checkout, conflict marks in
  updater.py stopped the user's app-menu OneUp launching for about two
  minutes.
  **Layman:** Bring the fixes just released in 1.4.11 across to the 2.0 code.
  Kind: chore.
  Source: release-1.4.11-2026-11-01.
  Lanes: engine, gui.

- ✅ [ONEUP-0360] **From an SSH login with no desktop, the engine cannot ask for the password, so the run always fails.**
  Measured 2026-11-01 in the VM, RPM from v2 at 932ad3d, 50-livecd moved out, `ssh -tt`, `python3 -m oneup.engine --steps=cache`, no DISPLAY or WAYLAND_DISPLAY: the auto route falls back as spec ONEUP-0249 §4.7 says, printing "system service could not be reached" (untrue here: polkit answered `challenge`), then `sudo -A` starts ksshaskpass, Qt cannot load a platform plugin, and the run ends "Authentication failed or cancelled". main's `sudo_init` in update_system.sh has the same `sudo -A`; not run on main.
  Decided by the user 2026-11-01: ask for the password in the terminal when there is no desktop. The desktop keeps its box.
  Plan, unbuilt: where neither display variable is set and /dev/tty opens, validate with `sudo -p <label> -v`, without -A. Check first: oneup/engine/proc.py starts some children with start_new_session, and sudo keys its cached credential to the terminal (the keep-alive's docstring in privilege.py says a new group, never a new session), so later root calls may ask again. Amend docs/standards/security.md §3, which names `sudo -A` as the call that prompts; §3.4 binds development, not this. Reword the fallback line for `challenge`. Route by docs/standards/workflow.md §9: main first, then merge, then v2's oneup/engine/privilege.py. Test first in tests/run-tests.sh; `script` gives a terminal. Then a real run over SSH in the VM, which also settles ONEUP-0249's last owed check.
  2026-11-03: built. main ded6c6c, 9202229; v2 4a4cf57 on wt-v2-0360
  (two merges of main). With no DISPLAY or WAYLAND_DISPLAY and an
  openable /dev/tty, both engines drop -A and keep -p, so sudo asks in
  the terminal. The "box could not start" hint fires only when the box
  was used. Checked first: no root command starts in a new session
  (proc.py's start_new_session is for unprivileged bounded children
  only), so the terminal credential holds for the run. v2: polkit's
  `challenge` now says the service "cannot ask for the password here",
  not "could not be reached". security.md §3.1 names the exception.
  Tests: tests/run-tests.sh scenario (red on both engines, four checks,
  each condition killed by a mutant) and a py_case for the wording.
  run_engine now sets a placeholder DISPLAY when the machine has none:
  run over SSH with no desktop, four existing scenarios failed (measured
  on main). Left: the real SSH run in the VM, then flip this and
  ONEUP-0249.
  2026-11-03, VM: RPM from v2 at 7f575e2, 50-livecd moved out, root
  password set, `ssh -tt`, no DISPLAY or WAYLAND_DISPLAY, `python3 -m
  oneup.engine --steps=cache` from /usr/share/oneup. Printed "OneUp's
  system service cannot ask for the password here — asking for the
  password directly instead.", then sudo asked in the terminal ("OneUp
  needs the password for root to install updates."); the password typed
  there; cache step OK, engine exit 0. No ksshaskpass started. Log:
  /mnt/Games/oneup-vmtest/ssh-0360.log.
  **Layman:** Starting an update over SSH fails because OneUp can only ask for the password in a window, and there is no screen to show one on.
  Kind: fix.
  Source: ONEUP-0249-vm-check-2026-11-01.
  Lanes: engine, security.

- ✅ [ONEUP-0361] **On Wayland a window restored from saved settings can stay narrower than its minimum.**
  Seen 2026-11-01 in the VM at 1280x800, Rail at Larger, with settings left by earlier windows: the window stayed 1002 wide with a minimum of 1079, cutting About, and ScreenFit showed a sideways scroll bar. With settings cleared it opened at 1079. A resize() after showing took effect, so the compositor's first size stands until the next one. Not checked on code before ONEUP-0358, and the cause is not measured.
  2026-11-04: new with ONEUP-0358; code from before it opened at its
  minimum. Cause: before the first show Qt passes a size change up one
  layout only, so Rail and Spotlight were built too narrow at every text
  size (Rail at Larger 1002, 1079 once shown). A restored window took
  that width, and KWin sometimes kept it. Fixed in _fit_minimum, which
  clears every cached size first (53124b9). Regression check in
  gui-smoke, red on the old code. VM, Rail at Larger restored from a
  900 px save: unfixed 2 of 5 narrow, fixed 0 of 5.
  Logs: /mnt/Games/oneup-vmtest/cmp/0358-vm2/.
  **Layman:** After switching layouts or text sizes, the reopened window can come up too narrow, so part of it needs scrolling sideways until it is resized.
  Kind: ux.
  Source: ONEUP-0249-vm-check-2026-11-01.
  Lanes: gui.

- ✅ [ONEUP-0362] **Mid-install, Rail's size strip turns mostly solid white, a fill its legend does not show.**
  Seen 2026-11-04 on the host, 767 updates, 249 installed. zypper installs
  in its own order, so done and to-go blocks alternate and §4.3.2's merge
  (neighbours of one group) barely helps: 345 blocks in a 664 px strip
  (offscreen, same mix). Each block is outlined in ink on both sides, so a
  1-2 px block is all outline and reads as solid white.
  Fix options, a spec change (ONEUP-0239 §4.3.2) either way:
  A. Outline only a block wide enough to show a fill (about 4 px or more),
     and draw one outline round the whole strip. Order and legend stay.
  B. Each pixel column shows its packages' majority group.
  C. Draw done, now and to go as three runs, like a progress bar. Simplest
     to read; drops engine order.
  Recommended: A, the smallest change that keeps every promise in §4.3.2.
  Decided by the user 2026-11-04: option A.
  2026-11-04: option A built. A block under four pixels has no outline;
  one outline runs round the strip. Overflowing blocks narrow alike, to
  half the strip, so the last package shows and the rest goes by size
  (the old strip ran 26 px past its end at 345 blocks). Spec ONEUP-0239
  §4.3.2 amended. gui-smoke red on the old code (662 of 662 pixels
  outline), green 1147/0. Not yet seen in a live run.
  **Layman:** During a big update the package bar fills with plain white stripes that match nothing in its key.
  Kind: ux.
  Source: user-report-2026-11-04-host-update.
  Lanes: gui.
  Evidence: /home/ants/Pictures/Screenshots/Screenshot_20261104_134537.png

- ✅ [ONEUP-0363] **After the last package installs, the window stays on "Installing 767 of 767" through zypper's post-transaction scripts.**
  Seen 2026-11-04 on the host, 767 system updates. zypper prints
  "Running post-transaction scripts" after the last "(767/767)" line,
  then each %posttrans and file trigger's output (java cacerts, systemd,
  sdbootutil). The engine emits no marker for that phase, so the status
  line and the row's badge hold the last install count. Log:
  ~/.local/state/oneup/logs/2026-11-04_134222.log.
  Shipped 2026-11-04. At zypper's "Running post-transaction scripts"
  line the system step sends PROGRESS|system|0|0|finish. The status and
  badge say "Finishing up", the bar stays where it is, and Stop stays
  greyed. Sixth marker exception, approved by the user 2026-11-04.
  **Layman:** When the updates are in but the system is still finishing off, OneUp looks stuck instead of saying it is finishing.
  Kind: ux.
  Source: user-report-2026-11-04-host-update.
  Lanes: engine, gui.

- ✅ [ONEUP-0364] **During the Flatpak step every app's card stays "waiting", and the status counts flatpak's refs per pass, not the listed apps.**
  Seen 2026-11-04 on the host: 9 apps listed by the check. The run made
  two passes, user (8 refs) and system (5 refs); the refs include
  runtimes and .Locale extensions. Status said "Updating your apps: 8 of
  8", then "Updating system apps: 5 of 5". No @@PKG@@ flatpak state came
  between queued and installed, so the cards and strip sat at 0 done
  until the step ended. flatpak prints a numbered table of refs before
  updating and "Updating N/M" per ref, so a ref can be named as it
  starts. Log: ~/.local/state/oneup/logs/2026-11-04_134222.log.
  Shipped 2026-11-04. The engine reads Flatpak's numbered table, so each
  listed app is PKG downloading ("now") as Flatpak starts it, and
  downloaded once the next ref starts. It reads installed after each
  pass that leaves every scope listing it succeeded (INV-12 unchanged),
  not only at step end. The status counts listed apps that have started
  ("2 of 9"), not Flatpak's refs. Sixth marker exception, approved by
  the user 2026-11-04.
  **Layman:** While Flatpaks update, the list never shows which app is updating or done, and the counter says 8 of 8 when 9 apps are listed.
  Kind: ux.
  Source: user-report-2026-11-04-host-update.
  Lanes: engine, gui.

- ✅ [ONEUP-0365] **Flatpak apps have no details dialog; Flathub's app data has a summary and release notes to show.**
  Asked by the user 2026-11-04. ONEUP-0260 §5 left Flatpak out because
  zypper knows nothing of it, and passed the question to ONEUP-0241,
  which answered only sizes. Candidate sources, not yet tried here: the
  remote's AppStream data (summary, description, <releases>), and
  `flatpak remote-info` (commit subject, date). Needs a check of what a
  runtime or extension (org.kde.Platform) can show.
  Shipped 2026-11-05. Spec: docs/specs/ONEUP-0260-package-details.md §4.7,
  INV-9 and INV-10 (an amendment, no gate). The details come from the
  remote's AppStream catalogue on disk (no root, no network), parsed on a
  worker thread; What changed is the releases newer than the version
  `flatpak list` gave before the run. A runtime such as org.kde.Platform
  has a summary and no releases, so its dialog says so. Code:
  oneup/gui/flatpak_details.py, details_dialog.py. Tests: parsers-test.py,
  gui-smoke.py.
  **Layman:** Double-clicking a system package shows what changed; a Flatpak app shows nothing, though Flathub has that information.
  Kind: feature.
  Source: user-report-2026-11-04-host-update.
  Lanes: gui.

- ✅ [ONEUP-0366] **The leftover-packages step shows a moving bar, though zypper prints a count for each package it removes.**
  Seen 2026-11-04 on the host: zypper printed "( 1/48) Removing: …" for
  each of 48 packages, but the step's bar stayed busy. The system step
  already turns zypper's "(N/M)" lines into PROGRESS markers. Log:
  ~/.local/state/oneup/logs/2026-11-04_134222.log.
  Shipped 2026-11-04. The leftover step sends PROGRESS with a new
  `remove` phase: 0|0 before zypper prints, then each "( N/M)" counter.
  The step's bar fills by count, the badge says "Removing · 25%", the
  status "Removing 12 of 48 packages", and Stop is greyed, since rpm is
  mid-transaction. Sixth marker exception, approved by the user
  2026-11-04.
  **Layman:** Removing leftover packages shows a bar sliding back and forth instead of how far it has got.
  Kind: ux.
  Source: user-report-2026-11-04-host-update.
  Lanes: engine, gui.

- ✅ [ONEUP-0367] **The leftover step says "17 removed" when zypper removed 48 packages.**
  Seen 2026-11-04 on the host. The step listed 17 unneeded packages;
  zypper's removal took 31 more that depended on them (evince's plugin,
  libgjs0, libgtksourceview-4-0 and others), 176.1 MiB in all. The
  finished line and badge said 17. Whether the 31 should be named before
  the user agrees is a separate question for the confirmation step. Log:
  ~/.local/state/oneup/logs/2026-11-04_134222.log.
  Shipped 2026-11-04. The step now reports zypper's own total, read from
  the "( N/M)" counter of each removal line; the word beside it is
  ignored, because the removal runs in the user's language. Where zypper
  printed no counter, the listed count stands. Whether to name the extra
  packages before the user agrees stays open (the confirmation step).
  **Layman:** OneUp under-reports how many leftover packages it took off: it names 17, but their own dependencies brought the total to 48.
  Kind: ux.
  Source: user-report-2026-11-04-host-update.
  Lanes: engine, gui.

- ✅ [ONEUP-0368] **Every system package is reported "downloaded" twice, once by the download pass and again by the install pass's Retrieving line.**
  Seen 2026-11-04 on the host: 1520 "downloaded" markers for 760
  packages. Example libqaccessibilityclient-qt6-0: "Preloading … [already
  in cache]" gives downloaded; later "Retrieving: … (528/760)" gives
  downloading then downloaded; then "In cache …" at install. Open: does
  zypper fetch twice, or only print twice? Either way a card returns to
  "now" between passes. Log: ~/.local/state/oneup/logs/2026-11-04_134222.log.
  Answered 2026-11-04: zypper prints twice and fetches once, inferred
  from the log (zypper's own log is root-only). The download pass is one
  transaction. Its preloader printed "[done]" for 164 packages and
  "[already in cache]" for 597, and then its commit printed "Retrieving:
  … (N/760)" for all 760, including packages already on disk before the
  run began. That second line provides from the cache. The window never
  moved a card back: its model keeps the higher state (marker-protocol
  §4.12, ONEUP-0259 INV-9), and "now" needs the shown state to be
  downloading. A gui-smoke check now pins this exact case; with the
  guard removed it fails.
  **Layman:** During a big update, packages can flick back from downloaded to downloading for a moment.
  Kind: investigate.
  Source: user-report-2026-11-04-host-update.
  Lanes: engine.

- ✅ [ONEUP-0370] **The engine suite sleeps out a 2-second stop poll in every scenario that runs the system step.**
  Measured 2026-11-05 (load 3-7, nice 10): tests/run-tests.sh took 265 s of
  wall time for 33 s of CPU. A per-TEST timing put 55 scenarios at about
  2.2 s each. One traced run showed a 2.0 s gap between the dry run and the
  real upgrade: the download pass's stop wrapper polls every
  STOP_POLL_SECONDS (2) and sees a mock zypper end only at its next poll.
  The wrapper is the download guard's text, so the product is unchanged
  (engine-traps: editing it is a re-grant). Fix: run_engine in
  tests/mock-env.sh defaults ONEUP_STOP_POLL_SECONDS to 0.2, `:-` so a
  scenario's own value wins. After: 121 s, 124 s, 128 s on three
  consecutive runs, each 639/0.
  Shipped on v2 in 3114ef7.
  **Layman:** The engine tests spent half their time waiting for nothing; they now finish in about half the time.
  Kind: perf.
  Source: user-request-2026-11-05.
  Lanes: tests.

- ✅ [ONEUP-0371] **A theme change re-measures each window about 74 times; batch the style-change refits into one pass.**
  Measured 2026-11-05: cProfile of tests/gui-smoke.py (668 s wall, all
  CPU) put _fit_minimum at 434k calls. Its callers are the three refits
  the window's eventFilter scheduled with one QTimer per StyleChange or
  FontChange on each filtered button. One offscreen window, one
  apply_app_theme: 74 _fit_minimum calls at HEAD, 3 after batching them
  through _defer_refit, with the same minimum size (644x796). A slot asked
  for again moves to the end of the queue, so they run in the order of
  their last request, as before.
  Shipped on v2. After: both window suites, run side by side as local-CI
  runs them, took 361 s and 300 s (load 7.7 and 2.6), against 668 s and
  653 s for each pass alone before; 1162/0 and 1163/0 both times.
  **Layman:** Switching theme or text size made the window recalculate its layout dozens of times; it now does it three times.
  Kind: perf.
  Source: user-request-2026-11-05.
  Lanes: gui.

- ✅ [ONEUP-0372] **The window suite keeps every window it builds alive, so each theme change restyles all of them.**
  tests/gui-smoke.py's main() builds its windows (window.Updater()) as
  locals of one function and closes none. QApplication.setStyleSheet
  repolishes every live widget, so each of the suite's theme changes took
  about 4 s and the suite peaks near 1 GB per pass (cProfile and
  /usr/bin/time, 2026-11-05). Closing each window once its scenario ends
  would cut both, but the windows are referenced far from where they are
  built, so it needs a pass over the whole file. Measure before and after;
  one lever per change.
  Shipped 2026-11-06 on v2. The premise was half stale: ONEUP-0267's
  reaper already deleted finished windows, but kept every window main()
  named and every shown one, so 42-134 stayed alive. Two levers, measured
  one at a time on one forward pass at load 5-7:
  - a main() local no later line reads no longer counts as reachable
    (_last_use, by ast; a use lasts to the end of its statement and its
    outermost loop): 320 s -> 215 s, peak 929 MB -> 876 MB;
  - a shown window is reaped too: -> 139 s, 417 MB, 12-21 windows alive.
  Theme-apply time 242 s -> 86 s. The same 1162 checks pass, sorted "ok"
  lines identical, no new traceback or warning. ONEUP-0267's manual del
  block went, as the rule now covers it. local-CI 5m03s, was ~7.5 min.
  **Layman:** The window tests open well over a hundred windows and never close them, which makes later tests slower and uses about a gigabyte of memory.
  Kind: perf.
  Source: user-request-2026-11-05.
  Lanes: tests.

- ✅ [ONEUP-0373] **Release 2.0.0: walk the G1–G10 gate, merge v2 into main, tag, then the OBS leg.**
  Gate walk 2026-11-06 (docs/design/oneup-2.0.md §7):
  G1–G5 earned at ONEUP-0054's stages; G7 all ten §1 items shipped;
  G10 RTL pass and i18n-check in the suites. G6: a fresh real run on
  the user's machine before the tag (user's decision), with the host's
  test RPM reinstalled from 2484452 so it matches the checkout.
  G8: RPM launched in ONEUP-0287's VM re-test; AppImage build and
  launch still owed; OBS leg after the tag. G9: ten 2.0 documents
  flipped to Implemented; the user chose a full cold review of the
  2.0 documents (2026-11-06). ONEUP-0263 moves to 2.1, not a blocker.
  G9 reviews 2026-11-06: review-contract-set found 24 cross-document
  contradictions, review-readme 2 wrong README lines plus newcomer gaps
  (gaps → ONEUP-0374, 2.1). User: fix all 26 before the tag.
  Old OBS repo home:milnet (user 2026-11-06): it gets 2.0.0, then
  release.sh drops it from obs_projects after the 2.0.0 OBS step.
  Deleting the package on OBS waits for a separate user OK.
  G9 fixes closed 2026-11-06 (close-findings): all 26 findings and
  the five orchestrator notes fixed, none queued or dismissed.
  dc0ab66 the design and specs (superseded notes and pointers, an
  impl-0373 loop-log row on each amended spec); fc49a95 standards,
  ui-traps and CLAUDE.md; a442763 README. Finding 5's code was already
  right (i18n.counted). documentation.md §5 gains a review-only
  exception for an invariant no test can decide (finding 13).
  tests/docs-check.py Failed: 0.
  G9 debt sweep 2026-11-06 (v1.4.12...HEAD): fixed in 878b14d — nine
  bug-worded CHANGELOG Fixed headlines (0329-0337) that bump.py would have
  shipped as release notes, the metainfo's password sentence, the OBS
  README's AppImage-Python claim, and stale Bash-name comments in the
  engine and window. Filed ONEUP-0375. Open: CHANGELOG lacks entries for
  ONEUP-0363 and ONEUP-0366. docs-check Failed: 0.
  G6 met 2026-11-06: real run on the user's machine from the app menu,
  v2 at 878b14d with the host RPM reinstalled from 2484452 (code
  identical to the checkout). All five steps OK: 50 system packages,
  1 Flatpak, firmware and leftovers up to date, cache done. Log
  2026-11-06_124352.log: no errors beyond a mirror 404 retried and
  Flatpak's non-fatal warnings for a local test remote.
  Released 2026-11-06. v2.0.0 tag at 77f9266 (moved twice onto fixes,
  the user's rule: ONEUP-0378 release-workflow test, ONEUP-0379 OBS
  filelist). GitHub release workflow green; OneUp-x86_64.AppImage
  attached. OBS home:milnet:oneup and home:milnet: 2.0.0 succeeded on
  Tumbleweed x86_64, i586 and Leap 16.0. G8 OBS leg: the host added
  home:milnet:oneup and installed oneup-2.0.0-4.1 from it; its
  /usr/share/oneup/oneup matches the tag byte for byte, and it ran
  offscreen until killed. Then release.sh dropped home:milnet
  (2a1ab19). Website session told. main and v2 both at the release.
  **Layman:** The checklist and steps that turn the v2 branch into the released OneUp 2.0.0.
  Kind: release.
  Source: user-decision-2026-11-06.

- ✅ [ONEUP-0376] **The AppImage build hangs in appimagetool's own runtime download; fetch the runtime with curl and pass --runtime-file.**
  Seen twice on 2026-11-06 (local-CI --full, then a lone rerun):
  appimagetool continuous build 370 (built 2026-11-06) sat in a futex
  wait with its GitHub socket in CLOSE-WAIT for 10+ minutes at
  "Downloading runtime file", while curl fetched the same
  type2-runtime/continuous/runtime-x86_64 (944632 bytes) in 0.1 s.
  release.yml runs the same build script, so the 2.0.0 tag build is
  exposed. Fix: build-appimage.sh downloads the runtime with curl
  (timeout, retries) and passes appimagetool --runtime-file.
  Also seen: appimagetool now reports .DirIcon must be a PNG, not SVG,
  and says a future release will refuse to build — not fixed here.
  Shipped 2026-11-06. build-appimage.sh fetches the runtime with curl
  (connect 20 s, max 300 s, 3 retries) and passes --runtime-file; the
  appimagetool download gained the same bounds. Before: two builds hung
  10+ min at "Downloading runtime file". After: the build finished in
  about a minute, and the AppImage ran offscreen 25 s in a scratch HOME
  until killed (unpacked its engine, made its log folder).
  **Layman:** Building the AppImage could freeze forever while downloading one piece; the build now downloads that piece itself.
  Kind: fix.
  Source: local-ci-full-2026-11-06.

- ✅ [ONEUP-0378] **A forced service route with jeepney missing crashes sudo_init instead of falling back; it failed the v2.0.0 release build.**
  Release workflow run 42216587807 (tag v2.0.0) failed in the engine
  suite: "sudo_init falls back or ends the run when the service cannot
  be reached (ModuleNotFoundError: No module named 'jeepney')" — 561
  passed, 1 failed; no AppImage, no GitHub release. The ubuntu runner
  has no jeepney; the host does, so local-CI never saw it, and v2
  pushes never run release.yml. Cause: service_client._call imports
  jeepney outside its try, so a missing module escapes as ImportError
  where every other transport failure becomes Unreachable. Users on
  auto never reach it (route.engine_route takes sudo when jeepney does
  not import; the RPM requires python3-jeepney); ONEUP_BACKEND=service
  without jeepney does. Red reproduced on the host with
  sys.modules["jeepney"] = None. Ships as 2.0.1 (oneup-2.0.md §7 G8).
  Fixed in 8608158 (2026-11-06): service_client._call's jeepney import
  raises Unreachable; the scenario runs again with jeepney hidden. Red
  with the fix removed, green with it. Released as 2.0.1.
  Correction 2026-11-06: not released as 2.0.1. The user chose to move
  the v2.0.0 tag from e6f24a5 (OneUp 2.0.0, never published on GitHub:
  its release workflow failed) to the commit carrying this fix, so
  GitHub builds 2.0.0's AppImage; both OBS packages are then re-run
  from the moved tag so every 2.0.0 is the same source.
  **Layman:** One test failed on GitHub's build machine, so the 2.0.0 AppImage was not published; the fix ships as 2.0.1.
  Kind: fix.
  Source: release-workflow-v2.0.0-2026-11-06.

- ✅ [ONEUP-0379] **The 2.0.0 RPM fails every OBS build: it installs into /usr/share/dbus-1 folders no package owns.**
  OBS home:milnet:oneup, all three targets (Tumbleweed x86_64 and i586,
  Leap 16.0), 2026-11-06: "directories not owned by a package:
  /usr/share/dbus-1, …/system-services, …/system.d" from the
  50-check-filelist step. The system service (ONEUP-0249) added the
  D-Bus policy and activation files there. ONEUP-0287's VM test used a
  local rpmbuild, which does not run that check. Fix: %dir lines for
  the three folders in oneup.spec, as it already co-owns /usr/libexec.
  Per the user's rule (2026-11-06) the fix re-publishes 2.0.0: the tag
  moves again and both OBS packages rebuild.
  Fixed 2026-11-06: three %dir lines in oneup.spec. Red: all three
  OBS targets failed 50-check-filelist on the dbus-1 folders. Green:
  the fixed spec, uploaded to home:milnet:oneup before the tag moved,
  built on Tumbleweed x86_64 and i586 and on Leap 16.0. The v2.0.0 tag
  then moved onto this fix (user's rule: a failed release is fixed,
  not re-versioned).
  **Layman:** The openSUSE repositories could not build 2.0.0, so their users are still on 1.4.12; the package now claims the folders it installs into.
  Kind: fix.
  Source: obs-build-v2.0.0-2026-11-06.

## 2.1.0 — after 2.0

**Theme:** features raised after 2.0's list closed. They wait for 2.0.0 to ship
(`docs/design/oneup-2.0.md` §1).

- 📋 [ONEUP-0201] **Give the state files a format version before either engine changes their layout.**
  `run.state`, `hold.state` and `go.request` are read by line position and
  carry no format version. Today that is harmless: both engines and the
  window use the layouts pinned in the ONEUP-0054 spec §4.1.1, so no mixed
  install can misread them. It becomes a defect the day either layout
  changes, because a run outlives its window (ONEUP-0042) and so an old
  engine's file can meet a new window. Queued rather than fixed in the
  ONEUP-0177 run because adding a line changes a cross-half contract and
  needs a design decision: where the version goes without breaking readers
  that take line 1 as a pid. Filed under 2.1.0 because 2.0 keeps the
  layouts identical.
  **Layman:** If a future version changes these small files, an older copy of the app could misread them; a version line would let it notice.
  Kind: enhancement.
  Source: close-findings 2026-09-19, split from ONEUP-0177 (review-code 2026-08-31).

- 🚧 [ONEUP-0112] **In-app auto-update: download, verify, apply and relaunch.**
  Requested by the user 2026-08-18, for v2. The app checks for a new version,
  downloads it, closes itself, applies the update and re-opens.

  HALF OF IT ALREADY EXISTS. `Updater._check_app_update` and
  `_on_app_update_reply` already read `api.github.com/repos/<REPO_SLUG>/releases/
  latest`, compare with `_version_tuple`, and raise `appupdate_banner` when a newer
  tag exists — at startup and from the About dialog's "Check for updates" button.
  This item does NOT rebuild the check. It adds download, verify, apply, relaunch,
  and it replaces the banner's dead end with an offer.

  REFERENCE IMPLEMENTATION: /mnt/Games/Scripts/Linux/finbreak, which shipped this
  and paid for the failure modes. Read `tests/features/auto_update/spec.md` first —
  it is the whole contract in one page — then `docs/specs/FIBR-0054.md`. The code
  is `src/finbreak/services/update.py`, `update_fetch.py`, `update_installer.py`,
  `update_key.py`, and `ui/update_dialog.py` + `ui/_update_worker.py`.

  THE ONEUP-SPECIFIC CONSTRAINT, and it is the first design decision: only the
  AppImage may self-update. The RPM and the OBS package are managed by zypper, and
  OneUp IS the tool that runs zypper — self-updating a zypper-managed install
  behind zypper's back would corrupt the package database and is exactly the class
  of thing this app exists to do properly. Off an AppImage the feature must be
  inert, not merely hidden: finbreak's INV-7 shape ($APPIMAGE unset ->
  detect_installer() is None, the Settings control disabled and tooltipped). An RPM
  user's upgrade path is `zypper up`, which OneUp already performs.

  TWO TRAPS ALREADY PAID FOR, and BOTH transfer, because
  `packaging/appimage/build-appimage.sh` freezes with `pyinstaller --onefile`
  exactly as finbreak does:

  1. The relaunch cannot be `os.execv`. An in-place exec cannot replace the running
  image's busy FUSE mount, and the onefile bootloader mistakes the result for a
  worker subprocess of the old run, reusing an extraction dir that has just been
  deleted. finbreak shipped this as the 0.1.2 -> 0.1.3 "closed but didn't
  reopen" bug. The working shape is a DETACHED relaunch
  (`subprocess.Popen(..., start_new_session=True)`) carrying
  `PYINSTALLER_RESET_ENVIRONMENT=1` — PyInstaller 6.10+'s official restart
  signal — with the stale `APPDIR` / `APPIMAGE` / `ARGV0` dropped, then
  `os._exit(0)`.
  2. The relaunch waiter must not inherit the frozen app's loader path. A `/bin/sh`
  waiter inheriting `LD_LIBRARY_PATH` pointing into the private `_MEI`
  extraction dir makes the SYSTEM shell load bundled libraries — finbreak hit an
  `_MEI` libreadline.so.8 incompatible with `/bin/sh` — and it dies on a symbol
  lookup BEFORE it can relaunch anything. That was their 0.1.6 -> 0.1.7 repeat
  of the same user-visible symptom from a different cause. PyInstaller preserves
  the pre-launch value in `<VAR>_ORIG`; restore each loader var from that, or
  drop it where there was none. The waiter also has to block until the OLD pid
  has fully exited, so the FUSE mount is unmounted and `_MEI` cleaned, before it
  execs the swapped image.

  SIGNING IS NOT OPTIONAL HERE, and OneUp's case is stronger than finbreak's. This
  app authenticates as root and runs zypper; an unverified self-update is a
  privilege-escalation vector wearing a convenience feature. Ed25519 over the
  downloaded asset, verified BEFORE anything is installed, with the asset's `.sig`
  published beside it. Install the bytes that were verified rather than re-reading
  the download afterwards — finbreak closed that gap separately as FIBR-0170, which
  is a TOCTOU fix, not a tidy-up. `docs/standards/security.md` §8.2 already records
  that this project's AppImage build installs `pyinstaller` and `PySide6` unpinned,
  so the build is not yet reproducible; that is ONEUP-0060 and it is a prerequisite
  for trusting anything this item ships.

  Also worth taking from finbreak, each already an invariant there: opt-in and off
  by default; Later / Skip this version / Update now, where Skip persists and Later
  does not; staging the temp on the same filesystem as the target so the swap is an
  atomic `os.replace`, and leaving the original byte-for-byte intact if anything
  raises before it; a resource cap on the download; a non-blocking dialog; and
  confining all network code to one module with a test that greps for network
  imports anywhere else.

  Needs a spec before implementation (`spec-format.md` §1 — a contract other code
  binds to, several subsystems, a real design choice, and expensive to get wrong).
  Lands in or after 2.0; `docs/design/oneup-2.0.md` §5.2 owns the ordering, and
  this item is not currently in it.

  Test: the conformance shape finbreak uses — an injected fake fetcher, synthetic
  bytes, a throwaway signing key monkeypatched in, and no network anywhere in the
  suite (`docs/standards/testing.md` §2). The relaunch itself is AppImage-runtime
  only and the tests should say so rather than pretending to cover it.
  User decisions 2026-11-07, after the banner's "View release" did nothing:
  - Never send the user to GitHub or any web page. The banner button opens a
    pop-up inside OneUp.
  - The pop-up shows the changelog for EVERY version between the one installed
    and the one offered, not only the newest. Source to evaluate: the GitHub
    releases list API (each release body holds that version's CHANGELOG
    section; checked 2026-11-07 for v2.0.0).
  - AppImage: self-update (download, verify, swap, relaunch), as above.
  - Repository/RPM install: no self-update (zypper owns the files; user agreed).
    The pop-up shows the changelog and tells the user how to update: run the
    System update in OneUp, which updates the oneup package once the OBS repo
    has built it. Offer only what the repo can deliver, since GitHub can be
    ahead of OBS.
  - A "Restart OneUp" button: after a run that updated OneUp itself the open
    window still runs the old code, and nothing says so today (no restart
    prompt exists, checked 2026-11-07). The user asked for a restart button
    for users generally.
  Ordering: the user asked for this now, so it moves ahead of 2.1's queue.
  Spec: docs/specs/ONEUP-0112-self-update.md, Status Reviewed
  (2026-11-07). review-contract ran its two loops (the cap for a new
  spec): 18 verified findings, all fixed, 1 dismissed; a calm cap. The
  loop-2 fixes were read by no lane, so implementation is their first
  reader. Design change made in review, for the user to confirm: the
  signature covers the version as well as the AppImage's bytes, so a
  genuine older AppImage re-attached to a newer tag is refused (finbreak
  FIBR-0169); release.sh gains --sign-only for a moved tag.
  User decision 2026-11-07: keep the review's change. The AppImage
  signature covers "OneUp-x86_64.AppImage <version>\n" plus the bytes,
  so an old genuine build re-attached to a newer tag is refused, and
  release.sh gains --sign-only X.Y.Z (spec §4.5, §4.9).
  Built 2026-11-08 from the spec (Status Implemented): self_update.py, update_key.py,
  update_dialog.py, packaging/sign-release.py, the app_update.py rewrite, release.sh's
  signing step and --sign-only, cryptography 50.0.2 pinned for the AppImage, and
  tests/self-update-test.py plus gui-smoke and imports-test checks for every
  invariant. local-CI green. Still to do before it ships: the user makes the signing
  key (sign-release.py --generate) and commits its public line into update_key.py;
  then spec §7's manual recipe on the first signed release.
  2026-11-08: the user made the signing key; its public half is committed
  (2b3d173). Left: the first signed release, and spec §7's manual recipe on it.
  2026-11-08: still to do before shipped — the first signed release
  (release.sh signs it), then spec §7's manual recipe run on it. Offered
  to the user, not answered yet: a release.sh precondition that refuses
  before the bump when update_key.py's key is empty or does not match
  the private key in ~/.config/oneup-release/. Without it a mismatch is
  caught only after the release is on GitHub.
  User decided 2026-11-11: add a release.sh check that refuses to start
  a release when the committed public key does not match the private
  signing key. Build it before the first signed release.
  2026-11-11: the key check is built. `sign-release.py --check-key`, and
  `release.sh` runs it before it changes anything (`--sign-only` too).
  It has not yet run against the real key. The first signed release runs
  it.
  2026-11-11: the user ran `sign-release.py --check-key` against the
  real key, and it matches the committed public key.
  Decided by the user 2026-11-25: relaunch_env (§4.7) also strips
  LD_LIBRARY_PATH/LD_PRELOAD on a package or checkout restart, and
  that stays. A restarted window starts clean; a user who set either
  on purpose loses it in the restarted copy.
  Review 2026-12-07 found gaps against its invariants: GX-006/007
  (INV-19, no timeout), GX-008 (INV-8 temp files), GX-009 (parent wait).
  Filed as ONEUP-0510 and ONEUP-0511. Review 2026-12-07 (TD-023): status
  is 🚧 but CHANGELOG 2.1.0 shipped it and the spec says Implemented;
  read the body tail and set to done if no work remains.
  **Layman:** OneUp will be able to update itself: it spots a new version, downloads it, closes, applies the update and reopens — instead of telling you a new version exists and leaving you to fetch it.
  Kind: feature.
  Source: user-request-2026-08-18.

- 📋 [ONEUP-0197] **Give each of the eight themes its own accent hue.**
  All eight palettes carry an identical `accent` gradient (azure to cyan),
  and after ONEUP-0179 an identical row ring built from the same two hues.
  Themes differ only in their surfaces today. Decided with the user on
  2026-09-02: they should differ in the highlight too, so Forest highlights
  green and Plum purple.

  Scope is every token taking that hue: `accent`, the four `rowring*`
  tints, and the button stop pairs if they are to follow. Each new value
  must be re-measured against that theme's own surfaces - ONEUP-0027 §4.7
  holds the pairs and §4.8 the decisions, and INV-2 re-measures every
  palette on every run, so a hue chosen by eye fails the suite rather than
  shipping. §9 rejects deriving a palette from a hue at run time, so the
  values are authored and frozen like the rest.

  Not a colour change alone: `accent` is also what the focus derivation
  blends from for the two gradient controls, so moving it moves
  `accentfocus` / `accentfocusink` per theme - which is what tokenising
  bought, but it means the focus measurement is part of this item rather
  than a follow-on.
  **Layman:** Every colour theme currently highlights in the same blue; each should highlight in its own colour.
  Kind: ux.
  Source: user decision 2026-09-02, arising from ONEUP-0179.

- 💭 [ONEUP-0253] **Let the user keep their own patches to system packages, reapplied after each update.**
  Raised by the user 2026-10-11 while ONEUP-0246's KWin fix waited on
  KDE (bug 526933, merge request plasma/kwin!10090): a local patch is
  lost each time Tumbleweed replaces the package. Not wanted for that
  fix, since nothing on the machine uses a Remember rule any more.
  Candidate shape, to be decided in a spec: an OBS branch of the
  distro package carrying the patch, which rebuilds by itself when the
  distro package changes, instead of OneUp rebuilding locally as root.
  Hard parts: a patched package that lags the rest of its stack after
  an update (vendor stickiness can hold it back), a patch that stops
  applying, and the privilege boundary (docs/standards/security.md).
  Progress (2026-10-11): a first instance exists outside OneUp, done by
  hand at the user's request: OBS subproject home:milnet:kde-fixes links
  openSUSE:Factory's kwin6 and adds the ONEUP-0246 KWin patch. Branch
  with `osc branch --nodevelproject`; without it osc followed the devel
  project to a beta. Stays considered for OneUp.
  **Layman:** If you have a fix for a program that its makers haven't released yet, OneUp could put it back after every update.
  Kind: feature.
  Source: user-request-2026-10-11.

- 📋 [ONEUP-0274] **One click to get Packman's video codecs, and a warning if an update moves them back to openSUSE's builds.**
  Raised by demoreel 2026-10-13: its recordings need ffmpeg's libx264,
  which openSUSE's ffmpeg/libavcodec leave out and Packman's include.
  Approved for 2.1 by the user the same day.
  Plan: in the Repositories manager (ONEUP-0016), a "Video codecs
  (Packman)" action that adds Packman at priority 90 if missing, then
  runs `zypper dup --from packman --allow-vendor-change`, openSUSE's
  documented switch, rather than naming libavcodecNN packages. The
  update check then reports codec packages whose vendor drifted back
  to openSUSE and offers the same switch; priority 90 alone keeps them
  during dup while Packman offers the version, so drift is the case to
  watch. Unverified: that drift happens in practice.
  Demoreel will point its README and `demoreel check` at OneUp once this
  ships; tell it when it does.
  **Layman:** OneUp can set up the extra video codecs most people want on openSUSE, and tells you if an update ever quietly swaps them back.
  Kind: feature.
  Source: user-request-2026-10-13 (raised by the demoreel session).

- ✅ [ONEUP-0279] **Let the OneUp system service refresh the update lists in the background, so Check is never stale.**
  Split out of ONEUP-0249 by the user on 2026-10-14, who chose to keep
  the service's first version small. ONEUP-0249's roadmap body had said
  the service "may refresh the update lists in the background". Needs
  ONEUP-0249 shipped first. Design questions left open: a systemd timer
  or an in-service schedule, which polkit permission it runs under when
  no user asked (Discover's refresh action is
  org.freedesktop.packagekit.system-sources-refresh), and how it shares
  zypp's lock with a run.
  Dependencies: ONEUP-0249.
  Reshaped by the user on 2026-12-03. On the service route the check
  already refreshes every repository before it counts (ONEUP-0329,
  ONEUP-0466), and the tray already checks on its own, so no new root
  job was needed. What the user wanted was a tray that stays current;
  they chose to make its check gap a setting. Settings > Automatic
  behaviour gains "Tray check: every N hours": 1, 2, 3, 6, 12 or 24,
  6 by default, never under an hour. A new choice reaches a running
  timer at once. Spec ONEUP-0018's cadence passage amended.
  **Layman:** OneUp's background helper keeps the list of available updates fresh on its own, so pressing Check always shows current news.
  Kind: feature.
  Source: user-decision-2026-10-14.
  Lanes: engine, packaging, security.

- 📋 [ONEUP-0289] **Add a Snap step that refreshes snaps, skipped cleanly when snap is not installed.**
  User's decision, 2026-10-16: not for 2.0, filed for 2.1. Snap is
  not in openSUSE's default repositories (unverified, from general
  knowledge) and snaps refresh themselves, so the step mainly saves a
  wait. A step whose tool is absent is skipped, never errored
  (CLAUDE.md §4). A new step key changes the marker contract
  (docs/reference/marker-protocol.md).
  **Layman:** If you use Snap apps, OneUp could update them too; people without Snap would never see the step.
  Kind: feature.
  Source: user-decision-2026-10-16.
  Lanes: engine, gui.

- 📋 [ONEUP-0291] **Show each Flatpak update's exact download size from Flathub's static-delta superblock, else an "up to" figure.**
  User's decision, 2026-10-16, from ONEUP-0285's research: exact
  where a delta from the installed commit exists, else "up to"
  xa.download-size, clearly labelled. For 2.1. Mechanism (ONEUP-0285's
  note): fetch delta-indexes/<to>.index, then that delta's superblock;
  sum parts and fallback objects not already under
  /var/lib/flatpak/repo/objects. No root; two small HTTPS GETs per app.
  Risk: the superblock format is ostree-internal, so a parse failure must
  fall back to "up to", never to a wrong number. Builds on ONEUP-0241.
  2026-11-04, the user: even if a size cannot be known beforehand, show it
  as the download goes. Seen on the host run: before updating, flatpak
  printed a table with an upper bound per ref (Discord "< 252.2 MB",
  org.kde.Sdk "< 1.2 GB", one "(partial)"), so the "up to" figure is
  on hand the moment a pass starts, without the superblock work. Log:
  ~/.local/state/oneup/logs/2026-11-04_134222.log.
  User's decision, 2026-11-05: open the marker contract a seventh time
  for one optional trailing field on the Flatpak PKG line, the "< N MB"
  upper bound from flatpak's pre-pass table, shown as "up to N MB". The
  static-delta exact size stays for later. Same day, the user: no 2.1
  work before 2.0 ships, so this starts after 2.0's release.
  **Layman:** Before Flatpak apps update, OneUp shows how much each will really download, or an "up to" figure when the exact one isn't available.
  Kind: feature.
  Source: user-decision-2026-10-16.
  Lanes: engine, gui.

- 📋 [ONEUP-0321] **Measure how many packages zypper already downloads at once, before adding any download setting.**
  The user suggested downloading up to 3 packages at once (2026-10-17).
  OneUp already downloads in parallel: zypper's commit preload fetches
  the set before installing (the engine parses its "Preloading:" lines,
  oneup/engine/proc.py). OneUp sets no download option, so the number is
  libzypp's download.max_concurrent_connections at its default; this
  machine's /usr/etc/zypp/zypp.conf does not mention it. Its default is
  believed to be 5 and is NOT verified. Fixing it at 3 could make
  downloads slower. Measure on a real update in the test VM (zypper.log,
  or connections to the mirror during the preload), then decide.
  User's decision, 2026-10-17: investigate first.
  **Layman:** Check how many updates OneUp already downloads at the same time, before deciding whether to change it.
  Kind: investigate.
  Source: user-request-2026-10-17.
  Lanes: engine.

- 📋 [ONEUP-0340] **When an update ends a Passwordless grant, the window does not say why.**
  A guard whose text differs from what this engine emits makes
  `--auth-status` answer `off`, the same as no grant at all. The toggle
  flips off with no message, and only a user with weekly updates on is
  told anything ("OneUp's passwordless rule is no longer active").
  Wanted: tell an outdated guard apart from a missing one, and say so in
  the window. Needs a distinct auth state, so it is a marker change
  (`docs/reference/marker-protocol.md`).

  Not needed for 2.0: on 2026-10-26 `--emit-guard` printed the same text
  from 1.4's Bash engine and v2's Python engine. Needed before the first
  release that edits `download_guard_src`
  (`docs/standards/versioning-overrides.md` §2).
  **Layman:** After an update that changes OneUp's download guard, the app should say: OneUp was updated, so switch Passwordless on again.
  Kind: ux.
  Source: user-request-2026-10-26.

- 📋 [ONEUP-0263] **The engine suite failed 3 tests once inside a pre-push run and never again; find out which and why.**
  Seen 2026-10-12 19:38 (cc-job oneup-0260-push1, gating fb5e9a5
  in place): tests/run-tests.sh reported Passed 462, Failed 3. The
  pre-push hook printed only the suite's tail, so the 3 failing names
  were lost. Re-run alone at 19:53 on the same tree: exit 0. The next
  two pushes (119c802, ab0d0ef) ran it at 465/0. No other edits were
  made while it ran. Next time it reds, keep the whole log: the first
  fix may be making the hook print every FAIL line, not just the tail.
  Progress (2026-10-14, f74d128): the three names cannot be recovered.
  The hook's output held only the suite's tail, and the full log was in
  /tmp/local-ci.YDPBo7, gone at the next boot (/tmp is RAM). cc-job's
  records show what that run overlapped: two ffmpeg trailer renders
  writing to /mnt/Games (OneUp's own disk), an Ants_Terminal build plus
  its ctest run, and a long bake. CPU load alone was already measured as
  not a cause (ONEUP-0203), so disk contention on that drive is the open
  hypothesis. Not reproduced on purpose: it would load other sessions'
  disk. Fixed so the next red is readable: a failed suite now prints
  every FAIL under its TEST: heading, then the tail and the load average,
  and the logs stay under ~/.local/state/oneup-ci/. Keep this open until
  a red is caught with names, then fix that scenario's timing.
  Candidate causes for the one-off 3-test engine-suite failure in a
  pre-push run: the fixed-sleep and wall-clock races in ONEUP-0522
  (run-tests.sh 3296, 5558, 5698, 6076, 7276, 7303-7316).
  **Layman:** The update engine's tests failed once during an upload check and passed every time after; find out what caused the one-off failure.
  Kind: investigate.
  Source: in-session-2026-10-12.

- 📋 [ONEUP-0374] **README gaps a newcomer hits: uninstall, where to report, which Leap, where the RPM is.**
  From the G9 review-readme run (ONEUP-0373), deferred to 2.1 by the
  user 2026-11-06. Open: no uninstall or undo steps (service,
  Passwordless grant, repo, tray autostart, weekly schedule); no
  issue-tracker link beside "worth reporting"; "Tumbleweed or Leap"
  names no Leap version; the RPM install line has no download link;
  how to start OneUp after a repo install; rollback's Btrfs/snapper
  need; where pyside6-lupdate comes from and where a .ts file goes;
  what a polkit/askpass agent is; home:milnet vs home_milnet naming;
  the step keys for --steps; the build command and its tools.
  Lane files: ~/.local/share/claude-scratch/OneUp-review-readme-2026-11-06-4D5t/
  Review 2026-12-07 (TD-032, TD-033): the RPM line README:216 names a
  file no release has carried: gh api releases shows AppImage and .sig
  only, and release.yml uploads only the AppImage, so the fix is a
  download source (OBS repo or an attached RPM), not just a link. The
  other 11 review-readme R1-R4 items are already in this body.
  **Layman:** Missing (not wrong) help in the README, found by the 2.0.0 cold read.
  Kind: doc.
  Source: review-readme-2026-11-06.

- ✅ [ONEUP-0375] **engine-traps.md's second-sudo_init trap names only the Bash engine's guard and keep-alive.**
  .claude/rules/engine-traps.md, "The suite's prompt counters cannot see a
  second sudo_init inside ONE process", names HELD_AUTH and SUDO_KEEPALIVE.
  The rule file also binds oneup/engine/, where the counterparts are
  held_auth in __main__.run and privilege._KEEPALIVE. Before naming them,
  measure whether the Python engine suite has the same blind spot (delete
  the held_auth guard; does only the keep-alive check fail?) — the trap's
  claim is a measurement, so it cannot be copied across by analogy.
  Found by the G9 debt sweep (ONEUP-0373).
  Shipped 2026-11-15 by ONEUP-0392's 43db1a7: the trap now names the
  Python engine's held_auth and records the re-measurement (removing the
  guard fails INV-9's count of two and leaves the one-prompt scenario
  green). SUDO_KEEPALIVE no longer appears; checked by grep of
  .claude/rules/engine-traps.md.
  **Layman:** A note warning about a test blind spot names only the old engine's parts, so it may not protect the new engine.
  Kind: doc-fix.
  Source: debt-sweep-2026-11-06.

- ✅ [ONEUP-0377] **The AppImage's .DirIcon is an SVG; appimagetool wants a PNG and says it will soon refuse to build.**
  Seen 2026-11-06 with appimagetool continuous build 370: "ERROR:
  .DirIcon is an SVG image … .DirIcon must be a PNG" then "WARNING:
  AppImage will be created although .DirIcon is not valid. In a future
  release, appimagetool will refuse to build the AppImage." The build
  fetches appimagetool's continuous release, so that refusal could
  arrive on any build. Fix: render a 256 px PNG of
  data/za.co.antsprojectshub.OneUp.svg into the AppDir and point
  .DirIcon at it (build-appimage.sh). Found alongside ONEUP-0376.
  Shipped 2026-12-02 (92315c6). build-appimage.sh renders a 256 px PNG
  from the SVG with the venv's Qt and points .DirIcon at it. Since
  ONEUP-0391 pinned appimagetool 1.9.1, which does not check, the
  refusal could only arrive on a pin bump, not on any build.
  **Layman:** A tool we use to build the AppImage will soon reject our icon format; switch it to the format it wants.
  Kind: package.
  Source: local-ci-full-2026-11-06.

- 📋 [ONEUP-0380] **Run ~/.claude/tools/ci-gate --time once and tell claude-config whether its flags match the engine and window suites.**
  claude-config, message 1600 (2026-11-06): CFG-0891 shipped
  `~/.claude/tools/ci-gate --time` — one gate run printing per-step
  wall, CPU and peak memory, flagging WAITS, ONE CORE and BIG; record
  in .git/ci-gate/time.json. Asked: run it once (about 16 minutes,
  check machine load first) and say whether its flags match what was
  found by hand on the engine and window suites, and whether a nested
  script's legs came out lumped. Reply via session_message to
  claude-config.
  **Layman:** Try a new timing tool on our test gate and report back to its maintainer.
  Kind: chore.
  Source: peer-request-claude-config-2026-11-06.

- ✅ [ONEUP-0381] **Does the weekly automatic update work on a repo or RPM install, where there is no Passwordless setting?**
  Asked by the website session 2026-11-06: its OneUp page says
  "Automatic updates never fail silently. They need the passwordless
  setting." README.md's "Update automatically every week" bullet says
  the same ("It needs updates to run without a password"). On the
  service route a timer run has no active session, so polkit's
  implicit-active grant may not apply. Measure on a real or VM install
  (the timer, then the service's answer), then correct README and send
  the website session the exact text. Not verified by anyone yet.
  Measured 2026-11-10 on the host (oneup 2.0.0 from OBS, polkit-128,
  user logged in at the desk). The weekly timer is a systemd --user
  unit, so its engine runs in the user manager (logind session class
  "manager"), not the desk session. The service's own question —
  CheckAuthorization for org.freedesktop.packagekit.system-update,
  subject the caller's system-bus-name, flags 0 (non-interactive) —
  asked from `systemd-run --user` answered (True, False,
  {'polkit.result': 'yes'}), the same as from the terminal. The
  action's defaults: implicit active yes, inactive/any auth_admin.
  So on a repo or RPM install with PackageKit, an unattended weekly
  run needs no Passwordless setting while the user is logged in and
  their session is the active one. Otherwise polkit asks for a
  password; the run is non-interactive, so it stands down. Not yet
  measured: a timer-started update end to end. That runs in the
  ONEUP-0287 VM leg (systemctl --user start oneup-update.service).
  README text and the website's message come after it.
  Confirmed 2026-11-10 in the same clean VM, repo install. The real
  "Automatic updates" switch turned on with no Passwordless offer and no
  box (service route); oneup-update.timer enabled for Monday.
  `systemctl --user start oneup-update.service`, as the timer would:
  Result=success, a service session opened with no password, every job
  status 0 (snapshots excepted), "All selected steps completed cleanly."
  The permission is openSUSE's standard polkit profile:
  packagekit.system-update auth_admin_keep:auth_admin_keep:yes, so yes
  for the active local session. README corrected; the website session
  was sent the sentence.
  **Layman:** Check whether the weekly automatic update can run unattended on the normal openSUSE install, and fix the wording that says it needs Passwordless.
  Kind: investigate.
  Source: peer-request-website-2026-11-06.

- ✅ [ONEUP-0382] **Send the website 2.0 screenshots: Rows, Rail, Spotlight, and Settings with the theme picker.**
  Asked by the website session 2026-11-06: its OneUp page's three
  screenshots show 1.x. Wanted: Rows, Rail, Spotlight, and Settings
  showing the theme picker, demo data only, no personal data, into
  /mnt/Games/Trailers/incoming/oneup/shots/ (or send it the paths).
  Use the record-demo skill (private virtual display, never the real
  desktop). Separate from the trailer reshoot, ONEUP-0261.
  Done 2026-11-10: four PNGs in /mnt/Games/Trailers/incoming/oneup/shots/
  (Rows and Rail after a demo check, Spotlight mid-download, Settings'
  Appearance tab), rendered from v2 on demoreel's private display with
  scratch XDG config and state dirs. The demo data is ordinary
  Tumbleweed package names fed as markers. The website session was sent
  the paths and alt text.
  **Layman:** New pictures of the 2.0 window for the website, using demo data only.
  Kind: marketing.
  Source: peer-request-website-2026-11-06.

- ✅ [ONEUP-0383] **In the AppImage, "View release" and "Open log file" open nothing.**
  The user clicked "View release" on the update banner and nothing opened.
  Cause, measured 2026-11-07: QDesktopServices.openUrl starts kde-open, which
  inherits the PyInstaller bundle's LD_LIBRARY_PATH (its _MEI dir), loads the
  bundle's older libQt6Core and dies on "version Qt_6.12 not found" (journal,
  and reproduced against an isolated run of the AppImage). With the machine's
  library path kde-open runs. Fix: paths.restore_machine_library_path(),
  called first in app.main(), maps LD_LIBRARY_PATH back from
  LD_LIBRARY_PATH_ORIG (or drops it) in a frozen build only. The process's
  own loader read the variable at start-up, so OneUp itself is unaffected.
  Test: gui-smoke, beside the frozen engine_argv checks.
  The banner button itself is replaced by ONEUP-0112.
  Landed 6a70d6f (v2 and main), 2026-11-07. Reaches AppImage users with
  the next release; the 2.0.0 AppImage still has the dead buttons. Not
  verified in a rebuilt AppImage: the AppImage build did not run.
  **Layman:** Buttons that should open a web page or the log file did nothing in the AppImage; now they open.
  Kind: fix.
  Source: user-report-2026-11-07.

- 📋 [ONEUP-0384] **Run selected updates straight after Check for updates should not check all over again.**
  User request 2026-11-07: pressing Check for updates, then Run selected
  updates once it is done, repeats the check, which makes the Check button
  feel pointless.
  Found 2026-11-07, not yet designed: on the service route the check is the
  update's own dry run and refreshes the repositories first (rootops.py,
  the check's dry-run op). A run then refreshes every repository again
  (repos.refresh_repos) before its own work. The window already has a
  mechanism for not doing the same work twice: a size-preview engine HOLDS
  after its dry run (hold.state) and Run adopts it with go.request
  (ONEUP-0044, run.py _holding). Candidate shapes: let a fresh check leave
  a held engine Run can adopt, or let a run skip the refresh when one
  finished within a short window. Either touches the engine/window contract
  (marker-protocol.md §8, oneup-2.0.md §3's frozen flag surface), so it
  needs a design decision before code. A run must never install from
  metadata older than the user would expect.
  **Layman:** If you just pressed Check for updates, pressing Run should start installing instead of repeating the check.
  Kind: ux.
  Source: user-request-2026-11-07.

- 📋 [ONEUP-0385] **Bump the AppImage's toolkit to PySide6 6.12.0 and re-resolve its pinned set.**
  Seen 2026-11-08 while pinning cryptography: resolving PySide6,
  pyinstaller and cryptography unpinned gives PySide6 6.12.0 (and
  pyinstaller-hooks-contrib 2026.9, setuptools 84.2.1).
  packaging/appimage/requirements.txt pins 6.11.2, and
  docs/standards/dependencies.md still calls it current (2026-10-01).
  Bump with that file's header command, then run the full gate and an
  AppImage build.
  Review 2026-12-07 (TD-003, TD-069, TD-068): PySide6 is now 6.12.1
  (6.12.0 here); the lock pins setuptools 84.0.0, which has
  GHSA-xmj3-9gf7-h52w (fixed in 84.1.0), so re-resolve at least that
  soon. Also behind: cryptography 51.0.1 (major), packaging 26.4,
  pyinstaller-hooks-contrib 2026.10. The setuptools advisory is also
  filed on its own as ONEUP-0478.
  **Layman:** A newer version of the window toolkit the AppImage bundles is out.
  Kind: chore.
  Source: ONEUP-0112 implementation, 2026-11-08.

- ✅ [ONEUP-0386] **Measure the three speed candidates from the 2026-11-10 performance review, then fix what measures large.**
  review-code --performance --small, v2 @ 23d0961. Records (not in git,
  the repo is public): /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/
  review-code-perf-2026-11-10/ (message-1.md holds every finding).
  Measure first, on a quiet machine:
  1. The repository size scan (steps.py, pkgsizes.py): a code comment
     already gives 3.6 s per main-repo scan (2026-10-12), paid before
     every download and every sized check. py-spy on --check --sizes.
  2. Every package marker redraws every package view (two lanes found
     it): replay 300 vs 3000 @@PKG@@ lines offscreen, count refreshes.
  3. Launch waits on blocking calls on the GUI thread: the D-Bus route
     probe, two systemctl calls, sudo -n -l (up to 10 s) and the
     AppImage hash walk. One strace of a launch sizes them all.
  The MEDIUM and LOW rows go through close-findings with these. A
  candidate that measures small is dropped.
  Shipped 2026-11-15 (276e0a8, 4be24f5). Measured on this machine: the
  size scan 3.55 s to 0.59 s (byte pattern, ElementTree fallback,
  identical on all 12 repositories); package markers 1.96 to 1.06 ms a
  line at 3000 packages, the rest queued as ONEUP-0412; launch 0.36 s,
  dropped. Of the MEDIUM and LOW rows (triaged against HEAD, all 20
  still present): the details-dialog leak fixed; the log prune,
  second-copy theme apply and log-pane growth measured small and closed;
  the rest filed by subject as ONEUP-0413 (engine), ONEUP-0414 (service)
  and ONEUP-0415 (window).
  **Layman:** Time three places the review thinks OneUp may be slow, and speed up only the ones that really are.
  Kind: perf.
  Source: review-code-perf-2026-11-10.

- ✅ [ONEUP-0387] **Check four bug leads the 2026-11-10 performance review passed on.**
  Out of scope for a performance run; each needs locate-defect first.
  From the same records as the item above:
  - --check's Flatpak pass has no deadline (_check_flatpak).
  - service jobs: Job._wait reads status before _job_ended is set.
  - run.py on_finished lacks the shiboken6.isValid(win) guard that
    _on_size_finished has.
  - autostart._timer_enabled calls systemctl with no timeout.
  Shipped 2026-11-11. All four leads were real; each has a test seen red first.
  1. actions._check_flatpak now passes FLATPAK_QUERY_SECONDS, as the
     run's count does (engine suite, ONEUP-0387 scenario).
  2. Service _answer reports a job's end only once _job_ended has run,
     so the engine never meets Busy from a job that has ended
     (ONEUP-0249 §4.5). Effect before: a rare 2 s wait (service suite).
  3. run.on_finished returns on a window Qt destroyed (window suite,
     the ONEUP-0204 block).
  4. autostart's systemctl --user calls give up after SYSTEMCTL_SECONDS
     (5 s) through _systemctl_user (window suite).
  Locating lead 3 found ONEUP-0390: quitting mid-run may kill the engine.
  **Layman:** Four possible bugs the speed review noticed in passing; each needs a proper look.
  Kind: investigate.
  Source: review-code-perf-2026-11-10.

- ✅ [ONEUP-0388] **Retire the v2 branch: one branch, main.**
  main already held every v2 commit, so nothing was merged. The
  main worktree was removed, this checkout switched to main, and
  v2 deleted locally and on GitHub. workflow.md §1 and §9 now say
  "one branch"; the old freeze and branch tree moved verbatim to
  docs/history/workflow.md. CLAUDE.md §4 rewritten; the
  .claude/rules/docs-v2-paths.md rule deleted.
  **Layman:** 2.0 is out, so the separate 2.0 work branch is gone and every change now goes to one place.
  Kind: chore.
  Source: user-request-2026-11-11.

- ✅ [ONEUP-0389] **Sweep the remaining 'on v2' and 'Branch: v2' wording from the living standards.**
  Left by ONEUP-0389. Living documents still say v2 or describe
  main as frozen: the Branch: v2 header in files-and-naming.md,
  dependencies.md, ui-and-accessibility.md and marker-protocol.md;
  "on v2 / live on main" passages in coding.md, testing.md,
  files-and-naming.md and dependencies.md; ui-and-accessibility.md's
  pointer at workflow.md §9; marker-protocol.md's "main is frozen"
  (workflow.md §1); design/oneup-2.0.md §5.3/§5.4. Specs, plans and
  ROADMAP.md are history and stay.
  Done 2026-11-11. Branch: headers now main in the six living documents.
  The on-v2 and frozen-main sentences were rewritten to describe main as
  it is; the HOME/log-directory passages in testing.md and
  files-and-naming.md were false on main and now say the ONEUP-0058 fix
  is in both engines. documentation.md's header template drops v2. The
  2.0 design doc keeps its history and gains a dated "programme is over"
  note in §5.3. Left as dated history: workflow.md's v2 timing,
  security.md's ONEUP-0034 date, the G2 gate wording.
  **Layman:** Some rule documents still talk about a 2.0 branch that no longer exists; tidy them so nobody is misled.
  Kind: doc-fix.
  Source: user-request-2026-11-11.

- ✅ [ONEUP-0390] **Quitting the window mid-run may kill the engine, against the quit warning's promise.**
  Found while locating ONEUP-0387 lead 3. The engine is QProcess(win)
  (oneup/gui/run.py, the run's launch). A QProcess destroyed while its
  child runs kills the child. Measured 2026-11-11 with a bare QWidget
  offscreen: deleting the window, or letting it go out of scope as
  app.main's `win` does after app.exec(), killed a running `sleep 30`.
  _ask_quit_during_run promises "Closing OneUp won't stop it", and the
  engine trap "A run must survive the GUI going away" forbids it.
  Unconfirmed on the real window and quit path: other references (the
  tray's) may keep the window alive past main. Confirm first: launch
  the real app with a mock engine, start a run, quit, check the pid.
  Probes: /mnt/Emulators/.claude/Scratchpad/OneUp/teardown_probe*.py.
  Confirmed 2026-11-11 on the real app.main with a mock engine: after
  "Close anyway", the engine died on both the tray Quit and the no-tray
  close routes, killed by QProcess's destructor at interpreter teardown.
  Fix: the run's process is run.EngineProcess, and the window's
  aboutToQuit handler detaches it (setProcessState NotRunning), so
  teardown leaves it running. A held preview that was never adopted is
  left alone: it exits on its own once the window's pid is gone
  (ONEUP-0044). Re-probed: the engine survives both routes and is
  reparented to systemd. Test: gui-smoke "the engine outlives quitting
  the window mid-run", red before the fix.
  **Layman:** Closing OneUp during an update may stop the update, even though the warning says it won't; confirm it on the real app and fix it.
  Kind: fix.
  Source: oneup-0387-locate-2026-11-11.

- ✅ [ONEUP-0391] **Fix the four calibrated HIGHs from the 2026-11-11 code review, and stop fwupd rebooting mid-run.**
  Records: the review's own folder, outside this public repo.
  1. Tray "Update now" starts a second engine over a live run (tray.py).
  2. A check that fails says "Everything is up to date" and zeroes
     the tray (run.py, check branch of on_finished).
  3. The white label on hovered/pressed accent and danger buttons is
     below 4.5:1, and contrast.py never measures it (theme.py).
  4. The AppImage runtime and appimagetool come from the mutable
     `continuous` release with no checksum (build-appimage.sh).
  5. User ruling: pass fwupdmgr --no-reboot-check in the firmware step,
     defensively; no VM test.
  The keep-alive HIGH (privilege.py) is its own item: VM proof first.
  Shipped 2026-11-11, one commit per finding, each test seen red first.
  1. tray._tray_update starts a run only where the Run button could.
  2. A non-zero check exit says "Couldn't check for updates — see the
     log.", shows the first hint, leaves the tray alone.
  3. contrast.PAIRS measures the label on hover/press fills; failing
     stops deepened in their own hue in all eight themes.
  4. build-appimage.sh: appimagetool 1.9.1, type2-runtime 20251108,
     sha256-checked by fetch_pinned.
  5. fwupdmgr update -y --no-reboot-check.
  The keep-alive is ONEUP-0392; the MEDIUMs are ONEUP-0393 to 0404.
  **Layman:** Four real problems the full code review found, plus a safety flag so a firmware update can never restart the computer halfway through.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0392] **Prove on the VM whether a long windowed run asks for the password twice, then fix the keep-alive.**
  Calibrated HIGH, lanes 03 and 12 (not independent: both were
  handed security.md §2.2's trap). privilege.py's keep-alive runs
  `sudo -n -v` from a helper, so with no terminal sudo keys the
  timestamp to the helper's parent, not the engine's. sudoers(5): tty
  with no terminal behaves as ppid. Unmeasured: whether the engine's
  own sudo calls renew often enough to hide it. User ruling
  2026-11-11: a windowed run longer than timestamp_timeout on the VM,
  watching for a second prompt; fix only after.
  Shipped 2026-11-11 in 43db1a7. Proved on the VM first, per the ruling:
  with timestamp_timeout=1, Run after the preview failed every root
  command ("a terminal is required"), not a second prompt. The
  keep-alive is now a thread of the engine; the same VM sequence then
  finished all five steps. Edge left: ONEUP-0405.
  **Layman:** A long update started from the window might ask for your password a second time; test it on the virtual machine first, then fix it.
  Kind: investigate.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0393] **A software source OneUp switches off for a run can stay off after an abnormal end.**
  Review theme 1: the disabled-sources record lives only in memory.
  - privilege.py:616-621: a second signal during cleanup skips
    repos.restore_disabled() (HIGH calibrated to MEDIUM).
  - service server.py:82 (in-memory list), :460-464 (a failed
    re-enable is never retried), :398 (an already-disabled source
    gets re-enabled).
  - update_system.sh DISABLED_REPOS, memory only.
  Closed 2026-11-12 in 525a885. Fixed: the second-signal cleanup gap, an
  already-off source being switched on (engine and service), and the
  service's dropped re-enable (now retried for 10 minutes). Queued: a
  dead service losing its list, as ONEUP-0406. Dismissed: the Bash
  fallback's DISABLED_REPOS, as that engine is frozen (ONEUP-0054).
  **Layman:** If an update is interrupted in an unusual way, a software source OneUp paused may be left switched off.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0394] **Claiming run.state races, and judging an old run live trusts a bare pid.**
  Review theme 2.
  - runstate.py:276-280 and update_system.sh:1111-1121: the same
    check-then-delete race; update_system.sh:1440-1449 claim_rc.
  - window.py:866-873: liveness is os.kill(pid, 0), fooled by pid
    reuse after a reboot.
  - __main__.py:658/679: a Stop pressed before run.state exists is
    lost (ONEUP-0054 §4.1.1 specifies it; partly doc-side).
  - run.py:214-217: hold.state read is check-then-act.
  Shipped 2026-11-15 in 4b33857. Fixed: the claim race in both engines
  (run.state.lock), the unchecked rename fallback, the window's bare-pid
  liveness test (now the command line, delete under the lock), and the
  Stop lost before run.state exists (record stamped with the run's start;
  the lock wait ends on Stop). Dismissed: Bash claim_rc 2, the deliberate
  unowned degrade. Queued into ONEUP-0400: run.py:214-217, whose harm is
  that item's hold-expiry "All done".
  **Layman:** Two OneUp runs starting at the same moment, or a reboot, can confuse OneUp about whether an update is still running.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0395] **When the shutdown inhibitor cannot start, the run must still run.**
  Review theme 3: degrade to no inhibitor, never to no run.
  - __main__.py:324 probes --what=shutdown, but the exec takes
    shutdown:sleep --mode=block (:341).
  - update_system.sh:286-289 re-execs "$0", which needs the exec
    bit the probe cannot see.
  Shipped 2026-11-15 in ae2bfc6. Both probes now ask for the exec's own
  lock (shutdown:sleep, block); the Bash re-exec runs "$BASH" "$0".
  **Layman:** OneUp tries to stop the computer shutting down mid-update; if that protection fails, the update itself should still go ahead.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0396] **Text from outside OneUp is shown as rich text in four places.**
  Review theme 4: Qt's default AutoText or Markdown renders data the
  threat model treats as the attacker.
  - repos.py:194/200 (source names in QLabel).
  - details_dialog.py:384.
  - banners.py:377-385 (tool output in a QMessageBox).
  - update_dialog.py:117 setMarkdown on release notes; may load local
    file: images (unverified Qt behaviour).
  Shipped 2026-11-15 in 2809ca9. Fixed: repos.py and details_dialog.py
  labels are PlainText; the release-notes view loads no images (Qt read
  a file: image from disk). Dismissed: banners.py:377-385, which Qt
  reads as plain because every message opens with OneUp's own line.
  No standard states the plain-text rule for outside text; a line in
  coding.md's Qt idioms would stop the next one.
  **Layman:** Names and messages that come from software sources or tools could be shown with formatting OneUp never meant to allow.
  Kind: security.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0397] **A corrupt gzip file escapes handlers written for any read failure.**
  Review theme 5: zlib.error is not an OSError.
  - pkgsizes.py:130: escapes into the system step outside its try,
    and into --check.
  - flatpak_details.py:114/141: one bad catalogue loses every
    Flatpak's details.
  Shipped 2026-11-15 in 850575f. zlib.error is caught beside the other
  read failures in pkgsizes._scan and per file in flatpak_details.read;
  the release timestamp test is isdecimal().
  **Layman:** One damaged download cache file can break the size display or every Flatpak's details.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0398] **A helper process that fails to start leaves the window stuck.**
  Review theme 6: no errorOccurred/FailedToStart handler.
  - run.py:333-344 (the size preview).
  - run.py:1182-1194 (on_error's partial teardown).
  - auth.py:64-73 (the auth probe; :64-65 also returns early when
    the log folder is not ready).
  - rollback.py:212-218 (_thin_snapshots).
  Shipped 2026-11-15 in ced711a. All four sites now settle on a failed
  start: the size link re-arms, on_error shares on_finished's teardown,
  the auth probe settles a pending enable as off (also with no engine or
  no log folder), and thinning gives its button back and says why.
  **Layman:** If one of OneUp's background helpers cannot start, a part of the window can stay waiting forever.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0399] **Calls that can block with no time limit, beyond the four ONEUP-0387 fixed.**
  Review theme 7; ONEUP-0387's four stay fixed.
  - service_client.py:143/182 (service Read/Run) and OpenSession.
  - polkit.py:34 CheckAuthorization.
  - autostart.py:133 daemon-reload.
  - placement.py:107-114, 316-327 (KWin script calls, GUI thread).
  Shipped 2026-11-15 in 7f1b23d. Bounded: Read 30 s, Run 120 s, polkit
  30 s (600 s while it may prompt), daemon-reload via _systemctl_user,
  and the journal reads within the frame deadline (that one untested).
  Dismissed: OpenSession, which waits on the user's prompt by design.
  The 600 s prompt bound is my choice; a user who wants longer can say.
  **Layman:** A few places still wait forever on a system service that stops answering, which can freeze the window.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0400] **Confident "up to date" or zero answers the run did not earn, in seven more places.**
  Review theme 8 (testing.md §5); the failed-check case was
  ONEUP-0391.
  - actions.py:395: zypper 100-103 with no size reads as 0 B.
  - steps.py:134, :270, :971.
  - run.py:1351 with 1502-1507 (summary and tray coverage from the
    selection), and the hold-expiry "All done".
  - tray.py:191-198 loses the uncertain flag.
  - package_views.py:139/153; details_dialog.py:321-322 with
    package_details.py:219-220.
  From ONEUP-0394 (2026-11-15): run.py:214-217 reads hold.state and
  writes go.request as the hold's ceiling fires, so the window adopts an
  engine that exits 0 with no STEP_BEGIN and says "All done". Lane 05's
  remedy: in on_finished, a non-check run that saw no STEP_BEGIN is "did
  not start", never ok. Fix it with the hold-expiry case here.
  Engine half shipped 2026-11-15 in 9cb500e: actions.py:395 (0 B needs
  "Nothing to do." or a remove-only plan), steps.py:134 (an unlisted
  installation is unreachable), steps.py:270 (uncounted ends "done"),
  steps.py:971 (rpm decides after a 103 rerun). Still open, the window
  half: run.py:1351/1502-1507 (run's own steps), the hold-expiry "All
  done" with run.py:214-217, tray.py:191-198, package_views.py:139/153,
  details_dialog.py:321-322 with package_details.py:219-220.
  Window half shipped 2026-11-15 in 35df6e9: the run's own steps decide
  the summary and the tray; a run with no step begun says it did not
  start; the tray keeps "uncertain"; a removal is no unknown size and its
  details say it is removed (ONEUP-0260 4.3 case 0). Both halves done.
  **Layman:** OneUp sometimes says everything is fine or shows zero when it does not actually know.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0401] **Root-boundary and privacy findings from the 2026-11-11 review.**
  - actions.py:39/44/53: the drop-in's binaries resolve through the
    user's PATH, so a writable ~/bin gains a root entry (maybe above
    MEDIUM). Also :55 writes LC_ALL=C where sudoers says = must be
    escaped (unsettled).
  - banners.py:275-277/332: a .target unit name reaches pkexec
    systemctl restart.
  - diagnostics.py:83-89: user name and URL credentials not scrubbed.
  - privilege.py:471/483 (service route) and privilege.py:66,70-72 vs
    repos.py:197 (two timeout budgets).
  - steps.py:446/469: orphan removal and multiversion kernels
    (unsettled in general).
  Shipped 2026-11-15 in b26c50b: unit names reach systemctl as .service;
  diagnostics scrubs the user name and URL logins; the refresh budget is
  normalised once; a package installed in several versions is never
  removed by name (both engines). Queued: ONEUP-0408 (PATH-resolved
  drop-in binaries, LC_ALL escaping) and ONEUP-0409 (service fallback
  before sudo_init).
  **Layman:** Five places where OneUp's root access or its diagnostic report could be tightened.
  Kind: security.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0402] **Release-tooling findings from the 2026-11-11 review.**
  - release.sh:151-153: add, commit and tag unchecked with no set -e;
    a failed commit tags the old HEAD as the new version.
  - build-appimage.sh:25: pip --upgrade installs whatever pip is
    newest (security.md §8.2).
  - githooks/pre-push:83: the changed-files diff.
  Shipped 2026-11-15 (89483a2): all three fixed. release.sh dies on a
  failed add, commit or tag; build-appimage.sh drops the pip upgrade;
  pre-push diffs with --no-renames, locked by a new engine-suite check
  (red without the flag).
  **Layman:** Three ways the release scripts could publish the wrong thing or skip a check.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0403] **Window and settings findings from the 2026-11-11 review.**
  - autostart.py:176: a timed-out is-enabled reads as off, so
    revoking passwordless leaves the weekly root timer running (new
    with ONEUP-0387's timeout). :212 discards disable's result.
  - tray.py:229-233 single-instance probe; window.py:803 accessible
    name; update_dialog.py:162-164 closeEvent cancels.
  - run.py:237-252: controls disabled before _run_active is set.
  - banners.py:283-285; elided_label.py:33, :56-60;
    package_views.py:496 SIZE_TEXT.
  - contrast.py:87-109: PAIRS misses surfaces the sheet paints.
  - placement.py:180/265 vs :348/:351 (copies diverged).
  Shipped 2026-11-15 (4c4a521): ten of eleven fixed, each locked by a
  window-suite check that fails with its fix undone. The ElidedLabel
  height is queued as ONEUP-0410 (spec conflict, unmeasured). The
  hold-wait fix adds Cancel but no ceiling: a fallback _launch there is
  refused by the second-engine guard.
  **Layman:** A group of smaller window problems: settings that can be wrong after a slow system, labels, and a few edge cases.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0404] **Bash fallback findings from the 2026-11-11 review.**
  Frozen fallback (CLAUDE.md §4); fix only what a hand run meets.
  - update_system.sh:815 hold record; marker payloads predate
    ONEUP-0072.
  - :937-941 keep-alive (calibrated LOW: run from a terminal).
  The run.state, inhibitor and disabled-sources findings are in
  those themes' items.
  Shipped 2026-11-15 (170946d): the hold record and the pre-0072
  payloads are recorded as known drift in marker-protocol section 7, not
  fixed; a terminal run meets neither. The keep-alive finding is
  dismissed: from a terminal, sudo keys the record by tty and session
  (ONEUP-0231).
  **Layman:** Small problems in the old backup update script, which is kept only for running by hand.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0405] **With sudo's timeout under the keep-alive's interval, or 0, a windowed run fails instead of asking again.**
  Measured in the VM 2026-11-11 (ONEUP-0392): once the engine's record
  expires, its privileged calls carry no -A and no terminal, so each
  fails with "a terminal is required" and no dialog opens.
  ONEUP-0044's failure table assumed a second prompt. ONEUP-0392's
  thread refresh covers any timeout over 50 s. Below that, or at 0,
  decide: ask again through the askpass box, or say up front that
  this sudo setting cannot run from the window.
  Decided by the user 2026-11-15: ask again. Shipped 2026-11-15
  (790da63): after a box prompt every privileged call carries -A, so a
  forgotten credential reopens the box. Locked by an engine-suite
  scenario with a sudo that forgets at once (red against HEAD).
  **Layman:** On a computer set to forget the password almost at once, an update from the window fails partway instead of asking for the password again.
  Kind: fix.
  Source: ONEUP-0392-vm-2026-11-11.

- ✅ [ONEUP-0406] **A software source OneUp switched off stays off if the system service itself dies.**
  Split from ONEUP-0393 (review theme 1), finding F4: the service
  keeps each session's disabled aliases in memory only
  (oneup/service/server.py, Session.disabled). A dead service loses
  them. ONEUP-0249 section 6 now states the gap.
  Not fixed with ONEUP-0393 because where the record lives is a design
  choice for the user: /run/oneup survives a service restart but not a
  reboot; /var/lib/oneup survives both but is new persistent root state.
  The sudo route has the same gap for a SIGKILLed engine (section 4.5
  names it); one design could cover both.
  Decided by the user 2026-11-15: the service keeps its list of paused
  software sources in /var/lib/oneup, so it survives a reboot.
  Shipped 2026-11-15 (2b77078): /var/lib/oneup/paused-sources, written
  before each disable and restored by the next service start
  (StateDirectory=oneup). The sudo route's SIGKILLed engine gap is filed
  separately as ONEUP-0411.
  **Layman:** If OneUp's background helper crashes in the middle of an update, a software source it paused for that update is not switched back on.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0407] **The window check "with no guard, sudo is asked only to list (-n -l)" failed once under load.**
  Seen 2026-11-15 in the pre-push gate at load ~24, on ba0cce6, a tree
  whose full local CI had passed minutes before; gui-smoke.py alone then
  passed. The check counts lines in the shared mock sudo log, so a late
  call from earlier in the suite would break the count; unconfirmed,
  because the check does not print what it read. First step: print
  _sudo_calls on failure, then find the writer.
  2026-11-15: the check now prints the log it held when it fails. The
  Pressless session's read-only diagnosis suspected the windows' start-
  up --auth-status engines, which do call the mock sudo ("-k -n zypper
  --version"). Not reproduced: with that call delayed 3 s and then 10 s,
  the check at HEAD still passed. Next: wait for the next failure and
  read what it prints.
  Shipped 2026-11-15 in ced711a. Cause proven by forcing the race: the
  windows' start-up --auth-status engines wrote "-k -n" lines into the
  log between its removal and its read. The check now waits for both
  probes, and names the log's contents if it ever fails again.
  **Layman:** One of the window's automatic checks failed once on a busy computer and passed on a re-run, so it can block a push for no real reason.
  Kind: test.
  Source: pre-push-gate-2026-11-15.

- ✅ [ONEUP-0408] **The passwordless rule and the download guard name binaries found through the user's PATH.**
  Split from ONEUP-0401 (2026-11-15). actions.py:39/44/53/83/143 and
  privilege.py:60-61 resolve zypper, snapper, flatpak, systemctl, env,
  timeout and du with shutil.which, so a ~/bin/zypper becomes a NOPASSWD
  root entry and the root-owned guard execs it. Note: "zypper *" is
  root-equivalent anyway, so the gain is small. Fix: resolve against a
  fixed system path (sudo's secure_path). Not done in 0401 because the
  suites find their mock zypper and sudo through PATH, so it needs a
  suite-only override (testing.md section 2 and files-and-naming 5.1),
  and any user whose path changes is re-granted (security.md 5.7).
  Also settle actions.py:55: sudoers says '=' in a command argument must
  be escaped; LC_ALL=C is written bare. Measure with visudo -cf and a
  sudo -l on the VM before changing it.
  Decided by the user 2026-11-15: fix it now, accepting that users with
  password-free updates approve the new rule once more. The CHANGELOG
  entry says why.
  Shipped 2026-11-15 (9262229): rule and guard binaries resolve in
  /usr/sbin:/usr/bin:/sbin:/bin, with ONEUP_SYSTEM_PATH as the suite
  seam. The LC_ALL=C escaping half is dismissed: sudo 1.9.17p2 parses
  both spellings to the same command (cvtsudoers -f json), measured on
  the host rather than the VM.
  **Layman:** On a computer where a program in your own folders shadows a system one, OneUp's password-free permission could point at the wrong program.
  Kind: security.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0409] **On the service route, a fallback before sudo_init runs the download as the bare table row.**
  Split from ONEUP-0401 (2026-11-15). privilege.py:471/483: when
  _service_session() falls back to sudo and sudo_init has not run,
  system-download runs rootops' table argv, so the guard or stop-wrapper
  is skipped and Stop is not honoured mid-download. Normally unreachable,
  because __main__ calls sudo_init first. Fix: return a sentinel so
  steps._download_pass takes its sudo branch, or refuse system-download
  in root_argv.
  Shipped 2026-11-15 (114a3ac): _download_pass asks
  privilege.service_ready() with the session opened, and root_argv
  refuses system-download. Locked by a py_case forcing the fallback (red
  against HEAD).
  **Layman:** In a situation OneUp should never reach, pressing Stop during a download might not work.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0410] **An elided label's height is fixed from the primary font, which may clip a taller fallback glyph.**
  Split from ONEUP-0403 (2026-11-15). elided_label.py: every
  ElidedLabel takes a Fixed vertical policy and a height of the primary
  font's fm.height(). ONEUP-0032 section 4.5 says a translatable label
  takes a minimum size, never a fixed one; ONEUP-0239 section 4.2 item 1
  asks for heights fixed from the font. Not fixed with 0403: the two
  specs disagree, and the clipping is unmeasured.
  First step: measure with a CJK font installed (Noto Sans CJK) whether a
  fallback glyph's bounding rect exceeds fm.height(). If it does, decide
  which spec yields, then fix the label or exempt it in ONEUP-0032 4.5.
  Shipped 2026-11-15 (fa89574): measured, no CJK clipping (method
  validated by a 6 px short control); ONEUP-0032 §4.5 exempts the label
  with the measurement. Script:
  /mnt/Emulators/.claude/Scratchpad/OneUp/0402/measure-cjk.py.
  **Layman:** Some one-line labels might cut off the top or bottom of Chinese, Japanese or Korean characters.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0411] **On the sudo route, an engine killed outright leaves the sources it paused switched off.**
  Split from ONEUP-0406 (2026-11-15), which closed the service route.
  ONEUP-0249 section 4.5 names it: an engine killed with SIGKILL never
  runs repos.restore_disabled, so its in-memory list of disabled aliases
  is lost. Every AppImage run takes this route.
  Shipped 2026-11-15 (9d9b93a): ~/.local/state/oneup/paused-sources,
  written before each switch-off and restored by the next run that owns
  run.state. Locked by an engine scenario and a py_case, both red
  against HEAD.
  **Layman:** If OneUp is force-closed in the middle of an update without its background helper, a software source it paused can stay off.
  Kind: review-fix.
  Source: review-code-2026-11-11.

- ✅ [ONEUP-0412] **Every package marker still refreshes every package view, so a large run's cost grows with the square of its size.**
  Split from ONEUP-0386 (2026-11-15). Measured offscreen, Rows layout:
  1.06 ms a PKG line at 3000 packages (6.35 s a run) after 276e0a8's
  set_packages fast path, 1.96 ms before. cProfile at 2000 packages:
  PackageModel.packages() runs about nine times a line, plus
  package_views' counting sums and details_dialog._wanting_baseline,
  each over every package. The review's fix: coalesce PackageModel's
  notify on a zero-delay timer, as _defer_refit does. Design decision:
  the views would then lag a marker by one event-loop pass, and
  tests/gui-smoke.py asserts on views straight after handle_line, so
  those scenarios need a flush. Measurement script:
  /mnt/Emulators/.claude/Scratchpad/OneUp/0402/measure-pkg.py.
  Shipped 2026-12-02 in 2c5025d: the window's model sends its notices on
  a zero-delay timer, once per changed step key; reset() stays
  immediate. Offscreen at 1000 packages, 20 lines a read: Rows 0.48 ->
  0.083 ms a line, Spotlight 1.12 -> 0.35 ms.
  **Layman:** During a very large update, the window spends several seconds redrawing its package list over and over.
  Kind: perf.
  Source: ONEUP-0386-measure-2026-11-15.

- ✅ [ONEUP-0413] **The engine repeats work a run already did: a second refresh, extra solves, serial queries.**
  Split from ONEUP-0386 (2026-11-15); rows still present at HEAD,
  none measured yet. Measure each before fixing, as 0386 did.
  - repos.py find_failing_repos refreshes every repository again;
    refresh_repos could keep each alias's result. Design: one probe
    captures, the other streams.
  - steps.py plan-dry-run: the --size --hold path solves the
    transaction four times. Needs a rootops change; ONEUP-0329 §4.3 and
    §10 reject reusing size-dry-run. Same shape as ONEUP-0384.
  - steps.py flatpak_updates asks each remote in turn; actions.py check
    runs zypper, Flatpak and fwupd in series. Concurrency must keep the
    marker order.
  - __main__.py reads `lr -u` and snapshot-list more than once before
    the banner. Tests count calls.
  - steps.py _STOP_WRAPPER sleeps out its poll after zypper exits (up
    to 2 s, password route only).
  - privilege.py BUSY_POLL_SECONDS = 2.0; ONEUP-0329 §4.7 states 2 s.
  Measured 2026-12-02, warm caches, this machine (13 repositories, 397
  pending packages, 10 Flatpak remotes):
  - Flatpak and the check: FIXED. --check took 4.2-4.5 s, of which the
    two Flathub queries (user, then system) were 3.2 s and the system
    count 1.5 s. Every remote is now asked at once (proc.BoundedBatch,
    steps.FlatpakQuery) and --check starts them before the system count:
    1.6-2.1 s, output byte-identical. fwupd is 0.06 s, left serial.
  - find_failing_repos' second refresh: dropped. 13 index checks, about
    7 s, only after a transaction already failed on a source.
  - plan-dry-run's extra solve: dropped. About 1 s a solve (zypper lu,
    0.9 s); the saving needs the rootops change ONEUP-0329 rejects.
  - lr -u and snapshot-list read twice: dropped. lr -u is 0.02 s.
  - _STOP_WRAPPER's poll after zypper exits: dropped. At most 2 s once a
    run, sudo route only, and its text is the guard's (a re-grant).
  - BUSY_POLL_SECONDS: dropped. Only while waiting on another lock
    holder, and ONEUP-0329 §4.7 states 2 s.
  **Layman:** OneUp's updater does some of the same slow steps twice in one run, or one after another when they could overlap.
  Kind: perf.
  Source: review-code-perf-2026-11-10.

- 🚫 [ONEUP-0414] **The system service polls its jobs every 20 ms instead of being woken.**
  Split from ONEUP-0386 (2026-11-15); still present at HEAD.
  server.py's loop ticks every 20 ms while a Read is parked, and
  jobs.py opens, seeks, reads and closes the job file on each tick. A
  wake from _job_ended, or inotify, replaces the tick. Design: the
  pull model is ONEUP-0249 §4.3's and INV-5's, so the spec changes
  with it. Measure the service's CPU during a long job first.
  Measured 2026-12-02, at HEAD 75b45eb: the real Service loop driven
  for 20 s against a quiet `sleep` job. With a Read parked (the case
  during a run) it ticked 992 times and used 106 ms of CPU, 0.53% of
  one core (about 106 us a tick); with none parked, 80 ticks, 0.02%.
  A job's end already wakes the loop through `_post`; only new output
  is polled, and the window needs liveness within seconds, not 20 ms.
  Dropped by the user 2026-12-02: a wake (inotify in the root service,
  plus a change to ONEUP-0249 §4.3) is not worth half a percent of a
  core.
  **Layman:** OneUp's background helper checks for news fifty times a second while a job runs, instead of being told.
  Kind: perf.
  Source: review-code-perf-2026-11-10.

- ✅ [ONEUP-0415] **The window does slow work on its own thread: rpm queries, a cache walk, font measuring, refits.**
  Split from ONEUP-0386 (2026-11-15); rows still present at HEAD,
  none measured yet.
  - details_dialog.py runs rpm (changelog) and flatpak list on the
    GUI thread, each with a 5 s timeout. Design: the comment beside it
    orders it before zypper; tests record _run.
  - package_details.py find_download walks the whole package cache
    with a ** glob; the len(hits)==1 rule must hold.
  - package_views.py rebuilds fonts and measures every state word on
    each card paint; a cache must reset on a text-size or language change.
  - window.py _fit_minimum walks every widget, three times a theme
    change; ONEUP-0361 needs its cache clear.
  - app_update.py copies a self-update download whole, and
    self_update.signed_message copies it again. Security-relevant:
    the signature covers those exact bytes (ONEUP-0112 INV-6).
  - app_update.py sends no If-None-Match on the release list; needs a
    stored ETag and 304 handling.
  Measured small and closed with 0386: the log prune (9.4 ms a run),
  the second copy's theme apply (24 ms), the log pane's growth (cleared
  every run), install_kind per marker (part of ONEUP-0412).
  Shipped 2026-12-02 (b6a7b3a). Measured first. Fixed: the baseline rpm
  (0.4 s over 1,000 names) and flatpak list (1.5 s cold) now run on a
  worker thread. Measured small, left alone: card font setup ~2 ms a
  redraw, _fit_minimum 1 ms per call against a 120 ms theme change,
  find_download 3 ms over 3,000 cached rpms. The two self-update rows
  moved to ONEUP-0461.
  **Layman:** A few window actions make OneUp pause briefly while it does work that could happen in the background or be remembered.
  Kind: perf.
  Source: review-code-perf-2026-11-10.

- 🚫 [ONEUP-0416] **Turning passwordless off, or re-granting it, skips the password check and then runs a root rm the rule does not grant.**
  review-code 2026-11-15, lane 01 HIGH (calibrated HIGH, security.md
  §5.5 consent). actions.py revoke_auth calls privilege.sudo_init(),
  which returns early when actions.auth_current() is true
  (privilege.py `if actions.auth_current(): return`, verified), then runs
  `sudo rm -f` on the drop-in and guards. rm is not in auth_cmnds
  (verified), and with no box prompt _REASK_WITH_BOX stays off, so from
  the window the rm has no way to ask. grant_auth has the same flaw when
  it re-grants. Lane file:
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/lane-01-engine-run-core.md.
  Open: whether sudo falls back to askpass here (unsettled read-only;
  measure on the VM).
  Dismissed 2026-11-15 by close-findings: the skip is real, the harm is not.
  sudo_init does return early on auth_current, and rm is not in
  auth_cmnds. But privilege.sudo() calls install_environment() on every
  call, which exports SUDO_ASKPASS, and sudo runs the askpass helper
  when there is no terminal even without -A. Measured on the host:
  `setsid -w env SUDO_ASKPASS=/bin/false sudo -k true </dev/null` says
  "no password was provided" (the helper ran); with SUDO_ASKPASS unset
  it says "a terminal is required". man sudo, ENVIRONMENT, agrees. So
  revoke and grant still ask, through the box, and consent can be
  withdrawn. What remains is the box's wording, filed as its own item.
  Correction 2026-11-23 (VM, sudo 1.9.17p2): the dismissal holds only
  while DISPLAY is set. With DISPLAY unset, sudo without -A says 'a
  terminal is required' and the revoke fails. Fixed as ONEUP-0452.
  **Layman:** Switching off OneUp's password-free updates may fail from the window, because a step it needs is not covered by the password-free rule.
  Kind: security.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0417] **The Bash fallback's --grant-auth still names binaries found through the user's PATH.**
  review-code 2026-11-15, lane 12 HIGH, calibrated HIGH -> MEDIUM
  (terminal only, frozen fallback). update_system.sh `zypper=$(command -v
  zypper)` and the lines after it build the drop-in and the guard text
  from PATH: ONEUP-0408's defect, in the Bash copy. A run from a terminal
  meets it, so the frozen-fallback rule allows the fix (CLAUDE.md §4).
  Fix as 0408 did: resolve in /usr/sbin:/usr/bin:/sbin:/bin. security.md
  §5.2 then drops its note that the two engines resolve differently.
  Shipped 2026-11-15 in f50a757. update_system.sh resolves the rule's
  and the guard's binaries through a new system_which
  (/usr/sbin:/usr/bin:/sbin:/bin), as 0408 did for Python. New engine
  scenario red against the old script, green with the fix; local-CI
  green. security.md §5.2 now says both engines resolve the same way.
  **Layman:** The old backup update script can still give password-free rights to a program in your own folders.
  Kind: security.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0418] **While Update waits for the size preview, a second tick can start a second engine, and a failed go-ahead write leaves Update dead.**
  review-code 2026-11-15, lane 05, two MEDIUM. run.py: the hold-wait
  tick runs again while its own QMessageBox.warning is open (re-entrant;
  `win._go_write_failed = False`), so the fallback can _launch twice.
  And after a failed go.request write the fallback _launch is refused by
  the second-engine guard while the preview runs, so Update does nothing
  (INV-7). Not the settled no-ceiling question (ONEUP-0044 impl-0403):
  both are new claims. Lane file: lane-05-gui-run-driver.md in
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  Shipped 2026-11-16 in e48a17e. Both findings verified against
  run.py and fixed. The tick stops its timer before adopting and
  restarts it only while still waiting, so the error box's event loop
  no longer re-runs it. The fallback launch passes _launch's guard
  (beside_hold) when the hold is ours and cannot be adopted; the guard
  still holds while the size is being worked out. ONEUP-0044 §4.5 and
  INV-1 name the exception (a second prompt, only on an unwritable
  state folder). Four gui-smoke checks, red on the old code; each part
  of the fix, removed in a copy, fails one.
  **Layman:** In rare cases the Update button can start two updates at once, or stop responding after a disk error.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0419] **Environment values reach root commands and tight loops unchecked.**
  review-code 2026-11-15, theme (a), four lanes independently:
  - actions.py GUARD_FILE/AUTH_FILE from ONEUP_GUARD_FILE and
    ONEUP_AUTH_FILE land in the NOPASSWD rule (lane 01, MEDIUM; §5 is
    outside the trusted-environment exclusion).
  - update_system.sh GUARD_FILE (lane 12).
  - steps.py: ONEUP_STOP_POLL_SECONDS goes raw into the root sleep on the
    sudo route; the service route parses it (lane 02; readability lead
    confirmed this).
  - update_system.sh STOP_POLL_SECONDS (lane 12).
  - privilege.py: a keep-alive interval of 0 busy-loops; a bad
    BUSY_WAIT raises at import (privilege.py, rootops.py; lane 03).
  Lane files in /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  Shipped 2026-11-16 in 3cd3d8d. All six verified and fixed. A grant
  refuses a live drop-in (under /etc or /usr/etc) naming a guard outside
  the two system paths, in both engines. Stop poll, keep-alive and busy
  wait go through privilege.env_seconds (positive and finite, else the
  default); the Bash fallback's positive_seconds covers its keep-alive
  and stop poll; CHECK_DRY_RUN_SECONDS takes whole seconds above zero.
  The guard's text is unchanged (a re-grant). security.md §5.7 holds the
  rule. Tests in both engines, red before the fix.
  **Layman:** Some settings OneUp reads at start are used without checking them, in places where a bad value matters.
  Kind: security.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0420] **A failed query reads as "nothing there", and the run goes on as if it succeeded.**
  review-code 2026-11-15, theme (b), five lanes independently:
  - steps.py multiversion guard fails open: rpm's exit status is
    discarded (lane 02, MEDIUM, verified).
  - package_details.py: an rpm failure shows as "no change notes"
    (lane 09, MEDIUM).
  - repos.py, rollback.py: a pkexec CrashExit reads as applied (lane 08).
  - release.sh: an unchecked cp still reports OBS success (lane 13,
    MEDIUM).
  - steps.py: a changed zypper table reads as "nothing to remove"
    (lane 02).
  Lane files in /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  Shipped 2026-11-16 in 1cf58a0. All five fixed: the multiversion guard
  fails closed in both engines (new hint orphans-versions-unknown); a
  zypper table without its ---+ line is unreadable; a failed rpm shows
  "could not read" (ONEUP-0260 4.3, 6 amended); repos and rollback read
  Qt's exit status; release.sh checks its copy into the OBS checkout.
  Measured: Qt reports a crashed child's signal number, never 0, so
  "reads as applied" did not occur; rollback's codes 3 and 4 were the
  live part. Not changed: the frozen Bash fallback's awk table parse.
  **Layman:** When a check OneUp relies on fails, it sometimes carries on as though the answer were "none".
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0421] **A --skip-repo source that fails to switch off is skipped silently in both engines.**
  review-code 2026-11-15, theme (c): steps.py's skip_repos loop ignores
  disable_repo's False (lane 02, MEDIUM) and update_system.sh does the
  same (lane 12, with its cleanup re-enable). The run then fails on the
  source the user asked to skip, with no line saying why.
  Shipped 2026-11-16 in ef3a9f1 and e4fa081. Both engines: a --skip-repo
  source that will not switch off ends the step before the refresh,
  names the source in the log, and (Python) sends the new hint
  repo-skip-failed. Not changed: the auto-skip path still retries after a
  partly failed disable; it now logs each failure.
  **Layman:** If OneUp cannot pause a broken software source you asked it to skip, it does not say so.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0422] **Failure patterns matched against the whole transaction log also match package names.**
  review-code 2026-11-15, theme (d): steps.py's error patterns
  (`No space left|...|conflict`, `...|metadata|...|Curl|...`,
  `Timeo...`), repos.py's and the Bash kernel reboot reason in
  update_system.sh are searched across lines that include package names
  (lanes 02 and 12). The lane says the spec is also at fault, so the
  spec's patterns change with the code. Lane files in
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  Shipped 2026-11-16 in 00243ff. The failure patterns read the log with
  package names taken out (parsers.without_package_names; Python engine),
  shapes measured in real run logs. The reboot reason reads only what rpm
  installed, and kernel-default-devel is not a kernel (both engines).
  ONEUP-0025 and ONEUP-0094 4.1 amended. Not changed: the Bash fallback's
  own failure patterns.
  **Layman:** OneUp can misread an update's log when a package's name happens to contain a word like "metadata" or "timeout".
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0423] **A full or unwritable disk breaks log and state writes before the run can say why; replaced files skip fsync.**
  review-code 2026-11-15, themes (e) and (g):
  - runstate.py opens the log unguarded before any marker (lane 01).
  - proc.py opens its log after the root zypper has started (lane 03,
    order verified).
  - steps.py (lane 02).
  - server.py's paused-sources write (ONEUP-0406's) and paths.py's
    write_whole replace with no fsync (lanes 04 and 08).
  Lane files in /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  Shipped 2026-11-16 in a9ce75b. Unopenable run and transaction logs no
  longer raise; a fault reading a line drains the pipe. Measured: the
  risk was a hang once zypper filled the unread pipe, not SIGPIPE.
  mkstemp failures fail the step or skip the snapshot. write_whole and
  the paused-sources record fsync. Not locked by a test: the fsync calls
  and the snapshot guard.
  **Layman:** On a full disk, OneUp can fail before it shows any message, and two small files might not survive a power cut.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0424] **Some calls have no time limit or no Stop check: OpenSession, the service's captured runs, a refresh loop.**
  review-code 2026-11-15, theme (f):
  - service_client.py OpenSession, non-interactive, has no timeout
    (lane 03, MEDIUM).
  - jobs.py run_captured on the service's main loop has no timeout
    (lane 04, MEDIUM).
  - repos.py (lane 02).
  - update_system.sh's per-repo probe (lane 12, MEDIUM).
  The readability review's lead on server.py's CanUpdate threads, which
  are unbounded and uncounted, belongs here too. Lane files in
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  Shipped 2026-11-16 in e949dbb. Non-interactive OpenSession bounded;
  the service's captured runs bounded (60 s); the repo probe hears Stop
  in both engines and no retry follows a Stop; CanUpdate capped at 16
  checks at once (Busy past it). The window showing the probe is queued
  as its own item.
  **Layman:** A few of OneUp's waits could hang for a long time if another program stops answering.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0425] **Engine findings from the 2026-11-15 review not in a theme.**
  review-code 2026-11-15, lanes 01-03 (engine). MEDIUM:
  - runstate.py: the go.request freshness test is strictly newer than
    the hold stamp, so a same-second write is refused.
  - proc.py: the TimeoutExpired branch's kill_group and wait.
  - pkgsizes.py: the byte pattern's g.decode() raises on non-UTF-8
    bytes, and ElementTree would have read them (new with ONEUP-0386,
    276e0a8).
  Plus the LOW rows in lane-01/02/03 files at
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/
  (9, 5 and 7). Verify each against HEAD before fixing.
  Shipped 2026-11-18 in 7a17c4b by close-findings: 18 findings, 14
  fixed (6 with new tests, red first), 2 queued as ONEUP-0445 (partial
  snapshot cleanup) and ONEUP-0446 (counts after exit 103), 3 dismissed:
  two holds at once need two windows (the root is ONEUP-0427's app.py
  race); a temp file left by a kill inside a microsecond window; and
  stream_filtered's watchdog, which no caller arms. ONEUP-0044 and
  ONEUP-0108 amended (impl-0425 rows); security.md 3.1, coding.md 7 and
  marker-protocol 4.8 and 8 follow the code. local-CI green.
  **Layman:** Smaller problems in OneUp's updater engine found by the code review.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0426] **System service findings from the 2026-11-15 review not in a theme.**
  review-code 2026-11-15, lane 04. MEDIUM:
  - server.py _retry_reenables skips an alias a live session holds,
    which may drop it for good.
  - server.py main builds Service() (which clears stale job files)
    before RequestName, so a second instance can clear the first's live
    job files.
  Plus 12 LOW rows in lane-04-system-service.md at
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  Shipped 2026-11-18 in 9429273 by close-findings: 13 findings, 9
  fixed (6 new service checks, red first), 2 already fixed (the
  CanUpdate cap by ONEUP-0424, the record's fsync by ONEUP-0423), 2
  queued as ONEUP-0447 (a call caught by the idle exit) and ONEUP-0448
  (root stderr in the journal, a document conflict), 1 dismissed (the
  audit line's length: journald splits it and keeps every byte).
  ONEUP-0249 4.3, 4.5 and 4.9 amended (impl-0426). local-CI green.
  **Layman:** Smaller problems in OneUp's background helper found by the code review.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0427] **Window findings from the 2026-11-15 review not in a theme.**
  review-code 2026-11-15, lanes 05, 06 and 08-11. MEDIUM:
  - run.py release_engine and a held preview.
  - app.py builds Updater() before _arm_single_instance, so two copies
    at login each build a window.
  - tray.py stale-socket recovery; a listen() failing for another
    reason exits with no window and no message (the readability review
    found it too).
  - autostart.py: an old passwordless answer can cancel a newer
    auto-update enable.
  - auth.py _stand_down_autoupdate (changed by ONEUP-0403).
  - repos.py removerepo by number: zypper accepts a number (verified
    `zypper lr 1`), so an alias spelled like a number may hit the wrong
    repository.
  - details_dialog.py baseline timer.
  - theme.py switch focus derivation.
  - banners.py: the services restart accepts systemd-reboot.service
    (calibrated MEDIUM; a Yes/No box guards it).
  - placement.py, two rows.
  - i18n.py.
  Plus the LOW rows in each lane file at
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  2026-11-18: verified against f540e79, not yet fixed. Of 44
  findings, 5 were already fixed (two by ONEUP-0418, two by ONEUP-0420,
  one by ONEUP-0423), 06-L4 shipped with ONEUP-0431, 3 need a live
  desktop (08-M3, 11-M2, 11-M3), and 10-M1 is a design decision for the
  user (ONEUP-0076 4.2). Verdicts and the per-subject plan:
  /mnt/Emulators/.claude/Scratchpad/OneUp/close-0427/. Close one subject
  (lane) per run.
  2026-11-18: lane 05 (run driver) closed in 19661f2 — 05-M3 and
  05-L1..L4 fixed, each with a gui-smoke check seen red; 05-M1/M2
  already fixed by ONEUP-0418. 05-L1 decided by the engine's own summary,
  which prints the reboot advice after a stop: the window now shows the
  restart banners on a stopped run too. Lanes 06, 08, 09, 10, 11 remain.
  2026-11-18, user decision on 10-M1: the white knob and mark are what
  identify a focused switch and its state in the dark themes. No code
  change; lane 10's run records this in ONEUP-0076 §4.2's switch row.
  2026-11-18: lane 06 (window shell) closed. 06-M1..M3: the socket is
  now claimed before the window is built (app._build_window), under a
  lock beside the socket file, and a failure other than a live owner
  runs without the guard and says so on stderr. 06-L1, L2, L3 fixed.
  Each has a gui-smoke check seen red on a copy with that part undone.
  06-L5/L6: ONEUP-0018 §2, §7, §8 and ONEUP-0034 rule 2 and INV-8
  corrected. 06-L4 shipped with ONEUP-0431. The lane's three open
  questions (Wayland activation token, the tray's couldn't-check icon,
  notification markup) went to the user. Lanes 08, 09, 10, 11 remain.
  2026-11-18: lane 08 (settings) closed in c5de709. 08-M1: the
  automatic-updates enable latch is set only after consent, and a probe
  answer arriving while a grant or revoke runs is discarded. 08-M2: with
  no answer from systemctl, the timer's unit file decides. 08-M3: the
  repository editor refuses an all-digit alias; the skip-repo route's
  same gap is ONEUP-0449. 08-L1, L2, L4, L5, L6, L9, L10, L11 fixed;
  L3, L8 were already fixed (ONEUP-0420, ONEUP-0423). 08-L7 is a scope
  decision, queued as ONEUP-0450. Each fix has a gui-smoke check seen
  red on the unfixed tree. ONEUP-0092 §4.7's self-contradiction (the
  lane's open question) corrected. Lanes 09, 10, 11 remain.
  2026-11-18: lane 09 (packages) closed in fc6da09. 09-M2: the
  details timer restarts only when a step gains a package, as ONEUP-0260
  §4.2 says. 09-L1..L7 fixed (date overflow, plural counts, legend
  disambiguation, hatched dot, empty CHECK_ITEM fields, one live
  LC_ALL=C environment, a reason on a bare except). 09-M1 was already
  fixed by ONEUP-0420. Each behavioural fix has a gui-smoke check seen
  red. Lanes 10 and 11 remain.
  2026-11-20, for lane 11 (11-M2, 11-M3): claude-config relayed DeFragR's
  measurement (KWin 6.8, 2026-11-19). Scripting.start only queues the
  script; unloading it and deleting its file straight after lost about 1
  run in 4, which is what placement.run_kwin_script does. DeFragR keeps
  the script loaded and its file in place until its journal answer
  arrives, or about 3 s for a move; a move one tick after the first
  Expose was undone by KWin's own placement, and 300 ms held. Not
  measured on OneUp: repeat-run it before changing it. See
  ~/.claude/docs/kde-wayland-window-placement.md and DeFragR's
  src/app/ui/Placement.cpp.
  2026-11-20: lane 10 (theme) closed in ad3b8ba. 10-L1: the gradient
  focus fraction is tested on the pixels Qt paints (a random gradient
  painted at 2.99:1 before); no shipped fill moves. 10-L3: an underivable
  fallback theme keeps the installed sheet. 10-L4: a stored text size not
  on offer applies Normal. 10-L2: SymbolButton documented as card-only.
  10-M1 dismissed on the user's decision of 2026-11-18, recorded in
  ONEUP-0076 §4.2 with the measurement (dark themes 1.31 to 1.86:1 on the
  row). L1, L3 and L4 each have a gui-smoke check seen red. Queued from
  the sweep: ONEUP-0451. Lane 11 remains.
  2026-11-20: lane 11 (presentation) closed in fed3b9f; every lane is
  now closed. 11-M1: Restart services restarts only units systemd reports
  running; systemd-reboot, systemd-poweroff and rescue passed the name
  check before. 11-M2, M3, L5 measured in a private KWin 6.8.3: a refused
  script load answered int32 -1 with exit 0; 293 of 300 back-to-back
  scripts ran; the window came back at its saved position 0 times in 10.
  Now each script has its own name and stays loaded 3 s or until its
  answer is read, placement waits 300 ms after the first Expose, and the
  same probes give 300 of 300 and 10 in 10. A OneUp killed within those
  3 s leaves one small script file in /tmp. 11-M4: the two catalogues
  must be one language. 11-L1..L4, L6 fixed. 15 gui-smoke checks seen
  red. Lane 06's question answered: aliases reach notification bodies
  unescaped, but the engine records only aliases of letters, digits and
  :@._+-, so no markup can arrive.
  **Layman:** Smaller problems in OneUp's window found by the code review.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0428] **Self-update findings from the 2026-11-15 review.**
  review-code 2026-11-15, lane 07. MEDIUM:
  - update_dialog.py _NotesBrowser.loadResource passes every
    non-image resource to the base class (a stylesheet? the Qt Markdown
    claim was inconclusive offscreen; route: write-test).
  - app_update.py: an AppImage release missing its .sig is offered
    anyway, or not, as the two branches disagree.
  Plus 5 LOW rows in lane-07-self-update.md. The double copy of the
  download is ONEUP-0415's.
  Shipped 2026-11-21 in 3ecea8f. Fixed: M2 (a manual AppImage check now
  names a newer unsigned release instead of saying latest; ONEUP-0112
  §4.3), L1 (the signer uses X.Y.Z), L2 (a too-long version part is
  None; INV-2), L3 (UnsupportedAlgorithm fails closed), L5 (a failed
  key write leaves no file). Dismissed: M1, measured offscreen on Qt
  6.12.0: setMarkdown requests no stylesheet with or without HTML, and
  since ONEUP-0437 none is parsed; the INFO row, not a defect. The
  double copy stays with ONEUP-0415.
  **Layman:** Smaller problems in how OneUp updates itself, found by the code review.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0429] **Bash fallback findings from the 2026-11-15 review that a terminal run meets.**
  review-code 2026-11-15, lane 12. The fallback is fixed only where a
  terminal run meets a defect (CLAUDE.md §4), so triage each first.
  MEDIUM:
  - update_system.sh: neither root wrapper (inline or installed guard)
    forwards a signal to the backgrounded zypper.
  - `fwupdmgr update -y` may answer the restart prompt yes; fwupdmgr
    has --no-reboot-check (verified in --help), which the Python engine
    passes.
  - the per-repo probe and the skip-repo cleanup are in ONEUP-0424 and
    ONEUP-0421.
  Plus 9 LOW rows in lane-12-bash-fallback-engine.md.
  Closed 2026-11-21. Seven fixed, each red then green: the four download
  wrappers trap INT/TERM/HUP and reap zypper (guard text changed: a
  re-grant, CHANGELOG says so); Bash fwupdmgr --no-reboot-check; snapper
  create id validated in both engines; Bash pending-reboot reason
  (mirrors ONEUP-0425); both engines say so when run.state cannot be
  written; Bash removes hold.state on a signal; Bash rewrites | in
  Flatpak CHECK_ITEM. Six already fixed by ONEUP-0408/0417, 0419, 0421,
  0422, 0424 and the positive_seconds check. Three dismissed:
  marker-protocol §7 drift (documented), grep-only coverage note, --size
  failure with no DONE (§4.9 owes DONE only to a followed run or the
  timer).
  **Layman:** Problems in the old backup update script that someone running it by hand could hit.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0430] **Release tooling findings from the 2026-11-15 review.**
  review-code 2026-11-15, lane 13. MEDIUM:
  - release.sh: the OBS cp is unchecked (in ONEUP-0420).
  - release.yml never checks the tag against APP_VERSION.
  - release.yml grants contents: write workflow-wide (zizmor would
    catch it; zizmor is not in local-CI).
  Plus 11 LOW rows in lane-13-release-tooling.md at
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-code-2026-11-15/.
  Shipped 2026-11-25 in e77ff61. Both MEDIUMs: the OBS cp was already
  fixed by ONEUP-0420; release.yml now checks the tag against
  APP_VERSION. All 11 LOWs fixed: release.yml split into a read-only
  build job and a publish job that alone can write; leading zeros
  refused; workflow.md §6 table completed; lockstep needs the v;
  release.sh keeps gh/osc errors and checks mktemp; pre-push seam
  ignored in a real checkout; bump.py cleans its temp file; inspect-rpm
  refuses patterns and non-files; pip installs by hash (new
  hash-requirements.py); scratch off /tmp. Not yet run for real: the new
  release.yml runs first at the next tag.
  **Layman:** Smaller problems in the scripts that publish OneUp releases.
  Kind: review-fix.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0431] **Two checks the code review found missing from local CI: vulture for unused names, zizmor for workflows.**
  review-code and review-readability 2026-11-15, Tool gaps. Real
  gaps: oneup/gui/steps.py DETAIL_NAMES has no reader (vulture), and
  release.yml's workflow-wide contents: write (zizmor). Not gaps: the
  ruff BLE001/S110 tags, which do not fire on those shapes. Decide
  whether local-CI runs vulture and zizmor, then drop DETAIL_NAMES.
  2026-11-18: DETAIL_NAMES dropped in f84ca05. Measured for the
  decision: vulture at its default confidence reports 49 names, nearly
  all Qt overrides and properties (paint, rowCount, QSS properties), so
  it needs a whitelist to gate; zizmor's default persona does not report
  release.yml's workflow-wide contents: write (only --persona=pedantic
  does), so as a default gate it would not have caught this one. Waiting
  on the user's decision.
  Decided by the user 2026-11-18: add zizmor to local-CI in its
  strictest mode (--persona=pedantic) over .github/workflows/, after
  ONEUP-0430 fixes release.yml's workflow-wide contents: write. No
  vulture: its Qt false alarms would cost more than it finds.
  Shipped 2026-11-25 in e77ff61. local-CI's Lint step runs zizmor
  --offline --persona=pedantic over .github/workflows/. Proved: green on
  the new release.yml, exit 14 on the old one.
  **Layman:** Two automatic checks would have caught problems the review had to find by hand.
  Kind: chore.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0432] **Two docstrings state the opposite of the code: service_client's only caller, and the tray icon rebuild.**
  review-readability 2026-11-15, the two HIGH, both premises confirmed:
  - oneup/engine/service_client.py module docstring says privilege is
    the only caller; steps.py and actions.py call it too.
  - oneup/gui/tray.py says apply_app_theme rebuilds the icon; app.py
    says it deliberately does not, and app.py and window.py call
    tray.refresh_icon themselves.
  Comment-only, one edit each.
  Shipped 2026-11-18 in 53df17f. Both re-verified: service_client now
  names all three callers and why two bypass privilege; tray's
  docstring says apply_app_theme leaves the tray alone and each
  re-theme path calls refresh_icon. Comment only.
  **Layman:** Two notes in OneUp's code describe it wrongly, which could lead someone changing it astray.
  Kind: doc-fix.
  Source: review-readability-2026-11-15.

- ✅ [ONEUP-0433] **Readability findings in the engine and the system service (2026-11-15).**
  review-readability 2026-11-15, lanes 01-04: MEDIUM and LOW rows,
  one line each with a premise mark, in message-1.md at
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-readability-2026-11-15/
  (full text in lanes/*.result). Examples: the guard's two paths typed
  by hand in several places, three copies of write-temp-then-rename,
  reason/why naming in _reboot_and_services, help text missing --hold
  and --emit-guard. Rows marked unchecked are verified before fixing.
  Closed 2026-11-25 (4251b46): 46 fixed, 10 dismissed, 0 queued. Real
  defect found: repos._ON lacked "+", so enabled=always read as off and
  skip-repo did nothing on it (zypper measured). Dismissed: already
  fixed by ONEUP-0419/0425/0432; E302 already clean; INV-n
  comment_claims rows are tool misreads. Ledger: scratch
  close-findings-2026-11-25/ledger-engine.md.
  **Layman:** Places in OneUp's engine where someone changing the code could easily go wrong.
  Kind: refactor.
  Source: review-readability-2026-11-15.

- ✅ [ONEUP-0434] **Readability findings in the window (2026-11-15).**
  review-readability 2026-11-15, lanes 05, 06 and 08-11: MEDIUM and
  LOW rows in message-1.md at
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-readability-2026-11-15/
  (full text in lanes/*.result). Includes private members used across
  modules (markers._format_size, banners._show_warning,
  tray._apply_tray_total and others; a tool-gap tag). Rows marked
  unchecked are verified before fixing.
  Closed 2026-11-25 in two subject runs (afa21b1 run/shell/settings,
  61aaa41 views/theme/layouts) and a cross-subject pass (2f447b0). Fixed
  nearly every live row: 13 private names made public across code, tests
  and specs; one button strip, notify helper, intent sender,
  write_whole, step-title and size sentences each; settings and
  on_finished split. Dismissed with reasons: rows fixed by
  ONEUP-0427/0431/0432, frozen palette dedup, theme/contrast circular
  import, flat marker dispatch. Merged local-CI green: gui-smoke 1351/0.
  Not named by the review: about 30 more _-prefixed names still cross
  modules in oneup/gui. Ledgers: scratch close-findings-2026-11-25/.
  **Layman:** Places in OneUp's window code where someone changing it could easily go wrong.
  Kind: refactor.
  Source: review-readability-2026-11-15.

- ✅ [ONEUP-0435] **Readability findings in self-update, release tooling and the Bash fallback (2026-11-15).**
  review-readability 2026-11-15, lanes 07, 12 and 13: rows in
  message-1.md at
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-readability-2026-11-15/.
  Lane 12's rows are refactors of the frozen fallback; per CLAUDE.md §4
  only what a terminal run meets is fixed, and the rest is dropped with
  that reason.
  Closed 2026-11-25 (547398d): about 20 fixed, 10 dismissed, 0 queued.
  Dismissed: sign-release v-prefix, mktemp and --sign-only leads (fixed
  by ONEUP-0430); release.yml's three exit-77 blocks (a shared script
  would add a file to the job holding the publish token); Bash-fallback
  refactors (frozen, CLAUDE.md §4). update_system.sh --help now lists
  --hold and --emit-guard as internal.
  **Layman:** Places in OneUp's release scripts and old backup script where someone changing them could go wrong.
  Kind: refactor.
  Source: review-readability-2026-11-15.

- ✅ [ONEUP-0436] **Correctness leads from the 2026-11-15 readability review, most unchecked.**
  review-readability 2026-11-15, synthesis part 3: 33 leads, two
  confirmed (the STOP_POLL raw argv, now in ONEUP-0419; DETAIL_NAMES,
  in the tool-gap item). The rest are unchecked. Among them: actions.py
  _spill leaving the sudoers temp file on a second OSError;
  privilege.py _service_root dropping flags on fallback;
  sign-release.py signing a v-prefixed version that every installed copy
  refuses; release.sh `cd ""` when mktemp fails; banners.py's "exit code
  -1" for a reboot that could not start. Full list:
  message-2-synthesis.md at
  /mnt/Emulators/.claude/Scratchpad/OneUp/reviews/review-readability-2026-11-15/.
  Verify each, then fix or drop it with the reason.
  Closed 2026-11-25 with the three subject runs. Fixed: run.state
  recorded unknown step keys; privilege._service_root dropped sudo flags
  on fallback; four runners returned -N not 128+N; the service could
  exit idle with a CanUpdate answer pending; the AppImage re-hashed the
  engine on every check; diagnostics scrubbed the tester's own login;
  banners said "exit code -1" for a reboot that could not start;
  kwin_recenter did not clamp; a translation dropping the info mark lost
  the drawn mark; an untranslated X of Y figure; theme fallback console
  line. Dismissed with reasons in the ledgers (already fixed by
  ONEUP-0419/0425/0427/0430/0432, harmless, or by design).
  **Layman:** Possible bugs the readability review noticed in passing, still to be confirmed.
  Kind: review-fix.
  Source: review-readability-2026-11-15.

- ✅ [ONEUP-0437] **Release notes still render raw HTML from a GitHub release body, which ONEUP-0396's changelog line says no longer happens.**
  verify-delivery 2026-11-15, verified in source: update_dialog.py
  set_notes calls self.notes.setMarkdown(markdown), which passes HTML
  through; _NotesBrowser blocks images only. A probe fed a red span, an
  h1 and a link: the view held the colour and the link target (links do
  not open). CHANGELOG [Unreleased] ONEUP-0396 claims more than shipped.
  Recommended: render without HTML (strip tags, or a Markdown dialect
  with HTML off) and add a gui-smoke case for a span, an h1 and a link,
  rather than narrowing the changelog line.
  Shipped 2026-11-16 in 79041b1, as recommended: the notes render
  with MarkdownDialectGitHub | MarkdownNoHTML, through the document's
  setMarkdown (the browser's takes no features). HTML tags now show as
  typed; Markdown still renders. gui-smoke checks a span, an h1 and an
  <a>: red before, green after. ONEUP-0396's changelog line stands and
  now cites this item too.
  **Layman:** OneUp's "What's new" window can still show formatting from the release page that it promised to show as plain text.
  Kind: security.
  Source: verify-delivery-2026-11-15.

- ✅ [ONEUP-0438] **The README says OneUp can start at login; its switch says "Start at boot".**
  verify-delivery 2026-11-15: README.md "can also start at login";
  the Settings button reads "Start at boot: off". It is an autostart
  entry, so login is the true word: change the switch's wording (and
  its translations) or the README.
  Resolved (2026-12-02): shipped in 22442e0. The button now reads "Start
  at login: on/off", matching its tooltip, its Settings row and the
  README. No translation catalogs exist yet, so none needed changing.
  The internal name startboot_btn and the implemented ONEUP-0018 spec's
  "Start at boot" wording are left as they are.
  **Layman:** The instructions and the settings use different words for the same option.
  Kind: doc-fix.
  Source: verify-delivery-2026-11-15.

- ✅ [ONEUP-0439] **The service suite aborts with "Socket name too long" under a long TMPDIR.**
  verify-delivery 2026-11-15: tests/service-test.py makes its bus
  directory with tempfile.mkdtemp, under TMPDIR. The scratchpad path
  CLAUDE.md rule 17a asks for is long enough that dbus-daemon refuses
  the socket, and the suite prints "ABORTED after 0 checks" with a
  jeepney ValueError, which reads as a product failure. Use a short
  fixed parent for the socket, or say why in the abort.
  Shipped 2026-12-02: the private bus's socket now lives in its own
  mkdtemp folder under XDG_RUNTIME_DIR (else /tmp), removed by
  Rig.stop(); a dbus-daemon that prints no address now raises an
  error naming the socket path. Red: TMPDIR of 91 characters gave
  "ABORTED after 0 checks". Green: the same TMPDIR and the default
  both pass 146 of 146. No changelog entry: no user-visible change.
  **Layman:** One of OneUp's test suites fails for a reason that has nothing to do with OneUp when run from a long folder path.
  Kind: test.
  Source: verify-delivery-2026-11-15.

- ✅ [ONEUP-0440] **Before the next release, run the clean-VM kit for the promises no suite here can execute.**
  verify-delivery 2026-11-15 could not execute, without root, a real
  update or the service: ONEUP-0405, 0409, 0411 and 0392 on real sudo;
  the service route (ONEUP-0249, 0406, including a kill and restart);
  the AppImage self-update (ONEUP-0112, 0383); KDE Wayland placement
  (0246). Kit: /mnt/Games/oneup-vmtest/ (memory vm-test-kit). Also
  settle there whether sudo falls back to askpass on revoke
  (ONEUP-0416).
  Decided by the user 2026-11-18: run this kit, then release 2.1.0,
  which carries ONEUP-0443 (the 32-bit scriptlet failure). Not a 2.0.1:
  [Unreleased] holds ### Added (ONEUP-0112), and main is the only branch.
  Add to the run: an update whose transaction includes a 32-bit package
  with a scriptlet (glibc-32bit), on the service route.
  Run 2026-11-23, Live ISO 20261014, RPM built from main (with ONEUP-0452). All other packages locked so the update was small.
  PASS 32-bit on the service route (ONEUP-0443): glibc-32bit and glibc-gconv-modules-extra-32bit 2.44-3.1 to 4.1, system-commit status 0, no SIGSYS in the service journal.
  PASS service killed mid-run (ONEUP-0406): SIGKILL after repo-disable left broken-src off and recorded in /var/lib/oneup/paused-sources; the next start logged the restore and re-enabled it.
  PASS sudo engine SIGKILLed (ONEUP-0411): the next run said it switched broken-src back on.
  PASS timestamp_timeout=0 with no terminal (ONEUP-0405): 14 box prompts, no 'a terminal is required', all steps ok.
  PASS window position on KDE Wayland (ONEUP-0246): reopened at the saved 37,23; a window too tall to fit is clamped above the panel.
  NEW ONEUP-0416's open question: sudo uses askpass with no terminal only while DISPLAY is set. Filed and fixed as ONEUP-0452, checked in the VM.
  Not runnable here: ONEUP-0409 (unreachable by design, locked by a py_case). AppImage self-update (ONEUP-0112, 0383) needs a published newer release; check it against 2.1.0 once that is out.
  2026-11-23: 2.1.0 released (GitHub with a signed AppImage, OBS built).
  The host now runs 2.1.0 from OBS, and the allow-32bit.conf drop-in is
  removed (SystemCallArchitectures empty). Left: AppImage self-update
  (ONEUP-0112, 0383) in the VM, from a local build stamped older than
  2.1.0 against the real 2.1.0 release.
  2026-11-23, AppImage self-update in the clean VM (Live ISO 20261014, 8
  GB): a 2.0.99 AppImage built from main offered 2.1.0; What's new
  showed the notes; Update now replaced the file in ~/Applications (mode
  0755 kept), and its sha256 equals GitHub's 2.1.0 asset digest; OneUp
  relaunched itself as 2.1.0 with no banner. PASS ONEUP-0112. 'View
  release' no longer exists (ONEUP-0112 removed it, user decision
  2026-11-07), so ONEUP-0383 was checked through Open log file: it
  launched Okular, which crashed on the bundle's Qt plugin path. Filed
  and fixed as ONEUP-0453, re-checked in the VM: PASS. Also found
  ONEUP-0454 (notes opened at the bottom), fixed.
  **Layman:** Test the fixes that need a real computer update on a clean virtual machine before releasing.
  Kind: chore.
  Source: verify-delivery-2026-11-15.

- ✅ [ONEUP-0441] **Turning passwordless on or off asks for the password in a box that says it is for updating.**
  Found closing ONEUP-0416. With passwordless live, grant_auth and
  revoke_auth skip sudo_init's labelled validate (it returns on
  auth_current), so their first sudo call asks through the askpass
  fallback with SUDO_PROMPT: "...to continue updating". With
  passwordless off, sudo_init asks "...to install updates". Neither
  names the action. A fix needs a prompt of its own for grant and
  revoke, added to _PROMPT_MARKS so the askpass reaper still matches
  it (privilege.py), and wording per wording-and-translation.md.
  Not fixed now: it is wording, not a failure, and the label needs a
  decision on what it says.
  Fixed 2026-11-26: privilege.ask_as labels every prompt of a grant or
  revoke run, the validate and the rest: "...to turn Passwordless on." /
  "...off.". The text before %p is the same as the update prompts', so
  the askpass reaper already matches it. Regression: run-tests.sh's
  prompt-label scenario, seen red on HEAD.
  **Layman:** When you switch password-free updates off, the password box says OneUp wants it "to continue updating", which is not what you are doing.
  Kind: ux.
  Source: close-findings-2026-11-15 (from ONEUP-0416).

- ✅ [ONEUP-0442] **The window shows nothing while the engine tests which software source failed.**
  Split from ONEUP-0424 (lane 02, repos.py find_failing_repos). The
  probe refreshes each source under its budget with no REFRESH marker, so
  a slow source looks like a hang (engine trap: a slow server must never
  be indistinguishable from a hang). Not fixed there: a second REFRESH
  emitter is a marker-contract change (marker-protocol 4.4 names
  refresh_repos), and the window's REFRESH display after a failed
  transaction needs a design call. Needs: the wording, whether the probe
  reuses REFRESH or gets its own marker, and both suites.
  Decided by the user 2026-11-30: reuse the REFRESH marker. The probe emits
  the same REFRESH line refresh_repos does, per source it tests, so the
  window shows which source it is on; no new marker.
  Shipped 2026-11-30: find_failing_repos sends REFRESH per source;
  marker-protocol 4.4 names it. Engine check red before (chrome: 1),
  green after.
  **Layman:** After an update fails, OneUp can spend minutes testing each software source while the window looks frozen.
  Kind: ux.
  Source: review-code-2026-11-15.

- ✅ [ONEUP-0443] **An update with a 32-bit package fails on the service route: the unit's SystemCallArchitectures=native kills its scriptlet.**
  The user's update of 2026-11-18 (log 2026-11-18_085021, service route,
  OneUp 2.0.0 from OBS) aborted at 14/611: glibc-32bit's %post and
  glibc-gconv-modules-extra-32bit's %preun run /usr/sbin/iconvconfig-32,
  which died "Bad system call", exit 159 (128+SIGSYS). Measured the same
  day: systemd-run --user -p SystemCallArchitectures=native
  /usr/sbin/iconvconfig-32 --version ends status=31/SYS; with no property,
  or with LockPersonality=yes alone, it prints its version. Fix: drop
  the directive from data/oneup-service.service and ONEUP-0249 §4.8 (the
  §4.12 rule: a directive stays only if a real update passes under it);
  tests/run-tests.sh checks it stays out. Installed copies keep failing
  until they get the new unit.
  Shipped 2026-11-18: the unit and §4.8 drop the directive; INV-13's
  scenario in tests/run-tests.sh checks it stays out (red against the
  old unit, green after). A host gets it only from a new package.
  2026-11-18, the user's own host only: a drop-in,
  /etc/systemd/system/oneup-service.service.d/allow-32bit.conf, sets
  SystemCallArchitectures= (empty) until 2.1.0 is installed. Delete it
  then; systemctl show reported the property empty after daemon-reload.
  **Layman:** An update that included 32-bit parts of the system stopped part-way, because OneUp's background helper was not allowed to run 32-bit programs.
  Kind: fix.
  Source: user-report-2026-11-18.

- ✅ [ONEUP-0444] **A retried update whose packages are all already downloaded wrongly says OneUp couldn't follow the progress.**
  The user's run of 2026-11-18 (log 2026-11-18_090336, the retry after
  ONEUP-0443's failure) installed 594 packages and showed the
  progress-unrecognised hint. proc.py sets PROGRESS_SEEN from the
  download pass only, counting Retrieving: and Preloading: lines; every
  package was cached, so that pass printed 1188 "In cache ... (n/m)"
  lines and none of the counted kind (measured in the log). The commit
  pass's "(n/598) Installing:" lines were recognised but are not
  counted. Fix: count a cached package as a recognised download line,
  keeping the canary able to catch a renamed Retrieving: line when only
  some packages were cached. The ONEUP-0046 canary's test needs an
  all-cached scenario, red first.
  Fixed in 0135c3e: In cache lines count as recognised when they cover
  every package of the download pass; two engine scenarios (all cached,
  red first; partly cached with a renamed fetch line, the guard).
  **Layman:** After a failed update is run again, OneUp shows a warning asking you to report a problem that is not there.
  Kind: fix.
  Source: user-report-2026-11-18.

- ✅ [ONEUP-0445] **Thinning restore points hides a failed snapper cleanup when the other one removed some.**
  review-code 2026-11-15, lane 01 LOW, verified 2026-11-18 against
  7a17c4b. actions.py thin_snapshots: when snapper's number cleanup
  fails and its timeline cleanup removes snapshots (or the reverse),
  the before > after branch reports thinned and exit 0, and the
  failure is never mentioned. Not fixed now: it needs wording for a
  partial cleanup and a decision on the exit code the window's
  _on_thin_finished reads.
  Shipped 2026-11-30. A partial cleanup still reports the count removed, adds
  the snapper-cleanup-partial hint and exits 1. The window shows that hint
  as its one box and keeps the banner up for a retry. Engine and window
  tests seen red at HEAD, green with the fix.
  **Layman:** If one of the two ways OneUp tidies old restore points fails, it does not say so when the other one worked.
  Kind: review-fix.
  Source: close-findings-2026-11-18 (from ONEUP-0425).

- ✅ [ONEUP-0446] **After zypper restarts itself mid-update, the count of updated packages can be off.**
  review-code 2026-11-15, lane 02 LOW, verified 2026-11-18 against
  7a17c4b. steps.py _success takes the last "N packages to upgrade"
  and the last "N new" separately, so after an exit-103 rerun the two
  can come from different plans, and packages the first, self-updating
  commit installed are left out. Not fixed now: designing it needs a
  real exit-103 transaction log, and none of this machine's run logs
  holds one (searched 2026-11-18).
  Shipped 2026-11-30 in 0706a04. Measured in Leap 15.6 and 16.0
  containers with update-stack patches pending: `zypper update`
  (OneUp's Leap command) installed everything in one pass and exited
  0; only `zypper patch` exited 103 (3 packages, then 5). So the
  exit-103 path is a guard today. Its count now adds the last plan
  before the rerun to the rerun's own. Scenario modelled on the real
  patch log, seen red then green. Know-how:
  zypper-exit-103-only-from-patch.
  **Layman:** When an update has to restart OneUp's package manager part-way, the number of updated packages shown can be slightly wrong.
  Kind: review-fix.
  Source: close-findings-2026-11-18 (from ONEUP-0425).

- ✅ [ONEUP-0447] **A call that reaches the system service as it exits for being idle is never answered.**
  review-code 2026-11-15, lane 04 LOW, verified 2026-11-18 against
  9429273. server.py serve() returns on idle, and main's finally
  releases the bus name without draining the event queue, so a method
  call queued in between gets no reply; the client waits out its own
  time limit. Not fixed now: it needs a decision on what such a caller
  is told (an error that makes the engine ask again, or serving it).
  Fixed 2026-11-30: decided to serve the late call. On idle the service
  releases its name, then drains the queue; a method call found there
  takes the name back (RequestName, do-not-queue) and is served, and the
  service stays up. If the name was taken meanwhile, each late call gets
  org.freedesktop.DBus.Error.NoServer, which the engine reads as
  unreachable (§4.7). Spec §4.8 amended; tests/service-test.py
  test_late_call, red on the old code, green on the fix.
  **Layman:** If OneUp asks its background helper for something at the very moment the helper is closing, the request can go unanswered for a while.
  Kind: review-fix.
  Source: close-findings-2026-11-18 (from ONEUP-0426).

- ✅ [ONEUP-0448] **Decide whether the system service may send root's error output to the system journal.**
  review-code 2026-11-15, lane 04 LOW, verified 2026-11-18. jobs.py
  leaves an unmerged job's stderr to the unit, so it reaches the
  journal unredacted; security.md 7.3 says not to echo captured
  privileged output without review, and ONEUP-0249 4.3 chose this on
  purpose. The two documents disagree; which one gives way is the
  user's call.
  Decided by the user 2026-11-30: hide secrets first. security.md 7.3 wins. The
  service writes an unmerged job's stderr to a job-*.err file beside its
  .out (never a pipe, so a dying service cannot SIGPIPE zypper), and at the
  job's end writes it to the journal through oneup/engine/scrub.py, then
  deletes it. ONEUP-0249 4.3 is amended to match.
  Shipped 2026-11-30: jobs.py journals a job-*.err file through
  scrub.secrets at the job's end; service-test check red before, green
  after. Limit: only the last 64 KiB is kept, cut at a line.
  **Layman:** Two of OneUp's own rules disagree about whether error messages from updates may be written to the system log.
  Kind: review-fix.
  Source: close-findings-2026-11-18 (from ONEUP-0426).

- ✅ [ONEUP-0449] **The skip-repo route still accepts a repository alias spelled as a number.**
  Found by ONEUP-0427's lane 08 sweep (2026-11-18). zypper reads a
  repository argument as an alias or as its list NUMBER (the review
  checked `zypper lr 1`). The repository editor now refuses an all-digit
  alias (repos._alias_ok). Two guards on the same path still use only the
  character class: the window's REMEDY skip-repo check (run.py, through
  repos._ALIAS_RE) and the engine's own repos._ALIAS, which guards
  rootops' modifyrepo --disable/--enable. Not fixed in lane 08: the
  engine is lane 02's subject, and ONEUP-0025 says the engine and window
  share one character class, so the fix is both guards and that spec
  together. Whether zypper tries the alias or the number first is not
  verified; refusing is fail-closed either way.
  Fixed 2026-11-26: engine repos.valid_alias and the window's REMEDY
  skip-repo check (now repos.alias_ok, renamed from _alias_ok) refuse an
  all-digit alias. ONEUP-0025's alias bullet says so; the frozen Bash
  fallback is unchanged. Regressions in run-tests.sh and gui-smoke.py,
  both seen red on HEAD.
  **Layman:** A software source whose short name is a number could, in a rare case, make OneUp switch off the wrong source while it sets a broken one aside.
  Kind: security.
  Source: review-code-2026-11-15.
  Lanes: engine, gui.

- ✅ [ONEUP-0450] **Decide whether Copy diagnostics should scrub more than URL logins.**
  review-code 2026-11-15, finding 08-L7. security.md 7.4 names what the
  bundle scrubs: the home path, the user name, the host name and a
  URL's login. Query-string tokens, `Bearer ...` headers and PRIVATE KEY
  blocks pass through unchanged. No OneUp log is known to carry one, so
  this is a scope decision for the user, not a defect: widen 7.4 and the
  scrub together, or record that the list is complete. Queued, not
  fixed, in ONEUP-0427's lane 08 run (2026-11-18).
  Decided by the user 2026-11-30: hide those too. A URL's whole query string,
  Bearer and Authorization values, and PRIVATE KEY blocks join the scrub, in
  a shared oneup/engine/scrub.py the service also uses (ONEUP-0448).
  security.md 7.4 is widened with it.
  Shipped 2026-11-30: oneup/engine/scrub.py; gui-smoke checks red
  before, green after.
  **Layman:** The bug-report text OneUp copies hides your user name, computer name and passwords in web addresses; this decides whether it should hide other kinds of secret too.
  Kind: security.
  Source: review-code-2026-11-15.
  Lanes: gui.

- ✅ [ONEUP-0451] **ONEUP-0076 §4.3 publishes Run-button colours the code no longer uses.**
  Found beside ONEUP-0427 lane 10, not caused by it, so not fixed there:
  a derived figure moves others. §4.3's Run / banner button row gives rest
  #4aa3ff→#2f6fe0, focus #1c3e61→#122a55, worst pixel 3.00:1, and §4.1's
  gradient paragraph repeats the 3.00:1. Measured 2026-11-20 on the tree:
  btn_accent_stops are #3779bd→#2f6fe0 in all eight themes, the derived
  fills #142d46→#112953, the worst pixel 3.03:1. Regenerate the row from
  theme.focus_report and re-check the other §4.3 rows the same way; the
  loop-4 row saying every figure was recomputed is a dated record and
  stays.
  2026-11-23, 5778b10: §4.3 regenerated from theme.focus_report. Beyond
  the Run row, the Restart / Stop, switch-on and ghostbd rows were stale
  too, as were the outline-Stop rows and their paragraph; all now match
  the code.
  **Layman:** A design document lists old colours for the Run button; the app itself is right.
  Kind: doc-fix.
  Source: close-findings-2026-11-20 (ONEUP-0427 lane 10 sweep).

- ✅ [ONEUP-0452] **On a desktop with no DISPLAY, turning passwordless off from the window cannot ask for the password.**
  Measured in the clean VM 2026-11-23 for ONEUP-0440 (sudo 1.9.17p2,
  no terminal, SUDO_ASKPASS set, no -A): with DISPLAY=:0 sudo ran the
  askpass helper; with DISPLAY unset it said "a terminal is required";
  WAYLAND_DISPLAY alone did not help. ONEUP-0416's dismissal measured
  only the first case. revoke_auth and a re-grant call sudo_init, which
  returns at auth_current() before setting _REASK_WITH_BOX, so their
  `sudo rm` carries no -A. Plasma sets DISPLAY, so the window works
  there; a session without XWayland does not.
  Fix: the auth_current() return sets _REASK_WITH_BOX as a box run
  would (not for a timer, not for a terminal without a desktop). -A
  asks only when a password is needed, so granted calls stay silent.
  Shipped 2026-11-23 (6bf5d9f). Locked by an engine scenario (red
  against HEAD) and checked in the VM with DISPLAY unset.
  **Layman:** On a desktop without the older X display setting, switching off password-free updates could fail instead of asking for your password.
  Kind: security.
  Source: ONEUP-0440-vm-2026-11-23.

- ✅ [ONEUP-0453] **In the AppImage, "Open log file" still opens nothing where the viewer is a Qt program.**
  Found 2026-11-23 in the clean VM (ONEUP-0440), AppImage 2.1.0: Open
  log file launched Okular, which aborted with "Could not load the Qt
  platform plugin wayland ... even though it was found". A recording
  opener showed it inherited QT_PLUGIN_PATH and QML2_IMPORT_PATH
  pointing into the bundle (_MEI.../PySide6/Qt). ONEUP-0383 dropped
  only LD_LIBRARY_PATH. Okular started by hand opened the same file.
  Fix: after QApplication, pin the app's library paths and strip the
  bundle's entries from both variables (paths.restore_machine_qt_paths).
  2026-11-23, be608f9. Checked in the clean VM with an AppImage built
  from the fix: Open log file opened the log in Okular, and the opener
  saw no bundle path.
  **Layman:** In the AppImage, the button that opens the log file started the viewer, but the viewer crashed straight away.
  Kind: fix.
  Source: verify-delivery-2026-11-23 (ONEUP-0440 VM run).

- ✅ [ONEUP-0454] **What's new opens its release notes scrolled to the bottom.**
  Seen 2026-11-23 in the clean VM (AppImage 2.0.99 offered 2.1.0).
  Reproduced offscreen: notes set before show() leave the scrollbar at
  its maximum, because the text cursor sits at the end and the browser
  scrolls to it on show; set after show() they stay at the top. The
  normal path fills them first (releases already fetched). Fix:
  UpdateDialog.set_notes moves the cursor to the start.
  2026-11-23, 91da1db. Checked offscreen (scroll 2118 of 2122 before, 0
  after) and by a gui-smoke check; not re-run in the VM.
  **Layman:** The window that shows what changed in a new OneUp opened at the end of the list instead of the start.
  Kind: ux.
  Source: verify-delivery-2026-11-23 (ONEUP-0440 VM run).

- ✅ [ONEUP-0455] **The download figure can read more than its total, e.g. 609.1 MiB of 609.0 MiB.**
  Seen 2026-11-25 on a 128-package run. run._tick_activity takes the larger
  of the summed per-package sizes (PROGRESS bytes, from proc.py's
  Retrieving: sum) and the cache weight; the weight is capped at
  bytes_total, the sum is not. zypper rounds each package size, so the sum
  can pass its own total. Fix: cap the shown figure at the total, as
  marker-protocol.md §4.3 already says of the weight; regression test
  feeds bytes above the total.
  Fixed 2026-11-26: run._tick_activity caps the shown figure at
  bytes_total in the download phase; marker-protocol.md §4.3 says so.
  Regression in gui-smoke.py, seen red on HEAD.
  **Layman:** While updates download, OneUp can say it has fetched slightly more than the total it announced.
  Kind: fix.
  Source: user-report-2026-11-25.
  Lanes: gui.

- ✅ [ONEUP-0456] **Show Flatpak download sizes: a running estimate against Flatpak's upper bound.**
  User decision 2026-11-25: estimate progress, not just "up to". Flatpak's
  table prints a size per ref as "< 391.7 MB", an UPPER bound (it often
  fetches less through deltas). _flatpak_pass reads the table for the ref
  name and drops the size; Flatpak passes send no bytes. Plan: parse the
  bound, send a total and a running estimate from Flatpak's per-ref
  percentage, label the total as an upper bound. Amends ONEUP-0239 §4.1.4
  (a Flatpak pass moves neither half) and marker-protocol.md's PROGRESS
  byte fields for the flatpak step.
  Built 2026-11-26. parsers.flatpak_bound reads each table row's "< N
  MB" (SI units; the host's Flatpak prints a NO-BREAK SPACE before the
  unit, found by replaying the 2026-11-25 log) and flatpak_percent the
  per-ref percentage. _flatpak_pass sends
  PROGRESS|flatpak|n|m|pass|estimate|bound, again only when the estimate
  moves. The window shows "X of up to Y" in the status line and
  Spotlight's Downloaded box; each phase starts from no figure; bars
  stay busy. Replayed on the real log: a user pass of 2.36 GB bound.
  Known limit: a ref Flatpak finishes by a small delta counts its whole
  bound, so the estimate runs ahead of the real bytes; ONEUP-0291's
  exact sizes would fix that. ONEUP-0239 §4.1.4, §4.3.1, INV-19 and
  marker-protocol.md §4.3 amended.
  Superseded by ONEUP-0465 (2026-12-03): the estimate ran ahead of the
  real download and covered one pass; Flatpak sizes now show as
  Flatpak's bound, "up to".
  **Layman:** During the Flatpak step, OneUp will show roughly how much has downloaded out of the most Flatpak says it might need.
  Kind: feature.
  Source: user-report-2026-11-25.
  Lanes: engine, gui.

- ✅ [ONEUP-0457] **Flatpak step: the headline named an app not being updated, and two counts disagreed.**
  Seen 2026-11-25: Flatpak's table listed GNOME runtimes and Discord, but
  Spotlight's headline read org.gimp.GIMP; the Packages box read 1 of 5
  while the status line read "Updating your apps: 0 of 5". Unverified:
  one count may mean started and the other finished (ONEUP-0364). Check
  both against the code and fix or record why they are right.
  Investigated 2026-11-26 against the run log: the engine named the
  right apps. Both faults were the window's. (1) latest_package took the
  last PKG line, and the last one was GIMP's `queued` line, shown while
  Flatpak updated .Locale packs nobody listed. Now a queued line never
  sets it, and STEP_BEGIN clears it. (2) Packages showed Flatpak's ref
  count, the status line the listed apps started, and Spotlight redrew
  only on a PKG line. Now handle_marker converts the count once for
  every figure, and a Flatpak PROGRESS redraws the figures
  (step_progress.show_figures). ONEUP-0239 §4.1 and §4.3.1 amended.
  Regressions in gui-smoke.py, seen red on HEAD.
  **Layman:** During the Flatpak step the window named GIMP while Flatpak was updating other things, and showed both 1 of 5 and 0 of 5.
  Kind: investigate.
  Source: user-report-2026-11-25.
  Lanes: gui, engine.

- ✅ [ONEUP-0458] **The system update fails when PackageKit wakes up mid-run and takes the package lock.**
  Measured from the 2026-11-26 08:54 run and the system journal. PackageKit
  was not running at start, so the lock check passed. At 08:54:30
  Discover's notifier woke PackageKit over D-Bus (refresh-cache,
  get-updates) during the 41 s snapshot list. Every repo refresh, the
  plan dry run and the download then exited 7 (ZYPPER_EXIT_ZYPP_LOCKED)
  within one second, and the system step failed in 3 s. PackageKit quit
  at 08:55:10. Fix: a zypper root op that exits 7 waits for the lock
  holder (bounded by BUSY_WAIT_SECONDS, Stop-aware) and runs again; once a
  wait gives up, later ops do not wait again.
  Fixed 2026-11-26: privilege.root retries a rootops.LOCK_RETRY_OPS op
  that exits 7 after waiting out the holder; five engine scenarios, red
  on HEAD. Reaches the user's desktop once released and installed (the
  host runs the packaged copy).
  **Layman:** If the desktop's own updater starts checking while OneUp runs, OneUp now waits for it to finish instead of failing.
  Kind: fix.
  Source: user-report-2026-11-26.
  Evidence: /home/ants/Pictures/Screenshots/Screenshot_20261126_111718.png, /home/ants/.local/state/oneup/logs/2026-11-26_085404.log

- ✅ [ONEUP-0459] **Restarting services after an update asks for the password even on the service route.**
  Reported 2026-11-26 on the packaged install. banners.restart_services runs
  `pkexec systemctl restart <units>` from the window, so it always asks;
  rootops' table has `restart-list` (zypper ps -sss) but no restart op.
  Plan: a `service-restart` row in rootops (units validated as
  _service_units and _running do, session-critical units refused there
  too), an engine action the window calls on the service route, and
  pkexec kept for the sudo route and the AppImage. Amends ONEUP-0249's op
  table; security.md §4.6 binds what may be restarted.
  Done 2026-11-30: a `service-restart` row in rootops, re-checked by the service against
  `zypper ps`; the engine's `--restart-services=`; the window uses it on the service
  route and keeps pkexec on the sudo route. Spec ONEUP-0249 INV-20.
  Checked on the host 2026-12-03 (OBS 2.2.1, service route): the service
  gates the session on org.freedesktop.packagekit.system-update, which
  the active session holds as "yes", so no prompt.
  `--restart-services=cups.service` with `zypper ps -sss` empty reached
  the service without a password and was refused ("a unit is not one
  zypper ps says needs a restart"), exit 1. A real restart still waits
  on an update that leaves a service using replaced libraries.
  **Layman:** After an update that needed some services restarted, the Restart button asked for the password again although the update itself had not.
  Kind: enhancement.
  Source: user-report-2026-11-26.
  Lanes: gui, engine, service.

- 📋 [ONEUP-0461] **A self-update download is copied whole twice, and the release list is fetched without an ETag.**
  Split from ONEUP-0415 (2026-12-02); neither row measured yet.
  - app_update.py copies a self-update download whole, and
    self_update.signed_message copies it again. Security-relevant:
    the signature covers those exact bytes (ONEUP-0112 INV-6).
  - app_update.py sends no If-None-Match on the release list; needs a
    stored ETag and 304 handling.
  Measure first: does either run on the window's thread, and for how long.
  **Layman:** OneUp's own update check could use less memory and skip downloading a list it already has.
  Kind: perf.
  Source: split-from-ONEUP-0415-2026-12-02.

- ✅ [ONEUP-0462] **Spotlight's percentage reads "100…" at 100%.**
  The label's minimum width came from QFontMetrics.horizontalAdvance,
  which rounds; ONEUP-0322's whole_width measures unrounded.
  Shipped in 44abd5d.
  **Layman:** The big percentage in the panel was cut to "100..." because its space was measured a hair too narrow.
  Kind: fix.
  Source: user-report-2026-12-03.
  Lanes: gui.

- ✅ [ONEUP-0463] **A new package's notes say OneUp "could not tell which are new".**
  A package with change "new" has no old version and so no baseline;
  new_entries' fallback worded that as a failure. Say it is new and
  these are its latest notes.
  Shipped in 44abd5d; docs/specs/ONEUP-0260-package-details.md §4.3
  amended.
  **Layman:** For a package that is new to the system, the details window now says it is new instead of sounding like an error.
  Kind: fix.
  Source: user-report-2026-12-03.
  Lanes: gui.

- ✅ [ONEUP-0464] **Change notes garble non-ASCII names, e.g. "Dirk M�ller".**
  LC_ALL=C makes rpm re-encode its UTF-8 changelog into Latin-1, which
  the window decodes as UTF-8 with errors="replace". Measured on
  libntfs-3g92: C gives fc, C.UTF-8 gives c3 bc. The window's reads
  use C.UTF-8: English text, UTF-8 bytes.
  Shipped in 44abd5d; docs/specs/ONEUP-0260-package-details.md and
  ONEUP-0034 INV-7 amended.
  **Layman:** Names with accents in package notes showed a broken character; they now show correctly.
  Kind: fix.
  Source: user-report-2026-12-03.
  Lanes: gui.

- ✅ [ONEUP-0465] **Flatpak sizes show as ceilings: "up to" per app and for the step.**
  Replaces ONEUP-0456's running estimate. Measured in the run of
  2026-12-03: the estimate credited each finished ref its whole bound,
  so it read 3.1 GiB of up to 3.1 GiB with six apps left, and it covered
  one pass only. Ask remote-ls for download-size, send it on each queued
  app, and show "up to" wherever a Flatpak size appears. User chose this
  over keeping the estimate, 2026-12-03.
  Shipped in c592284; docs/reference/marker-protocol.md §4.3/§4.12,
  docs/specs/ONEUP-0239-fixed-layouts.md and
  docs/specs/ONEUP-0259-package-model.md amended.
  **Layman:** Each Flatpak app shows the most it may download, and the step shows its total ceiling, instead of a running figure that ran ahead of reality.
  Kind: fix.
  Source: user-report-2026-12-03.
  Lanes: engine, gui.

- ✅ [ONEUP-0466] **Check never refreshes a repository whose auto-refresh is off, so it missed OneUp 2.2.2 on its own repo.**
  Measured on the host, 2026-12-03: OBS published 2.2.2 at 13:25; a
  service-route check at 14:10 refreshed every repository but
  home_milnet_oneup, whose file says autorefresh=0, and counted no
  OneUp update. The check's dry run leans on zypper's autorefresh;
  the run refreshes every enabled repository by name, so ONEUP-0329
  §3 item 4 ("refreshes first, as the update does") did not hold.
  Cause of the 0: OBS's .repo file has no autorefresh line, and
  `zypper addrepo <file>.repo` then writes autorefresh=0 (measured in
  a scratch --root; `addrepo -f` writes 1). README's install steps
  are that command.
  Fix: the check refreshes each enabled repository with autorefresh
  off through the service's repo-refresh, before its dry run; README
  adds -f.
  Shipped 2026-12-03. The engine suite's ONEUP-0466 scenario fails its
  two refresh checks without the fix and passes with it; ./local-CI.sh
  green.
  **Layman:** Check for updates now notices a new OneUp version, and anything else from a source set not to refresh by itself.
  Kind: fix.
  Source: measured-2026-12-03.
  Lanes: engine, docs.

- ✅ [ONEUP-0467] **A copy that loses the single-instance socket late stays a plain window, not a second tray.**
  Three readability-lane findings on older oneup/gui/tray.py code,
  closed together. _ensure_tray ignored _arm_single_instance's False:
  a copy that ran unguarded, where another copy took the socket since,
  became resident too (two icons, two check timers), and one started
  hidden by autostart had no window and no icon. It now stays an
  ordinary window, shown. _set_tray_checked had no production caller
  and is gone; the test uses settings_dialog.set_quietly.
  _traycheck_log's docstring named the retired Bash engine's tee -a.
  Shipped 2026-12-03 in 736e10f. gui-smoke (5a) red before the fix
  (3 failed), green after; ./local-CI.sh green.
  **Layman:** A rare double start could leave OneUp with two tray icons, or running with no window and no icon; it now just shows its window.
  Kind: review-fix.
  Source: review-readability-2026-12-03 (ONEUP-0279 lane).

- ✅ [ONEUP-0468] **Configure pyright, and record that shell layout is not tool-checked.**
  check-code reported pyright/mypy and shfmt as "no config to run
  against" (2026-12-07). The user chose: a [tool.pyright] table in
  pyproject.toml (basic mode, 3.13), not yet a push gate; and no shfmt,
  because its closest flags rewrite about 4,000 layout-only lines across
  the shell scripts and shellcheck already gates the bugs. coding.md
  says both. Baseline measured the same day: 379 errors in 71 files.
  Resolved (2026-12-07): 0cd0e6f — [tool.pyright] in pyproject.toml,
  basic mode, not gated; coding.md §2.2/§3/What checks this record
  pyright and the no-shfmt decision. Baseline 379 errors, ONEUP-0469.
  **Layman:** The type checker gets a settings file so every review runs it; the shell formatter is left out on purpose.
  Kind: chore.
  Source: user-request-2026-12-07 (full-codebase review, step 0).

- 📋 [ONEUP-0469] **Work the pyright baseline to zero, then gate it in local-CI.**
  Baseline 2026-12-07: 379 errors in 71 files, pyright 1.1.409 basic
  mode. Most are unscoped Qt enums (QMessageBox.Ok, Qt.AlignVCenter,
  QProcess.MergedChannels: 116 of 172 attribute errors) and Optional
  values used unchecked; a few may be real (possibly-unbound locals in
  privilege.py, None used with `with` in pkgsizes.py). When it reaches
  zero, add the pyright gate to local-CI.sh and coding.md What checks this.
  ES-011 (S2 lane 02): run_orphans(opts) at steps.py:500 and
  run_system(opts) at :1259 lack a type hint; covered by the pyright
  baseline. Review 2026-12-07 (TD-070): baseline unchanged, 379 errors
  in 71 files at 59fd8d7.
  **Layman:** Fix or explain each type-checker complaint, then make the pre-push check fail on new ones.
  Kind: chore.
  Source: user-request-2026-12-07 (full-codebase review, step 0).

- ✅ [ONEUP-0470] **Make the shellcheck gate pass on ShellCheck 0.12, and cheap on memory.**
  ShellCheck 0.12 (openSUSE, 2026-12-07) fails local-CI's lint step:
  SC2337 (grep -q in a pipe under pipefail can fail at random) at
  packaging/rpm/inspect-rpm.sh, and twice in update_system.sh. Its
  data-flow analysis also costs 1577 MB on tests/run-tests.sh and
  452 MB on update_system.sh. Fix: "# shellcheck
  extended-analysis=false" after the shebang of those two, quote the
  SC2086 sites that then surface (run-tests.sh once, update_system.sh
  three times), and feed grep with < <(cmd) or <<<. Proof: the gate's
  shellcheck command exits 1 before, 0 after; peak memory per file
  measured with /usr/bin/time -f %M. Review type: Debt.
  **Layman:** A tool update made the pre-push lint check fail and use over 1.5 GB of memory; adjust three scripts so it passes and stays light.
  Kind: fix.
  Source: claude-config peer note 2026-12-07 (ShellCheck 0.12).

- 📋 [ONEUP-0586] **Let people make their own themes and import them, with a guide.**
  Raised by the user 2026-12-22, who noted it needs checks and a guide.
  What exists: a theme is colours only, and the rules are pure
  computations over the palette (oneup/gui/theme.py, contrast.py), so they
  can judge a theme nobody has written yet.
  Needs a spec first: a shared file format is hard to change once people
  have made files in it.
  Proposed shape, for the spec to settle:
  - One data file, never code or a stylesheet: name, light or dark base,
    and colours. Colours left out come from a built-in theme.
  - Strict reading: a size limit, known names only, every colour a plain
    #rrggbb. Values go into the app's stylesheet, so anything looser could
    carry stylesheet text. Some palette entries hold gradient text today
    and need splitting into plain colours.
  - Import in Settings runs the shipped contrast and focus checks, high
    contrast on and off. A failing theme is refused, naming each colour
    pair and what would pass.
  - "Save a copy" of a built-in theme as a starting file, and removal of
    an imported one. A stored theme that later fails falls back to Follow
    system, as today.
  - A guide saying what each colour paints, with an example file a test
    imports.
  Open for the user: refuse an unreadable theme, or allow it with a
  warning.
  User, 2026-12-22, on refusing or warning about an unreadable theme:
  "see how LocalWebServerManager did it." That design imports a
  hard-to-read theme after a warning that lists each colour pair, and
  never refuses it for being hard to read; its import, remove and save
  questions are drawn in a built-in theme, and a shortcut returns to the
  default theme. It refuses only a malformed file. Start this item's
  spec from docs/specs/LWSM-1630-custom-themes.md in that repository.
  **Layman:** Anyone could make a colour theme for OneUp, share it as a file, and add it from Settings. OneUp checks it is readable before using it.
  Kind: feature.
  Source: user-request-2026-12-22.
