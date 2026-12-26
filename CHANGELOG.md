# Changelog

All notable changes to OneUp are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and OneUp uses
[semantic versioning](https://semver.org/).

## [Unreleased]

### Changed

- **An update no longer swaps a package for another supplier's version.** (ONEUP-0592)
  openSUSE advises against such swaps on Tumbleweed. When some packages cannot be
  updated yet, usually because Packman is ahead of openSUSE, OneUp updates
  everything else, names the ones it left alone, and tries them again next time.
- **Pressing Run just after Check for updates starts installing sooner.** (ONEUP-0384)
  When a check finished less than ten minutes ago, the update uses
  its lists instead of fetching them all again. If a software source has
  changed since, or a list could not be fetched, OneUp fetches them as before.
  This applies to OneUp installed from the openSUSE repository or the RPM; the
  AppImage's check does not fetch the lists.

### Fixed

- **What's new wears your theme and shows where the keyboard is.** (ONEUP-0622)
  The pop-up about a newer OneUp had a white box and plain buttons in every theme,
  and its buttons gave no sign of which one the keyboard was on.
- **Stop works when you press it just after Update.** (ONEUP-0594, ONEUP-0605)
  OneUp could say it was stopping and install everything anyway, when Stop came
  within two seconds of Update or while OneUp waited for another task to finish.
- **The warning's button does only what it says.** (ONEUP-0595)
  After a stopped or slow update, Show details could start a new update instead
  of showing the log.
- **An automatic update with no internet no longer switches your sources off.** (ONEUP-0596)
  With only one or two software sources, OneUp took every one of them for broken
  and tried again with none. It now says the network is the likely cause.
- **Logging out during an install no longer cuts it off part-way.** (ONEUP-0597)
  This could happen with the AppImage, or when OneUp asks for your password itself.
- **A kernel update is safer if OneUp's background service stops part-way.** (ONEUP-0598, ONEUP-0606)
  The install keeps its temporary folder, and OneUp no longer calls it a finished
  failure and starts the next step beside it.
- **Restart services can no longer hang on OneUp's own service.** (ONEUP-0599)
- **Weekly updates are no longer switched off by a hiccup.** (ONEUP-0607)
  When the background service gave no answer, OneUp read that as permission taken
  away and removed the weekly update.
- **Every updated Flatpak is listed as installed.** (ONEUP-0601)
  Of two versions of one app, only the first was.
- **A damaged file can no longer stop OneUp from opening.** (ONEUP-0608)
- **Removing leftovers and restarting services wait their turn.** (ONEUP-0609)
  With another program using the package system, they failed at once.
- **Turning Passwordless on or off can no longer be left half done.** (ONEUP-0614)
  A failed change removes what it wrote, closing OneUp lets the change finish, and the
  switch no longer shows off when nothing was changed.
- **A system update's closing words fit what it did.** (ONEUP-0612)
  A software source that could not be read is now said, removing packages is no longer
  called up to date, and a full disk is no longer blamed on openSUSE's servers.
- **Copy diagnostics attaches the update's own log.** (ONEUP-0602)
  It could attach the download size's log instead.
- **A Flatpak's change notes are read again for each update.** (ONEUP-0604)
- **Weekly updates start at the right time.** (ONEUP-0610)
  Turning them on again no longer runs one at once, and a run missed while the computer
  was off gives the network up to two minutes to come up.
- **Clearer for screen readers and in high contrast.** (ONEUP-0611)
  The second warning button and the lists in Settings are read out by name,
  switched-off buttons on a warning look switched off, and the mark half-way along the
  progress bar shows on the empty bar too.
- **A failed update names the software sources that could not be read.** (ONEUP-0612)
- **Several messages now say the right thing.** (ONEUP-0616)
  A low-disk warning stays on screen instead of being replaced at once. The
  repositories window says when a change cannot be undone, names a busy package system,
  and calls only openSUSE's own sources official. Open log file works for an update
  that was already running when OneUp opened.
- **The step that is running is highlighted.** (ONEUP-0603)
  Its row takes the theme's accent colour while it runs.
- **Leftover packages are found whatever a software source is called.** (ONEUP-0613)
  A "|" in a source's name made OneUp read the wrong column and refuse the list.
- **The background service stops promptly.** (ONEUP-0615)
  It could wait up to ten minutes for another program, and one rare fault left it busy
  until a restart.
- **The installed package always uses the system's own Python.** (ONEUP-0617)
  With another Python first on the PATH, OneUp could fail to start.
- **When a task fails, the log has the reason.** (ONEUP-0613)
  For leftover packages and firmware, the message pointed to the log, which had only a
  number. Removing leftovers is also no longer called failed when zypper only
  advises a restart.
- **A full disk no longer hides how an update ended.** (ONEUP-0612)
- **Changing the computer's clock can no longer start an update by itself.** (ONEUP-0615)
  A go-ahead left from before the change could be taken for a new one.
- **A Flatpak offered by two sources shows the right one's details.** (ONEUP-0616)
- **Show download size is switched off while an update or a check runs.**

### Security

- **The update engine no longer loads files from the folder OneUp was started in.** (ONEUP-0600)
  A file there with the name of a Python module would have been run.

## [2.3.0] - 2026-12-23

### Added

- **Make your own colour theme, or use one somebody sent you.** (ONEUP-0586)
  Settings, Appearance, has a new Your themes button. Save the theme in
  use as a file, change its colours in a text editor, and import it. OneUp
  tells you which colours are hard to read before it uses them, and
  Ctrl+Shift+T goes back to Follow system. The guide is
  docs/making-a-theme.md.

- **Choose how often the tray icon checks for updates.** (ONEUP-0279)
  Settings, Automatic behaviour, has a new button: the tray can check
  every 1, 2, 3, 6, 12 or 24 hours. It is still 6 hours unless you
  change it. A check only reads the update lists; it installs nothing.

- **A weekly update that cannot start now tells you.** (ONEUP-0593)
  If OneUp itself fails to start for the weekly check or update, you get a
  notification saying so. If your desktop cannot show a weekly message, OneUp
  keeps it and shows it the next time you open the window. Open OneUp once
  after updating to switch this on for a schedule you already have.

### Changed

- **The AppImage is built with Python 3.15 and Qt 6.12, the newest releases** (ONEUP-0585)

- **A long update takes less of your computer's time** (ONEUP-0550)
  Each line of progress costs the window far less to show, most of all in the
  Spotlight layout. Opening OneUp during a run is quicker too.

- **The window waits less at start-up and with long package lists** (ONEUP-0551)
  Reading the notes of 3000 packages held the window up for up to a fifth of a
  second, and now for about a quarter of that. Focus colours, the size strip and
  the weekly-timer checks are quicker too.

- **Copy diagnostics no longer pauses the window on a long log** (ONEUP-0555)

### Fixed

- **The README names the right helper for running the AppImage: fuse3, not libfuse2** (ONEUP-0582)

- **The Rail layout has its small "This run" heading** (ONEUP-0563)

- **A big package's download no longer looks stuck** (ONEUP-0588)
  While one large package came in, zypper printed only dots, and the window
  showed nothing until the package had arrived. The dots now show as they come.

- **A damaged state file can no longer stop OneUp from opening** (ONEUP-0497)

- **Checking for updates while an update is waiting keeps the download size** (ONEUP-0498)
  It used to be lost, and the window then said there was nothing to download.

- **Recenter says when the desktop does not let OneUp move its window** (ONEUP-0499)
  Elsewhere, a window too big for the screen is now kept on it.

- **The Tab key no longer stops on the icon and title in the About box** (ONEUP-0500)

- **Closing the window is quicker when the desktop is busy, and its place is saved on Quit too** (ONEUP-0501)

- **A weekly check or update that cannot start now sends a notification** (ONEUP-0502)

- **The chosen theme and the chosen restore point stand out in their lists** (ONEUP-0503)

- **The open theme list has no white band in a dark theme** (ONEUP-0587)

- **Two runs in the same second each keep their own log, and the AppImage repairs an incomplete copy of its engine** (ONEUP-0504)

- **When OneUp will not skip a source because its name looks unsafe, it says so** (ONEUP-0505)

- **The Passwordless box no longer promises firmware updates without a password** (ONEUP-0506)
  Firmware asks for permission in its own way, so it may still want your password.

- **If you switch OneUp off in your desktop's own autostart settings, it stays off** (ONEUP-0507)

- **Stopping the weekly update's service by hand no longer kills an update half-way** (ONEUP-0508)

- **A second click on Roll back cannot start a second rollback** (ONEUP-0509)

- **A stalled download of a new OneUp version gives up after 30 seconds of silence** (ONEUP-0510)
  It could wait for ever. A damaged reply from the server is now reported too.

- **The AppImage clears away the large file an interrupted self-update left behind** (ONEUP-0511)

- **A restart that failed part-way is no longer taken for one that worked** (ONEUP-0513)

- **Package details cope with odd data** (ONEUP-0514)
  An impossible size or date no longer breaks them, and a Flatpak's notes appear
  even when its source's list arrives late.

- **The weekly-check switch goes back to off when the check could not be set up** (ONEUP-0515)
  The tray icon also no longer starts a check while an update is running.

- **Skip this version works even if a check finishes while its box is open** (ONEUP-0516)

- **Restart services names any service it will leave alone** (ONEUP-0517)

- **Closing the window can no longer cut an update off when its log file could not be made** (ONEUP-0487)

- **The download and the install wait when another program is using the package manager** (ONEUP-0488)
  They used to fail at once. A paused software source is also switched back
  on more reliably at the end of a run.

- **A slow refresh that prints only dots no longer looks stuck** (ONEUP-0489)

- **The window and the system service agree on which services must never be restarted** (ONEUP-0490)

- **A helper program that overruns its time limit is ended with everything it started** (ONEUP-0491)

- **Stop and Update keep working after the computer's clock is put back** (ONEUP-0492)

- **The end of a run no longer leaves a stuck password refresh behind, and closes only its own password box** (ONEUP-0493)

- **The engine no longer gives a wrong count or a false all-clear** (ONEUP-0494)
  A check of only Leftover packages and Cache is refused, because neither can
  be checked ahead. A mistyped step name is said, the snapshot count leaves
  out the running system, and only Flatpak apps that can be listed are counted.

- **The system service recovers cleanly when it cannot start a job, and records every refused session** (ONEUP-0495)

- **An update that installed everything, but had a failing package script, is no longer reported as half done** (ONEUP-0479)
  The later steps now run, a restart is advised when one is needed, and a
  note says a package's own script failed.

- **After an automatic retry, OneUp no longer says nothing was installed when something was, and keeps what it had already downloaded** (ONEUP-0480)

- **A download ended by a stop signal is always reported as stopped, never as a clean finish** (ONEUP-0482)

- **A software source with a | in its name is refreshed like any other** (ONEUP-0484)

- **A damaged package list can no longer make the size lookup hang or fill memory** (ONEUP-0483)

- **Smaller gaps in the system and Flatpak steps** (ONEUP-0485)
  The weekly update no longer retries when a broken source could not be
  paused, and names that source. A failed clean-up of unused Flatpak runtimes
  is now said. An update that still needs another run is not called finished.

- **Flatpak download sizes show on systems that write numbers with a comma** (ONEUP-0486)

- **A second copy of OneUp no longer adds a second tray icon, or hides with no icon at all, when the first copy already holds the tray** (ONEUP-0467)

- **Check for updates now sees a new OneUp release** (ONEUP-0466)
  Check refreshed only the software sources set to refresh by
  themselves, and OneUp's own source is not set that way when added
  as the README said. So a new OneUp version showed up only once an
  update ran. Check now refreshes those sources too, and the README's
  install steps turn automatic refresh on.

### Security

- **Rolling back and changing software sources hand their values to the root command separately** (ONEUP-0570)
  A name or number can now never be read as part of the command itself. Both
  were already checked first, and still are.

- **Turning on Passwordless installs exactly the rule that was checked** (ONEUP-0475)
  The rule and its helper no longer pass through temporary files that
  another program of yours could change between the check and the install.

- **A leftover test setting can no longer choose which programs the no-password rule trusts** (ONEUP-0471)

- **Copy diagnostics and the system log hide a whole password, even one with an @ in it** (ONEUP-0476)

- **Copy diagnostics hides the short form of this computer's name, and folders named after your home folder** (ONEUP-0477)

- **A release is signed only when its AppImage is the exact file its own build made** (ONEUP-0473)

- **The AppImage build installs ready-made, hash-checked packages only** (ONEUP-0474)

- **The AppImage build's setuptools is 84.2.1, which clears a published advisory** (ONEUP-0478)

## [2.2.2] - 2026-12-03

### Changed

- **Checking for updates is about twice as fast: Flatpak's sources are asked at once, while the system check runs.** (ONEUP-0413)
  On a test machine with ten Flatpak sources, a check fell from about 4.4 s to
  about 1.8 s. The result is unchanged. The run's Flatpak step counts its apps
  the same faster way.

- **A large update no longer redraws the package lists for every line the engine prints** (ONEUP-0412)
  The lists now redraw once for each batch of lines, so a big run spends far
  less time redrawing: about six times less in the Rows layout.

### Fixed

- **Flatpak sizes show as ceilings: "up to" per app and for the step.** (ONEUP-0465)

- **Spotlight's percentage reads "100…" at 100%.** (ONEUP-0462)

- **A new package's notes say OneUp "could not tell which are new".** (ONEUP-0463)

- **Change notes garble non-ASCII names, e.g. "Dirk M�ller".** (ONEUP-0464)

- **The window no longer freezes for up to a second and a half when a large list of updates arrives** (ONEUP-0415)
  OneUp reads which versions are installed now, for the "What changed"
  notes, in the background instead of on the window's own thread.

- **The AppImage's icon file is now a PNG, which newer AppImage tools require** (ONEUP-0377)
  The tool that builds the AppImage has started warning that it will refuse an SVG icon; the build now makes a PNG from it.

- **The Settings switch now says "Start at login", which is when OneUp actually starts, as the README says.** (ONEUP-0438)

- **When zypper has to restart itself mid-update, the count of updated packages now includes both runs.** (ONEUP-0446)

- **Thinning restore points now says when one of snapper's two cleanups failed, even if the other removed some.** (ONEUP-0445)

- **A request that reaches the system service just as it closes for being idle is now answered, instead of waiting out its time limit.** (ONEUP-0447)

- **After an update fails, the window shows which software source OneUp is testing instead of looking frozen** (ONEUP-0442)
  OneUp tests each source in turn to find the one that broke the update, which can
  take minutes. The window now shows "Checking for updates from <source>" for each,
  with its timer, as it does during the normal refresh.

### Security

- **Copy diagnostics now also hides access tokens in web addresses, sign-in headers and private keys** (ONEUP-0450)
  Before, it hid your home folder, user name, computer name and passwords in web
  addresses. Everything after the `?` in a web address is now hidden too, as are
  `Authorization` and `Bearer` values and whole private-key blocks, so a bug report
  you paste in public cannot carry them.

- **On a packaged install, error messages written to the system log have secrets hidden first** (ONEUP-0448)
  When an update run through OneUp's system service prints an error, the service now
  hides web-address logins, tokens and keys before writing it to the system log, and
  writes it once the command has finished.

## [2.2.1] - 2026-11-30

### Changed

- **release.sh takes --yes for a run with no keyboard, and without it refuses up front instead of after the checks** (ONEUP-0460)

- **Restarting services after an update no longer asks for the password on a packaged install** (ONEUP-0459)
  On a computer with OneUp's system service, the Restart services button now asks
  the service, the same way the update does, so it needs a password only where the
  update did. The service checks every name again first. It restarts only a service
  that `zypper ps` says still uses replaced libraries, and never one your desktop
  session depends on. The AppImage still asks through pkexec.

## [2.2.0] - 2026-11-30

### Added

- **During the Flatpak step, OneUp shows roughly how much has downloaded, out of the most Flatpak says it might need.** (ONEUP-0456)

### Changed

- **The terminal fallback's `--help` lists `--hold` and `--emit-guard` as internal options** (ONEUP-0435)

### Fixed

- **During the Flatpak step, Spotlight no longer names an app that is only waiting its turn, and its Packages box shows the same count as the status line.** (ONEUP-0457)

- **The download figure no longer reads more than its total, such as 609.1 MiB of 609.0 MiB.** (ONEUP-0455)

- **Turning Passwordless on or off now asks for the password in a box that says so, not one saying it is for updating.** (ONEUP-0441)

- **The system update no longer fails when the desktop's updater (PackageKit) wakes up during a run** (ONEUP-0458)
  A zypper step that finds the package lock taken now waits for the other
  program to finish, up to three and a half minutes, and then runs again.
  Stop still ends the wait at once.

- **"Skip this source" now works on a software source set to `enabled=always`; before, it silently did nothing** (ONEUP-0433)

- **A run started with a mistyped step name no longer leaves a following window waiting for a step that will never run** (ONEUP-0436)

- **On a packaged install, cleaning up after a run no longer stops to ask for a password when the system service falls back to sudo** (ONEUP-0436)

- **The system service no longer shuts down for idleness while still answering whether you may update** (ONEUP-0436)

- **If the restart command cannot start, the box now says "systemctl could not be started." instead of "exit code -1"** (ONEUP-0436)

- **On KDE Wayland, Recenter keeps a window bigger than the screen on screen instead of pushing it off the top-left** (ONEUP-0436)

- **A package keeps its details mark even when a translation drops it** (ONEUP-0436)

- **The AppImage no longer re-reads its whole engine every time it checks the engine is there** (ONEUP-0436)

- **The "X of Y" download figure is now translated** (ONEUP-0436)

- **In the AppImage, "Open log file" opens the log again** (ONEUP-0453)
  Where the desktop opens text files in a Qt program such as Okular, that program
  crashed at start, so nothing opened.

- **"What's new" shows the newest release notes from the top** (ONEUP-0454)
  The notes used to open scrolled to the end.

### Security

- **Setting a broken software source aside now refuses a source whose short name is a number, which zypper could read as a different source's place in its list.** (ONEUP-0449)

## [2.1.0] - 2026-11-23

### Changed

- **The "Last run" line now says how the run ended first, then when** (ONEUP-0351)
  In a small window the line could be cut before the result. It now reads, for example,
  "Last run: errors · ⚠ overdue — 01 Oct 2026, 16:33 · 45 days ago", so a cut loses only
  the date.

### Fixed

- **Switching password-free updates off now asks for your password on every desktop** (ONEUP-0452)
  On a desktop session without the older X display, turning the setting off from the
  window failed with "Could not remove the authorization rule" instead of asking. It now
  opens the password box, as it already did on a standard Plasma desktop.

- **Fixes to the update engine and its terminal fallback from the code review** (ONEUP-0429)
  Pressing Ctrl-C or closing the terminal while packages download no longer leaves the
  download running on its own with the package manager locked. **If you use the
  password-free setting, it shows as off and needs switching on once more**: the fix
  changes the small helper that setting installs, and OneUp only trusts the helper it
  would install itself.
  The terminal fallback no longer lets a firmware update restart the computer in the
  middle of a run. It no longer says core packages were updated when a restart was left
  over from an earlier update, and no longer leaves a stale record behind when it is
  stopped while waiting for your go-ahead. A Flatpak version holding a "|" no longer
  garbles the update list.
  Neither engine now offers a rollback to a snapshot number that snapper did not really
  print. When a run cannot record itself, it now says that Stop cannot reach it, instead
  of going ahead in silence.

- **Checking for updates in the AppImage no longer says you have the latest version when a newer one is out** (ONEUP-0428)
  Right after a release, before it is ready for the AppImage to install, "Check for
  updates" said you were on the latest version. It now names the new version and says to
  check again later. A malformed release on GitHub can no longer make the check fail.

- **Smaller window fixes from the code review** (ONEUP-0427)
  Stopping an update part-way no longer hides the advice to restart when the steps that
  finished installed a new kernel or replaced libraries. Closing OneUp while it worked out
  the download size no longer cuts that check off before it could tidy up after itself.
  OneUp no longer quietly fails to open when it cannot set up the check that stops a
  second copy starting. Two copies started together at login no longer both start up
  before one gives way, and no longer both stay running. A damaged run-history file no
  longer stops the window opening, and the "Last run" day stays right after a time-zone
  change. A run started from a terminal still ends with its notification if the
  terminal is closed.
  Switching on automatic updates together with the password setting no longer, now and
  then, ends with the weekly update quietly not set up. A slow start no longer warns that
  automatic updates could not be turned off, and turns them on, when you never set them
  up. A weekly update that could not be set up shows one warning, not two, and asking
  for a change while another is still running now says so. The repository manager no
  longer changes a repository whose short name is a number, which could have hit a
  different one, and lists a repository whose name holds a "|" or an unusual character
  correctly. Copied diagnostics no longer let part of a password through when a long
  log is cut short. Start at boot now works from a folder whose name holds a quote mark
  or a backtick.
  During a busy update, a package's details are no longer read too late to tell which
  change notes are new. A Flatpak whose software source gives a release an impossible
  date now opens its details instead of nothing. In the card layout, the dot of the
  package installing now is hatched, as the size strip shows it.
  A text size typed into the settings file that OneUp does not offer now shows as Normal
  instead of leaving the window without its styling.
  The Restart services button now restarts only services that are running, so a wrong
  name in an update's report can no longer restart or power off the computer. On KDE
  Wayland, OneUp now waits a moment after its window appears before moving it back to
  where you left it, because the desktop undid a move made sooner, and a request to the
  desktop is no longer withdrawn before the desktop has acted on it. With only part of a
  translation installed, OneUp no longer shows its own text in one language beside
  buttons in another.

- **Smaller fixes to OneUp's system service from the code review** (ONEUP-0426)
  A software source the service was still trying to switch back on could be switched on
  in the middle of your next update, after you had switched it off for it. Starting a
  second copy of the service by hand no longer breaks an update the first is running. A
  password box that timed out no longer stays on screen, and one damaged record file no
  longer stops the service from starting.

- **Smaller engine fixes from the code review** (ONEUP-0425)
  Pressing Update while the download size was being worked out could, rarely, end with
  nothing installed and no error. Stopping OneUp while it asked about Flatpaks could leave
  that question running. One unusual character in a software source no longer loses
  every package's download size. A restart left pending by an earlier update no longer
  says this run updated core packages. A failed passwordless setup now says when it could
  not remove the helper it had installed, and the system service being busy is no longer
  reported as unreachable.

- **Running an update again no longer wrongly asks you to report a progress problem** (ONEUP-0444)
  When every package was already downloaded, such as on a second try after a failed
  update, OneUp said it couldn't follow the progress and asked for a report, even though
  the update itself was fine.

- **An update that includes 32-bit packages no longer stops part-way when OneUp's system service runs it** (ONEUP-0443)
  The service was not allowed to run 32-bit programs, so a package whose install
  script runs one (glibc-32bit does) was killed and the update aborted.

- **A package's name no longer decides which problem OneUp reports** (ONEUP-0422)
  An update that failed while installing a package with "timeout" in its name was
  told to check the internet connection, and a package named like a conflict could
  stop OneUp retrying a failed download. Removing an old kernel, or installing kernel
  headers, no longer reads as "a new kernel was installed".

- **A full disk no longer stops an update before OneUp can say why** (ONEUP-0423)
  If OneUp could not write its log, an update could end before it showed any message,
  and a running update could stall partway. The update now runs on and says the log
  is missing. Two small files OneUp keeps are now saved so a power cut cannot leave
  them empty.

- **Unattended updates and checks no longer wait for ever on a stuck system service** (ONEUP-0424)
  A scheduled update or check could hang with nobody watching if OneUp's system
  service stopped answering, and one stuck task inside the service could freeze it
  for everyone. Each wait now has a time limit, and Stop is heard while OneUp tests
  which software source failed.

- **"Skip & update the rest" now says so when a source would not switch off** (ONEUP-0421)
  If OneUp could not switch off the source you chose to skip, it went on updating with
  that source still on, and nothing said the skip had not happened. It now installs
  nothing, names the source, and asks you to run the update again.

- **When a check fails, OneUp no longer carries on as if the answer were "none"** (ONEUP-0420)
  If OneUp could not check which leftover packages have more than one version
  installed, it removed them anyway — and removing a kernel by name removes every
  installed version. It now removes nothing and says why. A list of leftover packages
  in a layout OneUp does not know is reported as unreadable, not as "nothing to
  remove". A package whose change notes could not be read now says so, instead of
  "This package has no change notes". A rollback whose helper crashed no longer
  claims to know which half failed.

- **Update no longer stops responding, or starts twice, when OneUp cannot save its go-ahead note** (ONEUP-0418)
  If you pressed Update while OneUp was working out the download size, and OneUp then
  could not write to its state folder, the error message could reappear over and over
  and two updates could start. Pressing Update again did nothing. OneUp now shows the
  error once and then tries to start the update the ordinary way.

- **A software source an interrupted update left off is switched back on by the next update** (ONEUP-0411)
  Without the system service (the AppImage, for one), OneUp being force-closed
  mid-update could leave a software source it had paused switched off. OneUp now writes
  each paused source down first, and the next update switches it back on.

- **A software source OneUp paused is switched back on even if its background helper crashed** (ONEUP-0406)
  OneUp's system service now writes down, in /var/lib/oneup, each software source it
  pauses for an update. If the service dies mid-update, even across a reboot, the next
  time it starts it switches those sources back on.

- **Stop works during a download even when OneUp's system service cannot be reached** (ONEUP-0409)
  If the system service failed just before the download and OneUp switched to asking
  for the password, the download ran without the part that listens for Stop.

- **On a computer set to forget the password quickly, an update from the window asks again instead of failing** (ONEUP-0405)
  Where the system forgets the administrator password within a minute, an update
  started from the window failed part-way with no password box. OneUp now shows its
  password box again when needed. With the setting at 0, that can mean several boxes.

- **Turning off automatic updates now says so if the weekly timer would not switch off** (ONEUP-0403)
  On a slow system the switch could read "off" while the weekly update timer kept
  running, even after password-free updates were turned off. The switch now stays on
  and OneUp says how to turn the timer off by hand.

- **While OneUp works out the download size before an update, you can cancel the wait** (ONEUP-0403)
  Pressing Update during the size check left the window waiting with no way out but
  quitting. A Cancel button now ends the wait without starting anything.

- **Smaller window fixes** (ONEUP-0403)
  Pressing Escape in the update window now cancels the download, not only hides it.
  A restart the computer refuses now says why. Starting two copies of OneUp at login
  no longer pops the window open. Screen readers now read the last-run line's date
  and outcome. Package sizes near 1 MB no longer lose a digit.

- **The window no longer reports results a run did not produce** (ONEUP-0400)
  Retrying only the failed steps could clear the tray's "updates waiting" count. An
  update that never started could say "All done". Packages an update removes no longer
  make sizes read "some not known", and their details now say they are being removed.

- **OneUp no longer says "up to date" or "0 B" when it could not tell** (ONEUP-0400)
  The download size could read 0 B when OneUp failed to read it. A Flatpak source that
  could not be asked could make a check or an update say "up to date". And an update that
  first updated the package manager itself could end saying "already up to date".

- **A system service that stops answering can no longer freeze OneUp or hold its root helper open** (ONEUP-0399)
  Every wait on OneUp's system service, on polkit and on systemd now has a time limit.
  Opening the window also waits less on the desktop's window manager.

- **When one of OneUp's helpers cannot start, the window no longer waits forever** (ONEUP-0398)
  The download-size link, the step list, the automatic-updates switch and the "thin
  snapshots" button could each stay stuck after a helper failed to start. Each now
  settles, and the snapshot button says what went wrong.

- **One damaged download cache file no longer breaks an update, a check, or every Flatpak's details** (ONEUP-0397)
  A corrupt compressed file in the package cache could crash the system step or the
  "updates available?" check. A corrupt Flatpak catalogue hid the details of every app,
  not just its own. Now OneUp skips the damaged file and carries on.

- **On a computer that lets OneUp block shutdown but not sleep, updates run again** (ONEUP-0395)
  OneUp holds off shutdown and sleep while it installs. Where it was allowed to block only
  one of them, the update silently never started. Now it runs without that protection.

- **Pressing Stop while OneUp is still asking for the password, or waiting for another program to finish, now stops the update** (ONEUP-0394)
  The Stop was ignored as a leftover, and the full update ran anyway. Now no step starts,
  and the window reports the run as stopped.

- **After a power cut, OneUp no longer follows an update that is not running** (ONEUP-0394)
  The window could mistake an unrelated program for the interrupted update, and stay
  locked until that program closed. It now checks that the program really is OneUp.

- **Two updates starting at the same moment can no longer both think they own the run** (ONEUP-0394)
  When that happened, Stop could stop working for whichever update was still going.

- **Pressing Stop or closing the window again while OneUp tidies up no longer leaves a skipped software source switched off** (ONEUP-0393)

- **Skipping a software source that was already switched off no longer switches it on at the end** (ONEUP-0393)

- **When the system service cannot switch a skipped source back on straight away, it keeps trying for up to ten minutes** (ONEUP-0393)

- **A long update started from the window no longer fails partway when sudo forgets the password** (ONEUP-0392)
  OneUp keeps the password fresh in the background, but from the window that refresh
  renewed the wrong entry, so after sudo's timeout every later step failed with "a
  terminal is required". The refresh now comes from the engine itself.

- **The tray's "Update now" no longer starts a second update over one already running** (ONEUP-0391)
  It used to wipe the running update's progress from the window. Now it just opens the window, which shows the update still going.

- **A check that fails no longer says "Everything is up to date"** (ONEUP-0391)
  If a check crashed or could not start, OneUp told you all was well and cleared the tray's count. It now says it couldn't check, and shows why when it knows.

- **Button text stays easy to read under the mouse pointer** (ONEUP-0391)
  The white text on the Run, Restart and Stop buttons was hard to read while hovered or pressed. Those colours are deeper now, in every theme.

- **A firmware update can no longer restart the computer partway through an update** (ONEUP-0391)
  OneUp now tells the firmware tool never to restart by itself. The summary still tells you when a restart is needed.

- **In the AppImage, links and the log file now open** (ONEUP-0383)
  "Open log file" and the About box's links did nothing, because the program that opens links crashed on OneUp's own bundled libraries.

- **Checking for updates no longer hangs on a Flatpak source that stops answering** (ONEUP-0387)
  The check now gives up on that source after 60 seconds and names it, as the update already did.

- **The weekly schedule settings can no longer freeze the window** (ONEUP-0387)
  If the system's user service manager stops answering, OneUp now stops waiting for it.

- **Closing OneUp during an update no longer stops the update** (ONEUP-0390)
  The warning promised the update would carry on in the background, but quitting ended it. Now it finishes on its own, as promised.

### Added

- **OneUp shows what's new in every version since yours, inside OneUp** (ONEUP-0112)
  When a newer OneUp is out, the banner's *What's new* button opens a window with each newer version's notes. Nothing opens a web page any more.

- **The AppImage updates itself** (ONEUP-0112)
  *Update now* downloads the new AppImage, checks its signature to prove it comes from OneUp's author, replaces the file and reopens OneUp. A download that cannot be proved genuine is never installed, and OneUp never asks for your password to do this.

- **After the System update installs a new OneUp, a "Restart OneUp" button loads it** (ONEUP-0112)
  Installed from the openSUSE repository, OneUp tells you when the software source has a newer OneUp, and offers to restart once the System update has installed it.

### Security

- **Settings read from the environment are checked before they reach root commands or timing loops** (ONEUP-0419)
  A leftover test setting could make "remember my authorization" name a helper file in a
  folder you own, which could then be swapped for anything. OneUp now refuses that. Bad
  timing values (zero, text, infinity) no longer make a background check spin at full
  speed, hang a download, or stop OneUp from starting; they fall back to the defaults.

- **Password-free updates now name only the system's own programs** (ONEUP-0408, ONEUP-0417)
  OneUp's password-free permission found programs such as zypper through your own
  folders first, so a program in ~/bin could have been given administrator rights.
  It now uses only the system's copies. If yours pointed elsewhere, the switch reads
  off and you turn password-free updates on again, once. The backup update script
  you can run in a terminal, `update_system.sh`, now does the same.

- **Tighter limits on what OneUp asks root to do, and a more private diagnostics report** (ONEUP-0401)
  Restarting services can now only restart services, never reboot the machine through an
  odd unit name. Leftover-package removal never removes a package installed in several
  versions, such as a kernel, by name. Copy diagnostics now hides your user name and any
  login in a software source's address.

- **Names and notes from outside OneUp are shown as plain text** (ONEUP-0396, ONEUP-0437)
  A software source's name or address, a package's details, and OneUp's own release notes
  could carry formatting OneUp never meant to show. Release notes could even name a file
  on your computer as a picture, which could freeze the window. Now none of that happens.

- **The AppImage is built only from fixed, checked versions of its packing tools** (ONEUP-0391)
  Two tools were downloaded at their newest version on every build, unchecked. Each is now a fixed version, and the build stops if a download does not match its recorded fingerprint.

## [2.0.0] - 2026-11-06

### Added

- **Developers can build the RPM from a commit and look inside it with one command** (ONEUP-0290)
  `packaging/rpm/inspect-rpm.sh list` prints every path the package installs; `cat PATH` prints one file. `--ref` picks the commit. The build runs in scratch space that is always removed.

- **Show an estimated time left while packages download.** (ONEUP-0318)
  While updates download, OneUp estimates how long is left.

- **Installed from the openSUSE repository or the RPM, OneUp asks for your password the way Discover does** (ONEUP-0249)
  OneUp now comes with a small system service that runs its update
  commands. It checks the same permission Discover checks when it
  installs updates: if Discover would ask for a password, OneUp asks
  too, once per update. These installs no longer have the
  "Passwordless" setting. OneUp offers once to remove an old one, and
  then says whether it went (ONEUP-0280). The AppImage keeps the
  "Passwordless" setting as before, and so does an install on a
  computer without PackageKit, which asks for the password the
  AppImage's way (ONEUP-0286).

- **Clicking a system package shows what it is and, once its new version has downloaded or installed, what changed in it.** (ONEUP-0260)
  A package OneUp can describe shows a small circled i after its name, in every
  layout; clicking it, or pressing Enter on it, opens the details. The
  package the keyboard is on is now highlighted while the list has focus.

- **Clicking a Flatpak app shows what it is and which versions are new** (ONEUP-0365)
  The details come from the app information Flathub (or the app's other source) keeps on your computer.
  Where the source lists notes for a version, they are shown too. Shared parts such as the KDE
  platform show only a short description, because their source lists no versions.

- **On a screen too small for the window, OneUp scrolls instead of squeezing** (ONEUP-0358)
  The package list used to be squeezed away on a small laptop screen or at the largest text. Now every part of the window keeps its size, and the window scrolls.

- **Three window layouts — Rows, Rail and Spotlight — to choose from in Settings, none of which moves or resizes while an update runs** (ONEUP-0239)

- **Each package in the list shows its download size, its source and, during an update, its progress** (ONEUP-0259)
  After Check for updates, each system package shows its old and new
  version, how much it will download and where it comes from (for
  example, Packman). During an update, each one reads waiting,
  downloading, downloaded, installed or removed as it happens, and
  "not changed" if the update finished without touching it. Flatpak
  apps show no size yet.

- **OneUp now deletes its own old update logs, after 30 days by default.** (ONEUP-0082)
  Settings → This machine → Keep logs picks 7, 14, 30, 90 or 365 days.
  The log of your latest update, and the log of a run still going, are
  always kept. The weekly background check no longer fills the log
  folder forever.

- **You can stop OneUp asking GitHub for a newer version as it starts** (ONEUP-0191)
  A new "New-version check" switch in Settings, on by default. Off,
  OneUp no longer contacts GitHub when it starts or at login; the
  "Check for updates" button in About still works.
- **OneUp is ready to be translated, including into right-to-left languages** (ONEUP-0032)
  Every sentence the window shows, speaks or sends as a notification
  can now be translated with a data file alone; OneUp itself still
  ships in English. The window mirrors correctly for Hebrew and Arabic
  (the on/off switches and the expand arrows included), and nothing in
  it stops Chinese, Japanese or Korean text from fitting. A test now
  runs the whole window mirrored on every push.

- **Eight colour themes, chosen in Settings** (ONEUP-0027)
  Settings gains a picker offering **Follow system** plus eight themes — four
  dark (Midnight, Carbon, Forest, Plum) and four light (Daylight, Paper, Sky,
  Sand). The choice applies at once, across the window and every open dialog,
  with no restart, and it survives one. Follow system keeps today's behaviour
  exactly, so nothing changes for anyone who never opens the picker.

### Changed

- **After the last package installs, OneUp says it is finishing up instead of looking stuck** (ONEUP-0363)
  While zypper runs its post-install scripts, the status and the step's badge say
  "Finishing up" rather than holding "Installing N of N". Stop stays greyed.

- **Removing leftover packages shows how far it has got** (ONEUP-0366)
  The step's bar fills by count, and the status says "Removing 12 of 48 packages",
  instead of a bar sliding back and forth.

- **The six project standards say they are OneUp's own, so the copied-standards check stops reporting them as copies** (ONEUP-0236)
  Each now carries an `OWNED-HERE` marker under its title. Nothing in the app changes.

- **The download size appears by itself where OneUp's system service needs no password** (ONEUP-0300)
  After Check for updates finds system updates, the total shows without a click. Where a password would be needed, the "Show download size" link stays.

- **Show technical log and Open log file are small buttons, not links** (ONEUP-0299)
  Turn the two text links at the bottom of the window into small buttons.

- **The password box says whose password OneUp needs** (ONEUP-0298)
  It now reads, for example, "OneUp needs the password for root to install updates." On openSUSE that is usually the administrator (root) password, not your own.

- **The finished line says how many leftover packages were removed** (ONEUP-0296)
  A run that only removed leftover packages used to end "already up to date". It now ends, for example, "All done. 3 leftover package(s) removed."

- **Package sizes print with one decimal place for KiB and MiB, as every sketch does.** (ONEUP-0325)
  Sizes like "15 MiB" will read "14.8 MiB", matching the approved pictures.

- **The footer is one summary line and a filled red Stop, as in the sketches.** (ONEUP-0317)
  The status under the bar is now one line, such as "System packages · Downloading 4 of 24 · 6 MiB of 18 MiB". If the server goes quiet, the warning ends that same line. While sources refresh, the line keeps its clock, so a slow mirror still looks alive. The separate liveness and caption lines are gone. "Open log file" appears only while the log is shown. Stop is a filled red button.

- **Spotlight matches the sketch: a large Now panel with three figure boxes, and clean Up next and Done lists.** (ONEUP-0316)
  The Spotlight layout now shows what is happening in large type ("Downloading libavcodec62"), with the package's description, the step's percentage, and three boxes for packages, download and time left. The step tiles use short names, and the two lists show their counts.

- **Rail matches the sketch: package cards in two columns, a coloured progress strip and a large heading with counts.** (ONEUP-0315)
  Rail now shows the running step's name as a large heading, how many updates there are and how much to download, and the done / now / to go counts on one line. The size strip's blocks are green when done and blue-hatched while downloading, and the legend says what a block is. Packages sit in two columns of cards: a state dot, the name and size, the versions, the source and the state, with a blue rim on the one downloading now.

- **Each step has a short description, and says Waiting until its turn comes** (ONEUP-0314)
  The five steps now read "Packages from your repositories", "Flatpak apps and runtimes", "Device firmware (fwupd)", "Dependencies nothing needs" and "Free up disk space". During an update, a step that has not started yet says "Waiting".

- **Rows highlights the package being downloaded now** (ONEUP-0313)
  Its row in the update list is filled in the selected tab's blue, in every theme, with its own look under high contrast, until that package has finished downloading.

- **Rows' update list shows each package on one line, with where it comes from in a small label** (ONEUP-0313)
  Each package's name is followed by its repository, such as "Packman", in a small rounded label, and the old and new versions line up in a fixed-width font. A long repository name is shortened; point at it to read it whole.

- **The chosen package tab is filled in blue, so you can see which list you are looking at** (ONEUP-0313)
  In the Rows layout, the selected tab (All, System or Flatpak) is now a solid blue shape and the others are plain text. With keyboard focus it turns a darker shade; high contrast keeps its own look.

- **Rows' package tabs show how many updates each holds** (ONEUP-0313)
  The tabs above the update list now read "All · 24", "System · 24" and "Flatpak · 0", and the total download size sits at the end of the same line.

- **The progress bars show the running step in two halves: downloading, then installing** (ONEUP-0309)
  The bar at the bottom of the window now follows the step that is
  running, instead of counting finished steps, so it moves while
  packages download. A notch marks where installing starts, and the
  step's label says which half it is in, for example "Downloading ·
  18%".

- **Each package's state is a symbol OneUp draws: a clock, a down arrow, a tick and so on** (ONEUP-0322)
  Rows and Spotlight show the symbol, as in the sketches. The word is still in its tooltip and read out by a screen reader. OneUp draws these itself because openSUSE's interface font has none of them.

- **Recenter is a small crosshair, and OneUp draws the Settings gear itself** (ONEUP-0320, ONEUP-0327)
  Recenter takes less room. The gear can no longer show as an empty box on a machine without a font that has one. A screen reader still hears "Recenter", and the tooltip is unchanged.

- **During an update, Stop stands alone where Run and Check were, as in the layout sketches** (ONEUP-0308)
  The space for the buttons keeps one size, so nothing beside it moves
  when an update starts or ends. In Spotlight the buttons sit at the end
  of the bottom line. Changing layout during an update no longer pushes
  Stop past the window's edge (ONEUP-0307).

- **The About window says OneUp is an independent project**
  It now reads: "OneUp is an independent project, not an official
  openSUSE or SUSE product, and is not endorsed by the openSUSE
  Project or SUSE." The README says the same.

- **The openSUSE repository has a new address** (ONEUP-0273)
  OneUp's package now lives in its own project on the openSUSE
  Build Service, home:milnet:oneup. The README gives the new
  address. The old home:milnet repository keeps getting OneUp
  updates until 2.0.0, so nobody is cut off; the README says how
  to move.

- **Scrollbars now follow the chosen theme** (ONEUP-0262)
  They were Qt's plain light-grey default in every theme. The handle now
  takes the theme's own boundary colour, clears 3:1 against every panel
  it sits on in all eight themes, and turns black or white with high
  contrast on. The small step arrows are gone; the wheel, the keyboard
  and clicking the empty track still scroll.

- **The weekly timers' notification is written by the app, not the engine** (ONEUP-0077)
  The weekly check and the weekly update now read what the engine
  reports and raise the desktop notification themselves. Each run
  also keeps its own log in OneUp's log folder, so a failure
  notification can name the file. The terminal and the system journal
  still show the whole run.

- **The engine sends codes, and the window words every message itself (ONEUP-0072, ONEUP-0108)**
  Step results, hints, fixes, "couldn't check" reasons and the reason
  for a restart now travel from the engine as short codes, and the
  window holds all the English. Nothing reads differently today; this
  is what lets the window be translated later. The old Bash engine is
  kept as a terminal tool only: run behind the window it no longer
  matches, and the window says it has no wording for what it reports.

- **OneUp now runs its updates with a new engine written in Python** (ONEUP-0054)
  The part of OneUp that does the actual updating has been rewritten in
  Python, the same language as the window, and the window now uses it for
  every update. It does the same five jobs in the same order and asks for
  your password once, as before. The AppImage runs it with your computer's
  own Python, which needs to be version 3.13 or newer; every supported
  openSUSE has it. The old engine, update_system.sh, still ships for now
  and can be run by hand in a terminal, but the window no longer uses it.

- **The window has been reworked so there is one obvious thing to press.** (ONEUP-0064)
  The title bar carries three buttons instead of four — Repositories has moved
  into Settings, which is now split into three tabs instead of
  being one long list. "Run selected updates" comes first in the button row, and
  "Stop" now takes the place of "Check for updates" while an update is running
  rather than sitting beside it. Clicking anywhere on a task's row turns that task
  on or off, instead of only the small switch at the far right. "Retry failed
  steps" has moved inside the warning that explains what went wrong, so the fix
  sits next to the problem — and that warning now appears whenever a step failed,
  which it did not always do before. Every button is now at least 24x24, and
  pressing Tab walks through the window in the order you see it.
- **You can now see where you are when using the keyboard.** (ONEUP-0076)
  Sixteen of the window's controls — including all five on/off switches — showed
  nothing at all when they had keyboard focus. Now every one of them fills in with
  a colour OneUp calculates from the colour it is covering, so it always stands out
  clearly, in both the light and the dark theme and in high contrast. Nothing draws
  a box or a ring around anything, which was the point. Two colours that were too
  faint to read properly in the light theme — the blue links, and the outline round
  the plain buttons — have been darkened to match, and dialogs no longer show up
  light grey in dark mode.
- **The app's code is now organised into small, focused files instead of one very large one.** (ONEUP-0034)
  Nothing about the app looks or behaves differently — the same window, the
  same wording, the same steps. Only where the code lives has moved, which
  makes future changes safer to make and easier to review.

- **Switching theme or text size does less work.** (ONEUP-0371)
  The window used to recalculate its whole layout dozens of times for one
  change; it now does it a few times. It looks the same afterwards.

- **A documented design for 2.0** (ONEUP-0057)
  Before 2.0's code was written, its design, its specs and the
  project's standards were written down and reviewed, under
  `docs/design/`, `docs/specs/` and `docs/standards/`. Nothing in the
  app changes from this entry.

### Removed

- **Retire the stopfg and stophov palette keys, which no stylesheet uses since Stop is filled.** (ONEUP-0326)
  Tidy away two colour settings the Stop button no longer uses.

### Fixed

- **Forcing the system-service route without python3-jeepney falls back to the password box instead of stopping with an error** (ONEUP-0378)

- **Every failed step now says something** (ONEUP-0338)
  A failed Flatpak, firmware, leftover or cache step, and a system failure with no known cause, now gets a plain sentence.

- **Rail keeps its words at Larger** (ONEUP-0354)
  "downloading" on a card and the done, now and to go counts are no longer cut off.

- **Closer to the approved pictures** (ONEUP-0355)
  Show technical log sits flush at the right, and Spotlight's main line is as large as its sketch.

- **Spotlight keeps whole sizes** (ONEUP-0356)
  A size such as "196.7 KiB" could read "196.7 K…" during a real update.

- **Counts read as English** (ONEUP-0353)
  The window, tray and notifications said "24 update(s)". They now say "24 updates" and "1 update".

- **Text size now reaches every button** (ONEUP-0352)
  Stop, Settings, About, the tabs and the log buttons stayed small at Large and Larger while the labels grew.

- **Spotlight shows the whole last-run line** (ONEUP-0350)
  It could read "Last r…" with empty space beside it. The line now has a row of its own, with Roll back.

- **Check counts every package the update will change** (ONEUP-0329)
  On a packaged install, Check now asks OneUp's system service to try the update without installing anything, so its count and package list include new and removed packages. One check on 23 October said 524; the update changed 953. Where that cannot run, such as the AppImage, the count says "at least".

- **The Flatpak step says which pass it is on and how far through it is** (ONEUP-0336)
  The status line now names the pass and how far through it is: "Updating your apps: 3 of 12", then "Updating system apps: 3 of 20", then "Removing unused runtimes". Flatpak reports downloading and installing as one, so the window says "updating".

- **The window's package counts and sizes agree with zypper during a parallel download** (ONEUP-0335)
  A total like 1.75 GiB no longer reads as 1.7 GiB. A package that has finished downloading and waits to install now counts as "to go", so "now" holds only what is downloading. During an update, the package count no longer climbs as zypper names more packages (642, then 927, then 931 on 23 October): the update first tries itself without installing anything, so the list starts with every package it will change, and shows removed and new packages as what they are.

- **When the password box cannot start, OneUp says so and names the command** (ONEUP-0337)
  A half-finished Qt update can stop the password popup from starting. OneUp now says so and gives the command to finish the update in a terminal, with Copy command. This covers the password box, not the system service's permission prompt.

- **A system update that fails part-way ends the run, and says so** (ONEUP-0330)

- **After a half-finished system update, OneUp says the system is partly updated** (ONEUP-0331)
  It warns not to restart yet, and says to run the update again or finish it in a terminal with the command it names.

- **An rpm install failure is no longer called a package conflict** (ONEUP-0332)

- **No "approve the password popup" when no popup is coming** (ONEUP-0333)
  Through OneUp's system service, or with Passwordless on, the window says "Starting the update…" instead.

- **A package's details open even when its text is not plain UTF-8** (ONEUP-0334)

- **The outline around "Retry failed steps" is easier to see on the amber warning strip** (ONEUP-0123)
  In the four dark themes the button's thin border was too faint against the strip's amber tint. It now stands out from it at 3:1 or better, the level WCAG asks of a control's edge. The light themes already did and are unchanged.

- **The lists of updates now grow with Text size, like the rest of the window** (ONEUP-0323)
  Choosing Large or Larger used to enlarge every label except the package lists in all three layouts. They now follow it; at Normal they look as before.

- **No blue box round a button's label when it is reached with the Tab key** (ONEUP-0304)
  On desktops where OneUp runs Qt's Fusion style, a button, tab or list focused from the keyboard drew a translucent box round its text. Focus is shown by the control's colour alone, as designed.

- **The words stay on "Installing" once the bar is in its install half** (ONEUP-0322)
  A late download line made the badge read "Downloading · 75%" on a bar past halfway. It could also bring back the time left.

- **Spotlight's and Rail's step names are shown whole** (ONEUP-0322)
  A rounding error cut them short by an ellipsis: "Firmwa…" and "Leftove…" at any text size in Spotlight, and "Leftover packages" at Larger in Rail.

- **Spotlight's Packages box counts up when the total is not known** (ONEUP-0322)
  During zypper's preload it said "not known". It now says "37 so far".

- **Settings, Recenter and About are the same height** (ONEUP-0324)
  Settings stood a little taller than the other two header buttons, because its gear symbol comes from a different font. All three now line up.

- **Spotlight's package lists no longer scroll sideways** (ONEUP-0312)
  A long line in the Up next or Done list is now shortened to fit, instead of making the list scroll sideways.

- **The package list always shows a few packages, even in the smallest window** (ONEUP-0310)
  In Rows the list of updates could shrink to a single row. Now Rows always shows at least three packages, Rail three rows of cards, and Spotlight six lines in each of its lists.

- **In the Rail layout the step names are no longer cut short** (ONEUP-0311)
  The rail measured the on/off switch beside each name as having no width, so it came out too narrow and the names were shortened with "…". It now makes room for the switch.

- **The finished line says what was installed from each source** (ONEUP-0288)
  For example: "All done. 126 system package(s) installed. 3 Flatpak app(s)
  updated. Firmware updated." It used to give one number for system packages
  only. That number also left out packages new to the system, such as a new
  kernel.

- **Check for updates works straight after the download size is shown** (ONEUP-0266)
  It used to say the size was still being worked out, and refuse, for up
  to two minutes after the size appeared. Retry failed steps still waits
  then, and now says why.

- **The progress bar's fill is easy to see in the four light themes** (ONEUP-0198)
  Daylight, Paper, Sky and Sand fill the bar in a deeper blue-to-teal, so it
  stands out from its pale track at better than 4:1 instead of about 1.4:1.
  The dark themes are unchanged.

- **The Stop button no longer shrinks when it replaces Check for updates.** (ONEUP-0240)
  Both buttons now keep one width, so the Run button beside them no longer
  grows and shrinks as an update starts and ends. Stop keeps its red.

- **The key-import dialog and the package-conflict hint say "source", like the rest of the window** (ONEUP-0256)
  They were the last window messages still saying "repository" or "repo".

- **Engine tidy-ups: exact log path, a hold that ends on time after sleep, and no lost repository after an interrupted cleanup** (ONEUP-0188)
  The run record now keeps the `--log=` path exactly as given. The two-minute
  wait after "Show download size" counts real time, so a laptop put to sleep
  mid-wait no longer keeps the update permission open past it. A mistyped
  `ONEUP_HOLD_SECONDS` falls back to two minutes instead of stopping the
  engine. A cleanup cut short still re-enables every source it set aside,
  and repository files with accented names survive the download retry under
  a non-UTF-8 locale. A snapshot listing ending in an error is no longer
  reported as a restore point, and `--help` lists `--size=system`.

- **A warning's button always matches the warning above it** (ONEUP-0154)
  After a "too many restore points" or "duplicate source" notice, a later
  warning no longer keeps the earlier button underneath it. And a run that
  finishes while OneUp is hidden in the tray keeps its real warning and
  button instead of a general "Some steps did not finish".

- **Thinning old snapshots now tells you how it went** (ONEUP-0230)
  A short message says how many restore points were removed, that none
  needed removing, or that it did not work and where the log is.

- **Offline, the firmware step no longer says "up to date" from an old firmware list** (ONEUP-0222)
  When the latest firmware list can't be downloaded, OneUp now warns that
  the firmware check used the last list downloaded, and to check your
  connection. The firmware tool also can no longer stop a terminal run
  with a question nobody can see.

- **The signing-key messages say "source", like the rest of the window** (ONEUP-0218)
  When a source's signing key is out of date, or is still refused after
  importing keys, the message no longer uses the word "repository".

- **The window opens where you last left it, including after a restart, on KDE Wayland** (ONEUP-0246)
  Wayland never tells an app where its window is, so OneUp now asks
  KDE for the position when the window hides or quits, and asks KDE to
  put it back when it opens. Quitting from the tray menu also saves the
  window's size and position now; before, only closing the window did.

- **Pressing Update after "Show download size" carries on from the size check instead of asking for your password again** (ONEUP-0238)
  The window now recognises the size check it started. While it
  waits for that check to finish, it says what it is waiting for and
  how long it has waited so far.

- **A weekly update you stopped no longer says "Already up to date"** (ONEUP-0074)
  It now says the update was stopped and points at the log. A weekly
  check that could not read a software source now says so, instead of
  staying silent.

- **Two test runs at once no longer fail each other** (ONEUP-0203)
  Running the pre-release test gate twice at the same time on one
  computer made one of them report a failure that was not real, and could
  stop a background helper the other run needed. Each run now keeps its
  own logs and checks only its own helpers.

- **The window can no longer stop following a run because of one odd character** (ONEUP-0153)
  A numeric field in an engine message was checked with a test that accepts
  characters the conversion to a number then rejects — a superscript digit, for
  instance. The window stopped reading the rest of the run when one arrived. The
  same gap let such a character reach the system rollback command.

- **The two engines no longer disagree about where a line ends or what a counter looks like** (ONEUP-0152)
  The new Python engine treated a stray carriage return as a line break where the
  original does not, which could invent a reason for the "restart needed" notice.
  Its progress-counter pattern also accepted a trailing newline the original
  rejects, and a message could be split into two by a line break in its text.

- **The check that keeps the engine and its contract in step now covers the Python engine** (ONEUP-0151)
  The documentation check compared the message contract against the original
  engine only, so the Python one was ungated. It now reads both and additionally
  reports any message one engine sends and the other does not.

- **A rejected request to start the update is now reported, not shown as success** (ONEUP-0150)
  If the instruction to start the update after checking its size was
  rejected as invalid, OneUp used to report a clean finish for an update
  that never ran. It now says the request could not be verified, changes
  nothing, and asks you to press Update again.

- **A full disk no longer produces an endless stream of error boxes** (ONEUP-0156)
  If OneUp could not save the instruction to start the update, it showed a
  warning and then tried again several times a second, so the warning kept
  coming back. It now warns once and starts the update the ordinary way.

- **The update engine copes with a full disk, an odd character and a close-run timer** (ONEUP-0176)
  A full disk while writing the update's log no longer stops the update
  half-way. One character the terminal could not display no longer made the
  window think the update had frozen. And a command that finished just as
  its time limit ran out is no longer reported as having timed out.

- **A bad keep-alive interval no longer makes the engine spin** (ONEUP-0175)
  An invalid ONEUP_KEEPALIVE_SECONDS used to make the credential keep-alive
  retry non-stop for the whole run. It now falls back to the default.

- **The words on the progress bar were too faint to read against the coloured fill** (ONEUP-0163)
  "Downloading 12 of 141 packages" and the rest of the running commentary
  were printed across the middle of the progress bar, on top of its blue
  fill, where they were far too faint to read — worse the further the bar
  filled. The words now sit on their own line just under the bar, where
  they read clearly in every theme. The bar keeps its full colour.

- **Asking for the download size with no step name started a full update** (ONEUP-0173)
  Running the engine with `--size=` — the flag with its value left off —
  did not quote the price of an update. It installed one. The flag is now
  refused, like any other option OneUp does not recognise. This only ever
  affected the command line: the window always names a step.

- **A stalled software source can no longer hang a run with nothing on screen** (ONEUP-0172)
  When an update fails, OneUp re-checks each source to find the culprit. That
  re-check had no time limit and its output went nowhere, so a crawling mirror
  could hang the whole run showing nothing — on precisely the path taken when
  something is already wrong. Two copies of OneUp started at the same moment also
  no longer both keep running.

- **The "still working" line now appears while checking for updates, not only while installing** (ONEUP-0170)
  That line is what tells a slow server apart from a frozen app, and checking for
  updates is exactly the phase it was written for — but it was switched off there,
  behind a progress bar that animates whether or not anything is happening. A run
  that set a software source aside also now says so in its summary instead of
  finishing with a plain "All done".

- **Screen readers now speak the actual message instead of a fixed word** (ONEUP-0169)
  The status line and the warning banner each carried a permanent accessible name,
  which replaced their text for assistive technology — so a reader announced
  "Current status" or "Warning" for every run summary and every warning, never the
  message itself. The links in the About box can also now be reached from the
  keyboard; there was no other way to open them.

- **The progress caption is readable in high contrast, and faint borders were darkened** (ONEUP-0168)
  In high-contrast mode the words on the progress bar were painted the same colour
  as the bar's fill — white on white — so they vanished exactly when the bar
  filled and showed the final message. Separately, the outline on quieter buttons
  fell below the readable minimum wherever it sat on a row rather than a card, and
  the amber "theme could not be applied" note fell below it on light themes.

- **Stopping during a retry is no longer reported as a completed update** (ONEUP-0167)
  When OneUp sets a broken software source aside and retries, stopping during that
  retry was reported as "N packages updated", with a restart advised, for an
  update that installed nothing.

- **Steps no longer say "up to date" when they could not check** (ONEUP-0166)
  Firmware, leftover-package and Flatpak checks reported "up to date" when the
  underlying tool failed to answer at all — a stopped firmware service, a held
  package lock — which is the one answer an update checker must never give. They
  now say they could not look. A successful update that zypper reports with an
  advisory code ("a restart is advised") is also no longer recorded as a failure.

- **The computer can no longer be shut down mid-update on the usual update path** (ONEUP-0165)
  OneUp asks the system to hold off a shutdown or reboot while it is installing.
  That hold was skipped whenever you checked the download size first — which is
  what the Update button does — so the very path most people take was unprotected.
  Interrupting an update part-way can leave packages half-installed.

- **Changing the colour theme no longer starts an update** (ONEUP-0164)
  With the tray icon enabled, picking a theme in Settings called the tray menu's
  "Update now" action instead of redrawing the tray icon — so it un-hid the window
  and began a full system update you had not asked for. Doing it while an update
  was already running started a second one.

- **Text and controls that were too faint to read reliably** (ONEUP-0027)
  A contrast check now measures every colour pair in every theme, and it found
  three nobody had measured before. The Run button's white label sat at 2.63:1
  on its own fill and the Restart button's at 3.06:1, where 4.5:1 is the
  standard for text; both button fills are slightly deeper now. The tray's
  "updates waiting" badge was hard to see on a light desktop at 1.79:1 and has
  been darkened. Also fixed: the light theme's "last run" line and its warning
  text, and the white bar-and-circle on the on/off switches — the cue that tells
  you a switch's state without relying on colour, which was the weakest thing on
  screen at 2.10:1.

- **One password box instead of two when you check the download size first.** (ONEUP-0044)
  If you pressed **Show download size** and then started the update, OneUp asked for
  your password twice — sometimes with both boxes on screen at once. It was running
  the updater twice over: once to weigh the download, once to install it, and each
  run asked for its own password. Now the first one stays open and waits, so the
  update it starts is the same run you already approved, and you are asked once.

  Nothing changes if you do not use Show download size. If you take more than two
  minutes to decide, or close the window, OneUp simply goes back to the old
  behaviour and starts a fresh run when you press Update.

- **OneUp now respects `XDG_STATE_HOME`, the standard setting for where apps keep their working files.** (ONEUP-0059)
  If you have not set it, nothing changes: OneUp keeps using
  `~/.local/state/oneup` as before. If you have, it is now honoured — by both
  the window and the update engine together, so stopping a run and following
  one keep working.

### Security

- **The AppImage build installs exact versions of PySide6 and PyInstaller.** (ONEUP-0060)
  A rebuilt release now bundles the same toolkit it shipped with, and
  the release is tested on that toolkit.

- **Passwordless setup names the real account** (ONEUP-0148)
  Turning on passwordless updates now writes its permission for the account
  you are actually signed in as, even if the environment claims otherwise.

- **Package names from the system are checked before reaching a privileged removal** (ONEUP-0171)
  The list of leftover packages is parsed out of another tool's output, and was
  handed to a privileged removal command without being checked. It is now
  validated, and the step refuses outright rather than removing part of the list.

- **The downloadable AppImage is now built from exactly pinned tooling** (ONEUP-0137)
  The three GitHub building blocks that assemble a release were named by a
  moving label, so their authors could have changed the code behind them at any
  time without the build noticing. Each is now named by its exact contents. The
  build also no longer keeps its access token lying around after it has finished
  checking out the code.

## [1.4.12] - 2026-11-05

### Fixed

- **Updating over SSH with no desktop asks for the password in the terminal** (ONEUP-0360)
  OneUp could ask for the password only in a window. Over an SSH login with no desktop that window cannot open, so every update failed. It now asks in the terminal there. With a desktop, OneUp still shows its password box.

- **The "Last run" date uses your language's name for the month** (ONEUP-0182)
  The date on the last-run line always showed the English month name, whatever language your computer uses. It now uses your language's, in the same day, month, year order as before.

- **The progress bar's fill is easy to see in the light theme** (ONEUP-0198)
  The light theme fills the bar in a deeper blue-to-teal, so it stands out from its pale track at better than 4:1 instead of under 2:1. The words on the filled part turn white so they stay readable. The dark theme is unchanged.

## [1.4.11] - 2026-11-01

### Fixed

- **Pressing Stop during a retried download no longer says the system was updated** (ONEUP-0341)
  With "skip a broken source" on, a Stop during the second download attempt ended the step as "packages updated", though nothing was installed. It now says the update was stopped before installing anything.

- **OneUp says when it could not list leftover packages** (ONEUP-0342)
  When the package manager was busy or a source was broken, the leftover-package step said "nothing to remove". It now says it could not list them.

- **No garbled characters in OneUp's messages** (ONEUP-0343)
  A dash or accented letter that arrived in two pieces showed as "��". It now shows correctly.

- **A read error no longer stops a running update** (ONEUP-0344)
  OneUp treated any error from the update process as a failed start, which could end an update that was still running.

- **Updating only some things no longer makes the tray say "up to date"** (ONEUP-0345)
  The tray icon now changes only after a run or check that covered system packages, Flatpaks and firmware.

- **Reopening OneUp during an update no longer misreads its progress** (ONEUP-0346)
  A window following an update started earlier could read a line the update was still writing. It now waits for each line to be complete.

- **Less work on each download-size check** (ONEUP-0347)
  The check that runs every few seconds during a download now reads each file once instead of twice.

- **When the password box cannot start, OneUp says so and names the command** (ONEUP-0337)
  An update that stopped part-way through the Qt libraries can leave the password box unable to start, and OneUp then said only "Authentication failed or cancelled". It now says the box could not start and gives the command to finish the update in a terminal, with a Copy command button.

- **A system update that fails part-way ends the run, and says so** (ONEUP-0330, ONEUP-0331)
  When rpm had already updated some packages and then failed, OneUp went on to Flatpak and would have removed leftover packages from a half-updated system. It now stops there, advises no restart, and its warning says the system is only partly updated: run the update again, or finish it in a terminal with the command it names.

- **An rpm install failure is no longer called a package conflict** (ONEUP-0332)
  Every update prints "Checking for file conflicts", which made any late failure read as a conflict with a third-party source. When rpm fails before changing anything, the hint now names the package that could not be installed.

- **No "approve the password popup" when Passwordless is on** (ONEUP-0333)
  With Passwordless on no popup comes, so the status line now says the update is starting.

- **The log says when the list of services to restart could not be checked** (ONEUP-0295)
  Without the lsof package, that check failed in silence. The log now says so and names the package; the RPM recommends lsof so it is installed by default.

- **No blue box round a button's label when it is reached with the Tab key** (ONEUP-0304)
  On desktops where OneUp runs Qt's Fusion style, a button focused from the keyboard drew a translucent box round its text. Focus is shown by the button's colour alone, as designed.

- **The count of installed updates includes new packages** (ONEUP-0288)
  A run that added packages new to the system, such as a new kernel, left
  them out of the finished line's count. A run with 122 upgrades and 4 new
  packages said 122; it now says 126.

- **The progress line stops naming a repository once packages download** (ONEUP-0284)
  Through the whole download and install, the line under the status
  kept saying "Fetching" the last repository OneUp had checked, with
  a clock still counting from it. That check had long finished. The
  line now shows only the download's own progress.

## [1.4.10] - 2026-10-14

### Changed

- **The openSUSE repository has a new address** (ONEUP-0273)
  OneUp's package now lives in its own project on the openSUSE
  Build Service, home:milnet:oneup. The README gives the new
  address. The old home:milnet repository keeps getting OneUp
  updates until 2.0.0, so nobody is cut off; the README says how
  to move.

### Fixed

- **Stopping during the download is reported as a stop, not a failure** (ONEUP-0275)
  Pressing Stop while packages downloaded made OneUp say the
  system update had failed, with a red Failed badge. Nothing had
  gone wrong and nothing was installed. It now says it stopped.

- **The signing-key hint appears only for a real signing-key problem** (ONEUP-0276)
  When an update that included a package with "gpg" or "key"
  in its name failed for another reason, OneUp blamed an
  out-of-date signing key and offered to import keys. It now
  offers that only when zypper reports a key or signature
  error, and names the real cause otherwise.

- **The download figure reaches the end when some packages were already downloaded** (ONEUP-0093)
  After a stopped run, packages already downloaded were left out
  of the running figure but not out of the total, so it lagged
  and could never reach the end. They now count as downloaded.

- **A run that updated only Flatpak apps no longer says nothing was needed** (ONEUP-0277)
  After installing Flatpak updates and no system ones, OneUp
  said everything was already up to date. The window, the
  summary and the desktop notification now say updates were
  installed.

## [1.4.9] - 2026-10-13

### Fixed

- **The GitHub release page lists what changed again** (ONEUP-0271)
  1.4.7 and 1.4.8 went out with only a "Full Changelog" link on
  their GitHub release page. Each release page now shows that
  version's section of this changelog.
- **A stuck release build now fails within 30 minutes** (ONEUP-0116)
  The 1.4.6 build stalled and sat for six hours before GitHub gave
  up, so the download waited on someone noticing. A stalled build
  now stops after 30 minutes, and running it again publishes it.

## [1.4.8] - 2026-10-13

### Fixed

- **Outlined buttons are easy to read in the light theme** (ONEUP-0270)
  Buttons with an outline, such as "Check for updates", turned the dark
  theme's pale blue in the light theme when pointed at, switched on or
  reached with the Tab key, and were hard to read. The light theme now uses
  a darker blue for both the text and the outline, so the outline also
  stands out more clearly when a button has keyboard focus.

- **Blue links are easy to read in the light theme** (ONEUP-0269)
  Links such as "Show download size" used the dark theme's pale blue in the
  light theme too, and were hard to read on the light background. The light
  theme now has its own darker blue, which turns darker still under the mouse
  or when the link has keyboard focus.

- **The "Show download size" link is readable again on the opened System row** (ONEUP-0237)
  The opened package list sat on the row's blue-to-teal edge colour instead
  of the row itself, so the blue link almost disappeared, and more so under
  the mouse. The list now sits on the row's own background.

- **A run no longer offers a restore point that does not exist, and the terminal help lists --size** (ONEUP-0188)
  When snapper created a snapshot without printing its number, OneUp read the
  number from snapper's list, and an error line there was reported as a
  snapshot to roll back to. Only a number is accepted now. `--help` also
  describes `--size=system`, which works from a terminal and was missing.

- **Five small window fixes: safer restart questions, honest results, no stuck buttons** (ONEUP-0183)
  Pressing Enter on "Restart now?" or "Restart services?" now picks No,
  never Yes. A download size is no longer missed and shown as "Nothing to
  download". If the password helper (pkexec) is missing, the Repositories,
  roll-back and passwordless buttons now say so instead of greying out for
  good. A run that finishes while OneUp is following it is no longer
  recorded as failed. Repository names and other text from the update now
  always show exactly as written.

- **A warning's button always matches the warning above it** (ONEUP-0154)
  After a "too many restore points" or "duplicate source" notice, a later
  warning — a failed download, say — no longer keeps the earlier button,
  such as "Thin snapshots…", underneath it.

- **Offline, the firmware step no longer says "up to date" from an old firmware list** (ONEUP-0222)
  When the latest firmware list can't be downloaded, the step now says
  "up to date as of the last check" and warns you to check your connection.
  The firmware tool also can no longer stop a terminal run with a question
  nobody can see.

- **Three buttons showed a stray underline where an "&" belongs** (ONEUP-0251)
  "Roll back & reboot", "Import signing key & retry" and "Skip … &
  update the rest" now read as written, instead of "Roll back _reboot"
  and the like.
- **Small messages now open over the OneUp window, not in the corner of the screen** (ONEUP-0247)
  On Wayland, short notices such as "You're on the latest version"
  appeared at the top-left of the screen, away from the window.
- **A window you moved stays where you put it when a message appears** (ONEUP-0254)
  On Wayland, opening any message or dialog pulled every other open
  OneUp window, such as Repositories, back to the middle.
- **The window no longer stutters during a big download** (ONEUP-0155)
  It re-measured the whole package download folder on every progress
  update, several times a second. It now measures it once every five
  seconds, as the download figure always updated.

## [1.4.7] - 2026-10-10

### Fixed

- **The release build finishes again, so this version gets a GitHub release page and an AppImage** (ONEUP-0243)
  1.4.6's build froze on one test that behaved differently on the
  older Linux the build machine uses, so 1.4.6 never appeared on
  GitHub. The app itself is unchanged from 1.4.6; only that test was
  fixed.

## [1.4.6] - 2026-10-08

### Fixed

- **The words on the progress bar are readable again where the bar is filled.** (ONEUP-0214)
  They were pale grey on bright blue in the dark theme, and white on
  white in high contrast. They now turn dark wherever the bar has
  filled, and keep their usual colour on the empty part.

- **The Stop button greys out while packages install** (ONEUP-0095)
  Installing packages cannot be stopped safely part-way, so a click on
  Stop then did nothing until the step ended. Stop now greys out while
  packages install, says why when you point at it, and comes back as
  soon as the step finishes.

- **An update that first updated zypper itself now finishes the rest** (ONEUP-0234)
  When zypper updates itself it asks to be run again for the remaining
  updates. OneUp now does that once, instead of stopping there and
  reporting the step as failed.

- **An update that stops on a package conflict now says so** (ONEUP-0227)
  When the package manager could not work out how to update because of
  a conflict, often caused by a third-party source, OneUp showed no
  explanation. It now gives the same advice as for other conflicts:
  check the log, and you may need to turn off the conflicting source.

- **OneUp no longer claims it kept downloaded packages when nothing was downloaded** (ONEUP-0228)
  After a failed update OneUp kept the downloaded packages for a retry
  and said so, even when the update failed before anything had
  downloaded. It now keeps them, and says so, only when a download had
  actually started; otherwise it cleans up as normal.

- **"Restart services" now tells you whether it worked** (ONEUP-0229)
  Clicking "Restart services" gave no sign of what happened. A short
  message now says the services were restarted, or why they were not,
  for example that the password prompt was closed.

- **The window no longer blames the server when an update is just busy writing to a slow disk** (ONEUP-0232)
  When a step went quiet for a while, the window always said the server
  might have stalled. That was wrong when nothing was downloading, for
  example while Flatpak installed an app onto a busy disk. The window now
  blames the server only while it knows a download is going on, and
  otherwise says the update is still working.

- **A run started from a terminal no longer asks for the password again, unseen, after five minutes** (ONEUP-0231)
  When OneUp's updater was started from a terminal window, the helper
  that keeps your password remembered was refreshing the wrong record.
  After five minutes the real one ran out, and the next step that needed
  it asked for the password in the terminal and waited there for five
  minutes. The helper now stays with the terminal, so one password still
  covers the whole run.

- **A full or read-only disk, or a damaged settings value, no longer breaks OneUp's window** (ONEUP-0184)
  If the disk filled up while OneUp saved a file, the file could be left
  half-written, and a damaged saved window size could stop OneUp or the
  software sources window from opening. If OneUp can't write its logs, it
  now says so and leaves everything as it was, instead of leaving buttons
  stuck. Files are now saved whole or not at all.

- **A tall window, such as the software sources manager, no longer opens with its top off the screen on X11** (ONEUP-0181)
  OneUp centres each window over the main one. On X11 a window taller
  than the main one could end up with its title bar above the top of the
  screen. It is now kept on screen, as it already was on Wayland. OneUp
  also asks Qt which kind of desktop session it is in, instead of
  trusting a setting that is sometimes missing.

- **Turning on automatic updates right after opening OneUp no longer switches itself back off** (ONEUP-0178)
  If you turned it on while OneUp was still checking the password
  setting it found at startup, OneUp used that older answer, decided the
  password setting was off, and turned automatic updates back off. It
  now waits for a fresh answer.

- **"Copy diagnostics" no longer mangles the report on a computer with a short name** (ONEUP-0159)
  OneUp hides your computer's name before you share the report. On a
  computer called something like "oss", it also changed every "oss" in
  the log, so "repo-oss" became "repo-<host>". It now hides the name only
  where it appears on its own.

- **Updating the OneUp AppImage no longer silently stops the weekly check, automatic updates or start-at-boot** (ONEUP-0158)
  Each of those remembers the OneUp file that switched it on. Replacing
  that file with a newer one left them pointing at a file that was gone,
  while their toggles still read "on". OneUp now points them at itself
  each time it opens.

- **Removing leftover packages no longer fails on a package called "Name"** (ONEUP-0226)
  OneUp read the heading of the package manager's list as a package,
  tried to remove it, and marked the step failed even though the real
  packages were removed. The count of packages with no active source
  was also one too high. Both now read only the list's rows.

- **The Flatpak step no longer says "up to date" right after updating an app** (ONEUP-0146)
  When one Flatpak source couldn't be read — a leftover from an app
  installed from a file is enough — OneUp lost count of every other
  source's updates. It now asks each source on its own, as OneUp's
  read-only update check already did.

- **"Show download size" no longer says "nothing to fetch" when part of the update is already downloaded** (ONEUP-0223)
  When some packages were already downloaded, the package manager
  reports the size in a different layout, and OneUp missed it. It
  answered "nothing to fetch" and showed no total while downloading.
  It now reads that layout and shows what is still to download.

- **Firmware is no longer reported as up to date when OneUp couldn't ask** (ONEUP-0166)
  If the firmware tool failed to answer, OneUp said your firmware was
  current. Now the update check says it couldn't check firmware, and an
  update run marks the firmware step as failed.

- **A safety snapshot that failed is no longer offered as this update's restore point** (ONEUP-0147)
  If taking the snapshot before an update failed (a full disk, say), OneUp
  used to offer the newest older snapshot as this update's restore point,
  and rolling back to it would have undone more than this update. Now it
  says no snapshot was taken and offers none.

- **Tidying old snapshots no longer says there was nothing to tidy when it failed** (ONEUP-0189)
  If the snapshot tool could not run, OneUp reported that no snapshots
  needed removing. It now says it couldn't read or clean up the snapshots,
  and keeps the warning up so you can try again.

- **Sizes use the right unit names, and an unknown result no longer shows as Done** (ONEUP-0190)
  Download sizes are measured in binary units and are now labelled that
  way (MiB, GiB), matching the package manager's own log. A step result
  OneUp does not recognise now shows "Result unknown" instead of "Done".

- **The Repositories and Roll back windows say what actually changed** (ONEUP-0157)
  If applying repository changes failed part-way, OneUp said they had
  probably been cancelled and kept showing what you had asked for. It now
  checks the machine and shows each repository as it really is. The last
  copy of a duplicated repository can no longer be removed. A roll back
  that fails, or that is set but cannot restart the computer, now says so
  instead of saying nothing.

- **Starting a second update no longer breaks the Stop button of the first** (ONEUP-0145)
  If an update was already running and another was started (say, from a
  terminal), both claimed the same record and the first to finish deleted
  it, so Stop stopped working for the other. A second update now says one
  is already running and changes nothing.

- **The window can no longer catch the run record half-written** (ONEUP-0177)
  The small file that tells the window an update is running is now written
  in one step, so a window opening at that moment cannot mistake it for no
  update at all.

### Security

- **Software-source names are checked before any root command sees them** (ONEUP-0144)
  A software source with an unsafe name is now refused with a message,
  instead of being passed to the package manager as administrator.

## [1.4.5] - 2026-08-19

### Fixed

- **Offers the restart instead of telling you one is needed** (ONEUP-0115)
  When the only services left to restart are the ones running your
  desktop, OneUp used to show a "Restart services" button whose dialog
  listed them, said they would log you out, and gave you nothing but an
  OK — the restart it recommended was a different button you had to find
  for yourself. Now it shows the Restart-now banner in that case, and
  nothing else. When some services are safe and some are not you get
  both: restart the safe ones straight away, and the restart button is
  right there for the rest. Running the update script in a terminal gives
  the same recommendation.

## [1.4.4] - 2026-08-18

### Fixed

- **Restart services never restarts something that would log you out** (ONEUP-0111)
  After a big update the list of services to restart can include the ones running
  your desktop — the display manager, your own session, the system message bus.
  Restarting those would have ended your session and closed OneUp part-way
  through. The window now restarts only what is safe and tells you plainly that
  the rest need a reboot, and the banner stays up while any of them are
  outstanding. Running the update script in a terminal gives the same warning.

- **Restart services now actually restarts them** (ONEUP-0110)
  The button did nothing at all when clicked. The window validates each service
  name before handing it to a root systemctl, and that check required a
  ".service" suffix — but `zypper ps -sss` reports bare unit names, so every
  name was rejected and the handler gave up silently. The check now accepts a
  bare name and still refuses anything that could be read as a command-line
  option.

## [1.4.3] - 2026-08-12

### Fixed

- **Automatic weekly updates switch themselves off if Passwordless stops working.** (ONEUP-0099)
  Automatic updates need the Passwordless setting to run unattended, and
  OneUp already turned them off when you switched that setting off
  yourself. It did not notice the other ways the permission can go away —
  removed outside OneUp, or left behind by an older version. The weekly
  update then kept firing into a password box nobody was looking at and
  installed nothing, every week, silently. Now OneUp stands the schedule
  down as soon as it notices, and tells you why.

- **Turning on Passwordless now really does stop the password box.** (ONEUP-0092)
  The setting told the system to trust five of OneUp's commands, but an
  update runs three more it had never been told about — checking each
  software source, downloading the packages, and measuring the cleanup. So
  the password box still appeared, usually at "Checking for updates from…"
  right at the start. All three are covered now, and OneUp decides whether
  the setting is working by checking what a real update actually does,
  rather than asking about one command out of six. If the permission was
  set up by an older OneUp, the app notices and asks you once, up front,
  instead of surprising you in the middle of a run. Firmware is the one
  exception: it asks the system for permission its own way, and no setting
  of OneUp's can speak for it.

## [1.4.2] - 2026-08-07

### Fixed

- **An update no longer fails because one package refused to download.** (ONEUP-0094)
  openSUSE spreads its packages across mirrors, and for a brand-new update
  it can send one file to a server that is too slow to finish sending it.
  When that happened the whole update was thrown away — 82 packages
  downloaded, one that would not arrive, and nothing installed. OneUp now
  notices that kind of failure and quietly fetches the packages again from
  openSUSE's content delivery network, which always has them, and the
  update finishes. If that does not work either, it names the package that
  would not come down instead of telling you to check an internet
  connection that is fine.

## [1.4.1] - 2026-08-07

### Added

- **Window-side test coverage for four paths that had none.**
  The download-size channel, the per-package changed-package preview, the three outcomes of thinning old snapshots, and the engine failing to start. The size checks pin the rule that a failed probe must never report "nothing to download".

### Fixed

- **The update check says what actually went wrong.**
  "Couldn't reach GitHub" was shown for every failure, including ones
  where GitHub answered perfectly well to say the hourly check limit was
  used up — sending people to check their internet over something that
  fixes itself on the hour. (ONEUP-0089)

- **High-contrast mode is readable again in Settings and Repositories.**
  Turning on high contrast made the rows in both windows solid white with
  near-invisible text — the exact combination high contrast exists to
  prevent. (ONEUP-0088)

- **Only one copy of OneUp can run at a time.**
  Two tray icons could appear after logging out and back in, because the
  guard against a second copy was only active when the tray setting was
  on — and it deleted its own lock on startup, so two copies launched
  together both survived. Two copies mean two background checks and two
  updates able to collide. (ONEUP-0084)

- **A failed update no longer throws away everything it downloaded.**
  When the system step failed, the cache-cleaning step still ran and
  deleted the packages that had downloaded successfully, so retrying
  started again from zero over the same connection that had just failed.
  Measured on a real run: 424 MB discarded after a download failure. The
  cache is now kept when the update failed, and still cleared when it
  succeeded. (ONEUP-0087)

- **Rebooting during an update no longer hangs on a black screen.**
  A reboot or logout asked for mid-update waited on a process the desktop
  had no permission to stop, long after the screen had been torn down —
  leaving a hard power-off as the only way out, at the worst possible
  moment. OneUp now holds a shutdown lock for the length of a run, so the
  desktop tells you an update is in progress and lets you decide.
  (ONEUP-0086)

- **Stop now works while packages are downloading.**
  Pressing Stop during a download did nothing until the whole step
  finished, which on a stalled mirror meant never — while the screen said
  "Stopping now is safe". The update is now fetched in one pass and
  installed in another, so a stop lands during the download, within
  seconds, with nothing installed and every downloaded package kept.
  Installing itself is still never interrupted, because cutting an install
  half-way can leave programs broken. (ONEUP-0085)

- **Three ways the window's test run could leak state into later checks.**
  A dialog stub was left installed for the rest of the run, a tray setting was persisted to shared storage and never reset, and the day-count checks read the clock twice so a run straddling midnight could shift every count by one.

- **The version-bump test now proves all six version sites, not just the changelog.**
  It asserted only the CHANGELOG rewrite and otherwise trusted bump.py's exit code, which proves its patterns matched but not that they wrote the right value. Every site is now read back and checked at its own pattern, against a target version no shipped file already contains.

- **The engine test suite no longer reads the real machine's free disk space.**
  The pre-flight low-disk check calls `df`, which `setup_common` did not mock, so on a machine under the 2 GiB threshold every system-step scenario picked up a real low-disk warning sourced from the developer's own disk. `df` is now mocked like every other system tool.

- **The documentation loop-log tally check no longer fails a correctly-formed row.**
  It ran its disposition pattern over every bold span joined together, so a number ending one span could pair with a disposition word starting the next — a bolded timing figure beside a bolded "Dismissed" read as a count of 69 and failed a row that balanced perfectly. Each span is now matched on its own.

- **Stop the leftover-packages step going silent for minutes on a slow mirror.** (ONEUP-0078)
  With "System packages" switched off, this step quietly downloaded update
  lists before it could answer — showing nothing on screen and with no time
  limit, so a slow server looked exactly like a frozen app. It now names the
  source it is fetching, gives up on one that is too slow, and can be stopped.

## [1.4.0] - 2026-07-26

### Added

- **Warn when zypper's wording changes instead of silently showing no progress.** (ONEUP-0046)
  If a future zypper renames its output, OneUp says so rather than quietly showing no progress.

- **Add a Stop button that never interrupts an install half-way.** (ONEUP-0047)
  You can now stop an update. It finishes the step it is on first, so nothing is left half-installed.

- **Pick up and follow a run that is already in progress when the window opens.** (ONEUP-0045)
  If an update is already running when you open OneUp, it now shows you that run's live progress instead of looking idle.

### Changed

- **Stop the test suite reading, and damaging, real machine state.** (ONEUP-0050)
  The tests no longer depend on what the computer happens to be doing, and can no longer disturb a real update that is running.

### Fixed

- **Never report "up to date" for a source the check couldn't read.** (ONEUP-0056)
  OneUp said "Everything is up to date" while 8 updates were waiting — it now says when it couldn't check something instead of guessing.

- **The GUI test suite no longer reads the machine's real zypper package cache** (ONEUP-0055)
  A liveness-line test weighed /var/cache/zypp/packages instead of a
  directory of its own, so its verdict depended on what a real update
  had left behind — it passed, then failed on identical code once 44 MB
  of packages were sitting there. Same class as ONEUP-0045/0050, which
  fixed the engine suite; the GUI suite had one left.

- **Open dialogs over the app window on Wayland, where move() is ignored.** (ONEUP-0049)
  Settings, Repositories and the message boxes now appear in the middle of the OneUp window instead of wherever the desktop felt like putting them.

- **Make a slow mirror legible instead of indistinguishable from a hang.** (ONEUP-0048)
  OneUp now shows which source it is fetching, the download size and speed, and how long it has been waiting — and gives up on a source that is too slow rather than waiting hours.

## [1.3.0] - 2026-07-25

### Added

- **Show live per-package progress so a long download can't look like a hang.** (ONEUP-0040)
  While OneUp downloads and installs, it now says "Downloading 12 of 141 packages" instead of sitting on one line for minutes.

- **Accessibility: screen-reader support, larger text, and a high-contrast option** (ONEUP-0028)
  Every control now has a spoken name and the task switches report
  their on/off state, so nothing announces as an unlabelled button.
  Progress, each step's outcome and the final summary are spoken.
  Settings gains Text size (Normal/Large/Larger) on top of your
  desktop's own font size, and a High contrast option. No state is
  signalled by colour alone any more: the switches show a bar for on
  and a circle for off, the tray icon draws a "!" when updates are
  waiting, and an overdue last run says so in words.

- **Roll back to a chosen restore point, not just the last one** (ONEUP-0020)
  The "Roll back this update" action now opens a picker listing recent Snapper
  snapshots with their dates and descriptions, so you can undo a problem that
  started an update or two ago — not only the most recent run. The point taken
  just before the update is pre-selected.

- **A pre-update warning when Btrfs snapshots pile up, with a one-click "Thin snapshots" button.** (ONEUP-0021)
  On Tumbleweed a snapshot pair is taken around every zypper transaction, so restore points quietly accumulate and can fill the root filesystem. OneUp's pre-flight now counts them and, once a lot have built up, shows a dismissible heads-up plus a "Thin snapshots…" button. Thinning runs snapper's own retention cleanup (`number`/`timeline`), which only drops snapshots the configured policy already considers expendable — the most recent rollback points are always kept — and reports how many were removed.

### Changed

- **"Show download size" now says how long the wait will be**
  Working out the figure means asking zypper to plan the whole upgrade,
  which takes tens of seconds on a big Tumbleweed update. The button now
  reads "Calculating… (up to a minute)" instead of a bare "Calculating…",
  and screen-reader users hear the same expectation, so a normal wait
  doesn't look like a stuck button.

### Fixed

- **Close an orphaned password dialog instead of leaving it on screen.** (ONEUP-0043)
  OneUp no longer leaves stray password boxes sitting on your desktop after a run.

- **Never abandon an update half-way when the app is closed.** (ONEUP-0042)
  Closing OneUp during an update now warns you first, and the update itself finishes safely in the background instead of being cut off.

- **Stop the sudo keep-alive outliving a killed run.** (ONEUP-0041)
  An interrupted update no longer leaves a background helper running for hours.

- **Name the program holding the package lock instead of failing every step through it.** (ONEUP-0039)
  If something else is already installing software, OneUp now says so in one clear sentence and changes nothing, instead of reporting a pile of failures.

- **Ask for the password once per run, not once per privileged step.** (ONEUP-0038)
  OneUp now asks for your password a single time per update run instead of popping the box three or more times.

- **the download-size check asked for a password twice** (ONEUP-0037)
  The second prompt was sudo's own unlabelled "password for root" box.
  It now asks once, and any prompt OneUp causes says that OneUp is
  asking and why.

- **steps launched from the window could fail with "a terminal is required"** (ONEUP-0036)
  The password helper was not exported to the engine's privileged
  commands, so a step that needed a password but couldn't see the
  up-front one — "Show download size" was the visible case — failed
  outright instead of showing the KDE password popup.

- **"Show download size" reported 0 B for every update** (ONEUP-0035)
  Current zypper renamed its summary line to "Package download size",
  so the old parse matched nothing and a 371.4 MiB upgrade was shown as
  "0 B to download". Both wordings are now accepted. A dry run that
  actually fails (cancelled password prompt, busy package manager) no
  longer reports a confident 0 B either — it says why and lets you retry.

- **The signing-key-import and passwordless-consent popups now open centered over the main window, matching the About and Repositories dialogs.** (ONEUP-0026)

- **bump.py: advance the CHANGELOG [Unreleased] compare-link base to the new tag.** (ONEUP-0033)
  When cutting a release, the changelog's "Unreleased" comparison link kept pointing at the previous version instead of the one just released, so it showed the wrong range. The release tool now updates it automatically — and also leaves a fresh empty "Unreleased" heading for the next cycle instead of removing it — with a new `tests/bump-test.py` guarding both.

## [1.2.0] - 2026-07-24

### Added

- **Add a one-click 'copy diagnostics for a bug report' button.** (ONEUP-0031)
  One button that copies the run log plus version info to the clipboard, so filing a bug report doesn't mean hunting through hidden folders.

- **Report how much disk the cache clean reclaimed** (ONEUP-0029)
  The cache step now measures /var/cache/zypp before and after `zypper clean --all` and shows the space it freed (e.g. "Reclaimed 1.4G") on the cache row, so the one task with no visible payoff finally has one. Nothing is shown when the cache was already empty.

- **OneUp now survives a single broken software source instead of failing the whole update.**
  When one repository serves a bad signature or is unreachable, OneUp sets just that source
  aside, updates everything else, and retries it next time. A manual run offers "Skip
  &lt;source&gt; & update the rest"; an unattended run skips it automatically and tells you.
  It never weakens the signature check — the source is only set aside, never forced.

- **An optional system-tray icon that turns amber when updates are waiting.**
  Off by default. When on, OneUp keeps running quietly in the tray; the icon goes
  amber whenever a background check finds updates, and a right-click menu gives
  Check now / Update now / Open OneUp / Quit. An optional "Start at boot" launches
  it hidden at login. It checks every few hours using the same read-only,
  password-free check as the weekly popup — so it stays quiet, replacing the popup
  with an at-a-glance icon — and degrades cleanly on desktops without a system tray.

- **An optional "Automatic updates" setting that installs everything on a weekly schedule — off by default.**
  When turned on, OneUp runs the full update once a week in the background, with
  the same pre-update snapshot and one-click rollback a manual run gets. Because
  an unattended run can't stop to ask for a password, it needs the "Passwordless"
  setting: turning Automatic updates on offers to switch both on together, and
  turning Passwordless off switches Automatic updates off too — so you're never
  left with a schedule that would silently fail. The three background settings
  (weekly check, passwordless, automatic updates) now live behind a single
  **⚙ Settings** button in the header.

- **An opt-in "Passwordless" setting so OneUp stops asking for your password on every update.**
  It stores no password — the operating system remembers the *decision* (a
  scoped, revocable rule covering only OneUp's update commands), not the
  password. It's off by default; turning it on asks for your password once to
  set it up, and turning it off removes the rule instantly. OneUp shows a clear
  warning first, because letting updates run without a password is effectively
  passwordless administrator access on that machine.

- **You can now preview exactly what an update will change before running it.**
  The read-only "Check" lists the packages that will change (name, old → new
  version) in an expandable panel on each task, and the system task gains a
  "Show download size" link that fetches the total download size on demand.
  The instant check stays password-free; only the size link asks for
  authentication.

- **When a repository's signing key is out of date, OneUp can now fix it for you — with a "Import signing key & retry" button, behind a clear confirmation.**
  When the system upgrade is refused because a repository's signing key has
  changed or expired, the warning now offers a one-click fix: OneUp imports the
  repository's new key and re-runs the update. Because importing a key is a
  trust decision, it first shows a plain-English confirmation explaining what's
  happening and warning you to only do it for repositories you set up and trust.
  A normal run never imports keys on its own — the fix only happens when you
  approve it.

- **When a step suggests a command OneUp couldn't run for you, the warning banner now has a "Copy command" button** so you can grab the exact command instead of retyping it.

### Changed

- **Show a 'last updated N days ago' nudge on launch.** (ONEUP-0030)
  On opening OneUp, remind the user how long since their last update, and gently flag it once it's been a couple of weeks.

- **Cap or roll the tray-check log files so a long resident session doesn't accumulate them.** (ONEUP-0024)
  When the tray runs for weeks, each background check leaves a small log file; reuse one rolling log instead of piling up new ones.

- **Call out kernel and graphics-driver updates by name in the reboot advice.** (ONEUP-0019)
  When a reboot is advised, say why in plain English - e.g. a new kernel and your NVIDIA driver were installed - instead of a generic 'reboot advised'.

## [1.1.0] - 2026-07-21

### Added

- **Each repository in the Repositories manager now shows a plain-English line describing what it's for.**

- **A Repositories manager (from the header) to turn software repositories on/off with switches and remove ones that duplicate another repo's URL — the duplicate-repo warning now opens it.**
  Listing is read-only (no admin rights); flipping switches or removing a
  duplicate is applied together with a single administrator prompt. Repo
  names are validated before they reach the privileged command.

- **Each task row now shows how long the step took next to what it did — e.g. "3 installed · 42s".**

- **An "About" window (from the header) showing the version, MIT licence, GitHub and openSUSE package links, and a manual "check for updates" button that reports the result either way.**

- **A desktop notification when an update you started finishes — so a run you walked away from still tells you it's done (only pops up when the window isn't focused).**

- **The current version is shown in the window title and header.**

- **Flatpak reports how many apps it updated (counted before the update, like the check does).**

- **Each task row now shows what happened after a real update — e.g. "3 installed", "Up to date", "Updated", "Failed" — not just after a check.**

### Changed

- **The Repositories manager is wider so repo URLs aren't clipped and remembers its size; the About and Repositories popups now open centered over the main window.**

- **The duplicate-repository warning now names the offending URL and tells you how to remove it, instead of a generic "duplicates detected" message.**

- **The update engine now runs under bash strict mode (set -uo pipefail) so unset variables and mid-pipeline failures surface immediately instead of silently.**

### Fixed

- **A failed repository refresh no longer marks a successful system upgrade as failed.**
  The system step's success now follows the upgrade transaction itself,
  not the preceding repo refresh — so an upgrade that installs packages
  from cached metadata is reported as done (with reboot/rollback advice),
  and a refresh that couldn't reach a mirror is surfaced as a note rather
  than a false failure.

- **The sudo keep-alive no longer leaves a short-lived background process behind when a run ends or is cancelled.**
  The keep-alive loop now runs in its own process group and is torn
  down as a group, so its idle `sleep` can't be orphaned (reparented to
  init for up to ~50s) after the run finishes.

## [1.0.1] - 2026-07-21

### Added

- **Added a dependency policy standard with a known-incompatibility ledger (docs/standards/dependencies.md).**

### Changed

- **RPM now requires sudo (the engine can't run any step without it); the launcher uses the packaged data path.**

- **RPM recommends snapper (the rollback feature depends on it); desktop and AppStream categories aligned.**

- **CI actions bumped to latest (checkout v7, setup-python v7, action-gh-release v3); Python build pinned to 3.13.**

### Fixed

- **"Restart services" now validates unit names before running them as root.**
  Service names come from the engine's output stream; only well-formed unit names are passed to the root systemctl, mirroring the rollback snapshot-id guard.

- **Corrected the OBS packaging guide to the home:milnet project (was home:milnet01).**

- **The weekly-check unit now also escapes $, backslash and quotes in the executable path (not just %).**

- **The sudo keep-alive survives a transient authentication blip instead of stopping for the rest of the run.**

- **Rollback validates the snapshot id before running it as root.**
  The snapshot number is checked to be numeric before it reaches the pkexec command, so a malformed value on the output stream can't be interpolated into a root shell command.

- **Ctrl-C (or SIGTERM) now cancels a run instead of cleaning up and continuing through the remaining steps.**
  The interrupt/terminate traps now exit the script, so an aborted run no longer plows on through flatpak/firmware/orphan-removal/cache after you cancel.

- **The self-update check tolerates a non-object JSON reply without throwing.**

- **The weekly-check systemd unit escapes '%' in the executable path so a '%' in the install path can't silently break the timer.**

- **An empty or unknown --steps value is rejected instead of reporting a clean run that did nothing.**

- **The sudo keep-alive is cleaned up on Ctrl-C / SIGTERM, not just normal exit.**
  trap now covers INT/TERM/HUP so an interrupted run can't leak a background loop that keeps root credentials warm.

- **Up-to-date detection is reliable on non-English systems (zypper output pinned to LC_ALL=C).**

- **Low-disk and duplicate-repo pre-flight warnings now surface in the GUI.**
  The engine emitted @@DISK@@/@@REPO@@ markers that the GUI had no handler for, so the advertised warning never appeared; both are now shown live.

- **Malformed progress markers can no longer throw out of the GUI's read slot.**
  A STEP_BEGIN line spliced by interleaved output raised an unhandled IndexError/ValueError that dropped the run's later markers; the field parse is now guarded.

- **Firmware step no longer reports success or forces a reboot when the flash actually failed.**
  fwupdmgr update failures were masked by `|| true` and always recorded as "updates applied" with a reboot nag; the step now gates success and the reboot advice on the real exit code.

## [1.0.0] - 2026-07-21

First public release — one-click updates for openSUSE system packages, Flatpaks
and firmware, plus leftover-package and cache cleanup.

### Added
- **Check for updates** — a read-only pass that reports how many updates are
  available per task (system / Flatpak / firmware) without installing anything.
- **Weekly background check** — an optional toggle that installs a systemd-user
  timer and raises a desktop notification when updates are ready.
- **Light/dark theme** — the window now follows the desktop colour scheme and
  switches live.
- **Restart services instead of rebooting** — after a package-only update, OneUp
  offers to restart just the affected services rather than the whole machine.
- **Retry failed steps** — re-run only the steps that errored.
- **Open log file** — jump straight to the saved log of the last run.
- **Roll back this update** — restore the pre-update snapshot (and reboot) from
  a labelled `OneUp pre-update <date>` snapper snapshot.
- **Pre-flight checks** — warn about low disk space (`/`, `/var`) and duplicate
  repository URLs before starting.
- **Plain-English error hints** — common zypper failures (disk full, bad GPG
  key, network, package conflict) are explained in one line.
- **Self-update check** — notice when a newer OneUp release is available.
- **Single-file AppImage** and an **RPM** package; a release workflow builds and
  attaches the AppImage to each tagged GitHub release.

### Fixed
- No longer advises a reboot when nothing was installed, or when a step failed
  (the false-"reboot needed" nag).
- Stops PackageKit holding the package lock before running zypper, so updates
  don't fail right after login.
- Cache clean-up runs non-interactively (no more "bad stream or EOF").

[Unreleased]: https://github.com/milnet01/OneUp/compare/v2.3.0...HEAD
[2.3.0]: https://github.com/milnet01/OneUp/releases/tag/v2.3.0
[2.2.2]: https://github.com/milnet01/OneUp/releases/tag/v2.2.2
[2.2.1]: https://github.com/milnet01/OneUp/releases/tag/v2.2.1
[2.2.0]: https://github.com/milnet01/OneUp/releases/tag/v2.2.0
[2.1.0]: https://github.com/milnet01/OneUp/releases/tag/v2.1.0
[2.0.0]: https://github.com/milnet01/OneUp/releases/tag/v2.0.0
[1.4.12]: https://github.com/milnet01/OneUp/releases/tag/v1.4.12
[1.4.11]: https://github.com/milnet01/OneUp/releases/tag/v1.4.11
[1.4.10]: https://github.com/milnet01/OneUp/releases/tag/v1.4.10
[1.4.9]: https://github.com/milnet01/OneUp/releases/tag/v1.4.9
[1.4.8]: https://github.com/milnet01/OneUp/releases/tag/v1.4.8
[1.4.7]: https://github.com/milnet01/OneUp/releases/tag/v1.4.7
[1.4.6]: https://github.com/milnet01/OneUp/releases/tag/v1.4.6
[1.4.5]: https://github.com/milnet01/OneUp/releases/tag/v1.4.5
[1.4.4]: https://github.com/milnet01/OneUp/releases/tag/v1.4.4
[1.4.3]: https://github.com/milnet01/OneUp/releases/tag/v1.4.3
[1.4.2]: https://github.com/milnet01/OneUp/releases/tag/v1.4.2
[1.4.1]: https://github.com/milnet01/OneUp/releases/tag/v1.4.1
[1.4.0]: https://github.com/milnet01/OneUp/releases/tag/v1.4.0
[1.3.0]: https://github.com/milnet01/OneUp/releases/tag/v1.3.0
[1.2.0]: https://github.com/milnet01/OneUp/releases/tag/v1.2.0
[1.1.0]: https://github.com/milnet01/OneUp/releases/tag/v1.1.0
[1.0.1]: https://github.com/milnet01/OneUp/releases/tag/v1.0.1
[1.0.0]: https://github.com/milnet01/OneUp/releases/tag/v1.0.0
