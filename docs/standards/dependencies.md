# Dependency Policy & Known-Incompatibility Ledger

<!-- OWNED-HERE dependencies.md — OneUp's own standard, read instead of the global one, not a copy of it; decided 2026-10-22 (ONEUP-0236) -->

**In one sentence:** everything OneUp depends on runs at its latest stable version unless a
newer one demonstrably breaks us, and when that happens the breakage is written down with a
cue to re-test — so nobody has to remember why a version is old.

**Status:** Reviewed
**Kind:** doc
**Roadmap:** ONEUP-0004
**Branch:** main
**Verified at:** `3aa4357` — the snapshot and the *How to check* commands below were re-run
against this tree on 2026-10-01, not recalled.

**Standing rule for OneUp.** Every dependency — CI actions, language runtimes, base
images, and Python packages — tracks the **latest stable version**, for security fixes as
much as for features. Staying current is the default; falling behind needs a reason.

## The rule

1. **Latest by default.** When adding or touching a dependency, use the newest stable
   release. On any release cycle (and whenever you edit a manifest/workflow for another
   reason), check what's behind and bump it.
2. **An older pin is allowed only when a newer version explicitly breaks something we rely
   on, or would drop a platform we deliberately support** — and there is genuinely no other
   way. A preference for a version you remember is not a reason.
   - **A security advisory against the pinned version ends the exemption.** If the version
     we are held back on has a known vulnerability, we move — and if the newer version
     genuinely breaks a feature, the feature gives way, not the security fix. Record what
     broke and why we accepted it; never sit on a vulnerable pin because the alternative is
     inconvenient.
3. **Every older pin must be documented in the ledger below**, with:
   - *what* is pinned and to which version,
   - *why* (the exact feature that breaks and how it manifests, or the platform a newer
     version drops),
   - the *first broken version*,
   - *when to re-test* (so a version newer than the broken one triggers a re-check).
4. **Re-test on the ledger's cue.** When a version newer than a recorded "first broken"
   version ships, re-test the feature. If it works, bump and delete the ledger row. The
   ledger is a to-do list, not an archive — a pin whose reason no longer holds gets removed.
5. **A bump updates the calling code in the same change** (idiom refresh), so the codebase
   doesn't rot into "compiles but nobody meant it." A Python runtime bump is the exception:
   the code's idioms follow the floor in `docs/standards/coding.md` §1, not the CI version.
6. **A CI action is pinned to a full commit SHA**, with the release it resolves to as a
   trailing `# vX.Y.Z` comment (ONEUP-0137). A bump changes both, and the SHA comes from the
   command under *How to check what's behind*.

## Known-incompatibility ledger

Pins that are **behind latest on purpose**. Empty rows mean "nothing is knowingly held
back." Add a row only for a *deliberate* older pin; a merely-not-yet-bumped dependency is a
backlog item, not a ledger entry.

| Dependency | Pinned to | Latest available | First broken version | Why held back | Re-test when |
|---|---|---|---|---|---|
| GitHub runner image (`runs-on`) | `ubuntu-22.04` | `ubuntu-24.04`+ | — (not a break) | **Compatibility floor.** The AppImage is built on an older glibc so it runs on older openSUSE/other distros; a newer runner would raise the minimum glibc and shrink the audience. | Only if we drop the "runs on old glibc" goal, or AppImage tooling changes the target. |

*Rows removed from this ledger, and why: `docs/history/dependencies.md`.*

## Current dependency snapshot (verified 2026-07-26; re-checked 2026-08-19, 2026-08-31 and 2026-10-01)

Recorded so the next sweep has a baseline:

- `actions/checkout` → **`3d3c42e5aac5ba805825da76410c181273ba90b1`** (`v7.0.1`) — current.
- `actions/setup-python` → **`6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`** (`v7.1.0`) — current (2026-11-25).
- `actions/upload-artifact` → **`cf430e030ddbb5b0abf93d22962f4752f3646cd9`** (`v7.0.2`) — current (2026-11-25).
- `actions/download-artifact` → **`9000827ccba6bdab643e8b6fd33ac0654aef8333`** (`v8.0.2`) — current (2026-11-25).

The two artifact actions carry the AppImage from the build job to the publish job, the only
one that can write (ONEUP-0430). The release itself is published with the runner's own `gh`
(ONEUP-0141).

**Why a SHA (rule 6).** A major tag is mutable — its publisher can repoint
`v7` at any commit — so the tag says which release we *asked* for and not which
code runs. `zizmor` reports the tag form as `unpinned-uses`, High. The `# vX.Y.Z`
comment is **what the sweep below compares against**; the SHA itself is not a version and
cannot be read as one. Verified at the pin: every one of the three major tags
resolved to exactly the SHA recorded here, so pinning changed no behaviour.

This is **not** a ledger entry. Nothing is held back — each pin is the latest
release, spelled immutably. Rule 2's "older pin" test asks which release you are
on, and the answer is unchanged.

- `python-version` in `.github/workflows/release.yml` → **`3.14`**. Bumped as
  ONEUP-0004 on 2026-08-19, the 2.0 dependency refresh. Re-verified at the bump
  rather than recalled: 3.14 is the current stable series (3.14.7, EOL 2030-10-31), and
  PySide6 6.11.2 still ships `cp310-abi3` wheels at `requires_python <3.15,>=3.10`, so
  the 2026-07-26 sweep (`docs/history/dependencies.md`) still holds. The three action pins above were re-checked the same day
  and are all still current.
- **PySide6** → **`6.11.2`** and **PyInstaller** → **`6.22.3`** in the AppImage build — current
  (2026-10-01). `packaging/appimage/requirements.txt` pins the whole resolved set, so a
  rebuild of a release bundles the toolkit it shipped with (ONEUP-0060). The release
  workflow's window suite installs the same file, so a release is tested on that toolkit. Like the action
  pins, this is not a ledger entry: nothing is held back. The RPM takes the distro's
  `python3-pyside6` and pins nothing. Requires only Qt 6 idioms (new-style `connect`, scoped
  enums where practical).
- **cryptography** → **`50.0.2`**, with its dependencies **cffi** `2.1.1` and **pycparser**
  `3.12`, in the AppImage build — current (2026-11-08: `pip index versions cryptography`
  lists 50.0.2 as the newest, and resolving it beside the pinned PySide6 and PyInstaller
  adds only those two). It checks a self-update's signature (ONEUP-0112 §4.10). The RPM
  gains nothing: OneUp imports it only inside functions, so a package install, which never
  verifies a download, runs without it (INV-17).
- **jeepney** → **`0.9.0`** — current (2026-10-14: `pip index versions jeepney` lists
  0.9.0 as the newest, and Tumbleweed's `python313-jeepney` is `0.9.0-1.4`). The D-Bus
  library on both sides of the system service (ONEUP-0249 §4.3). The RPM takes the
  distro's package. The engine imports it only inside functions, so the AppImage's
  engine, which takes the sudo route, runs without it (INV-12). The release workflow's
  service suite installs it by the sha256 of each file PyPI holds for it, so a bump
  changes those hashes in `release.yml` too (ONEUP-0430).
- **appimagetool** → **`1.9.1`** and the AppImage **type2-runtime** → **`20251108`** — the
  newest tagged release of each (2026-11-11: `gh api repos/AppImage/<repo>/releases`).
  `packaging/appimage/build-appimage.sh` fetches each by tag and checks a sha256 written
  beside it, and the engine suite fails a fetch without one (ONEUP-0391). Before that
  both came from the moving `continuous` release, unchecked (`security.md` §8.2). A bump
  changes the tag and the checksum together; GitHub records each asset's sha256 as its
  `digest`. Not a ledger entry: nothing is held back.
- `zypper`, `flatpak`, `fwupd`, `snapper` — host tools, versioned by the user's openSUSE
  install; OneUp calls stable CLI surfaces.

## How to check what's behind

```bash
# CI actions — latest release tag. Compare each against the `# vX.Y.Z` comment
# beside its pin in .github/workflows/release.yml, never against the SHA.
for r in actions/checkout actions/setup-python actions/upload-artifact actions/download-artifact; do
  echo "$r -> $(gh api repos/$r/releases/latest -q .tag_name)"
done
# …and the SHA a tag resolves to, when bumping a pin:
#   gh api repos/<owner>/<repo>/commits/<tag> -q .sha
# Python runtime — latest stable release; compare with python-version in release.yml:
curl -s https://endoflife.date/api/python.json | python3 -c 'import json,sys; print("python ->", json.load(sys.stdin)[0]["latest"])'
# AppImage build packages — latest on PyPI; compare with packaging/appimage/requirements.txt,
# and on a bump replace the whole set with the resolution that file's header names, then
# run packaging/appimage/hash-requirements.py to write each pin's hashes:
python3 -m pip index versions PySide6 | head -1; python3 -m pip index versions pyinstaller | head -1
python3 -m pip index versions cryptography | head -1
# AppImage tools — newest tagged release, and its sha256, against build-appimage.sh:
for r in appimagetool type2-runtime; do
  gh api "repos/AppImage/$r/releases" -q '[.[] | select(.tag_name != "continuous")][0] | .tag_name'
done
#   gh api repos/AppImage/<repo>/releases/tags/<tag> -q '.assets[] | .name + " " + .digest'
# Host packages (openSUSE):
zypper search -s --provides --match-exact python3-pyside6
```

## What checks this

| Rule | What catches a breach |
| --- | --- |
| use the latest stable release | nothing automatic — the sweep under *How to check what's behind* is run by hand |
| a pin older than latest carries a written reason | nothing automatic |
| a security advisory against a held pin ends its exemption | nothing automatic |
| a CI action is pinned to a full commit SHA | `local-CI.sh` runs `zizmor`, which reports the tag form as `unpinned-uses`; best-effort, skipped where `zizmor` is not installed |
| a bump updates the calling code in the same change | nothing automatic |
| the ledger records each known incompatibility | nothing automatic |

**Nothing here is gated.** *"Is this the latest version?"* can only be answered by a
network call, which `docs/standards/testing.md` §2.3 allows only in an opt-in scenario,
and no scenario checks versions. The catcher is the sweep, and a sweep is a habit, not a
gate — so the honest reading of a green `local-CI.sh` is that it says nothing whatever about
whether these dependencies are current.

## Cold-eyes loop log

The rows are in [`docs/reviews/dependencies-loop-log.md`](../reviews/dependencies-loop-log.md).
