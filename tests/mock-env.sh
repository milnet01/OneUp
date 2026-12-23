#!/usr/bin/env bash
#
# The mock sandbox the engine suite sources. It was split out of run-tests.sh in
# ONEUP-0054 stage 6 so a differential harness could share it; that harness was
# retired by ONEUP-0072, and one sandbox in its own file is still the right shape.
#
# Sourced, never executed: it defines the engines, the mock tools and the ways to run an
# engine among them, and runs nothing.
#
# The repository root is resolved from ${BASH_SOURCE[0]} rather than $0, which in
# a sourced file names the SOURCING script. Measured while this file was being
# split out: with $0, sourcing the block from a script outside tests/ pointed
# REPO_ROOT at a path that does not exist, and the run failed with exit 127 for a
# reason that had nothing to do with the engine.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASH_ENGINE="$REPO_ROOT/update_system.sh"    # the frozen fallback, not what the suite runs by default

# ONEUP-0054 §4.4: which engine the suite drives. The override is a SCALAR
# environment variable word-split into argv HERE, because a Bash array cannot
# cross a process boundary — `export` drops it, so a caller that sets one hands
# the suite nothing. Every reader must agree on that encoding, or the suite
# drives a different engine from the one its caller named. `read -r -a` rather than an unquoted expansion:
# the latter globs as well as splits, so a value containing `*` would expand
# against the cwd.
#
# The default is the Python engine, the one the window runs since ONEUP-0054
# stage 9. It is headed by `env` carrying the repo root, so `-m` resolves from any
# working directory. Built as a quoted array literal, so a space in the path
# survives.
# shellcheck disable=SC2120  # run-tests.sh passes the folder
use_python_engine() {  # [a folder to put first on the import path]
    ENGINE_CMD=(env "PYTHONPATH=${1:+$1:}$REPO_ROOT${PYTHONPATH:+:$PYTHONPATH}"
                python3 -m oneup.engine)
}
# Whether the suite is driving the Python engine. A scenario for behaviour the frozen Bash
# fallback never had asks this and prints a SKIP line, never a silent pass (ONEUP-0068).
# Asks the resolved ENGINE_CMD, not ONEUP_ENGINE_CMD: the default sets no variable.
is_python_engine() { [[ "${ENGINE_CMD[*]}" == *oneup.engine* ]]; }
if [[ -n "${ONEUP_ENGINE_CMD:-}" ]]; then
    read -r -a ENGINE_CMD <<<"$ONEUP_ENGINE_CMD"
else
    # shellcheck disable=SC2119  # no extra folder by default
    use_python_engine
fi

# --- mock system tools common to every scenario ----------------------------
#
# NOTE: there is deliberately no `zypper` here, because almost every scenario
# needs a DIFFERENT one and a shared default would be overwritten by all of
# them. The consequence is easy to miss: a scenario that exercises the system
# step and forgets its own zypper mock reaches the REAL zypper on the
# developer's box, under a sudo mock that just execs -- so it fails as the
# test user rather than doing damage, but its result now depends on the
# machine, which docs/standards/testing.md §2 forbids. Measured 2026-09-03,
# while writing the ONEUP-0054 INV-11 scenario: the run came back "1 error"
# and looked like an engine bug. If your scenario runs `--steps=system`,
# write a zypper mock.
setup_common() {
    local d="$1"
    # Every mock sudo sources this: it drops sudo's own options, leaving the command in "$@",
    # and sets nonint when `-n` was among them. A call with no command, a bare
    # `sudo -v` (validate), just succeeds.
    cat > "$d/strip-sudo-options" <<'EOF'
nonint=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        -n) nonint=true; shift ;;
        -p) shift 2 ;;
        --) shift; break ;;
        -*) shift ;;
        *) break ;;
    esac
done
[[ $# -eq 0 ]] && exit 0
EOF
    cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
# The `-n` (non-interactive) scoped probe fails by default -- this mock models a box
# WITHOUT the ONEUP-0023 passwordless drop-in installed, so sudo_init's guard
# falls through to the normal interactive-validate + keep-alive path, same as
# every scenario expected before that guard existed.
for a in "$@"; do [[ "$a" == "-n" ]] && exit 1; done
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
    cat > "$d/systemctl" <<'EOF'
#!/usr/bin/env bash
# PackageKit is inactive. Keyed on the words, not their positions: the engine asks
# `is-active --quiet packagekit`, which "$1 $2" never matched (ONEUP-0135).
[[ "$1" == is-active && " $* " == *" packagekit "* ]] && exit 3
exit 0
EOF
    cat > "$d/snapper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *--print-number* ]] && { echo 42; exit 0; }
[[ "$1" == "--no-headers" ]] && { echo "40 | single"; exit 0; }
exit 0
EOF
    printf '#!/usr/bin/env bash\nexit 0\n' > "$d/notify-send"
    # The password box, for run_engine's ONEUP_ASKPASS. The mock sudo never opens it;
    # exiting 1 is what a cancelled box does.
    printf '#!/usr/bin/env bash\nexit 1\n' > "$d/mock-askpass"
    printf '#!/usr/bin/env bash\nexit 0\n' > "$d/flatpak"
    printf '#!/usr/bin/env bash\nexit 0\n' > "$d/fwupdmgr"
    # The orphans step asks `rpm -q --qf '%{NAME}\n' -- <names>` which names are installed
    # in more than one version. Unmocked it asks the real rpm database, where the
    # scenarios' made-up names are not installed — and a failed query now stops the
    # removal (ONEUP-0420). Each name is installed once; a scenario wanting a
    # multiversion package or a failing query writes its own.
    cat > "$d/rpm" <<'EOF'
#!/usr/bin/env bash
while [[ $# -gt 0 && "$1" != "--" ]]; do shift; done
shift
printf '%s\n' "$@"
EOF
    # The engine's pre-flight reads `df -PB1 <mount>` for / and /var. Unmocked it reads
    # the real machine, so on a box under the 2 GiB threshold every system-step scenario
    # gains a real @@DISK@@|warn line sourced from whatever the developer's disk happens
    # to be doing that afternoon. Report ample space; a scenario that wants the warning
    # overwrites this mock the same way scenarios overwrite zypper.
    cat > "$d/df" <<'EOF'
#!/usr/bin/env bash
# Mimics `df -PB1 <mount>`: header line, then the POSIX row whose 4th field is bytes free.
echo "Filesystem     1B-blocks        Used   Available Capacity Mounted on"
echo "/dev/mock  1099511627776 10995116277 500000000000       3% ${*: -1}"
EOF
    chmod +x "$d"/*
    # ONEUP-0094: the download-recovery trigger reads the repository definitions, and
    # run_engine points ONEUP_REPOS_DIR here. Seeded rather than left empty on purpose —
    # recovery declines when no download.opensuse.org baseurl is present, so an empty
    # directory would make every recovery scenario silently exercise the SKIP path while
    # looking like it tested recovery. The alias deliberately contains the host name: an
    # unanchored rewrite renames it, which is the cache-losing bug INV-3 exists to catch.
    mkdir -p "$d/repos.d"
    cat > "$d/repos.d/oss.repo" <<'EOF'
[download.opensuse.org-oss]
name=Main Repository (OSS)
enabled=1
baseurl=http://download.opensuse.org/tumbleweed/repo/oss/
EOF
    cat > "$d/repos.d/packman.repo" <<'EOF'
[packman]
name=Packman
enabled=1
baseurl=https://ftp.gwdg.de/pub/linux/misc/packman/suse/openSUSE_Tumbleweed/
EOF
}

# Overwrite setup_common's sudo with one whose credential is already warm.
#
# setup_common's shared mock always fails `sudo -n` to model a box WITHOUT the
# ONEUP-0023 passwordless drop-in, so sudo_init falls through to the interactive
# validate + keep-alive path. Some scenarios need the opposite: cleanup()'s restore
# deliberately re-enables via `sudo -n` (it must never block on a popup inside the
# trap), which only works when an earlier interactive `sudo -A … -v` has warmed the
# credential. This mock is that box — `-n` succeeds too.
setup_cached_sudo() {
    local d="$1"
    cat > "$d/sudo" <<'EOF'
#!/usr/bin/env bash
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
    chmod +x "$d/sudo"
}

# Put a script of the scenario's own in front of the mock sudo it already has: standard
# input runs before each call, which then goes through as it would have.
wrap_sudo() {  # dir
    mv "$1/sudo" "$1/sudo-inner"
    # shellcheck disable=SC2016  # expands when the mock runs, not here
    { echo '#!/usr/bin/env bash'; cat; echo 'exec "${0%/*}/sudo-inner" "$@"'; } > "$1/sudo"
    chmod +x "$1/sudo"
}

# A zypper with nothing to update.
write_idle_zypper() {  # dir
    cat > "$1/zypper" <<'EOF'
#!/usr/bin/env bash
[[ "$*" == *dup* || "$*" == *update* ]] && echo "Nothing to do."
exit 0
EOF
    chmod +x "$1/zypper"
}

# A zypper that logs each call as "zypper <arguments>" in <dir>/zypper.log, then runs the
# script on standard input, which can read that log as "$MOCK_ZLOG".
write_logging_zypper() {  # dir
    {
        printf '#!/usr/bin/env bash\nMOCK_ZLOG="%s"\n' "$1/zypper.log"
        # shellcheck disable=SC2016  # expands when the mock runs, not here
        echo 'echo "zypper $*" >> "$MOCK_ZLOG"'
        cat
    } > "$1/zypper"
    chmod +x "$1/zypper"
    : > "$1/zypper.log"
}

# The `install` a grant runs as root. The test is not root, so this drops the ownership and
# mode options and copies. It logs each call in <dir>/installs and writes only inside <dir>:
# some scenarios name a target under /etc, which must stay untouched if the engine is wrong.
write_install_mock() {  # dir, [a pattern of targets to refuse as well]
    cat > "$1/install" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$1/installs"
args=(); while [[ \$# -gt 0 ]]; do case "\$1" in -o|-g|-m) shift 2;; *) args+=("\$1"); shift;; esac; done
[[ "\${args[1]}" == "$1"/* && "\${args[1]}" != ${2:-''} ]] || exit 1
cp "\${args[0]}" "\${args[1]}"
EOF
    chmod +x "$1/install"
}

# <dir>/in-tty runs its arguments on a terminal of their own, as a terminal window does.
# The command goes to `script -c` as one quoted string. Ubuntu 22.04's util-linux
# (2.37) ignores a command after `--` and opens an interactive shell that waits
# forever, which hung the 1.4.6 release build for six hours. `timeout` bounds a repeat.
write_in_tty() {  # dir
    cat > "$1/in-tty" <<'EOF'
#!/usr/bin/env bash
exec timeout 60 script -qec "$(printf '%q ' "$@")" /dev/null
EOF
    chmod +x "$1/in-tty"
}

# ONEUP-0259: each package's download size, read from zypper's cached repository
# data under ONEUP_ZYPP_RAW — the scenario's own tree, never this machine's
# (INV-3). `pkg_raw_tree DIR` builds one repository, `packman`, whose primary file
# lists vlc twice: the edition list-updates does NOT name comes FIRST, so a lookup
# matching on the name alone takes the wrong size (INV-2).
pkg_raw_tree() {
    local repo="$1/zypp-raw/packman/repodata"
    mkdir -p "$repo"
    cat > "$repo/repomd.xml" <<'XML'
<?xml version="1.0"?>
<repomd xmlns="http://linux.duke.edu/metadata/repo">
<data type="primary"><location href="repodata/abc-primary.xml.zst"/></data>
</repomd>
XML
    # Plain XML under a .zst name: the mock zstdcat below only cats it.
    cat > "$repo/abc-primary.xml.zst" <<'XML'
<?xml version="1.0"?>
<metadata xmlns="http://linux.duke.edu/metadata/common" packages="2">
<package type="rpm"><name>vlc</name><arch>x86_64</arch><version epoch="0" ver="3.0" rel="1.1"/><size package="111" installed="1" archive="1"/></package>
<package type="rpm"><name>vlc</name><arch>x86_64</arch><version epoch="0" ver="3.0" rel="2.1"/><size package="222" installed="1" archive="1"/></package>
</metadata>
XML
}
pkg_zypper_mock() {   # a check's listing: vlc to 3.0-2.1, a name that is not a package name, one with no cached size
    cat > "$1/zypper" <<'EOF'
#!/usr/bin/env bash
if [[ "$*" == *list-updates* ]]; then
  cat <<'XML'
<?xml version='1.0'?>
<stream><update-status version="0.6"><update-list>
<update name="vlc" edition="3.0-2.1" arch="x86_64" kind="package" edition-old="3.0-1.1"><summary/><description/><license/><source url="http://p" alias="packman"/></update>
<update name="-rf" edition="1-1" arch="x86_64" kind="package"><summary/><description/><license/><source url="http://p" alias="packman"/></update>
<update name="nosize" edition="1-1" arch="x86_64" kind="package"><summary/><description/><license/><source url="http://m" alias="missing"/></update>
</update-list></update-status></stream>
XML
  exit 0
fi
[[ "$*" == *repos* ]] && { echo '<stream><repo-list><repo alias="packman" name="Packman"/></repo-list></stream>'; exit 0; }
case "$*" in
  *refresh*) exit 0 ;;
  *dup*|*update*)
    echo "Retrieving: vlc-3.0-2.1.x86_64 (Packman) (1/1),  222 B"
    # The download pass installs nothing, as zypper's own does not.
    [[ "$*" == *--download-only* ]] || echo "( 1/1) Installing: vlc-3.0-2.1.x86_64 [...done]"
    exit 0 ;;
esac
exit 0
EOF
    chmod +x "$1/zypper"
}

# Run the engine with a given mock dir; echo its combined output.
run_engine() {
    local mockdir="$1"; shift
    # Redirect every path that reaches outside the mock dir, unless the scenario set it
    # itself. What each one keeps out:
    #   * the package-lock probe defaults to /run/zypp.pid, so every scenario failed
    #     whenever the machine happened to be running zypper — precisely when someone is
    #     working on an update tool;
    #   * run.state defaults to the user's own, and cleanup() deletes the file it owns —
    #     so running the suite during a real update deleted that run's record, and the
    #     window could no longer find the run it was following (ONEUP-0045).
    # A test must never depend on, or damage, the state of the box it runs on.
    #   * the shutdown inhibitor re-execs the engine under the REAL systemd-inhibit,
    #     so every scenario would take a genuine block-mode lock on the tester's own
    #     session (ONEUP-0086). Pre-set here, and note the `-` rather than `:-`: a
    #     scenario opts back IN by setting it to the empty string.
    #   * the size lookup reads zypper's cached repository data, so a check's sizes
    #     would be this machine's packages rather than the scenario's (ONEUP-0259 INV-3).
    #   * the passwordless rule and the guard look their binaries up in the system's own
    #     directories, never PATH (ONEUP-0408), so the mocks would go unseen there. The
    #     scenario's folder goes first, as on PATH; `-`, so a scenario can set its own.
    #   * the route to root takes the system service wherever its RPM is installed, so on
    #     such a machine every scenario would ask the real service instead of the sudo mock
    #     (ONEUP-0249 §4.7). Pinned to sudo, with `-` so a scenario can set its own.
    #   * sudo_init asks in the terminal, not the box, when there is a terminal and no
    #     display (ONEUP-0360). Run from an SSH login with no desktop, every scenario
    #     counting the box's prompts failed (four, measured on main). A placeholder
    #     display keeps the box; the engine reads it nowhere else, and the ONEUP-0360
    #     scenario removes it again inside ENGINE_CMD.
    #   * the password box defaults to the desktop's own ksshaskpass, which the engine
    #     would probe and whose orphaned dialogs it would close.
    #   * the download pass's stop wrapper sees zypper end only at its next stop poll,
    #     every 2 s by default. A mock zypper ends at once, so every system step slept
    #     out the poll, about 2 s a scenario (measured 2026-11-05). The wrapper's text is
    #     the download guard's and stays as it is; only the interval, which the engine
    #     already reads from the environment, is shortened. `:-`, so a scenario's own wins.
    #
    # ONEUP-0126: link this run's log into the suite's $HARVEST_DIR, where one is set. A hard
    # link, not a copy: the engine appends to the log until it exits, so a copy taken here
    # would be empty, and one taken after it returns could catch the log's tee mid-line. A
    # failed link only shrinks the harvest, and the layout check's coverage half reports
    # that loudly.
    if [[ -n "${HARVEST_DIR:-}" && ! -e "$mockdir/run.log" ]]; then
        ln "$(mktemp "$HARVEST_DIR/XXXXXX")" "$mockdir/run.log" 2>/dev/null || true
    fi
    local display="${DISPLAY:-}"
    local syspath="$mockdir:$PATH"      # the mocks first, then the real system (ONEUP-0408)
    [[ -z "$display" && -z "${WAYLAND_DISPLAY:-}" ]] && display=":oneup-test"
    DISPLAY="$display" \
        PATH="$mockdir:$PATH" \
        ONEUP_ZYPP_PID_FILE="${ONEUP_ZYPP_PID_FILE:-$mockdir/no-zypp.pid}" \
        ONEUP_RUN_STATE="${ONEUP_RUN_STATE:-$mockdir/run.state}" \
        ONEUP_STOP_FILE="${ONEUP_STOP_FILE:-$mockdir/stop.request}" \
        ONEUP_HOLD_STATE="${ONEUP_HOLD_STATE:-$mockdir/hold.state}" \
        ONEUP_GO_FILE="${ONEUP_GO_FILE:-$mockdir/go.request}" \
        ONEUP_GUARD_FILE="${ONEUP_GUARD_FILE:-$mockdir/oneup-download-guard}" \
        ONEUP_INHIBITED="${ONEUP_INHIBITED-1}" \
        ONEUP_BACKEND="${ONEUP_BACKEND-sudo}" \
        ONEUP_SYSTEM_PATH="${ONEUP_SYSTEM_PATH-$syspath}" \
        ONEUP_PAUSED_FILE="${ONEUP_PAUSED_FILE:-$mockdir/paused-sources}" \
        ONEUP_CHECKED_FILE="${ONEUP_CHECKED_FILE:-$mockdir/lists-checked}" \
        ONEUP_REPOS_DIR="${ONEUP_REPOS_DIR:-$mockdir/repos.d}" \
        ONEUP_ZYPP_RAW="${ONEUP_ZYPP_RAW:-$mockdir/zypp-raw}" \
        ONEUP_ASKPASS="${ONEUP_ASKPASS:-$mockdir/mock-askpass}" \
        ONEUP_STOP_POLL_SECONDS="${ONEUP_STOP_POLL_SECONDS:-0.2}" \
        "${ENGINE_CMD[@]}" "$@" --log="$mockdir/run.log" 2>&1
}

run_bash_engine() {  # run_engine on update_system.sh, kept out of the marker harvest:
    # the Bash fallback's STEP_BEGIN has its own field layout.
    local ENGINE_CMD=(bash "$BASH_ENGINE") HARVEST_DIR=
    run_engine "$@"
}

# Start a held preview engine in the background and wait until it has actually reached
# the hold. Sets HELD_PID. Extra `VAR=value` arguments are passed through to env.
#
# A non-zero return is a STAGING failure, not a result: a hold that never began cannot
# demonstrate anything about go-aheads, so each caller reports it as such rather than
# letting it read as its own assertion passing or failing.
start_held_engine() {
    local d="$1"; shift
    local errfile="${HELD_ERR:-$d/out}"   # HELD_ERR: a scenario that judges stderr alone
    : >"$d/out"
    env HOME="$d/home" PATH="$d:$PATH" \
        ONEUP_TEST_TS="$d" \
        ONEUP_ZYPP_PID_FILE="$d/no-zypp.pid" ONEUP_RUN_STATE="$d/run.state" \
        ONEUP_STOP_FILE="$d/stop.request" ONEUP_GUARD_FILE="$d/guard" \
        ONEUP_HOLD_STATE="$d/hold.state" ONEUP_GO_FILE="$d/go.request" \
        ONEUP_INHIBITED=1 ONEUP_REPOS_DIR="$d/repos.d" \
        ONEUP_PAUSED_FILE="$d/paused-sources" ONEUP_ZYPP_RAW="$d/zypp-raw" \
        ONEUP_CHECKED_FILE="$d/lists-checked" \
        ONEUP_SYSTEM_PATH="$d:$PATH" DISPLAY="${DISPLAY:-:oneup-test}" \
        ONEUP_ASKPASS="$d/mock-askpass" ONEUP_STOP_POLL_SECONDS=1 \
        "$@" \
        "${ENGINE_CMD[@]}" --size=system --hold --log="$d/run.log" >>"$d/out" 2>>"$errfile" &
    HELD_PID=$!
    local _i
    for _i in $(seq 1 300); do
        [[ -f "$d/hold.state" ]] && return 0
        kill -0 "$HELD_PID" 2>/dev/null || return 1
        sleep 0.1
    done
    return 1
}

# Wait for the held engine to finish and report its exit status. Never leaves a process
# behind: a scenario that failed its own assertion must not also leak a privileged
# engine into the rest of the suite.
reap_held_engine() {
    local _i rc=0
    for _i in $(seq 1 600); do kill -0 "$HELD_PID" 2>/dev/null || break; sleep 0.1; done
    kill -9 "$HELD_PID" 2>/dev/null
    wait "$HELD_PID" 2>/dev/null; rc=$?
    return "$rc"
}

# The counting sudo mock. Deliberately NOT the `-k deletes the timestamp` form the
# counting mocks written out in run-tests.sh use: the engine records the measured behaviour in auth_current's
# own comment — "-k does NOT invalidate a warm credential". The divergence was invisible
# while every process called sudo_init at most once, and becomes visible the moment one
# process could reach it twice, which is exactly what a held run does. Modelling sudo
# more aggressively than sudo behaves would count a phantom second prompt and fail a
# correct implementation (ONEUP-0044 §7.1).
write_counting_sudo() {
    cat > "$1/sudo" <<'EOF'
#!/usr/bin/env bash
ts="${ONEUP_TEST_TS:?mock sudo needs ONEUP_TEST_TS}"
for a in "$@"; do [[ "$a" == "-n" ]] && exit 1; done   # no passwordless drop-in
if [[ ! -f "$ts/ts.$PPID" ]]; then
    echo "PROMPT pid=$PPID cmd=$*" >> "$ts/prompts"
    : > "$ts/ts.$PPID"
fi
source "${0%/*}/strip-sudo-options"
exec "$@"
EOF
    chmod +x "$1/sudo"
}

# A zypper that serves the dry run and then records — and REFUSES — any real transaction.
# The --dry-run carve-out is load-bearing: the hold is reached only after run_size's own
# `zypper … dup --allow-vendor-change --dry-run`, so a mock exiting 99 on any `dup` would
# fire during the size probe and the scenario would die before it ever reached the hold —
# which §6 calls "no hold at all", meaning the test could never exercise what it claims.
write_hold_zypper() {  # dir, mode: refuse|allow
    cat > "$1/zypper" <<EOF
#!/usr/bin/env bash
if [[ "\$*" == *--dry-run* ]]; then
    echo "Package download size:   371.4 MiB"
    exit 0
fi
case "\$*" in
  *dup*|*update*)
      echo "TRANSACTION \$*" >> "$1/transactions"
      if [[ "$2" == refuse ]]; then
          echo "BUG: a held engine began a transaction with no go-ahead" >&2; exit 99
      fi
      echo "Nothing to do."; exit 0 ;;
  *refresh*|*needs-rebooting*|*clean*|*packages*|*ps*) exit 0 ;;
  *" lr "*|*" lr -u"*) echo "1 | repo | X | Yes | (r ) | Yes | http://x"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
    chmod +x "$1/zypper"
}

setup_hold_dir() {  # dir, zypper mode
    local d="$1"
    mkdir -p "$d/home"
    setup_common "$d"
    write_counting_sudo "$d"
    write_hold_zypper "$d" "$2"
    # Never executed — sudo is mocked — but ONEUP_ASKPASS must point inside the temp dir
    # all the same: cleanup runs reap_orphaned_askpass, which scans the real `ps` for the
    # askpass path, and the default is the developer's own ksshaskpass (testing.md §2).
    printf '#!/usr/bin/env bash\nexit 1\n' > "$d/mock-askpass"
    printf '#!/usr/bin/env bash\necho "1024\t/var/cache/zypp"\n' > "$d/du"
    chmod +x "$d/mock-askpass" "$d/du"
}

# Every process a scenario's OWN engine left running (ONEUP-0203). Each inherits the
# engine's environment, so the sandbox run.state path run_engine sets picks it out. A
# machine-wide search would also see another run's — a second suite on this machine, or a
# real update — report it as this run's leak, and then kill it. Measured: two suites run
# side by side failed that way with the other suite's pid. Not only the keep-alive, which
# is a thread since ONEUP-0392 and so has no process of its own: anything left behind.
survivors_of() {   # $1 = the scenario's sandbox directory
    local p
    # One grep over every process's environment, not one a process, which took seconds.
    grep -lsxzF "ONEUP_RUN_STATE=$1/run.state" /proc/[0-9]*/environ | while read -r p; do
        p="${p#/proc/}"; p="${p%/environ}"
        [[ "$p" == "$$" || "$p" == "$BASHPID" ]] || echo "$p"
    done | sort
}
