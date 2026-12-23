# Full code review, 2026-12-23

The review of everything changed since the review of 2026-12-07 (`59fd8d7` to `bca55e6`),
by 20 lanes that only read. Each finding is as its lane reported it. The high rows were read
in the code before they were filed. The medium rows were checked by a second reader, whose
verdict stands beside each. The low rows were not checked. What became of each is on the
roadmap, § Standing — full review 2026-12-23.

Not reviewed: `tests/`, the documents, and `update_system.sh` beyond its changed lines.

## High

| Where | Finding |
| --- | --- |
| `oneup/engine/transaction.py` | auto-skip can disable every enabled source and rerun dup with no repositories |
| `oneup/engine/steps.py` | Flatpak rows sharing an app ID but not a version: only the first is ever marked installed |
| `oneup/engine/runstate.py` | Stop pressed within one poll of Update on a held preview is discarded and the update installs |
| `oneup/engine/proc.py` | SIGTERM/SIGHUP unwinds the engine and closes the pipe on a running unbounded transaction |
| `oneup/service/server.py` | service-restart accepts oneup-service itself and deadlocks until TimeoutStopSec |
| `data/oneup-service.service` | PrivateTmp removes /tmp and /var/tmp from a commit that outlives the service |
| `oneup/engine/runstate.py` | Stop pressed within one poll of adopting a held preview is discarded for the whole run |
| `oneup/gui/run.py` | request_size starts a second engine and password box during an active run or check |
| `oneup/gui/paths.py` | engine launched with python -m imports modules from the current directory first |
| `oneup/gui/diagnostics.py` | Copy diagnostics attaches the download-size preview log as the latest run log |
| `oneup/gui/theme.py` | running step's row is never highlighted, though ONEUP-0239 §4.1.1 and INV-16 promise it |
| `oneup/gui/details_dialog.py` | Flatpak catalogue is read once per window lifetime, so later updates show false change notes |
| `oneup/gui/banners.py` | warning button can launch a second engine during a live run once a skip remedy is armed |
| `oneup/gui/banners.py` | after a stopped run, Show details starts a new update with the source skipped |
| `oneup/engine/rootops.py` | service can be asked to restart its own unit and deadlocks until TimeoutStopSec |
| `oneup/engine/runstate.py` | Stop pressed just after Update on a held preview is ignored as a leftover and the full update installs |

## Medium — engine and service

| Row | Where | Finding | Verdict | How often met |
| --- | --- | --- | --- | --- |
| 1 | `oneup/engine/rootops.py` | service-restart can restart OneUp's own service, deadlocking for up to 30 minutes | confirmed, already on roadmap ONEUP-0599 | rare |
| 2 | `oneup/engine/privilege.py` | Busy wait ignores a Stop and then starts the operation, system-commit included | confirmed | uncommon |
| 3 | `oneup/engine/service_client.py` | a failed Read becomes status 1 with its cause discarded while the job may still run | confirmed (32 is the worse consequence, same cause) | rare |
| 4 | `oneup/engine/transaction.py` | exit 106 (repository skipped) is dropped, so the step can claim up to date with a source unread | confirmed | uncommon |
| 5 | `oneup/engine/transaction.py` | downgrade-, removal- or vendor-only transaction sets SYS_COUNT to 0 and the summary says already up to date | confirmed | rare |
| 6 | `oneup/engine/transaction.py` | failed CDN retry with a full disk is reported as openSUSE servers catching up | confirmed | rare |
| 7 | `oneup/engine/transaction.py` | interactive repo failure sends no hint naming the failing source, as ONEUP-0025 requires | confirmed | uncommon |
| 8 | `oneup/engine/transaction.py` | done-with-rate lines do not match _CACHED, so the hint can name a package that downloaded correctly | unsettled | unknown |
| 9 | `oneup/engine/steps.py` | package_column misreads rows whose repository name holds a \|, so a name fragment can reach root zypper remove | confirmed (same parser used by service re-check) | rare |
| 10 | `oneup/engine/steps.py` | Stop during a package-lock wait is reported as a failed orphans or cache step | confirmed | rare |
| 11 | `oneup/engine/steps.py` | Hints say the log has the reason, but the failing command's output was discarded | confirmed | uncommon |
| 12 | `oneup/engine/steps.py` | Leftover removal treats zypper's informational exits as failure | confirmed in code only; whether zypper remove exits 102/103/107 is not verified | rare |
| 13 | `oneup/engine/actions.py` | failed guard or drop-in install leaves partial root-owned files behind | confirmed | rare |
| 14 | `oneup/engine/actions.py` | grant and revoke ignore the service route: unused NOPASSWD rule installed, revoke can abort | confirmed (grant/revoke have no route check) | rare (terminal use; window hides the switch on service route, not traced further) |
| 15 | `oneup/engine/actions.py` | guard read uses locale encoding and does not catch UnicodeDecodeError | confirmed | rare |
| 16 | `oneup/engine/__main__.py` | a stopped --notify run announces Already up to date | confirmed | rare |
| 17 | `oneup/engine/proc.py` | interrupting a captured root call raises PermissionError and loses exit code 130/143 | unsettled | rare |
| 18 | `oneup/engine/runstate.py` | run start is re-stamped after the inhibitor re-exec, so an early Stop is ignored | confirmed, already on roadmap ONEUP-0594 ('The same gap ... opens on a fresh run') | rare |
| 19 | `oneup/engine/parsers.py` | NVIDIA pattern matches firmware packages, so the reboot reason names a driver that was not installed | confirmed | common |
| 20 | `oneup/engine/pkgsizes.py` | repository data can raise ValueError, LookupError or OSError out of a lookup documented as never raising | confirmed | rare (needs damaged or hostile repo data) |
| 21 | `oneup/engine/pkgsizes.py` | repomd.xml is parsed whole with no size cap and outside the lookup deadline | confirmed | rare |
| 22 | `oneup/service/server.py` | cancelled idle exit still gets SIGTERM under Type=dbus, so the late call is refused | confirmed (read plus man systemd.service; not run) | rare (call must land in the exit instant) |
| 23 | `oneup/service/server.py` | pre-check reports a held zypp lock as Invalid, so the engine never waits and retries | confirmed (duplicate of 28) | uncommon |
| 24 | `oneup/service/jobs.py` | exception while journalling stderr leaves the job running for ever and wedges the service | confirmed | rare |
| 25 | `oneup/service/server.py` | a dead bus connection or receiver thread is never noticed while a session is open | confirmed in part: no liveness check anywhere in serve(); the 30-minute wait needs a running or unread job | rare |
| 26 | `data/oneup-service.service` | ProtectClock may imply a device allow-list that blocks package scripts from block devices | unsettled for Leap 16 only; refuted on this Tumbleweed (roadmap ONEUP-0598 covers it) | rare |
| 27 | `oneup/service/server.py` | SIGTERM waits up to 10 minutes on failed re-enables already recorded on disk | confirmed | rare |
| 28 | `oneup/service/server.py` | held package lock in the service pre-check becomes a false Invalid and is never retried | duplicate of 23 | uncommon |
| 29 | `oneup/service/server.py` | takeover of an owed re-enable is not triggered by the engine, so a skipped source can be enabled mid-run | confirmed | rare |
| 30 | `oneup/engine/actions.py` | unanswered CanUpdate is reported as explicit AUTH off and removes the weekly timer | confirmed | rare |
| 31 | `oneup/engine/transaction.py` | Unwritable transaction log gives a false success or hides a part-updated system | confirmed | rare (full temp disk) |
| 32 | `oneup/engine/transaction.py` | Service death early in a commit is read as a finished failure, so later steps start beside a live transaction | confirmed (related to 3) | rare |
| 33 | `oneup/engine/proc.py` | Signal to the engine mid-commit on the sudo route closes the pipe zypper is writing to | confirmed, already on roadmap ONEUP-0597 | rare |
| 34 | `oneup/engine/runstate.py` | After the clock goes back a leftover go.request starts an unapproved run, or a real go-ahead is ignored | confirmed | rare (clock stepped back plus a leftover) |

Row 8 was settled on 2026-12-24 from this machine's own run logs, which hold `[..done]`
endings: confirmed. Row 26 holds only for Leap 16, where it was not tested.

## Medium — window and release tooling

| Row | Where | Finding | Verdict | How often met |
| --- | --- | --- | --- | --- |
| 1 | `oneup/gui/run.py` | _launch has no active-run guard, so a modal retry plus tray Update orphans the first engine | confirmed | rare |
| 2 | `oneup/gui/run.py` | REFRESH during the failing-source probe is overwritten on the status line by the stale phase | confirmed | uncommon |
| 3 | `oneup/gui/run.py` | Low-disk warning is immediately replaced by the snapshots or duplicate-repo warning | confirmed | uncommon |
| 4 | `oneup/gui/paths.py` | AppImage engine copy is unsynced and accepted by file existence only | confirmed | rare |
| 5 | `oneup/gui/auth.py` | service that gave no answer reads as off and deletes the weekly update timer | confirmed | rare |
| 6 | `oneup/gui/auth.py` | quitting mid grant or revoke kills the engine, stranding the guard or password box | confirmed | rare |
| 7 | `oneup/gui/auth.py` | old passwordless rule never offered again after a cancelled or failed removal | confirmed | rare |
| 8 | `oneup/gui/auth.py` | revoke with no engine silently shows off while the sudoers rule stays live | confirmed | rare |
| 9 | `oneup/gui/autostart.py` | undecodable autostart entry or unit file raises UnicodeDecodeError and stops the window opening | confirmed | rare |
| 10 | `oneup/gui/tray.py` | tray Update now consumes the kept weekly message and hides its banner at once | confirmed | rare |
| 11 | `oneup/gui/autostart.py` | disabling a timer leaves its Persistent stamp, so re-enabling can start a full update immediately | confirmed | uncommon |
| 12 | `oneup/gui/autostart.py` | missed weekly run fires at login with no network wait, losing that week's update | confirmed | uncommon |
| 13 | `oneup/gui/tray.py` | tray check does not see a timer-started update and can leave a stale amber icon | confirmed | rare |
| 14 | `oneup/gui/placement.py` | Non-UTF-8 journal line raises UnicodeDecodeError out of closeEvent and tray Quit | confirmed | rare |
| 15 | `oneup/gui/window.py` | Open log file says no log exists for a followed run because _log_path is never set | confirmed | uncommon |
| 16 | `oneup/gui/window.py` | Last-run line is not refreshed on show, so a tray-resident window never turns overdue | confirmed | uncommon |
| 17 | `oneup/gui/window.py` | QApplication.quit() reaches closeEvent in Qt 6, giving a false still-running notice and a second position query | confirmed | uncommon |
| 18 | `oneup/gui/window.py` | Fixed accessible name on warn_btn2 hides its real label from screen readers | confirmed | rare |
| 19 | `oneup/gui/window.py` | Theme combo's accessible name is ignored on Linux and no buddy label exists | confirmed | uncommon |
| 20 | `oneup/gui/placement.py` | Missing dbus-send silently disables all placement and the RPM does not require its package | refuted | - |
| 21 | `oneup/gui/elided_label.py` | ElidedLabel tooltip lets Qt interpret engine and repository text as rich text | confirmed | rare |
| 22 | `oneup/gui/step_progress.py` | a step cut off without STEP_END keeps a busy bar and stale badge after the run ends | confirmed | rare |
| 23 | `oneup/gui/theme.py` | LinkBtn and BannerBtn have no :disabled rule, so inert buttons look live | confirmed | uncommon |
| 24 | `oneup/gui/theme.py` | install-half mark is invisible on the empty trough and unmeasured by the contrast table | confirmed | common |
| 25 | `oneup/gui/theme_manager.py` | save chooser accepts remote URLs, writes to a local 'sftp:' folder and reports success | confirmed | rare |
| 26 | `oneup/gui/theme_manager.py` | Path.exists() raises EACCES outside the try, so import fails silently when the themes folder cannot be entered | confirmed | rare |
| 27 | `oneup/gui/details_dialog.py` | Flatpak details pool all remotes, so an app can be marked and described from the wrong remote | confirmed | rare |
| 28 | `oneup/gui/app_update.py` | package pop-up reuses a stale release list, so the offered version's notes are missing or blank | confirmed | rare |
| 29 | `oneup/gui/app_update.py` | manual check says the software source lacks the release when no check has asked it | confirmed | uncommon |
| 30 | `oneup/gui/app_update.py` | Update now installs the window's current release, not the version the open pop-up names | confirmed | rare |
| 31 | `oneup/gui/run.py` | failed engine start leaves Update now and Restart OneUp disabled because controls sync before _run_active clears | confirmed | rare |
| 32 | `oneup/gui/repos.py` | confirmation calls repository removal reversible, but the app cannot restore it | confirmed | uncommon |
| 33 | `oneup/gui/repos.py` | failed repository apply discards the command output and gives no reason or next step | confirmed | uncommon |
| 34 | `oneup/gui/repos.py` | substring guess labels third-party sources as official openSUSE ones | confirmed | uncommon |
| 35 | `local-CI.sh` | --docs skips the theme-file suite, which reads docs/making-a-theme.md | confirmed | rare (developers) |
| 36 | `release.sh` | failed push is reported as 'nothing reached GitHub' without checking the remote | confirmed | rare (maintainer) |
| 37 | `githooks/pre-push` | in-place gate never re-checks that the tree stayed clean during the run | confirmed | rare (maintainer) |
| 38 | `local-CI.sh` | INV-5 scan stops at any /* in Python code; weekly.py is unscanned from line 38 | confirmed | rare (developers; already happening) |
| 39 | `release.sh` | osc checkout prompts are captured and invisible, so the release can hang before signing | confirmed | rare (maintainer) |
| 40 | `packaging/rpm/oneup.spec` | installed launchers run the first python3 on PATH instead of /usr/bin/python3 | confirmed | uncommon |
| 41 | `bump.py` | a bold changelog summary that wraps a line is silently dropped from RPM and AppStream notes | confirmed | rare (latent) |

## Low — not checked

| Where | Finding |
| --- | --- |
| `oneup/engine/privilege.py` | Stop pressed in the last pause of the lock wait is missed and the operation is retried |
| `oneup/engine/privilege.py` | passwordless timer run never passes -n, so an ungranted call can raise a password box |
| `oneup/engine/privilege.py` | missing sudo binary ends in a traceback instead of a reported failure |
| `oneup/engine/scrub.py` | query string of single-slash URLs such as iso:/? is not hidden |
| `oneup/engine/scrub.py` | PGP private key blocks are not matched by the private key pattern |
| `oneup/engine/transaction.py` | stop wrapper lacks stop_requested's clock-went-back case, so Stop is ignored on the sudo route |
| `oneup/engine/transaction.py` | Stop during the lock wait of repo-disable is reported as a failed step |
| `oneup/engine/transaction.py` | removal-only transaction triggers the false progress-unrecognised hint |
| `oneup/engine/steps.py` | Exit status of the orphaned-package query is ignored, so a failure is silent |
| `oneup/engine/steps.py` | Packages from a source skipped this run are reported as having no active repository |
| `oneup/engine/steps.py` | fwupdmgr update exit 2 (no actions) is reported as a failed firmware update |
| `docs/reference/marker-protocol.md` | Doc-side: reference says Flatpak bytes is always 0, but the code sends the upper bound |
| `oneup/engine/actions.py` | a signal between the two grant installs strands the root-owned guard |
| `oneup/engine/actions.py` | account name not escaped for sudoers, and AUTH on is reported without checking |
| `oneup/engine/actions.py` | passwordless-unsupported code reused, so the window names the wrong cause |
| `oneup/engine/actions.py` | firmware count is 0 or 1 but is documented as exact |
| `oneup/engine/__main__.py` | duplicate-URL warning counts disabled repositories |
| `oneup/engine/__main__.py` | pre-update snapshot failure is reported without its cause |
| `oneup/engine/__main__.py` | doc side: ONEUP-0054 4.1.1 says run.state line 3 is --steps as given, code writes derived keys |
| `oneup/engine/proc.py` | BoundedBatch.kill signals process groups of children already reaped |
| `oneup/engine/proc.py` | Stop made after a clock step back is dropped once the clock catches up |
| `oneup/engine/runstate.py` | stop_since_begun lacks the clock-back handling stop_requested has |
| `oneup/engine/runstate.py` | go-ahead ignored after a clock step back, and the hold ends as ok |
| `oneup/engine/runstate.py` | non-UTF-8 log path raises UnicodeEncodeError and kills the run at the claim |
| `oneup/engine/__main__.py` | doc defect: ONEUP-0054 4.1.1 says run.state line 3 is --steps as given, code writes derived keys |
| `oneup/engine/parsers.py` | nothing_to_fetch treats a downgrade-and-remove plan as removal only |
| `oneup/engine/repos.py` | strict decode of the paused-sources record crashes runs when the file is damaged |
| `oneup/engine/repos.py` | lock holder name read strictly while privilege.py reads the same kind of file with errors=replace |
| `oneup/engine/repos.py` | repo_switched_off uses splitlines while the other .repo readers split on newline only |
| `oneup/engine/repos.py` | paused-sources record is not synced before the repository is disabled, so a power cut can lose it |
| `oneup/engine/repos.py` | an unreadable .repo file reads as not switched off, so the stranded alias is dropped |
| `oneup/engine/parsers.py` | kernel-longterm is missing from the kernel flavours in the reboot reason |
| `docs/specs/ONEUP-0259-package-model.md` | document side: INV-12 says Flatpak bytes is 0, contradicting sections 3 and 4.3 |
| `oneup/service/jobs.py` | 60 s checks on the only loop outlast the client's 30 s Read limit |
| `oneup/service/jobs.py` | stderr tail cut drifted from scrub.safe_cut and can expose a split private key block |
| `oneup/service/jobs.py` | run_captured timeout kills only the direct child, leaving root grandchildren |
| `oneup/gui/run.py` | on_error re-enables controls before ending the run, leaving Restart OneUp blocked |
| `oneup/gui/run.py` | Bar caption still says Starting or Checking after a failed start |
| `oneup/gui/run.py` | Check with a missing or garbled TOTAL is reported as up to date |
| `oneup/gui/run.py` | on_finished ignores QProcess exit status, unlike the sibling handlers |
| `oneup/gui/run.py` | Marker int() conversions lack whole_number's guard and one failure drops the rest of the read |
| `oneup/gui/run.py` | Restart button tooltip keeps an earlier run's service names |
| `docs/reference/marker-protocol.md` | Reference says the bar is set to index - 1, but it is now 0-1000 per step |
| `oneup/gui/auth.py` | sudo listing blocks the window thread and a timeout is reported as rule gone |
| `oneup/gui/paths.py` | log_dir_ready passes an existing folder that cannot be written |
| `oneup/gui/paths.py` | one python3 probe timeout disables the engine for the process lifetime |
| `oneup/gui/app.py` | failed hand-over to the running copy exits silently with no window |
| `oneup/gui/app.py` | UnicodeEncodeError on echo ends the headless reader and loses the notification |
| `oneup/gui/diagnostics.py` | host name inside a URL is not scrubbed from the diagnostics bundle |
| `oneup/gui/app.py` | public functions lack the type hints the Python standard requires |
| `docs/standards/files-and-naming.md` | standard says the window never imports oneup/engine, but it does |
| `oneup/gui/weekly.py` | last step skips successful runs, so a message neither shown nor kept is lost despite keep()'s promise |
| `oneup/gui/weekly.py` | a later week's kept message overwrites an unread one, and the shell write is not atomic |
| `oneup/gui/autostart.py` | a systemctl failure with empty output is read as timer off |
| `oneup/gui/autostart.py` | failed removal of the autostart entry is swallowed and the switch reads off |
| `oneup/gui/autostart.py` | dollar sign doubled in the ExecStart program path, which systemd does not undo |
| `oneup/gui/autostart.py` | weekly check and weekly update fire together and can give contradictory notifications |
| `oneup/gui/tray.py` | tray check interval stops counting during suspend |
| `oneup/gui/autostart.py` | autostart path ignores XDG_CONFIG_HOME |
| `oneup/gui/window.py` | Stop button's accessible name stays Stop the update when it reads Cancel or Stopping |
| `oneup/gui/window.py` | Followed run never marks unstarted steps as Waiting |
| `oneup/gui/window.py` | Closing before the position replay overwrites the saved position |
| `oneup/gui/window.py` | Quick show-hide-show lets the first timer consume the second show's position replay |
| `oneup/gui/window.py` | A maximised window's corner is saved as its normal position |
| `oneup/gui/placement.py` | Fallback timer consumes the placement action, so a late first Expose never replays it |
| `oneup/gui/window.py` | Closing to the tray leaves an open Settings dialog on screen |
| `oneup/gui/window.py` | Followed-run line splitting differs from the live path and can cut a marker short |
| `oneup/gui/symbols.py` | SymbolButton icon is not redrawn when the device pixel ratio changes |
| `oneup/gui/size_link.py` | size slot width uses the rounded measurement whole_width was written to replace |
| `docs/specs/ONEUP-0076-ringless-focus-cue.md` | document wrong: stale ThemeList focus-fill row contradicts line 310 and the sheet |
| `docs/specs/ONEUP-0027-themes.md` | document wrong: accent described as the row-hover gradient but paints only #Frame |
| `oneup/gui/theme_file.py` | file descriptor leaked when the path is a directory |
| `oneup/gui/theme_file.py` | lexists swallows EACCES, so remove claims success with the file still there |
| `oneup/gui/theme_manager.py` | setVisible(True) on a parentless widget shows a stray top-level window |
| `oneup/gui/theme_manager.py` | user-read lists joined with a literal separator instead of i18n.join_names |
| `oneup/gui/theme_manager.py` | failed save of an import shows a bare system error with no context or next step |
| `oneup/gui/theme_manager.py` | ambiguous button label 'Import' has no translator disambiguation |
| `oneup/gui/flatpak_details.py` | Installed versions merge user and system installations, giving a false 'nothing newer' |
| `oneup/gui/package_views.py` | _size_unknown misses removals known only by state, so totals say some sizes are not known |
| `oneup/gui/flatpak_details.py` | LookupError or ValueError from a bad XML encoding loses every catalogue in the batch |
| `oneup/gui/flatpak_details.py` | is_file() can raise EACCES inside _fetch and stop the system About fetch too |
| `oneup/gui/details_dialog.py` | Output of a zypper info killed at its deadline is parsed as complete, caching a cut description |
| `oneup/gui/details_dialog.py` | Baselines keyed by name let a remove row overwrite a new row of the same package |
| `docs/reference/marker-protocol.md` | Document wrong: says Flatpak bytes is always 0, contradicting its own section 4.12 |
| `oneup/gui/app_update.py` | after a run installs a newer oneup, manual check says the source doesn't carry it |
| `oneup/gui/app_update.py` | Update now silently does nothing when the running AppImage was moved or renamed |
| `oneup/gui/rollback.py` | thinning that finishes during a new run hides that run's warning and overwrites its status |
| `oneup/gui/rollback.py` | rollback, service-restart and reboot callbacks lack the isValid guard their siblings have |
| `oneup/gui/rollback.py` | quitting mid-thin or mid-restart kills the engine because it is a plain QProcess |
| `oneup/gui/repos.py` | repository dialog can be closed and reopened during an apply, allowing a second root apply |
| `oneup/gui/rollback.py` | a crashed rollback shows a signal number as an exit code |
| `oneup/gui/banners.py` | partial service restart is reported as nothing restarted |
| `oneup/gui/rollback.py` | rollback silently does nothing when the snapshot id is not a number |
| `oneup/gui/rollback.py` | rollback list row is an untranslatable f-string with a raw snapper date |
| `oneup/gui/i18n.py` | number() uses locale digits while %n counts use Western digits in the same window |
| `oneup/gui/repos.py` | repository dialog says repository where the wording standard requires source |
| `local-CI.sh` | INV-5 gate misses Qt.GlobalColor.* and numeric QColor() literals |
| `release.sh` | commit-failure message does not say the bump is staged, so the usual undo does nothing |
| `release.sh` | bump-failure message omits the partial bump and the discard command |
| `release.sh` | any --check-key failure is reported as a mismatched signing key |
| `release.sh` | --sign-only verifies against the working tree's public key, not the committed one |
| `local-CI.sh` | output claims GitHub CI verifies the AppImage; it only builds and publishes it |
| `docs/standards/security.md` | document still describes fixed temporary paths that local-CI.sh no longer uses |
| `bump.py` | unanchored [Unreleased] edit can hit prose instead of the heading |
| `packaging/appimage/hash-requirements.py` | each run silently accepts new files under unchanged pins |
| `packaging/rpm/oneup.spec` | root service writes unowned __pycache__ under /usr/share/oneup that survives removal |
| `.github/workflows/release.yml` | moved tag replaces the AppImage but leaves the stale signature attached |
| `docs/standards/workflow.md` | doc wrong: list of release.yml test gates omits the theme file suite |
| `docs/standards/security.md` | doc wrong: section 8.2 still says the AppImage build installs unpinned packages |
| `oneup/engine/actions.py` | failed guard install does not remove the guard; failed re-grant leaves the old drop-in live |
| `oneup/engine/privilege.py` | busy wait is sized for one dry run but a check now refreshes sources first |
| `oneup/engine/rootops.py` | repo-refresh output is matched in English without pinning the locale |
| `oneup/engine/actions.py` | account name is written unescaped into the sudoers rule |
| `oneup/engine/actions.py` | grant and revoke authenticate to polkit on the service route, then use bare sudo |
| `oneup/engine/repos.py` | sudo-route paused-sources record is ignored after switching to the service route |
| `oneup/service/jobs.py` | an exception while journalling stderr leaves the service Busy for good |
| `oneup/service/jobs.py` | stderr is cut before scrubbing without safe_cut's private-key handling |
| `oneup/service/jobs.py` | An error journalling stderr kills the waiter thread, so the job never ends and the service stays Busy |
| `oneup/service/jobs.py` | Captured checks may block the loop 60 s while the client's Read gives up at 30 s, failing a good commit |
| `oneup/gui/run.py` | Window promises a stop that cannot land when run.state could not be written |
| `oneup/engine/runstate.py` | Minute-stamped default log is shared by two runs, so a followed killed run can read as success |
| `oneup/engine/proc.py` | Interrupted BoundedBatch.collect signals process groups already reaped |
| `oneup/engine/proc.py` | Signal during a captured sudo call ends in PermissionError and exit 1 instead of 130 or 143 |
| `oneup/engine/runstate.py` | Documents describe a window Cancel for a hold that the window never sends |
