#!/usr/bin/env bash
# shellcheck extended-analysis=false  # 0.12 data-flow analysis costs ~0.5-1.6 GB here (ONEUP-0470)
#
# OneUp engine tests. No dependencies beyond bash + coreutils, bar the one stated
# below: each test builds a throwaway PATH of mock system tools (zypper, flatpak,
# sudo, …) so the real machine is never touched, runs an engine, and asserts on the
# @@MARKER@@ lines it prints. The engine is the Python one, oneup/engine/, unless
# ONEUP_ENGINE_CMD names another; a scenario about the frozen Bash fallback,
# update_system.sh, runs that by name. These lock in the behaviour that had (or could
# regress into) the false-"reboot needed" bug.
#
# The exception is the ONEUP-0114 pre-push scenario, which probes the hook against
# two real ranges of this repo's own history. It needs git and a full clone, and
# skips loudly when either is missing rather than failing.
#
# It also holds the checks of things with no suite of their own: the pre-push hook,
# local-CI.sh, release.sh and its workflow, the AppImage build's pins, the RPM's service
# files, and openSUSE's download host.
#
# Usage:  tests/run-tests.sh        # runs all tests, non-zero exit on any failure
set -uo pipefail

# The mock sandbox: the engines, the mock tools and run_engine.
# shellcheck source=tests/mock-env.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/mock-env.sh"

# Every scenario mocks sudo, so every engine the suite starts takes the sudo route, whatever
# this machine has installed or the caller's shell has set (ONEUP-0281). A scenario that
# wants the service sets ONEUP_BACKEND=service on its own command, which still wins.
export ONEUP_BACKEND=sudo
# A push from a linked worktree hands its hook GIT_DIR, which outranks `git -C`: the
# fixtures' commits would land on the real branch.
unset "${!GIT_@}"

PASS=0 FAIL=0

# ONEUP-0126: every run_engine log gets a second name in here, so the field-layout check at
# the end of the suite can read every marker the suite saw, after each scenario has deleted
# its own directory. run_engine (tests/mock-env.sh) does the linking.
HARVEST_DIR=$(mktemp -d)

check() {  # name, expected-substring, haystack
    local name="$1" needle="$2" hay="$3"
    if grep -qF -- "$needle" <<<"$hay"; then
        echo "  ok   - $name"; PASS=$((PASS+1))
    else
        echo "  FAIL - $name (missing: $needle)"; FAIL=$((FAIL+1))
    fi
}
check_absent() {  # name, forbidden-substring, haystack
    local name="$1" needle="$2" hay="$3"
    if grep -qF -- "$needle" <<<"$hay"; then
        echo "  FAIL - $name (unexpected: $needle)"; FAIL=$((FAIL+1))
    else
        echo "  ok   - $name"; PASS=$((PASS+1))
    fi
}
progress_fields() {  # step, engine output: each PROGRESS marker after its step, on one line
    grep -F "@@PROGRESS@@|$1|" <<<"$2" | sed "s/^@@PROGRESS@@|$1|//" | xargs
}
check_eq() {  # name, expected, actual
    local name="$1" want="$2" got="$3"
    if [[ "$got" == "$want" ]]; then
        echo "  ok   - $name"; PASS=$((PASS+1))
    else
        echo "  FAIL - $name (want '$want', got '$got')"; FAIL=$((FAIL+1))
    fi
}
# A scenario that cannot be staged proves nothing, so each check it would have made fails
# here by name. The tally of a broken run then still adds up to a whole one's.
unjudged() {  # why, then the name of each check that could not run
    local why="$1" name; shift
    for name in "$@"; do
        echo "  FAIL - $name (not judged: $why)"; FAIL=$((FAIL+1))
    done
}
# The same, for a scenario whose start_held_engine failed.
hold_unstaged() {  # dir, then the name of each check that could not run
    local d="$1"; shift
    unjudged "the engine never reached the hold" "$@"
    tail -5 "$d/out" 2>/dev/null | awk '{print "         " $0}'
    reap_held_engine >/dev/null 2>&1
}
check_re() {  # name, extended-regex, haystack
    local name="$1" re="$2" hay="$3"
    if grep -qE -- "$re" <<<"$hay"; then
        echo "  ok   - $name"; PASS=$((PASS+1))
    else
        echo "  FAIL - $name (no match: $re)"; FAIL=$((FAIL+1))
    fi
}
# ONEUP-0072 INV-1: every converted marker's CODE field holds codes and nothing else.
# Field 3 of STEP_END, 2 of CHECK_UNKNOWN, 1 of HINT and REMEDY must be code-shaped;
# REBOOT's reason is checked by MEMBERSHIP, because lowercase English passes the shape
# word for word — every element a component, or the whole field one standalone code.
# Argument fields are data and are not checked. `family` must appear at least once,
# since a shape check over a family nothing emitted is vacuous.
check_codes() {  # name, family, haystack
    local name="$1" family="$2" bad
    bad=$(python3 -c '
import re, sys
family, shape = sys.argv[1], re.compile(r"^[a-z0-9-]+$")
components = {"kernel-new", "graphics-driver-nvidia", "graphics-driver-generic",
              "kernel-modules"}
standalone = {"core-packages-updated", "firmware-updated"}
code_at = {"STEP_END": 2, "CHECK_UNKNOWN": 1, "HINT": 0, "REMEDY": 0}
seen = False
for line in sys.stdin.read().splitlines():
    m = re.match(r"^@@([A-Z_]+)@@\|(.*)$", line)
    if not m:
        continue
    tag, fields = m.group(1), m.group(2).split("|")
    if tag == "REBOOT":
        if len(fields) < 2:
            continue
        elems = fields[1].split(" ")
        ok = (all(e in components for e in elems)
              or (len(elems) == 1 and elems[0] in standalone))
    elif tag in code_at:
        i = code_at[tag]
        ok = i < len(fields) and bool(shape.match(fields[i]))
    else:
        continue
    seen = seen or tag == family
    if not ok:
        print(line)
if not seen:
    print(f"no @@{family}@@ code field to check")
' "$family" <<<"$3")
    if [[ -z $bad ]]; then
        echo "  ok   - $name"; PASS=$((PASS+1))
    else
        echo "  FAIL - $name (not codes: ${bad//$'\n'/ ; })"; FAIL=$((FAIL+1))
    fi
}

# ONEUP-0188: engine behaviours no end-to-end run can reach cheaply, by direct call.
# Each script exits 0 when the behaviour holds and prints what it saw otherwise. State
# lives in a scratch XDG_STATE_HOME, so nothing here reads or writes the user's own run
# records (testing.md §2).
py_case() {  # name, python source, [extra env assignments...]
    local name="$1" src="$2"; shift 2
    local d; d=$(mktemp -d)
    local why
    if why=$(env "PYTHONPATH=$REPO_ROOT" "XDG_STATE_HOME=$d" "$@" \
                 python3 -c "$src" 2>&1); then
        echo "  ok   - $name"; PASS=$((PASS+1))
    else
        echo "  FAIL - $name (${why##*$'\n'})"; FAIL=$((FAIL+1))
    fi
    rm -rf "$d"
}

# ---------------------------------------------------------------------------
echo "TEST: up-to-date system does NOT advise a reboot (the original bug)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)          exit 0 ;;
  *dup*|*update*)     echo "Nothing to do." ; exit 0 ;;
  *needs-rebooting*)  exit 0 ;;            # no reboot required
  *clean*)            exit 0 ;;
  *" lr "*|*" lr -u"*) echo "1 | repo | X | Yes | (r ) | Yes | http://x" ; exit 0 ;;
  *ps*)               exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system,cache)
check         "system reports already up to date" "@@STEP_END@@|system|ok|up-to-date" "$out"
check         "reboot marker is NO"               "@@REBOOT@@|no"  "$out"
check_re      "no-reboot marker has one field (INV-2)" '^@@REBOOT@@\|no$' "$out"
check_absent  "no false reboot=yes"               "@@REBOOT@@|yes" "$out"
check_absent  "ample free space raises no disk warning" "@@DISK@@" "$out"
rm -rf "$d"

echo "TEST: low free disk space is warned about on each mount (ONEUP-0069)"
d=$(mktemp -d); setup_common "$d"; write_idle_zypper "$d"
# 1 GiB free on every mount, under the 2 GiB the pre-flight warns at.
cat > "$d/df" <<'EOF'
#!/usr/bin/env bash
echo "Filesystem     1B-blocks        Used   Available Capacity Mounted on"
echo "/dev/mock  1099511627776 1098437885952 1073741824      99% ${*: -1}"
EOF
chmod +x "$d/df"
out=$(run_engine "$d" --steps=system)
check         "low disk space on / is reported"    "@@DISK@@|warn|/|"    "$out"
check         "low disk space on /var is reported" "@@DISK@@|warn|/var|" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: the cache clean reports the disk it reclaimed (@@FREED@@)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *clean*)           exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
# Model the package cache shrinking across the clean: the first du (before)
# reports 2 GiB, the second (after) 1 GiB, so the engine sees an exactly-1-GiB
# delta (numfmt --to=iec rounds, so round values keep the assertion stable).
# du is invoked via `sudo du`, and setup_common's sudo mock execs its args, so
# this mock du (first in PATH) answers both measurements from a call counter.
export MOCK_DUCOUNT="$d/ducount"; rm -f "$MOCK_DUCOUNT"
cat > "$d/du" <<'EOF'
#!/usr/bin/env bash
n=$(cat "$MOCK_DUCOUNT" 2>/dev/null || echo 0)
echo $((n + 1)) > "$MOCK_DUCOUNT"
[[ "$n" -eq 0 ]] && printf '%s\t/var/cache/zypp\n' 2147483648 \
                 || printf '%s\t/var/cache/zypp\n' 1073741824
EOF
chmod +x "$d/zypper" "$d/du"
out=$(run_engine "$d" --steps=cache)
check         "cache emits the FREED marker"      "@@FREED@@|cache|"     "$out"
check         "FREED reports the reclaimed size"  "@@FREED@@|cache|1.0G" "$out"
check         "cache prints a plain reclaimed line" "Reclaimed 1.0G"     "$out"
unset MOCK_DUCOUNT
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a real run holds a shutdown inhibitor; a --check does not (ONEUP-0086)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *clean*)           exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
# Records how it was invoked, then runs the command — so the engine proceeds exactly
# as it would under the real tool and we can read back the lock it asked for.
cat > "$d/systemd-inhibit" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "$d/inhibit.args"
while [[ "\$1" == --* ]]; do shift; done
exec "\$@"
EOF
chmod +x "$d/zypper" "$d/systemd-inhibit"
out=$(ONEUP_INHIBITED="" run_engine "$d" --steps=cache)
args=$(cat "$d/inhibit.args" 2>/dev/null)
check "the run is wrapped in an inhibitor"      "--mode=block"           "$args"
check "it blocks shutdown and sleep, not idle"  "--what=shutdown:sleep"  "$args"
check "the prompt names OneUp so the user knows what to override" "--who=OneUp" "$args"
check "the run itself still completes normally" "@@STEP_END@@|cache|ok"  "$out"
# A read-only check installs nothing, so blocking the user's shutdown for it would be
# rude and pointless.
rm -f "$d/inhibit.args"
out=$(ONEUP_INHIBITED="" run_engine "$d" --check)
check "and the --check itself ran to its end" "@@DONE@@|ok" "$out"
check_absent "a --check takes no shutdown lock" "--mode=block" "$(cat "$d/inhibit.args" 2>/dev/null)"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a broken or absent systemd-inhibit degrades to no lock, never a failed run"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *clean*)           exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
# systemd-inhibit exits WITHOUT running its command when it cannot take the lock (no
# logind, a container, a locked-down session). If the engine trusted it, a missing
# convenience would become a failed update — so the probe must catch this.
cat > "$d/systemd-inhibit" <<'EOF'
#!/usr/bin/env bash
echo "Failed to inhibit: Connection refused" >&2
exit 1
EOF
chmod +x "$d/zypper" "$d/systemd-inhibit"
out=$(ONEUP_INHIBITED="" run_engine "$d" --steps=cache)
check "the update still runs when the lock can't be taken" "@@STEP_END@@|cache|ok" "$out"
check "and the run still reports a clean finish"           "@@DONE@@|ok"           "$out"
rm -rf "$d"

# ONEUP-0395: blocking sleep is a separate permission from blocking shutdown. The probe
# used to ask for shutdown alone, so where only that was allowed it passed, the real call
# refused and ran nothing, and the update never ran at all.
echo "TEST: an inhibitor that may block shutdown but not sleep still leaves a run"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
cat > "$d/systemd-inhibit" <<'EOF'
#!/usr/bin/env bash
for a in "$@"; do
    [[ "$a" == --what=*sleep* ]] && { echo "Failed to inhibit: Access denied" >&2; exit 1; }
done
while [[ "$1" == --* ]]; do shift; done
exec "$@"
EOF
chmod +x "$d/zypper" "$d/systemd-inhibit"
out=$(ONEUP_INHIBITED="" run_engine "$d" --steps=cache)
check "the update runs without the lock it may not take" "@@STEP_END@@|cache|ok" "$out"
check "and reports a clean finish"                       "@@DONE@@|ok"           "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: an already-empty cache reclaims nothing and emits no FREED marker"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *clean*)           exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
# du reports the same size before and after, so the engine must stay silent
# rather than claim a misleading "Reclaimed 0B".
cat > "$d/du" <<'EOF'
#!/usr/bin/env bash
printf '%s\t/var/cache/zypp\n' 104857600
EOF
chmod +x "$d/zypper" "$d/du"
out=$(run_engine "$d" --steps=cache)
check        "cache step still succeeds"          "@@STEP_END@@|cache|ok" "$out"
check_absent "no FREED marker when nothing freed" "@@FREED@@"             "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a refresh failure but a successful dup is success, not a failed step"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 1 ;;                                    # repo refresh FAILS
  *dup*|*update*)    echo "3 packages to upgrade."; exit 0 ;;      # but the upgrade SUCCEEDS
  *needs-rebooting*) exit 0 ;;
  *ps\ -sss*|*"ps -sss"*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "dup success recorded ok despite refresh fail" "@@STEP_END@@|system|ok" "$out"
check_absent "not recorded as a failed step"                "@@STEP_END@@|system|fail" "$out"
check        "real change detected (installed, sys_changed)" "@@INSTALLED@@|3|yes" "$out"
check        "stale-metadata note surfaced as a hint"        "@@HINT@@|refresh-failed-cached" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# zypper names new packages "N new" after an upgrade count, and "N new packages to
# install" when nothing is upgraded (both in /usr/bin/zypper's strings). A parse for
# "N to install" matched neither, so a run that added 4 kernel packages to 122
# upgrades reported 122 (run 2026-10-16_082648, ONEUP-0288).
echo "TEST: the system count includes the new packages zypper installs"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *dup*|*update*)
    echo "Received 2 new package signing keys from repository \"x\":"
    echo "The following 4 NEW packages are going to be installed:"
    echo "  kernel-default-6.1 kernel-devel-6.1 kernel-macros-6.1 kernel-source-6.1"
    echo "122 packages to upgrade, 4 new."
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "upgrades plus new packages are counted"   "@@STEP_END@@|system|ok|installed|126" "$out"
check        "the summary carries the same count"       "@@INSTALLED@@|126|yes" "$out"
rm -rf "$d"

d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *dup*|*update*) echo "3 new packages to install."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "only-new packages are counted"            "@@INSTALLED@@|3|yes" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# zypper exits 103 when it has updated itself and must run again to install the rest
# (zypper(8) EXIT CODES). Reading that as the end of the update left the rest of it
# uninstalled (ONEUP-0234): the transaction runs once more and the second run decides.
echo "TEST: zypper's exit 103 (it updated itself) runs the update once more"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *--download-only*) exit 0 ;;
  # Neither is the transaction, and the update pattern below would match list-updates too.
  *--dry-run*|*list-updates*) exit 0 ;;
  *dup*|*update*)
    echo run >> "$d/commits"
    if [[ \$(wc -l < "$d/commits") -eq 1 ]]; then echo "1 package to upgrade."; exit 103; fi
    echo "4 packages to upgrade."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check_eq "the transaction ran a second time after 103" "2" "$(wc -l < "$d/commits")"
check    "and the step ends ok"                       "@@STEP_END@@|system|ok" "$out"
rm -rf "$d"

# ONEUP-0400: after an exit 103 the commit runs again and appends to the same log. When
# zypper's own update was all there was, the rerun prints "Nothing to do.", and a step
# that had installed packages ended "already up to date" with nothing changed.
echo "TEST: a rerun after exit 103 that prints 'Nothing to do.' does not erase the first run's installs"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *--download-only*) exit 0 ;;
  *--dry-run*|*list-updates*) exit 0 ;;
  *dup*|*update*)
    echo run >> "$d/commits"
    if [[ \$(wc -l < "$d/commits") -eq 1 ]]; then
      echo "2 packages to upgrade."
      echo "(1/2) Installing: zypper-1.14.99-1.1.x86_64 [...done]"
      echo "(2/2) Installing: libzypp-17.38.1-1.1.x86_64 [...done]"
      exit 103
    fi
    echo "Nothing to do."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check_absent "the step is not 'already up to date'" "@@STEP_END@@|system|ok|up-to-date" "$out"
check        "it counts what the first run installed" "@@STEP_END@@|system|ok|installed|2" "$out"
rm -rf "$d"

# ONEUP-0446: each run after a 103 prints its own plan, and the count took only the last.
# The shape is a real log (Leap 16.0 container, `zypper patch`, 2026-11-30): the download
# pass prints the update stack's plan and exits 103 too, the commit installs those 3 and
# exits 103, and the rerun installs the other 5. 8 were updated, not 5.
echo "TEST: the updated count after exit 103 adds the run before the rerun to the rerun"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *--dry-run*|*list-updates*) exit 0 ;;
  *--download-only*) echo "3 packages to upgrade."; exit 103 ;;
  *dup*|*update*)
    echo run >> "$d/commits"
    if [[ \$(wc -l < "$d/commits") -eq 1 ]]; then echo "3 packages to upgrade."; exit 103; fi
    echo "5 packages to upgrade."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check "both runs' packages are counted" "@@STEP_END@@|system|ok|installed|8" "$out"
rm -rf "$d"

# ONEUP-0479: 107 = ZYPPER_EXIT_INF_RPM_SCRIPT_FAILED, "installation basically succeeded"
# (zypper(8)). Read as a failure, it called a landed update part-installed, skipped the
# later steps and withheld the reboot advice for a new kernel.
echo "TEST: a failing package script (zypper's exit 107) is an installed update, and says so"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *--download-only*|*--dry-run*|*list-updates*) exit 0 ;;
  *needs-rebooting*) exit 102 ;;
  *dup*|*update*)
    echo "1 package to upgrade."
    echo "(1/1) Installing: kernel-default-6.9.1-1.1.x86_64 [...done]"
    echo "warning: %post(kernel-default-6.9.1-1.1.x86_64) scriptlet failed, exit status 1"
    exit 107 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system,cache)
check "exit 107: the step reports the install"      "@@STEP_END@@|system|ok|installed|1" "$out"
check "exit 107: the new kernel's reboot is advised" "@@REBOOT@@|yes|kernel-new" "$out"
check "exit 107: the later steps still run"         "@@STEP_END@@|cache|ok" "$out"
check "exit 107: the user is told a script failed"  "@@HINT@@|package-script-failed" "$out"
rm -rf "$d"

# ONEUP-0485: the rerun's own 103 says packages still wait, so it is not a finished update.
echo "TEST: a second exit 103, from the rerun, is not a finished update"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *--download-only*|*--dry-run*|*list-updates*) exit 0 ;;
  *dup*|*update*)
    echo run >> "$d/commits"
    echo "1 package to upgrade."
    echo "(1/1) Installing: zypper-1.14.99-1.1.x86_64 [...done]"; exit 103 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check_eq "a repeat 103: the transaction ran twice, never a third time" "2" "$(wc -l < "$d/commits")"
check    "a repeat 103: the step fails"                    "@@STEP_END@@|system|fail" "$out"
check    "a repeat 103: the user is told to run it again"  "@@HINT@@|system-incomplete" "$out"
rm -rf "$d"

# ONEUP-0482: real zypper answers a stop with 105; a wrapper that had to report the signal
# itself gives 143, with no stop.request behind it. Nothing was installed either way.
echo "TEST: a download that ends with exit 143 ends the run as stopped, never as ok"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *--download-only*) exit 143 ;;
  *--dry-run*|*list-updates*) exit 0 ;;
  *dup*|*update*) touch "$d/COMMIT-RAN"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "exit 143: the run reports stopped"   "@@DONE@@|stopped" "$out"
check_absent "exit 143: no clean finish claimed"   "@@DONE@@|ok" "$out"
out=$(run_engine "$d" --steps=system,cache)
check        "exit 143: the two-step run stops too" "@@DONE@@|stopped" "$out"    # ONEUP-0623
check_absent "exit 143: no later step starts"      "@@STEP_BEGIN@@|cache" "$out"
check_eq     "exit 143: nothing was installed"     "no" "$([[ -e "$d/COMMIT-RAN" ]] && echo yes || echo no)"
rm -rf "$d"

# The three auto-skip scenarios below share this mock. Until a source is switched off, a
# download prints $2 and fails; after, it prints $3 and exits $4, and the commit prints $5
# and exits $6. "refresh chrome" always fails, and so does "refresh edge" when $7 is set,
# where switching edge off fails too.
mk_autoskip_zypper() {  # dir, first-download, later-download, its rc, commit, its rc, edge-fails
    write_logging_zypper "$1" <<EOF
case "\$*" in
  *"lr -u"*) printf '# | Alias | Name | Enabled | GPG | Refresh | URI\n1 | oss | O | Yes | Yes | Yes | http://o/\n2 | chrome | C | Yes | Yes | Yes | http://c/\n3 | edge | E | Yes | Yes | Yes | http://e/\n'; exit 0 ;;
  *"modifyrepo --disable edge"*) exit 1 ;;
  *"refresh chrome"*) echo "Valid metadata not found for repository 'chrome'"; exit 1 ;;
  *"refresh edge"*) [[ -n "$7" ]] && { echo "Valid metadata not found"; exit 1; }; exit 0 ;;
  *refresh*|*modifyrepo*|*--dry-run*|*list-updates*) exit 0 ;;
  *--download-only*)
    grep -q "modifyrepo --disable chrome" "$1/zypper.log" || { printf '%b\n' "$2"; exit 1; }
    printf '%b\n' "$3"; exit $4 ;;
  *dup*|*update*) printf '%b\n' "$5"; exit $6 ;;
  *) exit 0 ;;
esac
EOF
}

# ONEUP-0480: the flag a failed CDN retry sets outlived the auto-skip retry, whose download
# worked, so a part-installed system was told "nothing was installed".
echo "TEST: a commit that fails after the auto-skip retry never says nothing was installed"
d=$(mktemp -d); setup_common "$d"; setup_cached_sudo "$d"
mk_autoskip_zypper "$d" "Preloading: demo-1.0.x86_64.rpm [Curl error]" \
    "Preloading: demo-1.0.x86_64.rpm [done]" 0 \
    "(1/2) Installing: demo-1.0-1.1.x86_64 [...done]\nCurl error" 8 ""
out=$(run_engine "$d" --steps=system --auto-skip-repos)
check        "auto-skip then a failed commit: part-updated is said" "@@HINT@@|system-incomplete" "$out"
check_absent "auto-skip then a failed commit: not a failed download" "@@HINT@@|download-failed" "$out"
rm -rf "$d"

# ONEUP-0480: the retry truncates the log that showed the first attempt's downloads, so the
# cache step wiped packages the next run needs.
echo "TEST: packages the first attempt downloaded are kept when the auto-skip retry fails"
d=$(mktemp -d); setup_common "$d"; setup_cached_sudo "$d"
mk_autoskip_zypper "$d" "Preloading: demo-1.0.x86_64.rpm [done]\nValid metadata not found" \
    "Problem: 1: nothing provides libfoo" 4 "" 0 ""
out=$(run_engine "$d" --steps=system,cache --auto-skip-repos)
check        "the cache step keeps the downloads" "@@STEP_END@@|cache|skip" "$out"
check_absent "the cache is not cleaned"           " clean" "$(cat "$d/zypper.log")"
rm -rf "$d"

# ONEUP-0485: one source that will not switch off makes the retry fail as the first did.
echo "TEST: auto-skip does not retry when a failing source would not switch off"
d=$(mktemp -d); setup_common "$d"; setup_cached_sudo "$d"
mk_autoskip_zypper "$d" "Valid metadata not found" "Nothing to do." 0 "Nothing to do." 0 yes
out=$(run_engine "$d" --steps=system --auto-skip-repos)
check    "a part-failed skip: the step fails" "@@STEP_END@@|system|fail" "$out"
check    "a part-failed skip: the user is told which source" "@@HINT@@|repo-skip-failed|edge" "$out"
check_eq "a part-failed skip: the download is not run again" "1" "$(grep -c -- --download-only "$d/zypper.log")"
check    "a part-failed skip: the source that did switch off comes back" \
    "modifyrepo --enable chrome" "$(cat "$d/zypper.log")"
rm -rf "$d"

# ONEUP-0485: the clean-up's exit status was thrown away. It fails no step: the apps are updated.
echo "TEST: a failed clean-up of unused Flatpak runtimes is said, and fails nothing"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
[[ "$1 $2" == "uninstall --system" ]] && exit 1
exit 0
EOF
out=$(run_engine "$d" --steps=flatpak)
check "a failed clean-up: the step is still ok" "@@STEP_END@@|flatpak|ok" "$out"
check "a failed clean-up: the user is told"     "@@HINT@@|flatpak-cleanup-failed" "$out"
rm -rf "$d"

# ONEUP-0485: a malformed budget raised at import, which ended every engine mode.
echo "TEST: a malformed time budget in the environment falls back to its default"
d=$(mktemp -d); setup_common "$d"
out=$(ONEUP_FLATPAK_TIMEOUT=soon ONEUP_SIZE_LOOKUP_TIMEOUT=soon run_engine "$d" --steps=flatpak)
check "the engine still runs its step" "@@STEP_END@@|flatpak|ok" "$out"
rm -rf "$d"

# ONEUP-0486: Flatpak prints "685,2 MB" under a comma locale (measured, 1.18.6), which the
# size pattern does not read. The mock does the same, so the query must pin the locale.
echo "TEST: Flatpak sizes are read whatever the user's locale"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  "remotes --user"*) printf 'flathub\t\n' ;;
  "remote-ls"*) if [[ "$LC_ALL" == C* ]]; then n=1.5; else n=1,5; fi
                printf 'org.example.App\t2.0\t%s MB\n' "$n" ;;
esac
exit 0
EOF
out=$(LC_ALL=de_DE.UTF-8 run_engine "$d" --check --steps=flatpak)
check "a comma locale still gives the app its size" \
    "@@CHECK_ITEM@@|flatpak|org.example.App||2.0|1500000|flathub" "$out"
rm -rf "$d"

echo "TEST: odd bytes in a .repo file, and a paused-sources write that fails (ONEUP-0486)"
d=$(mktemp -d); mkdir "$d/repos.d"
printf '[sup]\nenabled=\xc2\xb2\nbaseurl=http://x/\n' > "$d/repos.d/sup.repo"
printf '[vt]\nname=a\vbaseurl=http://download.opensuse.org/x/\n' > "$d/repos.d/vt.repo"
odd=$(PYTHONPATH="$REPO_ROOT" ONEUP_REPOS_DIR="$d/repos.d" ONEUP_RUN_STATE="$d/run.state" \
      ONEUP_PAUSED_FILE="$d/state/paused-sources" python3 - 2>&1 <<'EOF'
import os
from oneup.engine import repos
try:
    print("off:", repos.repo_switched_off("sup"))
except ValueError as exc:
    print("off: raised", exc)
# make_cdn_reposd splits on "\n" alone, so it would rewrite nothing here.
print("redirectable:", repos.redirectable())
def full(*_args):
    raise OSError(28, "No space left on device")
os.replace = full
repos._record_paused(["packman"])
print("left behind:", os.listdir(repos.PAUSED_FILE.parent))
EOF
)
check "enabled=² reads as switched off, not a crash"       "off: True" "$odd"
check "a baseurl inside another line is not redirectable" "redirectable: False" "$odd"
check "a failed write leaves no temporary file"           "left behind: []" "$odd"
rm -rf "$d"

echo "TEST: kernel/core change (needs-rebooting=102) DOES advise a reboot"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "The following 5 packages are going to be upgraded:"; echo "5 packages to upgrade."; exit 0 ;;
  *needs-rebooting*) exit 102 ;;           # reboot required
  *ps*)              exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check "reboot advised on kernel change" "@@REBOOT@@|yes" "$out"
# Honesty guard (ONEUP-0019): with no kernel/driver name in the transaction log,
# the reason must fall back to the standalone code and NOT invent a kernel.
check        "unnamed reboot is the standalone reason" "@@REBOOT@@|yes|core-packages-updated" "$out"
check_absent "no false kernel naming without evidence" "kernel-new" "$out"
rm -rf "$d"

echo "TEST: a run that installed nothing still advises a pending reboot, for its true reason (ONEUP-0425)"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\n[[ "$*" == *needs-rebooting* ]] && exit 102\nexit 0\n' > "$d/zypper"
chmod +x "$d/zypper"
# A run that installed nothing can still meet a reboot an earlier update
# left pending. The advice stands; the reason must not claim this run updated packages.
out=$(run_engine "$d" --steps=cache)
check        "a pending reboot is still advised on a run that installed nothing" \
             "@@REBOOT@@|yes" "$out"
check_absent "...without claiming core packages were updated" "core-packages-updated" "$out"
# The Bash fallback makes the same distinction, in its English reason (ONEUP-0429).
rm -f "$d/run.log"      # the Python run's log is in the harvest; the Bash one must not be
out=$(run_bash_engine "$d" --steps=cache)
check        "Bash: a pending reboot is still advised on a run that installed nothing" \
             "@@REBOOT@@|yes" "$out"
check_absent "Bash: ...without claiming core packages were updated" \
             "core system packages were updated" "$out"
check        "Bash: the summary says an earlier update needs it" \
             "A REBOOT is recommended — an earlier update still needs it." "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: reboot advice NAMES the kernel and graphics driver that triggered it (ONEUP-0019)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)
    # The reason reads the install lines, as a real transaction prints them (ONEUP-0422).
    cat <<'LOG'
The following 3 packages are going to be upgraded:
  kernel-default nvidia-video-G06 glibc
3 packages to upgrade.
(1/3) Installing: kernel-default-6.9.1-1.1.x86_64 [...done]
(2/3) Installing: nvidia-video-G06-550.1-1.1.x86_64 [...done]
(3/3) Installing: glibc-2.40-1.1.x86_64 [...done]
LOG
    exit 0 ;;
  *needs-rebooting*) exit 102 ;;           # reboot required
  *ps*)              exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check "reboot still advised when named"      "@@REBOOT@@|yes"                       "$out"
check "reboot reason is the component codes" "@@REBOOT@@|yes|kernel-new graphics-driver-nvidia" "$out"
check "terminal summary keeps the English"   "a new kernel and your NVIDIA graphics driver were installed" "$out"
check_codes "INV-1 REBOOT components are members" REBOOT   "$out"
check_codes "INV-1 STEP_END carries a code"        STEP_END "$out"
rm -rf "$d"

# ONEUP-0422: the reason searched the whole log, so the plan's list of what is REMOVED
# named a kernel, and `\bkernel-default\b` matched kernel-default-devel.
echo "TEST: a removed old kernel, or new kernel headers, is not 'a new kernel' (ONEUP-0422)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)
    cat <<'LOG'
The following package is going to be REMOVED:
  kernel-default-6.8.0-1.1
The following package is going to be upgraded:
  kernel-default-devel
1 package to upgrade, 1 to remove.
(1/2) Removing: kernel-default-6.8.0-1.1.x86_64 [...done]
(2/2) Installing: kernel-default-devel-6.9.1-1.1.noarch [...done]
LOG
    exit 0 ;;
  *needs-rebooting*) exit 102 ;;
  *ps*)              exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "a reboot is still advised"             "@@REBOOT@@|yes" "$out"
check_absent "the reason does not name a new kernel" "kernel-new" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a FAILED system step does not claim changes / reboot, and gives a hint"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "Download (curl) error 6 - could not resolve host download.opensuse.org"; exit 1 ;;
  *needs-rebooting*) exit 0 ;;
  *ps*)              exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "system step marked fail"      "@@STEP_END@@|system|fail" "$out"
check        "network hint emitted"         "@@HINT@@|network-failed" "$out"
check_codes  "INV-1 HINT carries a code"    HINT "$out"
check        "no reboot after failure"      "@@REBOOT@@|no"  "$out"
check_absent "no reboot=yes after failure"  "@@REBOOT@@|yes" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a solver failure (\"Problem: ... cannot be provided\") gets the conflict hint (ONEUP-0227)"
# The wording is a real run's (2026-09-22): a third-party ROCm package the distribution
# no longer satisfies. The classifier matched only conflict|nothing provides|not
# installable, so the step failed with no hint at all.
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)
    echo "2 Problems:"
    echo "Problem: 1: the installed libhipfft0-6.4.2-4.6.x86_64 requires 'libamdhip64.so.6()(64bit)', but this requirement cannot be provided"
    echo "- the installed rocm-hip-6.4.2-4.6.x86_64 does not belong to a distupgrade repository and must be replaced"
    exit 4 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check "system step marked fail"   "@@STEP_END@@|system|fail" "$out"
check "the conflict hint is given" "@@HINT@@|package-conflict" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a commit that fails after rpm changed packages stops the run and says so (ONEUP-0330/0331/0332)"
# A real run's shape (2026-10-23): rpm installed 318 packages, then failed on one
# with an SELinux label error and zypper aborted. The run went on to Flatpak and would
# have removed leftover packages from a half-updated system; the hint blamed a package
# conflict because every commit prints "Checking for file conflicts".
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)        exit 0 ;;
  *download-only*)  echo "Preloading: alpha-2.0-1.1.x86_64.rpm [done]"; exit 0 ;;
  *dup*|*update*)
    echo "Checking for file conflicts: [....................done]"
    echo "(1/3) Installing: alpha-2.0-1.1.x86_64 [...done]"
    echo "(2/3) Installing: systemd-experimental-261.4-1.1.x86_64 [.."
    echo "error: unpacking of archive failed on file /usr/lib/systemd/systemd-report: cpio: (error 0x2)"
    echo "error: systemd-experimental-261.4-1.1.x86_64: install failed"
    echo "error]"
    echo "Installation of systemd-experimental-261.4-1.1.x86_64 failed:"
    echo "Error: Subprocess failed. Error: RPM failed: Command exited with status 1."
    echo "Abort, retry, ignore? [a/r/i] (a): a"
    echo "Installation has been aborted as directed."
    exit 8 ;;
  # zypper would advise a reboot and name a service; neither may be passed on
  # (docs/standards/testing.md §5 item 2).
  *needs-rebooting*) exit 102 ;;
  *ps\ -sss*|*"ps -sss"*) printf 'sshd\n'; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
# A file, since a captured call's output never reaches ours (ONEUP-0623).
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
echo "$*" >> "${0%/*}/flatpak-ran"
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --steps=system,flatpak,orphans,cache)
check        "system step marked fail"                 "@@STEP_END@@|system|fail" "$out"
check_absent "part-way, no generic system hint (ONEUP-0338)" "@@HINT@@|system-failed" "$out"
check        "the part-updated hint is given"          "@@HINT@@|system-incomplete" "$out"
check_absent "an rpm failure is not a package conflict" "@@HINT@@|package-conflict" "$out"
check_absent "no step runs after it (flatpak)"         "@@STEP_BEGIN@@|flatpak" "$out"
check_absent "no step runs after it (orphans)"         "@@STEP_BEGIN@@|orphans" "$out"
check_absent "no step runs after it (cache)"           "@@STEP_BEGIN@@|cache" "$out"
check_eq     "flatpak was never called"                "" "$(cat "$d/flatpak-ran" 2>/dev/null)"
check        "no reboot, whatever needs-rebooting says" "@@REBOOT@@|no" "$out"
check_absent "no service restart is offered"           "@@SERVICES@@" "$out"
check        "the run ends in errors"                  "@@DONE@@|errors" "$out"
check        "the terminal summary says so"            "only partly updated" "$out"
check_codes  "INV-1 HINT carries a code"               HINT "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a commit that fails before rpm changed anything gets the install hint, and the run goes on (ONEUP-0332)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)        exit 0 ;;
  *download-only*)  echo "Preloading: alpha-2.0-1.1.x86_64.rpm [done]"; exit 0 ;;
  *dup*|*update*)
    echo "Checking for file conflicts: [....................done]"
    echo "(1/1) Installing: alpha-2.0-1.1.x86_64 [.."
    echo "error: alpha-2.0-1.1.x86_64: install failed"
    echo "error]"
    echo "Installation of alpha-2.0-1.1.x86_64 failed:"
    echo "Error: Subprocess failed. Error: RPM failed: Command exited with status 1."
    echo "Installation has been aborted as directed."
    exit 8 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system,flatpak)
check        "system step marked fail"                 "@@STEP_END@@|system|fail" "$out"
check        "the install hint is given"               "@@HINT@@|install-failed" "$out"
check_absent "it is not a package conflict"            "@@HINT@@|package-conflict" "$out"
check_absent "nothing changed, so not part-updated"    "@@HINT@@|system-incomplete" "$out"
check        "the next step still runs"                "@@STEP_BEGIN@@|flatpak" "$out"
rm -rf "$d"

# ONEUP-0422: the failure patterns searched the whole log, and the plan and the progress
# lines name packages. `Timeout` matched python3-async_timeout, so this install failure
# was told to check its internet connection; `Curl` matched libcurl4 beside it.
echo "TEST: a package name never decides which failure hint is given (ONEUP-0422)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)        exit 0 ;;
  *download-only*)
    echo "The following 2 packages are going to be upgraded:"
    echo "  libcurl4 python3-async_timeout"
    echo "Retrieving: libcurl4-8.23.0-3.1.x86_64 (Main Repository (OSS)) (1/2), 586.6 KiB"
    echo "Retrieving: python3-async_timeout-5.0.1-1.1.noarch (Main Repository (OSS)) (2/2), 20.0 KiB"
    exit 0 ;;
  *dup*|*update*)
    echo "Checking for file conflicts: [....................done]"
    echo "(1/2) Installing: python3-async_timeout-5.0.1-1.1.noarch [.."
    echo "error]"
    echo "Installation of python3-async_timeout-5.0.1-1.1.noarch failed:"
    echo "Error: Subprocess failed. Error: RPM failed: Command exited with status 1."
    exit 8 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "the install hint is given"               "@@HINT@@|install-failed" "$out"
check_absent "not the internet-connection hint"        "@@HINT@@|network-failed" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a password box that cannot start says so and gives the terminal command (ONEUP-0337)"
# A real run's aftermath (2026-10-23): rpm stopped half-way through the Qt stack, and
# ksshaskpass then died on "version `Qt_6.11.2_PRIVATE_API' not found" before drawing
# anything. sudo said only that no password was given, so OneUp could not finish.
d=$(mktemp -d); setup_common "$d"
# sudo -A runs the askpass helper and fails the validate when it does.
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
for a in "$@"; do [[ "$a" == "-n" ]] && exit 1; done
for a in "$@"; do
    if [[ "$a" == "-v" ]]; then
        "$SUDO_ASKPASS" "prompt" >/dev/null || { echo "sudo: no password was provided" >&2; exit 1; }
        exit 0
    fi
done
exit 0
EOF
cat > "$d/mock-askpass" <<'EOF'
#!/usr/bin/env bash
echo "mock-askpass: /usr/lib64/libQt6Core.so.6: version \`Qt_6.11.2_PRIVATE_API' not found" >&2
exit 127
EOF
cat > "$d/ldd" <<'EOF'
#!/usr/bin/env bash
echo "	linux-vdso.so.1 (0x00007ffc)"
echo "	$1: /usr/lib64/libQt6Core.so.6: version \`Qt_6.11.2_PRIVATE_API' not found (required by $1)"
exit 1
EOF
chmod +x "$d/sudo" "$d/mock-askpass" "$d/ldd"
out=$(ONEUP_ASKPASS="$d/mock-askpass" run_engine "$d" --steps=system 2>&1)
check        "the box that could not start is named"     "@@HINT@@|askpass-unavailable" "$out"
check        "the terminal says what to type"            "finish the update in a terminal with: sudo zypper" "$out"
check_absent "nothing was updated"                       "@@STEP_END@@|system|ok" "$out"
check_codes  "INV-1 HINT carries a code"                 HINT "$out"
# A cancelled box is not a broken one: ldd finds every library, so no such hint.
cat > "$d/ldd" <<'EOF'
#!/usr/bin/env bash
echo "	linux-vdso.so.1 (0x00007ffc)"
echo "	libQt6Core.so.6 => /usr/lib64/libQt6Core.so.6 (0x00007f00)"
exit 0
EOF
printf '#!/usr/bin/env bash\nexit 1\n' > "$d/mock-askpass"
out=$(ONEUP_ASKPASS="$d/mock-askpass" run_engine "$d" --steps=system 2>&1)
check        "a cancel still says it failed or was cancelled" "Authentication failed or cancelled" "$out"
check_absent "a cancel is not a box that could not start"     "@@HINT@@|askpass-unavailable" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: package-only change offers a SERVICE restart, not a reboot"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "3 packages to upgrade."; exit 0 ;;
  *needs-rebooting*) exit 0 ;;             # no kernel/core change
  *ps\ -sss*|*"ps -sss"*) printf 'sshd\ncups\ndisplay-manager\nuser@1000\ndbus\n'; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
# The mock prints BARE unit names, which is what `zypper ps -sss` really emits — libzypp
# captures the name before ".service". It used to print "foo.service bar.service", a shape
# no real system produces, and that fiction is what hid ONEUP-0110 for months.
check        "services listed for restart" "@@SERVICES@@|sshd cups display-manager user@1000 dbus" "$out"
check        "no reboot for package-only"  "@@REBOOT@@|no" "$out"
# ONEUP-0111: the printed advice splits them. The marker above is deliberately unchanged
# and still carries every name — the split is advice, not a contract change, because
# docs/reference/marker-protocol.md §5.1 freezes the field during 2.0.
check        "safe services offered for restart" \
             "libraries:  sshd cups" "$out"
# The all-critical scenario below asserts this heading is absent, so it must be seen here
# (ONEUP-0623).
check        "the restart heading is printed for a mixed list" "should restart to use the" "$out"
# ONEUP-0115: where the advice is a reboot, the terminal advice RECOMMENDS one in the
# same words the reboot path uses, rather than naming the units under a heading that
# has just said no reboot is needed.
check        "session-critical services are answered with a reboot recommendation" \
             "A REBOOT is recommended" "$out"
check        "the reboot recommendation names the services that earned it" \
             "display-manager user@1000 dbus" "$out"
check_absent "no session-critical service in the restart-now line" \
             "libraries:  sshd cups display-manager" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: an ALL session-critical service list recommends a reboot, and offers no restart"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "3 packages to upgrade."; exit 0 ;;
  *needs-rebooting*) exit 0 ;;             # no kernel/core change
  *ps\ -sss*|*"ps -sss"*) printf 'display-manager\nuser@1000\ndbus\n'; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
# ONEUP-0115: nothing here can be restarted without ending the session, so the advice is
# a reboot and nothing else. Printing a "these services should restart" heading with an
# empty list, or with names the advice has just refused, is the dead end this removes.
check        "all-critical list recommends a reboot" "A REBOOT is recommended" "$out"
check_absent "all-critical list offers no service restart" \
             "should restart to use the" "$out"
check        "the SERVICES marker still carries every name" \
             "@@SERVICES@@|display-manager user@1000 dbus" "$out"
# Invariant 3 (testing.md §5) is about the MARKERS, and it still holds: a package-only
# change emits @@SERVICES@@ and @@REBOOT@@|no. ONEUP-0115 changed the printed advice
# only — `zypper needs-rebooting` did not ask for a reboot and the engine does not say
# it did.
check        "the reboot MARKER is still no" "@@REBOOT@@|no" "$out"
check_absent "no reboot marker was earned"   "@@REBOOT@@|yes" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a failed restart-list check is said in the log, not skipped in silence"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "3 packages to upgrade."; exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  # What a Live ISO without lsof really does (ONEUP-0295): exit 4, the reason on stderr.
  *ps\ -sss*|*"ps -sss"*) printf "Check failed:\nPlease install package 'lsof' first.\n" >&2; exit 4 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
# Read from the run's LOG, not $out: run_engine folds stderr into $out, so zypper's own
# words would pass these checks, and the log is where they never arrived.
log=$(cat "$d/run.log")
check        "a failed restart-list check is said in the log (ONEUP-0295)" \
             "Could not check which services need restarting" "$log"
check        "and the log names lsof, the usual cause" "lsof" "$log"
check_absent "no SERVICES marker from a failed check" "@@SERVICES@@" "$out"
check        "the reboot verdict is unaffected" "@@REBOOT@@|no" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --check reports counts read-only and never installs"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
# The check reads `--xmlout list-updates` and names each repository from `--xmlout repos`.
if [[ "$*" == *list-updates* ]]; then
  cat <<'XML'
<?xml version='1.0'?>
<stream>
<update-status version="0.6">
<update-list>
<update name="a" edition="2" arch="x86_64" kind="package" edition-old="1"><summary/><description/><license/><source url="http://r" alias="r"/></update>
<update name="b" edition="2" arch="x86_64" kind="package" edition-old="1"><summary/><description/><license/><source url="http://r" alias="r"/></update>
</update-list>
</update-status>
</stream>
XML
  exit 0
fi
[[ "$*" == *repos* ]] && { echo '<stream><repo-list><repo alias="r" name="Main | Extra"/></repo-list></stream>'; exit 0; }
# Any dup/update/clean during --check would be a bug: fail loudly, and record it, since the
# engine may keep what a command prints to itself. `list-updates` is answered above.
[[ "$*" == *dup* || "$*" == *update* || "$*" == *clean* ]] && { echo "$*" >> "${0%/*}/mutated"; echo "BUG: mutated in --check" >&2; exit 99; }
exit 0
EOF
chmod +x "$d/zypper"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
# The check enumerates remotes first, then asks each one for its updates.
case "$1" in
  remotes)   [[ "$*" == *--user* ]] && printf 'flathub\t\n'; exit 0 ;;
  remote-ls) [[ "$*" == *--user* ]] && printf 'org.x.App\t1\t12.0\xc2\xa0kB\n'; exit 0 ;;
esac
exit 0
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --check --steps=system,flatpak)
check        "system update count = 2"  "@@CHECK@@|system|2" "$out"
check        "total marker present"     "@@CHECK@@|TOTAL"    "$out"
check_absent "no mutation during check" "BUG: mutated"       "$out"
check_eq     "and no mutating zypper call at all" "" "$(cat "$d/mutated" 2>/dev/null)"
# --check also emits a per-package detail line (name|from|to) for the GUI preview.
check        "system detail item a 1->2" "@@CHECK_ITEM@@|system|a|1|2"       "$out"
check        "system detail item b 1->2" "@@CHECK_ITEM@@|system|b|1|2"       "$out"
check        "flatpak detail item"       "@@CHECK_ITEM@@|flatpak|org.x.App|" "$out"
# ONEUP-0259: the trailing size and source. No --sizes, so no size; a `|` in a
# repository's name must not shift the fields after it (ONEUP-0259 INV-11).
check        "system item carries size and source" "@@CHECK_ITEM@@|system|a|1|2|0|Main / Extra" "$out"
# ONEUP-0465: a Flatpak's size is remote-ls's download-size, Flatpak's upper bound.
check        "flatpak item carries its bound and remote" "@@CHECK_ITEM@@|flatpak|org.x.App||1|12000|flathub" "$out"
rm -rf "$d"

# ONEUP-0429: the Bash fallback joins its fields by hand, so it rewrites a `|` itself.
echo "TEST: a | in a Flatpak version does not shift the Bash fallback's CHECK_ITEM fields"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  remotes)   [[ "$*" == *--user* ]] && printf 'flathub\t\n'; exit 0 ;;
  remote-ls) [[ "$*" == *--user* ]] && echo "org.x.App 1|beta"; exit 0 ;;
esac
exit 0
EOF
chmod +x "$d/zypper" "$d/flatpak"
out=$(run_bash_engine "$d" --check --steps=flatpak)
check_eq "the version's | becomes /" "@@CHECK_ITEM@@|flatpak|org.x.App||1/beta" \
    "$(grep -F '@@CHECK_ITEM@@|flatpak|' <<<"$out")"
rm -rf "$d"

# ---------------------------------------------------------------------------
# A check that cannot READ a repository knows nothing about it — and "I don't
# know" must never be rendered as "you're up to date". zypper exits 106
# (ZYPPER_EXIT_INF_REPO_SKIPPED) and warns on stderr when it sets a repository
# aside; the check used to discard both, so a repo whose metadata was missing
# silently contributed zero updates and the GUI cheerfully said "up to date".
# Measured on the author's box: the cache clean below had wiped every repo's
# metadata, so the next check reported 0 while Discover found 8 (ONEUP-0056).
echo "TEST: --check reports an unreadable repository instead of claiming up to date"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
if [[ "$*" == *list-updates* ]]; then
  echo "Warning: Skipping repository 'packman' because of the above error." >&2
  echo "Some of the repositories have not been refreshed because of an error." >&2
  printf '<?xml version="1.0"?>\n<stream><update-status version="0.6"><update-list>\n</update-list></update-status></stream>\n'
  exit 106                      # ZYPPER_EXIT_INF_REPO_SKIPPED
fi
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --check --steps=system)
check        "system marked not-checkable"   "@@CHECK_UNKNOWN@@|system" "$out"
check        "reason is a code and the name" "@@CHECK_UNKNOWN@@|system|sources-unreadable|packman" "$out"
check        "terminal keeps the English"    "couldn't read these software sources: packman" "$out"
check_codes  "INV-1 CHECK_UNKNOWN carries a code" CHECK_UNKNOWN "$out"
check_absent "no confident zero for system"  "@@CHECK@@|system|0"       "$out"
rm -rf "$d"

# ONEUP-0259 §4.3: in XML mode the warning may come on stdout instead, inside a
# <message> with its quotes escaped. Read from the parsed text, it is still found.
echo "TEST: --check finds a skipped repository named inside an XML message"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
if [[ "$*" == *list-updates* ]]; then
  printf '<?xml version="1.0"?>\n<stream>\n<message type="warning">Skipping repository &apos;packman&apos; because of the above error.</message>\n<update-status version="0.6"><update-list>\n</update-list></update-status></stream>\n'
  exit 106
fi
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --check --steps=system)
check        "the escaped name is read back" "@@CHECK_UNKNOWN@@|system|sources-unreadable|packman" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0259: each package's download size, read from the repository data pkg_raw_tree builds.
echo "TEST: --check --sizes gives each package's size from the cached repository data"
d=$(mktemp -d); setup_common "$d"; pkg_raw_tree "$d"; pkg_zypper_mock "$d"
cat > "$d/zstdcat" <<EOF
#!/usr/bin/env bash
touch "$d/zstdcat-called"
cat "\$2"
EOF
chmod +x "$d/zstdcat"
# INV-1: a check never becomes root, so a sudo call here is a failure.
cat > "$d/sudo" <<EOF
#!/usr/bin/env bash
touch "$d/sudo-called"; exit 1
EOF
chmod +x "$d/sudo"
out=$(run_engine "$d" --check --sizes --steps=system)
check        "INV-2 the named edition's size, not the first entry's" "@@CHECK_ITEM@@|system|vlc|3.0-1.1|3.0-2.1|222|Packman" "$out"
check_absent "INV-2 never the other edition's size"  "|111|" "$out"
check        "a package with no cached size reads 0"  "@@CHECK_ITEM@@|system|nosize||1-1|0|missing" "$out"
check_absent "ONEUP-0259 INV-11 a name that is not a package name is dropped" "@@CHECK_ITEM@@|system|-rf" "$out"
check        "the count still includes every update zypper listed" "@@CHECK@@|system|3" "$out"
check        "the lookup ran under --sizes" "yes" "$([[ -e "$d/zstdcat-called" ]] && echo yes)"
check        "INV-1 the check never called sudo" "no" "$([[ -e "$d/sudo-called" ]] && echo yes || echo no)"
rm -f "$d/zstdcat-called"
out=$(run_engine "$d" --check --steps=system)
check        "INV-5 no --sizes, no lookup" "no" "$([[ -e "$d/zstdcat-called" ]] && echo yes || echo no)"
check        "INV-5 so the size reads 0"   "@@CHECK_ITEM@@|system|vlc|3.0-1.1|3.0-2.1|0|Packman" "$out"
rm -rf "$d"

echo "TEST: a stalled size lookup stops at its budget and leaves nothing running"
d=$(mktemp -d); setup_common "$d"; pkg_raw_tree "$d"; pkg_zypper_mock "$d"
cat > "$d/zstdcat" <<EOF
#!/usr/bin/env bash
echo \$\$ > "$d/zstdcat.pid"
exec sleep 30
EOF
chmod +x "$d/zstdcat"
started=$SECONDS
out=$(ONEUP_SIZE_LOOKUP_TIMEOUT=1 run_engine "$d" --check --sizes --steps=system)
check        "INV-4 the check finishes inside the 30 s stall" "yes" "$( (( SECONDS - started < 25 )) && echo yes)"
check        "INV-4 the count is unchanged"  "@@CHECK@@|system|3" "$out"
check        "INV-4 an unfound size reads 0" "@@CHECK_ITEM@@|system|vlc|3.0-1.1|3.0-2.1|0|Packman" "$out"
check        "INV-4 the stall was reached" "yes" "$([[ -s "$d/zstdcat.pid" ]] && echo yes)"
check        "INV-4 the stalled zstdcat is gone" "gone" \
             "$(kill -0 "$(cat "$d/zstdcat.pid" 2>/dev/null)" 2>/dev/null && echo alive || echo gone)"
rm -rf "$d"

echo "TEST: a run lists its packages, then reports each one's progress"
d=$(mktemp -d); setup_common "$d"; pkg_raw_tree "$d"; pkg_zypper_mock "$d"
cat > "$d/zstdcat" <<'EOF'
#!/usr/bin/env bash
cat "$2"
EOF
chmod +x "$d/zstdcat"
out=$(run_engine "$d" --steps=system)
check        "the run's list carries size, old edition and source" \
             "@@PKG@@|system|queued|vlc|3.0-2.1|222|3.0-1.1|Packman" "$out"
check        "a retrieved package is downloading, with its size" "@@PKG@@|system|downloading|vlc|3.0-2.1|222" "$out"
# ONEUP-0239 INV-21: the first action line ends the fetch, so it leaves "now" first. The
# first "downloaded" below closes the download pass; the second is the install pass's.
check_eq     "a fetched package is downloaded before it installs" \
             "$(printf '@@PKG@@|system|downloaded|vlc|3.0-2.1\n%.0s' 1 2; printf '@@PKG@@|system|installed|vlc|3.0-2.1')" \
             "$(grep -F '@@PKG@@|system|' <<<"$out" | grep -v -e '|queued|' -e '|downloading|')"
check        "an install that completed is installed" "@@PKG@@|system|installed|vlc|3.0-2.1" "$out"
# This mock's dry run prints text, not XML, so the run kept list-updates' rows.
check_absent "a list from list-updates carries no change" "|Packman|upgrade" "$out"
rm -rf "$d"

echo "TEST: a run lists what its own dry run will change, removals and new packages too (ONEUP-0335)"
d=$(mktemp -d); setup_common "$d"; pkg_raw_tree "$d"; pkg_zypper_mock "$d"
cat > "$d/zstdcat" <<'EOF'
#!/usr/bin/env bash
cat "$2"
EOF
chmod +x "$d/zstdcat"
# Before the old mock: the run's dry run, as XML, names three changes list-updates
# does not all list. Its argv is kept, to show it reads no network.
mv "$d/zypper" "$d/zypper.list"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
if [[ "\$*" == *--xmlout*--dry-run* ]]; then
  echo "\$*" > "$d/dry.argv"
  cat <<'XML'
<stream><install-summary packages-to-change="3">
<to-upgrade><solvable type="package" name="vlc" edition="3.0-2.1" arch="x86_64" repository="packman" edition-old="3.0-1.1"/></to-upgrade>
<to-install><solvable type="package" name="newpkg" edition="1-1" arch="x86_64" repository="packman"/></to-install>
<to-remove><solvable type="package" name="oldpkg" edition="2-1" arch="x86_64" repository="@System"/></to-remove>
</install-summary></stream>
XML
  exit 0
fi
exec "$d/zypper.list" "\$@"
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "an upgrade, with its size, source and change" \
             "@@PKG@@|system|queued|vlc|3.0-2.1|222|3.0-1.1|Packman|upgrade" "$out"
check        "a new package, with no old edition" \
             "@@PKG@@|system|queued|newpkg|1-1|0||Packman|new" "$out"
check        "a removal, keyed on the removed edition" \
             "@@PKG@@|system|queued|oldpkg|2-1|0|2-1||remove" "$out"
check_absent "list-updates' rows are not added" "|queued|nosize|" "$out"
check        "the dry run reads no network" "yes" \
             "$([[ "$(cat "$d/dry.argv" 2>/dev/null)" == --xmlout\ --no-refresh\ * ]] && echo yes)"
check        "the run still finishes" "@@DONE@@|ok" "$out"
rm -rf "$d"

# ONEUP-0072 step 5: the reason is a code with one name per field, so two names
# are two fields and a name with a space stays one; with no name, zypper's status.
echo "TEST: --check sends each unreadable source as its own field"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF2'
#!/usr/bin/env bash
if [[ "$*" == *list-updates* ]]; then
  echo "Warning: Skipping repository 'packman' because of the above error." >&2
  echo "Warning: Skipping repository 'My Repo' because of the above error." >&2
  exit 106
fi
exit 0
EOF2
chmod +x "$d/zypper"
out=$(run_engine "$d" --check --steps=system)
check "two names, two fields" "@@CHECK_UNKNOWN@@|system|sources-unreadable|My Repo|packman" "$out"
cat > "$d/zypper" <<'EOF2'
#!/usr/bin/env bash
[[ "$*" == *list-updates* ]] && exit 7
exit 0
EOF2
out=$(run_engine "$d" --check --steps=system)
check "no name: zypper's status" "@@CHECK_UNKNOWN@@|system|sources-unknown-error|7" "$out"
cat > "$d/flatpak" <<'EOF2'
#!/usr/bin/env bash
case "$1" in
  remotes) [[ "$*" == *--user* ]] && printf 'fedora\t\nkde\t\n'; exit 0 ;;
  remote-ls) exit 1 ;;
esac
exit 0
EOF2
chmod +x "$d/flatpak"
out=$(run_engine "$d" --check --steps=flatpak)
check "unreachable remotes, one per field" \
      "@@CHECK_UNKNOWN@@|flatpak|flatpak-remotes-unreachable|fedora|kde" "$out"
rm -rf "$d"

# The same rule for firmware. fwupdmgr(1) exits 0 when it found updates, 2 when
# it ran and found none, and 1 or 3 when it could not answer. Every non-zero was
# read as "up to date", in --check and in the run alike (ONEUP-0166).
echo "TEST: an fwupd that cannot answer is reported as unknown or failed, never up to date"
for rc in 1 3; do
  d=$(mktemp -d); setup_common "$d"
  cat > "$d/fwupdmgr" <<EOF
#!/usr/bin/env bash
case "\$1" in get-updates) exit $rc ;; update) echo "BUG: flashed"; exit 0 ;; *) exit 0 ;; esac
EOF
  chmod +x "$d/fwupdmgr"
  out=$(run_engine "$d" --check --steps=firmware)
  check        "check: fwupd exit $rc is not-checkable"   "@@CHECK_UNKNOWN@@|firmware|fwupd-unreachable" "$out"
  check_absent "check: fwupd exit $rc is no bare zero"    "@@CHECK@@|firmware|0"       "$out"
  out=$(run_engine "$d" --steps=firmware)
  check        "run: fwupd exit $rc fails the step"       "@@STEP_END@@|firmware|fail" "$out"
  check        "run: a failed fwupd query gives a hint (ONEUP-0338)" "@@HINT@@|firmware-check-failed" "$out"
  check_absent "run: fwupd exit $rc flashes nothing"      "BUG: flashed"               "$out"
  rm -rf "$d"
done
# Control: exit 2 really is "nothing to do", and must stay up to date.
d=$(mktemp -d); setup_common "$d"
cat > "$d/fwupdmgr" <<'EOF'
#!/usr/bin/env bash
case "$1" in get-updates) exit 2 ;; *) exit 0 ;; esac
EOF
chmod +x "$d/fwupdmgr"
out=$(run_engine "$d" --check --steps=firmware)
check        "check: fwupd exit 2 is a confident zero"  "@@CHECK@@|firmware|0"       "$out"
check_absent "check: fwupd exit 2 is not unknown"       "@@CHECK_UNKNOWN@@|firmware" "$out"
out=$(run_engine "$d" --steps=firmware)
check        "run: fwupd exit 2 is up to date"          "@@STEP_END@@|firmware|ok|up-to-date" "$out"
rm -rf "$d"

# ONEUP-0222. A refresh that failed (offline, say) leaves get-updates answering
# from the last-downloaded list, so its "nothing to do" is not today's answer.
# The step may still pass, but must say how old its answer is and warn.
echo "TEST: a failed fwupd refresh does not report a plain 'up to date'"
d=$(mktemp -d); setup_common "$d"
cat > "$d/fwupdmgr" <<'EOF'
#!/usr/bin/env bash
case "$1" in refresh) exit 1 ;; get-updates) exit 2 ;; *) exit 0 ;; esac
EOF
chmod +x "$d/fwupdmgr"
out=$(run_engine "$d" --steps=firmware)
# On v2 the markers carry codes (ONEUP-0072): the step keeps its closed-set code, the
# hint code carries the warning, and the English age lands in the terminal summary.
check        "run: stale fwupd list passes"             "@@STEP_END@@|firmware|ok|up-to-date" "$out"
check        "run: stale fwupd list warns"              "@@HINT@@|firmware-list-stale" "$out"
check        "run: stale fwupd list says so"            "up to date as of the last check" "$out"
rm -rf "$d"

# fwupdmgr can stop to ask a question (old metadata, an unreported upload) when it
# has a keyboard, and the run sends its output nowhere — so a terminal run would
# hang on a prompt nobody sees. Every call must get no input at all.
echo "TEST: fwupdmgr is never given the run's input to read a prompt answer from"
d=$(mktemp -d); setup_common "$d"
cat > "$d/fwupdmgr" <<'EOF'
#!/usr/bin/env bash
# Recorded in a file: the engine sends get-updates' output to /dev/null.
if read -r -t 2 _; then echo "BUG: fwupdmgr $1 read input" >> "${0%/*}/stdin-read"; fi
case "$1" in get-updates) exit 2 ;; *) exit 0 ;; esac
EOF
chmod +x "$d/fwupdmgr"
out=$(yes | run_engine "$d" --steps=firmware)
check "the firmware run reached fwupdmgr" "@@STEP_END@@|firmware|ok" "$out"
out=$(yes | run_engine "$d" --check --steps=firmware)
check "and so did the firmware check" "@@CHECK@@|firmware|" "$out"
check_absent "fwupdmgr reads no input, in the run or --check" "BUG: fwupdmgr" "$(cat "$d/stdin-read" 2>/dev/null)"
rm -rf "$d"

# fwupdmgr --assume-yes may answer its own "Restart now?" with yes, which would reboot
# the machine before the later steps and the summary. Unsettled without real firmware,
# so the step opts out of the reboot check outright (ONEUP-0391, the user's ruling of
# 2026-11-11); the summary already advises the restart a flash needs.
echo "TEST: the firmware update never lets fwupdmgr reboot mid-run"
d=$(mktemp -d); setup_common "$d"
cat > "$d/fwupdmgr" <<'EOF'
#!/usr/bin/env bash
[[ $1 == update ]] && echo "$*" >> "${0%/*}/update-args"
case "$1" in get-updates) exit 0 ;; *) exit 0 ;; esac
EOF
chmod +x "$d/fwupdmgr"
out=$(run_engine "$d" --steps=firmware)
check "the firmware step flashed" "@@STEP_END@@|firmware|ok|updated" "$out"
check "fwupdmgr update is told not to reboot" "--no-reboot-check" "$(cat "$d/update-args" 2>/dev/null)"
check "the summary advises the restart instead" "@@REBOOT@@|yes|firmware-updated" "$out"
# The Bash fallback flashes the same way (ONEUP-0429).
: > "$d/update-args"
rm -f "$d/run.log"      # the Python run's log is in the harvest; the Bash one must not be
run_bash_engine "$d" --steps=firmware >/dev/null
check "the Bash fallback's fwupdmgr update is told not to reboot" "--no-reboot-check" \
    "$(cat "$d/update-args" 2>/dev/null)"
rm -rf "$d"

# ---------------------------------------------------------------------------
# One unreadable remote must not hide every other remote's updates. `flatpak
# remote-ls --updates` aborts the WHOLE listing (exit 1, empty stdout) when any
# one remote has no summary file — and a local `--no-enumerate` origin, which is
# what `flatpak install ./foo.flatpak` leaves behind, never has one. Measured:
# six such origins on the author's box hid a real Discord update (ONEUP-0056).
echo "TEST: --check counts Flatpak updates even when one remote is unreadable"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  remotes)
    # name <TAB> options; the broken one is a local no-enumerate origin.
    [[ "$*" == *--user* ]] && printf 'flathub\t\nbroken-origin\tno-enumerate,no-gpg-verify\n'
    exit 0 ;;
  remote-ls)
    if [[ "$*" == *broken-origin* ]]; then
      echo "error: Unable to load summary from remote broken-origin" >&2; exit 1
    fi
    [[ "$*" == *flathub* ]] && printf 'com.discordapp.Discord\t1.0.150\n'
    exit 0 ;;
esac
exit 0
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --check --steps=flatpak)
check        "working remote still counted"  "@@CHECK@@|flatpak|1"                        "$out"
check        "its app is listed"             "@@CHECK_ITEM@@|flatpak|com.discordapp.Discord|" "$out"
# A local origin has no updates to serve BY DESIGN, so it is not a failed check.
check_absent "local origin isn't an unknown" "@@CHECK_UNKNOWN@@|flatpak"                  "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# The cache step's own label promises "the downloaded-package cache" — and the
# rootless --check reads the repository METADATA cache, which it must therefore
# leave alone. `zypper clean --all` cleans both, so the step was blinding the
# next check (93 MB of metadata here, all of it re-downloaded) (ONEUP-0056).
echo "TEST: the cache step clears packages but keeps repository metadata"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
if [[ "$*" == *clean* ]]; then
  echo "$*" >> "${0%/*}/clean-args"
  for a in "$@"; do
    case "$a" in
      --all|-a|--metadata|-m|--raw-metadata|-M)
        echo "BUG: cache step wiped repository metadata" >&2; exit 99 ;;
    esac
  done
  echo "All repositories have been cleaned up."; exit 0
fi
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=cache)
check        "zypper clean ran"      "--non-interactive clean" "$(cat "$d/clean-args" 2>/dev/null)"
check_absent "metadata left intact"  "BUG: cache step wiped" "$out"
check        "cache step still ok"   "@@STEP_END@@|cache|ok" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --size=system reports the solver's download size and never really updates"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
# The dry-run reports a size; a real (non-dry-run) transaction would be a bug.
if [[ "$*" == *dup* && "$*" == *--dry-run* ]]; then
  echo "2 packages to upgrade."
  echo "Overall download size: 1.3 GiB. Already cached: 0 B. After the operation, additional 45.0 MiB will be used."
  exit 0
fi
# A file, since a captured call's output never reaches ours (ONEUP-0623).
[[ "$*" == *dup* || "$*" == *update* ]] && { touch "${0%/*}/REAL-TXN"; exit 99; }
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=system)
check        "size marker carries the figure" "@@SIZE@@|system|1.3 GiB" "$out"
check_eq     "size mode never really updates" "no" "$([[ -e "$d/REAL-TXN" ]] && echo yes || echo no)"
rm -rf "$d"

# ---------------------------------------------------------------------------
# `--size=foo` was always refused, but `--size=` parsed to an empty string, read
# as false at the dispatch's `-n` test and fell through into the full run — the
# one flag whose whole job is a read-only quote, installing packages. Shape is
# not membership: `--size=*` matches the empty value as happily as a step name.
echo "TEST: a bare --size= is refused, not silently promoted to a full upgrade"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *dup* || "$*" == *update* ]] && { echo "BUG: real transaction from --size=" >&2; exit 99; }
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=); rc=$?
check_eq     "empty --size= exits 2"           "2" "$rc"
check        "empty --size= names the option"  "Unknown option: --size=" "$out"
check_absent "empty --size= installs nothing"  "BUG: real transaction" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# Current zypper (1.14.98 / libzypp 17.38) renamed the summary line: it prints
# "Package download size:   371.4 MiB" and dropped "Overall download size:" /
# "Already cached:" entirely (verified absent from /usr/bin/zypper's strings).
# The old wording above is kept for Leap's older zypper, so the parse must accept
# BOTH — this test is what the mock's stale wording hid.
echo "TEST: --size=system parses current zypper's 'Package download size' wording"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
if [[ "$*" == *dup* && "$*" == *--dry-run* ]]; then
  echo "137 packages to upgrade."
  echo ""
  echo "Package download size:   371.4 MiB"
  echo ""
  echo "Package install size change:"
  echo "              |      1.42 GiB  required by packages that will be installed"
  exit 0
fi
[[ "$*" == *dup* || "$*" == *update* ]] && { touch "${0%/*}/REAL-TXN"; exit 99; }
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=system)
check        "size marker carries the new-wording figure" "@@SIZE@@|system|371.4 MiB" "$out"
check_eq     "new wording: no real update" "no" "$([[ -e "$d/REAL-TXN" ]] && echo yes || echo no)"
check_absent "new-wording size is not reported as nothing" "nothing to fetch" "$out"
rm -rf "$d"

# With ANY package already cached, current zypper prints the size as a header with no
# number, then a table whose first column is what is still to fetch (zypper's
# src/Summary.cc; the three strings are in /usr/bin/zypper). A parse for the one-line
# form found nothing there and answered "nothing to fetch" (ONEUP-0223).
echo "TEST: --size reads the cached-split table, and never answers 0 B from it"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
if [[ "$*" == *dup* && "$*" == *--dry-run* ]]; then
  echo "12 packages to upgrade."
  echo ""
  echo "Package download size:"
  echo "                |     105.7 MiB  overall package size"
  echo "      99.2 MiB  |  -    6.4 MiB  already in cache"
  echo ""
  exit 0
fi
[[ "$*" == *dup* || "$*" == *update* ]] && { touch "${0%/*}/REAL-TXN"; exit 99; }
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=system)
check        "size is what is still to fetch"          "@@SIZE@@|system|99.2 MiB" "$out"
check_eq     "cached split: no real update" "no" "$([[ -e "$d/REAL-TXN" ]] && echo yes || echo no)"
check_absent "a cached split is not 'nothing to fetch'" "nothing to fetch"         "$out"
check_absent "a cached split is not a zero"             "@@SIZE@@|system|0 B"      "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# A failed dry run (cancelled password prompt, held package lock) must NOT be
# reported as a confident "0 B to download" — the same never-claim-what-you-
# didn't-earn rule the step tests enforce. It stays silent on SIZE, hints, and
# exits non-zero so the GUI re-arms its "Show download size" link.
echo "TEST: --size never reports 0 B when the dry run itself failed"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
if [[ "$*" == *--dry-run* ]]; then
  echo "sudo: a terminal is required to read the password" >&2
  exit 1
fi
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=system); rc=$?
check_absent "a failed dry run reports no size at all" "@@SIZE@@" "$out"
check        "a failed dry run hints why"              "@@HINT@@|size-failed|1" "$out"
check        "a failed dry run logs what zypper said"  "zypper: sudo: a terminal is required" "$out"
check_eq "a failed dry run exits non-zero" "1" "$rc"
rm -rf "$d"

# ---------------------------------------------------------------------------
# The GUI runs this engine through QProcess, so there is NO terminal. sudo can
# only fall back to the graphical password helper if it finds SUDO_ASKPASS in its
# environment, and a privileged call inside `out=$(sudo …)` cannot always see
# sudo_init's cached credential (a subshell changes the parent pid that sudo keys
# its no-tty credential record on). Without the export such a call dies with
# "a terminal is required to read the password" — the ONEUP-0036 bug. This asserts
# the export reaches the privileged commands themselves, not just the -A calls.
echo "TEST: privileged commands can reach the graphical password helper (no tty)"
d=$(mktemp -d); setup_common "$d"
# This sudo mock records whether SUDO_ASKPASS was exported into its environment, in a
# file: the engine captures or drops a privileged call's stderr (ONEUP-0623).
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
[[ -n "${SUDO_ASKPASS:-}" ]] && seen="ASKPASS-VISIBLE=$SUDO_ASKPASS" || seen=ASKPASS-MISSING
echo "$seen $*" >> "${0%/*}/askpass.log"
for a in "$@"; do [[ "$a" == "-n" ]] && exit 1; done
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
printf '#!/usr/bin/env bash\n[[ "$*" == *--dry-run* ]] && { echo "Package download size:   12.5 MiB"; exit 0; }\nexit 0\n' > "$d/zypper"
chmod +x "$d/sudo" "$d/zypper"
out=$(run_engine "$d" --size=system 2>&1)
seen=$(cat "$d/askpass.log" 2>/dev/null)
check        "the askpass helper is exported to privileged commands" "ASKPASS-VISIBLE=" "$seen"
check_absent "no privileged command runs without an askpass helper"  "ASKPASS-MISSING" "$seen"
check        "the size still parses through the real code path" "@@SIZE@@|system|12.5 MiB" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0038: a whole run must cost exactly ONE password prompt. sudo_init obtains
# the credential once, but with no terminal (the GUI runs us through QProcess) the
# cached record is keyed to the PARENT PROCESS ID — sudoers(5) `timestamp_type`,
# whose `tty` default falls back to the ppid when no terminal is present. Measured
# on bash 5.3: `$(cmd)` keeps our own pid as the parent, but `$(cmd | other)`,
# `$( { …; } )` and `$(a; b)` fork a subshell FIRST, so a sudo inside one is
# authenticated *separately* — an extra password popup, in sudo's own bare
# "password for root" wording. A user reported three in a row.
#
# The mock models that cache faithfully — one timestamp file per parent pid — and
# logs a line whenever a call actually has to authenticate, so this counts real
# password popups rather than sudo invocations.
echo "TEST: a full run asks for the password exactly once (no per-step prompts)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
ts="${ONEUP_TEST_TS:?mock sudo needs ONEUP_TEST_TS}"
for a in "$@"; do [[ "$a" == "-k" ]] && rm -f "$ts/ts.$PPID"; done
for a in "$@"; do [[ "$a" == "-n" ]] && exit 1; done   # no passwordless drop-in
if [[ ! -f "$ts/ts.$PPID" ]]; then
    echo "PROMPT ppid=$PPID cmd=$*" >> "$ts/prompts"
    : > "$ts/ts.$PPID"
fi
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)           exit 0 ;;
  *dup*|*update*)      echo "Nothing to do." ; exit 0 ;;
  *needs-rebooting*)   exit 0 ;;
  *clean*)             exit 0 ;;
  *" lr "*|*" lr -u"*) echo "1 | repo | X | Yes | (r ) | Yes | http://x" ; exit 0 ;;
  *packages*)          exit 0 ;;
  *ps*)                exit 0 ;;
  *) exit 0 ;;
esac
EOF
printf '#!/usr/bin/env bash\necho "1024\t/var/cache/zypp"\n' > "$d/du"
chmod +x "$d/sudo" "$d/zypper" "$d/du"
out=$(ONEUP_TEST_TS="$d" run_engine "$d")
# "One prompt" is just as true of an engine that stopped right after it.
check "the system step ran"  "@@STEP_BEGIN@@|system|" "$out"
check "and the run finished" "@@DONE@@|ok"            "$out"
prompts=$(grep -c . "$d/prompts" 2>/dev/null || echo 0)
if [[ "$prompts" == "1" ]]; then
    echo "  ok   - the whole run asks for the password exactly once"; PASS=$((PASS+1))
else
    echo "  FAIL - the whole run asks for the password exactly once (got $prompts)"; FAIL=$((FAIL+1))
    awk '{print "         " $0}' "$d/prompts" 2>/dev/null
fi
rm -rf "$d"

echo "TEST: a source an interrupted run left off is switched back on by the next run (ONEUP-0411)"
# An engine killed outright never reaches restore_disabled, so on the sudo route the paused
# sources go to a file first. The next run reads it: packman is recorded and still off, so
# it is switched on; oss is recorded but on, so it only leaves the record.
d=$(mktemp -d); setup_common "$d"; setup_cached_sudo "$d"
sed -i 's/^enabled=1/enabled=0/' "$d/repos.d/packman.repo"
printf 'packman\ndownload.opensuse.org-oss\n' > "$d/paused-sources"
write_logging_zypper "$d" <<<'exit 0'
printf '#!/usr/bin/env bash\necho "1024\t/var/cache/zypp"\n' > "$d/du"
chmod +x "$d/du"
run_engine "$d" --steps=cache >/dev/null 2>&1
check "ONEUP-0411 the recorded source still off is switched back on" \
    "modifyrepo --enable packman" "$(cat "$d/zypper.log")"
check_absent "ONEUP-0411 a recorded source already on is not touched" \
    "modifyrepo --enable download.opensuse.org-oss" "$(cat "$d/zypper.log")"
if [[ ! -e "$d/paused-sources" ]]; then
    echo "  ok   - ONEUP-0411 and the record is cleared"; PASS=$((PASS+1))
else
    echo "  FAIL - ONEUP-0411 and the record is cleared ($(tr '\n' ' ' < "$d/paused-sources"))"
    FAIL=$((FAIL+1))
fi
rm -rf "$d"

# ONEUP-0405: with sudo's timeout at 0, a credential is forgotten the moment it is used, so
# every later call has to ask. Measured in a VM (ONEUP-0392): with no -A and no terminal,
# each call died on "a terminal is required" and no box opened. This mock is that sudo:
# without -A there is no way to ask, with it the box asks (and is logged) and the call runs.
echo "TEST: a credential sudo forgets at once is asked for again in the box (ONEUP-0405)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
box=false
for a in "$@"; do
    [[ "$a" == "-n" ]] && { echo "$*" >> "${ONEUP_TEST_TS:?}/refused"; exit 1; }
    [[ "$a" == "-A" ]] && box=true
done
if ! $box; then
    echo "$*" >> "${ONEUP_TEST_TS:?}/refused"
    echo "sudo: a terminal is required to read the password" >&2; exit 1
fi
echo "BOX cmd=$*" >> "${ONEUP_TEST_TS:?}/boxes"
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *dup*|*update*)      echo "Nothing to do." ; exit 0 ;;
  *" lr "*|*" lr -u"*) echo "1 | repo | X | Yes | (r ) | Yes | http://x" ; exit 0 ;;
  *) exit 0 ;;
esac
EOF
printf '#!/usr/bin/env bash\necho "1024\t/var/cache/zypp"\n' > "$d/du"
chmod +x "$d/sudo" "$d/zypper" "$d/du"
rc=0
out=$(ONEUP_TEST_TS="$d" run_engine "$d" --steps=system,cache) || rc=$?
boxes=$(grep -c . "$d/boxes" 2>/dev/null || echo 0)
check_absent "ONEUP-0405 no privileged call dies on 'a terminal is required'" \
    "a terminal is required" "$out"
# A captured call drops the refusal's text, so the mock's own record is asked (ONEUP-0623).
# The two -n calls left out are the engine's probes, which are meant to be refused.
check_eq "ONEUP-0405 no call is refused for want of the box" "" \
    "$(grep -vE '^(-n -v|-k -n .*/zypper --version)$' "$d/refused" 2>/dev/null)"
check_eq "ONEUP-0405 and the run completes" "0" "$rc"
if (( boxes > 1 )); then
    echo "  ok   - ONEUP-0405 the box asked again after the first prompt ($boxes)"; PASS=$((PASS+1))
else
    echo "  FAIL - ONEUP-0405 the box asked again after the first prompt (got $boxes)"; FAIL=$((FAIL+1))
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0044: one engine process spans the preview and the run.
#
# The defect was two engine PROCESSES. The window started the engine a second time for
# the download-size preview — `request_size` in oneup/gui/run.py issued
# `bash <engine> --size=system --log=<path>` on its own `_size_proc`, separate from the
# run's `proc` — and --size dispatches to run_size, which calls sudo_init before its dry
# run. The run called sudo_init again. With no terminal (the GUI runs us through
# QProcess) sudo keys its cached credential to the PARENT process id (sudoers(5)
# `timestamp_type`), and the two engines are different pids, so each one authenticated.
# The reporter saw the dialogs 16 seconds apart.
#
# The scenario below therefore drives ONE engine. An earlier form of this test started
# two by hand and counted prompts across both; it reproduced the defect, which is what it
# was written for, but no engine-side change could ever have satisfied it — nothing in a
# held engine can stop a SEPARATELY LAUNCHED second engine calling sudo_init. The fix
# works by having the window start one process and hold it, so the test drives one
# process too, and the two-engine form is gone rather than kept alongside.
#
# The counting mechanism is ONEUP-0038's mock sudo: one timestamp file per parent pid, a
# line logged only when a call really has to authenticate — a password popup rather than
# a sudo invocation. It cannot pass by accident: a mock that just succeeded would record
# 0, and 0 fails this as loudly as 2 does.
#
# Staged with the hold's own state file and bounded polls, never a sleep
# (docs/standards/testing.md §6; the sleep in the orphaned-dialog scenario is ONEUP-0068
# and is not to be copied). hold.state appears only after the dry run has quoted a size,
# which run_size reaches only AFTER sudo_init — so its existence is proof the preview
# engine authenticated and is still alive at the instant the go-ahead is written.

echo "TEST: a size preview and the run that follows it cost exactly one password prompt"
d=$(mktemp -d); setup_hold_dir "$d" allow
if ! start_held_engine "$d"; then
    hold_unstaged "$d" \
        "the preview engine holds instead of exiting" \
        "one password prompt across the preview and the run" \
        "the go-ahead started the run in the same process"
else
    echo "  ok   - the preview engine holds instead of exiting"; PASS=$((PASS+1))
    # hold.state exists only after @@SIZE@@, and run_size reaches its dry run only after
    # sudo_init — so the engine has provably authenticated already.
    printf 'system,flatpak,firmware,orphans,cache\n' > "$d/go.request"
    reap_held_engine; held_rc=$?
    prompts=$(grep -c . "$d/prompts" 2>/dev/null || echo 0)
    if [[ "$prompts" == "1" ]]; then
        echo "  ok   - one password prompt across the preview and the run"; PASS=$((PASS+1))
    else
        echo "  FAIL - one password prompt across the preview and the run (expected 1, counted $prompts)"; FAIL=$((FAIL+1))
        awk '{print "         " $0}' "$d/prompts" 2>/dev/null
        tail -5 "$d/out" 2>/dev/null | awk '{print "         out: " $0}'
    fi
    # The go-ahead must actually have produced a run, or "one prompt" is trivially true
    # of an engine that did nothing at all — which is how this assertion passes for the
    # wrong reason.
    if grep -q '@@STEP_BEGIN@@|system|' "$d/out" 2>/dev/null; then
        echo "  ok   - the go-ahead started the run in the same process"; PASS=$((PASS+1))
    else
        echo "  FAIL - the go-ahead started the run in the same process (no @@STEP_BEGIN@@, exit $held_rc)"; FAIL=$((FAIL+1))
        tail -5 "$d/out" 2>/dev/null | awk '{print "         " $0}'
    fi
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0044 INV-2 and INV-3. Two properties of the SAME setup — a hold nobody answers —
# so they share one scenario rather than staging the hold twice: nothing installs without
# a go-ahead, and the hold ends by itself.
#
# Expiry is not a failure. Inside the engine hold_for_go_ahead returns non-zero so the
# caller knows not to fall through, but the --size dispatch maps that to exit 0: the job
# the process was started for — quoting the size — succeeded and was already reported. A
# user running `--size --hold` in a terminal must not see a failure for a run they simply
# chose not to start (§4.4).
echo "TEST: a hold nobody answers installs nothing and ends by itself"
d=$(mktemp -d); setup_hold_dir "$d" refuse
if ! start_held_engine "$d" ONEUP_HOLD_SECONDS=3; then
    hold_unstaged "$d" \
        "no transaction runs without a go-ahead (INV-2)" \
        "the hold expires with exit 0, not a failure (INV-3)" \
        "the held stream carries exactly one @@DONE@@, and it is last"
else
    reap_held_engine; held_rc=$?
    if [[ -f "$d/transactions" ]]; then
        echo "  FAIL - a held engine began a transaction with no go-ahead (INV-2)"; FAIL=$((FAIL+1))
        awk '{print "         " $0}' "$d/transactions"
    else
        echo "  ok   - no transaction runs without a go-ahead (INV-2)"; PASS=$((PASS+1))
    fi
    if [[ "$held_rc" == "0" ]]; then
        echo "  ok   - the hold expires with exit 0, not a failure (INV-3)"; PASS=$((PASS+1))
    else
        echo "  FAIL - the hold expires with exit 0, not a failure (INV-3; got $held_rc)"; FAIL=$((FAIL+1))
        tail -5 "$d/out" 2>/dev/null | awk '{print "         " $0}'
    fi
    # §4.2: --hold withholds run_size's own @@DONE@@ so the stream still carries exactly
    # one, at the process's true end. Two — the first saying `ok` before a single step had
    # run — is what breaks a window that FOLLOWED this run through run.state, for which
    # @@DONE@@ is the only verdict there is (marker-protocol.md §4.9).
    dones=$(grep -c '^@@DONE@@|' "$d/out" 2>/dev/null || echo 0)
    if [[ "$dones" == "1" ]] && [[ "$(grep '^@@' "$d/out" | tail -1)" == '@@DONE@@|ok' ]]; then
        echo "  ok   - the held stream carries exactly one @@DONE@@, and it is last"; PASS=$((PASS+1))
    else
        echo "  FAIL - the held stream carries exactly one @@DONE@@, and it is last (counted $dones)"; FAIL=$((FAIL+1))
        grep '^@@' "$d/out" 2>/dev/null | awk '{print "         " $0}' | tail -5
    fi
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0044 INV-4: a go.request older than hold.state is a leftover from an earlier
# session and is ignored. Staleness is decided the way stop_pending decides it, and for
# the same reason — deleting leftovers at startup instead would race a go-ahead pressed
# in that very moment, which is the failure stop_pending's own comment records.
echo "TEST: a go-ahead left over from an earlier session is ignored"
d=$(mktemp -d); setup_hold_dir "$d" refuse
printf 'system\n' > "$d/go.request"    # written BEFORE the engine starts
if ! start_held_engine "$d" ONEUP_HOLD_SECONDS=3; then
    hold_unstaged "$d" \
        "a stale go-ahead is ignored (INV-4)"
else
    reap_held_engine >/dev/null 2>&1
    if [[ -f "$d/transactions" ]]; then
        echo "  FAIL - a stale go-ahead started a run (INV-4)"; FAIL=$((FAIL+1))
        awk '{print "         " $0}' "$d/transactions"
    else
        echo "  ok   - a stale go-ahead is ignored (INV-4)"; PASS=$((PASS+1))
    fi
fi
rm -rf "$d"

# ONEUP-0425: file times tick coarsely, so a go-ahead the window writes the moment
# hold.state appears can carry the SAME mtime. It was not there before the hold, so it is
# no leftover — refusing it ended the hold at its ceiling with DONE|ok and no run.
echo "TEST: a go-ahead stamped in the same clock tick as the hold is adopted"
if ! is_python_engine; then
    echo "  SKIP - the Bash fallback is frozen (CLAUDE.md §4); its hold is window-only"
else
    d=$(mktemp -d); setup_hold_dir "$d" allow
    if ! start_held_engine "$d" ONEUP_HOLD_SECONDS=4; then
        hold_unstaged "$d" \
            "the same-tick go-ahead started the run"
    else
        printf 'system\n' > "$d/go.tmp"
        touch -r "$d/hold.state" "$d/go.tmp"     # the tie, made certain
        mv "$d/go.tmp" "$d/go.request"            # a rename keeps the mtime
        reap_held_engine >/dev/null 2>&1
        if grep -q '@@STEP_BEGIN@@|system|' "$d/out" 2>/dev/null; then
            echo "  ok   - the same-tick go-ahead started the run"; PASS=$((PASS+1))
        else
            echo "  FAIL - the same-tick go-ahead was taken for a leftover"; FAIL=$((FAIL+1))
            tail -3 "$d/out" 2>/dev/null | awk '{print "         " $0}'
        fi
    fi
    rm -rf "$d"
fi

# ---------------------------------------------------------------------------
# ONEUP-0429: a hold ended by a signal must not leave hold.state naming a dead pid, which
# a window would then trust for as long as that pid stayed unused. The Python engine's
# finally removes it; the Bash fallback's cleanup did not.
echo "TEST: a TERM during a hold removes hold.state, in both engines (ONEUP-0429)"
saved_engine_cmd=("${ENGINE_CMD[@]}")
for eng in python bash; do
    d=$(mktemp -d); setup_hold_dir "$d" refuse
    # Both pinned, whatever ONEUP_ENGINE_CMD says: each line names the engine it ran.
    if [[ $eng == bash ]]; then
        ENGINE_CMD=(bash "$BASH_ENGINE")
    else
        use_python_engine
    fi
    if start_held_engine "$d" ONEUP_HOLD_SECONDS=60; then
        kill -TERM "$HELD_PID"
        reap_held_engine; held_rc=$?
        # The hold ceiling expires about when the reap gives up and removes the file too,
        # so the status is what shows the TERM ended it (ONEUP-0623).
        check_eq "$eng: the TERM ends the held engine" "143" "$held_rc"
        if [[ -f "$d/hold.state" ]]; then
            echo "  FAIL - $eng: a TERM during the hold left hold.state behind"; FAIL=$((FAIL+1))
        else
            echo "  ok   - $eng: a TERM during the hold removes hold.state"; PASS=$((PASS+1))
        fi
    else
        echo "  FAIL - $eng: could not stage the hold (the engine never reached it)"; FAIL=$((FAIL+1))
        kill -9 "$HELD_PID" 2>/dev/null
    fi
    ENGINE_CMD=("${saved_engine_cmd[@]}")
    rm -rf "$d"
done
# The same, with the TERM landing as the record appears: the Bash engine's cleanup must know
# of it by then (ONEUP-0619). This mv returns only once the TERM is sent, or after 10 s.
d=$(mktemp -d); setup_hold_dir "$d" refuse
cat > "$d/mv" <<'EOF'
#!/usr/bin/env bash
PATH=/usr/bin:/bin mv "$@" || exit
[[ "${*: -1}" == */hold.state ]] || exit 0
for _ in $(seq 100); do [[ -e "${0%/*}/termed" ]] && break; sleep 0.1; done
EOF
chmod +x "$d/mv"
ENGINE_CMD=(bash "$BASH_ENGINE")
if start_held_engine "$d" ONEUP_HOLD_SECONDS=60; then
    kill -TERM "$HELD_PID"; : > "$d/termed"
    reap_held_engine
    check_eq "bash: a TERM as hold.state appears removes it too" "143 removed" \
        "$? $([[ -e "$d/hold.state" ]] && echo left || echo removed)"
else
    echo "  FAIL - bash: could not stage the hold (the engine never reached it)"; FAIL=$((FAIL+1))
    kill -9 "$HELD_PID" 2>/dev/null
fi
ENGINE_CMD=("${saved_engine_cmd[@]}")
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0238. The real systemd-inhibit FORKS its command and waits for it; it does not
# exec it. So a held engine re-exec'd under it (ONEUP-0086) is a CHILD of the process the
# window started, and two things broke on a real run: hold.state named a pid the window
# never started, so Update never adopted the hold and the user was asked for the password
# again; and the engine's "has my window gone?" check watched systemd-inhibit, which lives
# exactly as long as the engine, so it could never fire. Every other scenario pre-sets
# ONEUP_INHIBITED and so never re-execs, and the ONEUP-0086 mock above execs — either one
# hides this. Here both are lifted: the mock forks like the real tool, and a stand-in
# window is the engine's parent, as QProcess makes the real one.
echo "TEST: a held engine under a forking systemd-inhibit names the process its window started, and notices the window go (ONEUP-0238)"
d=$(mktemp -d); setup_hold_dir "$d" refuse
cat > "$d/systemd-inhibit" <<EOF
#!/usr/bin/env bash
while [[ "\$1" == --* ]]; do shift; done
"\$@" &
echo \$! >> "$d/inhibited.pids"
wait \$!
EOF
# The window: starts the engine, records the pid it started — the one the real window
# compares hold.state's line 1 against — and lives until it is killed.
cat > "$d/window" <<EOF
#!/usr/bin/env bash
"\$@" &
echo \$! > "$d/started.pid"
wait
EOF
chmod +x "$d/systemd-inhibit" "$d/window"
saved_engine_cmd=("${ENGINE_CMD[@]}")
# Pinned to the Python engine, as ONEUP-0054 INV-11's scenario is, whatever ONEUP_ENGINE_CMD says:
# the frozen Bash fallback re-execs the same way and keeps this defect on purpose (the
# window never starts it), so under it this scenario would fail for a known reason.
use_python_engine
ENGINE_CMD=("$d/window" "${ENGINE_CMD[@]}")
# A long ceiling, so an engine that ends its hold within the wait below can only have
# done so because it saw its window go.
staged=0; start_held_engine "$d" ONEUP_INHIBITED= ONEUP_HOLD_SECONDS=60 && staged=1
ENGINE_CMD=("${saved_engine_cmd[@]}")
if [[ "$staged" != 1 ]]; then
    unjudged "the engine never reached the hold" \
        "hold.state's line 1 is the pid the window started" \
        "the hold ends once its window has gone, well before the ceiling" \
        "nothing was installed for a window that went"
    tail -5 "$d/out" 2>/dev/null | awk '{print "         " $0}'
else
    started=$(cat "$d/started.pid" 2>/dev/null)
    line1=$(head -1 "$d/hold.state" 2>/dev/null)
    if [[ -n "$started" && "$line1" == "$started" ]]; then
        echo "  ok   - hold.state's line 1 is the pid the window started"; PASS=$((PASS+1))
    else
        echo "  FAIL - hold.state's line 1 is the pid the window started (window started ${started:-?}, line 1 is ${line1:-empty})"; FAIL=$((FAIL+1))
    fi
    engine=$(tail -1 "$d/inhibited.pids" 2>/dev/null)
    kill -9 "$HELD_PID" 2>/dev/null; wait "$HELD_PID" 2>/dev/null   # the window crashes
    for _i in $(seq 1 100); do kill -0 "$engine" 2>/dev/null || break; sleep 0.1; done
    if [[ -n "$engine" ]] && ! kill -0 "$engine" 2>/dev/null && [[ ! -f "$d/hold.state" ]]; then
        echo "  ok   - the hold ends once its window has gone, well before the ceiling"; PASS=$((PASS+1))
    else
        echo "  FAIL - the hold ends once its window has gone, well before the ceiling (engine ${engine:-?} still holding after 10 s)"; FAIL=$((FAIL+1))
    fi
    if [[ -f "$d/transactions" ]]; then
        echo "  FAIL - an engine whose window went began a transaction"; FAIL=$((FAIL+1))
        awk '{print "         " $0}' "$d/transactions"
    else
        echo "  ok   - nothing was installed for a window that went"; PASS=$((PASS+1))
    fi
fi
# Never leave an engine behind, whatever the verdict: the window, the wrapper and the
# engine are three processes here, not one.
kill -9 "$HELD_PID" 2>/dev/null
while read -r _pid; do kill -9 "$_pid" 2>/dev/null; done \
    < <(cat "$d/started.pid" "$d/inhibited.pids" 2>/dev/null)
wait "$HELD_PID" 2>/dev/null
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0044 INV-6: the run uses the steps the go-ahead carried, not the step the preview
# was started for. This is the one place the fall-through can look right and run the wrong
# thing: the run path never reads STEPS. RUN_KEYS, TOTAL and STEP_INDEX are all derived at
# script top level, far ABOVE the --size dispatch, so a go-ahead that only assigned STEPS
# would run whatever startup derived — and request_size passes no --steps=, so that is the
# default ALL FIVE. The user's "cache" selection would silently become a full system
# upgrade, which is why this asserts what did NOT run as well as what did.
echo "TEST: the run follows the go-ahead's steps, not the preview's"
d=$(mktemp -d); setup_hold_dir "$d" allow
if ! start_held_engine "$d"; then
    hold_unstaged "$d" \
        "only the go-ahead's step ran (INV-6)" \
        "the step total is re-derived with the selection (INV-6)"
else
    printf 'cache\n' > "$d/go.request"
    reap_held_engine >/dev/null 2>&1
    begins=$(grep -oE '^@@STEP_BEGIN@@\|[a-z]+' "$d/out" 2>/dev/null | cut -d'|' -f2 | paste -sd, -)
    check_eq "only the go-ahead's step ran (INV-6)" "cache" "$begins"
    # The step count the window draws its progress bar from is re-derived too. A
    # STEP_BEGIN reading 1/5 for a one-step run is the same defect surviving halfway.
    if grep -q '^@@STEP_BEGIN@@|cache|1|1$' "$d/out" 2>/dev/null; then   # key|index|total (ONEUP-0072)
        echo "  ok   - the step total is re-derived with the selection (INV-6)"; PASS=$((PASS+1))
    else
        echo "  FAIL - the step total is re-derived with the selection (INV-6)"; FAIL=$((FAIL+1))
        grep '^@@STEP_BEGIN@@' "$d/out" 2>/dev/null | awk '{print "         " $0}'
    fi
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0044 INV-8: go.request carries a step list and nothing else, and every key must
# resolve in LABEL before ANY step runs.
#
# Deliberately stricter than --steps=, and reusing that path would be a security defect:
# --steps= iterates the five known keys calling step_selected, so an unknown key is
# silently DROPPED and the only rejection is when EVERY key is unknown. Reusing it would
# mean a go.request reading "cache,../../evil" runs the cache step and reports success —
# a file the window writes being partly ignored rather than refused. --steps= is a flag a
# person types on their own command line; go.request is an authorisation read by a root
# process, and the two do not warrant the same leniency (§4.6).
canary=$(mktemp -d)
# shellcheck disable=SC2016  # the single quotes are the point: $(…) must stay LITERAL,
# because what is under test is that the engine never expands what it reads.
for payload in 'cache,nosuchstep' 'cache,$(touch '"$canary"'/PWNED)' 'cache;touch '"$canary"'/PWNED2'; do
    echo "TEST: a tampered go-ahead is refused whole, not run in part [${payload:0:20}…]"
    d=$(mktemp -d); setup_hold_dir "$d" allow
    # The ceiling is a safety net here, never part of the result: a refused go-ahead ends
    # the hold at once. It must outlast a suite stalled before it writes go.request — at 6
    # a 5.5 s stall let the hold expire first and end `ok`, the shape of a request never
    # seen (ONEUP-0233) — and stay under reap_held_engine's 60 s, so an engine that
    # ignores the go-ahead still ends by itself and fails the checks below.
    if ! HELD_ERR="$d/err" start_held_engine "$d" ONEUP_HOLD_SECONDS=30; then
        hold_unstaged "$d" \
            "the whole go-ahead is refused and no step runs (INV-8)" \
            "a refused go-ahead is reported as an error (ONEUP-0150)" \
            "and never as a clean finish" \
            "the refusal says why on stderr"
    else
        printf '%s\n' "$payload" > "$d/go.request"
        reap_held_engine >/dev/null 2>&1
        if grep -q '^@@STEP_BEGIN@@' "$d/out" 2>/dev/null; then
            echo "  FAIL - a tampered go-ahead ran part of its list (INV-8)"; FAIL=$((FAIL+1))
            grep '^@@STEP_BEGIN@@' "$d/out" | awk '{print "         " $0}'
        elif [[ -e "$canary/PWNED" || -e "$canary/PWNED2" ]]; then
            echo "  FAIL - a tampered go-ahead EXECUTED its payload (INV-8)"; FAIL=$((FAIL+1))
            rm -f "$canary/PWNED" "$canary/PWNED2"
        else
            echo "  ok   - the whole go-ahead is refused and no step runs (INV-8)"; PASS=$((PASS+1))
        fi
        # ONEUP-0150: refused is not cancelled. A refusal reported as `ok` leaves a
        # tampered authorisation with no trace and shows success for a run never started.
        check        "a refused go-ahead is reported as an error (ONEUP-0150)" \
                     "@@DONE@@|errors" "$(cat "$d/out" 2>/dev/null)"
        check_absent "and never as a clean finish" "@@DONE@@|ok" "$(cat "$d/out" 2>/dev/null)"
        check        "the refusal says why on stderr" "Refused an update request" \
                     "$(cat "$d/err" 2>/dev/null)"
    fi
    rm -rf "$d"
done
rm -rf "$canary"

# ---------------------------------------------------------------------------
# ONEUP-0044 INV-9: the held path must not re-enter sudo_init. It has no re-entry guard —
# its only early return is auth_current, false for precisely the users this fix is for —
# so a second entry runs the interactive validate again. The prompt counters cannot see
# that (one process, one timestamp: engine-traps.md), so this counts the validates
# themselves. Before ONEUP-0392 the keep-alive was a process and a second entry also
# orphaned one (ONEUP-0041); it is a thread now, and the leak half asks for any survivor.
echo "TEST: a held run validates once and leaves nothing behind"
d=$(mktemp -d); setup_hold_dir "$d" allow
wrap_sudo "$d" <<'EOF'
printf '%s\n' "$*" >> "${0%/*}/sudo-calls.log"
EOF
if ! start_held_engine "$d"; then
    hold_unstaged "$d" \
        "one interactive validate across the preview and the run (INV-9)" \
        "nothing the held run started survives it"
else
    printf 'system,cache\n' > "$d/go.request"
    reap_held_engine >/dev/null 2>&1
    validates=$(grep -- '-v$' "$d/sudo-calls.log" 2>/dev/null | grep -vc '^-n ')
    check_eq "one interactive validate across the preview and the run (INV-9)" "1" "$validates"
    # One validate and no survivors are also true of a go-ahead never adopted (ONEUP-0623).
    check "and the held engine did run the update" "@@STEP_BEGIN@@|system|" "$(cat "$d/out")"
    leaked=$(survivors_of "$d")
    if [[ -z "$leaked" ]]; then
        echo "  ok   - nothing the held run started survives it"; PASS=$((PASS+1))
    else
        echo "  FAIL - processes survived a held run: $leaked"; FAIL=$((FAIL+1))
        echo "$leaked" | xargs -r kill 2>/dev/null
    fi
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0045: a real run records itself so a GUI starting mid-run can find it. Runs
# outlive the window on purpose (ONEUP-0042), so without this the user is offered a Run
# button whose only possible outcome is the package-lock message.
echo "TEST: a real run records itself in a run-state file and clears it on exit"
d=$(mktemp -d); setup_common "$d"
write_idle_zypper "$d"
# Records the state file's contents while the run is still in flight — it is deleted on
# exit, so a check afterwards could not tell "never written" from "written and cleared".
cat > "$d/snapper" <<EOF
#!/usr/bin/env bash
cp "$d/run.state" "$d/state-during-run" 2>/dev/null
[[ "\$*" == *--print-number* ]] && { echo 42; exit 0; }
[[ "\$1" == "--no-headers" ]] && { echo "40 | single"; exit 0; }
exit 0
EOF
chmod +x "$d/zypper" "$d/snapper"
ONEUP_RUN_STATE="$d/run.state" run_engine "$d" --steps=system >/dev/null 2>&1
if [[ -f "$d/state-during-run" ]]; then
    echo "  ok   - the run is recorded while it is in flight"; PASS=$((PASS+1))
    mapfile -t st < "$d/state-during-run"
    if [[ "${st[0]:-}" =~ ^[0-9]+$ ]]; then
        echo "  ok   - it records the engine's pid"; PASS=$((PASS+1))
    else
        echo "  FAIL - it records the engine's pid (got '${st[0]:-}')"; FAIL=$((FAIL+1))
    fi
    if [[ "${st[1]:-}" == *"$d"* ]]; then
        echo "  ok   - it records the log path to follow"; PASS=$((PASS+1))
    else
        echo "  FAIL - it records the log path (got '${st[1]:-}')"; FAIL=$((FAIL+1))
    fi
    check_eq "it records which steps are running" "system" "${st[2]:-}"
    # ONEUP-0054 INV-13. Line 4 is the epoch second the run committed. The window does not
    # read it today, which is exactly why it needs asserting: without this a Python engine
    # could drop the line and pass every gate, silently narrowing the file.
    if [[ "${st[3]:-}" =~ ^[0-9]+$ ]]; then
        echo "  ok   - it records when the run committed"; PASS=$((PASS+1))
    else
        echo "  FAIL - it records when the run committed (got '${st[3]:-}')"; FAIL=$((FAIL+1))
    fi
else
    unjudged "no run-state file was written during the run" \
        "the run is recorded while it is in flight" \
        "it records the engine's pid" \
        "it records the log path to follow" \
        "it records which steps are running" \
        "it records when the run committed"
fi
if [[ ! -f "$d/run.state" ]]; then
    echo "  ok   - the record is cleared when the run ends"; PASS=$((PASS+1))
else
    echo "  FAIL - a finished run left its record behind"; FAIL=$((FAIL+1))
fi
# ONEUP-0433: `--steps=` drops an unknown key, and the window counts the run's steps
# from line 3, so a typo there made it wait for a step that never runs.
rm -f "$d/state-during-run"
out=$(ONEUP_RUN_STATE="$d/run.state" run_engine "$d" --steps=system,sytem 2>&1)
check "an unknown step key beside a known one is named (ONEUP-0494)" \
    "Ignoring unknown step(s): sytem" "$out"
mapfile -t st < "$d/state-during-run" 2>/dev/null || st=()
check_eq "an unknown step key is not recorded as running" "system" "${st[2]:-}"
rm -rf "$d"

# ONEUP-0058 / files-and-naming.md §7 Trap 2. The engine's log directory has no override,
# and run_engine does not redirect HOME, so an engine that ran its mkdir before looking at
# --log= created ~/Documents/update-logs on whatever box the suite ran on — including one
# that had never installed OneUp. HOME is redirected here for the same reason the assertion
# exists: a test must not touch the machine it runs on (testing.md §2).
echo "TEST: a run given --log= creates no log directory of its own (ONEUP-0058)"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
mkdir -p "$d/home"
_home_before="$HOME"; HOME="$d/home"
out=$(run_engine "$d" --steps=cache)
HOME="$_home_before"
check "the run got to its end" "@@DONE@@|ok" "$out"
if [[ ! -e "$d/home/Documents/update-logs" ]]; then
    echo "  ok   - no log directory is created when --log= points elsewhere"; PASS=$((PASS+1))
else
    echo "  FAIL - the engine created \$HOME/Documents/update-logs anyway"; FAIL=$((FAIL+1))
fi
rm -rf "$d"

echo "TEST: a read-only --check run does NOT touch the run-state file"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
echo "pretend-a-real-run-is-in-flight" > "$d/run.state"
out=$(ONEUP_RUN_STATE="$d/run.state" run_engine "$d" --check)
check "the --check got to its end" "@@DONE@@|ok" "$out"
if [[ -f "$d/run.state" ]] && grep -q pretend "$d/run.state"; then
    echo "  ok   - --check leaves a real run's record alone"; PASS=$((PASS+1))
else
    echo "  FAIL - --check erased a real run's record"; FAIL=$((FAIL+1))
fi
rm -rf "$d"

# ONEUP-0145: a second engine must not take over a live run's record. The package-lock
# probe only sees a live zypper, which does not exist during the pre-flight, a
# Flatpak-only run or between passes — so both engines wrote run.state, the first to exit
# deleted it, and the survivor's stop_pending could never fire again. The holder here is
# a real live process whose command line names the engine, which is what the engine tests.
echo "TEST: a second run refuses while a live engine owns the run-state file"
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<<'exit 0'
bash -c 'exec -a update_system.sh sleep 30' & holder=$!
sleep 0.2
printf '%s\n%s\n%s\n%s\n' "$holder" "$d/other.log" "flatpak" "$(date +%s)" > "$d/run.state"
out=$(ONEUP_RUN_STATE="$d/run.state" run_engine "$d" --steps=system,cache)
check        "the live run is named with its pid" "already running (process $holder)" "$out"
check        "the refused run reports errors" "@@DONE@@|errors" "$out"
check_eq     "the live run's record is left exactly as it was" "$holder" "$(head -n1 "$d/run.state" 2>/dev/null)"
if grep -qwE "dup|update" "$d/zypper.log"; then
    echo "  FAIL - the refused run still started a transaction"; FAIL=$((FAIL+1))
else
    echo "  ok   - the refused run started no transaction"; PASS=$((PASS+1))
fi
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
rm -rf "$d"

echo "TEST: a run-state file left by a dead engine, or naming a reused pid, does not block"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
# A pid that is certainly gone: a process that has already been reaped.
bash -c 'exit 0' & dead=$!; wait "$dead"
printf '%s\n%s\n%s\n%s\n' "$dead" "$d/old.log" "system" "1" > "$d/run.state"
out=$(ONEUP_RUN_STATE="$d/run.state" run_engine "$d" --steps=cache)
check_absent "a dead engine's record does not block" "already running" "$out"
check        "and that run finishes" "@@DONE@@|ok" "$out"   # ONEUP-0623: a crash says neither
# A live pid that is not an engine: after a reboot a stale record's pid can belong to
# anything, and treating that as a live run would block every run until it exits.
sleep 30 & other=$!
printf '%s\n%s\n%s\n%s\n' "$other" "$d/old.log" "system" "1" > "$d/run.state"
out=$(ONEUP_RUN_STATE="$d/run.state" run_engine "$d" --steps=cache)
check_absent "a reused pid that is not an engine does not block" "already running" "$out"
check        "and that run finishes too" "@@DONE@@|ok" "$out"
kill "$other" 2>/dev/null; wait "$other" 2>/dev/null
rm -rf "$d"

# ONEUP-0177: a truncate-then-write lets a window reading run.state mid-write see an empty
# file and conclude there is no run. The record must appear whole or not at all, so no
# redirect may target the file itself. Structural, because the window is microseconds.
echo "TEST: run.state is never written in place"
# shellcheck disable=SC2016  # the pattern matches the engine's literal source text
if grep -nE '>>? *"?\$RUN_STATE_FILE"?' "$BASH_ENGINE" >/dev/null; then
    echo "  FAIL - the Bash fallback redirects straight into \$RUN_STATE_FILE"; FAIL=$((FAIL+1))
else
    echo "  ok   - the Bash fallback writes run.state through a temporary file"; PASS=$((PASS+1))
fi
py_engine="$REPO_ROOT/oneup/engine"
check_eq "the Python engine never writes run.state in place" "" \
    "$(grep -nE 'RUN_STATE\.(write_text|write_bytes|open|touch)\(|open\((runstate\.)?RUN_STATE[,)]' \
        "$py_engine"/*.py)"
check "and puts it there whole, by a link" "os.link(tmp, RUN_STATE)" "$(cat "$py_engine/runstate.py")"
# The checks above read source. This one claims a record, watching every file call
# Python makes: once with hard links, and once without, where the engine renames instead.
py_case "a claim puts the whole record in place in one step, on both routes" '
import os, sys
from oneup.engine import runstate
path = str(runstate.RUN_STATE)
runstate.RUN_STATE.parent.mkdir(parents=True, exist_ok=True)
seen = []
def watch(event, args):
    if event == "open" and str(args[0]) == path and args[2] & (os.O_WRONLY | os.O_RDWR):
        seen.append("written in place")
    elif event in ("os.link", "os.rename") and str(args[1]) == path:
        with open(args[0], encoding="utf-8") as record:
            seen.append((event, len(record.read().splitlines())))
sys.addaudithook(watch)
runstate.claim_run_state("x.log", "system")
runstate.RUN_STATE.unlink()
def no_links(*_a, **_k):
    raise PermissionError("no hard links here")
os.link = no_links
runstate.claim_run_state("x.log", "system")
raise SystemExit(0 if seen == [("os.link", 4), ("os.rename", 4)] else f"saw {seen}")'

# ---------------------------------------------------------------------------
# ONEUP-0043: an orphaned password dialog must not be left on the user's screen. Eleven
# had accumulated on the reporter's machine, and one was still open 5.7 hours after its
# run had finished — a dialog whose sudo has exited is one nobody is waiting on, and a
# pile of unexplained password boxes is exactly what makes an updater feel untrustworthy.
echo "TEST: an orphaned password dialog is reaped when the run ends"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
# Stands in for ksshaskpass: sleeps like a dialog waiting for input.
# Its sleep outlives it, so it is no longer than the scenario could need.
printf '#!/usr/bin/env bash\nsleep 60\n' > "$d/mock-askpass"
chmod +x "$d/zypper" "$d/mock-askpass"
# Orphan: no sudo anywhere in its ancestry, which is the "nothing is waiting on this"
# state the reap targets. (Deliberately not tested via pid 1 — under systemd a user
# session's orphans are reparented to `systemd --user`, so a pid-1 check never fires.)
setsid "$d/mock-askpass" "System Updater: authenticate to update the system" \
    >/dev/null 2>&1 &
orphan_pid=$!
# ONEUP-0298's prompt as sudo hands it to the dialog, with %p already expanded. The old
# prompt above stays reapable too: the Bash fallback still uses it.
setsid "$d/mock-askpass" "OneUp needs the password for root to install updates." \
    >/dev/null 2>&1 &
orphan2_pid=$!
# Live: a dialog whose parent IS a waiting sudo must survive — killing one would break a
# concurrent OneUp process mid-authentication. waiting/sudo stands in for that parent: the
# reap matches on the parent's process name, and a script takes its own file's name —
# but only with bash named outright: through `env` it would be called bash.
mkdir "$d/waiting"
cat > "$d/waiting/sudo" <<EOF
#!/bin/bash
"$d/mock-askpass" "\$@" &
wait
EOF
chmod +x "$d/waiting/sudo"
"$d/waiting/sudo" "System Updater: authenticate to update the system" >/dev/null 2>&1 &
live_parent=$!
live_pid=""
for _ in $(seq 1 50); do          # poll, up to 5s: the dialog is waiting/sudo's child
    live_pid=$(pgrep -P "$live_parent" -f mock-askpass | head -1)
    [[ -n "$live_pid" ]] && break
    sleep 0.1
done
# A fixture that cannot be staged proves nothing, so it is a failure, never a quiet skip
# that leaves the pass count looking complete (ONEUP-0068).
if ! kill -0 "$orphan_pid" 2>/dev/null || ! kill -0 "$orphan2_pid" 2>/dev/null \
        || [[ -z "$live_pid" ]]; then
    echo "  FAIL - could not stage the dialogs (orphan=$orphan_pid live=${live_pid:-none})"
    FAIL=$((FAIL+1))
else
    ONEUP_ASKPASS="$d/mock-askpass" run_engine "$d" --steps=cache >/dev/null 2>&1
    reaped=no
    for _ in $(seq 1 20); do
        kill -0 "$orphan_pid" 2>/dev/null || { reaped=yes; break; }
        sleep 0.1
    done
    if [[ "$reaped" == yes ]]; then
        echo "  ok   - the orphaned dialog is closed when the run ends"; PASS=$((PASS+1))
    else
        echo "  FAIL - an orphaned password dialog was left on screen"; FAIL=$((FAIL+1))
    fi
    reaped=no
    for _ in $(seq 1 20); do
        kill -0 "$orphan2_pid" 2>/dev/null || { reaped=yes; break; }
        sleep 0.1
    done
    if [[ "$reaped" == yes ]]; then
        echo "  ok   - an orphan carrying the ONEUP-0298 prompt is closed too"; PASS=$((PASS+1))
    else
        echo "  FAIL - an orphan carrying the ONEUP-0298 prompt was left on screen"
        FAIL=$((FAIL+1))
    fi
    if kill -0 "$live_pid" 2>/dev/null; then
        echo "  ok   - a dialog someone is still waiting on is left alone"; PASS=$((PASS+1))
    else
        echo "  FAIL - killed a live dialog another process was waiting on"; FAIL=$((FAIL+1))
    fi
fi
kill -9 "$orphan_pid" "$orphan2_pid" "$live_parent" ${live_pid:+"$live_pid"} 2>/dev/null
wait "$live_parent" 2>/dev/null
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0298: ksshaskpass titles its box "Enter SSH Credentials", so the prompt is the
# only thing saying whose password is wanted — under openSUSE's targetpw it is root's,
# not the user's. sudo expands %p to that user (rootpw, targetpw and runaspw honoured),
# so a prompt carrying %p names the right password on every sudoers setup.
echo "TEST: the password prompts name whose password sudo wants"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
wrap_sudo "$d" <<'EOF'
printf 'ARGS=%s\nENV=%s\n' "$*" "${SUDO_PROMPT:-}" >> "${0%/*}/sudo.seen"
EOF
chmod +x "$d/zypper"
run_engine "$d" --steps=cache >/dev/null 2>&1
seen=$(cat "$d/sudo.seen" 2>/dev/null)
check        "the up-front prompt names whose password (ONEUP-0298)" \
             "-p OneUp needs the password for %p" "$seen"
check        "every later prompt names whose password too" \
             "ENV=OneUp needs the password for %p" "$seen"
check_absent "the old unnamed prompt is gone" "authenticate to update the system" "$seen"
# ONEUP-0441: switching Passwordless on or off updates nothing, so its box says what it is
# for. The grant needs no further mocks: its validate runs before anything can fail.
for verb in on off; do
    rm -f "$d/sudo.seen"
    flag=--grant-auth; [[ $verb == off ]] && flag=--revoke-auth
    ONEUP_AUTH_FILE="$d/oneup-sudoers" run_engine "$d" "$flag" >/dev/null 2>&1
    seen=$(cat "$d/sudo.seen" 2>/dev/null)
    check        "turning Passwordless $verb says so up front (ONEUP-0441)" \
                 "-p OneUp needs the password for %p to turn Passwordless $verb" "$seen"
    check        "turning Passwordless $verb says so on every later prompt" \
                 "ENV=OneUp needs the password for %p to turn Passwordless $verb" "$seen"
    check_absent "turning Passwordless $verb does not claim to update" "updat" "$seen"
done
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0042: the GUI going away mid-run must not abandon the transaction. Our stdout
# is a pipe to the GUI; when the user quits, a plain `tee` dies on the broken pipe and
# the engine is then SIGPIPEd on its next line — killed without running cleanup. That
# is what happened to a real run: zypper was left orphaned mid-transaction (a
# half-applied rpm transaction can leave packages broken) and its abandoned lock
# blocked the next two runs. `head -c` below closes the pipe early, standing in for the
# GUI quitting; the run must still reach its end and finish writing the log.
echo "TEST: a run survives the GUI going away and still finishes (broken stdout pipe)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *dup*|*update*)
    # Enough output to be sure the reader is gone before the run ends.
    for i in $(seq 1 200); do echo "Preloading: package-$i.rpm [done]"; done
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
# run_engine writes the engine's output to its own stdout, so piping that breaks the
# same pipe, and every redirect off the real machine comes with it.
run_engine "$d" --steps=system | head -c 200 >/dev/null
# The engine keeps running after the reader closes; wait for the log to settle.
for _ in $(seq 1 50); do grep -q '@@DONE@@' "$d/run.log" 2>/dev/null && break; sleep 0.1; done
out=$(cat "$d/run.log" 2>/dev/null)
check "the run reaches its end despite the closed pipe" "@@DONE@@" "$out"
check "the summary still lands in the log"              "Summary" "$out"
check "the step still completes"                        "@@STEP_END@@|system" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0040: a long download must never look like a hang. The zypper output below
# is copied verbatim from a real Tumbleweed upgrade log, including the padded
# counter ("( 1/3)") and the preload phase, which carries no counter at all.
echo "TEST: the engine reports per-package progress during download and install"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    echo "3 packages to upgrade."
    echo "Preloading Packages [..."
    echo "Preloading: libglfw3-3.4-67.34.x86_64.rpm [done]"
    echo "Preloading: libbox2d2-2.4.1-18.53.x86_64.rpm [done]"
    echo "Retrieving: cpupower-lang-7.1.4-17.d_t.142.noarch (devel-tools) (1/3),  31.0 KiB"
    echo "Retrieving: libcapstone5-5.0.6-18.d_t.5.x86_64 (devel-tools) (2/3), 898.3 KiB"
    echo "Checking for file conflicts: [.........done]"
    echo "( 1/3) Installing: cpupower-lang-7.1.4-17.d_t.142.noarch [...done]"
    echo "( 3/3) Installing: libcapstone5-5.0.6-18.d_t.5.x86_64 [..done]"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
check "the preload phase reports a running count (zypper gives no total there)" \
      "@@PROGRESS@@|system|2|0|download" "$out"
check "a counted download reports done and total" "@@PROGRESS@@|system|2|3|download" "$out"
check "the install phase reports done and total"  "@@PROGRESS@@|system|1|3|install" "$out"
check "zypper's padded counter is parsed"         "@@PROGRESS@@|system|3|3|install" "$out"
check_absent "a non-package line emits no progress" "@@PROGRESS@@|system|0|" "$out"
# The filter is a pass-through: losing zypper's own words would blind the log.
check "zypper's own output still reaches the log" "Checking for file conflicts" "$out"
check "the step still succeeds through the filter" "@@STEP_END@@|system|ok" "$out"
# ONEUP-0259: the same lines, one package at a time, beside the counts above.
check "a preloaded package is downloaded"   "@@PKG@@|system|downloaded|libglfw3|3.4-67.34" "$out"
check "a retrieved package is downloading"  "@@PKG@@|system|downloading|cpupower-lang|7.1.4-17.d_t.142|31744" "$out"
check "a [..done] install is installed"     "@@PKG@@|system|installed|libcapstone5|5.0.6-18.d_t.5" "$out"
rm -rf "$d"

# ONEUP-0363: after the last package, zypper runs every package's post-transaction
# script, which took minutes on the host on 2026-11-04 while the window still read
# "Installing 767 of 767". zypper's line, verbatim from that run's log.
echo "TEST: zypper's post-transaction scripts are their own phase (ONEUP-0363)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    echo "1 package to upgrade."
    echo "( 1/1) Installing: vlc-3.0-2.1.x86_64 [...done]"
    echo "Running post-transaction scripts [..."
    echo "%posttrans(vlc-3.0-2.1.x86_64) script output:"
    echo "done]"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
check_eq "the scripts phase is sent after the last install" "1|1|install 0|0|finish" \
         "$(grep -F '@@PROGRESS@@|system|' <<<"$out" | tail -2 | sed 's/^@@PROGRESS@@|system|//' | xargs)"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0048: a slow mirror must be visible, bounded and interruptible. A real run sat 26
# minutes on one repository whose server was delivering an 18 MB index at 930 B/s, with
# nothing on screen the whole time: zypper reports that phase as dots with no line ending,
# so the GUI's line-based reader had nothing to draw and a working run read as frozen.
# zypper has no timeout of its own, so left alone it would have waited hours.
echo "TEST: the refresh names each source and says how far through the list it is"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *lr*)
    # zypper's own table, which is the only place the repository list comes from.
    echo "#  | Alias   | Name         | Enabled | GPG Check | Refresh"
    echo "---+---------+--------------+---------+-----------+--------"
    echo " 1 | oss     | Main OSS     | Yes     | (r ) Yes  | Yes"
    echo " 2 | games   | Games        | Yes     | (r ) Yes  | Yes"
    echo " 3 | offrepo | Disabled one | No      | ----      | ----"
    exit 0 ;;
  *refresh*) exit 0 ;;
  *dup*|*update*) echo "Nothing to do."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
check        "the first source is named, with its position" "@@REFRESH@@|1|2|oss"   "$out"
check        "the second source is named too"               "@@REFRESH@@|2|2|games" "$out"
check_absent "a disabled source is not refreshed"           "offrepo"               "$out"
check        "the step still succeeds"                      "@@STEP_END@@|system|ok" "$out"
rm -rf "$d"

echo "TEST: a source too slow to refresh is bounded, named, and offers the skip"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *lr*)
    echo " 1 | oss   | Main OSS | Yes | (r ) Yes | Yes"
    echo " 2 | games | Games    | Yes | (r ) Yes | Yes"
    exit 0 ;;
  *refresh*games*) sleep 30 ;;          # the stalled mirror: never finishes in budget
  *refresh*) exit 0 ;;
  *dup*|*update*) echo "Nothing to do."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(ONEUP_REFRESH_TIMEOUT=1 run_engine "$d" --steps=system 2>&1)
check "the slow source is given up on by name"   "Gave up on 'games'"          "$out"
check "the hint names the source in plain words" "The 'games' source is serving updates too slowly" "$out"
check "the GUI is offered the matching skip"     "@@REMEDY@@|skip-repo|games"  "$out"
check_codes "INV-1 REMEDY carries a code"           REMEDY "$out"
# The point of bounding it: the rest of the update still happens.
check "the upgrade still runs after the timeout" "@@STEP_END@@|system|ok"      "$out"
check "and the stale-metadata caveat is stated"  "cached metadata"             "$out"
rm -rf "$d"


echo "TEST: Stop is honoured DURING the refresh, before anything is installed"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *lr*)
    echo " 1 | oss   | Main OSS | Yes | (r ) Yes | Yes"
    echo " 2 | games | Games    | Yes | (r ) Yes | Yes"
    exit 0 ;;
  *refresh*oss*) touch "$d/stop.request"; exit 0 ;;
  *refresh*) echo "SECOND-SOURCE-REFRESHED"; exit 0 ;;
  *dup*|*update*) echo "TRANSACTION-RAN"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system,cache 2>&1)
# Stopping here is free, which is the whole reason the check sits between sources: the
# refresh has changed nothing, so there is no half-applied transaction to worry about.
check_absent "the remaining sources are not refreshed"   "SECOND-SOURCE-REFRESHED" "$out"
check_absent "nothing is installed after such a stop"    "TRANSACTION-RAN"         "$out"
check        "the run reports it stopped"                "@@DONE@@|stopped"        "$out"
rm -rf "$d"

echo "TEST: an unreadable repository list falls back to one bulk refresh (never skips it)"
d=$(mktemp -d); setup_common "$d"
# `lr` gives nothing parsable — an unexpected table format, or no repos configured. The
# refresh must still happen: upgrading from stale metadata because the refresh was quietly
# skipped is a far worse outcome than losing the per-source progress.
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *lr*) echo "no repositories defined"; exit 0 ;;
  *refresh*) echo "BULK-REFRESH-RAN"; exit 0 ;;
  *dup*|*update*) echo "Nothing to do."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
check        "the refresh still happens"        "BULK-REFRESH-RAN"       "$out"
check_absent "and claims no per-source figure" "@@REFRESH@@"            "$out"
check        "the step still succeeds"          "@@STEP_END@@|system|ok" "$out"
rm -rf "$d"

echo "TEST: the download reports bytes and a total, so a slow one is legible (ONEUP-0048)"
d=$(mktemp -d); setup_common "$d"
# Sizes and the "Overall download size" line are verbatim zypper wording; they are the
# only byte figures available anywhere in a run — a metadata refresh reports none, and
# zypper's own temp directory is root-only, so this is what a rate can be built from.
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    echo "2 packages to upgrade."
    echo "Overall download size: 1.5 MiB. Already cached: 0 B."
    echo "Retrieving: cpupower-lang-7.1.4-17.noarch (devel-tools) (1/2),  31.0 KiB"
    echo "Retrieving: libcapstone5-5.0.6-18.x86_64 (devel-tools) (2/2), 1.0 MiB"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
# 31.0 KiB = 31744 bytes, then + 1.0 MiB (1048576) = 1080320. Totals are cumulative on
# purpose: the GUI divides by elapsed time for the rate, so it needs a running figure.
check "the first package's bytes are counted against the total" \
      "@@PROGRESS@@|system|1|2|download|31744|1572864" "$out"
check "byte counts accumulate across packages" \
      "@@PROGRESS@@|system|2|2|download|1080320|1572864" "$out"
rm -rf "$d"

echo "TEST: the prefetch phase passes on the transaction total (either zypper wording)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    echo "7 packages to upgrade."
    # Verbatim from a real run: the classic_rpmtrans backend says "Package download
    # size", not "Overall download size", and its prefetch prints one line per finished
    # package with no counter and no size. On an 86 MB download from a slow mirror that
    # meant ten minutes between lines, which is what read as a dead app.
    echo "Package download size:    86.4 MiB"
    echo "Preloading Packages [.."
    echo "Preloading: libswresample6-32bit-8.1.2-1699.3.pm.5.x86_64.rpm [done]"
    echo "Preloading: libavformat62-32bit-8.1.2-1699.3.pm.5.x86_64.rpm [done]"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
# 86.4 MiB = 90596966 bytes. The tally still has no denominator (zypper gives none) and
# the byte count is 0 because this phase reports none — but the TOTAL is passed on, since
# the GUI weighs zypper's package cache for the rest and needs something to measure against.
check "the prefetch tally invents no denominator but carries the total" \
      "@@PROGRESS@@|system|1|0|download|0|90596966" "$out"
check "every prefetched package keeps the total" \
      "@@PROGRESS@@|system|2|0|download|0|90596966" "$out"
rm -rf "$d"

# The same header with part of the transaction cached: no number on it, and the figure
# to pass on is the table's first column — the bytes still to fetch, which is also what
# the GUI measures arriving (ONEUP-0223).
echo "TEST: the prefetch total is read from the cached-split table"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    echo "12 packages to upgrade."
    echo "Package download size:"
    echo "                |     105.7 MiB  overall package size"
    echo "      99.2 MiB  |  -    6.4 MiB  already in cache"
    echo "Preloading: libswresample6-32bit-8.1.2-1699.3.pm.5.x86_64.rpm [already in cache]"
    echo "Preloading: libavformat62-32bit-8.1.2-1699.3.pm.5.x86_64.rpm [done]"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
# 99.2 MiB = 104018739 bytes. Not 105.7 MiB: the overall figure counts the cached 6.4 MiB,
# which the GUI's cache-weight baseline already excludes.
check "the total is what is still to fetch" \
      "@@PROGRESS@@|system|1|0|download|0|104018739" "$out"
check_absent "a cached split does not leave the total unknown" \
      "@@PROGRESS@@|system|1|0|download|0|0" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0047: a stop must be honoured only at a safe boundary. Interrupting rpm can leave
# programs half-installed, and signalling the engine mid-transaction would orphan a zypper
# that carries on anyway — the failure mode this project takes most seriously.
echo "TEST: a stop skips the remaining steps, reports 'stopped', and still summarises"
d=$(mktemp -d); setup_common "$d"
# The FIRST step requests the stop, so every later step must be skipped. Asking before
# the run started would be a leftover request and is deliberately ignored (see the stale
# test below), so the request has to be made from inside the run.
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *refresh*) touch "$d/stop.request"; exit 0 ;;
  *dup*|*update*) echo "Nothing to do."; exit 0 ;;
  *clean*) echo "CACHE-CLEAN-RAN"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=system,flatpak,cache 2>&1)
check        "the run reports it stopped, not that it succeeded" "@@DONE@@|stopped" "$out"
check_absent "a stopped run never claims success" "@@DONE@@|ok" "$out"
check_absent "steps after the stop do not run" "CACHE-CLEAN-RAN" "$out"
check_absent "no later step is even begun" "@@STEP_BEGIN@@|cache" "$out"
check        "the summary is still printed" "Summary" "$out"
check "the hint says an install is never cut half-way" \
      "never interrupts an install half-way" "$out"
check "stopping before the transaction is recorded honestly" \
      "@@STEP_END@@|system|skip|skipped" "$out"
rm -rf "$d"

echo "TEST: a stop DURING the download ends the run without installing (ONEUP-0085 INV-1)"
d=$(mktemp -d); setup_common "$d"
# The download pass requests the stop itself, mid-flight. The engine must end the step
# WITHOUT running the commit pass — which is the whole point of the split: the download is
# the long, stall-prone half, and interrupting it installs nothing.
# The --download-only pattern must come FIRST: it is the narrower one, and *dup* matches
# both passes.
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *refresh*)        exit 0 ;;
  *download-only*)
      touch "$d/stop.request"          # user hits Stop while packages are downloading
      echo "Preloading: demo-1.0.x86_64.rpm [done]"
      exit 0 ;;
  *dup*|*update*)
      touch "$d/COMMIT-RAN"            # sentinel: the commit pass must NOT be reached
      echo "( 1/1) Installing: demo-1.0.x86_64 [...done]"
      exit 0 ;;
  *clean*) echo "CACHE-CLEAN-RAN"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=system,cache 2>&1)
check        "the step is skipped, not failed"        "@@STEP_END@@|system|skip" "$out"
check        "and it says nothing was installed"      "stopped before installing anything" "$out"
# The sentinel is what makes this INV-1 rather than a restatement of the marker: asserting
# only on STEP_END would pass against an engine that emitted skip and installed anyway.
if [[ ! -e "$d/COMMIT-RAN" ]]; then
    echo "  ok   - the commit pass never ran (nothing was installed)"; PASS=$((PASS+1))
else
    echo "  FAIL - the commit pass ran after the user stopped"; FAIL=$((FAIL+1))
fi
check_absent "the step after the stop does not run"   "CACHE-CLEAN-RAN" "$out"
check        "the run reports stopped"                "@@DONE@@|stopped" "$out"
check_absent "a stop is never reported as an error"   "@@DONE@@|errors" "$out"
# ONEUP-0092 INV-8: the same scenario over the OTHER wrapper. A passwordless user's
# download runs through the installed guard instead of the inline `bash -c` script, and
# the two are separate texts implementing one contract — so Stop has to survive the swap.
# Without this, the guard could silently drop the stop poll and only passwordless users
# would find out, which is precisely who ONEUP-0092 is for.
rm -f "$d/COMMIT-RAN" "$d/stop.request"
run_engine "$d" --emit-guard > "$d/oneup-download-guard"; chmod +x "$d/oneup-download-guard"
# The inline wrapper gives the same markers, so the call itself is what shows the guard ran
# (ONEUP-0623).
wrap_sudo "$d" <<'EOF'
printf '%s\n' "$*" >> "${0%/*}/sudo-calls.log"
EOF
out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=system,cache 2>&1)
check        "via the guard: the download ran through it" \
             "$d/oneup-download-guard $d/stop.request " "$(cat "$d/sudo-calls.log" 2>/dev/null)"
check        "via the guard: the step is skipped, not failed" "@@STEP_END@@|system|skip" "$out"
check        "via the guard: nothing was installed"           "stopped before installing anything" "$out"
check        "via the guard: the run reports stopped"         "@@DONE@@|stopped" "$out"
if [[ ! -e "$d/COMMIT-RAN" ]]; then
    echo "  ok   - via the guard: the commit pass never ran"; PASS=$((PASS+1))
else
    echo "  FAIL - via the guard: the commit pass ran after the user stopped"; FAIL=$((FAIL+1))
fi
rm -rf "$d"

echo "TEST: a stop that real zypper answers with exit 105 is still a stop (ONEUP-0275)"
d=$(mktemp -d); setup_common "$d"
# The scenario above lets the mock exit 0 after the stop request, which real zypper never
# does. Measured on 2026-10-14: the wrapper's SIGTERM is CAUGHT, zypper prints "Trying to
# exit gracefully..." and exits 105 (ZYPPER_EXIT_ON_SIGNAL, man zypper), never 143. Two
# real Stops were then reported as a failed step. This mock behaves as zypper did.
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *refresh*)        exit 0 ;;
  *download-only*)
      trap 'echo "Trying to exit gracefully..."; exit 105' TERM
      echo "Preloading: demo-1.0.x86_64.rpm [done]"
      touch "$d/stop.request"          # user hits Stop while packages are downloading
      for _ in \$(seq 100); do sleep 0.1; done   # until the wrapper's poll TERMs us
      exit 0 ;;
  *dup*|*update*)
      touch "$d/COMMIT-RAN"
      exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(ONEUP_STOP_POLL_SECONDS=0.2 ONEUP_STOP_FILE="$d/stop.request" \
      run_engine "$d" --steps=system 2>&1)
check        "zypper really was TERMed (the mock's own line)" "Trying to exit gracefully" "$out"
check        "exit 105 after a stop: the step is skipped"     "@@STEP_END@@|system|skip" "$out"
check_absent "exit 105 after a stop: no failed step"          "@@STEP_END@@|system|fail" "$out"
check        "exit 105 after a stop: the run reports stopped" "@@DONE@@|stopped" "$out"
if [[ ! -e "$d/COMMIT-RAN" ]]; then
    echo "  ok   - exit 105 after a stop: the commit pass never ran"; PASS=$((PASS+1))
else
    echo "  FAIL - exit 105 after a stop: the commit pass ran"; FAIL=$((FAIL+1))
fi
rm -f "$d/COMMIT-RAN" "$d/stop.request"
run_engine "$d" --emit-guard > "$d/oneup-download-guard"; chmod +x "$d/oneup-download-guard"
out=$(ONEUP_STOP_POLL_SECONDS=0.2 ONEUP_STOP_FILE="$d/stop.request" \
      run_engine "$d" --steps=system 2>&1)
check        "via the guard: exit 105 after a stop is skipped" "@@STEP_END@@|system|skip" "$out"
check_absent "via the guard: no failed step"                   "@@STEP_END@@|system|fail" "$out"
rm -rf "$d"

echo "TEST: a stop during the COMMIT is ignored until the step ends (ONEUP-0085 INV-2)"
d=$(mktemp -d); setup_common "$d"
# ONEUP-0047, restated as a test: the rpm transaction is NEVER interrupted. A stop that
# arrives once installing has begun must let the commit finish and report ok — the exact
# opposite of the download case above, and the most plausible regression if someone later
# extends the download poll across both passes.
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *refresh*)        exit 0 ;;
  *download-only*)  echo "Preloading: demo-1.0.x86_64.rpm [done]"; exit 0 ;;
  *dup*|*update*)
      trap 'touch "$d/COMMIT-TERMED"; exit 143' TERM
      touch "$d/stop.request"          # user hits Stop while the INSTALL is running
      for _ in \$(seq 10); do sleep 0.1; done   # several stop polls pass (ONEUP-0623)
      echo "( 1/1) Installing: demo-1.0.x86_64 [...done]"
      echo "1 packages to upgrade."
      exit 0 ;;
  *clean*) echo "CACHE-CLEAN-RAN"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=system,cache 2>&1)
check_eq     "the running transaction is never signalled" "no" "$([[ -e "$d/COMMIT-TERMED" ]] && echo yes || echo no)"
check        "the transaction that was already running completes" "@@STEP_END@@|system|ok" "$out"
check        "progress from that transaction is still reported" "@@PROGRESS@@|system|1|1|install" "$out"
check_absent "the step after the stop does not run" "CACHE-CLEAN-RAN" "$out"
check        "the run reports stopped" "@@DONE@@|stopped" "$out"
rm -rf "$d"

echo "TEST: a stop left over from a previous run does not abort the next one"
d=$(mktemp -d); setup_common "$d"
write_idle_zypper "$d"
# Older than the run, so it must be ignored rather than silently aborting the run.
touch -d '1 hour ago' "$d/stale-stop"
out=$(ONEUP_STOP_FILE="$d/stale-stop" run_engine "$d" --steps=system 2>&1)
check        "a stale stop request is cleared, so the run proceeds" "@@STEP_BEGIN@@|system" "$out"
check_absent "the run is not reported as stopped" "@@DONE@@|stopped" "$out"
if [[ ! -f "$d/stale-stop" ]]; then
    echo "  ok   - the stop request is removed on exit"; PASS=$((PASS+1))
else
    echo "  FAIL - the stop request was left behind"; FAIL=$((FAIL+1))
fi
rm -rf "$d"

# ONEUP-0046: the progress parser reads zypper's own wording, so an upstream rename makes
# it silently stop. Silence is exactly how the "download size: 0 B" bug hid for weeks
# (ONEUP-0035). A transaction that installed packages but produced no progress must say so.
echo "TEST: a transaction with no recognisable progress lines says so (stale-parser canary)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    echo "3 packages to upgrade."
    # Plausible future wording that today's parser does NOT recognise.
    echo "Prefetching: libglfw3-3.4-67.34.x86_64.rpm [done]"
    echo "[1 of 3] Unpacking: libglfw3-3.4-67.34.x86_64"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
check_absent "no progress markers are invented from unknown wording" "@@PROGRESS@@" "$out"
check "the run warns that progress could not be followed" \
      "zypper has probably renamed the lines it reports progress on" "$out"
check "the step still succeeds — the update itself was fine" "@@STEP_END@@|system|ok" "$out"
rm -rf "$d"

echo "TEST: recognised progress lines raise NO stale-parser warning"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    echo "3 packages to upgrade."
    echo "( 1/3) Installing: libglfw3-3.4-67.34.x86_64 [...done]"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
check        "progress is reported" "@@PROGRESS@@|system|1|3|install" "$out"
check_absent "no false stale-parser warning" "probably renamed the lines" "$out"
rm -rf "$d"

# ONEUP-0444: a retry finds every package already downloaded, so its download pass prints
# only `In cache … (n/m)` lines, as the user's run of 2026-11-18 did. That is recognised
# progress, and the canary must stay quiet.
echo "TEST: a download pass whose packages are all cached raises NO stale-parser warning"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *download-only*)
    echo "In cache alpha-2.0-1.1.x86_64.rpm (1/2),  19.9 KiB    "
    echo "In cache beta-3.0-1.1.noarch.rpm (2/2), 224.3 KiB    "
    exit 0 ;;
  *dup*|*update*)
    echo "2 packages to upgrade."
    echo "In cache alpha-2.0-1.1.x86_64.rpm (1/2),  19.9 KiB    "
    echo "In cache beta-3.0-1.1.noarch.rpm (2/2), 224.3 KiB    "
    echo "(1/2) Installing: alpha-2.0-1.1.x86_64 [...done]"
    echo "(2/2) Installing: beta-3.0-1.1.noarch [...done]"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
check        "the step succeeds" "@@STEP_END@@|system|ok" "$out"
check_absent "no false stale-parser warning" "probably renamed the lines" "$out"
rm -rf "$d"

# ...while a partly cached pass whose fetch lines zypper has renamed still trips it: the
# cached lines alone do not account for every package.
echo "TEST: a partly cached download pass with renamed fetch lines still says so"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *download-only*)
    echo "In cache alpha-2.0-1.1.x86_64.rpm (1/2),  19.9 KiB    "
    # Plausible future wording for a fetch that today's parser does NOT recognise.
    echo "Fetching: beta-3.0-1.1.noarch (repo-oss) (2/2), 224.3 KiB    "
    exit 0 ;;
  *dup*|*update*)
    echo "2 packages to upgrade."
    echo "(1/2) Installing: alpha-2.0-1.1.x86_64 [...done]"
    echo "(2/2) Installing: beta-3.0-1.1.noarch [...done]"
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system 2>&1)
check "the run warns that progress could not be followed" \
      "zypper has probably renamed the lines it reports progress on" "$out"
rm -rf "$d"

echo "TEST: progress parsing does not cost an extra password prompt"
d=$(mktemp -d); setup_common "$d"
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
ts="${ONEUP_TEST_TS:?mock sudo needs ONEUP_TEST_TS}"
for a in "$@"; do [[ "$a" == "-k" ]] && rm -f "$ts/ts.$PPID"; done
for a in "$@"; do [[ "$a" == "-n" ]] && exit 1; done
if [[ ! -f "$ts/ts.$PPID" ]]; then
    echo "PROMPT ppid=$PPID cmd=$*" >> "$ts/prompts"
    : > "$ts/ts.$PPID"
fi
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
printf '#!/usr/bin/env bash\ncase "$*" in *dup*|*update*) echo "Preloading: a.rpm [done]"; exit 0;; *) exit 0;; esac\n' > "$d/zypper"
chmod +x "$d/sudo" "$d/zypper"
out=$(ONEUP_TEST_TS="$d" run_engine "$d" --steps=system)
check "the progress parser ran" "@@PROGRESS@@|system|" "$out"
prompts=$(grep -c . "$d/prompts" 2>/dev/null || echo 0)
check_eq "the extra pipeline stage keeps sudo in this shell (one prompt)" "1" "$prompts"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0039: when another program holds the package lock, every zypper step fails
# for that one reason. A user quit OneUp mid-download; the engine's zypper kept
# installing in the background (by design — killing a transaction half-way can break
# the package database), so the next run showed zypper's own words twice
# ("System management is locked by the application with pid 447150 (zypper)") and
# reported failures for steps whose only problem was "OneUp is already busy".
echo "TEST: another program holding the package lock is named, not just failed through"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
# $$ is this test shell — a live pid whose /proc entry exists, standing in for the
# foreign zypper. Its /proc/<pid>/comm supplies the name the engine reports.
echo "$$" > "$d/zypp.pid"
out=$(ONEUP_ZYPP_PID_FILE="$d/zypp.pid" run_engine "$d" 2>&1); rc=$?
check_re     "the busy program is named with its pid" "package manager is busy: .* \(process $$\)" "$out"
check        "the hint explains it is often OneUp's own earlier run" \
             "still finishing in the background" "$out"
check_absent "no snapshot is taken when nothing can change" "@@SNAPSHOT@@" "$out"
check_absent "no step is even begun"                        "@@STEP_BEGIN@@" "$out"
check_eq "a blocked run exits non-zero" "1" "$rc"
rm -rf "$d"

# ONEUP-0072 INV-2: the emitter rewrites a `|` in ANY field to `/`, so a holder
# whose name carries one still yields exactly the hint's three fields. The process
# name is the executable's file name, so a copy of `sleep` named with a `|` is one.
echo "TEST: a lock holder whose name contains a | still makes a three-field hint"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
cp "$(command -v sleep)" "$d/zy|pp"
"$d/zy|pp" 30 & holder=$!
echo "$holder" > "$d/zypp.pid"
out=$(ONEUP_ZYPP_PID_FILE="$d/zypp.pid" run_engine "$d" 2>&1)
kill "$holder" 2>/dev/null; wait "$holder" 2>/dev/null
check_re "the | became / and the field count held (INV-2)" \
         "^@@HINT@@\|package-manager-busy\|$holder\|zy/pp\$" "$out"
rm -rf "$d"

# ONEUP-0072 INV-2's third obligation, by a direct call: no end-to-end run can pass a
# middle None, because an engine branch doing so is the programming error guarded.
echo "TEST: the emitter refuses a None in a middle field"
py_case "a middle None raises rather than emitting an empty field" '
from oneup.engine import markers
try:
    markers.marker("HINT", "repo-slow", None, "x")
except ValueError:
    raise SystemExit(0)
raise SystemExit("it was accepted")'

echo "TEST: a stale lock file (holder already gone) does NOT block a run"
d=$(mktemp -d); setup_common "$d"
write_idle_zypper "$d"
# A pid that cannot be running: zypper leaves the file behind when it is killed, and
# it clears the entry itself — a dead pid must never block the next run.
dead=999999; while [[ -d "/proc/$dead" ]]; do dead=$((dead+1)); done
echo "$dead" > "$d/zypp.pid"
out=$(ONEUP_ZYPP_PID_FILE="$d/zypp.pid" run_engine "$d" --steps=system 2>&1)
check_absent "a stale lock does not block the run" "package manager is busy" "$out"
check        "the system step still runs"          "@@STEP_BEGIN@@|system" "$out"
rm -rf "$d"

echo "TEST: a Flatpak-only run ignores the zypper lock (it doesn't use zypper)"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
echo "$$" > "$d/zypp.pid"
out=$(ONEUP_ZYPP_PID_FILE="$d/zypp.pid" run_engine "$d" --steps=flatpak 2>&1)
check_absent "a Flatpak-only run is not blocked" "package manager is busy" "$out"
check        "the Flatpak step still runs"       "@@STEP_BEGIN@@|flatpak" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# zypper exit 7 = ZYPP_LOCKED ("the ZYPP library is locked, e.g. packagekit is
# running"). The hint must name that cause, not guess at authentication.
echo "TEST: --size names a locked package manager as the reason (zypper exit 7)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
if [[ "$*" == *--dry-run* ]]; then
  echo "System management is locked by the application with pid 4242 (zypper)." >&2
  exit 7
fi
exit 0
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=system)
check        "a locked package manager is named as the cause" "another program is using the package manager" "$out"
check_absent "a locked package manager reports no size"       "@@SIZE@@" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# release_zypper_lock stops PackageKit only when it is running (ONEUP-0135). The
# shared systemctl mock once keyed on "$1 $2", and the engine asks `is-active
# --quiet packagekit`, so the mock always answered active and the inactive branch —
# the ordinary case — ran in no scenario. The wrapper below logs every call and
# defers the answer to setup_common's own mock, so the default is what is tested.
echo "TEST: PackageKit is stopped only when it is running (ONEUP-0135)"
for state in inactive active; do
    d=$(mktemp -d); setup_common "$d"
    mv "$d/systemctl" "$d/systemctl.shared"
    if [[ $state == active ]]; then
        # shellcheck disable=SC2016  # the single quotes are the point: the text is the stub's own code.
        printf '#!/usr/bin/env bash\n[[ "$1" == is-active ]] && exit 0\nexec "%s" "$@"\n' \
            "$d/systemctl.shared" > "$d/systemctl.answer"
    else
        ln -s "$d/systemctl.shared" "$d/systemctl.answer"
    fi
    printf '#!/usr/bin/env bash\necho "$*" >> "%s"\nexec "%s" "$@"\n' \
        "$d/systemctl-calls" "$d/systemctl.answer" > "$d/systemctl"
    chmod +x "$d/systemctl" "$d/systemctl.shared" "$d/systemctl.answer"
    printf '#!/usr/bin/env bash\n[[ "$*" == *--dry-run* ]] && { echo "Nothing to do."; exit 0; }\nexit 0\n' > "$d/zypper"
    chmod +x "$d/zypper"
    out=$(run_engine "$d" --size=system)
    calls=$(cat "$d/systemctl-calls" 2>/dev/null)
    check "PackageKit $state: the engine asked whether it is running" \
        "is-active --quiet packagekit" "$calls"
    if [[ $state == active ]]; then
        check "PackageKit active: the engine stops it" "stop packagekit" "$calls"
        check "PackageKit active: the engine says so" "Stopping the desktop updater" "$out"
    else
        check_absent "PackageKit inactive: the engine does not stop it" "stop packagekit" "$calls"
        check_absent "PackageKit inactive: the engine says nothing about it" \
            "Stopping the desktop updater" "$out"
    fi
    rm -rf "$d"
done

# ---------------------------------------------------------------------------
# zypper's 100-103 exits are INFORMATIONAL (update/reboot/restart needed), not
# failures — a nothing-to-fetch answer under one of them is still trustworthy.
echo "TEST: --size treats zypper's informational exit codes as success"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\n[[ "$*" == *--dry-run* ]] && { echo "Nothing to do."; exit 103; }\nexit 0\n' > "$d/zypper"
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=system)
check "informational exit still reports 0 B" "@@SIZE@@|system|0 B" "$out"
rm -rf "$d"

# ONEUP-0400: a dry run that printed no size line and no "Nothing to do." has not said
# there is nothing to fetch. Reporting 0 B there was a confident zero the run did not
# earn: zypper's wording moving past the parser looks exactly like this.
echo "TEST: --size with no size line and no 'Nothing to do.' is not 0 B"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\n[[ "$*" == *--dry-run* ]] && { echo "12 packages to upgrade."; exit 0; }\nexit 0\n' > "$d/zypper"
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=system)
check_absent "an unparsed size is not 0 B"   "@@SIZE@@|system|0 B" "$out"
check        "it is reported as unavailable" "Download size: unavailable" "$out"
printf '#!/usr/bin/env bash\n[[ "$*" == *--dry-run* ]] && { echo "3 packages to remove."; exit 0; }\nexit 0\n' > "$d/zypper"
out=$(run_engine "$d" --size=system)
check        "a plan that only removes fetches nothing" "@@SIZE@@|system|0 B" "$out"
rm -rf "$d"

# ONEUP-0400: a `flatpak remotes` that failed listed nothing, and nothing listed read as
# nothing to update: a confident zero for that whole installation.
echo "TEST: a Flatpak installation whose remotes cannot be listed is unknown, not 0"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
cat > "$d/flatpak" <<'EOF2'
#!/usr/bin/env bash
case "$1" in
  remotes) [[ "$*" == *--system* ]] && exit 1; exit 0 ;;
  remote-ls) exit 0 ;;
esac
exit 0
EOF2
chmod +x "$d/zypper" "$d/flatpak"
out=$(run_engine "$d" --check --steps=flatpak)
check        "the unlisted installation is named as flatpak names it" \
             "@@CHECK_UNKNOWN@@|flatpak|flatpak-remotes-unreachable|system" "$out"
check_absent "and no bare zero is claimed" "@@CHECK@@|flatpak|0" "$out"
# The run: the count query could not ask every source, so the step cannot know that
# nothing updated. It ends ok, as "done", never "up to date".
out=$(run_engine "$d" --steps=flatpak)
check        "an uncounted Flatpak step ends as done" "@@STEP_END@@|flatpak|ok|done" "$out"
check_absent "never as up to date" "@@STEP_END@@|flatpak|ok|up-to-date" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --size with nothing to fetch reports 0 B (a definite answer, not a failure)"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\n[[ "$*" == *--dry-run* ]] && { echo "Nothing to do."; exit 0; }\nexit 0\n' > "$d/zypper"
chmod +x "$d/zypper"
out=$(run_engine "$d" --size=system)
check "no-op size reports 0 B" "@@SIZE@@|system|0 B" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --grant-auth installs a scoped, password-free sudoers drop-in (stores no password)"
d=$(mktemp -d); setup_common "$d"
# The status probe runs `zypper --version`; keep other calls quiet.
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo "zypper 1.14.0"; exit 0; }
exit 0
EOF
# Engine validates the rule with `visudo -cf` before installing; accept iff it
# carries our NOPASSWD alias (so a malformed rule would be rejected, as on a real box).
cat > "$d/visudo" <<'EOF'
#!/usr/bin/env bash
f="${!#}"; grep -q "NOPASSWD:" "$f" && exit 0 || exit 1
EOF
write_install_mock "$d"
chmod +x "$d/zypper" "$d/visudo"
authfile="$d/oneup-sudoers"
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --grant-auth)
rule=$(cat "$authfile" 2>/dev/null)
check "grant reports authorization on"                    "@@AUTH@@|on"      "$out"
check "drop-in is password-free (NOPASSWD)"               "NOPASSWD:"        "$rule"
check "drop-in scopes zypper"                             "$d/zypper"        "$rule"
check "drop-in scopes only 'systemctl stop packagekit'"  "stop packagekit"  "$rule"
check "drop-in covers the 'env LC_ALL=C zypper' wrapper"  "LC_ALL=C zypper"  "$rule"
# ONEUP-0092 INV-1: the three shapes a run issues that the drop-in used to miss. Each was
# measured prompting on a machine with passwordless ON, which is the whole bug.
check "drop-in covers the per-repo refresh timeout"       "timeout 120 zypper *"        "$rule"
check "drop-in covers the cache measurement"              "du -sB1 /var/cache/zypp"     "$rule"
check "drop-in covers the download guard"                 "oneup-download-guard"        "$rule"
# INV-4: no general-purpose binary with an unpinned command slot. `timeout * zypper *`
# reads as scoped and is satisfied by `timeout 5 /bin/sh -c 'zypper x'` — a root shell.
check_absent "no unpinned timeout entry"                  "timeout *"        "$rule"
# Every entry is an absolute path, so the name follows a slash, not a space.
check_eq "drop-in never grants bash" "" "$(grep -oE '(^|[ =,/])bash([ ,]|$)' <<<"$rule")"
check_eq "drop-in never grants sh -c" "" "$(grep -oE '(^|[ =,/])sh -c' <<<"$rule")"
if grep -qE '/timeout [0-9]+ zypper \*' <<<"$rule"; then
    echo "  ok   - the timeout entry pins its budget to digits"; PASS=$((PASS+1))
else
    echo "  FAIL - the timeout entry does not pin its budget"; FAIL=$((FAIL+1))
fi
# The guard is installed by the same grant, and is what lets a later run tell whether this
# drop-in is the one it needs (the drop-in itself is 0440 root-only and unreadable).
if [[ -s "$d/oneup-download-guard" ]]; then
    echo "  ok   - grant installed the download guard"; PASS=$((PASS+1))
else
    echo "  FAIL - grant left no download guard"; FAIL=$((FAIL+1))
fi
check "the guard carries the granted scope as its stamp" "# oneup-auth-scope:" "$(cat "$d/oneup-download-guard" 2>/dev/null)"
# ONEUP-0148: the rule names the REAL account, never one the environment claims. Under
# `su other` without `-`, USER still names the invoking user, and a rule written for it
# grants passwordless root to someone the operator never named.
rm -f "$authfile"
USER=not-this-user LOGNAME=not-this-user LNAME=not-this-user USERNAME=not-this-user \
    ONEUP_AUTH_FILE="$authfile" run_engine "$d" --grant-auth >/dev/null 2>&1
rule=$(cat "$authfile" 2>/dev/null)
check        "the rule names the real account"            "$(id -un) ALL=(root) NOPASSWD:" "$rule"
check_absent "not the account the environment claims"     "not-this-user"                   "$rule"
# Bonus: if a real visudo is on the box, prove the generated rule is truly valid
# (not just accepted by the mock). Absolute paths dodge the mock visudo in $PATH.
# A SKIP line where visudo isn't installed.
realvisudo=""; for c in /usr/sbin/visudo /sbin/visudo /usr/bin/visudo; do [[ -x "$c" ]] && { realvisudo="$c"; break; }; done
if [[ -n "$realvisudo" ]]; then
    if "$realvisudo" -cf "$authfile" >/dev/null 2>&1; then
        echo "  ok   - generated drop-in passes real visudo -cf"; PASS=$((PASS+1))
    else
        echo "  FAIL - generated drop-in rejected by real visudo -cf"; FAIL=$((FAIL+1))
    fi
else
    echo "  SKIP - no real visudo on this machine, so only the mock judged the drop-in"
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --revoke-auth removes the drop-in and reports off"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
authfile="$d/oneup-sudoers"; printf 'placeholder\n' > "$authfile"
printf '#!/bin/bash\n' > "$d/oneup-download-guard"
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --revoke-auth)
check "revoke reports authorization off" "@@AUTH@@|off" "$out"
if [[ -e "$authfile" ]]; then
    echo "  FAIL - revoke left the drop-in behind"; FAIL=$((FAIL+1))
else
    echo "  ok   - revoke deleted the drop-in"; PASS=$((PASS+1))
fi
# The guard is a root-owned executable the user consented to; withdrawing consent has to
# take it away too, or "revocation is immediate and complete" (security.md §5.5) is false.
if [[ -e "$d/oneup-download-guard" ]]; then
    echo "  FAIL - revoke left the download guard behind"; FAIL=$((FAIL+1))
else
    echo "  ok   - revoke deleted the download guard too"; PASS=$((PASS+1))
fi
rm -rf "$d"

echo "TEST: a revoke whose rm fails says so, and never reports off"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
printf '#!/usr/bin/env bash\nexit 1\n' > "$d/rm"
chmod +x "$d/zypper" "$d/rm"
authfile="$d/oneup-sudoers"; printf 'placeholder\n' > "$authfile"
rc=0
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --revoke-auth) || rc=$?
check        "the failed removal is hinted, naming the rule" \
             "@@HINT@@|auth-remove-failed|$authfile" "$out"
check_absent "authorization is not reported off" "@@AUTH@@|off" "$out"
check_eq     "the revoke exits 1" "1" "$rc"
rm -rf "$d"

echo "TEST: revoking a live drop-in asks in the box for the rm it does not grant (ONEUP-0452)"
# sudo_init returns early when passwordless is current, and the drop-in grants no rm. With
# no terminal and DISPLAY unset, real sudo runs the askpass helper only under -A (measured
# in a VM, 2026-11-23). This mock is that sudo: granted calls pass, an rm needs -A.
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && echo v
exit 0
EOF
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
box=false
for a in "$@"; do [[ "$a" == "-A" ]] && box=true; done
source "${0%/*}/strip-sudo-options"
if [[ "$1" == "rm" ]]; then
    $box || { echo "sudo: a terminal is required to read the password" >&2; exit 1; }
    echo "BOX rm" >> "${ONEUP_TEST_SUDOLOG:?}"
fi
exec "$@"
EOF
chmod +x "$d/zypper" "$d/sudo"
authfile="$d/oneup-sudoers"; printf 'placeholder\n' > "$authfile"
: > "$d/sudolog"
ONEUP_TEST_SUDOLOG="$d/sudolog" run_engine "$d" --emit-guard > "$d/oneup-download-guard"
out=$(ONEUP_TEST_SUDOLOG="$d/sudolog" ONEUP_AUTH_FILE="$authfile" run_engine "$d" --revoke-auth 2>&1)
check_absent "ONEUP-0452 the revoke's rm does not die on 'a terminal is required'" \
    "a terminal is required" "$out"
check "ONEUP-0452 the rm asks through the box" "BOX rm" "$(cat "$d/sudolog")"
if [[ -e "$authfile" ]]; then
    echo "  FAIL - ONEUP-0452 and the drop-in is gone"; FAIL=$((FAIL+1))
else
    echo "  ok   - ONEUP-0452 and the drop-in is gone"; PASS=$((PASS+1))
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --auth-status reflects the drop-in and can't be fooled by a cached credential"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo v; exit 0; }
exit 0
EOF
chmod +x "$d/zypper"
# A drop-in-aware sudo: `-n` (non-interactive) succeeds only when the drop-in exists,
# modelling a real NOPASSWD rule — so the probe reads the true state, not the cache.
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
source "${0%/*}/strip-sudo-options"
if $nonint && [[ -n "${ONEUP_AUTH_FILE:-}" && ! -e "$ONEUP_AUTH_FILE" ]]; then
    echo "sudo: a password is required" >&2; exit 1
fi
exec "$@"
EOF
chmod +x "$d/sudo"
authfile="$d/oneup-sudoers"
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --auth-status)
check "status is off when no drop-in exists" "@@AUTH@@|off" "$out"
printf 'placeholder\n' > "$authfile"
# ONEUP-0092 INV-7: a live drop-in is no longer enough. One installed by an OLDER OneUp
# grants five entries and still leaves three calls prompting, so "on" now means the rule
# covers what THIS engine issues — proved by the guard beside it matching this engine's.
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --auth-status)
check "status is off when the drop-in is live but stale" "@@AUTH@@|off" "$out"
printf '#!/bin/bash\n# a guard from some older OneUp\n' > "$d/oneup-download-guard"
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --auth-status)
check "status is off when the guard is from another version" "@@AUTH@@|off" "$out"
run_engine "$d" --emit-guard > "$d/oneup-download-guard"
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --auth-status)
check "status is on when the drop-in AND the guard are current" "@@AUTH@@|on" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: the download guard runs zypper and nothing else, and stops on request"
d=$(mktemp -d); setup_common "$d"
# A zypper that outlives the stop, so a guard that failed to signal would hang the check.
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo v; exit 0; }
echo "mock zypper: $*"
echo $$ > "${0%/*}/zypper.pid"
# The stop is asked for by the download itself, so it can never come before it.
sleep 0.1; touch "${0%/*}/stop.request"
exec sleep 10       # exec, so the pid above is the sleep's own
EOF
chmod +x "$d/zypper"
guard="$d/oneup-download-guard"; run_engine "$d" --emit-guard > "$guard"; chmod +x "$guard"
check "the guard pins the zypper it may run" "$d/zypper" "$(cat "$guard")"
# INV-5a: the guard is granted with no argument spec, so its own check is the only barrier
# between one sudoers entry and a root shell.
out=$("$guard" "$d/stop.request" "$d/run.state" 1 bash -c id 2>&1); rc=$?
check "the guard refuses a command that is not zypper" "refusing to run 'bash'" "$out"
check_eq "refusing exits 2 without running anything" "2" "$rc"
# INV-5b: it appends --download-only, so the guard cannot be used to run the install pass.
rm -f "$d/stop.request"; touch "$d/run.state"
# Into a file: `$(…)` would wait for a zypper left behind to end, and then find none.
"$guard" "$d/stop.request" "$d/run.state" 0.2 zypper --non-interactive dup > "$d/guard.out" 2>&1; rc=$?
out=$(cat "$d/guard.out")
check "the guard runs zypper with --download-only" "--non-interactive dup --download-only" "$out"
# INV-5c: the halves with the most scar tissue — kill the child only, and reap it. The
# first two runs never create a stop file, so only this one reaches the signal path.
check_eq "a stop request TERMs the download and exits 143" "143" "$rc"
if kill -0 "$(cat "$d/zypper.pid")" 2>/dev/null; then
    echo "  FAIL - the guard left its zypper child running"; FAIL=$((FAIL+1))
else
    echo "  ok   - the guard reaped its child, leaving nothing behind"; PASS=$((PASS+1))
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a drop-in that doesn't cover this engine authenticates up front, never mid-run"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo v; exit 0; }
exit 0
EOF
chmod +x "$d/zypper"
# Same drop-in-aware sudo as the status test, plus a record of the interactive bootstrap:
# `sudo -A … -v` is the one labelled prompt, and its absence is what ONEUP-0092 was.
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
# The validate, not any -A: a passwordless run passes -A too (ONEUP-0452), asking nothing.
[[ " $* " == *" -A "* && " $* " == *" -v "* ]] && echo "BOOTSTRAP" >> "$ONEUP_TEST_SUDOLOG"
source "${0%/*}/strip-sudo-options"
if $nonint && [[ -n "${ONEUP_AUTH_FILE:-}" && ! -e "$ONEUP_AUTH_FILE" ]]; then
    echo "sudo: a password is required" >&2; exit 1
fi
exec "$@"
EOF
chmod +x "$d/sudo"
authfile="$d/oneup-sudoers"; printf 'placeholder\n' > "$authfile"
printf '#!/bin/bash\n# a guard from some older OneUp\n' > "$d/oneup-download-guard"
: > "$d/sudolog"
ONEUP_TEST_SUDOLOG="$d/sudolog" ONEUP_AUTH_FILE="$authfile" run_engine "$d" --steps=cache >/dev/null 2>&1
check "a stale drop-in still takes the up-front labelled prompt" "BOOTSTRAP" "$(cat "$d/sudolog")"
: > "$d/sudolog"
ONEUP_TEST_SUDOLOG="$d/sudolog" run_engine "$d" --emit-guard > "$d/oneup-download-guard"
: > "$d/sudolog"
out=$(ONEUP_TEST_SUDOLOG="$d/sudolog" ONEUP_AUTH_FILE="$authfile" run_engine "$d" --steps=cache)
check        "and the passwordless run goes through" "@@DONE@@|ok" "$out"
check_absent "a current drop-in skips the bootstrap entirely" "BOOTSTRAP" "$(cat "$d/sudolog")"
echo "TEST: a run nobody started by hand never asks for a password (ONEUP-0249 INV-19, ONEUP-0286)"
# In the folder above, for its sudo. With no drop-in, a timer run on the sudo route must
# stand down before `sudo -A`; the same run started by hand is the control that shows the
# scenario reaches the prompt at all.
rm -f "$authfile"
: > "$d/sudolog"
ONEUP_TEST_SUDOLOG="$d/sudolog" ONEUP_AUTH_FILE="$authfile" run_engine "$d" --steps=cache >/dev/null 2>&1
check "INV-19 control: a run started by hand with no drop-in asks" "BOOTSTRAP" "$(cat "$d/sudolog")"
: > "$d/sudolog"
out=$(ONEUP_NONINTERACTIVE=1 ONEUP_TEST_SUDOLOG="$d/sudolog" ONEUP_AUTH_FILE="$authfile" \
    run_engine "$d" --steps=cache)
rc=$?
check_absent "INV-19 a timer run with no drop-in never reaches sudo -A" "BOOTSTRAP" "$(cat "$d/sudolog")"
# Any crash exits non-zero too, so the stand-down is read from its own line.
check    "INV-19 and it says nobody is there to type the password" \
         "Passwordless is off and nobody is here to type the password" "$out"
check_eq "INV-19 and it ends the run" "1" "$rc"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: granting is all-or-nothing — a half-installed pair leaves neither file"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo v; exit 0; }
exit 0
EOF
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/visudo"
# An install that refuses the drop-in but accepts the guard: the branch that would strand
# a root-owned executable the user can no longer revoke (the toggle reads off afterwards,
# so the GUI's revoke arm is unreachable).
write_install_mock "$d" '*oneup-sudoers*'
chmod +x "$d/zypper" "$d/visudo"
authfile="$d/oneup-sudoers"
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --grant-auth 2>&1)
check_absent "a failed grant never reports authorization on" "@@AUTH@@|on" "$out"
check "a failed grant says so"                               "@@HINT@@|auth-write-failed" "$out"
if [[ -e "$authfile" ]]; then
    echo "  FAIL - failed grant left a drop-in behind"; FAIL=$((FAIL+1))
else
    echo "  ok   - failed grant left no drop-in"; PASS=$((PASS+1))
fi
if [[ -e "$d/oneup-download-guard" ]]; then
    echo "  FAIL - failed grant stranded the root-owned guard"; FAIL=$((FAIL+1))
else
    echo "  ok   - failed grant removed the guard it had installed"; PASS=$((PASS+1))
fi
# ONEUP-0614: install(1) can fail with its target already written, as on a full disk. This
# one writes and then fails, for the guard and then for the drop-in.
for which in '*oneup-download-guard*' '*oneup-sudoers*'; do
    cat > "$d/install" <<EOF
#!/usr/bin/env bash
for dest; do :; done
cat > "\$dest"
[[ "\$dest" == $which ]] && exit 1
exit 0
EOF
    chmod +x "$d/install"
    ONEUP_AUTH_FILE="$authfile" run_engine "$d" --grant-auth >/dev/null 2>&1
    if [[ -e "$authfile" || -e "$d/oneup-download-guard" ]]; then
        echo "  FAIL - an install that wrote before failing ($which) left a file"; FAIL=$((FAIL+1))
    else
        echo "  ok   - an install that wrote before failing ($which) leaves nothing"; PASS=$((PASS+1))
    fi
done
# ONEUP-0425: the guard's removal was not checked, so a failed one stranded it silently.
printf '#!/usr/bin/env bash\nexit 1\n' > "$d/rm"
chmod +x "$d/rm"
out=$(ONEUP_AUTH_FILE="$authfile" run_engine "$d" --grant-auth 2>&1)
check "a guard the failed grant could not remove is named" \
      "@@HINT@@|guard-remove-failed|$d/oneup-download-guard" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a non-numeric refresh budget is refused by a grant that would otherwise succeed"
# A budget that is not a whole number of seconds reaches the one sudoers slot a wildcard
# would make exploitable, so the grant refuses rather than writing it. Its own directory,
# with mocks that let a grant succeed: under the all-or-nothing scenario's failing install
# the grant refused whatever the budget was, so this check could not fail (ONEUP-0200).
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo v; exit 0; }
exit 0
EOF
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/visudo"
write_install_mock "$d"
chmod +x "$d/zypper" "$d/visudo"
authfile="$d/oneup-sudoers"
out=$(ONEUP_REFRESH_TIMEOUT='5 *' ONEUP_AUTH_FILE="$authfile" run_engine "$d" --grant-auth 2>&1)
check_absent "a non-numeric refresh budget never reaches the rule" "@@AUTH@@|on" "$out"
check "a non-numeric refresh budget is refused with a hint" \
    "@@HINT@@|passwordless-unsupported" "$out"
if [[ -e "$authfile" ]]; then
    echo "  FAIL - a non-numeric refresh budget left a drop-in behind"; FAIL=$((FAIL+1))
else
    echo "  ok   - a non-numeric refresh budget left no drop-in"; PASS=$((PASS+1))
fi
# Control: the same mocks with a whole-number budget grant, so the refusal above is the
# budget's and not the harness's.
out=$(ONEUP_REFRESH_TIMEOUT=5 ONEUP_AUTH_FILE="$authfile" run_engine "$d" --grant-auth 2>&1)
check "the same mocks grant with a whole-number budget"            "@@AUTH@@|on" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: with the passwordless drop-in active, a full run skips the interactive sudo -v"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo v; exit 0; }
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "Nothing to do."; exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
# Drop-in ACTIVE: the scoped `-n` probe succeeds, so the engine must NOT reach the
# interactive `sudo -A … -v`. The mock aborts loudly (exit 99) on that validate. A bare -A
# on a granted call asks nothing, and a passwordless run passes it (ONEUP-0452).
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
[[ " $* " == *" -A "* && " $* " == *" -v "* ]] && { echo "BUG: interactive sudo -A invoked" >&2; exit 99; }
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
chmod +x "$d/sudo"
# "Active" now means active AND covering what this engine issues (ONEUP-0092): the guard
# beside the drop-in is what says so, since the drop-in itself is 0440 and unreadable. A
# drop-in without it is the stale case, which deliberately DOES take the bootstrap — that
# scenario is "a drop-in that doesn't cover this engine authenticates up front" above.
run_engine "$d" --emit-guard > "$d/oneup-download-guard"
chmod +x "$d/oneup-download-guard"      # the grant installs it 0755, and the run executes it
out=$(run_engine "$d" --steps=system,cache)
check        "drop-in active: the run goes through" "@@DONE@@|ok" "$out"
check_absent "drop-in active: no interactive sudo -A -v" "BUG: interactive sudo -A invoked" "$out"

# Drop-in ABSENT: the scoped `-n` probe fails, so the engine still performs the ONE
# interactive validate exactly as today (marker printed by the mock when `-A` is seen).
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
nonint=false; interactive=false
for a in "$@"; do [[ "$a" == "-n" ]] && nonint=true; [[ "$a" == "-A" ]] && interactive=true; done
$nonint && exit 1                         # scoped probe fails -> drop-in absent
# Later root calls carry -A too; only the validate carries -v as well (ONEUP-0623).
$interactive && [[ " $* " == *" -v "* ]] && echo "INTERACTIVE_VALIDATE_RAN"
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
chmod +x "$d/sudo"
out=$(run_engine "$d" --steps=system,cache)
check "drop-in absent: still performs the interactive validate" "INTERACTIVE_VALIDATE_RAN" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a FAILED firmware update is reported as fail, not success, and does NOT reboot"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in *needs-rebooting*) exit 0 ;; *) exit 0 ;; esac
EOF
cat > "$d/fwupdmgr" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  refresh)     exit 0 ;;
  get-updates) exit 0 ;;   # updates ARE available...
  update)      exit 1 ;;   # ...but the flash fails (device unplugged / ESP unmounted)
  *)           exit 0 ;;
esac
EOF
chmod +x "$d/zypper" "$d/fwupdmgr"
out=$(run_engine "$d" --steps=firmware)
check        "firmware failure marked fail"     "@@STEP_END@@|firmware|fail" "$out"
check        "a failed flash gives a hint (ONEUP-0338)" "@@HINT@@|firmware-failed" "$out"
check        "no reboot after firmware failure" "@@REBOOT@@|no"  "$out"
check_absent "no false reboot on fw failure"    "@@REBOOT@@|yes" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a SUCCESSFUL firmware update advises a reboot"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in *needs-rebooting*) exit 0 ;; *) exit 0 ;; esac
EOF
cat > "$d/fwupdmgr" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  refresh)     exit 0 ;;
  get-updates) exit 0 ;;
  update)      exit 0 ;;   # flash succeeds
  *)           exit 0 ;;
esac
EOF
chmod +x "$d/zypper" "$d/fwupdmgr"
out=$(run_engine "$d" --steps=firmware)
check "firmware success marked ok"    "@@STEP_END@@|firmware|ok" "$out"
check "reboot advised after firmware" "@@REBOOT@@|yes" "$out"
# The standalone half of the reason (ONEUP-0072 §4.1): a firmware-only reboot.
check "firmware-only reboot is the standalone reason" "@@REBOOT@@|yes|firmware-updated" "$out"
check_codes "INV-1 REBOOT standalone is a member" REBOOT "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a failed early step still lets a later step run; the run ends in errors"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "Retrieving: kernel-default-7.1.6-1.1.x86_64 (Main Repository (OSS)) (1/9), 194.2 MiB"
                     echo "Download (curl) error - could not resolve host"; exit 1 ;;
  *needs-rebooting*) exit 0 ;;
  *clean*)           exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system,cache)
check "system step failed"         "@@STEP_END@@|system|fail" "$out"
# The step is still REACHED — that is what continue-on-failure means — but it now
# declines to clean, because a failed system step usually failed mid-download and
# the cache holds what the retry needs (ONEUP-0087).
check "cache step still ran after" "@@STEP_END@@|cache|skip"  "$out"
check "and says why it kept them"  "retrying the update"      "$out"
check "run reports errors overall" "@@DONE@@|errors"          "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a system step that failed before downloading lets the cache clean (ONEUP-0228)"
# The kept-cache rule above is for a failure part-way through the download. A failure
# in dependency solving downloads nothing, so there is nothing to keep, and claiming to
# have kept "the already-downloaded packages" is false. The user's rule (2026-10-02):
# clean as normal and say nothing about keeping.
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "Problem: 1: the installed foo-1.0 requires 'libbar.so.1()(64bit)', but this requirement cannot be provided"; exit 4 ;;
  *needs-rebooting*) exit 0 ;;
  *clean*)           exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system,cache)
check        "system step failed"            "@@STEP_END@@|system|fail" "$out"
check        "the cache is cleaned as normal" "@@STEP_END@@|cache|ok"    "$out"
check_absent "no claim to have kept downloads" "retrying the update"    "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a non-English locale still detects an up-to-date system (LC_ALL pinned)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    # Real zypper translates this line; the engine must pin LC_ALL=C so parsing stays reliable.
    if [[ "$LC_ALL" == "C" ]]; then echo "Nothing to do."; else echo "Nichts zu tun."; fi
    exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(LC_ALL=de_DE.UTF-8 LANG=de_DE.UTF-8 run_engine "$d" --steps=system)
check        "up-to-date detected under non-English locale" "@@STEP_END@@|system|ok|up-to-date" "$out"
check_absent "no false 'packages updated' claim"            "@@STEP_END@@|system|ok|updated"   "$out"
check_absent "nor a false install count"                   "@@STEP_END@@|system|ok|installed" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: empty or unknown --steps is rejected, not silently reported as a clean run"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
# Assert the exact exit 2, not merely "non-zero": a bare `set -u` abort exits 1
# before the guard runs, which still passes a -ne 0 check but suppresses the
# helpful message. Pin exit == 2 AND the message so that regression is caught.
out_empty=$(run_engine "$d" --steps=      2>&1); rc_empty=$?
out_bogus=$(run_engine "$d" --steps=bogus 2>&1); rc_bogus=$?
check_eq "empty --steps exits 2" "2" "$rc_empty"
check_eq "unknown --steps exits 2" "2" "$rc_bogus"
check "empty --steps explains the rejection"   "No valid update steps selected" "$out_empty"
check "unknown --steps explains the rejection" "No valid update steps selected" "$out_bogus"
check_absent "no @@DONE@@|ok on an empty step set" "@@DONE@@|ok" "$out_bogus"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: needs-rebooting returning a NON-102 non-zero (e.g. lock held) does NOT advise reboot"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "3 packages to upgrade."; exit 0 ;;
  *needs-rebooting*) exit 7 ;;   # a different failure (e.g. lock held), NOT 102
  *ps\ -sss*|*"ps -sss"*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "no reboot on non-102 needs-rebooting" "@@REBOOT@@|no"  "$out"
check_absent "no false reboot=yes on non-102"       "@@REBOOT@@|yes" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0401: the removal is by bare name, and `zypper remove <name>` takes every
# installed version. One old multiversion kernel listed as unneeded would remove all of
# them, the running one included. rpm, mocked, says kernel-default has two versions.
echo "TEST: a package installed in more than one version is never removed by name"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *packages*--unneeded*) printf 'S|Repo|Name|Ver|Arch\n-+-+-+-+-\ni|r|kernel-default|7.3.1|x\ni|r|foo|1|x\n'; exit 0 ;;
  *packages*--orphaned*) exit 0 ;;
  *remove*)              echo "\$*" >> "$d/removed"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
cat > "$d/rpm" <<'EOF'
#!/usr/bin/env bash
for a in "$@"; do
  case "$a" in
    kernel-default) printf 'kernel-default\nkernel-default\n' ;;
    foo)            echo foo ;;
  esac
done
EOF
chmod +x "$d/zypper" "$d/rpm"
out=$(run_engine "$d" --steps=orphans)
removed=$(cat "$d/removed" 2>/dev/null)
check        "the single-version package is removed"   "foo" "$removed"
check_absent "the multiversion one is not"             "kernel-default" "$removed"
check        "and the log says why it was kept"        "Kept kernel-default" "$out"
rm -rf "$d"

# ONEUP-0420: the check above discarded rpm's exit status, so a query that failed (a
# locked rpm database) printed nothing, every name read as single-version, and the bare-
# name removal went ahead — the harm the check exists to stop. It must fail closed.
echo "TEST: a failed multiversion check removes nothing (ONEUP-0420)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *packages*--unneeded*) printf 'S|Repo|Name|Ver|Arch\n-+-+-+-+-\ni|r|kernel-default|7.3.1|x\ni|r|foo|1|x\n'; exit 0 ;;
  *packages*--orphaned*) exit 0 ;;
  *remove*)              echo "\$*" >> "$d/removed"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
printf '#!/usr/bin/env bash\necho "error: cannot open Packages database" >&2\nexit 1\n' > "$d/rpm"
chmod +x "$d/zypper" "$d/rpm"
out=$(run_engine "$d" --steps=orphans)
check_eq     "nothing is removed"                      "" "$(cat "$d/removed" 2>/dev/null)"
check        "the step fails rather than claiming a clean-up" \
             "@@STEP_END@@|orphans|fail|" "$out"
check        "and the window is told why"              "@@HINT@@|orphans-versions-unknown" "$out"
rm -rf "$d"

# ONEUP-0420: a table with rows but no `---+` line under its heading is a layout this
# parser does not know. Reading it as "no rows" told the user nothing needed removing.
echo "TEST: a zypper table without its heading rule is unreadable, not empty (ONEUP-0420)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *packages*--unneeded*) printf 'S|Repo|Name|Ver|Arch\ni|r|foo|1|x\n'; exit 0 ;;
  *packages*--orphaned*) exit 0 ;;
  *remove*)              echo "\$*" >> "$d/removed"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=orphans)
check_eq     "nothing is removed"                      "" "$(cat "$d/removed" 2>/dev/null)"
check_absent "it does not say there was nothing to remove" "nothing to remove" "$out"
check        "the window is told the list was unreadable" "@@HINT@@|orphans-unreadable" "$out"
rm -rf "$d"

echo "TEST: orphans step removes unneeded packages and reports the count"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *packages*--unneeded*) printf 'S|Repo|Name|Ver|Arch\n-+-+-+-+-\ni|r|foo|1|x\ni|r|bar|1|x\n'; exit 0 ;;
  *packages*--orphaned*) exit 0 ;;
  *remove*)              exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=orphans)
check "orphan autoremove reports count" "@@STEP_END@@|orphans|ok|removed|2" "$out"
# ONEUP-0296: the closing summary names the removals beside Flatpak and firmware.
check "the summary says how many leftovers were removed" \
      "Leftover packages: 2 removed." "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0226. zypper prints two progress lines on stdout BEFORE its table, so skipping
# two lines landed on the heading row and the step tried to remove a package called
# "Name" — seen in a real run's log on 2026-10-02, where the removal was then marked
# failed although the real package had gone. The mocks above print the heading as
# line 1, which is why nothing caught it; this one replays zypper's real output, and
# its `remove` refuses "Name" the way the real one does.
echo "TEST: the orphans step reads zypper's real table, progress lines and all (ONEUP-0226)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
table() {
  printf 'Loading repository data...\nReading installed packages...\n'
  printf 'S  | Repository | Name   | Version | Arch\n'
  printf -- '---+------------+--------+---------+-------\n'
  printf 'i  | %-10s | %-6s | 1.0-1.1 | x86_64\n' "$1" "$2"
}
case "$*" in
  *packages*--unneeded*) table repo-oss libfoo; exit 0 ;;
  *packages*--orphaned*) table @System libbar; exit 0 ;;
  *remove*)
    if [[ " $* " == *" Name "* ]]; then echo "'Name' not found in package names."; exit 104; fi
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=orphans)
check "only the real package is removed" \
      "@@STEP_END@@|orphans|ok|removed|1" "$out"
check "the no-repository count leaves out the heading" \
      "Note: 1 package(s) have no active repository" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0367. `remove --clean-deps` takes the listed packages' own dependencies too:
# on the host on 2026-11-04 the step listed 17 and zypper removed 48, but the badge
# said 17. The count is read from zypper's "( N/M)" counter, never its verb, because
# the removal runs in the user's locale — so the last line here is not English.
echo "TEST: the orphans step counts every package zypper removed (ONEUP-0367)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *packages*--unneeded*) printf 'S|Repo|Name|Ver|Arch\n-+-+-+-+-\ni|r|foo|1|x\ni|r|bar|1|x\n'; exit 0 ;;
  *packages*--orphaned*) exit 0 ;;
  *remove*)
    printf '3 packages to remove.\n'
    printf '(1/3) Removing: foo-1-1.x86_64 [...done]\n'
    printf '(2/3) Removing: bar-1-1.x86_64 [...done]\n'
    printf '(3/3) Entfernen: libbar1-1-1.x86_64 [...fertig]\n'
    exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=orphans)
check "the badge counts the dependencies zypper took too" \
      "@@STEP_END@@|orphans|ok|removed|3" "$out"
check "and so does the summary" "Leftover packages: 3 removed." "$out"
# ONEUP-0366: the same counter drives the step's progress, opened before zypper prints.
check_eq "the removal reports each package as it goes" \
         "0|0|remove 1|3|remove 2|3|remove 3|3|remove" \
         "$(progress_fields orphans "$out")"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a FAILED orphan removal is marked fail, not success (it deletes packages)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *packages*--unneeded*) printf 'S|Repo|Name|Ver|Arch\n-+-+-+-+-\ni|r|foo|1|x\n'; exit 0 ;;
  *packages*--orphaned*) exit 0 ;;
  *remove*)              echo "removal failed"; exit 1 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=orphans)
check "failed orphan removal marked fail" "@@STEP_END@@|orphans|fail" "$out"
check "a failed removal gives a hint (ONEUP-0338)" "@@HINT@@|orphans-remove-failed" "$out"
rm -rf "$d"

echo "TEST: every failed step gives a hint the window has a sentence for (ONEUP-0338)"
# testing.md §5 item 2 says a failed step emits a hint. Every "fail" end_step in
# the engine's steps follows one within three lines, or the window has no sentence for it.
out=$(python3 - "$REPO_ROOT" <<'PY'
import re, sys
seen = 0
for name in ("steps", "transaction"):
    lines = open(f"{sys.argv[1]}/oneup/engine/{name}.py", encoding="utf-8").read().split("\n")
    for i, line in enumerate(lines):
        if re.search(r'end_step\([^,()]+, "fail"', line):
            seen += 1
            if "hint(" not in "".join(lines[max(i - 3, 0):i]):
                print("no hint before line", i + 1, "of", name, line.strip())
print("fail calls seen:", seen)
PY
)
check_re     "the scan found the fail calls it judges" 'fail calls seen: [1-9]' "$out"
check_absent "every failed step is preceded by a hint (ONEUP-0338)" "no hint before" "$out"
out=$(python3 - "$REPO_ROOT" <<'PY'
import ast, sys
codes = [n.args[0].value for name in ("steps", "transaction")
         for n in ast.walk(ast.parse(open(f"{sys.argv[1]}/oneup/engine/{name}.py", encoding="utf-8").read()))
         if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
         and n.func.attr == "hint" and n.args and isinstance(n.args[0], ast.Constant)]
text = open(sys.argv[1] + "/oneup/gui/markers.py", encoding="utf-8").read()
print("codes found:", len(codes))
print("missing:", [c for c in codes if f'"{c}"' not in text])
PY
)
# No codes found would also report none missing (ONEUP-0623).
check_re "the scan found the hint codes it judges" 'codes found: [1-9]' "$out"
check "the window has a sentence for each of those hints (ONEUP-0338)" "missing: []" "$out"

echo "TEST: a leftover-package list zypper could not produce is not 'nothing to remove'"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  # Not exit 7: the engine waits and retries that as a lock.
  *packages*--unneeded*) echo "Can't open the package database."; exit 1 ;;
  *packages*--orphaned*) exit 0 ;;
  *remove*)              echo "REMOVE-RAN"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=orphans)
check        "an unreadable leftover list fails the step"     "@@STEP_END@@|orphans|fail" "$out"
check_absent "and never claims there was nothing to remove"   "nothing to remove" "$out"
check_absent "and removes nothing"                            "REMOVE-RAN" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0078. zypper refreshes any stale repository before it will answer a
# `packages` query, and this step captures those queries — so with the system
# step deselected the fetch was both invisible (its output went to a variable,
# not the log pane) and unbounded (outside refresh_repos' per-source budget).
# That is the ONEUP-0048 failure in the one step that fix never reached, and it
# is what the user saw: 1m41s on this step, ~81s of it one source, silent.
echo "TEST: the leftover-packages step refreshes under the guard, named and bounded"
d=$(mktemp -d); setup_common "$d"
# Unquoted heredoc: $d is substituted now, so the mock can leave its witness at a
# known absolute path. It cannot report by printing — the engine CAPTURES these two
# queries, which is the other half of the bug, so anything echoed here would vanish
# into a shell variable and the assertion could never fail.
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
# The packages cases come FIRST: their command line now contains "--no-refresh",
# so a bare *refresh* pattern above them would swallow the query itself.
case "\$*" in
  *packages*--unneeded*|*packages*--orphaned*)
    # A query left free to fetch its own metadata is the bug back again.
    [[ "\$*" == *--no-refresh* ]] || touch "$d/unguarded-query"
    exit 0 ;;
  *lr*)
    echo " 1 | oss   | Main OSS | Yes | (r ) Yes | Yes"
    echo " 2 | games | Games    | Yes | (r ) Yes | Yes"
    exit 0 ;;
  *refresh*games*) sleep 30 ;;      # the stalled mirror, as in the system step
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(ONEUP_REFRESH_TIMEOUT=1 run_engine "$d" --steps=orphans 2>&1)
check    "the source being fetched is named" "@@REFRESH@@|1|2|oss"     "$out"
check    "a crawling mirror is given up on"  "Gave up on 'games'"      "$out"
check    "and the step still finishes"       "@@STEP_END@@|orphans|ok" "$out"
check_eq "neither query fetches its own metadata" "guarded" \
         "$([[ -e "$d/unguarded-query" ]] && echo UNGUARDED || echo guarded)"
rm -rf "$d"

# ---------------------------------------------------------------------------
# The guard above must not cost a second full refresh on the ordinary run where
# the system step already did one — that would turn a fix for a slow step into
# a slower one (ONEUP-0078).
echo "TEST: a run that already refreshed does not refresh a second time"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *packages*)     exit 0 ;;
  *lr*)           echo " 1 | oss | Main OSS | Yes | (r ) Yes | Yes"; exit 0 ;;
  *dup*|*update*) echo "Nothing to do."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system,orphans 2>&1)
check_eq "the sources are fetched once for the whole run" "1" \
         "$(grep -cF -- '@@REFRESH@@|1|1|oss' <<<"$out")"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: flatpak reports how many apps were updated"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)                      printf 'flathub\t\n'; exit 0 ;;             # one per scope
  *remote-ls*--updates*--user*)   printf 'org.x.App\norg.y.App\n'; exit 0 ;;  # 2 user
  *remote-ls*--updates*--system*) printf 'org.z.App\n'; exit 0 ;;             # 1 system
  *) exit 0 ;;                                                                # update/uninstall
esac
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --steps=flatpak)
check "flatpak reports updated count" "@@STEP_END@@|flatpak|ok|installed|3" "$out"
rm -rf "$d"

# ONEUP-0239 INV-19 (ONEUP-0336): each Flatpak pass is named, with one marker per count.
# Flatpak repeats "Updating n/m…" at each percentage step (measured in the 2026-10-23
# run log); a repeat sends nothing, and the unused pass sends no count at all.
echo "TEST: the Flatpak step names each pass and its count (ONEUP-0336)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)                      printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*--updates*--user*)   printf 'org.x.App\n'; exit 0 ;;
  *remote-ls*--updates*--system*) printf 'org.z.App\n'; exit 0 ;;
  *update*--user*)   printf 'Updating 1/2…\nUpdating 1/2… ▍   2%%  322 bytes/s\nUpdating 2/2…\n'; exit 0 ;;
  *update*--system*) printf 'Updating 1/1…\n'; exit 0 ;;
  *uninstall*)       printf 'Uninstalling 1/1…\n'; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --steps=flatpak)
check_eq "the passes and counts arrive in order, once each" \
         "0|0|user 1|2|user 2|2|user 0|0|system 1|1|system 0|0|unused" \
         "$(progress_fields flatpak "$out")"
rm -rf "$d"

# ONEUP-0465: a Flatpak's size is Flatpak's upper bound, read before the update from
# remote-ls's download-size column (tab-separated; a NO-BREAK SPACE before the unit, and
# the version may be empty). It rides on the queued line, 0 where the remote gave none.
# The passes carry no bytes, though Flatpak's table prints sizes and percentages: an
# estimate from them credited each finished ref its whole bound (user run, 2026-12-03).
echo "TEST: a Flatpak app's bound rides on its queued line, and no pass sends bytes (ONEUP-0465)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
row() { printf ' %s.\t   \t%s\tstable\tu\tflathub\t< %s\n' "$1" "$2" "$3"; }
case "$*" in
  *remotes*)                      printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*--updates*--user*)   printf 'org.x.App\t1\t3.0\xc2\xa0MB\norg.x.Runtime\t\t8.0\xc2\xa0MB\n'; exit 0 ;;
  *remote-ls*--updates*--system*) printf 'org.z.App\t3\t\n'; exit 0 ;;
  *update*--user*)
    printf '\n'; row 1 org.x.App.Locale $'1.0\xc2\xa0MB'; row 2 org.x.App $'3.0\xc2\xa0MB (partial)'; printf '\n'
    printf 'Updating 1/2…\nUpdating 1/2… ██   50%%  1 MB/s\nUpdating 1/2… ██   50%%\n'
    printf 'Updating 2/2… ▍   10%%\n'; exit 0 ;;
  *update*--system*) printf 'Updating 1/1…\n'; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --steps=flatpak)
check_eq "each queued app carries its bound, 0 where the remote gave none" \
         "org.x.App|1|3000000||flathub org.x.Runtime||8000000||flathub org.z.App|3|0||flathub" \
         "$(grep -F '@@PKG@@|flatpak|queued|' <<<"$out" | sed 's/^@@PKG@@|flatpak|queued|//' | xargs)"
check_eq "each count is sent once, with no bytes" \
         "0|0|user 1|2|user 2|2|user 0|0|system 1|1|system 0|0|unused" \
         "$(progress_fields flatpak "$out")"
rm -rf "$d"

# ONEUP-0364: Flatpak numbers its refs in a table before updating, then prints
# "Updating N/M…" as ref N starts — so each listed app can be named as it goes.
# The table's layout is the host's, 2026-11-04: tab-separated, the second column
# blank. A ref nobody listed (a .Locale) names no app; installed still waits for the
# pass's exit status (ONEUP-0259 INV-12), so the failed system pass installs nothing.
echo "TEST: each Flatpak app moves through the update as Flatpak reaches it (ONEUP-0364)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
row() { printf ' %s.\t   \t%s\tstable\tu\tflathub\t< 1.0 MB\n' "$1" "$2"; }
case "$*" in
  *remotes*)                      printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*--updates*--user*)   printf 'org.x.App\t1\norg.y.App\t2\n'; exit 0 ;;
  *remote-ls*--updates*--system*) printf 'org.z.App\t3\n'; exit 0 ;;
  *update*--user*)
    printf '\n\n'; row 1 org.x.App; row 2 org.x.App.Locale; row 3 org.y.App; printf '\n\n'
    printf 'Updating 1/3…\nUpdating 1/3… ▍   2%%\nUpdating 2/3…\nUpdating 3/3…\n'; exit 0 ;;
  *update*--system*)
    printf '\n\n'; row 1 org.z.App; printf '\n\nUpdating 1/1…\n'; exit 1 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --steps=flatpak)
check_eq "each listed app is named as it starts, and installed when its pass succeeds" \
         "downloading|org.x.App|1|0 downloaded|org.x.App|1 downloading|org.y.App|2|0 downloaded|org.y.App|2 installed|org.x.App|1 installed|org.y.App|2 downloading|org.z.App|3|0 downloaded|org.z.App|3" \
         "$(grep -F '@@PKG@@|flatpak|' <<<"$out" | grep -v '|queued|' | sed 's/^@@PKG@@|flatpak|//' | xargs)"
rm -rf "$d"

# ONEUP-0259 INV-12: an app is installed only when the update of EVERY scope that
# listed it succeeded. One app in each scope, one in both; the system update fails.
echo "TEST: a flatpak app is installed only when every scope that listed it updated"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)                      printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*--updates*--user*)   printf 'org.user.Only\t1\norg.both.App\t2\n'; exit 0 ;;
  *remote-ls*--updates*--system*) printf 'org.system.Only\t3\norg.both.App\t2\n'; exit 0 ;;
  *update*--system*)              exit 1 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --steps=flatpak)
check        "each app is listed once, with its remote" "@@PKG@@|flatpak|queued|org.both.App|2|0||flathub" "$out"
check        "the failed system update fails the step"  "@@STEP_END@@|flatpak|fail" "$out"
check        "a failed flatpak update gives a hint (ONEUP-0338)" "@@HINT@@|flatpak-failed" "$out"
check        "a user-only app is installed"             "@@PKG@@|flatpak|installed|org.user.Only|1" "$out"
check_absent "a system-only app is not"                 "@@PKG@@|flatpak|installed|org.system.Only" "$out"
check_absent "an app in both scopes is not"             "@@PKG@@|flatpak|installed|org.both.App" "$out"
rm -rf "$d"

echo "TEST: a run that updated only Flatpak apps does not say nothing was needed (ONEUP-0277)"
d=$(mktemp -d); setup_common "$d"
# Measured 2026-10-14: 4 Flatpak updates installed, no system ones, and the run told the
# user it was "already up to date". The summary and notification looked only at system
# packages and firmware.
write_idle_zypper "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)                      printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*--updates*--user*)   printf 'org.x.App\norg.y.App\n'; exit 0 ;;
  *remote-ls*--updates*--system*) printf 'org.z.App\n'; exit 0 ;;
  *) exit 0 ;;
esac
EOF
cat > "$d/notify-send" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "$d/notify.log"
EOF
chmod +x "$d/zypper" "$d/flatpak" "$d/notify-send"
out=$(run_engine "$d" --steps=system,flatpak --notify)
check        "the summary names the Flatpak updates"   "Flatpak: 3 app(s) updated." "$out"
check        "the notification says updates landed"    "Update complete" "$(cat "$d/notify.log" 2>/dev/null)"
check_absent "the notification does not say none were needed" "No updates were needed" \
             "$(cat "$d/notify.log" 2>/dev/null)"
rm -rf "$d"

# ---------------------------------------------------------------------------
# The run counts the way the check does — remote by remote (ONEUP-0146). Asked with no
# remote named, `remote-ls --updates` abandons the whole listing when any one remote
# can't be summarised, so the step said "up to date" right after updating an app. The
# mock models that: the bulk query fails, the per-remote one for flathub answers.
echo "TEST: the flatpak run counts updates even when one remote is unreadable"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  remotes)
    [[ "$*" == *--user* ]] && printf 'flathub\t\nbroken-origin\tno-enumerate,no-gpg-verify\n'
    exit 0 ;;
  remote-ls)
    if [[ "$*" == *flathub* ]]; then printf 'com.discordapp.Discord\t1.0.150\n'; exit 0; fi
    echo "error: Unable to load summary from remote broken-origin" >&2; exit 1 ;;
esac
exit 0                                                                        # update/uninstall
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --steps=flatpak)
check "the working remote's update is counted" \
      "@@STEP_END@@|flatpak|ok|installed|1" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: flatpak with nothing to update reports 'up to date'"
d=$(mktemp -d); setup_common "$d"   # its flatpak mock prints nothing -> 0 updates
out=$(run_engine "$d" --steps=flatpak)
check "flatpak up to date when no updates" "@@STEP_END@@|flatpak|ok|up-to-date" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0070 / ONEUP-0054 INV-9: a step whose tool is absent is skipped CLEANLY, never
# errored. The engine guards the Flatpak and firmware steps with `command -v`, and both
# CLAUDE.md and the spec state the rule — but no scenario had ever arranged an absent tool,
# so the branch had run in neither engine. It is also the branch a real user without Flatpak
# takes on every single run.
#
# Deleting the two mocks is not enough: run_engine puts the mock dir FIRST on the real PATH,
# so `command -v flatpak` would then find the developer's own. The scenario supplies a PATH
# of its own — the mock dir, then a directory of symlinks to everything on the real PATH
# except those two — and asserts the hiding actually worked before trusting the result.
echo "TEST: a step whose tool is absent is skipped, not failed (ONEUP-0070, INV-9)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *needs-rebooting*) exit 0 ;;
  *dup*|*update*)    echo "Nothing to do."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
# One `ln` per PATH entry rather than one per file. Earlier entries win, so the farm keeps
# the real PATH's precedence; collisions from later dirs fail harmlessly.
mkdir -p "$d/sysbin"
IFS=: read -r -a _pdirs <<<"$PATH"
for _pd in "${_pdirs[@]}"; do
    [[ -d "$_pd" ]] || continue
    ln -s -t "$d/sysbin" "$_pd"/* 2>/dev/null
done
rm -f "$d/sysbin/flatpak" "$d/sysbin/fwupdmgr"
rm -f "$d/flatpak" "$d/fwupdmgr"
_path_before="$PATH"
# shellcheck disable=SC2123  # Replacing PATH is the point: hiding the two tools from the
# engine's own `command -v` lookup is what this scenario tests. Restored on both arms below.
PATH="$d/sysbin"
# Prove the hiding worked. Without this, a farm that quietly kept the real binary would
# report a skip that never happened, and the scenario would pass for the wrong reason.
if command -v flatpak >/dev/null 2>&1 || command -v fwupdmgr >/dev/null 2>&1; then
    PATH="$_path_before"
    unjudged "could not hide flatpak/fwupdmgr from the engine's PATH" \
        "both tools are genuinely absent from the engine's PATH" \
        "an absent flatpak is SKIPPED" \
        "an absent fwupdmgr is SKIPPED" \
        "neither absence is an error"
else
    echo "  ok   - both tools are genuinely absent from the engine's PATH"; PASS=$((PASS+1))
    out=$(run_engine "$d" --steps=flatpak,firmware,cache)
    PATH="$_path_before"
    check "an absent flatpak is SKIPPED"           "@@STEP_END@@|flatpak|skip"  "$out"
    check "an absent fwupdmgr is SKIPPED"          "@@STEP_END@@|firmware|skip" "$out"
    check_absent "neither absence is an error"     "@@DONE@@|errors"            "$out"
fi
rm -rf "$d"

echo "TEST: --check performs NO privileged auth (never invokes sudo)"
d=$(mktemp -d); setup_common "$d"
# A sudo mock that fails loudly if called at all: --check must be root-free.
cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
# Recorded in a file too: the engine may keep a root call's output to itself.
echo "$*" >> "${0%/*}/sudo-called"
echo "BUG: sudo invoked during --check" >&2
exit 99
EOF
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *list-updates* ]] && { printf '<stream><update-list><update name="a" edition="2" edition-old="1" arch="x86_64" kind="package"><source alias="r"/></update></update-list></stream>\n'; exit 0; }
exit 0
EOF
chmod +x "$d/sudo" "$d/zypper"
out=$(run_engine "$d" --check --steps=system,orphans,cache)
check        "the check ran and counted the update" "@@CHECK@@|system|1|" "$out"
check_eq     "check mode runs sudo not at all" "" "$(cat "$d/sudo-called" 2>/dev/null)"
check_absent "check mode never calls sudo"   "BUG: sudo invoked" "$out"
check_absent "check mode records no auth fail" "Authentication failed" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a run leaves no process behind when it ends"
d=$(mktemp -d); setup_common "$d"
# A dup that takes ~1s so the keep-alive is between refreshes when the run finishes and
# cleanup fires. Any process carrying this scenario's sandbox environment after the run is
# one cleanup failed to reap (survivors_of, mock-env.sh).
printf '#!/usr/bin/env bash\ncase "$*" in *refresh*) exit 0;; *dup*|*update*) sleep 1; exit 0;; *) exit 0;; esac\n' > "$d/zypper"
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
# An engine that died at start leaves nothing behind either (ONEUP-0623).
check "the run that must leave nothing did run" "@@DONE@@|ok" "$out"
leaked=$(survivors_of "$d")
if [[ -z "$leaked" ]]; then
    echo "  ok   - nothing survives the run"; PASS=$((PASS+1))
else
    echo "  FAIL - processes survived the run: $leaked"; FAIL=$((FAIL+1))
    echo "$leaked" | xargs -r kill 2>/dev/null
fi
rm -rf "$d"

echo "TEST: a non-numeric keep-alive interval falls back to the default, never busy-spins (ONEUP-0175)"
# The interval feeds `sleep`, which fails at once on `abc`, so an unchecked value turned the
# keep-alive into a tight loop of `sudo -n -v` for the whole run. Checked where it is read,
# the loop validates once and sleeps. `0` passed the check and busy-spun the same way
# (ONEUP-0419), in both engines. Only the commit takes time: a second is long enough for a
# spin to log far more than three.
for eng in python bash; do
  for bad in abc 0; do
    d=$(mktemp -d); setup_common "$d"
    cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *--download-only*|*--dry-run*|*list-updates*) exit 0 ;;
  *dup*|*update*) sleep 1; exit 0 ;;
  *) exit 0 ;;
esac
EOF
    wrap_sudo "$d" <<'EOF'
[[ "$*" == "-n -v" ]] && echo x >> "${0%/*}/keepalive.log"
EOF
    chmod +x "$d/zypper"
    : > "$d/keepalive.log"
    if [[ $eng == bash ]]; then
        ONEUP_KEEPALIVE_SECONDS="$bad" run_bash_engine "$d" --steps=system >/dev/null 2>&1
    else
        ONEUP_KEEPALIVE_SECONDS="$bad" run_engine "$d" --steps=system >/dev/null 2>&1
    fi
    n=$(wc -l < "$d/keepalive.log")
    if (( n >= 1 && n <= 3 )); then
        echo "  ok   - $eng, '$bad': the keep-alive validated $n time(s) in the run"
        PASS=$((PASS+1))
    else
        echo "  FAIL - $eng, '$bad': the keep-alive validated $n times in the run (want 1-3)"
        FAIL=$((FAIL+1))
    fi
    rm -rf "$d"
  done
done

# ---------------------------------------------------------------------------
# ONEUP-0231: launched from a terminal, sudo keys the cached credential to that
# terminal's session. A keep-alive started in a NEW session (setsid) has no terminal,
# so its `sudo -n -v` refreshes a different record, the terminal's one expires after
# five minutes, and the next password-needing call prompts unseen in the terminal.
# Measured on a real run from Konsole. So the keep-alive must stay in the engine's
# session and terminal. `script` gives the engine a controlling terminal, as Konsole did;
# the mock sudo records the session, terminal and group of every call.
echo "TEST: the keep-alive shares the engine's terminal session"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\ncase "$*" in *refresh*) exit 0;; *dup*|*update*) sleep 1; exit 0;; *) exit 0;; esac\n' > "$d/zypper"
wrap_sudo "$d" <<'EOF'
read -r sid tty pgid < <(ps -o sid=,tty=,pgid= -p $$)
printf '%s|%s|%s|%s\n' "$*" "$sid" "$tty" "$pgid" >> "${0%/*}/sudo-calls.log"
EOF
chmod +x "$d/zypper"
saved_cmd=("${ENGINE_CMD[@]}")
write_in_tty "$d"
ENGINE_CMD=("$d/in-tty" "${saved_cmd[@]}")
run_engine "$d" --steps=system >/dev/null 2>&1 </dev/null
ENGINE_CMD=("${saved_cmd[@]}")
calls=$(cat "$d/sudo-calls.log" 2>/dev/null)
validate=$(grep -- '-v|' <<<"$calls" | grep -v '^-n -v|' | head -n1)     # the engine asks
refresh=$(grep -m1 '^-n -v|' <<<"$calls" || true)                       # the keep-alive asks
IFS="|" read -r _ eng_sid eng_tty _ <<<"$validate"
IFS="|" read -r _ ka_sid ka_tty _ <<<"$refresh"
if [[ -z "$validate" || -z "$refresh" || "$eng_tty" == "?" ]]; then
    echo "  FAIL - setup: no terminal, or no validate/keep-alive call recorded"; FAIL=$((FAIL+1))
    printf '%s\n' "$calls" | sed 's/^/         /'
elif [[ "$ka_sid" == "$eng_sid" && "$ka_tty" == "$eng_tty" ]]; then
    echo "  ok   - the keep-alive refreshes the engine's terminal credential"; PASS=$((PASS+1))
else
    echo "  FAIL - keep-alive in session $ka_sid on $ka_tty, engine in $eng_sid on $eng_tty"
    FAIL=$((FAIL+1))
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0392: with no terminal — the window's QProcess — sudo keys the cached credential
# to the PARENT pid of each sudo. The keep-alive ran `sudo -n -v` from a child process,
# so its refresh renewed a record of its own and the engine's expired. Measured in the VM
# 2026-11-11 with timestamp_timeout=1: Run after the size preview failed every root
# command with "a terminal is required". So the refresh must come from the engine itself.
echo "TEST: with no terminal, the keep-alive refreshes the engine's own credential (ONEUP-0392)"
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\ncase "$*" in *refresh*|*--download-only*) exit 0;; *dup*|*update*) sleep 2; exit 0;; *) exit 0;; esac\n' > "$d/zypper"
wrap_sudo "$d" <<'EOF'
printf '%s|%s\n' "$*" "$PPID" >> "${0%/*}/sudo-calls.log"
EOF
chmod +x "$d/zypper"
saved_cmd=("${ENGINE_CMD[@]}")
ENGINE_CMD=(setsid -w env ONEUP_KEEPALIVE_SECONDS=1 "${saved_cmd[@]}")
run_engine "$d" --steps=system >/dev/null 2>&1 </dev/null
ENGINE_CMD=("${saved_cmd[@]}")
calls=$(cat "$d/sudo-calls.log" 2>/dev/null)
eng_ppid=$(grep -- '-v|' <<<"$calls" | grep -v '^-n -v|' | head -n1 | cut -d'|' -f2)
ka_ppids=$(grep '^-n -v|' <<<"$calls" | cut -d'|' -f2 | sort -u)
if [[ -z "$eng_ppid" || -z "$ka_ppids" ]]; then
    echo "  FAIL - setup: no validate or no keep-alive refresh recorded"; FAIL=$((FAIL+1))
    printf '%s\n' "$calls" | sed 's/^/         /'
elif [[ "$ka_ppids" == "$eng_ppid" ]]; then
    echo "  ok   - every keep-alive refresh has the engine as sudo's parent"; PASS=$((PASS+1))
else
    echo "  FAIL - keep-alive refreshes came from pid(s) ${ka_ppids//$'\n'/ }, the engine is $eng_ppid"
    FAIL=$((FAIL+1))
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0360: from an SSH login with no desktop, `sudo -A` starts the password box, the box
# cannot open, and the run always fails. Measured in a VM over `ssh -tt`. With a terminal
# and no display, the validate must ask in the terminal: no -A, the label kept. With a
# display, or with no terminal (the window's QProcess, a timer), it keeps the box.
echo "TEST: with a terminal and no desktop, the password is asked in the terminal"
validate_call() {  # $1 = "tty" or "notty"; the rest are env(1) arguments
    local mode="$1"; shift
    local d; d=$(mktemp -d); setup_common "$d"
    wrap_sudo "$d" <<'EOF'
printf '%s\n' "$*" >> "${0%/*}/sudo-calls.log"
EOF
    write_in_tty "$d"
    local saved=("${ENGINE_CMD[@]}")
    if [[ "$mode" == tty ]]; then
        ENGINE_CMD=("$d/in-tty" env "$@" "${saved[@]}")
    else
        ENGINE_CMD=(setsid -w env "$@" "${saved[@]}")
    fi
    run_engine "$d" --steps=cache >/dev/null 2>&1 </dev/null
    ENGINE_CMD=("${saved[@]}")
    grep -- '-v$' "$d/sudo-calls.log" 2>/dev/null | grep -v '^-n ' | head -n1
    rm -rf "$d"
}
v=$(validate_call tty -u DISPLAY -u WAYLAND_DISPLAY)
# Either engine's label: the Python engine's VALIDATE_PROMPT, or the Bash fallback's.
if [[ -n "$v" && "$v" != *"-A"* && ( "$v" == *"-p OneUp needs the password"*
        || "$v" == *"-p System Updater: authenticate"* ) ]]; then
    echo "  ok   - no desktop: the validate asks in the terminal, labelled"; PASS=$((PASS+1))
else
    echo "  FAIL - no desktop: the validate was '$v'"; FAIL=$((FAIL+1))
fi
v=$(validate_call tty -u WAYLAND_DISPLAY DISPLAY=:99)
check "a desktop seen from the terminal keeps the password box" "-A" "$v"
v=$(validate_call tty -u DISPLAY WAYLAND_DISPLAY=wayland-9)
check "a Wayland desktop with no DISPLAY keeps the password box" "-A" "$v"
v=$(validate_call notty -u DISPLAY -u WAYLAND_DISPLAY)
check "no terminal keeps the password box" "-A" "$v"
unset -f validate_call

# ---------------------------------------------------------------------------
# ONEUP-0041: cleanup's trap cannot run when the engine is SIGKILLed, and the
# keep-alive used to loop forever in that case. Two were found on the reporter's
# machine still validating sudo every 50 seconds, 40 minutes after the runs that
# spawned them had been killed. Since ONEUP-0392 the keep-alive is a thread, which dies
# with the process; this asserts the PROPERTY (INV-7: nothing the engine spawns outlives
# it), so it holds for whichever engine ONEUP_ENGINE_CMD names.
#
# Staged on a held --size run because that path authenticates: hold.state appears only after
# run_size's dry run, which follows sudo_init, so a keep-alive provably exists at that point.
# ONEUP_KEEPALIVE_SECONDS=1 makes it refresh inside a test's patience, so the scenario can
# see it running before the kill.
echo "TEST: nothing the engine spawned survives a SIGKILL (INV-7)"
d=$(mktemp -d); setup_hold_dir "$d" allow
wrap_sudo "$d" <<'EOF'
[[ "$*" == "-n -v" ]] && echo "$PPID" >> "${0%/*}/refreshes.log"
EOF
if ! start_held_engine "$d" ONEUP_KEEPALIVE_SECONDS=1; then
    hold_unstaged "$d" \
        "the engine's keep-alive was refreshing before the kill" \
        "nothing it spawned survived the SIGKILL"
else
    # The keep-alive must be running, or "nothing survived" is true of nothing.
    for _ in $(seq 1 30); do grep -qx "$HELD_PID" "$d/refreshes.log" 2>/dev/null && break; sleep 0.1; done
    if grep -qx "$HELD_PID" "$d/refreshes.log" 2>/dev/null; then
        echo "  ok   - the engine's keep-alive was refreshing before the kill"; PASS=$((PASS+1))
    else
        echo "  FAIL - no keep-alive refresh was seen, so this scenario asserts nothing"; FAIL=$((FAIL+1))
    fi
    kill -9 "$HELD_PID" 2>/dev/null
    wait "$HELD_PID" 2>/dev/null
    # A SIGKILLed engine runs no cleanup, so nothing tidies up on its behalf. Polled: a
    # refresh in flight at the kill finishes in milliseconds; a loop never does.
    for _ in $(seq 1 20); do
        leaked=$(survivors_of "$d"); [[ -z "$leaked" ]] && break; sleep 0.1
    done
    if [[ -z "$leaked" ]]; then
        echo "  ok   - nothing it spawned survived the SIGKILL"; PASS=$((PASS+1))
    else
        echo "  FAIL - processes survived the SIGKILL: $leaked"; FAIL=$((FAIL+1))
        echo "$leaked" | xargs -r kill 2>/dev/null
    fi
fi
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: @@INSTALLED@@ keeps its positional 3-field layout the GUI depends on"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "2 packages to upgrade."; exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
# count | sys_changed(yes/no) | fw_changed(yes/no)
check_re "INSTALLED marker has count|yes-no|yes-no" \
         '@@INSTALLED@@\|[0-9]+\|(yes|no)\|(yes|no)$' "$out"
check_re "TIMING marker emitted with a numeric duration" \
         '@@TIMING@@\|system\|[0-9]+$' "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a duplicate repository URL is named in the @@REPO@@ marker"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *"lr -u"*)         printf '# | Alias | Name | Enabled | GPG | Refresh | URI\n1 | a | A | Yes | Yes | Yes | http://x.example/repo\n2 | b | B | Yes | Yes | Yes | http://x.example/repo\n'; exit 0 ;;
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "Nothing to do."; exit 0 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check "REPO marker names the duplicate URL" \
      "@@REPO@@|warn|duplicate|http://x.example/repo" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a strict run offers the key-import remedy (does NOT import keys on its own)"
d=$(mktemp -d); setup_common "$d"
# A plain run must never pass --gpg-auto-import-keys; if it does, that's the bug
# (silently trusting a new key). The upgrade fails on the rejected signing key.
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *gpg-auto-import-keys*) echo "BUG: imported keys without opt-in" >&2; exit 88 ;;
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "Signature verification failed for repository 'oss' (key expired)"; exit 1 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system,cache)
check_absent "strict run never imports keys unprompted" "BUG: imported keys without opt-in" "$out"
check        "key error fails the system step"          "@@STEP_END@@|system|fail" "$out"
check        "key error offers the one-click remedy"    "@@REMEDY@@|import-keys" "$out"
check        "the hint is the expired-key one"                "@@HINT@@|repo-key-expired" "$out"
check_re     "the terminal hint carries a 'run:' command"     '  Hint: .*run: ' "$out"
# The cache step runs AND cleans: a signature failure stops the system step before any
# download, so there is nothing to keep for a retry (ONEUP-0228). It read cache|skip
# while every system failure kept the cache.
check        "the run continues to later steps after the key failure" "@@STEP_END@@|cache|ok" "$out"
rm -rf "$d"

echo "TEST: a package NAMED gpg2 or keyutils is not a key failure (ONEUP-0276)"
d=$(mktemp -d); setup_common "$d"
# Measured 2026-10-14: a transaction upgrading gpg2 failed for another reason, and the bare
# GPG token matched the package NAME in zypper's own plan, so the run offered "Import
# signing key & retry" on no evidence. The remedy imports keys, a trust decision, so it
# must key on zypper's error wording, never on a word a package name can contain.
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)
      echo "The following 3 packages are going to be upgraded:"
      echo "  gpg2 keyutils libsignature-utils"
      echo "Timeout exceeded when accessing 'http://x.example/repo/gpg2-2.5.24-1.1.x86_64.rpm'."
      exit 8 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check        "the step still fails"                         "@@STEP_END@@|system|fail" "$out"
check_absent "no key-import remedy for a package name"      "@@REMEDY@@|import-keys" "$out"
check_absent "no signing-key hint for a package name"       "signing key" "$out"
check        "the real cause is named instead"              "check your internet connection" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --import-keys imports the signing key and the upgrade then succeeds"
d=$(mktemp -d); setup_common "$d"
export MOCK_KEYDIR="$d"
# `--gpg-auto-import-keys refresh` drops a flag file; the following dup then
# succeeds — modelling a rotated/expired key that the import fixes.
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
keyflag="$MOCK_KEYDIR/keys-imported"
case "$*" in
  *gpg-auto-import-keys*refresh*) : > "$keyflag"; exit 0 ;;
  *refresh*)         exit 0 ;;
  *dup*|*update*)
      if [[ -e "$keyflag" ]]; then echo "3 packages to upgrade."; exit 0
      else echo "Signature verification failed for repository 'oss' (key expired)"; exit 1; fi ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system --import-keys)
check        "--import-keys recovers to a successful step" "@@STEP_END@@|system|ok" "$out"
check_absent "successful import emits no remedy marker"    "@@REMEDY@@" "$out"
unset MOCK_KEYDIR
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --import-keys that still fails does not re-offer the remedy"
d=$(mktemp -d); setup_common "$d"
# Signature failure that importing does NOT clear (key still rejected).
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "Signature verification failed for repository 'oss' (key expired)"; exit 1 ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system --import-keys)
check        "persistent key error still fails the system step" "@@STEP_END@@|system|fail" "$out"
check_absent "no remedy re-offered once keys were already imported" "@@REMEDY@@" "$out"
check        "the hint is the still-rejected one" "@@HINT@@|repo-key-still-rejected" "$out"
check_re     "the terminal hint still carries a copyable 'run:' command" '  Hint: .*run: ' "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo
echo "TEST: a full run fires an end-of-run desktop notification with the outcome"
_notify_case() {  # zypper-dup-output, expected-title, extra-step-mock(optional)
    local dup_out="$1" want="$2"
    local d; d=$(mktemp -d); setup_common "$d"
    cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
[[ "\$1" == "--version" ]] && { echo v; exit 0; }
case "\$*" in
  *refresh*)         exit 0 ;;
  *dup*|*update*)    echo "$dup_out"; exit ${3:-0} ;;
  *needs-rebooting*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
    chmod +x "$d/zypper"
    cat > "$d/notify-send" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "$d/notify.log"
EOF
    chmod +x "$d/notify-send"
    run_engine "$d" --steps=system,cache --notify >/dev/null 2>&1
    check "full run notifies: $want" "$want" "$(cat "$d/notify.log" 2>/dev/null)"
    rm -rf "$d"
}
_notify_case "3 packages to upgrade." "Update complete"
_notify_case "Nothing to do."         "Already up to date"
_notify_case "boom"                   "Update failed" 1

# ---------------------------------------------------------------------------
echo "TEST: --skip-repo disables the named source, upgrades the rest, re-enables on exit"
d=$(mktemp -d); setup_common "$d"
setup_cached_sudo "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *"modifyrepo --disable"*) exit 0 ;;
  *"modifyrepo --enable"*)  exit 0 ;;
  *refresh*)                exit 0 ;;
  *dup*|*update*)           echo "3 packages to upgrade."; exit 0 ;;
  *needs-rebooting*)        exit 0 ;;
  *) exit 0 ;;
esac
EOF
out=$(run_engine "$d" --steps=system --skip-repo=google-chrome)
check        "skip-repo disables the source"        "modifyrepo --disable google-chrome" "$(cat "$d/zypper.log")"
check        "skip-repo emits the REPO_SKIPPED mark" "@@REPO_SKIPPED@@|google-chrome|manual" "$out"
check        "skip-repo upgrade still succeeds"      "@@STEP_END@@|system|ok" "$out"
check        "skipped source re-enabled on exit"     "modifyrepo --enable google-chrome" "$(cat "$d/zypper.log")"
rm -rf "$d"

# ONEUP-0421: the disable's result was ignored, so the "Skip & update the rest" re-run
# updated with the broken source still on, and no line said the skip had not happened.
# ONEUP-0025's failure table: the step fails with a hint rather than pretending success.
echo "TEST: a --skip-repo source that will not switch off fails the step, and says so (ONEUP-0421)"
d=$(mktemp -d); setup_common "$d"
setup_cached_sudo "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *"modifyrepo --disable"*) echo "Cannot write the source's file." >&2; exit 1 ;;
  *dup*|*update*)           echo "3 packages to upgrade."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
out=$(run_engine "$d" --steps=system --skip-repo=google-chrome)
check        "the step fails"                         "@@STEP_END@@|system|fail" "$out"
check        "the window is told which source"        "@@HINT@@|repo-skip-failed|google-chrome" "$out"
check        "the log says the source stayed on"      "Couldn't switch off the 'google-chrome' source" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: an interrupted --skip-repo run still re-enables the source (trap restore)"
d=$(mktemp -d); setup_common "$d"
setup_cached_sudo "$d"
write_term_engine "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  # The engine runs this one itself. The dup below is run by the stop wrapper, so its
  # own parent is not the engine.
  *"modifyrepo --disable"*) echo "$PPID" > "$0.engine"; exit 0 ;;
  *"modifyrepo --enable"*)  exit 0 ;;
  *refresh*)                exit 0 ;;
  *dup*|*update*)           "${0%/*}/term-engine" "$0.engine"; sleep 5; exit 0 ;;   # die mid-upgrade
  *) exit 0 ;;
esac
EOF
run_engine "$d" --steps=system --skip-repo=google-chrome >/dev/null 2>&1
check_eq "the TERM reaches the engine, which ends on it" "143" "$?"
check "interrupted run re-enabled the source" "modifyrepo --enable google-chrome" "$(cat "$d/zypper.log")"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0393: the exit handlers stayed armed while `cleanup` ran, so a second
# signal (a second Ctrl-C, or the window closing) raised inside it and skipped
# every re-enable still owed. The first re-enable here sends that second signal.
echo "TEST: a second signal during cleanup still re-enables every skipped source"
d=$(mktemp -d); setup_common "$d"
write_term_engine "$d"
setup_cached_sudo "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *"modifyrepo --disable"*)      echo "$PPID" > "$0.engine"; exit 0 ;;
  *"modifyrepo --enable first"*) "${0%/*}/term-engine" "$0.engine"; sleep 1; exit 0 ;;
  *dup*|*update*)                 "${0%/*}/term-engine" "$0.engine"; sleep 5; exit 0 ;;
  *) exit 0 ;;
esac
EOF
run_engine "$d" --steps=system --skip-repo=first --skip-repo=second >/dev/null 2>&1
check_eq "the first TERM reaches the engine, which ends on it" "143" "$?"
check "the second source is re-enabled too" "modifyrepo --enable second" "$(cat "$d/zypper.log")"
# Were "second" restored first, the second signal would arrive with nothing left to lose.
check_eq "and after the one that sends the second signal" "first second" \
    "$(grep -o 'modifyrepo --enable [a-z]*' "$d/zypper.log" | awk '{print $3}' | xargs)"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0393: a source the administrator had already switched off was "skipped",
# recorded, and switched ON at the end. The run must leave it as it found it.
echo "TEST: --skip-repo on a source already switched off leaves it off"
d=$(mktemp -d); setup_common "$d"
setup_cached_sudo "$d"
printf '[offrepo]\nname=Off\nenabled=0\nbaseurl=http://x.example/off/\n' > "$d/repos.d/off.repo"
write_logging_zypper "$d" <<'EOF'
case "$*" in *dup*|*update*) echo "3 packages to upgrade."; exit 0 ;; *) exit 0 ;; esac
EOF
out=$(run_engine "$d" --steps=system --skip-repo=offrepo)
check_absent "an already-off source is never switched on" "modifyrepo --enable offrepo" "$(cat "$d/zypper.log")"
check_absent "nor switched off again" "modifyrepo --disable offrepo" "$(cat "$d/zypper.log")"
check "the run still reports it skipped" "@@REPO_SKIPPED@@|offrepo|manual" "$out"
check "and the upgrade succeeds" "@@STEP_END@@|system|ok" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: an unsafe repo alias is refused and never reaches a privileged command"
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in *dup*|*update*) echo "Nothing to do."; exit 0;; *) exit 0;; esac
EOF
out=$(run_engine "$d" --steps=system "--skip-repo=evil; rm -rf /")
check "the unsafe alias is refused by name" "@@HINT@@|repo-skip-failed|evil; rm -rf /" "$out"
check_absent "unsafe alias never reaches modifyrepo" "modifyrepo --disable evil" "$(cat "$d/zypper.log")"
# ONEUP-0449: zypper reads an all-digit argument as the repository's list number too.
: > "$d/zypper.log"
out=$(run_engine "$d" --steps=system "--skip-repo=2")
check "the all-digit alias is refused by name" "@@HINT@@|repo-skip-failed|2" "$out"
check_absent "an all-digit alias never reaches modifyrepo (ONEUP-0449)" \
             "modifyrepo --disable 2" "$(cat "$d/zypper.log")"
rm -rf "$d"

echo "TEST: an unsafe alias in the repository list is refused, never refreshed as root (ONEUP-0144)"
# The list comes from zypper's own table, which security.md §4 names as untrusted. An
# alias starting with `-` is an option to zypper, not a repository name.
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *lr*)
    echo " 1 | oss             | Main OSS | Yes | (r ) Yes | Yes"
    echo " 2 | --plus-content  | Hostile  | Yes | (r ) Yes | Yes"
    exit 0 ;;
  *dup*|*update*) echo "Nothing to do."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
out=$(run_engine "$d" --steps=system 2>&1)
check_absent "the unsafe alias never reaches a refresh"   "refresh --plus-content" "$(cat "$d/zypper.log")"
check_absent "nor a marker the window would act on"       "|--plus-content"        "$out"
check        "the refusal is said out loud"               "Refusing unsafe repo alias: --plus-content" "$out"
check        "the safe source is still refreshed"         "refresh oss"            "$(cat "$d/zypper.log")"
check        "and counted alone"                          "@@REFRESH@@|1|1|oss"    "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --auto-skip-repos sets a broken source aside, upgrades the rest, reports ok + notifies, and names each source it probes"
d=$(mktemp -d); setup_common "$d"
setup_cached_sudo "$d"
cat > "$d/notify-send" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$MOCK_NLOG"
EOF
chmod +x "$d/notify-send"; export MOCK_NLOG="$d/notify.log"; : > "$MOCK_NLOG"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *"lr -u"*)               printf '# | Alias | Name | Enabled | GPG | Refresh | URI\n1 | oss | O | Yes | Yes | Yes | http://o/\n2 | chrome | C | Yes | Yes | Yes | http://c/\n'; exit 0 ;;
  *"modifyrepo --disable chrome"*) exit 0 ;;
  *"modifyrepo --enable chrome"*)  exit 0 ;;
  *"refresh chrome"*)      echo "Signature verification failed for repository 'chrome'"; exit 1 ;;
  *"refresh oss"*)         exit 0 ;;
  *refresh*)               exit 0 ;;                                   # bulk refresh
  *dup*|*update*)
      if grep -q "modifyrepo --disable chrome" "$MOCK_ZLOG"; then echo "2 packages to upgrade."; exit 0   # retry after skip: OK
      else echo "Signature verification failed for repository 'chrome'"; exit 1; fi ;;                     # first attempt: blocked
  *needs-rebooting*)       exit 0 ;;
  *) exit 0 ;;
esac
EOF
out=$(run_engine "$d" --steps=system --auto-skip-repos --notify)
check        "auto-skip disables the culprit"       "modifyrepo --disable chrome" "$(cat "$d/zypper.log")"
check        "auto-skip emits REPO_SKIPPED"          "@@REPO_SKIPPED@@|chrome|signature" "$out"
check        "auto-skip upgrade then succeeds"       "@@STEP_END@@|system|ok" "$out"
check        "auto-skip re-enables the culprit"      "modifyrepo --enable chrome" "$(cat "$d/zypper.log")"
check_re     "notify names the skipped source"       "chrome" "$(cat "$MOCK_NLOG")"
check_absent "auto-skip never disables gpg checks"   "--no-gpg-checks" "$(cat "$d/zypper.log")"
# ONEUP-0442: the probe after the failure names each source it tests, as the refresh
# pass does, so a slow probe is never a frozen window. Once for the refresh, once for it.
n=$(grep -c '^@@REFRESH@@|[0-9]*|2|chrome$' <<<"$out")
check_eq "ONEUP-0442 the failing-source probe sends REFRESH per source" "2" "$n"
unset MOCK_NLOG
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a stop during the auto-skip RETRY download is a skip, never 'packages updated'"
d=$(mktemp -d); setup_common "$d"
setup_cached_sudo "$d"
write_logging_zypper "$d" <<EOF
case "\$*" in
  *"lr -u"*)               printf '# | Alias | Name | Enabled | GPG | Refresh | URI\n1 | oss | O | Yes | Yes | Yes | http://o/\n2 | chrome | C | Yes | Yes | Yes | http://c/\n'; exit 0 ;;
  *"refresh chrome"*)      echo "Signature verification failed for repository 'chrome'"; exit 1 ;;
  *refresh*|*modifyrepo*)  exit 0 ;;
  *download-only*)
      if grep -q "modifyrepo --disable chrome" "\$MOCK_ZLOG"; then
          touch "$d/stop.request"          # user hits Stop during the retry's download
          echo "Preloading: demo-1.0.x86_64.rpm [done]"; exit 0
      fi
      echo "Signature verification failed for repository 'chrome'"; exit 1 ;;
  *dup*|*update*)          touch "$d/COMMIT-RAN"; echo "2 packages to upgrade."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=system --auto-skip-repos 2>&1)
check        "auto-skip retry stop: the step is skipped"   "@@STEP_END@@|system|skip" "$out"
check_absent "auto-skip retry stop: no success claimed"    "@@STEP_END@@|system|ok" "$out"
check        "auto-skip retry stop: nothing claimed"       "@@INSTALLED@@||no|no" "$out"
if [[ ! -e "$d/COMMIT-RAN" ]]; then
    echo "  ok   - auto-skip retry stop: the commit pass never ran"; PASS=$((PASS+1))
else
    echo "  FAIL - auto-skip retry stop: the commit pass ran after the user stopped"; FAIL=$((FAIL+1))
fi
rm -rf "$d"

echo "TEST: --auto-skip-repos classifies a corrupt-metadata refresh failure as 'metadata' (M1)"
d=$(mktemp -d); setup_common "$d"
setup_cached_sudo "$d"
cat > "$d/notify-send" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$MOCK_NLOG"
EOF
chmod +x "$d/notify-send"; export MOCK_NLOG="$d/notify.log"; : > "$MOCK_NLOG"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *"lr -u"*)               printf '# | Alias | Name | Enabled | GPG | Refresh | URI\n1 | oss | O | Yes | Yes | Yes | http://o/\n2 | chrome | C | Yes | Yes | Yes | http://c/\n'; exit 0 ;;
  *"modifyrepo --disable chrome"*) exit 0 ;;
  *"modifyrepo --enable chrome"*)  exit 0 ;;
  *"refresh chrome"*)      echo "Valid metadata not found for repository 'chrome'"; exit 1 ;;
  *"refresh oss"*)         exit 0 ;;
  *refresh*)               exit 0 ;;                                   # bulk refresh
  *dup*|*update*)
      if grep -q "modifyrepo --disable chrome" "$MOCK_ZLOG"; then echo "2 packages to upgrade."; exit 0   # retry after skip: OK
      else echo "Valid metadata not found for repository 'chrome'"; exit 1; fi ;;                     # first attempt: blocked
  *needs-rebooting*)       exit 0 ;;
  *) exit 0 ;;
esac
EOF
out=$(run_engine "$d" --steps=system --auto-skip-repos --notify)
check        "metadata failure disables the culprit"       "modifyrepo --disable chrome" "$(cat "$d/zypper.log")"
check        "metadata failure classified as 'metadata'"   "@@REPO_SKIPPED@@|chrome|metadata" "$out"
check        "metadata auto-skip upgrade then succeeds"    "@@STEP_END@@|system|ok" "$out"
check_absent "metadata auto-skip never disables gpg checks" "--no-gpg-checks" "$(cat "$d/zypper.log")"
unset MOCK_NLOG
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a manual repo-scoped failure OFFERS skip (no --auto-skip-repos), disables nothing"
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *"lr -u"*)          printf '# | Alias | Name | Enabled | GPG | Refresh | URI\n1 | oss | O | Yes | Yes | Yes | http://o/\n2 | chrome | C | Yes | Yes | Yes | http://c/\n'; exit 0 ;;
  *"refresh chrome"*) echo "Signature verification failed for repository 'chrome' (key expired)"; exit 1 ;;
  *"refresh oss"*)    exit 0 ;;
  *refresh*)          exit 0 ;;
  *dup*|*update*)     echo "Signature verification failed for repository 'chrome' (key expired)"; exit 1 ;;
  *) exit 0 ;;
esac
EOF
out=$(run_engine "$d" --steps=system)
check        "manual failure offers skip for the culprit"   "@@REMEDY@@|skip-repo|chrome" "$out"
check        "and names it in a sentence (ONEUP-0612)"      "@@HINT@@|sources-failing|chrome" "$out"
check        "expired key ALSO offers the import remedy"     "@@REMEDY@@|import-keys" "$out"
check_re     "and the window's one sentence is the key's"   '^@@HINT@@\|repo-key-expired' \
             "$(grep -m1 '^@@HINT@@' <<<"$out")"
check        "manual failure fails the step"                 "@@STEP_END@@|system|fail" "$out"
check_absent "manual failure disables nothing on its own"    "modifyrepo --disable" "$(cat "$d/zypper.log")"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: every source failing is the network, not bad sources, however few there are (ONEUP-0596)"
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *"lr -u"*)   printf '# | Alias | Name | Enabled | GPG | Refresh | URI\n1 | a | A | Yes | Yes | Yes | http://a/\n2 | b | B | Yes | Yes | Yes | http://b/\n'; exit 0 ;;
  *refresh*)   echo "could not resolve host"; exit 1 ;;
  *dup*|*update*) echo "could not resolve host name"; exit 1 ;;
  *) exit 0 ;;
esac
EOF
out=$(run_engine "$d" --steps=system --auto-skip-repos)
check_absent "both of two sources failing: none is switched off" "modifyrepo --disable" "$(cat "$d/zypper.log")"
check        "both of two sources failing: the network hint"     "@@HINT@@|repos-failing-systemic" "$out"
check        "both of two sources failing: the step fails"       "@@STEP_END@@|system|fail" "$out"
rm -rf "$d"

echo "TEST: a Stop pressed just after Update on a held preview is honoured (ONEUP-0594)"
d=$(mktemp -d); setup_hold_dir "$d" refuse
# A slow poll, so both presses land inside one: the hold sees them together.
if start_held_engine "$d" ONEUP_HOLD_SECONDS=60 ONEUP_STOP_POLL_SECONDS=4; then
    sleep 0.3; echo system > "$d/go.request"; sleep 0.3; touch "$d/stop.request"
    reap_held_engine
    check    "Stop after Update: the run ends as stopped"  "@@DONE@@|stopped" "$(cat "$d/out")"
    check_eq "Stop after Update: nothing is installed" "no" "$([[ -s "$d/transactions" ]] && echo yes || echo no)"
else
    hold_unstaged "$d" "Stop after Update: the run ends as stopped" "Stop after Update: nothing is installed"
fi
rm -rf "$d"
py_case "a run started again under the inhibitor keeps its first start (ONEUP-0594)" '
import os, time
before = time.time() - 5
os.environ["ONEUP_BEGAN"] = repr(before)
from oneup.engine import runstate
raise SystemExit(0 if runstate.began() == before and "ONEUP_BEGAN" not in os.environ
                 else f"began {runstate.began()!r}, wanted {before!r}")'

echo "TEST: a signal to the engine lets a running transaction finish before it exits (ONEUP-0597)"
# The child writes after the signal, as zypper does. A closed pipe would end it there,
# and the file it makes last would be missing.
for how in stream pump; do
    d=$(mktemp -d)
    py_case "$how: the child runs to its end, and the exit is still 143" "
import os, signal, threading
from pathlib import Path
from oneup.engine import proc
def leave(*_): raise SystemExit(143)
signal.signal(signal.SIGTERM, leave)
argv = ['bash', '-c', 'echo one; sleep 1; echo two; echo three; touch $d/finished']
threading.Timer(0.4, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
code = None
try:
    if '$how' == 'pump':
        proc.run(argv, stream=True)
    else:
        proc.stream_filtered(argv, step='system', phase='commit', log=Path('$d/log'), append=False)
except SystemExit as exc:
    code = exc.code
done = Path('$d/finished').exists()
raise SystemExit(0 if code == 143 and done else f'exit {code!r}, child finished: {done}')"
    rm -rf "$d"
done

echo "TEST: OneUp's own service is never offered for a restart, nor restarted (ONEUP-0599)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *"ps -sss"*)    printf 'cups\noneup-service\n'; exit 0 ;;
  *dup*|*update*) echo "3 packages to upgrade."; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(run_engine "$d" --steps=system)
check_re "only the other service is listed" '^@@SERVICES@@\|cups$' "$out"
rm -rf "$d"
py_case "the root table refuses a restart of it" '
from oneup.engine import rootops
rootops.build("service-restart", {"units": ["cups.service"]})
try:
    rootops.build("service-restart", {"units": ["cups.service", "oneup-service.service"]})
except rootops.Invalid:
    raise SystemExit(0)
raise SystemExit("it was built")'

echo "TEST: two Flatpak rows with one app ID are each reported (ONEUP-0601)"
d=$(mktemp -d); setup_common "$d"
cat > "$d/flatpak" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)                      printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*--updates*--system*) printf 'org.x.Platform\t23.08\norg.x.Platform\t24.08\n'; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/flatpak"
out=$(run_engine "$d" --steps=flatpak)
check "the first is installed"  "@@PKG@@|flatpak|installed|org.x.Platform|23.08" "$out"
check "so is the second"        "@@PKG@@|flatpak|installed|org.x.Platform|24.08" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a Stop pressed while another OneUp job is waited for starts nothing (ONEUP-0605)"
py_case "the wait ends as a stopped lock wait does" '
from oneup.engine import privilege, runstate, service_client
privilege.BUSY_POLL_SECONDS = 0.02
calls = []
def busy(*_args, **_kw):
    calls.append(1)
    if len(calls) > 2:
        return "started"
    if len(calls) == 2:
        runstate.STOP_REQUEST.parent.mkdir(parents=True, exist_ok=True)
        runstate.STOP_REQUEST.touch()
    raise service_client.Refused("Busy", privilege._JOB_RUNNING)
service_client.run = busy
got = privilege._service_job("system-commit", {}, merge_stderr=True)
raise SystemExit(0 if got == privilege.ZYPP_LOCKED else f"got {got!r}")'
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<EOF
case "\$*" in
  *--unneeded*) sleep 0.1; touch "$d/stop.request"; exit 7 ;;   # locked, and the user gives up
  *) exit 0 ;;
esac
EOF
cat > "$d/notify-send" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "$d/notify.log"
EOF
chmod +x "$d/notify-send"
out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=orphans --notify)
check        "a stopped lock wait is a skipped step, not a failed one" "@@STEP_END@@|orphans|skip" "$out"
check        "and the notification says stopped" "Update stopped" "$(cat "$d/notify.log" 2>/dev/null)"
rm -rf "$d"

# The same Stop, in the steps that did not read it as one (review of 2026-12-26).
for case in cache flatpak system; do
    d=$(mktemp -d); setup_common "$d"
    write_logging_zypper "$d" <<EOF
case "\$*" in
  *clean*|*--disable*) sleep 0.1; touch "$d/stop.request"; exit 7 ;;
  *) exit 0 ;;
esac
EOF
    cat > "$d/flatpak" <<EOF
#!/usr/bin/env bash
case "\$*" in update*--system*) sleep 0.1; touch "$d/stop.request"; exit 7 ;; esac
exit 0
EOF
    chmod +x "$d/flatpak"
    skip=(); [[ $case == system ]] && skip=(--skip-repo=oss)
    out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps="$case" "${skip[@]}")
    check_eq "a wait stopped in the $case step ends it once, as skipped" \
        "@@STEP_END@@|$case|skip|skipped" "$(grep "^@@STEP_END@@|$case|" <<<"$out")"
    rm -rf "$d"
done

echo "TEST: a service that goes away mid-install is not a finished failure (ONEUP-0606)"
py_case "the job's status says contact was lost, and the commit counts as part-done" '
from pathlib import Path
from oneup.engine import privilege, proc, service_client, steps, transaction
answers = iter([(b"(1/2) Installing\n", service_client.STILL_RUNNING)])
def call(*_args, **_kw):
    for answer in answers:
        return answer
    raise service_client.Unreachable("the bus went")
service_client._call = call
got = privilege._job_status(service_client.Job(), "system-commit")
assert got == privilege.CONTACT_LOST, got
transaction._download_pass = lambda: True
privilege.root_stream = lambda *_a, **_k: privilege.CONTACT_LOST
assert transaction._system_upgrade() is False
raise SystemExit(0 if steps.SYS_PARTIAL else "not marked part-done")'

echo "TEST: no answer from the service is not an explicit off (ONEUP-0607)"
py_case "--auth-status sends no AUTH marker" '
import contextlib, io
from oneup.engine import actions, privilege, route, service_client
def gone():
    raise service_client.Unreachable("no answer")
service_client.can_update = gone
privilege.chosen_route = lambda: route.SERVICE
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
    actions.auth_status()
raise SystemExit(0 if "AUTH" not in out.getvalue() else out.getvalue())'

echo "TEST: the service's unit takes nothing from an install that outlives it (ONEUP-0598)"
# Any setting of either is refused: systemd reads true, 1 and on as yes (ONEUP-0623).
unit=$REPO_ROOT/data/oneup-service.service
check    "the service unit was read" "[Service]" "$(cat "$unit")"
check_eq "no private /tmp, which goes when the unit stops" "" "$(grep -E '^[[:space:]]*PrivateTmp[[:space:]]*=' "$unit")"
check_eq "no device allow-list by way of ProtectClock"     "" "$(grep -E '^[[:space:]]*ProtectClock[[:space:]]*=' "$unit")"

# ---------------------------------------------------------------------------
echo "TEST: a package lock the service met is waited out, as zypper's own is (ONEUP-0609)"
py_case "the refusal reads as zypper's lock status" '
from oneup.engine import privilege, service_client
def locked(*_args, **_kw):
    raise service_client.Refused("Busy", "another program holds the package lock")
service_client.run = locked
privilege.BUSY_WAIT_SECONDS = 0.05
got = privilege._service_job("orphans-remove", {"names": ["a"]}, merge_stderr=True)
raise SystemExit(0 if got == privilege.ZYPP_LOCKED else f"got {got!r}")'

echo "TEST: a service job ends even when its stderr cannot be journalled (ONEUP-0615)"
py_case "the job has a status, and the service is told" '
import subprocess, sys, tempfile, threading, types
from pathlib import Path
sys.modules.setdefault("jeepney", types.ModuleType("jeepney"))
from oneup.service import jobs
def broken(self):
    raise OSError("no space")
jobs.Job._journal_stderr = broken
ended = threading.Event()
job = jobs.Job(op="cache-clean", args={}, argv=["true"], merge_stderr=False,
               runtime_dir=Path(tempfile.mkdtemp()), session=None, on_end=lambda _j: ended.set())
raise SystemExit(0 if ended.wait(5) and job.status == 0 else f"status {job.status!r}")'

# ---------------------------------------------------------------------------
echo "TEST: a system step's closing words fit what it did (ONEUP-0612)"
for case in skipped removed full; do
    d=$(mktemp -d); setup_common "$d"
    cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "$case \$*" in
  skipped*dup*|skipped*update*) echo "3 packages to upgrade."; exit 106 ;;
  removed*dup*|removed*update*) echo "2 packages to remove."
                                echo "(1/2) Removing: beta-1.0-1.1.x86_64 [done]"; exit 0 ;;
  full*dup*|full*update*) echo "Curl error 56"; echo "No space left on device"; exit 8 ;;
esac
exit 0
EOF
    chmod +x "$d/zypper"
    out=$(run_engine "$d" --steps=system 2>&1)
    case $case in
        skipped) check "a source left out is said" "@@HINT@@|source-skipped" "$out" ;;
        removed) check_absent "a run that only removed is not up to date" "already up to date" "$out"
                 check "and says it changed something, with no figure" "@@INSTALLED@@||yes" "$out" ;;
        full)    check "a full disk is not called the servers' fault" "@@HINT@@|disk-full" "$out" ;;
    esac
    rm -rf "$d"
done
# ONEUP-0592: no package changes supplier. With Packman ahead of openSUSE `dup` then has no
# solution, so the rest is updated and the stuck packages stay. Shapes measured on zypper
# 1.14.103, 2026-12-23.
echo "TEST: packages dup cannot update are left as they are, and the rest updated (ONEUP-0592)"
if grep -q Leap /etc/os-release 2>/dev/null; then
    echo "  SKIP - Leap runs zypper update already"
else
for case in some none stuck stopped; do
    d=$(mktemp -d); setup_common "$d"
    write_logging_zypper "$d" <<EOF
case "\$*" in
  *list-updates*|*refresh*) exit 0 ;;
  *dup*) [[ $case == stopped ]] && { sleep 0.1; touch "$d/stop.request"; }
    echo "Problem: 1: nothing provides 'libmad.so.0' needed by the to be installed vlc-noX-3.0.24-1.x86_64"; exit 4 ;;
  *update*)
    [[ $case == stuck ]] && { echo "Problem: 1: nothing provides 'x' needed by y"; exit 4; }
    echo "The following 2 package updates will NOT be installed:"
    echo "  Mesa-dri vlc-noX"
    echo
    [[ $case == none ]] && { echo "Nothing to do."; exit 0; }
    echo "3 packages to upgrade."
    echo "Package download size:    30.7 MiB" ;;
esac
exit 0
EOF
    out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=system)
    zlog=$(cat "$d/zypper.log")
    check_absent "$case: no transaction lets a package change supplier" " --allow-vendor-change" "$zlog"
    case $case in
        some)
            check "the rest is installed" "@@STEP_END@@|system|ok|installed|3" "$out"
            check "the stuck packages are named" "@@HINT@@|packages-held|Mesa-dri, vlc-noX" "$out"
            check_re "by the transaction that leaves them" 'update --no-allow-vendor-change$' "$zlog"
            size=$(run_engine "$d" --size=system)
            check "the size quoted is that transaction's" "@@SIZE@@|system|30.7 MiB" "$size" ;;
        none)
            check "with nothing else to update the step still says so" "@@HINT@@|packages-held|" "$out"
            check_absent "and never claims up to date" "up-to-date" "$out"
            check_absent "in the terminal either" "already up to date" "$out" ;;
        stuck)
            check "a rest that is stuck too is a failure" "@@STEP_END@@|system|fail" "$out"
            check "with the conflict's hint" "@@HINT@@|package-conflict" "$out"
            check_absent "and no word of packages held" "packages-held" "$out" ;;
        stopped)
            check "a Stop as dup gives up is a skipped step, not a failure" "@@STEP_END@@|system|skip|skipped" "$out"
            check_absent "and starts no second transaction" "update --no-allow" "$zlog" ;;
    esac
    rm -rf "$d"
done
fi

py_case "a stuck run's words follow the transaction it used" '
from types import SimpleNamespace
from oneup.engine import __main__ as engine, actions, steps, transaction
steps.SYS_HELD, steps.FLATPAK_UPDATED = True, 1
said = []
actions.notify_send = lambda *a: said.append(a)
engine._notify(SimpleNamespace(notify=True), "/x.log")
bad = [] if "Some packages wait" in said[0][1] else [f"notified {said}"]
if transaction.finish_by_hand_hint()[1] != "sudo zypper update":
    bad.append(f"finish by hand with {transaction.finish_by_hand_hint()}")
raise SystemExit("; ".join(bad) or 0)'

echo "TEST: a list that fails puts its reason in the log, and a removal's note is no failure (ONEUP-0613)"
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in *--unneeded*) echo "Repository oss is broken beyond use" >&2; exit 4 ;; esac
exit 0
EOF
run_engine "$d" --steps=orphans --log="$d/run.log" >/dev/null 2>&1
check "zypper's own words are in the log" "Repository oss is broken beyond use" "$(cat "$d/run.log")"
write_logging_zypper "$d" <<EOF
case "\$*" in *--unneeded*)
    [[ -e "$d/asked" ]] && { sleep 0.1; touch "$d/stop.request"; exit 7; }
    touch "$d/asked"; exit 4 ;; esac
exit 0
EOF
out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=orphans)
check "a Stop while the reason is asked for ends the step as skipped" "@@STEP_END@@|orphans|skip|skipped" "$out"
rm -rf "$d"
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *--unneeded*) printf 'S | Repository | Name | Version | Arch\n--+--+--+--+--\ni | oss | alpha | 1 | noarch\n' ;;
esac
exit 0
EOF
printf '#!/usr/bin/env bash\necho alpha\necho "error: cannot open Packages database" >&2\nexit 1\n' > "$d/rpm"; chmod +x "$d/rpm"
run_engine "$d" --steps=orphans --log="$d/run.log" >/dev/null 2>&1
check "and so are rpm's" "error: cannot open Packages database" "$(cat "$d/run.log")"
rm -rf "$d"
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *--unneeded*) printf 'S | Repository | Name | Version | Arch\n--+--+--+--+--\ni | oss | alpha | 1 | noarch\n' ;;
  *remove*) echo "(1/1) Removing: alpha-1-1.noarch [done]"; exit 102 ;;
esac
exit 0
EOF
printf '#!/usr/bin/env bash\necho alpha\n' > "$d/rpm"; chmod +x "$d/rpm"
out=$(run_engine "$d" --steps=orphans)
check "a removal that advises a restart is a removal" "@@STEP_END@@|orphans|ok|removed|1" "$out"
rm -rf "$d"

echo "TEST: a transaction its log cannot take is still judged by all its output (ONEUP-0612)"
py_case "lines past a full disk, or with no log at all, are kept" '
import os, tempfile
from pathlib import Path
from oneup.engine import proc, transaction
said = [b"Nothing to do.\n", b"(1/1) Installing: a-1-1.noarch [done]\n"]
bad = []
proc._filter_lines(iter(said), step="system", phase="install", log=Path("/dev/full"), append=False)
if len(getattr(proc, "UNLOGGED", [])) != 2:
    bad.append("the full disk lost lines")
transaction._SYS_LOG = Path(tempfile.mkdtemp()) / "gone" / "x.log"
proc._filter_lines(iter(said), step="system", phase="install", log=transaction._SYS_LOG, append=False)
if transaction._log_text().encode() != b"".join(said):
    bad.append(repr(transaction._log_text()))
raise SystemExit("; ".join(bad) or 0)'

echo "TEST: the clock going back neither approves a run nor refuses one (ONEUP-0615)"
py_case "only a go-ahead that was not there before the hold counts" '
import os, threading, time
from oneup.engine import runstate
go = runstate.GO_REQUEST
go.parent.mkdir(parents=True, exist_ok=True)
runstate.HOLD_SECONDS = 1.0
def hold():
    return runstate.hold_for_go_ahead("l", "1 B", os.getpid(), os.getpid(), 0.05)
def write(at):
    tmp = go.with_suffix(".tmp"); tmp.write_text("system\n")
    os.utime(tmp, (at, at)); os.replace(tmp, go)
write(time.time() + 3600)
bad = [] if hold() is None else ["a leftover from before the clock went back started a run"]
threading.Timer(0.3, lambda: write(time.time() - 3600)).start()
if hold() != "system":
    bad.append("a real go-ahead was refused")
raise SystemExit("; ".join(bad) or 0)'

echo "TEST: a line another version added to a state file changes nothing (ONEUP-0201)"
py_case "the engine reads run.state and go.request past a new last line" '
import os, subprocess, sys, threading
from oneup.engine import runstate
runstate.RUN_STATE.parent.mkdir(parents=True, exist_ok=True)
live = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "oneup.engine"])
runstate.RUN_STATE.write_text(f"{live.pid}\n/x.log\nsystem\n1\nnew in a later version\n")
bad = [] if runstate.run_state_holder() == live.pid else ["run.state: the live run was not seen"]
live.kill()
runstate.HOLD_SECONDS = 1.0
def go():
    tmp = runstate.GO_REQUEST.with_suffix(".tmp")
    tmp.write_text("system,cache\nnew in a later version\n")
    os.replace(tmp, runstate.GO_REQUEST)
threading.Timer(0.3, go).start()
got = runstate.hold_for_go_ahead("l", "1 B", os.getpid(), os.getpid(), 0.05)
if got != "system,cache":
    bad.append(f"go.request read as {got!r}")
raise SystemExit("; ".join(bad) or 0)'

echo "TEST: the engine started again under the shutdown lock finds its own package"
py_case "with nothing but the current directory leading to it" '
import os
from types import SimpleNamespace
from oneup.engine import __main__ as engine, proc
os.environ.pop("ONEUP_INHIBITED", None)
os.environ.pop("PYTHONPATH", None)
proc.succeeds = lambda *_a, **_k: True
seen = []
os.execvp = lambda *_a: seen.append(os.environ.get("PYTHONPATH", ""))
engine._reexec_under_inhibitor(
    SimpleNamespace(auth_action="", check_only=False, size_step="", hold=False), [])
found = os.path.isdir(os.path.join(seen[0].split(os.pathsep)[0] or "/nonexistent", "oneup", "engine"))
raise SystemExit(0 if found else f"PYTHONPATH was {seen}")'

echo "TEST: a signing key that stops every source is named, not the network"
py_case "a key failure outranks every source failing" '
import tempfile
from pathlib import Path
from oneup.engine import markers, transaction
log = Path(tempfile.mkstemp()[1])
log.write_text("Signature verification failed for repository oss (key expired)\n")
transaction._SYS_LOG = log
said = []
markers.hint = lambda code, *a, **k: said.append(code)
transaction._failure(True, False)
log.unlink()
raise SystemExit(0 if said == ["repo-key-expired"] else repr(said))'

py_case "a full disk after a failed retry is still named" '
import tempfile
from pathlib import Path
from oneup.engine import markers, transaction
log = Path(tempfile.mkstemp()[1]); log.write_text("Curl error 56\nNo space left on device\n")
transaction._SYS_LOG, transaction.DL_RETRY_FAILED = log, True
said = []
markers.hint = lambda code, *a, **k: said.append(code)
transaction._failure(False, False)
log.unlink()
raise SystemExit(0 if said == ["disk-full"] else repr(said))'
py_case "a package zypper fetched is not named as the failed one" '
import tempfile
from pathlib import Path
from oneup.engine import transaction
log = Path(tempfile.mkstemp()[1])
log.write_text("Retrieving: a-1.x86_64 [..done]\nRetrieving: b-1.x86_64 [.done (1.2 MiB/s)]\n"
               "Retrieving: c-1.x86_64 [..error]\n")
transaction._SYS_LOG_FIRST = log
got = transaction._failed_package()
log.unlink()
raise SystemExit(0 if got == "c-1.x86_64" else got)'

# ---------------------------------------------------------------------------
echo "TEST: a source the service still owes a re-enable becomes this run's (ONEUP-0615)"
for route in True False; do
    py_case "service route $route: a source already off is asked for only there" "
from oneup.engine import markers, privilege, repos
asked = []
repos.repo_switched_off = lambda alias: True
privilege.service_ready = lambda: $route
privilege.root = lambda op, args=None, **k: asked.append((op, args)) or (0, '')
markers.marker = lambda *a: None
ok = repos.disable_repo('sup', 'unreachable')
want = [('repo-disable', {'alias': 'sup'})] if $route else []
raise SystemExit(0 if ok and asked == want and not repos.DISABLED else repr(asked))"
done

# ---------------------------------------------------------------------------
echo "TEST: a bar in a repository's name does not shift the package column (ONEUP-0613)"
py_case "the package is read, not the version" '
from oneup.engine import steps
table = ("S | Repository | Name  | Version | Arch\n--+------------+-------+---------+-------\n"
         "i | A | B      | alpha | 1.0     | x86_64\ni | @System    | beta  | 2.0     | x86_64\n")
got = steps.package_column(table)
raise SystemExit(0 if got == ["alpha", "beta"] else repr(got))'
py_case "a repository index too large to be one is not read" '
import tempfile
from pathlib import Path
from oneup.engine import pkgsizes
repo = Path(tempfile.mkdtemp()); (repo / "repodata").mkdir()
(repo / "p.xml").write_text("<x/>")
body = ("<repomd xmlns=\"http://linux.duke.edu/metadata/repo\"><data type=\"primary\">"
        "<location href=\"p.xml\"/></data>%s</repomd>")
index = repo / "repodata" / "repomd.xml"
index.write_text(body % "")
small = pkgsizes._primary(repo)
index.write_text(body % (" " * (5 * 1024 * 1024)))
raise SystemExit(0 if small and pkgsizes._primary(repo) is None else f"{small} then read")'

# ---------------------------------------------------------------------------
echo "TEST: more than the cap failing = systemic; hint, no skipping, and none offered"
d=$(mktemp -d); setup_common "$d"
write_logging_zypper "$d" <<'EOF'
case "$*" in
  *"lr -u"*)   printf '# | Alias | Name | Enabled | GPG | Refresh | URI\n1 | a | A | Yes | Yes | Yes | http://a/\n2 | b | B | Yes | Yes | Yes | http://b/\n3 | c | C | Yes | Yes | Yes | http://c/\n'; exit 0 ;;
  *refresh\ a*|*refresh\ b*|*refresh\ c*) echo "could not resolve host"; exit 1 ;;
  *refresh*)   exit 1 ;;
  *dup*|*update*) echo "could not resolve host name"; exit 1 ;;
  *) exit 0 ;;
esac
EOF
out=$(run_engine "$d" --steps=system --auto-skip-repos)
check        "systemic failure hints network/system"  "@@HINT@@|repos-failing-systemic" "$out"
check_absent "systemic failure disables nothing"      "modifyrepo --disable" "$(cat "$d/zypper.log")"
check        "systemic failure fails the step"         "@@STEP_END@@|system|fail" "$out"
# Without the flag the same failure must not offer the skip as a remedy either.
out=$(run_engine "$d" --steps=system)
check "manual over-cap: the step ran, and failed" "@@STEP_END@@|system|fail" "$out"
check_absent "manual over-cap offers no skip" "@@REMEDY@@|skip-repo" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: many Btrfs snapshots warn in pre-flight and offer thinning (ONEUP-0021)"
d=$(mktemp -d); setup_common "$d"
# 30 snapshots, over SNAP_WARN_COUNT; --print-number still answers the create.
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *--print-number* ]] && { echo 42; exit 0; }
if [[ "$1" == "--no-headers" ]]; then for ((i=0;i<30;i++)); do echo "$i | pre "; done; exit 0; fi
exit 0
EOF
write_idle_zypper "$d"
chmod +x "$d/snapper"
out=$(run_engine "$d" --steps=system)
# 29: row 0 is the live system, not a restore point (ONEUP-0494).
check "many snapshots warn in pre-flight" "@@SNAPSHOTS@@|warn|29" "$out"
rm -rf "$d"

echo "TEST: the snapshot warning starts at exactly its threshold"
# The scenarios either side are far above and far below it, so `>` for `>=` passed both.
d=$(mktemp -d); setup_common "$d"
warn_at=$(PYTHONPATH="$REPO_ROOT" python3 -c \
    'from oneup.engine.__main__ import SNAP_WARN_COUNT; print(SNAP_WARN_COUNT)')
# Rows 0 to warn_at: row 0 is the live system, so that is warn_at restore points.
cat > "$d/snapper" <<EOF
#!/usr/bin/env bash
[[ "\$*" == *--print-number* ]] && { echo 42; exit 0; }
[[ "\$1" == "--no-headers" ]] && { for ((i=0;i<=$warn_at;i++)); do echo "\$i | pre "; done; exit 0; }
exit 0
EOF
write_idle_zypper "$d"
chmod +x "$d/snapper"
out=$(run_engine "$d" --steps=system)
check "a count equal to the threshold warns" "@@SNAPSHOTS@@|warn|$warn_at" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: few snapshots do NOT trigger the thin advisory (below threshold)"
d=$(mktemp -d); setup_common "$d"   # default snapper mock lists a single snapshot
write_idle_zypper "$d"
out=$(run_engine "$d" --steps=system)
check "few snapshots: the system step ran" "@@STEP_END@@|system|ok" "$out"
check_absent "few snapshots: no thin advisory" "@@SNAPSHOTS@@|warn" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --thin-snapshots runs snapper's cleanup and reports the count removed"
d=$(mktemp -d); setup_common "$d"
export MOCK_SNAPCOUNT="$d/snapcount"; rm -f "$MOCK_SNAPCOUNT"
export MOCK_CLEANLOG="$d/cleanlog"; rm -f "$MOCK_CLEANLOG"
# `cleanup` is recorded; `list` reports 30 before the cleanup, 20 after (call counter,
# same trick as the cache du mock), so the engine sees exactly 10 removed.
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
case "$*" in *cleanup*) echo "$*" >> "$MOCK_CLEANLOG"; exit 0 ;; esac
if [[ "$1" == "--no-headers" ]]; then
    n=$(cat "$MOCK_SNAPCOUNT" 2>/dev/null || echo 0)
    echo $((n + 1)) > "$MOCK_SNAPCOUNT"
    lines=30; [[ "$n" -ge 1 ]] && lines=20
    for ((i=0;i<lines;i++)); do echo "$i | pre "; done
    exit 0
fi
exit 0
EOF
chmod +x "$d/snapper"
out=$(run_engine "$d" --thin-snapshots)
check "thin invokes snapper's number cleanup"   "cleanup number"        "$(cat "$MOCK_CLEANLOG")"
check "thin invokes snapper's timeline cleanup" "cleanup timeline"      "$(cat "$MOCK_CLEANLOG")"
check "thin reports how many were removed"       "@@SNAPSHOTS@@|thinned|10" "$out"
unset MOCK_SNAPCOUNT MOCK_CLEANLOG
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: --thin-snapshots with nothing to remove reports zero (no false claim)"
d=$(mktemp -d); setup_common "$d"   # default snapper: list is a fixed single line
out=$(run_engine "$d" --thin-snapshots)
check "thin with a stable count reports zero removed" "@@SNAPSHOTS@@|thinned|0" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0189: a snapper that cannot list gives zero before and zero after. That must not
# read as "retention policy already satisfied" — the engine never looked.
echo "TEST: --thin-snapshots that cannot read the snapshot list reports a failure, not zero"
d=$(mktemp -d); setup_common "$d"
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
case "$*" in *cleanup*) exit 0 ;; esac
[[ "$1" == "--no-headers" ]] && { echo "snapper: IO error" >&2; exit 1; }
exit 0
EOF
chmod +x "$d/snapper"
out=$(run_engine "$d" --thin-snapshots); rc=$?
check_absent "unreadable list: no thinned count is claimed" "@@SNAPSHOTS@@|thinned" "$out"
check "unreadable list: the user is told why" "@@HINT@@|snapshots-unreadable" "$out"
check_eq "unreadable list: the pass exits non-zero" "1" "$rc"
rm -rf "$d"

echo "TEST: --thin-snapshots whose cleanup fails and removes nothing reports a failure"
d=$(mktemp -d); setup_common "$d"   # default list answers; only cleanup is broken
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
case "$*" in *cleanup*) echo "snapper: cleanup failed" >&2; exit 1 ;; esac
[[ "$1" == "--no-headers" ]] && { echo "40 | single"; exit 0; }
exit 0
EOF
chmod +x "$d/snapper"
out=$(run_engine "$d" --thin-snapshots); rc=$?
check_absent "failed cleanup: no thinned count is claimed" "@@SNAPSHOTS@@|thinned" "$out"
check "failed cleanup: the user is told why" "@@HINT@@|snapper-cleanup-failed" "$out"
check_eq "failed cleanup: the pass exits non-zero" "1" "$rc"
rm -rf "$d"

# ONEUP-0445: the number cleanup fails, the timeline one removes 10. The count is true and
# is reported, but the failure was swallowed — the run claimed a clean pass.
echo "TEST: --thin-snapshots whose one cleanup fails while the other removes some says so"
d=$(mktemp -d); setup_common "$d"
export MOCK_SNAPCOUNT="$d/snapcount"; rm -f "$MOCK_SNAPCOUNT"
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
case "$*" in *"cleanup number"*) echo "snapper: cleanup failed" >&2; exit 1 ;;
             *cleanup*) exit 0 ;; esac
if [[ "$1" == "--no-headers" ]]; then
    n=$(cat "$MOCK_SNAPCOUNT" 2>/dev/null || echo 0)
    echo $((n + 1)) > "$MOCK_SNAPCOUNT"
    lines=30; [[ "$n" -ge 1 ]] && lines=20
    for ((i=0;i<lines;i++)); do echo "$i | pre "; done
    exit 0
fi
exit 0
EOF
chmod +x "$d/snapper"
out=$(run_engine "$d" --thin-snapshots); rc=$?
check "partial cleanup: the count removed is still reported" "@@SNAPSHOTS@@|thinned|10" "$out"
check "partial cleanup: the failed half is named" "@@HINT@@|snapper-cleanup-partial" "$out"
check_eq "partial cleanup: the pass exits non-zero" "1" "$rc"
unset MOCK_SNAPCOUNT
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: engine enumerates recent snapshots for the rollback picker (ONEUP-0020)"
d=$(mktemp -d); setup_common "$d"
# `create --print-number` -> 100 (the pre-update point). The machine-readable CSV
# `list --columns` call returns a header row + snapshots incl. #0 (the live
# "current" pseudo-entry, which has no date and must be skipped).
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *--print-number* ]] && { echo 100; exit 0; }
if [[ "$*" == *--columns* ]]; then
    echo "number,date,description"
    echo "0,,current"
    echo "98,2026-07-20 09:00:00,OneUp pre-update 2026-07-20 09:00"
    echo "99,2026-07-22 09:00:00,zypp(zypper)"
    echo "100,2026-07-24 09:00:00,OneUp pre-update 2026-07-24 09:00"
    exit 0
fi
[[ "$1" == "--no-headers" ]] && { echo "100 | single"; exit 0; }
exit 0
EOF
write_idle_zypper "$d"
chmod +x "$d/snapper"
out=$(run_engine "$d" --steps=system)
check "picker lists the pre-update snapshot" \
    "@@SNAPSHOT_ITEM@@|100|2026-07-24 09:00:00|OneUp pre-update 2026-07-24 09:00" "$out"
check "picker lists an older snapshot" \
    "@@SNAPSHOT_ITEM@@|98|2026-07-20 09:00:00|OneUp pre-update 2026-07-20 09:00" "$out"
check_absent "picker skips snapshot 0 (the live 'current' entry)" "@@SNAPSHOT_ITEM@@|0|" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
# ONEUP-0147: @@SNAPSHOT@@ is the restore point taken BEFORE this run. When the create
# fails, the newest listed snapshot predates the update — offering it as this run's
# rollback point would discard everything since. The picker still lists real snapshots.
echo "TEST: a failed pre-update snapshot is not reported as this run's rollback point"
d=$(mktemp -d); setup_common "$d"
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *--print-number* ]] && { echo "snapper: disk full" >&2; exit 1; }
if [[ "$*" == *--columns* ]]; then
    echo "number,date,description"
    echo "40,2026-07-20 09:00:00,older"
    exit 0
fi
[[ "$1" == "--no-headers" ]] && { echo "40 | single"; exit 0; }
exit 0
EOF
write_idle_zypper "$d"
chmod +x "$d/snapper"
out=$(run_engine "$d" --steps=system)
check_absent "failed create: no SNAPSHOT marker" "@@SNAPSHOT@@|" "$out"
check "failed create: the picker still lists real restore points" \
    "@@SNAPSHOT_ITEM@@|40|" "$out"
rm -rf "$d"

echo "TEST: a create that succeeds without printing its number still finds it"
d=$(mktemp -d); setup_common "$d"
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *--print-number* ]] && exit 0
[[ "$1" == "--no-headers" ]] && { printf '39 | single\n41 | single\n'; exit 0; }
exit 0
EOF
write_idle_zypper "$d"
chmod +x "$d/snapper"
out=$(run_engine "$d" --steps=system)
check "silent create: the newest listed snapshot is reported" "@@SNAPSHOT@@|41" "$out"
rm -rf "$d"

# ONEUP-0188: the listing fallback takes the last line's first word. Anything but a
# number there is not a snapshot, and reporting it would offer a rollback to nothing.
echo "TEST: a listing whose last line is not a snapshot reports no rollback point"
d=$(mktemp -d); setup_common "$d"
cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *--print-number* ]] && exit 0
[[ "$1" == "--no-headers" ]] && { printf '39 | single\nError: config not found\n'; exit 0; }
exit 0
EOF
write_idle_zypper "$d"
chmod +x "$d/snapper"
out=$(run_engine "$d" --steps=system)
check "non-numeric listing: the system step ran" "@@STEP_END@@|system|ok" "$out"
check_absent "non-numeric listing: no SNAPSHOT marker" "@@SNAPSHOT@@|" "$out"
rm -rf "$d"

# ONEUP-0429: the number `snapper create` itself prints is held to the same rule.
echo "TEST: a create that prints no number reports no rollback point, in both engines"
for eng in python bash; do
    d=$(mktemp -d); setup_common "$d"
    cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *--print-number* ]] && { echo "Error: quota exceeded"; exit 0; }
[[ "$1" == "--no-headers" ]] && { printf '39 | single\n'; exit 0; }
exit 0
EOF
    write_idle_zypper "$d"
    chmod +x "$d/snapper"
    if [[ $eng == bash ]]; then
        out=$(run_bash_engine "$d" --steps=system)
    else
        out=$(run_engine "$d" --steps=system)
    fi
    check "$eng: the system step ran" "@@STEP_END@@|system|ok" "$out"
    check_absent "$eng: a non-numeric create id gives no SNAPSHOT marker" "@@SNAPSHOT@@|" "$out"
    check_absent "$eng: nor a rollback command" "snapper rollback" "$out"
    rm -rf "$d"
done

# ---------------------------------------------------------------------------
# ONEUP-0094 — a truncated download recovers itself instead of failing the update
# ---------------------------------------------------------------------------
# One mock shape serves every scenario below. $1 is what the FIRST --download-only prints,
# $2 its exit status, $3/$4 the same for the second. Every --download-only call appends a
# line to dl-calls, and every call records its full argv in argv.log — the two files the
# invariants assert on.
mk_recovery_zypper() {   # dir, first-output, first-rc, second-output, second-rc
    local d="$1" o1="$2" rc1="$3" o2="$4" rc2="$5"
    cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$d/argv.log"
case "\$*" in
  *refresh*) exit 0 ;;
  *download-only*)
      echo "call" >> "$d/dl-calls"
      n=\$(wc -l < "$d/dl-calls")
      if [[ "\$n" == "1" ]]; then
          echo "$o1"; exit $rc1
      else
          # Capture the repository directory the retry was pointed at, BEFORE the engine
          # deletes it — INV-9 requires it gone by the time the run ends, so a post-run
          # assertion against it could only pass by INV-9 being broken.
          for ((i=1; i<=\$#; i++)); do
              if [[ "\${!i}" == "--reposd-dir" ]]; then
                  j=\$((i+1)); cp -r "\${!j}" "$d/reposd-capture"
                  echo "\${!j}" > "$d/reposd-path"
              fi
          done
          echo "$o2"; exit $rc2
      fi ;;
  *dup*|*update*) echo "1 packages to upgrade."; echo "( 1/1) Installing: demo-1.0.x86_64 [...done]"; exit 0 ;;
  *clean*) exit 0 ;;
  *) exit 0 ;;
esac
EOF
    chmod +x "$d/zypper"
}
dl_calls() { wc -l < "$1/dl-calls" 2>/dev/null | tr -d ' '; }

echo "TEST: a transfer failure recovers via the CDN and says so (ONEUP-0094 INV-7)"
d=$(mktemp -d); setup_common "$d"
mk_recovery_zypper "$d" "Preloading: demo-1.0.x86_64.rpm [end of response with 999 bytes missing]" 1 \
                        "Preloading: demo-1.0.x86_64.rpm [done]" 0
# INV-4's before-picture. Listing AND digests: the digests name each .repo, so the listing
# is what covers a non-.repo file being added or removed.
repos_before="$(ls -1 "$d/repos.d"; md5sum "$d/repos.d"/*.repo)"
out=$(run_engine "$d" --steps=system)
check        "the step succeeds after the retry"      "@@STEP_END@@|system|ok" "$out"
check        "and the user is told how"               "@@HINT@@|download-recovered" "$out"
check        "the hint names the CDN in plain words"  "content delivery network" "$out"
check_eq "the download pass ran exactly twice" "2" "$(dl_calls "$d")"
# INV-6's behavioural half: the count of system_txn_argv callers cannot see a retry that
# inlines its own argv, but this can — the flag must reach BOTH passes, or the engine
# downloads one set of packages and installs another.
check_eq "both the retry download and the commit carry --reposd-dir" "2" "$(grep -c -- '--reposd-dir' "$d/argv.log")"
# INV-3 / INV-5 / INV-10: the alias is the cache key, so it must survive the rewrite.
if grep -q '^\[download.opensuse.org-oss\]' "$d/reposd-capture/oss.repo"; then
    echo "  ok   - the repository alias is unchanged (the package cache is kept)"; PASS=$((PASS+1))
else
    echo "  FAIL - the rewrite renamed the alias, which moves the package cache"; FAIL=$((FAIL+1))
fi
check        "the openSUSE baseurl points at the CDN" \
    "baseurl=http://downloadcontentcdn.opensuse.org/tumbleweed/repo/oss/" "$(cat "$d/reposd-capture/oss.repo")"
check        "the third-party baseurl is untouched" \
    "baseurl=https://ftp.gwdg.de/pub/linux/misc/packman/suse/openSUSE_Tumbleweed/" "$(cat "$d/reposd-capture/packman.repo")"
# INV-4: the real directory is never written to. A rewrite applied in place instead of to
# a copy would permanently repoint the user's machine at one host.
check_eq "the real repository directory was never modified" "$repos_before" "$(ls -1 "$d/repos.d"; md5sum "$d/repos.d"/*.repo)"
# INV-9: the temporary directory does not outlive the run — success path.
if [[ ! -e "$(cat "$d/reposd-path")" ]]; then
    echo "  ok   - the temporary repository directory is gone (success path)"; PASS=$((PASS+1))
else
    echo "  FAIL - a temporary repository directory leaked into /tmp"; FAIL=$((FAIL+1))
fi
rm -rf "$d"

echo "TEST: recovery is attempted once, and names the package when it fails (ONEUP-0094 INV-2, INV-11)"
d=$(mktemp -d); setup_common "$d"
mk_recovery_zypper "$d" "Preloading: demo-1.0.x86_64.rpm [end of response with 999 bytes missing]" 1 \
                        "Preloading: other-2.0.x86_64.rpm [end of response with 999 bytes missing]" 1
out=$(run_engine "$d" --steps=system)
check        "a failed recovery still fails the step"  "@@STEP_END@@|system|fail" "$out"
check_eq "recovery is attempted exactly once, never in a loop" "2" "$(dl_calls "$d")"
# ONEUP-0094 INV-11: the name comes from the FIRST attempt, which only the snapshot still holds —
# the retry's `tee` truncated the live log.
check        "the hint names the package from the first attempt" \
    "Could not download demo-1.0.x86_64.rpm" "$out"
check_absent "and not the generic connection advice" \
    "check your internet connection" "$out"
reposd=$(cat "$d/reposd-path" 2>/dev/null)
if [[ -n "$reposd" && ! -e "$reposd" ]]; then
    echo "  ok   - the temporary repository directory is gone (failure path)"; PASS=$((PASS+1))
else
    echo "  FAIL - a temporary repository directory leaked after a failed recovery"; FAIL=$((FAIL+1))
fi
rm -rf "$d"

echo "TEST: recovery only fires on a transfer-shaped failure (ONEUP-0094 INV-1)"
# (a) a signature in NEITHER list — only the positive test can suppress recovery here.
d=$(mktemp -d); setup_common "$d"
mk_recovery_zypper "$d" "Installation aborted by user" 1 "unused" 0
out=$(run_engine "$d" --steps=system)
check        "a non-transfer failure fails the step"   "@@STEP_END@@|system|fail" "$out"
check        "an unrecognised failure gets the generic hint (ONEUP-0338)" "@@HINT@@|system-failed" "$out"
check_eq "no retry for a failure recovery cannot help" "1" "$(dl_calls "$d")"
rm -rf "$d"
# (b) BOTH signatures present — the exclusion must still win, which a single-signature
# fixture can never show.
d=$(mktemp -d); setup_common "$d"
mk_recovery_zypper "$d" "Preloading: demo.rpm [end of response with 999 bytes missing]
No space left on device" 1 "unused" 0
out=$(run_engine "$d" --steps=system)
check_eq "the exclusion wins when both signatures appear" "1" "$(dl_calls "$d")"
check        "and the disk-full hint still reaches the user" "Ran out of disk space" "$out"
rm -rf "$d"
# (c) ONEUP-0422: a package NAME is not a signature. The exclusion's bare `conflict`
# matched perl-Dist-CheckConflicts in the plan, which stopped a real 404 recovering.
d=$(mktemp -d); setup_common "$d"
mk_recovery_zypper "$d" "The following package is going to be upgraded:
  perl-Dist-CheckConflicts
Preloading: demo.rpm [Error: The requested URL returned error: 404, trying next mirror.]" 1 "unused" 0
out=$(run_engine "$d" --steps=system)
check_eq "a package named like a conflict does not stop recovery" "2" "$(dl_calls "$d")"
rm -rf "$d"

echo "TEST: a stop is not answered with another download (ONEUP-0094 INV-8)"
d=$(mktemp -d); setup_common "$d"
# The mock creates the stop request itself: stop_pending's staleness rule is
# `$stop_file -nt $run_state`, so a stop file touched before the engine starts is OLDER
# than the run.state the engine writes and would never register.
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *refresh*) exit 0 ;;
  *download-only*)
      echo "call" >> "$d/dl-calls"
      touch "$d/stop.request"
      echo "Preloading: demo-1.0.x86_64.rpm [end of response with 999 bytes missing]"
      exit 1 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(ONEUP_STOP_FILE="$d/stop.request" run_engine "$d" --steps=system)
check_eq "a user who pressed Stop is not given a second download" "1" "$(dl_calls "$d")"
rm -rf "$d"

echo "TEST: nothing to redirect means no retry (ONEUP-0094 §6, first row)"
d=$(mktemp -d); setup_common "$d"
# A machine on a purely local mirror: no download.opensuse.org baseurl anywhere.
rm -f "$d/repos.d/oss.repo"
mk_recovery_zypper "$d" "Preloading: demo.rpm [end of response with 999 bytes missing]" 1 "unused" 0
out=$(run_engine "$d" --steps=system)
check_eq "recovery declines when there is no openSUSE baseurl to redirect" "1" "$(dl_calls "$d")"
check        "the original failure is still reported"  "@@STEP_END@@|system|fail" "$out"
rm -rf "$d"

echo "TEST: no privileged call escapes the drop-in unnoticed (ONEUP-0092 INV-2, INV-3)"
# Structural, and deliberately so. ONEUP-0092 was three call sites the sudoers rule did not
# grant, and nothing behavioural can catch the FOURTH one: a new `sudo …` line is correct
# code that simply prompts, and only a passwordless user ever finds out.
#
# Anchored to command position. The obvious pattern, `grep -cE '\bsudo(_capture)? '`,
# returns more than twice as many here, because the engine discusses sudo constantly in comments — a
# count dominated by prose fails on a reworded comment, which teaches the next person to
# bump the number instead of reading it. Two things it still cannot see, so that nobody
# reads it as complete: a sudo inside a pipeline or substitution, and two calls on one line.
n=$(grep -cE '^[[:space:]]*(sudo|sudo_capture) ' "$BASH_ENGINE")
if [[ "$n" == "29" ]]; then
    echo "  ok   - the engine has its known 29 privileged call sites"; PASS=$((PASS+1))
else
    echo "  FAIL - privileged call sites moved: $n, expected 29. A NEW one needs a matching"; FAIL=$((FAIL+1))
    echo "         entry in auth_cmnds, or passwordless silently starts prompting again."
fi
# The shared-definition halves. Each array is written once and read by both the call site
# and the rule that grants it, so a respelling on either side cannot drift unnoticed.
# Comments stripped for the reason above.
stripped=$(grep -vE '^[[:space:]]*#' "$BASH_ENGINE")
for pair in "REFRESH_SUDO_ARGV:6" "CACHE_DU_ARGV:5"; do
    var="${pair%%:*}"; want="${pair##*:}"
    got=$(grep -c "$var" <<<"$stripped")
    check_eq "$var is referenced $want times (definition, checks, rule, call sites)" "$want" "$got"
done

# The same two guarantees against the Python engine. The Bash rows above stay as long as
# the frozen fallback ships.
PYENGINE="$REPO_ROOT/oneup/engine"
py_stripped=$(grep -rhvE '^[[:space:]]*#' "$PYENGINE"/*.py)
# A UNION, because the Bash pattern above is one: it counts raw `sudo` lines AND every
# call of a helper that puts `sudo` in front itself — `privilege.sudo`, its streaming
# form `sudo_argv`, and `root`, `root_argv` and `root_stream`, which run an operation
# from rootops.py's table (ONEUP-0249). Counting sudo-headed argvs alone yields a figure
# that CANNOT MOVE when a new privileged call lands, which is the whole failure this
# check exists to catch. Two things it still cannot see, so nobody reads it as
# complete: an argv assembled in a variable, and two calls on one line.
# A new table ROW is a new privileged shape too, and the INV-4 scenario below pins the
# table's operations. Raise the count only once auth_cmnds grants the new call's shape,
# or the call never runs on the sudo route, as `restart_services` never does.
pn=$(( $(grep -c '\["sudo"' <<<"$py_stripped") \
     + $(grep -cE 'privilege\.(sudo|root)(_argv|_stream)?\(' <<<"$py_stripped") ))
if [[ "$pn" == "41" ]]; then
    echo "  ok   - the Python engine has its known 41 privileged call sites"; PASS=$((PASS+1))
else
    echo "  FAIL - privileged call sites moved: $pn, expected 41. A NEW one needs a matching"; FAIL=$((FAIL+1))
    echo "         entry in auth_cmnds, or passwordless silently starts prompting again."
fi
# ONEUP-0249 INV-4: only the calls the spec keeps off the table build their own argv —
# sudo itself (validate, keep-alive, the auth probe), the grant and revoke, and the
# download pass's guard or wrapper. A call site that goes back to a hand-built argv
# moves this count while leaving the total above alone.
raw=$(( $(grep -c '\["sudo"' <<<"$py_stripped") \
      + $(grep -cE 'privilege\.sudo(_argv)?\(' <<<"$py_stripped") ))
if [[ "$raw" == "12" ]]; then
    echo "  ok   - only the 12 calls ONEUP-0249 §4.2 excludes bypass rootops.py"; PASS=$((PASS+1))
else
    echo "  FAIL - $raw calls bypass rootops.py, expected 12. A root command belongs in its"; FAIL=$((FAIL+1))
    echo "         table, or the service route runs something else (ONEUP-0249 INV-4)."
fi
# The shared-argv halves, one row each: each constant is written once and read by both
# the call site and the rule that grants it, so neither side can be respelled alone.
for pair in "REFRESH_SUDO_ARGV:3" "CACHE_DU_ARGV:5"; do
    var="${pair%%:*}"; want="${pair##*:}"
    got=$(grep -c "$var" <<<"$py_stripped")
    check_eq "$var is referenced $want times in oneup/engine/" "$want" "$got"
done

# ---------------------------------------------------------------------------
echo "TEST: a per-call deadline fires on a step other than the repo refresh (§4.3.2)"
# An ADDITION under §4.4, not a replacement: v1 has no budget outside refresh_repos, so
# this scenario is asserted against the Python engine only.
#
# `flatpak remote-ls --updates` reaches every configured remote. The mock below accepts
# the call and then never answers, which is the shape a real dead remote takes: without a
# budget the step never ends, so a scenario that merely "takes longer" would not
# distinguish the two engines — it hangs the suite against one of them.
if ! is_python_engine; then
    echo "  SKIP - the per-call deadline is the Python engine's; this run drives another engine"
else
    d=$(mktemp -d); setup_common "$d"
    cat > "$d/flatpak" <<'FLATPAK_EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)   printf 'flathub\t\n'; exit 0 ;;          # the count asks each remote
  *remote-ls*) touch "$0.asked"; sleep 300 ;;           # accepts, never answers
  *) exit 0 ;;
esac
FLATPAK_EOF
    chmod +x "$d/flatpak"
    started=$(date +%s)
    out=$(ONEUP_FLATPAK_TIMEOUT=1 run_engine "$d" --steps=flatpak)
    elapsed=$(( $(date +%s) - started ))
    # Without this the scenario passes vacuously when no query is made at all.
    check_eq "the never-answering query was actually made" "yes" \
             "$([[ -e "$d/flatpak.asked" ]] && echo yes || echo no)"
    if (( elapsed < 60 )); then
        echo "  ok   - the budget ended a query that would never answer (${elapsed}s)"; PASS=$((PASS+1))
    else
        echo "  FAIL - the query was not bounded (${elapsed}s)"; FAIL=$((FAIL+1))
    fi
    check "the step still completes rather than failing" \
          "@@STEP_END@@|flatpak|ok" "$out"
    rm -rf "$d"
fi

# ---------------------------------------------------------------------------
# A killed process still answers `kill -0` until its new parent reaps it, so give it a while.
gone_within() {  # pid, tenths of a second
    local i
    for ((i = 0; i < $2; i++)); do kill -0 "$1" 2>/dev/null || return 0; sleep 0.1; done
    return 1
}

echo "TEST: a bounded query does not outlive an engine stopped by a signal (ONEUP-0425)"
# The query runs in its own session, so a signal to the engine's group misses it, and the
# budget's kill_group ran only on expiry. A SIGTERM mid-query left it running unbounded
# (security.md §2.4).
if ! is_python_engine; then
    echo "  SKIP - the per-call deadline is the Python engine's; this run drives another engine"
else
    d=$(mktemp -d); setup_common "$d"
    write_term_engine "$d"
    cat > "$d/flatpak" <<'FLATPAK_EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)   printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*) echo "$PPID" > "$0.engine"; echo "$$" > "$0.query"; exec sleep 300 ;;
  *) exit 0 ;;
esac
FLATPAK_EOF
    chmod +x "$d/flatpak"
    ONEUP_FLATPAK_TIMEOUT=120 run_engine "$d" --steps=flatpak >/dev/null 2>&1 &
    runner=$!
    for _ in $(seq 1 100); do [[ -s "$d/flatpak.query" ]] && break; sleep 0.1; done
    query=$(cat "$d/flatpak.query" 2>/dev/null)
    if [[ -z "$query" ]]; then
        echo "  FAIL - the query was never made"; FAIL=$((FAIL+1))
        for p in $(survivors_of "$d"); do kill -9 "$p" 2>/dev/null; done
        wait "$runner" 2>/dev/null
    else
        stopped_at=$SECONDS
        "$d/term-engine" "$d/flatpak.engine" 2>/dev/null
        wait "$runner" 2>/dev/null
        # An engine that waits out the query first also leaves none behind (ONEUP-0623).
        took=$((SECONDS - stopped_at))
        check_eq "the stop does not wait for the query" "yes" "$( ((took < 15)) && echo yes || echo "no: ${took}s")"
        if ! gone_within "$query" 50; then
            echo "  FAIL - the query outlived the stopped engine"; FAIL=$((FAIL+1))
            for p in $(survivors_of "$d"); do kill -9 "$p" 2>/dev/null; done
        else
            echo "  ok   - the query went with the engine"; PASS=$((PASS+1))
        fi
    fi
    rm -rf "$d"
fi

# ---------------------------------------------------------------------------
echo "TEST: --check's early Flatpak query does not outlive a check stopped mid-system (ONEUP-0413)"
# The check starts the Flatpak queries before the system count, so a signal during the
# system count meets queries nobody is waiting on yet. They run in their own session, so
# only the check's own clean-up can end them (security.md §2.4).
if ! is_python_engine; then
    echo "  SKIP - the overlapped check is the Python engine's; this run drives another engine"
else
    d=$(mktemp -d); setup_common "$d"
    write_term_engine "$d"
    cat > "$d/flatpak" <<'FLATPAK_EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)   printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*) echo "$$" > "$0.query"; exec sleep 300 ;;
  *) exit 0 ;;
esac
FLATPAK_EOF
    cat > "$d/zypper" <<'ZYPPER_EOF'
#!/usr/bin/env bash
echo "$PPID" > "$0.engine"; exec sleep 300
ZYPPER_EOF
    chmod +x "$d/flatpak" "$d/zypper"
    ONEUP_FLATPAK_TIMEOUT=120 run_engine "$d" --check --steps=system,flatpak >/dev/null 2>&1 &
    runner=$!
    for _ in $(seq 1 100); do
        [[ -s "$d/flatpak.query" && -s "$d/zypper.engine" ]] && break; sleep 0.1
    done
    query=$(cat "$d/flatpak.query" 2>/dev/null)
    if [[ -z "$query" || ! -s "$d/zypper.engine" ]]; then
        echo "  FAIL - the check never reached its system count with a query open"
        FAIL=$((FAIL+1))
        for p in $(survivors_of "$d"); do kill -9 "$p" 2>/dev/null; done
        wait "$runner" 2>/dev/null
    else
        stopped_at=$SECONDS
        "$d/term-engine" "$d/zypper.engine" 2>/dev/null
        wait "$runner" 2>/dev/null
        took=$((SECONDS - stopped_at))                              # ONEUP-0623, as above
        check_eq "the stop does not wait for the queries" "yes" "$( ((took < 15)) && echo yes || echo "no: ${took}s")"
        if ! gone_within "$query" 50; then
            echo "  FAIL - the Flatpak query outlived the stopped check"; FAIL=$((FAIL+1))
            for p in $(survivors_of "$d"); do kill -9 "$p" 2>/dev/null; done
        else
            echo "  ok   - the Flatpak query went with the check"; PASS=$((PASS+1))
        fi
    fi
    rm -rf "$d"
fi

# ---------------------------------------------------------------------------
echo "TEST: --check's Flatpak count has the same per-call deadline (ONEUP-0387)"
# The run's count was bounded and the check's was not, so a dead remote hung the
# weekly check and the tray's. The mock answers after 20 s rather than never, so an
# unbounded engine fails this scenario instead of hanging the suite.
if ! is_python_engine; then
    echo "  SKIP - the per-call deadline is the Python engine's; this run drives another engine"
else
    d=$(mktemp -d); setup_common "$d"
    cat > "$d/flatpak" <<'FLATPAK_EOF'
#!/usr/bin/env bash
case "$*" in
  *remotes*)   printf 'flathub\t\n'; exit 0 ;;
  *remote-ls*) touch "$0.asked"; sleep 20 ;;            # accepts, answers too late
  *) exit 0 ;;
esac
FLATPAK_EOF
    chmod +x "$d/flatpak"
    started=$(date +%s)
    out=$(ONEUP_FLATPAK_TIMEOUT=1 run_engine "$d" --check --steps=flatpak)
    elapsed=$(( $(date +%s) - started ))
    check_eq "the slow query was actually made" "yes" \
             "$([[ -e "$d/flatpak.asked" ]] && echo yes || echo no)"
    if (( elapsed < 15 )); then
        echo "  ok   - the budget ended the check's query (${elapsed}s)"; PASS=$((PASS+1))
    else
        echo "  FAIL - the check's query was not bounded (${elapsed}s)"; FAIL=$((FAIL+1))
    fi
    check "the remote it gave up on is named, not counted as up to date" \
          "@@CHECK_UNKNOWN@@|flatpak|flatpak-remotes-unreachable|flathub" "$out"
    rm -rf "$d"
fi

# ---------------------------------------------------------------------------
# ONEUP-0176: three gaps in the Python engine's process and state layer, each driven
# directly through the module because none has an argv that reaches it on demand. The
# snippet prints the suite's own `ok` / `FAIL` lines, which are counted here.
echo "TEST: the Python engine's process layer survives its three edge cases (ONEUP-0176)"
if ! command -v python3 >/dev/null; then
    echo "  SKIP - python3 is absent"
else
    py_out=$(cd "$REPO_ROOT" && python3 - 2>&1 <<'PY_EOF'
import io, subprocess, sys, tempfile
from pathlib import Path
from oneup.engine import proc, runstate

def report(name, good):
    print(("  ok   - " if good else "  FAIL - ") + name)

# 1. One character the console cannot encode is a UnicodeEncodeError — a ValueError —
#    and used to latch console_gone, silencing every marker after it.
console = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
mirror = runstate._Mirror(console, io.StringIO())
runstate._Mirror.console_gone = False
mirror.write("café\n")
mirror.write("@@STEP_END@@|system|ok\n")
console.flush()
report("an unencodable character does not mark the console gone",
       not runstate._Mirror.console_gone)
report("and the markers after it still reach the window",
       b"@@STEP_END@@|system|ok" in console.buffer.getvalue())
runstate._Mirror.console_gone = False

# 2. A full disk under the transaction log must not unwind the read loop.
real_out = proc.markers.out
proc.markers.out = lambda text: None
try:
    rc = proc.stream_filtered(["printf", "a\\nb\\n"], step="system", phase="commit",
                              log=Path("/dev/full"), append=True)
    report("a transaction log on a full disk does not stop the run", rc == 0)
except OSError as exc:
    report(f"a transaction log on a full disk does not stop the run ({exc})", False)

# 3. A deadline that fires after the child has exited is not a timeout, and must not
#    signal a group whose pid has been reaped. A slow reap stands in for the scheduler.
killed = []
real_kill, real_wait = proc.kill_group, subprocess.Popen.wait
proc.kill_group = lambda pid: killed.append(pid)
scratch = tempfile.TemporaryDirectory()
def slow_wait(self, *a, **k):
    import time; time.sleep(2.5)        # past the budget, with the child long gone
    return real_wait(self, *a, **k)
subprocess.Popen.wait = slow_wait
try:
    rc = proc.stream_filtered(["true"], step="flatpak", phase="commit",
                              log=Path(scratch.name) / "log", append=True,
                              deadline=2)   # ample for `true` to exit
finally:
    scratch.cleanup()
    subprocess.Popen.wait = real_wait
    proc.kill_group = real_kill
    proc.markers.out = real_out
report("a child that finished inside its budget is not reported as a timeout",
       rc == 0)
report("and the watchdog signals nothing once the child has exited", not killed)
PY_EOF
)
    echo "$py_out"
    PASS=$((PASS + $(grep -c '^  ok   - ' <<<"$py_out")))
    FAIL=$((FAIL + $(grep -c '^  FAIL - ' <<<"$py_out")))
    # A snippet that died part-way must not read as a clean pass: it reports five lines.
    if (( $(grep -c '^  \(ok  \|FAIL\) - ' <<<"$py_out") != 5 )); then
        echo "  FAIL - the snippet did not report all five checks"; FAIL=$((FAIL+1))
    fi
fi

# ---------------------------------------------------------------------------
echo "TEST: the pre-push hook scans for secrets, then gates what the push carries, in the right mode (ONEUP-0114, ONEUP-0216)"
# local-CI.sh owns what each gate IS; the hook decides WHICH MODE to ask for, WHICH COMMITS
# it gates, and hands the push to the secret scan first (ONEUP-0216). Those decisions are
# the whole of what there is to lock here. Two real ranges from this repo's history stand
# for the two modes: 090a11b changes README.md and ROADMAP.md and nothing else, 16153cc
# changes update_system.sh and two .py files among its markdown.
#
# No gate and no scan actually run. ONEUP_PREPUSH_GATE is the hook's test seam: it is run
# as `<seam> <tip> <mode>` in place of the checkout and local-CI.sh. ANTS_GLOBAL_HOOKS
# points the secret scan at a stub, so the real machine-wide hook and gitleaks are never
# reached (testing.md §2). GIT_DIR points at the real object store, so the ranges resolve
# against real history rather than a fixture.
REPO="$REPO_ROOT"
if ! git -C "$REPO" cat-file -e '090a11b~1^{commit}' 2>/dev/null ||
   ! git -C "$REPO" cat-file -e '16153cc~1^{commit}' 2>/dev/null; then
    # A shallow clone carries the hook but not the history it is probed against. The skip
    # is LOUD for ONEUP-0068's reason: a silent one lets the selection go inert unnoticed.
    echo "  SKIP - the hook probe needs full history; this clone lacks those commits"
else
    hookd=$(mktemp -d)
    # shellcheck disable=SC2016  # the single quotes are the point: the text is the stub's own code.
    printf '#!/usr/bin/env bash\nprintf "STUB-TIP[%%s]\\nSTUB-CI[%%s]\\n" "$1" "$2"\n' > "$hookd/gate"
    mkdir "$hookd/global"
    # The stub scan reports its arguments and the refs it was handed, then exits with
    # $STUB_SECRETS_RC so the refusal path can be driven too.
    # shellcheck disable=SC2016  # the single quotes are the point: the text is the stub's own code.
    printf '#!/usr/bin/env bash\nprintf "STUB-SECRETS[%%s]\\n" "$*"\nsed "s/^/STUB-REF /"\nexit "${STUB_SECRETS_RC:-0}"\n' \
        > "$hookd/global/pre-push"
    # A hook that ignores the seam and gates the working tree lands here instead. $hookd is
    # the work tree of every probe, so the real local-CI.sh (which runs this suite, which
    # runs this probe) can never be reached: a regression fails an assertion, it cannot
    # recurse.
    printf '#!/usr/bin/env bash\nprintf "UNGATED-WORKING-TREE[%%s]\\n" "$*"\n' > "$hookd/local-CI.sh"
    chmod +x "$hookd/gate" "$hookd/global/pre-push" "$hookd/local-CI.sh"
    hook_probe() {   # $1 = the tip being pushed, $2 = what the remote already has
        printf 'refs/heads/probe %s refs/heads/probe %s\n' "$1" "$2" |
            (cd "$hookd" && GIT_DIR="$REPO/.git" GIT_WORK_TREE="$hookd" ONEUP_PREPUSH_GATE="$hookd/gate" \
            ANTS_GLOBAL_HOOKS="$hookd/global" bash "$REPO/githooks/pre-push" origin 2>&1)
    }
    check "a markdown-only push runs only the markdown gates" \
        "STUB-CI[--docs]" "$(hook_probe 090a11b '090a11b~1')"
    out=$(hook_probe 16153cc '16153cc~1')
    check "a push that touches code runs the whole suite" "STUB-CI[]" "$out"
    # §5 of the machine-wide local-gate.md: the gate answers for the PUSHED commit. The
    # probe pushes a commit that is not HEAD, so a hook gating the working tree would
    # hand over some other sha, or none.
    check_absent "the working tree is never gated in place of the pushed commit (ONEUP-0216)" \
        "UNGATED-WORKING-TREE" "$out"
    check "the gate is given the pushed commit, not HEAD (ONEUP-0216)" \
        "STUB-TIP[$(git -C "$REPO" rev-parse 16153cc)]" "$out"
    check "the secret scan is handed the remote (ONEUP-0216)" \
        "STUB-SECRETS[--secrets-only origin]" "$out"
    check "the secret scan is handed the pushed refs (ONEUP-0216)" \
        "STUB-REF refs/heads/probe 16153cc refs/heads/probe 16153cc~1" "$out"
    # A scan that finds something must stop the push before any gate runs.
    rc=0
    out=$(STUB_SECRETS_RC=1 hook_probe 16153cc '16153cc~1') || rc=$?
    check_eq "a failed secret scan refuses the push (ONEUP-0216)" "1" "$rc"
    check_absent "a failed secret scan runs no gate (ONEUP-0216)" "STUB-CI[" "$out"
    check_absent "a failed secret scan gates nothing, not even the working tree (ONEUP-0216)" \
        "UNGATED-WORKING-TREE" "$out"
    # The fail-safe direction. A new remote branch has no base to diff against, so the hook
    # must fall back to the full run rather than guess: a wrong guess costs time, never
    # coverage, and that is the only safe way round for a gate.
    check "a new remote branch falls back to the whole suite" \
        "STUB-CI[]" "$(hook_probe 090a11b 0000000000000000000000000000000000000000)"
    # A rename from code to markdown. Git's rename detection makes `--name-only` print the
    # new name alone, so x.py -> x.md once read as markdown-only (ONEUP-0402). History has
    # no such commit, so a throwaway repository stands in for it.
    rend="$hookd/rename-repo"
    mkdir "$rend" && git -C "$rend" init -q
    printf 'x = 1\n' > "$rend/x.py"
    git -C "$rend" add x.py
    git -C "$rend" -c user.name=t -c user.email=t@t commit -q -m base
    git -C "$rend" mv x.py x.md
    git -C "$rend" -c user.name=t -c user.email=t@t commit -q -m rename
    out=$(printf 'refs/heads/probe %s refs/heads/probe %s\n' \
              "$(git -C "$rend" rev-parse HEAD)" "$(git -C "$rend" rev-parse HEAD~1)" |
          (cd "$hookd" && GIT_DIR="$rend/.git" GIT_WORK_TREE="$hookd" ONEUP_PREPUSH_GATE="$hookd/gate" \
           ANTS_GLOBAL_HOOKS="$hookd/global" bash "$REPO/githooks/pre-push" origin 2>&1))
    check "a push renaming code to markdown runs the whole suite (ONEUP-0402)" "STUB-CI[]" "$out"
    # ONEUP-0591, ONEUP-0617: a commit made, or a file changed, while the gates run. The
    # stand-in checkout's gate does it; over HTTPS git would send the newer commit.
    # "elsewhere" pushes a branch that is not checked out, so its gates run in a checkout of
    # their own and only the check on the pushed branch can see it move (ONEUP-0621).
    for during in commit edit switch elsewhere nothing; do
        mved="$hookd/moved-$during"
        mkdir "$mved" && git -C "$mved" init -q -b probe
        # shellcheck disable=SC2016  # the single quotes are the point: each is the stub's own code.
        case $during in
            commit) act='git -c user.name=t -c user.email=t@t commit -q --allow-empty -m late' ;;
            edit)   act='echo late > late.txt' ;;
            # The branch pushed has not moved, and the tree is clean: another one is out.
            switch) act='git switch -q -c other && git -c user.name=t -c user.email=t@t commit -q --allow-empty -m other' ;;
            elsewhere) act='git branch -f probe "$(git -c user.name=t -c user.email=t@t commit-tree -p HEAD -m late "HEAD^{tree}")"' ;;
            *)      act=: ;;
        esac
        printf '#!/usr/bin/env bash\n%s\n' "$act" > "$mved/local-CI.sh"
        git -C "$mved" add . && git -C "$mved" -c user.name=t -c user.email=t@t commit -q -m base
        if [[ $during == elsewhere ]]; then
            git -C "$mved" switch -q -c other
            git -C "$mved" -c user.name=t -c user.email=t@t commit -q --allow-empty -m other
        fi
        rc=0
        out=$(printf 'refs/heads/probe %s refs/heads/probe %s\n' \
                  "$(git -C "$mved" rev-parse probe)" 0000000000000000000000000000000000000000 |
              (cd "$mved" && unset "${!GIT_@}" && XDG_CACHE_HOME="$hookd/cache" ANTS_GLOBAL_HOOKS="$hookd/global" \
               bash "$REPO/githooks/pre-push" origin https://example.invalid/x 2>&1)) || rc=$?
        want=1; [[ $during == nothing ]] && want=0
        check_eq "a push with $during during its gates exits $want" "$want" "$rc"
        if [[ $during == elsewhere ]]; then
            check "the branch moving is the reason given (ONEUP-0621)" \
                "refs/heads/probe moved while the gates ran" "$out"
        fi
    done
    # The seam is a test hook, so a real checkout must ignore it: a leftover
    # ONEUP_PREPUSH_GATE=true once skipped the whole gate (ONEUP-0430). A throwaway repo
    # stands in for a real checkout — it has a githooks/pre-push of its own — and its
    # local-CI.sh is a stub, so the gate that runs is never this suite's own.
    seamd="$hookd/seam-repo"
    mkdir -p "$seamd/githooks" && git -C "$seamd" init -q
    printf '#!/usr/bin/env bash\n' > "$seamd/githooks/pre-push"
    # shellcheck disable=SC2016  # the text is the stub's own code.
    printf '#!/usr/bin/env bash\nprintf "REAL-GATE[%%s]\\nGATED[%%s]\\n" "$*" "$(cat x.py)"\n' > "$seamd/local-CI.sh"
    printf 'x = 1\n' > "$seamd/x.py"
    git -C "$seamd" add . && git -C "$seamd" -c user.name=t -c user.email=t@t commit -q -m base
    printf 'x = 2\n' > "$seamd/x.py"
    git -C "$seamd" -c user.name=t -c user.email=t@t commit -q -am change
    out=$(printf 'refs/heads/probe %s refs/heads/probe %s\n' \
              "$(git -C "$seamd" rev-parse HEAD)" "$(git -C "$seamd" rev-parse HEAD~1)" |
          (cd "$seamd" && XDG_CACHE_HOME="$hookd/cache" ONEUP_PREPUSH_GATE="$hookd/gate" \
           ANTS_GLOBAL_HOOKS="$hookd/global" bash "$REPO/githooks/pre-push" origin 2>&1))
    check_absent "a real checkout ignores the test seam (ONEUP-0430)" "STUB-CI[" "$out"
    check "a real checkout runs its own gate with the seam set (ONEUP-0430)" "REAL-GATE[]" "$out"
    # A relative XDG_CACHE_HOME would put the hook's scratch checkout inside the
    # repository (ONEUP-0536). The edit leaves the tree dirty, so a checkout is needed.
    printf 'x = 3\n' > "$seamd/x.py"
    rc=0
    out=$(printf 'refs/heads/probe %s refs/heads/probe %s\n' \
              "$(git -C "$seamd" rev-parse HEAD)" "$(git -C "$seamd" rev-parse HEAD~1)" |
          (unset "${!GIT_@}"; cd "$seamd" && HOME="$hookd/home" XDG_CACHE_HOME=relcache \
           ANTS_GLOBAL_HOOKS="$hookd/global" bash "$REPO/githooks/pre-push" origin 2>&1)) || rc=$?
    check "an uncommitted edit is not what the gate reads: the commit is (ONEUP-0621)" "GATED[x = 2]" "$out"
    check_eq "and the push of that commit is allowed (ONEUP-0621)" "0" "$rc"
    check "the gate still runs under a relative XDG_CACHE_HOME (ONEUP-0536)" "REAL-GATE[]" "$out"
    check_eq "a relative XDG_CACHE_HOME puts no scratch in the repository (ONEUP-0536)" \
        "absent" "$([[ -e "$seamd/relcache" ]] && echo present || echo absent)"
    # A commit whose exact files already passed a full local-CI.sh run is not gated twice
    # (ONEUP-0552). The secret scan still runs, and a commit with any other files is gated.
    seam_push() {
        printf 'refs/heads/probe %s refs/heads/probe %s\n' \
            "$(git -C "$seamd" rev-parse HEAD)" "$(git -C "$seamd" rev-parse HEAD~1)" |
        (unset "${!GIT_@}"; cd "$seamd" && XDG_CACHE_HOME="$hookd/cache" \
         ANTS_GLOBAL_HOOKS="$hookd/global" bash "$REPO/githooks/pre-push" origin 2>&1)
    }
    mkdir -p "$seamd/.git/ants-gate-passed"
    echo "a probe" > "$seamd/.git/ants-gate-passed/$(git -C "$seamd" rev-parse 'HEAD^{tree}')"
    rc=0; out=$(seam_push) || rc=$?
    check_eq "a commit that already passed is allowed (ONEUP-0552)" "0" "$rc"
    check_absent "a commit that already passed is not gated again (ONEUP-0552)" "REAL-GATE[" "$out"
    check "the hook says so, naming the record (ONEUP-0552)" "already passed the full gates (a probe)" "$out"
    check "it is still scanned for secrets (ONEUP-0552)" "STUB-REF" "$out"
    git -C "$seamd" -c user.name=t -c user.email=t@t commit -q -am third
    check "a commit with other files is gated (ONEUP-0552)" "REAL-GATE[]" "$(seam_push)"
    # A ref list that cannot be read says nothing about what is going out, so HEAD is gated
    # in full. git sends an empty one when there is nothing to push, and a push that only
    # deletes refs sends no commit: neither has anything to gate (ONEUP-0535).
    rend_head=$(git -C "$rend" rev-parse HEAD)
    rend_probe() {   # stdin = the ref lines
        (cd "$hookd" && GIT_DIR="$rend/.git" GIT_WORK_TREE="$hookd" ONEUP_PREPUSH_GATE="$hookd/gate" \
         ANTS_GLOBAL_HOOKS="$hookd/global" bash "$REPO/githooks/pre-push" origin 2>&1)
    }
    out=$(rend_probe <&-)
    check "an unreadable ref list still scans HEAD for secrets (ONEUP-0535)" \
        "STUB-REF HEAD $rend_head" "$out"
    check "an unreadable ref list gates HEAD (ONEUP-0535)" "STUB-TIP[$rend_head]" "$out"
    check "an unreadable ref list runs the whole suite (ONEUP-0535)" "STUB-CI[]" "$out"
    rc=0
    out=$(: | rend_probe) || rc=$?
    check_eq "a push with nothing to send is allowed (ONEUP-0535)" "0" "$rc"
    check_absent "a push with nothing to send runs no gate (ONEUP-0535)" "STUB-CI[" "$out"
    rc=0
    out=$(printf '(delete) %040d refs/heads/gone %s\n' 0 "$rend_head" | rend_probe) || rc=$?
    check_eq "a delete-only push is allowed (ONEUP-0535)" "0" "$rc"
    check_absent "a delete-only push runs no gate (ONEUP-0535)" "STUB-CI[" "$out"
    rm -rf "$hookd"
fi

# ---------------------------------------------------------------------------
echo "TEST: local-CI.sh stops, naming the cause, when it cannot make its log folder (ONEUP-0533)"
# A copy of local-CI.sh in an otherwise empty folder, so no suite can run from it.
d=$(mktemp -d)
cp "$REPO_ROOT/local-CI.sh" "$d/"
: > "$d/a-file"   # no folder can be made below a file
rc=0
out=$(XDG_STATE_HOME="$d/a-file" HOME="$d/home" bash "$d/local-CI.sh" --docs 2>&1) || rc=$?
check_eq "it exits 2" "2" "$rc"
check "it names the folder it could not make" \
    "cannot make a log folder under $d/a-file/oneup-ci" "$out"
check_absent "it runs no gate" "==>" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: local-CI.sh's colour check reads each window file afresh (ONEUP-0534)"
# Every other gate fails in this folder, which holds nothing for them. Only INV-5's own
# report is read.
d=$(mktemp -d); mkdir -p "$d/oneup/gui"
cp "$REPO_ROOT/local-CI.sh" "$d/"
printf '/* a comment nobody closed\n' > "$d/oneup/gui/a.py"
# rgba literals: every awk reports these, and release.yml's awk is not this machine's.
printf 'C = "rgba(255, 0, 0, 1)"\n' > "$d/oneup/gui/b.py"
printf '_OPEN = dict(\n' > "$d/oneup/gui/c.py"
printf 'D = "rgba(0, 255, 0, 1)"\n' > "$d/oneup/gui/d.py"
out=$(HOME="$d/home" XDG_STATE_HOME="$d/state" XDG_CACHE_HOME="$d/cache" \
      bash "$d/local-CI.sh" 2>&1)
check "a colour after a file with an unclosed comment is reported" "oneup/gui/b.py:1:" "$out"
check "a colour after a file with an unclosed palette is reported" "oneup/gui/d.py:1:" "$out"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: local-CI.sh runs the static gates beside the window passes and loses no result (ONEUP-0552)"
# A copy of local-CI.sh over stub gates that all pass, except the one STUB_FAIL names. The
# stub window suite passes only once the stub shellcheck has run, so it passes only if the
# two overlap.
d=$(mktemp -d); mkdir -p "$d/bin" "$d/tests" "$d/oneup/gui" "$d/packaging/rpm" "$d/packaging/obs" "$d/data"
cp "$REPO_ROOT/local-CI.sh" "$d/"
: > "$d/updater.py"; : > "$d/bump.py"; : > "$d/oneup/gui/a.py"
printf 'APP_VERSION = "1.2.3"\n' > "$d/oneup/__init__.py"
printf 'Version: 1.2.3\n%%changelog\n* Thu Jan 01 2026 n - 1.2.3\n' > "$d/packaging/rpm/oneup.spec"
printf '<p name="versionformat">1.2.3</p>\n<p name="revision">v1.2.3</p>\n' > "$d/packaging/obs/_service"
printf '<release version="1.2.3"/>\n' > "$d/data/za.co.antsprojectshub.OneUp.metainfo.xml"
printf '## [1.2.3] - 2026-01-01\n' > "$d/CHANGELOG.md"
printf 'exit 0\n' > "$d/tests/run-tests.sh"
for suite in parsers-test self-update-test theme-file-test bump-test docs-check; do
    : > "$d/tests/$suite.py"
done
cat > "$d/tests/service-test.py" <<'STUB'
import os, sys
if os.environ.get("STUB_FAIL") == "edit":
    open("stray", "w").close()
sys.exit(77 if os.environ.get("STUB_FAIL") == "skip" else 0)
STUB
for gate in imports-test i18n-check; do
    printf 'import os, sys\nif os.environ.get("STUB_FAIL") == "%s":\n    print("  FAIL - STUB-%s")\n    sys.exit(1)\nsys.exit(77 if os.environ.get("STUB_FAIL") == "%s-skip" else 0)\n' \
        "$gate" "$gate" "$gate" > "$d/tests/$gate.py"
done
cat > "$d/tests/gui-smoke.py" <<'STUB'
import os, sys, time
for _ in range(100):
    if os.path.exists("shellcheck-ran"):
        sys.exit(0)
    time.sleep(0.1)
print("  FAIL - the static gates did not run beside the window pass")
sys.exit(1)
STUB
cat > "$d/bin/shellcheck" <<'STUB'
#!/usr/bin/env bash
: > shellcheck-ran
# STUB_FAIL=no-result: a folder where the gates' exit status goes, so none can be written.
if [[ ${STUB_FAIL:-} == no-result ]]; then
    for logs in "$XDG_STATE_HOME"/oneup-ci/*/; do   # this run's, beside those of failed ones
        mkdir "${logs}static_gates.out.rc" 2>/dev/null
    done
fi
[[ ${STUB_FAIL:-} == shellcheck ]] || exit 0
echo "STUB-shellcheck-says-why"
exit 1
STUB
for tool in ruff zizmor desktop-file-validate appstreamcli xmllint; do
    printf '#!/usr/bin/env bash\nexit 0\n' > "$d/bin/$tool"
done
chmod +x "$d/bin/"*
ci_probe() {   # $1 = the gate to fail, empty for none; $2.. = local-CI.sh's arguments
    rm -f "$d/shellcheck-ran"
    (unset "${!GIT_@}" ANTS_GATE_SKIPPED   # the real hook's, when this suite runs under one
     STUB_FAIL="$1" PATH="$d/bin:$PATH" HOME="$d/home" XDG_STATE_HOME="$d/state" \
        PYTHONDONTWRITEBYTECODE=1 bash "$d/local-CI.sh" "${@:2}" 2>&1)
}
rc=0; out=$(ci_probe "") || rc=$?
check_eq "with every gate passing it exits 0" "0" "$rc"
check_eq "each gate is reported once, in the order it always was" \
    "Engine test suite|Engine parser unit tests|System service suite|Self-update suite|Theme file suite|GUI smoke test (offscreen)|Package structure (oneup/)|Translation groundwork (oneup/)|Python compile (updater.py, bump.py, oneup/)|bump.py functional test|Lint|Packaging validation|Version lockstep (six sites must agree)|Documentation|AppImage build — skipped (run with --full; GitHub CI builds + verifies it on a tag push)|" \
    "$(sed -n 's/.*==> \([^\x1b]*\).*/\1/p' <<<"$out" | tr '\n' '|')"
rc=0; out=$(ci_probe shellcheck) || rc=$?
check_eq "a failing lint gate fails the run" "1" "$rc"
check "its own output is printed" "STUB-shellcheck-says-why" "$out"
rc=0; out=$(ci_probe i18n-check) || rc=$?
check_eq "a failing source gate fails the run" "1" "$rc"
check "its FAIL line is printed" "FAIL - STUB-i18n-check" "$out"
rc=0; out=$(ci_probe no-result) || rc=$?
check_eq "gates that leave no result fail the run" "1" "$rc"
check "and are named" "static_gates did not finish" "$out"

echo "TEST: local-CI.sh records the files a full run passed, for the pre-push hook, and no others (ONEUP-0552)"
# The hook skips a commit whose tree has a record, so a record for files that were not
# fully checked would let them out untested.
ci_git() { (unset "${!GIT_@}"; git -C "$d" "$@"); }
records() { ls "$d/.git/ants-gate-passed" 2>/dev/null; }
printf '%s\n' shellcheck-ran home state __pycache__ > "$d/.gitignore"
ci_git init -q
ci_probe "" --docs >/dev/null
check_eq "a --docs run leaves no record" "" "$(records)"
ci_probe shellcheck >/dev/null
check_eq "a failed run leaves no record" "" "$(records)"
ANTS_GATE_SKIPPED="$d/outer-skips"; export ANTS_GATE_SKIPPED
ci_probe skip >/dev/null
unset ANTS_GATE_SKIPPED
check_eq "a run that skipped a gate leaves no record" "" "$(records)"
check_eq "a stub's skip is not reported to the hook running this suite" "absent" \
    "$([[ -e "$d/outer-skips" ]] && echo present || echo absent)"
out=$(ci_probe i18n-check-skip)
check "a skipped translation catalogue check is reported as skipped (ONEUP-0620)" \
    "skip tests/i18n-check.py" "$out"
check_eq "and that run leaves no record (ONEUP-0620)" "" "$(records)"
ci_probe edit >/dev/null
check_eq "a run during which a file changed leaves no record" "" "$(records)"
ci_probe "" >/dev/null
ci_git add -A
check_eq "a full pass records the tree a commit of these files has" "$(ci_git write-tree)" "$(records)"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: the recovery host openSUSE serves is still there (ONEUP-0094 T-1)"
# Network-dependent, so it is opt-in — testing.md §2 forbids a test that depends on the
# state of the machine it runs on, and that includes its connection. local-CI.sh defaults
# it to 1; the release workflow leaves it unset and the pre-push hook passes 0 explicitly,
# because the hook runs local-CI.sh and would otherwise inherit its default (ONEUP-0097).
# So the run that owns T-1 is ./local-CI.sh typed by hand, and only that one. The SKIP is
# LOUD on purpose (ONEUP-0068): an opt-in nobody opts into catches nothing, and a silent
# skip would let recovery go quietly inert the day openSUSE retires the host.
if [[ "${ONEUP_TEST_NETWORK:-0}" == "1" ]]; then
    code=$(curl -s -o /dev/null -m 20 -w '%{http_code}' \
        https://downloadcontentcdn.opensuse.org/tumbleweed/repo/oss/repodata/repomd.xml 2>/dev/null) \
        || code=000   # curl already printed 000 on a failed connect; echoing another doubled it
    if [[ "$code" == "200" ]]; then
        echo "  ok   - downloadcontentcdn.opensuse.org still serves repository metadata"; PASS=$((PASS+1))
    else
        echo "  FAIL - the recovery host answered HTTP $code; download recovery is now inert"; FAIL=$((FAIL+1))
    fi
else
    echo "  SKIP - T-1 needs the network; set ONEUP_TEST_NETWORK=1 to run it"
fi

# ---------------------------------------------------------------------------
echo "TEST: the Python engine runs a full update with PySide6 unimportable (ONEUP-0054 INV-11)"
# ONEUP-0054 gate G5 and the spec's INV-11: the half that becomes root must not
# depend on the half that draws windows. A stub PySide6 earlier on the import path
# than site-packages is what absence looks like from inside the engine -- an
# uninstall would prove the same thing and cannot be asked of a developer's box.
#
# It PINS the Python engine and ignores an inherited ONEUP_ENGINE_CMD: under the
# Bash engine this scenario would pass
# having tested nothing at all, since no Python import happens.
if ! command -v python3 >/dev/null 2>&1; then
    echo "  SKIP - INV-11 needs python3; the Bash engine is unaffected either way"
else
    d=$(mktemp -d); setup_common "$d"
    cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *lr*)      echo " 1 | oss | Main OSS | Yes | (r ) Yes | Yes"; exit 0 ;;
  *refresh*) exit 0 ;;
  *dup*|*update*) echo "Nothing to do."; exit 0 ;;
  *)         exit 0 ;;
esac
EOF
    chmod +x "$d/zypper"
    mkdir -p "$d/noqt"
    # The stub records that it was reached: a guarded import would swallow the error.
    cat > "$d/noqt/PySide6.py" <<EOF
open("$d/qt-imported", "w").close()
raise ImportError("PySide6 is hidden by tests/run-tests.sh (ONEUP-0054 INV-11)")
EOF
    out=$(
        use_python_engine "$d/noqt"
        run_engine "$d" --steps=system,flatpak,firmware,orphans,cache
    )
    check "the run reached its end with no Qt on the import path" \
        "@@DONE@@|ok" "$out"
    check "the system step still completed"  "@@STEP_END@@|system"  "$out"
    check_eq "no module the engine loads imported PySide6" "no" \
        "$([[ -e "$d/qt-imported" ]] && echo yes || echo no)"
    check_absent "the run did not fail on an import" "ModuleNotFoundError" "$out"
    rm -rf "$d"
fi


# ONEUP-0420: with no rpm the multiversion check returned every name unchecked, so the
# removal went ahead blind. No run reaches it end to end: the machine's own rpm is on PATH.
echo "TEST: the multiversion check fails closed when rpm is missing (ONEUP-0420)"
py_case "no rpm is 'could not check', never 'nothing to keep'" '
from oneup.engine import steps
steps.shutil.which = lambda _name: None
got = steps._keep_multiversion(["foo", "kernel-default"])
raise SystemExit(0 if got is None else f"got {got!r}")'

# ONEUP-0558: a step in the label map with no runner is a KeyError part-way through a run.
echo "TEST: every step in the label map has a runner and is on by default (ONEUP-0558)"
py_case "the runners, the default selection and the help list the same steps" '
from oneup.engine import __main__ as engine, steps
keys = list(steps.LABEL)
assert list(engine._DISPATCH) == keys, list(engine._DISPATCH)
assert engine.ALL_STEPS == ",".join(keys), engine.ALL_STEPS
assert "Available: " + ", ".join(keys) + "\n" in engine.usage(), engine.usage()
'

# ONEUP-0433: `enabled=always` is on to zypper (measured with `zypper --reposd-dir … lr`,
# 2026-11-25), and read as off it made a --skip-repo of that source a silent no-op.
echo "TEST: a source is read as switched off exactly when zypper reads it so (ONEUP-0433)"
py_case "always and + are on; never and - are off" '
import os, pathlib
d = pathlib.Path(os.environ["XDG_STATE_HOME"]) / "repos.d"
d.mkdir()
want = {"always": False, "+": False, "never": True, "-": True, "1": False, "0": True}
for n, value in enumerate(want):
    (d / f"r{n}.repo").write_text(f"[r{n}]\nenabled={value}\nbaseurl=file:///x\n")
os.environ["ONEUP_REPOS_DIR"] = str(d)
from oneup.engine import repos
got = {value: repos.repo_switched_off(f"r{n}") for n, value in enumerate(want)}
raise SystemExit(0 if got == want else f"got {got!r}")'

# ONEUP-0433: on the service route a root call that fell back to sudo dropped its own
# sudo flags, so the cleanup re-enable lost its `-n` and could block on a password box.
echo "TEST: a service-route call that falls back to sudo keeps its sudo flags (ONEUP-0433)"
py_case "the fallback call still carries -n" '
from oneup.engine import privilege, route
privilege._ROUTE = route.SERVICE
def fall_back():
    privilege._ROUTE = route.SUDO
    return False
privilege._service_session = fall_back
seen = []
privilege.sudo = lambda argv, flags=(), **_kw: (seen.append(tuple(flags)), (0, ""))[1]
privilege.root("repo-enable", {"alias": "packman"}, flags=("-n",))
raise SystemExit(0 if seen == [("-n",)] else f"got {seen!r}")'

# ONEUP-0433: only the transaction reader turned a signalled child into a shell's 128+N;
# `run` returned -15, so a caller reading 143 as "stopped" would have missed it.
echo "TEST: every child runner reports a signalled child as 128+N (ONEUP-0433)"
py_case "run, run_apart, the streaming run and the bounded run all say 143 for SIGTERM" '
from oneup.engine import proc
argv = ["sh", "-c", "kill -TERM $$"]
got = (proc.run(argv)[0], proc.run_apart(argv)[0], proc.run(argv, stream=True)[0],
       proc.run(argv, deadline=10)[0])
raise SystemExit(0 if got == (143,) * 4 else f"got {got!r}")'

# ONEUP-0422: `Curl` matched libcurl4 in the plan, so a disk-full failure read as one
# source's fault and set off the probe ONEUP-0025 says it must not.
echo "TEST: a package name does not make a failure repo-scoped (ONEUP-0422)"
py_case "libcurl4 beside a full disk is not repo-scoped; zypper's own wording still is" '
from oneup.engine import repos
plan = "The following package is going to be upgraded:\n  libcurl4\n"
disk = (plan + "Retrieving: libcurl4-8.23.0-3.1.x86_64 (OSS) (1/1), 1 KiB\n"
                        "No space left on device\n")
repo = (plan + "Valid metadata not found at specified URL\n")
got = (repos.repo_scoped_failure(disk), repos.repo_scoped_failure(repo))
raise SystemExit(0 if got == (False, True) else f"got {got}")'

echo "TEST: the passwordless rule names system binaries, never the user's PATH (ONEUP-0408)"
# openSUSE puts ~/bin first on PATH, so a ~/bin/zypper used to become a NOPASSWD root
# entry, and the root-owned guard then ran it. Two folders stand in for the two places:
# a "system" one (ONEUP_SYSTEM_PATH) and a user's, first on PATH, holding its own zypper.
sysbin=$(mktemp -d); userbin=$(mktemp -d)
for b in zypper env timeout du; do printf '#!/bin/sh\nexit 0\n' > "$sysbin/$b"; done
printf '#!/bin/sh\nexit 0\n' > "$userbin/zypper"
chmod +x "$sysbin"/* "$userbin/zypper"
py_case "the rule names the system zypper and nothing from the user's PATH (ONEUP-0408)" '
import os
from oneup.engine import actions
scope = actions.auth_cmnds() or ""
sysbin, userbin = os.environ["SYSBIN"], os.environ["USERBIN"]
assert scope.startswith(sysbin + "/zypper,"), scope
assert userbin not in scope, scope
assert userbin not in (actions.download_guard_src() or ""), "the guard names the user copy"
' "ONEUP_SYSTEM_PATH=$sysbin" "PATH=$userbin:$PATH" "SYSBIN=$sysbin" "USERBIN=$userbin"
rm -rf "$sysbin" "$userbin"

echo "TEST: the Bash fallback's rule names system binaries, never the user's PATH (ONEUP-0417)"
# The same defect in update_system.sh, reachable from a terminal. run_engine puts the
# scenario folder first on PATH, so its zypper stands in for the user's ~/bin copy, and
# $sysbin is the system's.
d=$(mktemp -d); setup_common "$d"; sysbin=$(mktemp -d)
for b in zypper env timeout du; do printf '#!/bin/sh\nexit 0\n' > "$sysbin/$b"; done
printf '#!/bin/sh\nexit 0\n' > "$d/zypper"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/visudo"
write_install_mock "$d"
chmod +x "$sysbin"/* "$d/zypper" "$d/visudo"
authfile="$d/oneup-sudoers"
out=$(ONEUP_SYSTEM_PATH="$sysbin" ONEUP_AUTH_FILE="$authfile" \
      run_bash_engine "$d" --grant-auth)
rule=$(cat "$authfile" 2>/dev/null)
check        "the Bash rule names the system zypper"      "= $sysbin/zypper," "$rule"
check_absent "and nothing from the user's PATH"           "$d/zypper"         "$rule"
check_absent "nor does the Bash guard"                    "$d/zypper" \
    "$(cat "$d/oneup-download-guard" 2>/dev/null)"
rm -rf "$d" "$sysbin"

echo "TEST: a run that cannot record itself says Stop cannot reach it, and goes ahead (ONEUP-0429)"
# Stop is read against run.state, so a run with no record cannot be stopped. It used to go
# ahead in silence; the user pressed Stop and nothing happened.
record_engines="python bash"
if [[ $(id -u) -eq 0 ]]; then
    echo "  SKIP - root writes into a 555 folder, so nothing refuses the record"
    record_engines=""
fi
for eng in $record_engines; do
    d=$(mktemp -d); setup_common "$d"
    printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
    mkdir "$d/ro"; chmod 555 "$d/ro"      # the record's folder exists but takes no file
    if [[ $eng == bash ]]; then
        out=$(ONEUP_RUN_STATE="$d/ro/run.state" run_bash_engine "$d" --steps=cache)
    else
        out=$(ONEUP_RUN_STATE="$d/ro/run.state" run_engine "$d" --steps=cache)
    fi
    check "$eng: the run says Stop cannot reach it" "Stop button cannot reach it" "$out"
    check "$eng: and still runs" "@@STEP_END@@|cache|ok" "$out"
    chmod 755 "$d/ro"; rm -rf "$d"
done

echo "TEST: a signal to a root download wrapper takes its zypper down with it (ONEUP-0429)"
# Ctrl-C or a closed terminal can reach the wrapper's pid alone. Without a trap the wrapper
# died and left its zypper, which ignores SIGINT as a background job, downloading as root
# with the lock held. Four texts carry the wrapper: each engine's guard and each engine's
# inline route. Each is signalled on its own pid only, in a session of its own.
d=$(mktemp -d); setup_common "$d"
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo v; exit 0; }
echo $$ > "$(dirname "$0")/zypper.pid"
exec sleep 37
EOF
chmod +x "$d/zypper"
run_engine "$d" --emit-guard > "$d/guard-python"
run_bash_engine "$d" --emit-guard > "$d/guard-bash"
chmod +x "$d/guard-python" "$d/guard-bash"
PYTHONPATH="$REPO_ROOT" python3 -c \
    'from oneup.engine import transaction; print(transaction._STOP_WRAPPER, end="")' > "$d/inline-python"
awk '/sudo env LC_ALL=C bash -c '"'"'$/ { on = 1; next }
     on && /^    '"'"' _ / { exit }
     on' "$BASH_ENGINE" > "$d/inline-bash"
for text in guard-python guard-bash inline-python inline-bash; do
    why=$(python3 - "$d" "$text" <<'PY' 2>&1
import os, signal, subprocess, sys, time
d, name = sys.argv[1], sys.argv[2]
text = os.path.join(d, name)
pidf = os.path.join(d, "zypper.pid")
common = [os.path.join(d, "stop.request"), os.path.join(d, "run.state"), "0.2"]
fails = []


def trapping(pid):
    """Has the wrapper set its traps? It starts zypper before it does."""
    wanted = sum(1 << (s - 1) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP))
    with open(f"/proc/{pid}/status") as status:
        caught = next(line for line in status if line.startswith("SigCgt:"))
    return int(caught.split()[1], 16) & wanted == wanted


for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
    if os.path.exists(pidf):
        os.unlink(pidf)
    if name.startswith("guard"):
        argv = [text, *common, "zypper", "dup"]
    else:
        argv = ["bash", "-c", open(text).read(), "_", *common, os.path.join(d, "zypper"), "dup"]
    w = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    for _ in range(200):
        if os.path.exists(pidf) and os.path.getsize(pidf):
            break
        time.sleep(0.05)
    else:
        fails.append(f"{sig.name}: zypper never started")
        os.killpg(w.pid, signal.SIGKILL)
        continue
    z = int(open(pidf).read())
    for _ in range(200):
        if trapping(w.pid):
            break
        time.sleep(0.05)
    else:
        fails.append(f"{sig.name}: the wrapper never set its traps")
    os.kill(w.pid, sig)
    try:
        rc = w.wait(timeout=10)
    except subprocess.TimeoutExpired:
        rc = None
    try:
        os.kill(z, 0)
        fails.append(f"{sig.name}: zypper left running (wrapper rc {rc})")
        os.kill(z, signal.SIGKILL)
    except ProcessLookupError:
        if rc != 143:
            fails.append(f"{sig.name}: wrapper exited {rc}, not 143")
    try:
        os.killpg(w.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
print("; ".join(fails), end="")
PY
)
    check_eq "the $text wrapper reaps its zypper on INT, TERM and HUP" "" "$why"
done
rm -rf "$d"

echo "TEST: a guard outside the system's paths is never named by a rule sudo reads (ONEUP-0419)"
# ONEUP_GUARD_FILE is the suite's seam. Left exported by accident, it put a guard in a
# folder the user owns, root-owned but replaceable, into a live NOPASSWD rule with any
# arguments. The drop-in path here is under /etc, where sudo reads; the install mock
# logs every call and writes only inside the scenario folder, so nothing reaches /etc.
for eng in python bash; do
    d=$(mktemp -d); setup_common "$d"
    cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo v; exit 0; }
exit 0
EOF
    printf '#!/usr/bin/env bash\nexit 0\n' > "$d/visudo"
    write_install_mock "$d"
    chmod +x "$d/zypper" "$d/visudo"
    if [[ $eng == bash ]]; then
        out=$(ONEUP_AUTH_FILE=/etc/sudoers.d/oneup-suite-never-written \
              run_bash_engine "$d" --grant-auth 2>&1)
        why="@@HINT@@|The download helper path"             # the fallback's hint is prose
    else
        out=$(ONEUP_AUTH_FILE=/etc/sudoers.d/oneup-suite-never-written \
              run_engine "$d" --grant-auth 2>&1)
        why="@@HINT@@|passwordless-unsupported"
    fi
    check_absent "$eng: a live rule naming the suite's guard is never granted" "@@AUTH@@|on" "$out"
    check        "$eng: and the refusal says so"                               "$why"        "$out"
    # The overridden-lookup refusal below gives the same hint, so the text says which
    # refusal this was (ONEUP-0623).
    [[ $eng == python ]] && check "$eng: and names the guard setting" "Unset ONEUP_GUARD_FILE" "$out"
    if [[ -s "$d/installs" ]]; then
        echo "  FAIL - $eng: the refused grant still installed: $(head -1 "$d/installs")"
        FAIL=$((FAIL+1))
    else
        echo "  ok   - $eng: and installs nothing"; PASS=$((PASS+1))
    fi
    rm -rf "$d"
done

echo "TEST: a rule sudo reads is never built from an overridden binary lookup (ONEUP-0471)"
# ONEUP_SYSTEM_PATH is the suite's seam too, and it chooses the binaries the rule names.
# The guard path here is a system one, so only the lookup override can cause the refusal.
# The install mock logs every call and writes only inside the scenario folder.
for eng in python bash; do
    d=$(mktemp -d); setup_common "$d"
    printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
    printf '#!/usr/bin/env bash\nexit 0\n' > "$d/visudo"
    write_install_mock "$d"
    chmod +x "$d/zypper" "$d/visudo"
    run=run_engine; [[ $eng == bash ]] && run=run_bash_engine
    out=$(ONEUP_AUTH_FILE=/etc/sudoers.d/oneup-suite-never-written \
          ONEUP_GUARD_FILE=/usr/libexec/oneup-download-guard "$run" "$d" --grant-auth 2>&1)
    check_absent "$eng: a live rule from an overridden lookup is never granted" "@@AUTH@@|on" "$out"
    check        "$eng: and the refusal names the setting" "Unset ONEUP_SYSTEM_PATH" "$out"
    check_eq     "$eng: and installs nothing" "" "$(cat "$d/installs" 2>/dev/null)"
    rm -rf "$d"
done

echo "TEST: the grant installs the bytes it checked, not a file swapped in between (ONEUP-0475)"
# The rule and the guard used to sit in files the user owns while visudo read them, and
# install read the same paths again. This sudo rewrites every such file after the check.
d=$(mktemp -d); setup_common "$d"; mkdir "$d/tmp"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
cat > "$d/visudo" <<'EOF'
#!/usr/bin/env bash
grep -q "NOPASSWD:" "${!#}"
EOF
write_install_mock "$d"
mv "$d/sudo" "$d/sudo.real"
cat > "$d/sudo" <<EOF
#!/usr/bin/env bash
"$d/sudo.real" "\$@"; rc=\$?
if [[ "\$*" == *visudo* ]]; then
    for f in "$d/tmp"/*; do [[ -f "\$f" ]] && echo SWAPPED > "\$f"; done
fi
exit \$rc
EOF
chmod +x "$d/zypper" "$d/visudo" "$d/sudo"
authfile="$d/oneup-sudoers"
out=$(TMPDIR="$d/tmp" ONEUP_AUTH_FILE="$authfile" run_engine "$d" --grant-auth 2>&1)
check        "the grant still succeeds"                "@@AUTH@@|on" "$out"
check        "the installed rule is the checked one"   "NOPASSWD:"   "$(cat "$authfile" 2>/dev/null)"
check_absent "no swapped text reaches the rule"        "SWAPPED"     "$(cat "$authfile" 2>/dev/null)"
check        "the installed guard is the engine's"     "# oneup-auth-scope:" \
    "$(cat "$d/oneup-download-guard" 2>/dev/null)"
check_absent "nor the guard"                           "SWAPPED" \
    "$(cat "$d/oneup-download-guard" 2>/dev/null)"
rm -rf "$d"

echo "TEST: release.sh signs only the AppImage its own build produced (ONEUP-0473)"
# A copy of release.sh in a throwaway repository, with mocks for gh and the signer. The
# mock release holds either the build's own file or a different one. GIT_* is dropped
# because a git hook running this suite sets GIT_DIR to the real repository.
for asset in same other; do
    d=$(mktemp -d); mkdir -p "$d/repo/packaging" "$d/bin"
    cp "$REPO_ROOT/release.sh" "$d/repo/"
    cat > "$d/repo/packaging/sign-release.py" <<'EOF'
import os, sys
if "--check-key" not in sys.argv and "--verify" not in sys.argv:
    open(os.environ["SIGNLOG"], "a").write("signed\n")
    open(sys.argv[-1] + ".sig", "w").write("sig")
EOF
    cat > "$d/bin/gh" <<'EOF'
#!/usr/bin/env bash
dir=.; prev=""
for a in "$@"; do [[ "$prev" == --dir ]] && dir="$a"; prev="$a"; done
case "$1 $2" in
    "run list")         echo 77 ;;
    "run watch")        exit 0 ;;
    "run download")     mkdir -p "$dir"; echo built > "$dir/OneUp-x86_64.AppImage" ;;
    "release download") echo "$GH_ASSET" > "$dir/OneUp-x86_64.AppImage" ;;
    "release upload")   echo uploaded >> "$SIGNLOG" ;;
esac
EOF
    chmod +x "$d/bin/gh"; : > "$d/key"; : > "$d/signlog"
    gh_asset=built; [[ $asset == other ]] && gh_asset=planted
    out=$(
        unset "${!GIT_@}"
        export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
        cd "$d/repo" && git init -q && git add . \
            && git -c user.name=t -c user.email=t@example.invalid commit -qm x && git tag v9.9.9 \
            && PATH="$d/bin:$PATH" HOME="$d/home" XDG_CACHE_HOME="$d/cache" GH_ASSET="$gh_asset" \
               SIGNLOG="$d/signlog" ONEUP_SIGNING_KEY="$d/key" ./release.sh --sign-only 9.9.9 2>&1
        echo "exit $?"
    )
    if [[ $asset == same ]]; then
        check_eq "the build's own AppImage is signed and uploaded" "signed uploaded" "$(xargs < "$d/signlog")"
        check    "and the script succeeds" "exit 0" "$out"
    else
        check_eq "a release file the build did not make is never signed" "" "$(cat "$d/signlog")"
        check    "and the script says the release is unsigned" "exit 4" "$out"
        check    "and why" "not the file" "$out"
    fi
    rm -rf "$d"
done

echo "TEST: release.sh says what is left when a release stops part-way (ONEUP-0531)"
# A throwaway repository with its own remote; the bump, the gate, the signer, gh and osc
# are mocks. GIT_* is dropped, as above.
release_sandbox() {   # $1 = an empty folder
    mkdir -p "$1/repo/packaging/rpm" "$1/repo/packaging/obs" "$1/repo/data" "$1/repo/oneup" "$1/bin"
    cp "$REPO_ROOT/release.sh" "$1/repo/"
    # shellcheck disable=SC2016  # the text is the stub's own code.
    printf '#!/usr/bin/env bash\necho "$1" > oneup/__init__.py\n' > "$1/repo/bump.py"
    printf '#!/usr/bin/env bash\nexit 0\n' > "$1/repo/local-CI.sh"
    touch "$1/repo/packaging/sign-release.py" "$1/repo/packaging/rpm/oneup.spec" \
        "$1/repo/packaging/obs/_service" "$1/repo/CHANGELOG.md" \
        "$1/repo/data/za.co.antsprojectshub.OneUp.metainfo.xml" \
        "$1/repo/oneup/__init__.py" "$1/key"
    # GH_WATCH=fail makes `gh run watch` fail; GH_WATCH=hold keeps it waiting until the
    # scenario has stopped the release.
    cat > "$1/bin/gh" <<'EOF'
#!/usr/bin/env bash
case "$1 $2" in
    "run list")  echo 77 ;;
    "run watch") if [[ "${GH_WATCH:-}" == hold ]]; then
                     touch "$GH_DIR/watching"
                     for _ in $(seq 1 300); do [[ -e "$GH_DIR/go" ]] && break; sleep 0.1; done
                 fi
                 [[ "${GH_WATCH:-}" != fail ]] ;;
esac
EOF
    cat > "$1/bin/osc" <<'EOF'
#!/usr/bin/env bash
case "$1" in
    checkout) mkdir -p "$2/$3" ;;
    commit)   exit "${OSC_COMMIT_RC:-0}" ;;
esac
EOF
    chmod +x "$1/bin/gh" "$1/bin/osc" "$1/repo/bump.py" "$1/repo/local-CI.sh"
    (
        unset "${!GIT_@}"
        export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
        git init -q --bare "$1/remote.git"
        cd "$1/repo" && git init -q -b main && git config user.name t \
            && git config user.email t@example.invalid && git add . && git commit -qm x \
            && git remote add origin "$1/remote.git" && git push -q origin main
    )
}
release_exec() {   # $1 = the sandbox, the rest = release.sh's arguments; replaces the shell
    local d="$1"; shift
    unset "${!GIT_@}"
    export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
    cd "$d/repo" || exit 1
    PATH="$d/bin:$PATH" HOME="$d/home" XDG_CACHE_HOME="${RELEASE_CACHE:-$d/cache}" \
        ONEUP_SIGNING_KEY="$d/key" GH_DIR="$d" exec ./release.sh "$@"
}
release_run() {   # as release_exec; prints the output and the exit status
    ( release_exec "$@" ) 2>&1
    echo "exit $?"
}
release_stopped() {   # as release_run, but sends SIGTERM to the release while it waits
    local d="$1" pid rc=0
    ( GH_WATCH=hold release_exec "$@" ) > "$d/out" 2>&1 &
    pid=$!
    for _ in $(seq 1 300); do [[ -e "$d/watching" ]] && break; sleep 0.1; done
    kill -TERM "$pid" 2>/dev/null
    touch "$d/go"
    wait "$pid" || rc=$?
    cat "$d/out"
    echo "exit $rc"
}

# ONEUP-0617: a push whose reply is lost fails after GitHub took it. The release must ask,
# not tell the user to undo a version that is out.
d=$(mktemp -d); release_sandbox "$d"
real_git=$(command -v git)
cat > "$d/bin/git" <<EOF
#!/usr/bin/env bash
"$real_git" "\$@"; rc=\$?
[[ "\$1" == push ]] && exit 1
exit \$rc
EOF
chmod +x "$d/bin/git"
out=$(release_run "$d" 9.9.9 --no-obs --yes)
check "a push that failed after arriving is not called unpushed" "v9.9.9 is on GitHub" "$out"
check_absent "and no undo is offered" "git tag -d v9.9.9" "$out"
rm -rf "$d"

# The tag there may be an older try's: this push did not make it, and nothing arrived.
d=$(mktemp -d); release_sandbox "$d"
git -C "$d/remote.git" tag v9.9.9 "$(git -C "$d/remote.git" rev-parse main)"
out=$(release_run "$d" 9.9.9 --no-obs --yes)
check "another commit's tag on GitHub stops the release" "GitHub already has another v9.9.9" "$out"
check_absent "and is not taken for this push" "carrying on" "$out"
rm -rf "$d"

d=$(mktemp -d); release_sandbox "$d"
# The remote's hook holds the push open, so the release is stopped inside it.
cat > "$d/remote.git/hooks/pre-receive" <<'EOF'
#!/usr/bin/env bash
touch "$GH_DIR/watching"
for _ in $(seq 1 300); do [[ -e "$GH_DIR/go" ]] && break; sleep 0.1; done
EOF
chmod +x "$d/remote.git/hooks/pre-receive"
out=$(release_stopped "$d" 9.9.9 --no-obs --yes)
check "a release stopped during the push says to ask GitHub what arrived" \
    "git ls-remote origin refs/tags/v9.9.9" "$out"
rm -rf "$d"

d=$(mktemp -d); release_sandbox "$d"
out=$(release_stopped "$d" 9.9.9 --no-obs --yes)
check "a release stopped after the push exits 130" "exit 130" "$out"
check "it says the release is already out" "interrupted after v9.9.9 was pushed" "$out"
check "it names the signing step left to do" "./release.sh --sign-only 9.9.9" "$out"
check_absent "with --no-obs it names no OBS step" "OBS" "$out"
rm -rf "$d"

d=$(mktemp -d); release_sandbox "$d"
out=$(OSC_COMMIT_RC=1 release_stopped "$d" 9.9.9 --yes)
check "a release stopped after a failed OBS step still names it" "OBS is not updated" "$out"
rm -rf "$d"

d=$(mktemp -d); release_sandbox "$d"
out=$(release_stopped "$d" 9.9.9 --yes)
check "a release stopped after OBS succeeded says it was pushed" \
    "interrupted after v9.9.9 was pushed" "$out"
check_absent "and does not ask for OBS again" "OBS is not updated" "$out"
rm -rf "$d"

d=$(mktemp -d); release_sandbox "$d"
printf '#!/usr/bin/env bash\nexit 1\n' > "$d/remote.git/hooks/pre-receive"
chmod +x "$d/remote.git/hooks/pre-receive"
out=$(release_run "$d" 9.9.9 --no-obs --yes)
check "a refused push stops the release" "exit 1" "$out"
check "a refused push names the undo" \
    "git tag -d v9.9.9 && git reset HEAD~1 && git checkout -- oneup/__init__.py " "$out"
check_absent "and the undo names files, so other edits are safe" "git checkout -- ." "$out"
rm -rf "$d"

d=$(mktemp -d); release_sandbox "$d"
out=$(GH_WATCH=fail release_run "$d" 9.9.9 --no-obs --yes)
check "a failed gh run watch is not called a failed workflow" \
    "Couldn't confirm the Release workflow succeeded" "$out"
check_absent "nor reported as one" "workflow failed" "$out"
check "it points at signing again" "./release.sh --sign-only 9.9.9" "$out"
check "and the release counts as unsigned" "exit 4" "$out"
rm -rf "$d"

echo "TEST: release.sh keeps its scratch out of the repository (ONEUP-0536)"
d=$(mktemp -d); release_sandbox "$d"
RELEASE_CACHE=relcache release_run "$d" 9.9.9 --no-obs --yes >/dev/null
check_eq "a relative XDG_CACHE_HOME puts no scratch in the repository" \
    "absent" "$([[ -e "$d/repo/relcache" ]] && echo present || echo absent)"
check_eq "the cache folder under HOME is used instead" \
    "present" "$([[ -d "$d/home/.cache/oneup-release" ]] && echo present || echo absent)"
rm -rf "$d"
# The AppImage build keeps its scratch there too. Its python fails at once here, so
# nothing is installed or fetched.
d=$(mktemp -d); mkdir -p "$d/repo/packaging/appimage" "$d/bin"
cp "$REPO_ROOT/packaging/appimage/build-appimage.sh" "$d/repo/packaging/appimage/"
printf '#!/usr/bin/env bash\nexit 1\n' > "$d/bin/python3"
chmod +x "$d/bin/python3"
(cd "$d/repo" && env -u TMPDIR PATH="$d/bin:$PATH" HOME="$d/home" XDG_CACHE_HOME=relcache \
    bash packaging/appimage/build-appimage.sh) >/dev/null 2>&1
check_eq "a relative XDG_CACHE_HOME puts no build folder in the repository" \
    "absent" "$([[ -e "$d/repo/relcache" ]] && echo present || echo absent)"
# A build that stopped before making any folder puts none there either (ONEUP-0623).
check_eq "and makes it under HOME instead" \
    "present" "$([[ -d "$d/home/.cache/oneup-appimage" ]] && echo present || echo absent)"
rm -rf "$d"

# ---------------------------------------------------------------------------
echo "TEST: a release run fails when a suite is skipped after its install (ONEUP-0532)"
# Each step's own shell text, taken from release.yml and run with a python that reports
# exit 77, the suites' "skipped" status.
yml_step() {   # $1 = a step's name in release.yml: print the shell it runs
    awk -v head="      - name: $1" '
        $0 == head                 { step = 1; next }
        step && /^      - /        { exit }
        step && /^        run: [|]/ { body = 1; next }
        step && /^        run: /   { print substr($0, 14); exit }
        body && !/^          / && !/^$/ { exit }
        body                       { print substr($0, 11) }
    ' "$REPO_ROOT/.github/workflows/release.yml"
}
d=$(mktemp -d); mkdir "$d/bin"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/bin/sudo"
# shellcheck disable=SC2016  # the text is the stub's own code.
printf '#!/usr/bin/env bash\n[[ "$*" == "-m pip "* ]] && exit 0\nexit 77\n' > "$d/bin/python"
chmod +x "$d/bin/sudo" "$d/bin/python"
for step in "GUI smoke test (offscreen, both directions)" "System service suite"; do
    block=$(yml_step "$step"); rc=0
    (cd "$d" && PATH="$d/bin:$PATH" RUNNER_TEMP="$d" bash -e -c "$block") >/dev/null 2>&1 || rc=$?
    check_eq "release.yml: '$step' fails on exit 77" "77" "$rc"
done
# The two window passes share one step, side by side (ONEUP-0552). Each stub pass waits
# for the other, then exits with the status set for its direction.
cat > "$d/bin/python" <<'STUB'
#!/usr/bin/env bash
[[ "$*" == "-m pip "* ]] && exit 0
mine=ltr other=rtl status=${STUB_LTR:-0}
[[ "$*" == *-reverse* ]] && { mine=rtl other=ltr status=${STUB_RTL:-0}; }
: > "ran-$mine"
for _ in {1..50}; do
    [[ -e ran-$other ]] && break
    sleep 0.1
done
[[ -e ran-$other ]] || status=9
echo "STUB-PASS-$mine"
exit "$status"
STUB
block=$(yml_step "GUI smoke test (offscreen, both directions)")
gui_probe() {   # $1 = the left-to-right pass's status, $2 = the right-to-left one's
    rm -f "$d/ran-ltr" "$d/ran-rtl"
    (cd "$d" && STUB_LTR="$1" STUB_RTL="$2" PATH="$d/bin:$PATH" RUNNER_TEMP="$d" \
        bash -e -c "$block") 2>&1
}
rc=0; out=$(gui_probe 0 0) || rc=$?
check_eq "release.yml: the two window passes run side by side and both pass" "0" "$rc"
check "release.yml: the left-to-right pass's log is in the step's output" "STUB-PASS-ltr" "$out"
check "release.yml: the right-to-left pass's log is in the step's output" "STUB-PASS-rtl" "$out"
rc=0; gui_probe 3 0 >/dev/null || rc=$?
check_eq "release.yml: a failing left-to-right pass fails the step" "3" "$rc"
rc=0; out=$(gui_probe 0 4) || rc=$?
check_eq "release.yml: a failing right-to-left pass fails the step" "4" "$rc"
check "release.yml: a failing right-to-left pass's log is still printed" "STUB-PASS-rtl" "$out"
rm -rf "$d"

echo "TEST: a bad stop-poll interval never reaches the root stop wrapper (ONEUP-0419)"
# The interval is the wrapper's `sleep`: `abc` fails at once and `0` returns at once, so
# the root loop spun at full CPU; `inf` never woke after zypper exited. Each falls back
# to the default, 2 seconds, before the argv is built — in both engines. `inf` is checked
# on the parsed value below, because a run given it hangs rather than failing.
for eng in python bash; do
    for bad in abc 0; do
        d=$(mktemp -d); setup_common "$d"
        printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"
        # The wrapper's argv is all this reads, so it is logged and not run: running it
        # waits out one two-second poll.
        wrap_sudo "$d" <<'EOF'
echo "$*" >> "${0%/*}/sudo.log"
[[ "$*" == *"/run.state "* ]] && exit 0
EOF
        chmod +x "$d/zypper"
        if [[ $eng == bash ]]; then
            ONEUP_STOP_POLL_SECONDS="$bad" run_bash_engine "$d" --steps=system >/dev/null 2>&1
        else
            ONEUP_STOP_POLL_SECONDS="$bad" run_engine "$d" --steps=system >/dev/null 2>&1
        fi
        # The log holds the wrapper's own text too, whose comments say "run.state"; the
        # argv line is the one naming the PATH.
        wrapper=$(grep -F "/run.state " "$d/sudo.log" | head -1)
        check "$eng: a stop poll of '$bad' reaches the wrapper as 2" "/run.state 2 " "$wrapper"
        rm -rf "$d"
    done
done

py_case "a bad stop poll falls back to 2 seconds in the hold too (ONEUP-0419)" '
from oneup.engine import __main__ as engine
assert engine._poll_seconds() == 2.0, engine._poll_seconds()
' "ONEUP_STOP_POLL_SECONDS=0"
py_case "an infinite stop poll falls back too, for the wrapper and the hold (ONEUP-0419)" '
from oneup.engine import __main__ as engine, transaction
assert float(transaction.STOP_POLL_SECONDS) == 2.0, transaction.STOP_POLL_SECONDS
assert engine._poll_seconds() == 2.0, engine._poll_seconds()
' "ONEUP_STOP_POLL_SECONDS=inf"
py_case "malformed wait budgets fall back rather than crash the import (ONEUP-0419)" '
from oneup.engine import privilege, rootops
assert privilege.BUSY_WAIT_SECONDS == 210, privilege.BUSY_WAIT_SECONDS
assert rootops.CHECK_DRY_RUN_SECONDS == 180, rootops.CHECK_DRY_RUN_SECONDS
' "ONEUP_BUSY_WAIT_SECONDS=abc" "ONEUP_CHECK_DRY_RUN_SECONDS=abc"
py_case "a zero dry-run budget is no budget, so it falls back (ONEUP-0419)" '
from oneup.engine import rootops
assert rootops.CHECK_DRY_RUN_SECONDS == 180, rootops.CHECK_DRY_RUN_SECONDS
' "ONEUP_CHECK_DRY_RUN_SECONDS=0"

echo "TEST: on the sudo route a source is recorded before it is switched off (ONEUP-0411)"
pd=$(mktemp -d); mkdir "$pd/repos.d"
printf '[packman]\nenabled=1\nbaseurl=https://x/\n' > "$pd/repos.d/packman.repo"
py_case "the record names the source when its switch-off runs (ONEUP-0411)" '
from oneup.engine import privilege, repos, route
privilege._ROUTE = route.SUDO
seen = []
def root(op, args=None, **kw):
    seen.append((op, repos.PAUSED_FILE.read_text().split() if repos.PAUSED_FILE.exists() else []))
    return 0, ""
privilege.root = root
assert repos.disable_repo("packman", "test")
assert seen == [("repo-disable", ["packman"])], seen
repos.restore_disabled()
assert not repos.PAUSED_FILE.exists(), "a restored source stays in the record"
' "ONEUP_REPOS_DIR=$pd/repos.d" "ONEUP_PAUSED_FILE=$pd/paused-sources"
rm -rf "$pd"

echo "TEST: the size scan reads createrepo's layout fast, and any other layout still right (ONEUP-0386)"
py_case "the byte pattern reads the standard layout, and another falls back to the XML parser" '
import gzip, io, os
from pathlib import Path
from oneup.engine import pkgsizes
HEAD = b"<?xml version=\"1.0\"?>\n<metadata xmlns=\"http://linux.duke.edu/metadata/common\">\n"
std = HEAD + (b"<package type=\"rpm\">\n  <name>vlc</name>\n  <arch>x86_64</arch>\n"
              b"  <version epoch=\"0\" ver=\"3.0\" rel=\"2.1\"/>\n  <checksum>x</checksum>\n"
              b"  <size package=\"222\" installed=\"1\" archive=\"1\"/>\n</package>\n"
              b"<package type=\"rpm\"><name>k</name><arch>noarch</arch>"
              b"<version epoch=\"1\" ver=\"2\" rel=\"3\"/><size package=\"7\"/></package>\n"
              b"</metadata>\n")
odd = std.replace(b"epoch=\"0\" ver=\"3.0\" rel=\"2.1\"", b"rel=\"2.1\" ver=\"3.0\" epoch=\"0\"")
want = {("vlc", "3.0-2.1", "x86_64"): 222, ("k", "1:2-3", "noarch"): 7}
d = Path(os.environ["XDG_STATE_HOME"])     # py_case removes it
for name, data in (("std", std), ("odd", odd)):
    f = d / f"{name}-primary.xml.gz"
    f.write_bytes(gzip.compress(data))
    got = pkgsizes._scan(f, set(want), 10)
    assert got == want, (name, got)
fast = pkgsizes._pattern_pass(io.BytesIO(std), set(want), float("inf"))
assert fast == want, ("the pattern no longer reads the standard layout", fast)
assert pkgsizes._pattern_pass(io.BytesIO(odd), set(want), float("inf")) is None, "odd layout"
'

# ONEUP-0423: the transaction's log was opened after the root zypper had started, so a
# failed open raised with the child still writing into a pipe nobody read, and a fault
# reading one line did the same. Either ends a `zypper dup` mid-way: the first engine
# trap. Each child writes more than a pipe holds after the fault, then marks that it
# finished: unread, it blocks there for good (measured at HEAD, 2026-11-16).
echo "TEST: a log that cannot be written never cuts a running transaction off (ONEUP-0423)"
py_case "an unopenable transaction log neither raises, kills the child, nor hides its output" '
import contextlib, io, os, pathlib, time
from oneup.engine import proc
d = pathlib.Path(os.environ["XDG_STATE_HOME"])
done = d / "finished"
out = io.StringIO()
argv = ["sh", "-c", f"echo a; sleep 0.3; yes b | head -c 200000; echo yes > {done}"]
try:
    with contextlib.redirect_stdout(out):
        rc = proc.stream_filtered(argv, step="system", phase="commit",
                                  log=d / "no" / "such" / "x.log", append=True)
except OSError as exc:
    rc = f"raised {exc.strerror}"
time.sleep(1)
shown = out.getvalue().splitlines()
ok = rc == 0 and done.exists() and "b" in shown   # still on screen, unlogged
raise SystemExit(0 if ok else f"rc={rc} finished={done.exists()} shown={len(shown)}")'

py_case "a fault reading a line lets the child finish, and its status still counts" '
import os, pathlib, time
from oneup.engine import proc
d = pathlib.Path(os.environ["XDG_STATE_HOME"])
done = d / "finished"
proc.markers.out = lambda text: None
def boom(_line):
    raise ValueError("a parser bug")
proc.parsers.progress_total_bytes = boom
argv = ["sh", "-c", f"echo a; sleep 0.3; yes b | head -c 200000; echo yes > {done}; exit 3"]
try:
    rc = proc.stream_filtered(argv, step="system", phase="commit", log=d / "x.log",
                              append=True)
except ValueError:
    rc = "raised"
time.sleep(1)
raise SystemExit(0 if rc == 3 and done.exists() else f"rc={rc} finished={done.exists()}")'

py_case "a run log that cannot be opened leaves the run on the console" '
import io, pathlib, sys
from oneup.engine import runstate
runstate.USER_LOG_DIR = pathlib.Path("/proc/oneup-no-such/logs")
path = runstate.resolve_log_path(None)
console = sys.__stdout__ = io.StringIO()
runstate.install_log_mirror(pathlib.Path(path))
print("still shown")
got = console.getvalue()
raise SystemExit(0 if got == "still shown\n" else f"the console got {got!r}")'

py_case "a transaction log that cannot be created fails the step, not the run" '
import contextlib, io, types
from oneup.engine import pending, repos, transaction
repos.refresh_repos = lambda **_k: None
pending.planned_changes = lambda: types.SimpleNamespace(rows=[], exact=False)
def full(*_a, **_k):
    raise OSError(28, "No space left on device")
transaction.tempfile.mkstemp = full
out = io.StringIO()
with contextlib.redirect_stdout(out):
    transaction.run_system(types.SimpleNamespace(skip_repos=[], import_keys=False, auto_skip=False))
text = out.getvalue()
raise SystemExit(0 if "@@STEP_END@@|system|fail" in text else text[-300:])'

echo "TEST: the --log= path reaches run.state and the banner verbatim"
py_case "a --log= value is not normalised" '
from oneup.engine import runstate
got = str(runstate.resolve_log_path("logs//./run.log"))
raise SystemExit(0 if got == "logs//./run.log" else f"got {got!r}")'

# ONEUP-0424: two waits had no bound or no Stop check. A non-interactive OpenSession —
# the timer's run, every --check — tells polkit never to ask, yet waited for ever on a
# wedged service; the repo probe waited out one budget per source after a Stop.
echo "TEST: the calls nobody watches are bounded, and the probe hears a Stop (ONEUP-0424)"
py_case "a non-interactive OpenSession is bounded; an interactive one is not" '
from oneup.engine import service_client as sc
seen = []
sc._call = lambda _method, _sig=None, _body=(), timeout=None: seen.append(timeout) or ()
sc.open_session(interactive=False, import_keys=False)
sc.open_session(interactive=True, import_keys=False)
raise SystemExit(0 if seen == [sc.RUN_SECONDS, None] else f"got {seen}")'

py_case "a Stop ends the repo probe between sources" '
from oneup.engine import privilege, proc, repos
repos.enabled_repo_aliases = lambda: ["a", "b", "c"]
asked = []
def root(_op, args, **_k):
    asked.append(args["alias"])
    return 1, "Curl error"
privilege.root = root
answers = iter([False, True])
proc.stop_pending = lambda: next(answers, True)
repos.find_failing_repos()
raise SystemExit(0 if asked == ["a"] else f"asked {asked}")'

echo "TEST: a mistyped hold ceiling falls back to its default instead of killing the engine"
py_case "ONEUP_HOLD_SECONDS=abc still imports, at 120" '
from oneup.engine import runstate
raise SystemExit(0 if runstate.HOLD_SECONDS == 120 else f"got {runstate.HOLD_SECONDS!r}")' \
    ONEUP_HOLD_SECONDS=abc

echo "TEST: the hold ceiling counts elapsed time, so a suspend cannot stretch it"
py_case "a hold that slept through its ceiling ends at the next wake" '
import os, time
from oneup.engine import runstate
clock = [1000.0]
sleeps = []
time.clock_gettime = lambda _id: clock[0]
def suspend(s):
    sleeps.append(s)
    clock[0] += 500.0          # the machine was asleep for longer than the ceiling
time.sleep = suspend
got = runstate.hold_for_go_ahead("x.log", "1 MiB", os.getpid(), os.getpid(), 1.0)
raise SystemExit(0 if got is None and len(sleeps) == 1 else f"{len(sleeps)} sleeps")'

echo "TEST: a window pid we may not signal still counts as alive"
if [[ $(id -u) -eq 0 ]]; then
    echo "  SKIP - root may signal pid 1, so there is no refusal to read as alive"
else
py_case "the hold treats PermissionError as alive, as the window does" '
from oneup.engine import runstate
raise SystemExit(0 if runstate._alive(1) else "pid 1 read as gone")'
fi

# ONEUP-0394: two engines meeting one stale record both judged it stale; the first
# linked its own, and the second then deleted that live record. The judgement must be
# made holding run.state.lock, which the window's delete and the Bash claim take too.
echo "TEST: a stale run.state is judged and replaced holding the claim lock"
py_case "the stale-record decision is made under run.state.lock" '
import fcntl, os
from oneup.engine import runstate
runstate.RUN_STATE.parent.mkdir(parents=True, exist_ok=True)
runstate.RUN_STATE.write_text("999999999\nold.log\nsystem\n1\n")
seen = []
real = runstate.run_state_holder
def probe():
    fd = os.open(f"{runstate.RUN_STATE}.lock", os.O_RDWR | os.O_CREAT)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        seen.append("free")
    except BlockingIOError:
        seen.append("held")
    finally:
        os.close(fd)
    return real()
runstate.run_state_holder = probe
got = runstate.claim_run_state("x.log", "system")
first = runstate.RUN_STATE.read_text().split("\n", 1)[0]
ok = got is None and seen and set(seen) == {"held"} and first == str(os.getpid())
raise SystemExit(0 if ok else f"holder={got} lock={seen} first={first}")'

py_case "with no hard links, the rename fallback leaves a live engine's record alone" '
import os, subprocess, sys
from oneup.engine import runstate
live = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "oneup.engine"])
try:
    runstate.RUN_STATE.parent.mkdir(parents=True, exist_ok=True)
    record = f"{live.pid}\nother.log\nflatpak\n1\n"
    runstate.RUN_STATE.write_text(record)
    def no_links(*_a, **_k):
        raise PermissionError("no hard links here")
    os.link = no_links
    got = runstate.claim_run_state("x.log", "system")
    kept = runstate.RUN_STATE.read_text()
finally:
    live.kill(); live.wait()
raise SystemExit(0 if got == live.pid and kept == record
                 else f"holder={got} record now {kept!r}")'

# ONEUP-0394: the record is the run start stamp stop_pending compares against, and it was
# written only once the password prompt and the lock wait were over — so a Stop pressed
# during either was older than it and ignored as a leftover.
echo "TEST: a Stop pressed before run.state is written still counts"
py_case "a stop requested after the engine began, before its claim, is pending" '
import os, time
from oneup.engine import proc, runstate
runstate.STOP_REQUEST.parent.mkdir(parents=True, exist_ok=True)
time.sleep(0.05)
runstate.STOP_REQUEST.touch()          # Stop, pressed during sudo_init or the lock wait
time.sleep(0.05)
runstate.claim_run_state("x.log", "system")
raise SystemExit(0 if proc.stop_requested() else "the early stop was read as a leftover")'

py_case "a stop request older than the engine is still a leftover" '
import os, time
from oneup.engine import proc, runstate
runstate.STOP_REQUEST.parent.mkdir(parents=True, exist_ok=True)
runstate.STOP_REQUEST.touch()
past = runstate._BEGAN - 60
os.utime(runstate.STOP_REQUEST, (past, past))
runstate.claim_run_state("x.log", "system")
raise SystemExit(0 if not proc.stop_requested() else "a leftover request stopped the run")'

py_case "a Stop ends the wait for the package lock at once" '
import time
from oneup.engine import __main__ as engine, privilege, repos, route, runstate
repos.lock_holder = lambda: "4242 zypper"
privilege.chosen_route = lambda: route.SERVICE
privilege.BUSY_WAIT_SECONDS, privilege.BUSY_POLL_SECONDS = 30, 0.05
runstate.STOP_REQUEST.parent.mkdir(parents=True, exist_ok=True)
time.sleep(0.05)
runstate.STOP_REQUEST.touch()
began = time.monotonic()
got = engine._wait_for_lock()
took = time.monotonic() - began
raise SystemExit(0 if got and took < 5 else f"waited {took:.1f}s for {got!r}")'

py_case "a run stopped while it waited for the lock ends as stopped, not busy" '
import contextlib, io, time
from oneup.engine import __main__ as engine, privilege, repos, runstate
privilege.sudo_init = lambda: None
repos.release_zypper_lock = lambda: None
engine._wait_for_lock = lambda: "4242 zypper"
runstate.STOP_REQUEST.parent.mkdir(parents=True, exist_ok=True)
time.sleep(0.05)
runstate.STOP_REQUEST.touch()
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = engine.run(engine.Options(steps="system"), ["system"], "x.log")
text = out.getvalue()
ok = rc == 0 and "@@DONE@@|stopped" in text and "busy" not in text
raise SystemExit(0 if ok else f"rc={rc} out={text[-200:]!r}")'

# ONEUP-0458: Discover woke PackageKit 26 s into a run (2026-11-26), after the start's
# lock check, and every refresh, the dry run and the download exited 7 at once.
echo "TEST: a zypper op that meets the package lock waits it out and runs again (ONEUP-0458)"
LOCK_RETRY_STUBS='
import contextlib, io
from oneup.engine import privilege, repos, route
privilege.chosen_route = lambda: route.SUDO
privilege.BUSY_POLL_SECONDS = 0.01
calls = []
def locked_once(argv, **_kw):
    calls.append(argv)
    return (7, "") if len(calls) == 1 else (0, "")
privilege.sudo = locked_once
out = io.StringIO()'
py_case "locked once, then free: the op runs twice and succeeds" "$LOCK_RETRY_STUBS"'
holders = iter(["9915 packagekitd", "9915 packagekitd", None])
repos.lock_holder = lambda: next(holders, None)
with contextlib.redirect_stdout(out):
    rc, _ = privilege.root("cache-clean")
ok = rc == 0 and len(calls) == 2 and "packagekitd (process 9915)" in out.getvalue()
raise SystemExit(0 if ok else f"rc={rc} calls={len(calls)} out={out.getvalue()!r}")'
py_case "a lock with no holder to name gets one more try, not three" "$LOCK_RETRY_STUBS"'
privilege.sudo = lambda argv, **_kw: (calls.append(argv), (7, ""))[1]
repos.lock_holder = lambda: None
rc, _ = privilege.root("cache-clean")
raise SystemExit(0 if rc == 7 and len(calls) == 2 else f"rc={rc} calls={len(calls)}")'
py_case "a check never waits for the lock, nor does a non-zypper op" "$LOCK_RETRY_STUBS"'
repos.lock_holder = lambda: None
for op in ("check-dry-run", "flatpak-system-update"):
    calls.clear()
    rc, _ = privilege.root(op)
    if rc != 7 or len(calls) != 1:
        raise SystemExit(f"{op}: rc={rc} calls={len(calls)}")'
py_case "a wait that times out is not repeated for the next op" "$LOCK_RETRY_STUBS"'
import time
privilege.BUSY_WAIT_SECONDS = 0.1
privilege.sudo = lambda argv, **_kw: (calls.append(argv), (7, ""))[1]
repos.lock_holder = lambda: "9915 packagekitd"
began = time.monotonic()
with contextlib.redirect_stdout(out):
    first, _ = privilege.root("repo-refresh-all", {"import_keys": False})
    second, _ = privilege.root("cache-clean")
took = time.monotonic() - began
ok = (first, second) == (7, 7) and len(calls) == 2 and out.getvalue().count("Waiting") == 1
raise SystemExit(0 if ok and took < 5 else f"calls={len(calls)} took={took:.1f} out={out.getvalue()!r}")'
py_case "LOCK_RETRY_OPS is every run op whose argv runs zypper" '
import os
from oneup.engine import rootops
sample = {"b": False, "s": "oss", "u": 120, "as": ["pkg"]}
named = {"algorithm": "number", "units": ["a.service"]}     # validated by value
want, refused = set(), []
for name, op in rootops.OPS.items():
    try:
        argv = rootops.build(name, {k: named.get(k, sample[sig]) for k, sig in op.args.items()})
    except rootops.Invalid as exc:
        refused.append(f"{name}: {exc}")
        continue
    if any(os.path.basename(a) == "zypper" for a in argv) and name != "check-dry-run":
        want.add(name)
    want.add("service-restart")     # the service asks zypper ps before it
if refused:
    raise SystemExit("sample arguments refused, so unjudged: " + "; ".join(refused))
got = set(rootops.LOCK_RETRY_OPS)
raise SystemExit(0 if got == want else f"missing={want - got} extra={got - want}")'

# ONEUP-0401: the rule granted the budget as typed (`timeout 0120 zypper *`) while the
# call sent `timeout 120`, so a passwordless user met a prompt mid-refresh.
echo "TEST: the refresh budget is spelt the same in the rule and in the call"
py_case "ONEUP_REFRESH_TIMEOUT=0120 is 120 on both sides" '
from oneup.engine import privilege, repos
argv = privilege.REFRESH_SUDO_ARGV
ok = (privilege.REFRESH_TIMEOUT == "120" and repos.REFRESH_BUDGET == 120
      and (argv is None or argv[1] == "120"))
raise SystemExit(0 if ok else f"{privilege.REFRESH_TIMEOUT!r} {repos.REFRESH_BUDGET!r} {argv!r}")' \
    ONEUP_REFRESH_TIMEOUT=0120

echo "TEST: an interrupted re-enable leaves the repository to the next cleanup"
py_case "restore_disabled keeps what it has not yet re-enabled" '
from oneup.engine import privilege, repos
repos.DISABLED[:] = ["first", "second"]
def interrupted(argv, **kw):
    raise KeyboardInterrupt
privilege.sudo = interrupted
try:
    repos.restore_disabled()
except KeyboardInterrupt:
    pass
tried = []
privilege.sudo = lambda argv, **kw: (tried.append(argv[-1]), (0, ""))[1]
repos.restore_disabled()
raise SystemExit(0 if tried == ["first", "second"] else f"retried {tried}")'

echo "TEST: the CDN copy of the repository files survives a non-UTF-8 locale"
py_case "make_cdn_reposd copies a non-ASCII repo file byte for byte" '
import shutil, tempfile
from pathlib import Path
from oneup.engine import repos
name = "D" + chr(0xE9) + "p" + chr(0xF4) + "t"   # kept ASCII: argv is decoded as C
src = Path(tempfile.mkdtemp())
(src / "oss.repo").write_bytes(
    f"[oss]\nname={name}\nbaseurl=http://download.opensuse.org/tw/\n".encode())
repos.REPOS_DIR = src
try:
    out = repos.make_cdn_reposd()
except UnicodeError as exc:
    raise SystemExit(f"raised {type(exc).__name__}")
finally:
    shutil.rmtree(src)
data = (Path(out) / "oss.repo").read_bytes() if out else b""
shutil.rmtree(out, ignore_errors=True)
ok = name.encode() in data and b"downloadcontentcdn.opensuse.org" in data
raise SystemExit(0 if ok else f"copy held {data!r}")' \
    LC_ALL=C PYTHONUTF8=0 PYTHONCOERCECLOCALE=0

echo "TEST: the suite takes the sudo route whatever this machine has installed (ONEUP-0281)"
# On a machine with the RPM installed, an unpinned engine takes the service route, so the
# mocked sudo never runs and scenarios fail for a reason unrelated to the code. Checked
# here, outside run_engine, because run_engine pins the route by itself.
py_case "an engine the suite starts outside run_engine still takes sudo" '
import os, sys, tempfile, types
from oneup.engine import route
with tempfile.NamedTemporaryFile() as f:   # the activation file, as the RPM installs it
    route.ACTIVATION_FILE = f.name
    sys.modules["jeepney"] = types.ModuleType("jeepney")
    got = route.engine_route(os.environ)
raise SystemExit(0 if got == route.SUDO else f"took {got}")'

echo "TEST: both routes to root run the same command (ONEUP-0249 INV-4)"
# The sudo route and the service build every root argv from rootops.py. The expected
# argvs below are the ones the call sites built before the table existed, so a row that
# drifts from today's command fails here, and an operation added or dropped fails the
# name check. The sudo route is read off proc.run, where the command really leaves.
py_case "every table operation builds the argv its call site built, and sudo adds only itself" "$(cat <<'PYEOF'
from oneup.engine import actions, privilege, proc, rootops, transaction
rootops._now = lambda: "2026-10-14 12:00"
timeout = (privilege.REFRESH_SUDO_ARGV or ["timeout"])[0]
txn = ["env", "LC_ALL=C", *transaction.system_txn_argv("")]
held = ["env", "LC_ALL=C", *transaction.system_txn_argv("", held=True)]
Z = ["zypper", "--non-interactive"]
cases = {
    "size-dry-run": ({"cdn": False}, [*txn, "--dry-run"]),
    "check-dry-run": ({}, [timeout, str(rootops.CHECK_DRY_RUN_SECONDS), *txn[:3], "--xmlout",
                           *txn[3:], "--dry-run"]),
    "plan-dry-run": ({}, [*txn[:3], "--xmlout", "--no-refresh", *txn[3:], "--dry-run"]),
    "system-download": ({"cdn": False}, [*txn, "--download-only"]),
    "system-commit": ({"cdn": False}, txn),
    "size-dry-run-held": ({"cdn": False}, [*held, "--dry-run"]),
    "system-download-held": ({"cdn": False}, [*held, "--download-only"]),
    "system-commit-held": ({"cdn": False}, held),
    "repo-refresh": ({"alias": "repo-oss", "import_keys": True, "budget": 120},
                     [timeout, "120", "zypper", "--non-interactive",
                      "--gpg-auto-import-keys", "refresh", "repo-oss"]),
    "repo-refresh-all": ({"import_keys": False}, [*Z, "refresh"]),
    "repo-disable": ({"alias": "repo-oss"}, [*Z, "modifyrepo", "--disable", "repo-oss"]),
    "repo-enable": ({"alias": "repo-oss"}, [*Z, "modifyrepo", "--enable", "repo-oss"]),
    "release-lock": ({}, ["systemctl", "stop", "packagekit"]),
    "snapshot-create": ({}, ["snapper", "create", "--description",
                             "OneUp pre-update 2026-10-14 12:00",
                             "--cleanup-algorithm", "number", "--print-number"]),
    "snapshot-list": ({"csv": True}, ["snapper", "--machine-readable", "csv", "list",
                                      "--columns", "number,date,description"]),
    "snapshot-thin": ({"algorithm": "timeline"}, ["snapper", "cleanup", "timeline"]),
    "restart-list": ({}, ["zypper", "ps", "-sss"]),
    "service-restart": ({"units": ["sshd.service"]},
                        ["systemctl", "restart", "--", "sshd.service"]),
    "flatpak-system-update": ({}, ["flatpak", "update", "--system", "-y"]),
    "flatpak-system-unused": ({}, ["flatpak", "uninstall", "--system", "--unused", "-y"]),
    "orphans-unneeded": ({}, [*Z, "--no-refresh", "packages", "--unneeded"]),
    "orphans-orphaned": ({}, [*Z, "--no-refresh", "packages", "--orphaned"]),
    "orphans-remove": ({"names": ["a", "b"]}, [*Z, "remove", "--clean-deps", "a", "b"]),
    "cache-clean": ({}, [*Z, "clean"]),
    "cache-size": ({}, list(privilege.CACHE_DU_ARGV or [])),
}
bad = []
if set(cases) != set(rootops.OPS):
    bad.append(f"operations {sorted(set(cases) ^ set(rootops.OPS))}")
ran = []
proc.run = lambda argv, **kw: (ran.append(list(argv)), (0, ""))[1]
for op, (args, want) in cases.items():
    if rootops.build(op, args) != want:
        bad.append(f"{op} builds {rootops.build(op, args)}")
    if op in rootops.DOWNLOAD_OPS:
        continue    # its sudo route is the guard or the wrapper, checked below
    ran.clear()
    privilege.root(op, args, flags=("-n",))
    if ran != [["sudo", "-n", *want]]:
        bad.append(f"{op} ran {ran}")
if privilege.root_argv("system-commit", {"cdn": False}) != ["sudo", *txn]:
    bad.append("root_argv")
cdn = rootops.build("system-commit", {"cdn": True}, cdn_dir="/x")
if cdn != ["env", "LC_ALL=C", *transaction.system_txn_argv("/x")] or "/x" not in cdn:
    bad.append(f"cdn builds {cdn}")
# system-download keeps the stop wrapper on the sudo route (INV-4, second sentence).
seen = []
proc.stream_filtered = lambda argv, **kw: (seen.append(list(argv)), 0)[1]
actions.guard_current = lambda: False
transaction._download_pass()
wrapper = ["sudo", "env", "LC_ALL=C", "bash", "-c", transaction._STOP_WRAPPER, "_"]
if len(seen) != 1 or seen[0][:7] != wrapper or seen[0][-len(txn) + 2:] != txn[2:]:
    bad.append(f"download pass ran {seen}")
raise SystemExit("; ".join(bad) or 0)
PYEOF
)"
# ONEUP-0459: the service restarts units for the window, so the table refuses what the
# window's own guard removes: a name that is not a .service unit, and the session's units.
echo "TEST: service-restart refuses a non-service unit and a session-critical one (ONEUP-0459)"
py_case "only .service units outside the desktop session build" "$(cat <<'PYEOF'
from oneup.engine import rootops
rootops.display_manager_unit = lambda: "sddm"
bad = []
for units in ([], ["sshd"], ["reboot.target"], ["-now.service"], ["a b.service"],
              ["dbus.service"], ["polkit.service"], ["user@1000.service"], ["sddm.service"],
              ["sshd.service", "systemd-logind.service"]):
    try:
        bad.append(f"{units} built {rootops.build('service-restart', {'units': units})}")
    except rootops.Invalid:
        pass
if rootops.build("service-restart", {"units": ["sshd.service", "NetworkManager.service"]}) \
        != ["systemctl", "restart", "--", "sshd.service", "NetworkManager.service"]:
    bad.append("the safe pair did not build")
raise SystemExit("; ".join(bad) or 0)
PYEOF
)"
py_case "--restart-services runs nothing on the sudo route (ONEUP-0459)" "$(cat <<'PYEOF'
from oneup.engine import actions, privilege, proc, route
privilege._ROUTE = route.SUDO
ran = []
proc.run = lambda argv, **kw: (ran.append(list(argv)), (0, ""))[1]
privilege.sudo_init = lambda: ran.append(["sudo_init"])
rc = actions.restart_services(["sshd.service"])
raise SystemExit(0 if rc == 1 and not ran else f"rc={rc} ran={ran}")
PYEOF
)"
py_case "--restart-services asks the service, and a refused session never falls back" "$(cat <<'PYEOF'
import os
from oneup.engine import actions, privilege, route
privilege._ROUTE = route.SERVICE
os.environ.pop("ONEUP_BACKEND", None)
seen = []
privilege.sudo_init = lambda: seen.append(os.environ.get("ONEUP_BACKEND"))
privilege.root = lambda op, args, **kw: (seen.append((op, args)), (3, ""))[1]
rc = actions.restart_services(["sshd.service"])
want = ["service", ("service-restart", {"units": ["sshd.service"]})]
raise SystemExit(0 if rc == 3 and seen == want else f"rc={rc} seen={seen}")
PYEOF
)"
# ONEUP-0409: the download pass chose the service branch before any session existed. When
# opening it fell back to sudo, root_stream ran the table's bare row, so the guard and the
# stop wrapper were skipped and Stop went unheard mid-download.
py_case "a service route that falls back before the download keeps the stop wrapper (ONEUP-0409)" "$(cat <<'PYEOF'
from oneup.engine import actions, privilege, proc, rootops, route, service_client, transaction
privilege._ROUTE = route.SERVICE
service_client.has_session = lambda: False
privilege.sudo_init = lambda: setattr(privilege, "_ROUTE", route.SUDO)   # the fallback
actions.guard_current = lambda: False
seen = []
proc.stream_filtered = lambda argv, **kw: (seen.append(list(argv)), 0)[1]
transaction._download_pass()
wrapper = ["sudo", "env", "LC_ALL=C", "bash", "-c", transaction._STOP_WRAPPER, "_"]
if len(seen) != 1 or seen[0][:7] != wrapper:
    raise SystemExit(f"the download ran {seen}")
try:
    privilege.root_argv("system-download", {"cdn": False})
except rootops.Invalid:  # only the refusal: a TypeError is not one (ONEUP-0623)
    raise SystemExit(0)
raise SystemExit("root_argv built the bare system-download row for sudo")
PYEOF
)"
py_case "the table refuses what it does not define, and runs nothing" "$(cat <<'PYEOF'
from oneup.engine import privilege, proc, rootops
refused = [
    ("no-such-op", {}), ("cache-clean", {"extra": True}), ("repo-disable", {}),
    ("repo-disable", {"alias": "has space"}), ("repo-disable", {"alias": "/etc/passwd"}),
    ("repo-refresh", {"alias": "oss", "import_keys": False, "budget": 0}),
    ("repo-refresh", {"alias": "oss", "import_keys": False, "budget": True}),
    ("repo-refresh", {"alias": "oss", "import_keys": 1, "budget": 5}),
    ("snapshot-thin", {"algorithm": "all"}), ("orphans-remove", {"names": []}),
    ("orphans-remove", {"names": ["-rf"]}), ("orphans-remove", {"names": ["x" * 256]}),
    ("orphans-remove", {"names": ["a"] * (rootops.MAX_NAMES + 1)}),
    ("system-commit", {"cdn": True}),
]
bad = []
for op, args in refused:
    try:
        rootops.build(op, args)
        bad.append(f"{op} {args} built")
    except rootops.Invalid:
        pass
ran = []
proc.run = lambda argv, **kw: (ran.append(argv), (0, ""))[1]
if privilege.root("repo-disable", {"alias": "has space"}) != (1, "") or ran:
    bad.append(f"a refused operation ran {ran}")
raise SystemExit("; ".join(bad) or 0)
PYEOF
)"

echo "TEST: the engine's route to root follows ONEUP-0249 §4.7's table"
# engine_route decides from the environment and the activation file alone, so the window
# and the engine read the same answer. A fake jeepney stands in where the table needs one,
# and sys.modules["jeepney"] = None makes the import fail, as an uninstalled one does.
py_case "each row of the table picks its route" "$(cat <<'PYEOF'
import os, sys, tempfile, types
from oneup.engine import route
fd, present = tempfile.mkstemp()
os.close(fd)
absent = present + ".gone"
fake = types.ModuleType("jeepney")
cases = [
    ("sudo", present, fake, "sudo"), ("service", absent, None, "service"),
    (None, present, fake, "service"), ("", present, fake, "service"),
    ("auto", present, fake, "service"), ("auto", absent, fake, "sudo"),
    ("auto", present, None, "sudo"), ("Service", present, fake, "sudo"),
    ("bogus", present, fake, "sudo"),
]
bad = []
for backend, path, module, want in cases:
    route.ACTIVATION_FILE = path
    sys.modules["jeepney"] = module
    env = {} if backend is None else {"ONEUP_BACKEND": backend}
    if (got := route.engine_route(env)) != want:
        bad.append(f"{backend!r} with the file {'there' if path == present else 'absent'}"
                   f" and jeepney {'there' if module else 'blocked'} took {got}")
os.unlink(present)
raise SystemExit("; ".join(bad) or 0)
PYEOF
)"
py_case "the sudo route never imports jeepney (INV-12)" "$(cat <<'PYEOF'
import sys
asked = []
class Recorder:
    def find_spec(self, name, path=None, target=None):
        asked.append(name)
sys.meta_path.insert(0, Recorder())    # before the import, which must not try jeepney either
from oneup.engine import route
route.engine_route({"ONEUP_BACKEND": "sudo"})
route.ACTIVATION_FILE = "/nonexistent/oneup-activation"
route.engine_route({})
raise SystemExit(f"tried to import {asked}" if "jeepney" in asked else 0)
PYEOF
)"
py_case "every engine module imports with jeepney missing (INV-12)" "$(cat <<'PYEOF'
import importlib, pkgutil, sys
import oneup.engine
sys.modules["jeepney"] = None          # an import of it now fails, as an uninstalled one does
bad = []
for info in pkgutil.iter_modules(oneup.engine.__path__):
    if info.name == "__main__":
        continue
    try:
        importlib.import_module(f"oneup.engine.{info.name}")
    except ImportError as exc:
        bad.append(f"{info.name}: {exc}")
raise SystemExit("; ".join(bad) or 0)
PYEOF
)"
unreachable_case="$(cat <<'PYEOF'
import os
from oneup.engine import actions, markers, privilege, proc, route
ran, said = [], []
proc.run = lambda argv, **kw: (ran.append(list(argv)), (0, ""))[1]
markers.out = said.append
markers.err = said.append
actions.auth_current = lambda: False
privilege._start_keepalive = lambda: None
route.engine_route = lambda environ: route.SERVICE
# A bus that does not exist: the case must not ask this machine's real system bus,
# whose answer depends on what is installed here (testing.md §2).
os.environ["ONEUP_SERVICE_BUS"] = "unix:path=/nonexistent/oneup-test-bus"
bad = []
def init(backend, noninteractive=""):
    ran.clear(); said.clear()
    privilege._ROUTE = None
    os.environ["ONEUP_BACKEND"] = backend
    os.environ["ONEUP_NONINTERACTIVE"] = noninteractive
    try:
        privilege.sudo_init()
    except SystemExit as exc:
        return exc.code
    return None
if init("service") != 1 or ran or len(said) != 1:
    bad.append(f"forced service: ran {ran}, said {said}")
if init("auto", "1") != 1 or ran or len(said) != 1:
    bad.append(f"headless auto: ran {ran}, said {said}")
if init("auto") is not None or len(said) != 1 or [a[-1] for a in ran] != ["-v"]:
    bad.append(f"interactive auto: ran {ran}, said {said}")
os.environ["ONEUP_BACKEND"] = "service"
if privilege.chosen_route() != route.SUDO:
    bad.append("the route changed after it was chosen")
raise SystemExit("; ".join(bad) or 0)
PYEOF
)"
py_case "sudo_init falls back or ends the run when the service cannot be reached" "$unreachable_case"
# ONEUP-0378: the release runner has no jeepney, and the forced route crashed on its
# import instead of falling back. Hide it here so a machine that has it sees that too.
py_case "the same, with jeepney not installed" "import sys
sys.modules['jeepney'] = None
$unreachable_case"
# ONEUP-0360: over SSH polkit answered `challenge`, and the line said the service "could
# not be reached", which was untrue: it answered. Unreachable keeps its wording.
py_case "a challenge says the service cannot ask here, not that it is unreachable" "$(cat <<'PYEOF'
import os
from oneup.engine import actions, markers, privilege, proc, route, service_client
said = []
proc.run = lambda argv, **kw: (0, "")
markers.out = said.append
markers.err = said.append
actions.auth_current = lambda: False
privilege._start_keepalive = lambda: None
route.engine_route = lambda environ: route.SERVICE
service_client.has_session = lambda: False
os.environ["ONEUP_BACKEND"] = "auto"
os.environ["ONEUP_NONINTERACTIVE"] = ""
bad = []
# ONEUP-0425: any other refusal (Busy, say) is an answer too, so it is not "unreachable".
for error, want in ((service_client.Refused("NotAuthorized", "challenge"), "cannot ask"),
                    (service_client.Unreachable("no bus"), "could not be reached"),
                    (service_client.Refused("Busy", "another run holds it"),
                     "turned the request down")):
    def refuse(**kw):
        raise error
    service_client.open_session = refuse
    said.clear()
    privilege._ROUTE = None
    privilege.sudo_init()
    if len(said) != 1 or want not in said[0]:
        bad.append(f"{error!r}: said {said}")
raise SystemExit("; ".join(bad) or 0)
PYEOF
)"

echo "TEST: the AppImage build fetches only pinned, checksummed files (ONEUP-0391)"
# The runtime is copied into every shipped AppImage and appimagetool runs inside the
# build, and both came from the moving `continuous` release unchecked — a build whose
# output nobody chose (security.md §8.2). Every URL the script fetches must go through
# fetch_pinned with a sha256 beside it.
root_dir="$REPO_ROOT"
build="$(grep -vE '^[[:space:]]*#' "$root_dir/packaging/appimage/build-appimage.sh")"
check_absent "the AppImage build names no moving 'continuous' release" "continuous" "$build"
check "the AppImage build fetches at least one file" "https://" "$build"
check_absent "every URL the AppImage build fetches carries a pinned sha256" "unpinned" \
    "$(grep -E '[a-z][a-z0-9+.-]*://' <<<"$build" \
       | grep -vE '^[[:space:]]*fetch_pinned "https://[^"]+" [0-9a-f]{64} ' \
       | sed 's/^/unpinned: /')"
check "fetch_pinned verifies the checksum" "sha256sum -c" "$build"
# The same for what pip installs. A pin with no hash takes any file published under that
# version, and a file with no hashes at all turns pip's checking off without a word, so
# every pin must carry its own (ONEUP-0430).
reqs="$(grep -vE '^[[:space:]]*#' "$root_dir/packaging/appimage/requirements.txt")"
check "the AppImage's pip set pins at least one package" "==" "$reqs"
check_absent "every package the AppImage installs carries a sha256 hash" "unhashed" \
    "$(awk '/==/ { if (pin != "" && !seen) print "unhashed: " pin; pin = $1; seen = 0; next }
            /--hash=sha256:[0-9a-f]{64}/ { seen = 1 }
            END { if (pin != "" && !seen) print "unhashed: " pin }' <<<"$reqs")"
# A pin with no wheel would build from source, and pip fetches the build's own tools
# outside hash checking. So every install of a requirements file takes wheels only.
installs="$(grep -hE 'pip"? install .*-r ' "$root_dir/packaging/appimage/build-appimage.sh" \
                "$root_dir/.github/workflows/release.yml" | grep -vE '^[[:space:]]*#')"
check "the build and the workflow install from requirements files" "requirements.txt" "$installs"
check_eq "every such install refuses a source build (ONEUP-0474)" "" \
    "$(grep -v -- '--only-binary :all:' <<<"$installs")"

echo "TEST: the service ships no polkit file and its unit never kills a transaction (ONEUP-0249 INV-13)"
# CVE-2018-1106's shape is a convenience .rules file shipped with the package; an
# [Install] section would start the service at boot; and without KillMode=process,
# stopping the service would take the running zypper with it.
root_dir="$REPO_ROOT"
unit="$root_dir/data/oneup-service.service"
spec=$(grep -vE '^[[:space:]]*#' "$root_dir/packaging/rpm/oneup.spec")
check        "the RPM spec was read" "Name:" "$spec"      # ONEUP-0623: nothing holds no polkit
check_absent "the RPM spec installs nothing for polkit" "polkit" "$spec"
check_absent "data/ holds no polkit rule or action" "found" \
    "$(find "$root_dir/data" -name '*.rules' -o -name '*.policy' | sed 's/^/found /')"
check_absent "the unit has no [Install] section" "[Install]" \
    "$(grep -vE '^[[:space:]]*#' "$unit" 2>/dev/null)"
check "the unit sets KillMode=process" "KillMode=process" \
    "$(grep -vE '^[[:space:]]*#' "$unit" 2>/dev/null)"
check "the unit starts the launcher the spec names" "ExecStart=/usr/libexec/oneup-service" \
    "$(cat "$unit" 2>/dev/null)"
# Measured 2026-10-16 (ONEUP-0283): under ProtectHome=, systemd's own post-transaction
# trigger failed on a read-only /root and /run/user during a real kernel update.
check_absent "the unit sets no ProtectHome=" "ProtectHome=" \
    "$(grep -vE '^[[:space:]]*#' "$unit" 2>/dev/null)"
# Measured 2026-11-18: under SystemCallArchitectures=native, a 32-bit package's scriptlet
# (glibc-32bit's /usr/sbin/iconvconfig-32) died with SIGSYS and rpm aborted the update.
check_absent "the unit sets no SystemCallArchitectures=" "SystemCallArchitectures=" \
    "$(grep -vE '^[[:space:]]*#' "$unit" 2>/dev/null)"
# ONEUP-0406: the paused-sources record lives in /var/lib/oneup, which systemd makes.
check "the unit gives the service /var/lib/oneup" "StateDirectory=oneup" \
    "$(grep -vE '^[[:space:]]*#' "$unit" 2>/dev/null)"

# Starts the real service over $d's mocks, on a private bus: sets serve and bus. An empty
# address would mean the machine's real system bus, and the real service.
start_private_service() {
    python3 "$REPO_ROOT/tests/service-test.py" --serve "$d" &
    serve=$!
    for _ in $(seq 100); do [[ -e "$d/serve.ready" ]] && break; sleep 0.1; done
    bus=$(cat "$d/bus.address" 2>/dev/null)
    if [[ -z "$bus" ]]; then
        echo "  FAIL - setup: the private bus did not start"; FAIL=$((FAIL+1))
        bus="unix:path=$d/no-such-bus"
    fi
}

echo "TEST: the service route updates with no sudo and the same markers (ONEUP-0249 INV-8, INV-11, INV-16)"
# The real service, on a private bus with a fake polkit, run by tests/service-test.py's
# --serve mode over THIS scenario's mocks. The same update runs on each route; the
# service route must call sudo zero times and print the same marker stream.
if ! command -v dbus-daemon >/dev/null || ! python3 -c 'import jeepney' 2>/dev/null; then
    echo "  SKIP - needs dbus-daemon and jeepney"
else
d=$(mktemp -d); setup_common "$d"
# Counts every sudo call, then behaves as setup_common's.
wrap_sudo "$d" <<'EOF'
echo "$*" >> "${0%/*}/sudo.calls"
EOF
cat > "$d/zypper" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *refresh*)          exit 0 ;;
  # An alias setup_common's repository files define: the service checks it (§4.2).
  *" lr "*|*" lr -u"*) echo "1 | download.opensuse.org-oss | X | Yes | (r ) | Yes | http://x"
                      exit 0 ;;
  *dry-run*)          echo "1 package to upgrade."; echo "Overall download size: 10.0 KiB."; exit 0 ;;
  *download-only*)    echo "Retrieving: alpha-2.0-1.1.x86_64 (Main Repository) (1/1),  10.0 KiB"
                      echo "Retrieving: alpha-2.0-1.1.x86_64.rpm [done]"; exit 0 ;;
  *dup*|*update*)     echo "(1/1) Installing: alpha-2.0-1.1.x86_64 [...done]"; exit 0 ;;
  *needs-rebooting*)  exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
start_private_service
out_sudo=$(run_engine "$d" --steps=system)
rm -f "$d/sudo.calls" "$d/polkit.log"
out_service=$(ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" run_engine "$d" --steps=system)
check "the service route's run succeeds" "@@STEP_END@@|system|ok" "$out_service"
if [[ ! -s "$d/sudo.calls" ]]; then
    echo "  ok   - the service route calls sudo zero times (INV-8)"; PASS=$((PASS+1))
else
    echo "  FAIL - the service route called sudo: $(head -3 "$d/sudo.calls" | tr '\n' ';')"
    FAIL=$((FAIL+1))
fi
# @@TIMING@@ carries elapsed seconds, which no two runs share.
markers_of() { grep '^@@' | grep -v '^@@TIMING@@'; }
if diff <(markers_of <<<"$out_sudo") <(markers_of <<<"$out_service") >/dev/null; then
    echo "  ok   - both routes print the same marker stream (INV-8)"; PASS=$((PASS+1))
else
    echo "  FAIL - the routes' marker streams differ:"; FAIL=$((FAIL+1))
    diff <(markers_of <<<"$out_sudo") <(markers_of <<<"$out_service") | head -10 \
        | sed 's/^/         /'
fi
check "a run started by hand lets polkit ask (INV-16)" '"flags": 1' \
    "$(cat "$d/polkit.log" 2>/dev/null)"
rm -f "$d/polkit.log"
ONEUP_NONINTERACTIVE=1 ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" \
    run_engine "$d" --steps=system >/dev/null
check "ONEUP_NONINTERACTIVE=1 never lets polkit ask (INV-16)" '"flags": 0' \
    "$(cat "$d/polkit.log" 2>/dev/null)"
check_absent "and it never sends flags 1" '"flags": 1' "$(cat "$d/polkit.log" 2>/dev/null)"
out=$(ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" run_engine "$d" --auth-status)
check "--auth-status is on when CanUpdate says yes (ONEUP-0249 INV-11)" "@@AUTH@@|on" "$out"
echo '{"org.freedesktop.packagekit.system-update": "no"}' > "$d/polkit.answers"
out=$(ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" run_engine "$d" --auth-status)
check "--auth-status is off when CanUpdate says no (ONEUP-0249 INV-11)" "@@AUTH@@|off" "$out"
out=$(ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" run_engine "$d" --steps=system)
check "polkit's no ends a forced service run without a password box" \
    "Authentication failed or cancelled" "$out"
check_absent "and runs no update" "@@STEP_END@@|system|ok" "$out"
# The user's Stop on the service route: the engine forwards it once, the service sends
# SIGTERM, and zypper's 105 reads as a stop, as on the sudo route (§4.6, ONEUP-0275).
rm -f "$d/polkit.answers"
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *refresh*)        exit 0 ;;
  *" lr "*|*" lr -u"*) echo "1 | download.opensuse.org-oss | X | Yes | (r ) | Yes | http://x"
                    exit 0 ;;
  *download-only*)
      trap 'echo "Trying to exit gracefully..."; exit 105' TERM
      echo "Preloading: demo-1.0.x86_64.rpm [done]"
      touch "$d/stop.request"          # user hits Stop while packages are downloading
      sleep 30 & wait \$!
      exit 0 ;;
  *dup*|*update*)   touch "$d/COMMIT-RAN"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$d/zypper"
out=$(ONEUP_STOP_POLL_SECONDS=0.2 ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" \
      run_engine "$d" --steps=system 2>&1)
check        "service route: Stop reaches zypper as SIGTERM" "Trying to exit gracefully" "$out"
check        "service route: the stopped step is skipped"   "@@STEP_END@@|system|skip" "$out"
check        "service route: the run reports stopped"       "@@DONE@@|stopped" "$out"
if [[ ! -e "$d/COMMIT-RAN" ]]; then
    echo "  ok   - service route: the commit pass never ran"; PASS=$((PASS+1))
else
    echo "  FAIL - service route: the commit pass ran after a stop"; FAIL=$((FAIL+1))
fi
kill "$serve" 2>/dev/null; wait "$serve" 2>/dev/null
rm -rf "$d"
fi

echo "TEST: the check counts the update's own dry run (ONEUP-0329)"
py_case "check-dry-run is system-commit's argv, bounded and as XML, on Tumbleweed and Leap (INV-3)" "$(cat <<'PYEOF'
from oneup.engine import privilege, rootops, transaction
timeout = (privilege.REFRESH_SUDO_ARGV or ["timeout"])[0]
bad, seen = [], set()
for leap in (False, True):
    transaction._is_leap = lambda leap=leap: leap
    env, locale, zypper, *rest = rootops.build("system-commit", {"cdn": False})
    want = [timeout, str(rootops.CHECK_DRY_RUN_SECONDS), env, locale, zypper, "--xmlout",
            *rest, "--dry-run"]
    got = rootops.build("check-dry-run")
    seen.add(tuple(got))
    if got != want:
        bad.append(f"leap={leap}: {got}")
if len(seen) != 2:
    bad.append("Tumbleweed and Leap built the same argv")
raise SystemExit("; ".join(bad) or 0)
PYEOF
)"
py_case "on the sudo route the check never imports jeepney, and says at least (INV-8)" "$(cat <<'PYEOF'
import contextlib, io, sys
asked = []
class Recorder:
    def find_spec(self, name, path=None, target=None):
        asked.append(name)
sys.meta_path.insert(0, Recorder())
from oneup.engine import actions, pending
sys.modules.pop("jeepney", None)
pending.system_updates = lambda sizes: pending.SystemListing(0, True, 4, [], [])
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    actions._check_system(False)
if any(name.startswith("jeepney") for name in asked):
    raise SystemExit("imported jeepney")
want = "@@CHECK@@|system|4|system package(s)|at-least"
raise SystemExit(0 if want in buf.getvalue().splitlines() else buf.getvalue())
PYEOF
)" ONEUP_BACKEND=sudo

if ! command -v dbus-daemon >/dev/null || ! python3 -c 'import jeepney' 2>/dev/null; then
    echo "  SKIP - the service-route scenarios need dbus-daemon and jeepney"
else
# One service and one folder serve every scenario from here to its `kill "$serve"`.
d=$(mktemp -d); setup_common "$d"; pkg_raw_tree "$d"
cat > "$d/zstdcat" <<'EOF'
#!/usr/bin/env bash
cat "$2"
EOF
chmod +x "$d/zstdcat"
# The rootless list the fallback reads: two updates.
cat > "$d/list.xml" <<'XML'
<?xml version='1.0'?>
<stream><update-status version="0.6"><update-list>
<update name="vlc" edition="3.0-2.1" arch="x86_64" kind="package" edition-old="3.0-1.1"><source url="http://p" alias="oss"/></update>
<update name="bash" edition="5.3-2.1" arch="x86_64" kind="package" edition-old="5.3-1.1"><source url="http://p" alias="oss"/></update>
</update-list></update-status></stream>
XML
cat > "$d/repos.xml" <<'XML'
<stream><repo-list><repo alias="oss" name="Main Repository (OSS)"/></repo-list></stream>
XML
# INV-4's fixture, the twin of tests/parsers-test.py's CHANGE_XML: nine distinct packages,
# one of them `-bad`, twelve <solvable> tags, packages-to-change 99.
cat > "$d/dry.xml" <<'XML'
<?xml version='1.0'?>
<stream>
<install-summary download-size="1" space-usage-diff="0" packages-to-change="99" need-restart="0" need-reboot="0">
<to-upgrade>
<solvable type="package" name="a" edition="2-1" arch="x86_64" repository="oss" edition-old="1-1"/>
<solvable type="product" name="openSUSE" edition="20261023-0" arch="x86_64" repository="oss" edition-old="20261020-0"/>
</to-upgrade>
<to-upgrade-change-arch>
<solvable type="package" name="b" edition="2-1" arch="noarch" repository="oss" edition-old="1-1" arch-old="x86_64"/>
</to-upgrade-change-arch>
<to-reinstall>
<solvable type="package" name="c" edition="1-1" arch="x86_64" repository="oss" edition-old="1-1"/>
</to-reinstall>
<to-change-arch>
<solvable type="package" name="-bad" edition="1-1" arch="noarch" repository="oss" edition-old="1-1"/>
</to-change-arch>
<to-change-vendor>
<solvable type="package" name="e" edition="0.9-1" arch="x86_64" repository="oss" edition-old="1.0-1"/>
<solvable type="package" name="v" edition="2-1" arch="x86_64" repository="oss" edition-old="1-1"/>
</to-change-vendor>
<to-downgrade>
<solvable type="package" name="e" edition="0.9-1" arch="x86_64" repository="oss" edition-old="1.0-1"/>
</to-downgrade>
<to-downgrade-change-arch>
<solvable type="package" name="f" edition="0.9-1" arch="noarch" repository="oss" edition-old="1.0-1" arch-old="x86_64"/>
</to-downgrade-change-arch>
<to-install>
<solvable type="package" name="g" edition="1-1" arch="x86_64" repository="oss"/>
<solvable type="package" name="a" edition="2-1" arch="x86_64" repository="oss"/>
</to-install>
<to-remove>
<solvable type="package" name="h" edition="3-1" arch="x86_64" repository="@System"/>
</to-remove>
</install-summary>
</stream>
XML
# ONEUP-0329 INV-11: one change names the repository by alias, one by display name. pkg_raw_tree's
# primary file lists both vlc editions, so each finds its own size.
mv "$d/zypp-raw/packman" "$d/zypp-raw/oss"
cat > "$d/dry-sizes.xml" <<'XML'
<stream><install-summary packages-to-change="2">
<to-upgrade><solvable type="package" name="vlc" edition="3.0-2.1" arch="x86_64" repository="oss" edition-old="3.0-1.1"/></to-upgrade>
<to-downgrade><solvable type="package" name="vlc" edition="3.0-1.1" arch="x86_64" repository="Main Repository (OSS)" edition-old="3.0-2.1"/></to-downgrade>
</install-summary></stream>
XML
# The service runs this zypper as root; `dry.mode` picks what its dry run does.
# `zypper.calls` logs every call, engine's and service's; `repos.table` is `lr -u`'s.
cat > "$d/zypper" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$d/zypper.calls"
case "\$*" in
  *" lr -u"*) cat "$d/repos.table" 2>/dev/null; exit 0 ;;
  *list-updates*) cat "$d/list.xml"; exit 0 ;;
  *--xmlout*--dry-run*)
    case "\$(cat "$d/dry.mode" 2>/dev/null)" in
      exit4)     echo '<stream><message type="error">Problem: a choice</message></stream>'; exit 4 ;;
      malformed) echo '<stream><install-summary packages-to-change="3"'; exit 0 ;;
      nosummary) echo '<stream><message type="info">Loading</message></stream>'; exit 0 ;;
      unknown)   sed 's/to-downgrade-change-arch/to-sidegrade/g' "$d/dry.xml"; exit 0 ;;
      sleep)     exec sleep 30 ;;
      sizes)     cat "$d/dry-sizes.xml"; exit 0 ;;
      skipped)   cat "$d/dry.xml"; exit 106 ;;
      *)         cat "$d/dry.xml"; exit 0 ;;
    esac ;;
  *--xmlout*repos*) cat "$d/repos.xml"; exit 0 ;;
  *" refresh "*) [[ -e "$d/refresh.fail" ]] && exit 4; exit 0 ;;
  *" clean"*)    # held while clean.hold is there; the count bounds a forgotten one
    for ((i = 0; i < 600; i++)); do [[ -e "$d/clean.hold" ]] || break; sleep 0.1; done; exit 0 ;;
esac
exit 0
EOF
chmod +x "$d/zypper"
# A 2-second ceiling for every dry run here: the fixtures answer at once, and INV-7's
# sleeping mock must end at the ceiling.
ONEUP_CHECK_DRY_RUN_SECONDS=2 start_private_service
# A --check on the service route, ONEUP_NONINTERACTIVE unset. Arguments holding `=` are
# environment for this one run; any others go to the engine.
service_check() {
    (
        unset ONEUP_NONINTERACTIVE
        export ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus"
        local extra=() a
        for a in "$@"; do if [[ "$a" == *=* ]]; then export "${a?}"; else extra+=("$a"); fi; done
        run_engine "$d" --check --steps=system "${extra[@]}"
    )
}
# A second session whose cache-clean job holds the service until release_job, never for a
# fixed time, which a loaded machine can spend before it asks.
hold_job() {
    : > "$d/clean.hold"; rm -f "$d/held"
    ONEUP_SERVICE_BUS="$bus" PYTHONPATH="$REPO_ROOT" python3 -c '
import sys
from oneup.engine import service_client as s
s.open_session(interactive=False, import_keys=False)
job = s.run("cache-clean", {}, merge_stderr=True)
open(sys.argv[1], "w").close()
job.wait()
s.close()' "$d/held" &
    holder=$!
    for _ in $(seq 50); do [[ -e "$d/held" ]] && break; sleep 0.1; done
}
release_job() {
    rm -f "$d/clean.hold"
    wait "$holder" 2>/dev/null
}
fallback_ok() {  # cause, output
    check "$1: the rootless count, marked at least (INV-6)" \
        "@@CHECK@@|system|2|system package(s)|at-least" "$2"
    check "$1: the total is marked too" "@@CHECK@@|TOTAL|2|updates available|at-least" "$2"
    check "$1: today's rows, byte for byte" "@@CHECK_ITEM@@|system|vlc|3.0-1.1|3.0-2.1|0|Main Repository (OSS)" "$2"
    check "$1: the check finishes" "@@DONE@@|ok" "$2"
}

echo "TEST: the service-route check counts the packages its dry run lists (ONEUP-0329 INV-1, INV-2, INV-4)"
rm -f "$d/polkit.log"
out=$(service_check)
check_eq "INV-4 the count is every distinct package, with no basis" \
    "@@CHECK@@|system|9|system package(s)" "$(grep '^@@CHECK@@|system|' <<<"$out")"
check_eq "INV-4 the total carries no basis either" \
    "@@CHECK@@|TOTAL|9|updates available" "$(grep '^@@CHECK@@|TOTAL|' <<<"$out")"
check_eq "INV-4 one row per valid package name" "8" "$(grep -c '^@@CHECK_ITEM@@|system|' <<<"$out")"
check "INV-4 a vendor change takes its other listing's word" \
    "@@CHECK_ITEM@@|system|e|1.0-1|0.9-1|0|Main Repository (OSS)|downgrade" "$out"
check "INV-4 a new package has no old edition" "@@CHECK_ITEM@@|system|g||1-1|0|Main Repository (OSS)|new" "$out"
check "INV-4 a removal keys on its own edition, with no repository" \
    "@@CHECK_ITEM@@|system|h|3-1|3-1|0||remove" "$out"
check "INV-2 the check asks polkit with flags 0" '"flags": 0' "$(cat "$d/polkit.log" 2>/dev/null)"
check_absent "INV-2 and never with flags 1" '"flags": 1' "$(cat "$d/polkit.log" 2>/dev/null)"

py_case "INV-1 the service-route check reaches root without privilege's sudo paths" "$(cat <<'PYEOF'
from oneup.engine import pending, privilege
def refuse(*args, **kwargs):
    raise SystemExit("the check called privilege")
privilege.sudo_init = privilege.root = privilege.sudo = refuse
got = pending.system_changes(False)
raise SystemExit(0 if got.exact and got.count == 9 else f"got {got}")
PYEOF
)" ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" PATH="$d:$PATH"

echo "TEST: the check refreshes an enabled repository whose autorefresh is off (ONEUP-0466)"
# The dry run's own refresh skips a repository whose autorefresh is off, as
# OBS's .repo files leave it; the update refreshes every enabled one by name. The
# aliases are the service's own repository files' (`service-test.py`), or it refuses.
printf '%s\n' "# | Alias | Name | Enabled | GPG Check | Refresh | URI" \
    "1 | oss   | O | Yes | (r ) Yes | Yes | http://o/" \
    "2 | packman | P | Yes | (r ) Yes | No  | http://u/" \
    "3 | offrepo | F | No  | (r ) Yes | No  | http://f/" > "$d/repos.table"
rm -f "$d/zypper.calls"
out=$(service_check)
calls=$(cat "$d/zypper.calls" 2>/dev/null)
check "ONEUP-0466 a check refreshes an enabled repository with autorefresh off" \
    "refresh packman" "$calls"
check_absent "ONEUP-0466 but not one zypper refreshes itself" "refresh oss" "$calls"
check_absent "ONEUP-0466 nor a disabled one" "refresh offrepo" "$calls"
check_eq "ONEUP-0466 before the dry run" "refresh packman" \
    "$(grep -E 'refresh packman|--dry-run' <<<"$calls" | head -1 | grep -o 'refresh packman')"
check "ONEUP-0466 and the count is still the dry run's" "@@CHECK@@|system|9|system package(s)" "$out"

echo "TEST: a run just after a check does not fetch the update lists again (ONEUP-0384)"
# The files' own times stand for the last change to a source, so they start well before.
touch -d '1 hour ago' "$d"/repos.d/*.repo "$d/repos.d"
run_fetches() { run_engine "$d" --steps=system "$@" | grep -c '^@@REFRESH@@'; }
service_check > /dev/null
out=$(run_engine "$d" --steps=system)
check_absent "ONEUP-0384 the run fetches no list" "@@REFRESH@@" "$out"
check "ONEUP-0384 and says why" "Not fetching the update lists again" "$out"
check "ONEUP-0384 and still updates" "@@STEP_END@@|system|ok" "$out"
check_eq "ONEUP-0384 one check excuses one run: the next fetches" "2" "$(run_fetches)"
service_check > /dev/null; touch -d '9 minutes ago' "$d/lists-checked"
check_eq "ONEUP-0384 a check nine minutes old still counts" "0" "$(run_fetches)"
service_check > /dev/null; touch -d '11 minutes ago' "$d/lists-checked"
check_eq "ONEUP-0384 one eleven minutes old does not" "2" "$(run_fetches)"
service_check > /dev/null; touch -d '5 minutes' "$d/lists-checked"
check_eq "ONEUP-0384 nor one dated in the future" "2" "$(run_fetches)"
service_check > /dev/null; touch "$d/repos.d/oss.repo"
check_eq "ONEUP-0384 nor one from before a source was changed" "2" "$(run_fetches)"
touch -d '1 hour ago' "$d/repos.d/oss.repo"
service_check > /dev/null
check_eq "ONEUP-0384 a run that imports signing keys always fetches" "2" "$(run_fetches --import-keys)"
check_eq "ONEUP-0384 and uses the check up, so a retry fetches too" "2" "$(run_fetches)"
rm -f "$d/lists-checked"; touch "$d/refresh.fail"; service_check > /dev/null; rm -f "$d/refresh.fail"
check_eq "ONEUP-0384 a check that could not fetch a list does not count" "2" "$(run_fetches)"
echo skipped > "$d/dry.mode"; service_check > /dev/null; echo fixture > "$d/dry.mode"
check_eq "ONEUP-0384 nor one whose dry run set a source aside" "2" "$(run_fetches)"
service_check ONEUP_BACKEND=sudo > /dev/null
check_eq "ONEUP-0384 nor the rootless check, which fetches nothing" "2" "$(run_fetches)"
rm -f "$d/repos.table"

echo "TEST: a dry run's package finds its size by either name of its repository (ONEUP-0329 INV-11)"
echo sizes > "$d/dry.mode"
out=$(service_check --sizes)
check "ONEUP-0329 INV-11 a repository named by alias finds its size and shows its name" \
    "@@CHECK_ITEM@@|system|vlc|3.0-1.1|3.0-2.1|222|Main Repository (OSS)|upgrade" "$out"
check "ONEUP-0329 INV-11 a repository named by display name does too" \
    "@@CHECK_ITEM@@|system|vlc|3.0-2.1|3.0-1.1|111|Main Repository (OSS)|downgrade" "$out"

echo "TEST: a dry run that gives no answer falls back to the rootless count (ONEUP-0329 INV-6, INV-7)"
for mode in exit4 malformed nosummary unknown; do
    echo "$mode" > "$d/dry.mode"
    fallback_ok "dry run $mode" "$(service_check)"
done
echo fixture > "$d/dry.mode"
fallback_ok "service unreachable" "$(service_check ONEUP_SERVICE_BUS="unix:path=$d/no-bus")"
echo '{"org.freedesktop.packagekit.system-update": "no"}' > "$d/polkit.answers"
fallback_ok "polkit says no" "$(service_check)"
rm -f "$d/polkit.answers"
hold_job
fallback_ok "another session's job (Busy)" "$(service_check)"
release_job

echo sleep > "$d/dry.mode"
started=$SECONDS
out=$(service_check)
check "INV-7 the dry run ends at its ceiling (124)" "dry run exited 124" "$out"
check "INV-7 and the check falls back" "@@CHECK@@|system|2|system package(s)|at-least" "$out"
# Well inside the mock's 30 s sleep; the whole check runs in this time, not the dry run alone.
check "INV-7 and does not wait out the sleep" "yes" "$( (( SECONDS - started < 20 )) && echo yes)"
echo fixture > "$d/dry.mode"

echo "TEST: a live run stands the check's dry run down, a stale record does not (ONEUP-0329 INV-12)"
bash -c 'exec -a oneup.engine sleep 30' & live=$!
sleep 0.2
printf '%s\n%s\n%s\n%s\n' "$live" "$d/other.log" "system" "$(date +%s)" > "$d/live.state"
before=$(grep -cE 'session (opened|refused)' "$d/service.log")
opened=$(grep -c 'session opened' "$d/service.log")
out=$(service_check ONEUP_RUN_STATE="$d/live.state")
check "INV-12 a check during a run falls back" "@@CHECK@@|system|2|system package(s)|at-least" "$out"
check_eq "INV-12 and opens no service session" "$before" "$(grep -cE 'session (opened|refused)' "$d/service.log")"
kill "$live"; wait "$live" 2>/dev/null
out=$(service_check ONEUP_RUN_STATE="$d/live.state")
check "INV-12 a dead holder's record does not stand it down" "@@CHECK@@|system|9|" "$out"
check_eq "INV-12 so it opens a session" "$((opened + 1))" "$(grep -c 'session opened' "$d/service.log")"

echo "TEST: a run's root operation waits out another session's job, up to its ceiling (ONEUP-0329 INV-9)"
inv9='
import contextlib, io, os, sys
from oneup.engine import privilege
class Heard(io.StringIO):
    def write(self, text):
        # Given the hold file, let the other job end once the wait has been said.
        if "Waiting for another OneUp task" in text and len(sys.argv) > 1:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(sys.argv[1])
        return super().write(text)
buf = Heard()
with contextlib.redirect_stdout(buf):
    privilege.sudo_init()
    rc, _ = privilege.root("release-lock")
said = buf.getvalue().count("Waiting for another OneUp task to finish")
print(rc, said)'
hold_job
got=$(ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" ONEUP_NONINTERACTIVE=1 ONEUP_BUSY_WAIT_SECONDS=30 \
      PATH="$d:$PATH" PYTHONPATH="$REPO_ROOT" XDG_STATE_HOME="$d/xdg" \
      python3 -c "$inv9" "$d/clean.hold" 2>/dev/null)
check_eq "INV-9 a root operation waits for the other job, saying so once, then runs" "0 1" "$got"
release_job
hold_job
got=$(ONEUP_BACKEND=service ONEUP_SERVICE_BUS="$bus" ONEUP_NONINTERACTIVE=1 ONEUP_BUSY_WAIT_SECONDS=1 \
      PATH="$d:$PATH" PYTHONPATH="$REPO_ROOT" XDG_STATE_HOME="$d/xdg" python3 -c "$inv9" 2>/dev/null)
check_eq "INV-9 past the ceiling it fails as before" "1 1" "$got"
release_job

echo "TEST: a run waits for zypp's lock on the service route, and stops on the sudo route (ONEUP-0329 INV-13)"
# The holder lives until the run ends, or, with `release`, until the run says it is waiting:
# a holder with a fixed life could be gone before a loaded machine reached the lock.
lock_run() {  # backend, wait seconds, [release]
    sleep 120 & lockpid=$!
    echo "$lockpid" > "$d/held-zypp.pid"
    : > "$d/lock.out"
    ONEUP_ZYPP_PID_FILE="$d/held-zypp.pid" ONEUP_BUSY_WAIT_SECONDS="$2" ONEUP_BACKEND="$1" \
        ONEUP_SERVICE_BUS="$bus" run_engine "$d" --steps=system > "$d/lock.out" &
    local run=$!
    if [[ ${3:-} == release ]]; then
        while kill -0 "$run" 2>/dev/null && ! grep -q '^Waiting for sleep' "$d/lock.out"; do
            sleep 0.1
        done
    else
        wait "$run"
    fi
    kill "$lockpid" 2>/dev/null; wait "$lockpid" 2>/dev/null
    wait "$run"
    cat "$d/lock.out"
}
out=$(lock_run service 60 release)
check_eq "INV-13 the service route waits, naming the holder once" "1" \
    "$(grep -c '^Waiting for sleep (process [0-9]*) to finish…$' <<<"$out")"
check "INV-13 and then reaches its system step" "@@STEP_BEGIN@@|system" "$out"
out=$(lock_run service 1)
check "INV-13 still held past the ceiling, it stops as busy" "@@HINT@@|package-manager-busy|" "$out"
out=$(lock_run sudo 10)
check "INV-13 the sudo route stops at once" "@@HINT@@|package-manager-busy|" "$out"
check_absent "INV-13 without waiting" "Waiting for sleep" "$out"
kill "$serve" 2>/dev/null; wait "$serve" 2>/dev/null
rm -rf "$d"
fi

echo "TEST: nothing cuts a running transaction off, log or no log (ONEUP-0487)"
# With no log there was no mirror either, so a window quitting mid-run raised out of the
# read loop, and out of its own except arm, before the drain.
py_case "an unwritable run log and a closed window leave the transaction running" '
import os, pathlib
from oneup.engine import proc, runstate
d = pathlib.Path(os.environ["XDG_STATE_HOME"])
(d / "file").touch()
done, say = d / "finished", os.dup(2)
r, w = os.pipe()
os.close(r)
os.dup2(w, 1)
os.dup2(w, 2)
try:
    runstate.install_log_mirror(d / "file" / "run.log")
    argv = ["sh", "-c", f"echo a; sleep 0.3; yes b | head -c 200000; echo yes > {done}"]
    rc = proc.stream_filtered(argv, step="system", phase="commit", log=d / "x.log", append=True)
except BaseException as exc:
    rc = repr(exc)
ok = rc == 0 and done.exists()
os.write(say, f"rc={rc} finished={done.exists()}\n".encode())
os._exit(0 if ok else 1)'
py_case "a fault while relaying a streamed child lets the child finish" '
import os, pathlib
from oneup.engine import proc
done = pathlib.Path(os.environ["XDG_STATE_HOME"]) / "finished"
def boom(_line):
    raise ValueError("a caller bug")
argv = ["sh", "-c", f"echo a; sleep 0.3; yes b | head -c 200000; echo yes > {done}; exit 3"]
try:
    rc, _ = proc.run(argv, stream=True, on_line=boom)
except ValueError:
    rc = "raised"
raise SystemExit(0 if rc == 3 and done.exists() else f"rc={rc} finished={done.exists()}")'
py_case "a fault reading a service job reads it to its end, and leaves the tally unknown" '
import os, pathlib
from oneup.engine import proc
d = pathlib.Path(os.environ["XDG_STATE_HOME"])
def boom(_line):
    raise ValueError("a parser bug")
proc.parsers.progress_total_bytes = boom
read = []
def lines():
    for n in range(5):
        read.append(n)
        yield f"{n}\n".encode()
try:
    rc = proc.stream_job(lines(), lambda: 3, step="system", phase="download",
                         log=d / "x.log", append=False)
except ValueError:
    rc = "raised"
sudo = proc.stream_filtered(["echo", "a"], step="system", phase="download", log=d / "x.log",
                            append=False)
ok = (rc, sudo) == (3, 0) and len(read) == 5 and proc.PROGRESS_SEEN is None
raise SystemExit(0 if ok else f"rc={rc} read={read} tally={proc.PROGRESS_SEEN!r}")'

echo "TEST: every root zypper op waits for the lock, and only once over (ONEUP-0488)"
py_case "the download and the commit each wait the lock out and run again" "$LOCK_RETRY_STUBS"'
import pathlib
from oneup.engine import actions, proc, transaction
repos.lock_holder = lambda: None
proc.stream_filtered = lambda argv, **_kw: (calls.append(argv), 7 if len(calls) == 1 else 0)[1]
commit = privilege.root_stream("system-commit", {"cdn": False}, step="system", phase="install",
                               log=pathlib.Path("x"), append=True)
first = len(calls)
calls.clear()
actions.guard_current = lambda: False
ok = transaction._download_pass()
raise SystemExit(0 if (commit, first, ok, len(calls)) == (0, 2, True, 2)
                 else f"commit={commit} in {first}, download={ok} in {len(calls)}")'
py_case "a Stop that ends the lock wait reads as stopped, in either pass" "$LOCK_RETRY_STUBS"'
from oneup.engine import proc, steps, transaction
proc.stop_pending = lambda: True
transaction.SYS_DL_RC = 7
download = transaction._download_status() and transaction.SYS_DL_RC
privilege.root_stream = lambda *_a, **_k: 7
commit = transaction._commit_pass()
ok = download == 143 and commit and steps.SYS_STOPPED
raise SystemExit(0 if ok else f"download={download} commit={commit} stopped={steps.SYS_STOPPED}")'
py_case "the clean-up re-enable still waits after an earlier wait timed out" "$LOCK_RETRY_STUBS"'
repos.lock_holder = lambda: None
privilege._LOCK_WAIT_GAVE_UP = True
repos.DISABLED[:] = ["packman"]
with contextlib.redirect_stderr(out):
    repos.restore_disabled()
raise SystemExit(0 if len(calls) == 2 and not out.getvalue()
                 else f"calls={len(calls)} said={out.getvalue()!r}")'
py_case "a call that falls back to sudo waits once, not once inside the other" '
from oneup.engine import privilege, repos, route
privilege.BUSY_POLL_SECONDS = 0.01
privilege._ROUTE = route.SERVICE
def fall_back():
    privilege._ROUTE = route.SUDO
    return False
privilege._service_session = fall_back
repos.lock_holder = lambda: None
calls = []
privilege.sudo = lambda argv, **_kw: (calls.append(argv), (7, ""))[1]
privilege.root("cache-clean")
raise SystemExit(0 if len(calls) == 2 else f"calls={len(calls)}")'

echo "TEST: dots with no line ending reach the window as they arrive (ONEUP-0489)"
py_case "a child's dots are passed on before their line ends" '
import sys, time
from oneup.engine import proc
class Console:
    seen = []
    def write(self, text):
        if text:
            self.seen.append((time.monotonic(), text))
    def flush(self):
        pass
real, sys.stdout = sys.stdout, Console()
lines = []
proc.run(["sh", "-c", "for i in 1 2 3; do printf .; sleep 0.4; done; echo done; printf tail"],
         stream=True, on_line=lines.append)
ended, sys.stdout = time.monotonic(), real
first, text = Console.seen[0][0], "".join(t for _, t in Console.seen)
ok = ended - first > 0.8 and text == "...done\ntail\n" and lines == ["...done", "tail"]
raise SystemExit(0 if ok else f"first {ended - first:.1f}s before the end, {text!r} {lines}")'
py_case "and so are a service job's" '
import contextlib, io
from oneup.engine import privilege, route, service_client
replies = iter([(b".", -1), (b".", -1), (b"\r\n", -1), (b"", 0)])
out, shown = io.StringIO(), []
def call(*_a, **_k):
    shown.append(out.getvalue())
    return next(replies)
service_client._call = call
privilege.chosen_route = lambda: route.SERVICE
privilege._service_session = lambda: True
privilege._service_job = lambda *_a, **_k: service_client.Job()
with contextlib.redirect_stdout(out):
    rc, _ = privilege.root("cache-clean", stream=True)
ok = rc == 0 and shown == ["", ".", "..", "..\n"]
raise SystemExit(0 if ok else f"rc={rc} shown before each read: {shown}")'

# ONEUP-0588: a big package downloads as one dot a second with no line ending, 78 s for
# 29.5 MiB at 400 KB/s, and the window calls 45 s of silence a stall.
echo "TEST: a transaction's dots reach the window before their line ends (ONEUP-0588)"
DOTS_CHECK='
import os, pathlib, sys, time
from oneup.engine import proc
log = pathlib.Path(os.environ["XDG_STATE_HOME"]) / "sys.log"
said = "Preloading Packages [...\nPreloading: a-1-1.noarch.rpm [done]\n.done]\ntail\n"
def wrong(text, marks):
    lines = text.splitlines(keepends=True)
    plain = "".join(l for l in lines if not l.startswith("@@"))
    if plain != said:
        return f"shown {text!r}"
    if [l for l in lines if l.startswith("@@PROGRESS")] != marks:
        return f"markers in {text!r}"
    if log.read_text() != said:
        return f"logged {log.read_text()!r}"
    return "" if proc.PROGRESS_SEEN == 1 else f"tally {proc.PROGRESS_SEEN}"
marks = ["@@PROGRESS@@|system|1|0|download|0|0\n"]'
py_case "on the sudo route, with every line and marker once and whole" "$DOTS_CHECK"'
class Console:
    seen = []
    def write(self, text):
        if text:
            self.seen.append((time.monotonic(), text))
    def flush(self):
        pass
real, sys.stdout = sys.stdout, Console()
mock = ("printf \"Preloading Packages [\"; for i in 1 2 3; do printf .; sleep 0.4; done; "
        "printf \"\\nPreloading: a-1-1.noarch.rpm [done]\\n.done]\\ntail\"")
rc = proc.stream_filtered(["sh", "-c", mock], step="system", phase="download", log=log,
                          append=False)
ended, sys.stdout = time.monotonic(), real
early = ended - Console.seen[0][0]
bad = wrong("".join(t for _, t in Console.seen), marks)
if early < 0.8:
    bad = f"the first output came {early:.1f}s before the end; {bad}"
raise SystemExit(bad or rc)'
py_case "and on the service route" "$DOTS_CHECK"'
import contextlib, io
from oneup.engine import privilege, route, service_client
replies = iter([(b"Preloading Packages [.", -1), (b".", -1), (b".", -1),
                (b"\nPreloading: a-1-1.noarch.rpm [done]\n.done]\ntail", -1), (b"", 0)])
out, shown = io.StringIO(), []
def call(*_a, **_k):
    shown.append(out.getvalue())
    return next(replies)
service_client._call = call
privilege.chosen_route = lambda: route.SERVICE
privilege._service_session = lambda: True
privilege._service_job = lambda *_a, **_k: service_client.Job()
with contextlib.redirect_stdout(out):
    rc = privilege.root_stream("system-commit", {"cdn": False}, step="system",
                               phase="download", log=log, append=False)
head = "Preloading Packages ["
bad = wrong(out.getvalue(), marks)
if shown[:4] != ["", head + ".", head + "..", head + "..."]:
    bad = f"shown before each read: {shown}; {bad}"
raise SystemExit(bad or rc)'
py_case "a read that fails among the dots ends their line before anything else is said" '
import contextlib, io, os, pathlib
from oneup.engine import proc
def chunks():
    yield b"dots .."
    raise OSError("gone")
out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    proc.stream_job(chunks(), lambda: 0, step="system", phase="download",
                    log=pathlib.Path(os.environ["XDG_STATE_HOME"]) / "x.log", append=False)
    proc.markers.marker("DONE", "ok")
lines = out.getvalue().splitlines()
raise SystemExit(0 if lines[0] == "dots .." and lines[-1] == "@@DONE@@|ok" else repr(lines))'

echo "TEST: the child-process kill helpers reach the whole group (ONEUP-0491)"
KILL_STUBS='
import os, pathlib, subprocess, time
from oneup.engine import proc
d = pathlib.Path(os.environ["XDG_STATE_HOME"])
def alive(pid):
    try:
        return pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] != "Z"
    except OSError:
        return False
def gone(pid):
    for _ in range(30):
        if not alive(pid):
            return True
        time.sleep(0.1)
    os.kill(pid, 9)
    return False'
py_case "a group whose leader was already reaped is still killed" "$KILL_STUBS"'
child = subprocess.Popen(["sh", "-c", "sleep 30 >/dev/null & echo $!"], stdout=subprocess.PIPE,
                         text=True, start_new_session=True)
left = int(child.stdout.readline())
child.wait()
proc.kill_group(child.pid)
raise SystemExit(0 if gone(left) else "the grandchild outlived kill_group")'
py_case "a budget ends a child that exited and left its pipe held" "$KILL_STUBS"'
import threading
daemons = []
class Timer(threading.Timer):
    def start(self):
        daemons.append(self.daemon)
        super().start()
proc.threading.Timer = Timer
began = time.monotonic()
rc = proc.stream_filtered(["sh", "-c", "sleep 8 & echo hi"], step="flatpak", phase="commit",
                          log=d / "x.log", append=True, deadline=1)
took = time.monotonic() - began
raise SystemExit(0 if rc == 124 and took < 6 and daemons == [True]
                 else f"rc={rc} took={took:.1f} daemon={daemons}")'
py_case "a quit while a bounded child is read takes the child down" "$KILL_STUBS"'
pid_file = d / "pid"
quits = []
def quit_now(_line):
    quits.append(1)
    raise KeyboardInterrupt
proc.parsers.progress_total_bytes = quit_now
try:
    proc.stream_filtered(["sh", "-c", f"echo $$ > {pid_file}; echo a; exec sleep 30"],
                         step="flatpak", phase="commit", log=d / "x.log", append=True, deadline=20)
except KeyboardInterrupt:
    pass
if not quits:  # the deadline alone ends the child too (ONEUP-0623)
    raise SystemExit("no quit was ever raised")
raise SystemExit(0 if gone(int(pid_file.read_text())) else "the child outlived the quit")'

echo "TEST: the state files survive a second hold and a clock put back (ONEUP-0492)"
py_case "a hold that ends leaves a later hold's files alone" '
import os, threading, time
from oneup.engine import runstate
runstate.HOLD_SECONDS = 1
def later():
    time.sleep(0.4)
    runstate.write_whole(runstate.HOLD_STATE, "999\nother.log\n1 MiB\n")
threading.Thread(target=later).start()
runstate.hold_for_go_ahead("x.log", "1 MiB", os.getpid(), os.getpid(), 0.1)
left = runstate.HOLD_STATE.exists() and runstate.HOLD_STATE.read_text().startswith("999")
raise SystemExit(0 if left else "the first hold deleted the record of the second")'
py_case "a TERM just as the hold is recorded leaves no record (ONEUP-0625)" '
import os
from oneup.engine import runstate
write = runstate.write_whole
def termed(path, text):
    write(path, text)
    raise SystemExit(143)     # what the TERM handler raises, at the worst moment
runstate.write_whole = termed
try:
    runstate.hold_for_go_ahead("x.log", "1 MiB", os.getpid(), os.getpid(), 0.1)
except SystemExit:
    pass
raise SystemExit("hold.state was left behind" if runstate.HOLD_STATE.exists() else 0)'
py_case "a Stop pressed after the clock went back still counts" '
import os, time
from oneup.engine import proc, runstate
runstate.claim_run_state("x.log", "system")
ahead = time.time() + 3600
os.utime(runstate.RUN_STATE, (ahead, ahead))
before = proc.stop_requested()
runstate.STOP_REQUEST.touch()
raise SystemExit(0 if (before, proc.stop_requested()) == (False, True) else "the Stop was ignored")'
py_case "a printed line is flushed once to the console and once to the log" '
import io
from oneup.engine import runstate
class Counted(io.StringIO):
    flushes = 0
    def flush(self):
        self.flushes += 1
console, log = Counted(), Counted()
mirror = runstate._Mirror(console, log)
print("a line", file=mirror, flush=True)
whole = (console.flushes, log.flushes)
print(".", end="", file=mirror, flush=True)
got = whole, (console.flushes, log.flushes)
raise SystemExit(0 if got == ((1, 1), (2, 2)) else f"flushes {got}")'
d=$(mktemp -d); setup_common "$d"
printf '#!/usr/bin/env bash\nexit 0\n' > "$d/zypper"; chmod +x "$d/zypper"
touch -d '1 hour' "$d/future-stop"
out=$(ONEUP_STOP_FILE="$d/future-stop" run_engine "$d" --steps=cache 2>&1)
check "a stop request dated in the future does not stop the run" "@@STEP_END@@|cache|ok" "$out"
rm -rf "$d"

echo "TEST: clean-up neither waits on a stuck refresh nor signals the wrong process (ONEUP-0493)"
d=$(mktemp -d)
printf '#!/usr/bin/env bash\nexec sleep 20\n' > "$d/sudo"; chmod +x "$d/sudo"
py_case "a refresh that hangs does not outlive the keep-alive" '
import time
from oneup.engine import privilege
privilege._start_keepalive()
thread = privilege._KEEPALIVE
time.sleep(0.3)
privilege.kill_keepalive()
raise SystemExit(0 if not thread.is_alive() else "the keep-alive thread is still running")' \
    "PATH=$d:$PATH"
rm -rf "$d"
ASKPASS_STUBS='
import os, pathlib, subprocess, time
from oneup.engine import privilege
d = pathlib.Path(os.environ["XDG_STATE_HOME"])
box = d / "askpass"
# The sleep outlives the script, and would hold open the pipe py_case reads.
box.write_text("#!/bin/sh\nsleep 20 >/dev/null 2>&1\n")
box.chmod(0o755)
privilege.ASKPASS = str(box)
prompt = privilege._PROMPT_MARKS[-1]
def ended(child):
    try:
        child.wait(2)
        return True
    except subprocess.TimeoutExpired:
        child.kill()
        return False'
py_case "a dialog whose parent only mentions sudo is taken down" "$ASKPASS_STUBS"'
# This process is the parent, and its own command line holds the word sudo.
child = subprocess.Popen([str(box), prompt])
time.sleep(0.3)
privilege.reap_orphaned_askpass()
raise SystemExit(0 if ended(child) else "the dialog was left on screen")'
py_case "a pid reused since the process list was read is left alone" "$ASKPASS_STUBS"'
child = subprocess.Popen(["sleep", "20"])
listing = f"{child.pid} 1 {box} {prompt}\n{child.pid} {box} {prompt}\n"
privilege.proc.run = lambda *_a, **_k: (0, listing)
privilege.reap_orphaned_askpass()
raise SystemExit(0 if not ended(child) else "an unrelated process was signalled")'

echo "TEST: a check of steps that have none is refused, never an all-clear (ONEUP-0494)"
d=$(mktemp -d); setup_common "$d"
out=$(run_engine "$d" --check --steps=orphans,cache 2>&1); rc=$?
check_eq "it exits 2" "2" "$rc"
check "it says why" "Nothing to check" "$out"
check_absent "it reports no total" "@@CHECK@@|TOTAL" "$out"
rm -rf "$d"
py_case "a Flatpak row that cannot be listed is not counted" '
import contextlib, io, types
from oneup.engine import actions
row = lambda app: types.SimpleNamespace(app=app, version="1", size="1", remote="flathub")
query = types.SimpleNamespace(result=lambda: ([row("org.good.App"), row("--bad name")], []))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    n, _ = actions._check_flatpak(query)
listed = out.getvalue().count("@@CHECK_ITEM@@")
raise SystemExit(0 if n == listed == 1 else f"counted {n}, listed {listed}")'

echo "TEST: every marker keeps its field layout (ONEUP-0044 INV-5a, ONEUP-0126)"
# The marker census counts distinct NAMES, so it cannot see a field appended to a marker
# that already exists, and gate G2 compares the two engines' streams, so a change made in
# both compares equal. This reads every marker line every scenario above produced through
# run_engine and checks its field count against docs/reference/marker-protocol.md §3.
#
# Each entry is a set: "4/6" means exactly 4 or exactly 6 — PROGRESS carries its two byte
# fields only while downloading, and STEP_END, CHECK, CHECK_ITEM, PKG, REMEDY and REBOOT each
# have an optional tail. PKG takes four counts, its heading's nested brackets: `downloading`
# adds `bytes` alone, and `change` comes only after the seventh. "1+" and "2+" are floors, and
# only HINT and CHECK_UNKNOWN take one: their trailing fields are a list of arguments whose length varies
# with the code (§3). §1.1 has the Python emitter rewrite "|" in every field, so every other
# count is exact.
declare -A LAYOUT=(
    [STEP_BEGIN]=3 [STEP_END]=3/4 [TIMING]=2 [PROGRESS]=4/6 [REFRESH]=3 [SNAPSHOT]=1
    [SNAPSHOT_ITEM]=3 [SNAPSHOTS]=2 [CHECK]=3/4 [CHECK_ITEM]=4/6/7 [PKG]=4/5/7/8 [CHECK_UNKNOWN]=2+
    [SIZE]=2 [FREED]=2 [AUTH]=1 [DISK]=3 [REPO]=3 [REPO_SKIPPED]=2 [HINT]=1+
    [REMEDY]=1/2 [SERVICES]=1 [INSTALLED]=3 [REBOOT]=1/2 [DONE]=1
)
# Markers no scenario produces through run_engine, each with the reason. None today: DISK,
# the last, gained its scenario with ONEUP-0069 (tests/docs-check.py's KNOWN_UNTESTED_MARKERS).
LAYOUT_UNSEEN_OK=" "
# "NAME fields" once per distinct pair. Only whole lines that open with a marker count.
seen=$(cat "$HARVEST_DIR"/* 2>/dev/null \
    | awk -F'|' '/^@@[A-Z_]+@@\|/ { name = substr($1, 3, length($1) - 4); print name, NF - 1 }' \
    | sort -u)
bad=""
while read -r name n; do
    [[ -z "$name" ]] && continue
    spec="${LAYOUT[$name]:-}"
    if [[ -z "$spec" ]]; then bad+=" $name(not in the table)"; continue; fi
    ok=0
    IFS='/' read -r -a allowed <<<"$spec"
    for a in "${allowed[@]}"; do
        if [[ "$a" == *+ ]]; then (( n >= ${a%+} )) && ok=1
        else (( n == a )) && ok=1; fi
    done
    (( ok )) || bad+=" $name($n fields, table says $spec)"
done <<<"$seen"
check_eq "every harvested marker line has its pinned field count" "" "$bad"
missing=""
for name in "${!LAYOUT[@]}"; do
    [[ "$LAYOUT_UNSEEN_OK" == *" $name "* ]] && continue
    grep -q "^$name " <<<"$seen" || missing+=" $name"
done
# A table entry nothing exercised is a row with no evidence behind it — and an empty harvest
# would otherwise pass the check above by having nothing to fail.
check_eq "every marker in the table was seen at least once" "" "$(tr ' ' '\n' <<<"$missing" | sort | xargs)"
rm -rf "$HARVEST_DIR"

echo
echo "======================================"
echo "  Passed: $PASS   Failed: $FAIL"
echo "======================================"
[[ "$FAIL" -eq 0 ]]
