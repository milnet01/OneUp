#!/usr/bin/env bash
#
# One-command OneUp release. Does the whole thing:
#   1. bump every version site to X.Y.Z (./bump.py, from CHANGELOG [Unreleased]),
#   2. gate with ./local-CI.sh (tests, lint, validation, version lockstep),
#   3. commit, tag vX.Y.Z, push to GitHub — which builds the AppImage and publishes
#      the release (and the in-app update check then points users at it),
#   4. update the OBS package home:milnet:oneup/oneup via osc — which rebuilds the
#      zypper RPM so repo users get it on their next `zypper up`,
#   5. wait for GitHub's build, sign the AppImage on this PC and upload the signature,
#      without which no installed AppImage is offered the update (ONEUP-0112 §4.9).
#
# Usage:
#   ./release.sh X.Y.Z               full release (GitHub + OBS + signature)
#   ./release.sh X.Y.Z --no-obs      GitHub and signature only (OBS later / by hand)
#   ./release.sh X.Y.Z --yes         answer the Proceed prompt, for a run with no keyboard
#   ./release.sh --sign-only X.Y.Z   sign an existing release again, after a moved tag
#
# Prereqs: a clean tree on main, your changes already written under CHANGELOG's
# ## [Unreleased] section, a configured `osc` (for OBS), `gh` signed in, and the
# signing key at ~/.config/oneup-release/signing.key, or wherever $ONEUP_SIGNING_KEY
# points (made once with `python3 packaging/sign-release.py --generate`).
set -uo pipefail
cd "$(dirname "$0")" || exit 1

die() { echo "release: $*" >&2; exit 1; }

sign_only=false
if [[ "${1:-}" == --sign-only ]]; then
    sign_only=true
    shift
fi
ver=${1:-}
# No leading zeros, as bump.py refuses them (SemVer 2.0.0 §2; ONEUP-0430).
[[ "$ver" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] \
    || die "usage: ./release.sh X.Y.Z [--no-obs] [--yes]  or  ./release.sh --sign-only X.Y.Z (no leading zeros)"
do_obs=true
assume_yes=false
for arg in "${@:2}"; do    # every option, not just the second word (ONEUP-0186)
    case "$arg" in
        --no-obs) $sign_only && die "--sign-only takes no other option"; do_obs=false ;;
        --yes)    $sign_only && die "--sign-only takes no other option"; assume_yes=true ;;
        *)        die "unknown option $arg (expected --no-obs or --yes)" ;;
    esac
done

# The six version sites live in these five files, and they are all the release commit
# may carry (docs/standards/workflow.md §5.1). bump.py writes the sites and local-CI.sh's
# lockstep step reads them back: a new one goes in all three.
bumped=(oneup/__init__.py packaging/rpm/oneup.spec packaging/obs/_service
        data/za.co.antsprojectshub.OneUp.metainfo.xml CHANGELOG.md)

# The OBS projects that carry the oneup package. The old location, home:milnet, had its
# last update at 2.0.0 (packaging/obs/README.md).
obs_projects=(home:milnet:oneup)
# What to say whenever the OBS step cannot finish.
obs_by_hand="re-upload _service + oneup.spec via the web UI (packaging/obs/README.md)."

# The OBS checkout is removed however the script ends, an interrupt included, and only
# ever when it was actually made.
work=""
remove_obs_checkout() { [[ -n "$work" && -d "$work" ]] && rm -rf -- "$work"; }
# The download is signed in a folder of its own: the .sig is not git-ignored, and an
# untracked file in the tree stops the next release's clean-tree check.
sigdir=""
trap 'remove_obs_checkout; [[ -n "$sigdir" && -d "$sigdir" ]] && rm -rf -- "$sigdir"' EXIT

red() { printf '\033[31m%s\033[0m\n' "$*" >&2; }

# How far the release has got, so an interrupt can say what is left: empty, then
# "pushing", then "pushed". A --sign-only run starts at "pushed".
stage=""
obs_done=true
interrupted() {
    case "$stage" in
        pushing)
            red "release: interrupted while pushing v$ver. Ask GitHub whether it arrived: git ls-remote origin refs/tags/v$ver"
            red "   Nothing listed: git tag -d v$ver && git reset HEAD~1 && git checkout -- ${bumped[*]}"
            red "   then release again."
            red "   Listed: run ./release.sh --sign-only $ver"
            $obs_done || red "   and OBS is not updated: $obs_by_hand"
            ;;
        pushed)
            red "release: interrupted after v$ver was pushed. GitHub publishes it, but it is not finished:"
            red "   unless it is already signed, run ./release.sh --sign-only $ver"
            $obs_done || red "   OBS is not updated: $obs_by_hand"
            ;;
    esac
    exit 130
}
trap interrupted INT TERM

key="${ONEUP_SIGNING_KEY:-$HOME/.config/oneup-release/signing.key}"

# Scratch folders go on a real disk: /tmp is RAM on the development machine, and its
# siblings (local-CI.sh, pre-push, inspect-rpm.sh) moved off it already (ONEUP-0430).
# Only an absolute XDG_CACHE_HOME counts: a relative one lands inside the repository.
case "${XDG_CACHE_HOME:-}" in
    /*) scratch="$XDG_CACHE_HOME/oneup-release" ;;
    *)  scratch="$HOME/.cache/oneup-release" ;;
esac

# Before anything changes: is the signing key here, and is it the private half of the
# public key every installed AppImage checks against? A missing or mismatched key
# would otherwise surface only after the tag is pushed, as a release no AppImage is
# offered. sign-release.py prints only the answer, never key material.
check_signing_key() {
    echo "==> Checking the signing key"
    [[ -f "$key" ]] || die "no signing key at $key — make one with 'python3 packaging/sign-release.py --generate', or point \$ONEUP_SIGNING_KEY at it"
    python3 packaging/sign-release.py --check-key --key "$key" \
        || die "the signing key does not match oneup/gui/update_key.py's public key — not releasing"
}

# Wait for v$ver's Release build, then sign its AppImage, verify the signature
# against the COMMITTED public key — the check every AppImage makes — and upload it.
# --clobber replaces the .sig a moved tag left behind. Returns non-zero on any failure.
sign_release() {
    local sha run
    local asset=OneUp-x86_64.AppImage
    echo "==> Signing the AppImage for v$ver"
    if [[ ! -f "$key" ]]; then
        red "   No signing key at $key — make one with 'python3 packaging/sign-release.py --generate'."
        return 1
    fi
    command -v gh >/dev/null 2>&1 || { red "   gh is not installed."; return 1; }
    sha=$(git rev-parse "v$ver^{commit}") || return 1
    # The run appears a few seconds after the push. gh's own error is kept, so a lapsed
    # login or a dead network is named, not reported as a missing run (ONEUP-0430).
    local gh_err=""
    for _ in $(seq 1 30); do
        if run=$(gh run list --workflow release.yml --commit "$sha" --limit 1 \
                     --json databaseId -q '.[0].databaseId' 2>&1); then
            gh_err=""
        else
            gh_err=$run; run=""
        fi
        [[ -n "$run" ]] && break
        sleep 10
    done
    if [[ -z "$run" ]]; then
        red "   No Release workflow run found for v$ver."
        [[ -n "$gh_err" ]] && red "   gh said: $gh_err"
        return 1
    fi
    echo "   Waiting for GitHub to build the AppImage (run $run)…"
    # A non-zero watch is a failed run, or gh losing the network or its login.
    gh run watch "$run" --exit-status >/dev/null \
        || { red "   Couldn't confirm the Release workflow succeeded — see 'gh run view $run', then run ./release.sh --sign-only $ver."; return 1; }
    mkdir -p "$scratch" && sigdir=$(mktemp -d "$scratch/sign.XXXXXX") || return 1
    gh release download "v$ver" --pattern "$asset" --dir "$sigdir" \
        || { red "   Couldn't download $asset from the v$ver release."; return 1; }
    # The release is found by its tag, so what it holds is checked against the file the
    # awaited run built. Only that file is signed (ONEUP-0473).
    gh run download "$run" --name release --dir "$sigdir/built" \
        || { red "   Couldn't download what run $run built. GitHub keeps it for 14 days; after that, re-run the Release workflow."; return 1; }
    cmp -s -- "$sigdir/built/$asset" "$sigdir/$asset" \
        || { red "   The release's $asset is not the file run $run built — not signing it."; return 1; }
    python3 packaging/sign-release.py --version "$ver" --key "$key" "$sigdir/$asset" \
        || { red "   Signing failed."; return 1; }
    python3 packaging/sign-release.py --verify --version "$ver" "$sigdir/$asset" \
        || { red "   The signature does not verify against oneup/gui/update_key.py's public key."; return 1; }
    gh release upload "v$ver" "$sigdir/$asset.sig" --clobber \
        || { red "   Couldn't upload the signature."; return 1; }
    echo "   Signed and uploaded $asset.sig."
}

if $sign_only; then
    git rev-parse "v$ver" >/dev/null 2>&1 || die "there is no tag v$ver"
    check_signing_key
    stage=pushed
    sign_release || { red "release: v$ver is NOT signed — no AppImage will be offered it."; exit 4; }
    exit 0
fi

# Refused before the bump, not at the prompt after local CI: read on a closed stdin
# aborts there and leaves the bump in the tree (ONEUP-0460).
$assume_yes || [[ -t 0 ]] \
    || die "no keyboard to answer the Proceed prompt — run with --yes to release unattended"
[[ -z "$(git status --porcelain)" ]] || die "working tree not clean — commit or stash first"
[[ "$(git rev-parse --abbrev-ref HEAD)" == "main" ]] || die "not on the main branch"
git rev-parse "v$ver" >/dev/null 2>&1 && die "tag v$ver already exists"
check_signing_key

echo "==> Bumping to $ver"
./bump.py "$ver" || die "bump failed (is there a non-empty ## [Unreleased] in CHANGELOG.md?)"

echo "==> Local CI"
if ! ./local-CI.sh; then
    echo "release: local CI failed — the bump is left in your tree; fix and re-run, or discard it: git checkout -- ${bumped[*]}" >&2
    exit 1
fi

echo
git --no-pager diff --stat
echo
target="commit, tag v$ver and push to GitHub"
$do_obs && target="$target, and update OBS (${obs_projects[*]})"
if $assume_yes; then
    echo "Proceeding to $target (--yes)."
else
    read -rp "Proceed to $target? [y/N] " ans
    [[ "$ans" == [yY] ]] || die "aborted — bump left in your tree (to discard it: git checkout -- ${bumped[*]})"
fi

echo "==> Commit, tag, push"
# The clean-tree check ran before the bump, local CI and the prompt. Anything the
# suites wrote, or anything edited while the prompt waited, would otherwise ride into
# the release commit unseen — so the commit takes the bumped files by name, and any
# other change stops the release (ONEUP-0186).
stray=$( { git ls-files --modified --others --exclude-standard; git diff --cached --name-only; } \
         | sort -u | grep -vxF -f <(printf '%s\n' "${bumped[@]}") )
[[ -z "$stray" ]] || die "files changed outside the version bump — not releasing:
$stray"
# Each step is checked: under no `set -e`, a failed commit would tag the old HEAD as
# v$ver and the push would publish it (ONEUP-0402).
git add -- "${bumped[@]}" || die "git add failed — nothing committed or pushed"
git commit -q -m "OneUp $ver" || die "git commit failed — nothing tagged or pushed; the bump is in your tree"
git tag "v$ver" || die "git tag failed — nothing was pushed; undo the local commit with 'git reset HEAD~1' (workflow.md §8)"
# --atomic: the branch and the tag land together or not at all. Without it a rejected
# main could still leave the tag on GitHub, and release.yml publishes a tag
# (ONEUP-0186; docs/standards/workflow.md §8's undo assumes nothing reached the remote).
$do_obs && obs_done=false
stage=pushing
if ! git push --atomic origin main "v$ver"; then
    # A lost reply also fails the push, after GitHub took it. Undoing the release then
    # would tag a second commit with a version already published, so ask (ONEUP-0617).
    if ! at=$(git ls-remote origin "refs/tags/v$ver" </dev/null); then
        die "git push failed, and GitHub could not be asked whether v$ver reached it. Look before undoing anything:
    git ls-remote origin refs/tags/v$ver"
    elif [[ -z "$at" ]]; then
        die "git push failed — nothing reached GitHub, but the commit and tag are still here. Undo them before releasing again:
    git tag -d v$ver && git reset HEAD~1 && git checkout -- ${bumped[*]}"
    elif [[ "${at%%[[:space:]]*}" != "$(git rev-parse "refs/tags/v$ver")" ]]; then
        die "git push failed: GitHub already has another v$ver, made from a different commit. Nothing was pushed. Look at it before undoing anything:
    git fetch origin refs/tags/v$ver && git show FETCH_HEAD"
    fi
    echo "   git push reported a failure, but v$ver is on GitHub — carrying on."
fi
stage=pushed
echo "   GitHub is building the AppImage and publishing the v$ver release."

if $do_obs; then
    obs_updated=true
    for proj in "${obs_projects[@]}"; do
        echo "==> Updating OBS package $proj/oneup"
        if ! command -v osc >/dev/null 2>&1; then
            echo "   osc not installed — $obs_by_hand"
            obs_updated=false
            continue
        fi
        remove_obs_checkout
        # Checked: with work empty, `cd ""` succeeds without moving and the checkout lands
        # in the repository, where it blocks the next release's clean-tree check (ONEUP-0430).
        if ! { mkdir -p "$scratch" && work=$(mktemp -d "$scratch/obs.XXXXXX"); }; then
            work=""
            echo "   could not make a folder for the OBS checkout — $obs_by_hand"
            obs_updated=false
            continue
        fi
        # osc's output is kept for the failure message, which otherwise could not say why.
        # No input: a first run asks for a login, and its question would be in that output.
        if osc_out=$( cd "$work" && osc checkout "$proj" oneup 2>&1 </dev/null ); then
            # Checked: a failed copy leaves the old files, and `osc commit` would then
            # report success for a commit that changed nothing (ONEUP-0420).
            if ! cp packaging/obs/_service packaging/rpm/oneup.spec "$work/$proj/oneup/"; then
                echo "   copy into the OBS checkout failed — $obs_by_hand"
                obs_updated=false
                continue
            fi
            # `osc add` stays out of the && chain: on a file the checkout already
            # tracks some osc versions error rather than warn, and that must not skip
            # the commit. Kept for a file that is genuinely new (ONEUP-0255).
            if ( cd "$work/$proj/oneup" \
                 && { osc add _service oneup.spec >/dev/null 2>&1 || true; } \
                 && osc commit -m "oneup $ver" ); then
                echo "   OBS updated — rebuild triggered."
            else
                echo "   osc commit failed — $obs_by_hand"
                obs_updated=false
            fi
        else
            echo "   osc checkout failed — $obs_by_hand"
            printf '   osc said: %s\n' "$osc_out"
            obs_updated=false
        fi
    done
    [[ "$obs_updated" == true ]] && obs_done=true
fi

# After OBS, --no-obs included, so neither failure skips the other (ONEUP-0112 §4.9).
signed=true
sign_release || signed=false

# A release whose OBS half failed is not a clean release, and exiting 0 with
# "Released" said it was (ONEUP-0186). GitHub has it either way; say what is left.
echo
# An unsigned release is offered to no AppImage, so its exit (4) wins over OBS's (3).
if ! $signed; then
    red "==> Released $ver, but the AppImage is NOT signed — fix that, then run ./release.sh --sign-only $ver"
    $obs_done || echo "   OBS was NOT updated either — do that by hand (see above)."
    exit 4
fi
if ! $obs_done; then
    echo "==> Released $ver to GitHub, but OBS was NOT updated — do that by hand (see above)."
    echo "   AppImage:  https://github.com/milnet01/OneUp/releases/tag/v$ver  (once CI finishes)"
    exit 3
fi
echo "==> Released $ver 🎉"
echo "   AppImage:  https://github.com/milnet01/OneUp/releases/tag/v$ver  (once CI finishes)"
# An `if`, not `$do_obs && echo`: as the last line, a false $do_obs made a successful
# --no-obs release exit 1 (found by the ONEUP-0186 probe).
if $do_obs; then
    echo "   zypper:    sudo zypper refresh && sudo zypper install oneup"
fi
