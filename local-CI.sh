#!/usr/bin/env bash
#
# Local CI — run this before every push so failures are caught here, not on GitHub.
#
# It gates on the same test suite GitHub CI runs, plus checks CI doesn't (lint,
# packaging validation, version lockstep, documentation) — all best-effort: a gate
# whose tool isn't installed is skipped, never silently passed. The AppImage build
# (packaging/appimage/build-appimage.sh — the same step the release workflow runs)
# is opt-in via --full, because it downloads appimagetool and its runtime from GitHub
# on every run and can stall on a slow/filtered link (e.g. a VPN). GitHub CI builds and
# verifies the AppImage on every tag push, so the local build is a convenience.
#
# Usage:
#   ./local-CI.sh          fast gates — tests, lint, packaging validation, version
#                          lockstep, documentation. The reliable pre-push check.
#   ./local-CI.sh --full   also run the AppImage build (stopped after BUILD_LIMIT).
#   ./local-CI.sh --docs   ONLY the gates that can read a markdown file — the version
#                          lockstep (CHANGELOG.md is one of the six sites), bump.py's
#                          functional test (bump rewrites the CHANGELOG heading, adds the
#                          release link and moves the [Unreleased] compare link) and
#                          tests/docs-check.py.
#
# How long each takes: docs/standards/workflow.md §6.
#
# A pre-push hook (githooks/pre-push) runs the fast gates automatically before a push, and
# picks --docs when every path in the push ends in .md (ONEUP-0114). The hook decides the
# MODE; this script stays the one place that says what each gate is.
set -uo pipefail
cd "$(dirname "$0")" || exit 1

FULL=false
DOCS=false
# Every argument is read: reading only the first let `--docs --full` drop --full and
# `--docs --bogus` pass a typo silently (ONEUP-0186).
for arg in "$@"; do
    case "$arg" in
        --full) FULL=true ;;
        --docs) DOCS=true ;;
        *)      printf 'local-CI: unknown argument %s (expected --full or --docs)\n' "$arg" >&2
                exit 2 ;;
    esac
done
if $FULL && $DOCS; then
    echo "local-CI: --docs runs only the document gates, so it cannot be combined with --full" >&2
    exit 2
fi

# Seconds the --full AppImage build may take.
BUILD_LIMIT=600

fail=0
# Every suite's log goes in a directory of this run's own (ONEUP-0203). The fixed
# /tmp/local-ci-*.log names were shared by every gate run on the machine, so two runs
# at once overwrote each other's logs and read each other's tallies. Removed when the
# run passes; kept, and named in the verdict, when it fails. They live under the state
# directory, not /tmp: /tmp is RAM here and is emptied at every boot, and that lost the
# only full log of the engine suite's one unexplained red (ONEUP-0263). An absolute
# XDG_STATE_HOME is honoured, as the app honours it; anything else falls back.
case "${XDG_STATE_HOME:-}" in
    /*) ci_state="$XDG_STATE_HOME/oneup-ci" ;;
    *)  ci_state="$HOME/.local/state/oneup-ci" ;;
esac
# Checked: with no folder every suite would write to /, and the red gate would blame the suites.
if ! { mkdir -p "$ci_state" \
       && LOGS=$(mktemp -d "$ci_state/local-ci.$(date +%Y-%m-%d_%H%M%S).XXXXXX"); }; then
    printf 'local-CI: cannot make a log folder under %s — no gate was run\n' "$ci_state" >&2
    exit 2
fi
# How far on a run is, for `quiet-machine queue` on a machine that has it. Each gate below
# ends in one `tasks +1`, a background job counting as one. A new gate raises the total.
tasks() { if command -v quiet-machine >/dev/null 2>&1; then quiet-machine tasks "$1" || true; fi; }
if $DOCS; then tasks 4; elif $FULL; then tasks 13; else tasks 12; fi

step() { printf '\n\033[1m==> %s\033[0m\n' "$1"; }
ok()   { printf '  \033[32mok\033[0m   %s\n' "$1"; }
bad()  { printf '  \033[31mFAIL\033[0m %s\n' "$1"; fail=1; }
# A run that skipped a gate is not a full run, so the skip is noted: record_pass below
# reads it, and the machine-wide hook's --run-gate reads $ANTS_GATE_SKIPPED.
skip() {
    printf '  --   skip %s (%s)\n' "$1" "$2"
    printf '%s\n' "$1" | tee -a "$LOGS/skipped" >>"${ANTS_GATE_SKIPPED:-/dev/null}"
}

# The id of the tree a commit of every working file, untracked ones included, would have.
# Worked out in an empty index of its own: nothing is staged, and every file is read, where
# a copy of the real index could vouch for one it remembers. Fails outside a repository.
work_tree() {
    local prefix
    prefix=$(git rev-parse --show-prefix 2>/dev/null) && [[ -z "$prefix" ]] || return 1
    rm -f "$LOGS/index"
    GIT_INDEX_FILE="$LOGS/index" git add -A . 2>/dev/null &&
        GIT_INDEX_FILE="$LOGS/index" git write-tree
}

# Record a full pass under its tree, so githooks/pre-push does not run the same gates
# again on a commit of exactly these files (ONEUP-0552; local-gate.md §7.1 in the
# machine-wide standards owns the record's form and place). No record after --docs, a
# skipped gate, or a file that changed during the run: each left something unchecked.
record_pass() {
    local passed
    $DOCS && return
    [[ -n "$tree_before" && ! -s "$LOGS/skipped" ]] || return
    [[ "$(work_tree)" == "$tree_before" ]] || return
    passed="$(git rev-parse --path-format=absolute --git-common-dir)/ants-gate-passed"
    mkdir -p "$passed" && echo "local-CI.sh, $(date -Iseconds)" >"$passed/$tree_before" &&
        echo "  Recorded: a push of exactly these files will not run the gates again."
}
# What a failed suite prints (ONEUP-0263). The last lines alone lost the names of three
# failures that had scrolled past them, so every FAIL line comes first, under the TEST:
# heading it belongs to, then the tail for context, then how busy the machine was: a
# red that does not come back when re-run alone is most likely a race lost under load.
show_failure() {  # $1 = the suite's log
    awk '/^TEST:/ { t = $0; shown = 0; next }
         /^ *FAIL/ { if (!shown && t != "") { print t; shown = 1 } print }' "$1"
    printf '  --- last lines of %s ---\n' "${1##*/}"
    tail -25 "$1"
    printf '  load average when it failed (1, 5, 15 min): %s\n' \
        "$(cut -d' ' -f1-3 /proc/loadavg 2>/dev/null || echo unknown)"
}

# The "Passed: N   Failed: M" line every suite prints last (docs-check prints "Checked:").
tally() { grep -oE '(Passed|Checked): [0-9]+   Failed: [0-9]+' "$1" | tail -1; }

# One line for a suite that may skip: 77 is the suites' "cannot run here" status.
report_suite() {  # $1 = its name, $2 = its exit status, $3 = its log, $4 = why 77 skips it
    if [[ $2 == 0 ]]; then
        ok "$1 — $(tally "$3")"
    elif [[ $2 == 77 ]]; then
        skip "$1" "$4"
    else
        bad "$1${2:+ (exit $2)}"; show_failure "$3"
    fi
}

# The window suite runs as two background passes, reported once both have ended.
gui_smoke_start() {  # $1 = label ('' for the default pass), $2.. = the suite's arguments
    local label="$1"; shift
    local log="$LOGS/gui${label:+-$label}.log"
    ( python3 tests/gui-smoke.py "$@" >"$log" 2>&1; echo $? >"$log.rc"; tasks +1 ) &
}
gui_smoke_report() { # $1 = label, as given to gui_smoke_start
    local label="$1"
    local log="$LOGS/gui${label:+-$label}.log"
    report_suite "tests/gui-smoke.py${label:+ ($label)}" "$(cat "$log.rc" 2>/dev/null)" \
        "$log" "PySide6 not installed"
}

# --- how --docs splits this script -------------------------------------------
# The gates that cannot read a markdown file are in three functions, suite_gates,
# source_gates and static_gates, which --docs does not run. The bump test is reported
# between the last two; the lockstep, documentation and --full steps follow. Those always
# run. A new gate goes in one of the three functions unless it reads markdown; one outside
# them all runs on a docs-only push.

# source_gates and static_gates run as one background job beside the window passes
# (ONEUP-0552): each writes to a log of its own and is printed later, in its place.
gates_start() {  # $@ = the gate functions, run one after another
    (
        for g in "$@"; do
            fail=0
            "$g" >"$LOGS/$g.out" 2>&1
            echo "$fail" >"$LOGS/$g.out.rc"
            tasks +1
        done
    ) &
}
gates_report() { # $1 = a function given to gates_start; call after `wait`
    cat "$LOGS/$1.out"
    case "$(cat "$LOGS/$1.out.rc" 2>/dev/null)" in
        0) ;;
        1) fail=1 ;;
        *) bad "$1 did not finish" ;;
    esac
}

tree_before=$(work_tree) || tree_before=""

# --- theme files (ONEUP-0586 §7) ----------------------------------------------
# Reading, writing and keeping the user's own colour themes, with no window. Exit 77
# means PySide6 is not installed here. On its own because --docs runs it too: it checks
# docs/making-a-theme.md against the code (ONEUP-0617).
theme_file_gate() {
    step "Theme file suite"
    python3 tests/theme-file-test.py >"$LOGS/themefile.log" 2>&1
    report_suite "tests/theme-file-test.py" $? "$LOGS/themefile.log" "PySide6 not installed"
    tasks +1
}

suite_gates() {

    # --- engine test suite ------------------------------------------------------
    # release.yml mirrors the test suites by name, so a new one goes there too
    # (docs/standards/workflow.md §6.1). tests/docs-check.py has no mirror: it checks the
    # documents, not what OneUp does, so it runs only here.
    #
    # ONEUP_TEST_NETWORK=1 opts in to the network-dependent checks (ONEUP-0094 T-1: the
    # download-recovery host is still served). This is the run that owns them — the release
    # workflow deliberately does not opt in, so it cannot be failed by somebody else's outage.
    #
    # The default is honoured rather than forced, because githooks/pre-push runs THIS script
    # and so inherited the opt-in it is documented as declining: an openSUSE CDN outage failed
    # a push, which is the outcome the split exists to prevent. The hook passes 0 (ONEUP-0097).
    step "Engine test suite"
    if ONEUP_TEST_NETWORK="${ONEUP_TEST_NETWORK:-1}" bash tests/run-tests.sh >"$LOGS/tests.log" 2>&1; then
        ok "tests/run-tests.sh — $(tally "$LOGS/tests.log")"
    else
        bad "tests/run-tests.sh"; show_failure "$LOGS/tests.log"
    fi
    tasks +1

    # --- engine parser unit tests -----------------------------------------------
    # The pure half of the engine (oneup/engine/parsers.py): to_bytes, the two
    # download-size wordings, the progress wordings, `zypper lr -u` output and the
    # lock file's text. Table-driven, because as pure functions these are reachable
    # without a full engine run — docs/specs/ONEUP-0054-python-engine.md §4.3.4.
    step "Engine parser unit tests"
    if python3 tests/parsers-test.py >"$LOGS/parsers.log" 2>&1; then
        ok "tests/parsers-test.py — $(tally "$LOGS/parsers.log")"
    else
        bad "tests/parsers-test.py"; show_failure "$LOGS/parsers.log"
    fi
    tasks +1

    # --- the system service's own suite (ONEUP-0249 §7) -------------------------
    # A private dbus-daemon, a fake polkit and mock binaries: the service's sessions, caps,
    # validators and job relay, with no root. Exit 77 means dbus-daemon or jeepney is not
    # installed here — a skip, as for the GUI suite. Run after the engine suite, never beside
    # it (ONEUP-0263).
    step "System service suite"
    python3 tests/service-test.py >"$LOGS/service.log" 2>&1
    report_suite "tests/service-test.py" $? "$LOGS/service.log" "dbus-daemon or jeepney not installed"
    tasks +1

    # --- the self-update's Qt-free half (ONEUP-0112 §7) --------------------------
    # Versions, the release list, the signature, the swap, the relaunch and the signing
    # script, with a throwaway key and no network. Exit 77 means cryptography is not
    # installed here — a skip locally; release.yml installs it and fails on 77.
    step "Self-update suite"
    python3 tests/self-update-test.py >"$LOGS/selfupdate.log" 2>&1
    report_suite "tests/self-update-test.py" $? "$LOGS/selfupdate.log" "cryptography not installed"
    tasks +1

    theme_file_gate

    # --- headless GUI smoke test ------------------------------------------------
    # Constructs the PySide6 window offscreen and feeds it engine markers. Exit 77
    # means PySide6 isn't installed here — a skip, not a failure (matches the
    # engine's skip-cleanly-for-absent-tools convention).
    # Its G3 scenario (ONEUP-0054) launches the real Python engine through the window's
    # own code path, so this one pass proves the pair as well as the window.
    # The two passes run side by side (ONEUP-0265): each is one single-threaded process
    # of about 640 MB in its own sandbox HOME, and the gate waits on the slower one.
    # Beside them run only the source and static gates, one after another in one job
    # (ONEUP-0552); the engine suite stays on its own (ONEUP-0263). The two passes can
    # overlap because the ONEUP-0260 sleeper has a duration of its own (ONEUP-0264):
    # neither pass counts the other's sleeper as a leak.
    step "GUI smoke test (offscreen)"
    gates_start source_gates static_gates
    gui_smoke_start ""
    # ONEUP-0032 INV-5: the whole suite again with Qt's -reverse, so a widget that
    # hard-codes a side fails here rather than in front of a Hebrew or Arabic user.
    # A second process, because -reverse is read when the QApplication is built; the
    # suite's first assertion in this pass is that it really is right-to-left.
    gui_smoke_start "right-to-left" -reverse
    wait
    gui_smoke_report ""
    gui_smoke_report "right-to-left"
    gates_report source_gates
}

# shellcheck disable=SC2329  # run by name, through gates_start
source_gates() {

    # --- package structure (docs/specs/ONEUP-0034-gui-modules.md §5) ------------
    # INV-2/3/4/12, plus ONEUP-0054's engine-launch rule: the ones that pass review by
    # looking correct and fail later somewhere that looks unrelated — a path constant
    # bound by name so a test's redirect stops redirecting, an engine module importing
    # oneup.gui, a second module computing its own HERE, the entry point imported from
    # inside the package, and a launch site naming its own program instead of going
    # through paths.engine_argv. Stdlib-only, so it never skips.
    step "Package structure (oneup/)"
    if python3 tests/imports-test.py >"$LOGS/imports.log" 2>&1; then
        ok "tests/imports-test.py — $(tally "$LOGS/imports.log")"
    else
        bad "tests/imports-test.py"; show_failure "$LOGS/imports.log"
    fi

    # --- translation groundwork (docs/specs/ONEUP-0032-i18n.md §5) ---------------
    # The source checks that keep the window translatable and mirrorable: no locale
    # machinery in the engine, no explicit layout direction, no font-merging switched
    # off, no size cap a translation could outgrow. Those always run. Its catalogue check
    # needs the Qt translation tools: exit 77 means that one was skipped and the rest
    # passed (ONEUP-0620).
    step "Translation groundwork (oneup/)"
    python3 tests/i18n-check.py >"$LOGS/i18n.log" 2>&1
    report_suite "tests/i18n-check.py" $? "$LOGS/i18n.log" \
        "the catalogue check only: pyside6-lupdate or pyside6-lrelease not installed"

    # --- Python syntax ----------------------------------------------------------
    # compileall over the package, not py_compile over one file: a module nobody has
    # imported yet is exactly the one a split leaves broken.
    step "Python compile (updater.py, bump.py, oneup/)"
    if python3 -m py_compile updater.py bump.py && python3 -m compileall -q oneup; then
        ok "py_compile updater.py bump.py + compileall oneup/"
    else bad "py_compile"; fi
}
# shellcheck disable=SC2329  # run by name, through gates_start
static_gates() {

    # --- lint (best-effort) -----------------------------------------------------
    step "Lint"
    if command -v shellcheck >/dev/null 2>&1; then
        # SC2001 is a documented false positive (sed used deliberately for per-line
        # munging) — see .ants_review_falsepos.jsonl.
        # -x so it follows tests/run-tests.sh's `source tests/mock-env.sh`; without it
        # every symbol the sandbox defines reads as unassigned (ONEUP-0054 stage 6).
        if shellcheck -x -e SC2001 update_system.sh tests/run-tests.sh tests/mock-env.sh \
                packaging/appimage/build-appimage.sh packaging/rpm/inspect-rpm.sh local-CI.sh \
                release.sh githooks/pre-push; then
            ok "shellcheck"; else bad "shellcheck"; fi
    else skip "shellcheck" "not installed"; fi
    if command -v ruff >/dev/null 2>&1; then
        if ruff check . -q; then ok "ruff (pyproject.toml rule set)"
        else bad "ruff (pyproject.toml rule set)"; fi
    else skip "ruff" "not installed"; fi
    # The release workflow holds the only token that can publish, so it gets the strictest
    # audit zizmor has: its default persona did not report release.yml's workflow-wide
    # write grant, and pedantic did (ONEUP-0431). --offline: no push waits on GitHub's API.
    if command -v zizmor >/dev/null 2>&1; then
        if zizmor --offline --persona=pedantic --quiet .github/workflows/ >"$LOGS/zizmor.log" 2>&1; then
            ok "zizmor --persona=pedantic (.github/workflows/)"
        else
            bad "zizmor --persona=pedantic (.github/workflows/)"; cat "$LOGS/zizmor.log"
        fi
    else skip "zizmor" "not installed"; fi

    # --- ONEUP-0027 INV-5: no colour literal outside a palette -------------------
    # A theme reaches only what the palettes hold, so a literal left in a painter or
    # in the stylesheet template is a colour no theme can recolour — the app would
    # repaint around an unchanged switch, or around a Run button that stayed azure.
    #
    # THREE exemptions, and they are the whole list: the palette dictionaries
    # themselves (including the two high-contrast overlays), the derivation's blend
    # anchors _BLACK and _WHITE, which are the ends of the sRGB range rather than
    # colours anyone chose, and comments.
    #
    # It does NOT catch a colour computed at run time; nothing does, and INV-6's
    # repaint check is what would notice the effect.
    # An empty hit list is a pass only if files were actually read: a glob matching
    # nothing, or an awk that failed to open them, also leaves it empty, and the gate
    # then reported ok having scanned nothing (ONEUP-0161).
    inv5_files=(oneup/gui/*.py)
    inv5_hits=$(
        awk '
            # Neither skip outlives its file: one left open would hide every later file.
            FNR == 1                   { inpal = 0; incom = 0 }
            # Inside a palette dict: from `_NAME = dict(` to the closing paren.
            # A dict that CLOSES on its own line opens nothing. `_FONT_SCALE` is one,
            # and it sits above the stylesheet templates — so the skip it opened ran
            # to the closing paren of the NEXT dict, and _QSS and _HC_QSS were
            # never scanned at all. With the hex-only pattern below, that is how four rgba
            # literals sat in the row-ring gradient with this gate green (ONEUP-0179).
            /^_[A-Z_]+ = dict\(/       { if ($0 !~ /\)[[:space:]]*$/) inpal = 1; next }
            inpal && /^\)/             { inpal = 0; next }
            inpal                      { next }
            # Comments and the two named blend anchors. A comment is `#` followed by
            # space, another `#`, or a rule; `#Name {` is a QSS ID SELECTOR, and
            # skipping those hid every colour written on the selector line itself.
            /^[[:space:]]*#([[:space:]]|#|-|$)/ { next }
            # QSS block comments, now that the templates are scanned at all: their
            # prose quotes hex values on purpose. Like the `#` rule this skips the
            # whole line, so a colour sharing a line with a trailing /* ... */ is not
            # seen — the same blind spot as a trailing `#` comment, stated rather
            # than discovered.
            # Only at the start of a line: "/*" also ends a shell pattern in Python text,
            # and one of those hid the rest of its file (ONEUP-0617).
            /^[[:space:]]*\/\*/         { incom = 1 }
            incom                      { if (/\*\//) incom = 0; next }
            /^_BLACK = |^_WHITE = /    { next }
            /#[0-9a-fA-F]{6}/          { print FILENAME ":" FNR ": " $0; next }
            # A DECIMAL rgba() triple is a colour literal too: a hex-only pattern
            # cannot see one (ONEUP-0179). `_rgba(` and the f-string that builds one are not
            # literals and do not match: a digit must follow the paren.
            /rgba\([0-9]/              { print FILENAME ":" FNR ": " $0; next }
            /QColor\(["'"'"']/          { print FILENAME ":" FNR ": " $0; next }
            # awk ERE has no \b, so the boundary is spelled out. Written as \b first,
            # this branch matched NOTHING and the gate looked complete while testing
            # two of its three cases — found by running it against a seeded Qt.white,
            # not by reading it (CLAUDE.md § 6).
            /(^|[^A-Za-z0-9_.])Qt\.(white|black|red|green|blue|cyan|magenta|yellow|gray|darkGray|lightGray)([^A-Za-z0-9_]|$)/ {
                                         print FILENAME ":" FNR ": " $0 }
        ' "${inv5_files[@]}"
    )
    inv5_rc=$?
    if [[ ! -e "${inv5_files[0]}" || $inv5_rc -ne 0 ]]; then
        bad "INV-5 scanned nothing (no oneup/gui/*.py, or awk failed: exit $inv5_rc)"
    elif [ -z "$inv5_hits" ]; then
        ok "INV-5 no colour literal outside a palette"
    else
        printf '%s\n' "$inv5_hits" | head -20
        bad "INV-5 colour literal(s) outside a palette"
    fi

    # --- packaging validation (best-effort) -------------------------------------
    step "Packaging validation"
    if command -v desktop-file-validate >/dev/null 2>&1; then
        if desktop-file-validate data/za.co.antsprojectshub.OneUp.desktop; then ok "desktop-file-validate"
        else bad "desktop-file-validate"; fi
    else skip "desktop-file-validate" "not installed"; fi
    if command -v appstreamcli >/dev/null 2>&1; then
        if appstreamcli validate --no-net data/za.co.antsprojectshub.OneUp.metainfo.xml \
                >"$LOGS/appstream.log" 2>&1; then ok "appstreamcli validate"
        else bad "appstreamcli validate"; cat "$LOGS/appstream.log"; fi
    else skip "appstreamcli" "not installed"; fi

    # The service's D-Bus policy must parse, or the system bus ignores the whole file.
    if command -v xmllint >/dev/null 2>&1; then
        if xmllint --noout data/za.co.antsprojectshub.OneUp1.conf; then ok "xmllint (D-Bus policy)"
        else bad "xmllint (D-Bus policy)"; fi
    else skip "xmllint" "not installed"; fi
}
if $DOCS; then theme_file_gate; else suite_gates; fi

# --- bump.py functional test ------------------------------------------------
# NOT skipped by --docs: bump.py rewrites the CHANGELOG heading, adds its release link and moves the
# [Unreleased] compare link, so a malformed [Unreleased] is a markdown edit that fails here and nowhere else.
# Runs a real bump in a throwaway repo copy and asserts every version site
# advances (incl. the CHANGELOG [Unreleased] compare base). Stdlib-only, exit 0/1.
step "bump.py functional test"
if python3 tests/bump-test.py >"$LOGS/bump.log" 2>&1; then
    ok "tests/bump-test.py — $(tally "$LOGS/bump.log")"
else
    bad "tests/bump-test.py"; show_failure "$LOGS/bump.log"
fi
tasks +1
if ! $DOCS; then gates_report static_gates; fi

# --- version lockstep (the six sites docs/standards/workflow.md §5.1 documents) ---
# NOT skipped by --docs: CHANGELOG.md is markdown AND one of the six sites.
step "Version lockstep (six sites must agree)"
# Seven readings of the six sites: _service holds the version twice. The sites are also
# listed in bump.py, which writes them, and in release.sh's `bumped` files; change all three.
v_py=$(grep -oP 'APP_VERSION = "\K[^"]+' oneup/__init__.py)
v_spec=$(grep -oP '^Version:\s+\K\S+' packaging/rpm/oneup.spec)
v_speclog=$(grep -oP '^\* .* - \K[0-9]+\.[0-9]+\.[0-9]+' packaging/rpm/oneup.spec | head -1)
v_fmt=$(grep -oP 'versionformat">\K[^<]+' packaging/obs/_service)
# The revision is the git TAG, so it must carry its v: a bare 2.0.0 names no ref OBS can
# clone, and read as nothing here it fails the gate below (ONEUP-0430).
v_rev=$(grep -oP 'revision">v\K[^<]+' packaging/obs/_service)
v_meta=$(grep -oP '<release version="\K[^"]+' data/za.co.antsprojectshub.OneUp.metainfo.xml | head -1)
v_chg=$(grep -oP '^## \[\K[0-9]+\.[0-9]+\.[0-9]+' CHANGELOG.md | head -1)
printf '  oneup/__init__.py=%s spec=%s spec%%changelog=%s _service.fmt=%s _service.rev=%s metainfo=%s CHANGELOG=%s\n' \
    "$v_py" "$v_spec" "$v_speclog" "$v_fmt" "$v_rev" "$v_meta" "$v_chg"
# Seven empty strings also compare equal, so a site read as nothing must fail first:
# a grep without -P support returns nothing for every one of them, and this gate then
# printed a green tick having checked nothing (ONEUP-0161).
unread=""
for site in v_py v_spec v_speclog v_fmt v_rev v_meta v_chg; do
    [[ -n "${!site}" ]] || unread+=" $site"
done
if [[ -n "$unread" ]]; then
    bad "could not read the version at:$unread (is grep built with -P support?)"
elif [[ "$v_py" == "$v_spec" && "$v_py" == "$v_speclog" && "$v_py" == "$v_fmt" \
      && "$v_py" == "$v_rev" && "$v_py" == "$v_meta" && "$v_py" == "$v_chg" ]]; then
    ok "all six version sites = $v_py"
else
    bad "version sites disagree (see line above)"
fi
tasks +1

# --- documentation (the rules of docs/standards/documentation.md a script can settle) ---
# Reports, never repairs (workflow.md §6.1): it names the file, the line and the rule, and
# the author decides what the right text is.
step "Documentation"
if python3 tests/docs-check.py >"$LOGS/docs.log" 2>&1; then
    ok "tests/docs-check.py — $(tally "$LOGS/docs.log")"
else
    bad "tests/docs-check.py"; show_failure "$LOGS/docs.log"
fi
tasks +1

# --- AppImage build (opt-in; also built + verified by GitHub CI on a tag push) ---
if $FULL; then
    step "AppImage build (--full; same step the release workflow runs)"
    # The build downloads appimagetool and its runtime from GitHub each run, which can stall on a
    # slow/filtered link — cap it so local CI fails cleanly instead of hanging.
    if timeout "$BUILD_LIMIT" bash packaging/appimage/build-appimage.sh; then
        ok "build-appimage.sh → OneUp-x86_64.AppImage"
    else
        rc=$?
        if [[ $rc -eq 124 ]]; then
            bad "build-appimage.sh timed out after $((BUILD_LIMIT / 60)) min — likely a download from GitHub stalled (network/VPN), not a code fault"
        else
            bad "build-appimage.sh (exit $rc)"
        fi
    fi
    tasks +1
else
    step "AppImage build — skipped (run with --full; GitHub CI builds + verifies it on a tag push)"
fi

# --- verdict ----------------------------------------------------------------
echo
if [[ $fail -eq 0 ]]; then
    printf '\033[32m✔ Local CI passed — safe to push.\033[0m\n'
    record_pass
    rm -rf "$LOGS"
else
    printf '\033[31m✗ Local CI FAILED — fix the above before pushing.\033[0m\n'
    echo "  The suites' full logs are in $LOGS"
fi
exit $fail
