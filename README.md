# OneUp

**One click, everything up to date.** OneUp is a free app that updates your openSUSE
computer from one window. It updates your programs, your Flatpak apps and your device
firmware, then clears out leftovers. It is for anyone using openSUSE Tumbleweed or
Leap 16.0, and you need no terminal commands once it is installed.

![OneUp after a check: five tasks, each with an on/off switch, and a list of the updates waiting](screenshots/oneup.png)

**To get it**, see [Install & run](#install--run): add OneUp's repository, or download a
single file.

OneUp is an independent project, not an official openSUSE or SUSE product, and is not
endorsed by the openSUSE Project or SUSE.

## Why not just use Discover?

Keeping openSUSE current takes several different jobs, and the graphical tools don't
cover all of them:

- **Discover**, KDE's software centre, handles programs, Flatpak apps and, with its
  firmware plug-in, device firmware. On Tumbleweed it regularly gets stuck when a video or audio package moves between openSUSE and
  Packman, the add-on source many people use for media support. You end up in a terminal
  anyway. It also doesn't clean up leftover packages.
- **The right update command is easy to get wrong.** Tumbleweed needs
  `zypper dup`. Plenty of people run plain `zypper up` every time instead and slowly break
  their system.
- **Flatpak clean-up and leftover packages** each need a command of their own, which most
  people never run.

OneUp puts all of that behind on/off switches, and runs each job the way openSUSE's own
documentation recommends.

## What it does

| Task | What it does for you | What it runs |
|------|----------------------|--------------|
| **System packages** | Updates openSUSE and the programs installed from its repositories | `zypper dup` (Tumbleweed) or `zypper update` (Leap), after a repository refresh unless a check has just done one. No package changes supplier. On days when some Tumbleweed packages cannot be updated yet, OneUp updates the rest with `zypper update`, tells you which are waiting, and catches up next time |
| **Flatpak apps** | Updates your Flatpak apps and removes the shared parts nothing uses any more | `flatpak update` for both user and system apps, then `flatpak uninstall --unused` |
| **Firmware** | Updates the software built into your devices | `fwupdmgr refresh` and `update` |
| **Leftover packages** | Removes packages that were only there for something else. Packages that no longer come from any repository are only reported, never removed | `zypper remove --clean-deps` |
| **Package cache** | Deletes downloaded package files to free disk space | `zypper clean` |

Each task has a switch, so you can turn off what you don't want. OneUp can also:

- **Check for updates** read-only (see the count per task before installing).
- **See how big the download is** before you start. **Show download size** on the
  system task works out the exact figure, so you know whether you're in for 40 MB
  or 2 GB before you commit to it — useful on a slow or metered connection. Installed from the
  openSUSE repository or the RPM, on a computer that lets you update without a password,
  OneUp shows the figure by itself after **Check for updates**.
- **Show what each update is.** The list gives every package's old and new version, its
  download size and where it comes from. Open a package marked with an **i** to read what
  it is and, once it has downloaded, what changed.
- **Look the way you like.** Settings has three window layouts — Rows, Rail and
  Spotlight — and **eight colour themes**, or OneUp can follow your desktop's light or
  dark setting. You can also [make a theme of your own](docs/making-a-theme.md) and share it.
- **Check weekly in the background** and notify you when updates are ready.
- **Sit quietly in the system tray** and turn amber when updates are waiting, so you
  notice without catching a popup — with a right-click Check / Update / Open / Quit
  menu. Optional (off by default), and can also start at login.
- **Update automatically every week** — optionally (off by default). An "Automatic
  updates" setting runs the whole update on a weekly schedule in the background,
  keeping the snapshot/rollback safety net. It runs while you are logged in. It never
  stops to ask for a password, so your computer must let updates run without one.
  Installed from the openSUSE repository or the RPM, openSUSE normally lets the person
  at the computer do that, so there is nothing to switch on. With the AppImage, switch
  on its "Passwordless" toggle (described below). If running without a password ever
  stops working, the weekly update switches itself off and tells you, rather than
  quietly doing nothing every week.
- **Restart just the affected services** instead of rebooting, when a full reboot
  isn't actually required.
- **Survive a single broken software source** instead of failing the whole update —
  sets just that source aside, updates everything else, and retries it next time.
- **Retry only the steps that failed**, rather than running the whole thing again.
- **Manage your software sources** without opening a terminal — see what's switched
  on, turn one off, or remove it entirely, which is what you want when a
  third-party source is the thing causing trouble.
- **Roll back** after an update, to the snapshot taken just before it or an earlier one:
  pick it, confirm and enter your password. The computer then restarts, and anything
  changed since that snapshot is lost. This needs Snapper on a Btrfs system disk.
- **Ask for your password the way Discover does.** Installed from the openSUSE
  repository or the RPM, OneUp asks for the same permission Discover asks for when it
  installs updates. If Discover would ask you for a password, OneUp asks too, once per
  update; if this computer lets you update without one, so does OneUp. There is no
  OneUp setting to change. If an older OneUp's "Passwordless" setting is still on the
  computer, OneUp offers once to remove it. PackageKit provides that permission, so on
  a computer without PackageKit, OneUp works as the AppImage does: it asks for your
  password once per update and keeps its "Passwordless" setting.
- **Skip the password prompt on the AppImage** — optionally (off by default). A
  "Passwordless" toggle stops OneUp asking for your password on every update. It
  stores **no password**: the system just remembers the decision for OneUp's update
  commands, and switching it off revokes it instantly. The one exception is firmware,
  which asks the system for permission its own way and may still show a prompt.
- **Tell you when a newer OneUp is out**, and what is new in it. The AppImage can then
  update itself. OneUp asks GitHub each time it starts; switch "New-version check" off in
  Settings if you would rather it did not.
- **Explain failures** in plain English, and warn about low disk space or duplicate
  repositories before starting.

There's a live log, a one-click **Restart** button when a reboot is genuinely
needed, and the result of the last run.

![The Spotlight layout during an update: the package downloading now, how much has downloaded and the time left](screenshots/oneup-spotlight.png)

## Install & run

Pick one of the ways below; the first suits most people. **OneUp is not on Flathub and is
not packaged for other distributions** — it drives openSUSE's own update tools directly,
which is something a sandboxed app cannot do, and the distributions we tested already
update themselves fine.

### openSUSE repository — recommended (auto-updates)

Add the repo once and install — OneUp then updates along with the rest of your
system.

**Tumbleweed:**

```bash
sudo zypper addrepo -f https://download.opensuse.org/repositories/home:/milnet:/oneup/openSUSE_Tumbleweed/home:milnet:oneup.repo
sudo zypper refresh
sudo zypper install oneup
```

**Leap 16.0:**

```bash
sudo zypper addrepo -f https://download.opensuse.org/repositories/home:/milnet:/oneup/openSUSE_Leap_16.0/home:milnet:oneup.repo
sudo zypper refresh
sudo zypper install oneup
```

Then start **OneUp** from your application menu, or type `oneup` in a terminal.

Built on the [openSUSE Build Service](https://build.opensuse.org/package/show/home:milnet:oneup/oneup)
and also searchable on [software.opensuse.org](https://software.opensuse.org/package/oneup).

**Added the older `home:milnet` repo?** Its last OneUp update is 2.0.0. To keep getting
updates, remove it and add the new one above: `sudo zypper removerepo home_milnet`.
(zypper's name for a repository has `_` where its web address has `:`.)

### AppImage — one file, nothing to install

Grab `OneUp-x86_64.AppImage` from the
[latest release](https://github.com/milnet01/OneUp/releases/latest), make it
executable, and run it. The window, with its own Python and Qt, is bundled inside; the
update engine runs on your computer's own Python (see [Requirements](#requirements)):

```bash
chmod +x OneUp-x86_64.AppImage
./OneUp-x86_64.AppImage
```

Needs `fuse3` to run, which most desktops already have (`sudo zypper install fuse3`).

**The AppImage updates itself.** When a newer OneUp is out, a banner offers *What's new*;
*Update now* downloads it, checks it really comes from OneUp's author, swaps the file and
reopens OneUp. Version 2.0.0 and older cannot do this, so from those, download the new
version by hand once.

### RPM — the same package, without adding the repository

Download the `oneup-….noarch.rpm` file for
[Tumbleweed](https://download.opensuse.org/repositories/home:/milnet:/oneup/openSUSE_Tumbleweed/noarch/)
or [Leap 16.0](https://download.opensuse.org/repositories/home:/milnet:/oneup/openSUSE_Leap_16.0/noarch/),
then, in the folder you saved it to:

```bash
sudo zypper install ./oneup-*.noarch.rpm     # also installs what OneUp needs
oneup
```

Installed this way, OneUp does not update itself. For that, use the **repository** method
above instead.

### From source

You need Python 3.13 or newer (see [Requirements](#requirements)).

```bash
sudo zypper install git python3-pyside6
git clone https://github.com/milnet01/OneUp.git
cd OneUp
python3 updater.py
```

To build your own AppImage, run `packaging/appimage/build-appimage.sh`. It needs Python,
`curl` and an internet connection. The RPM is built from `packaging/rpm/oneup.spec`.

### Uninstalling

1. In OneUp's Settings, switch off **Automatic updates**, **Weekly check** and **Start at
   login**, and **Passwordless** if it is shown and on. These live outside the program, so
   removing OneUp does not remove them.
2. Remove the program. With the AppImage, delete the file. Otherwise:

   ```bash
   sudo zypper remove oneup
   sudo zypper removerepo home_milnet_oneup     # only if you added the repository
   ```

3. To delete its settings, history and logs too:

   ```bash
   rm -r ~/.config/OneUp ~/.local/state/oneup
   ```

Removing OneUp undoes none of the updates it installed.

## Requirements

- openSUSE Tumbleweed or Leap 16.0
- `zypper` (always present), and optionally `flatpak` and `fwupd` — steps for tools
  you don't have are skipped cleanly
- Python 3.13 or newer — for the engine, and with PySide6 (Qt 6) for the GUI. The
  AppImage brings its own Qt but runs the engine on the computer's own Python.
- A desktop that can show a password prompt (KDE and GNOME both can)

## Accessibility

OneUp is built to be usable if you can't see the screen well — or at all.

- **Screen readers.** Every control has a spoken name, so nothing announces as an
  unlabelled button, and the task switches report their on/off state. Progress is
  spoken as it happens ("Updating system packages, step 1 of 3"), along with each
  step's outcome and the final summary. The update log is *not* read aloud — a run
  prints hundreds of lines — but it is a named, focusable text area you can read at
  your own pace.
- **Bigger text.** OneUp follows your desktop's font-size setting automatically.
  **Settings → Text size** enlarges it further (Normal / Large / Larger), applied
  instantly.
- **High contrast.** **Settings → High contrast** switches to plain black and white
  with strong outlines, and works with both the light and the dark scheme.
- **Keyboard focus you can actually see.** Whatever has keyboard focus fills in with a
  colour OneUp works out from the one it is covering, so it always stands clearly against
  its own background — in every theme, and on the on/off switches too. No box is drawn
  round anything.
- **Never colour alone.** Every colour cue is paired with words or a shape: the task
  switches show a bar when on and a circle when off, the tray icon draws a "!" when
  updates are waiting, an overdue last run says "⚠ overdue", and step outcomes are
  always text ("Failed", "Up to date", "3 installed").

Screen-reader behaviour is verified against Orca. If something is announced
confusingly, that's a bug worth [reporting](https://github.com/milnet01/OneUp/issues).

## Reporting a problem

Please [open an issue on GitHub](https://github.com/milnet01/OneUp/issues). In OneUp's
Settings, **Copy diagnostics** copies its version and latest log for you to paste in.

## Languages

OneUp ships in English. Every sentence it shows is ready to be translated, and the
window lays itself out right-to-left for languages such as Hebrew and Arabic, so adding
a language needs only a translation file, not a code change. To contribute one, extract
the strings with `pyside6-lupdate` (given every `.py` file under `oneup/`) into
`oneup/translations/oneup_<lang>.ts`, such as `oneup_de.ts`. Translate that file in Qt
Linguist, and open a pull request with it. `pyside6-lupdate` comes with PySide6 from
PyPI (`pip install pyside6` in a virtual environment), not with openSUSE's package. Qt
Linguist is openSUSE's `qt6-tools-linguist`.

## How it works

- **The window never runs as root.** It is a thin front-end; a separate engine
  decides every privileged step and asks **once** per update. Installed from the
  repository or the RPM, the engine hands each step to OneUp's small system service,
  which runs it as root after checking the permission Discover uses. As an AppImage,
  the engine asks through your desktop's standard password prompt and keeps the
  credential warm for the run.
- **It gets PackageKit out of the way.** The desktop's background updater grabs the
  package lock shortly after login; OneUp stops it first so `zypper` can work, and
  it restarts on its own afterwards.
- **A failed step never claims success.** The reboot advice only appears when
  something was actually installed, or when `zypper needs-rebooting` explicitly says
  so — not when a step merely errored out.
- **An update is never cut off half-way.** Stop asks the update to finish the step it's
  on and then stop — it doesn't kill it mid-install, because a half-applied package
  transaction is how you end up with broken programs. For the same reason, closing OneUp
  doesn't abort a running update: it carries on in the background and finishes properly,
  and OneUp warns you before you close so this isn't a surprise. Reopen it and you'll be
  shown that run's live progress again.
- **A slow server never looks like a crash.** Some mirrors are painfully slow — one served
  an update index at under 1 KB/s. `zypper` says nothing at all while it waits. OneUp shows which source it's fetching and
  how far through the list it is, the download size and speed, and how long it's been
  waiting — and says so plainly when nothing has arrived for a while. It also stops waiting
  on any one source after two minutes and offers to leave it out, rather than sitting there
  for hours.
- **The engine is usable on its own.** It runs fine in a plain terminal — from a
  checkout, `python3 -m oneup.engine --steps=system,cache`; from the RPM,
  `oneup-engine --steps=system,cache` — and the GUI just drives it. The
  steps are `system`, `flatpak`, `firmware`, `orphans` (leftover packages) and `cache`;
  leave `--steps` out to run them all. An older shell-script
  engine, `update_system.sh`, ships as a fallback for the terminal only: run
  `./update_system.sh` from a checkout, or `/usr/share/oneup/update_system.sh` from the RPM.

## Licence

MIT — see [LICENSE](LICENSE). Icon uses the Material "refresh" glyph.
