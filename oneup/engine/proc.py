"""Run a child process and report what it did.

Two forms. `run` is the immediate one: run a command, wait, hand back its status
and its output. `stream_filtered` is the transaction one: pass a child's merged
output on as it arrives, mirror each line to the transaction log and turn
zypper's own chatter into `@@PROGRESS@@`.

Both take an optional `deadline`, which is §4.3.2's per-call budget: one runner
owning the seconds and what to do on expiry, so the per-repository budget
generalises to any call. Python still cannot signal a ROOT child (§2.2), so a
privileged call that must be stoppable keeps the `sudo timeout` shape — the
deadline here is bookkeeping around it, not a replacement for it. Expiry
reports 124, `timeout`'s own "I killed it" code, so both routes read alike.

Fixed argv only, never a shell (`docs/standards/coding.md` §5.1). Nothing here
builds a command by interpolating text.
"""

from __future__ import annotations

import codecs
import contextlib
import io
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path

from . import markers, parsers, runstate

# How every child's output is read. zypper's output carries repository and package
# text, which security.md §4 classifies as untrusted: one undecodable byte under the
# default strict errors would raise straight out of a transaction loop. Text mode
# also ends a line at \n, \r or \r\n. `service_client.Job.lines` decodes the
# service's output the same way.
_DECODE = {"text": True, "encoding": "utf-8", "errors": "replace"}


def _shell_status(rc: int) -> int:
    """A child's status as a shell reports it: a signal N is 128+N, not -N.

    Callers read 143 (128+SIGTERM) as a stop, as the Bash engine's `$?` gives it.
    """
    return 128 - rc if rc < 0 else rc


def run(
    argv: Sequence[str],
    *,
    merge_stderr: bool = False,
    env: Mapping[str, str] | None = None,
    stream: bool = False,
    deadline: float | None = None,
    no_input: bool = False,
    on_line: Callable[[str], None] | None = None,
    input_text: str | None = None,
) -> tuple[int, str]:
    """Run `argv`; return its exit status and its captured stdout.

    With `merge_stderr`, stderr is folded into the returned text.

    With `no_input`, the child reads `/dev/null` instead of the run's stdin, so a
    tool that asks a question when it has a keyboard cannot stop a terminal run on
    a prompt nobody sees — fwupdmgr's case (ONEUP-0222). Opt-in, because some
    children here are meant to share the terminal.

    `env` overlays the engine's own environment for this child only. The Bash
    engine writes `LC_ALL=C zypper …` as a per-command prefix; putting the same
    setting in `os.environ` would reach every later child instead.

    With `stream`, the child's output goes to the run's stdout and its log as it
    arrives, and the returned text is empty. Some of what the Bash engine runs is
    not captured at all — `refresh_repos`' per-repository `sudo timeout … refresh`
    writes straight to the run's stdout and its log — and building those on the
    capturing form sends their output nowhere. With a `deadline` as well, the output is
    held until the child exits, and lost when the deadline expires.

    It is PUMPED rather than inherited, and that is load-bearing twice over. The
    log mirror replaces `sys.stdout`, not file descriptor 1, so an inheriting
    child bypasses the log entirely. And CPython restores SIGPIPE to SIG_DFL in every child, so an
    inheriting child holding the raw console pipe is KILLED when the window quits,
    which is the ONEUP-0042 failure `tee -a -p` exists to prevent, reappearing on
    the streaming path. Pumping keeps the console pipe in this process, where
    `_Mirror` already survives it breaking.

    `on_line` is handed each streamed line after it is relayed, so a caller can turn
    a tool's own progress into markers (ONEUP-0336). Unbounded streaming only.

    `input_text` is what the child reads on its standard input. Captured, unbounded
    runs only.
    """
    if on_line is not None and (not stream or deadline is not None):
        raise ValueError("on_line needs stream and no deadline")
    if input_text is not None and (stream or no_input or deadline is not None):
        raise ValueError("input_text needs a captured run with no deadline")
    overlay = {**os.environ, **env} if env else None
    stdin = subprocess.DEVNULL if no_input else None
    if deadline is not None:
        return _run_bounded(argv, deadline, merge_stderr=merge_stderr,
                            env=overlay, stream=stream, stdin=stdin)
    if stream:
        return _pump(argv, env=overlay, stdin=stdin, on_line=on_line), ""

    completed = subprocess.run(  # noqa: S603 — fixed argv list, no shell; the caller
        # builds every element, and nothing here is interpolated from engine or user text.
        list(argv),
        # `run` refuses `stdin` beside `input`, which makes its own pipe.
        **({"stdin": stdin} if input_text is None else {"input": input_text}),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT if merge_stderr else subprocess.DEVNULL,
        **_DECODE,
        check=False,
        env=overlay,
    )
    return _shell_status(completed.returncode), completed.stdout or ""


def run_apart(argv: Sequence[str], *,
              env: Mapping[str, str] | None = None) -> tuple[int, str, str]:
    """Run `argv`; return its exit status, its stdout and its stderr, kept apart.

    For output a parser must read whole — zypper's XML — where a warning merged
    in from stderr would leave it ill-formed (ONEUP-0259 §4.3). Same capture as
    `run`'s, decoding included.
    """
    overlay = {**os.environ, **env} if env else None
    completed = subprocess.run(  # noqa: S603 — fixed argv list, no shell, as in `run`
        list(argv),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        **_DECODE,
        check=False,
        env=overlay,
    )
    return _shell_status(completed.returncode), completed.stdout or "", completed.stderr or ""


def _pump(argv: Sequence[str], *, env: Mapping[str, str] | None,
          stdin: int | None = None,
          on_line: Callable[[str], None] | None = None) -> int:
    """Run `argv`, relaying each line through `sys.stdout` as it arrives.

    Read as bytes, so `relay` can pass on output that has no line ending yet.
    """
    child = subprocess.Popen(  # noqa: S603 — fixed argv list, no shell, as in `run`
        list(argv),
        stdin=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
    )
    pipe = child.stdout
    try:
        relay(iter(lambda: pipe.read1(65536), b""), on_line)
    except BaseException:
        _run_out(child)
        raise
    pipe.close()
    return _shell_status(child.wait())


def _run_out(child: subprocess.Popen) -> None:
    """Read an unbounded child to its end, for an exit that is unwinding past it.

    It may be a transaction. If we went now, its next line would meet a closed pipe and
    could end it part-way (`security.md` §6.3, ONEUP-0597). A second signal does not cut
    this short: the caller still exits as the first one asked, once the child is done.
    """
    while True:
        try:
            for chunk in iter(lambda: child.stdout.read1(65536), b""):
                with contextlib.suppress(Exception):
                    print(chunk.decode("utf-8", "replace"), end="", flush=True)
            child.wait()
            return
        except SystemExit:
            continue
        except (OSError, ValueError):
            return


def relay(chunks: Iterable[bytes], on_line: Callable[[str], None] | None = None) -> None:
    """Print a child's output as it arrives, handing each finished line to `on_line`."""
    def follow(source: Iterable[bytes]) -> None:
        for line in _shown_lines(source):
            if on_line is not None:
                on_line(line)

    _guarded(chunks, follow)


def _shown_lines(chunks: Iterable[bytes]) -> Iterator[str]:
    """Print a child's output as it arrives, and yield each line once it has ended.

    By chunk, not by line: zypper draws a refresh and a big package's download as dots
    with no line ending, and the window counts any output as life. Held back until the
    line ended, a slow refresh looked dead (ONEUP-0489), and so did a package that took
    longer than the window's stall time (ONEUP-0588). A line is yielded only after its
    newline is printed, so a marker its reader emits always starts a line; and a read
    that fails among the dots ends their line first, for the same reason.

    `print` here is the point: `sys.stdout` is the log mirror, so the text reaches
    the console AND the log, and a console that has gone away is absorbed there
    rather than killing the child. Decoded as `_DECODE` decodes, newlines included.
    """
    decoder = io.IncrementalNewlineDecoder(
        codecs.getincrementaldecoder("utf-8")("replace"), translate=True)
    line = ""                              # what is shown of a line not yet ended

    def texts() -> Iterator[str]:
        for chunk in chunks:
            yield decoder.decode(chunk)
        yield decoder.decode(b"", True)

    try:
        for text in texts():
            *ended, rest = text.split("\n")
            for part in ended:
                print(part, flush=True)
                whole, line = line + part, ""
                yield whole
            if rest:
                print(rest, end="", flush=True)
                line += rest
    except BaseException:
        if line:
            with contextlib.suppress(Exception):
                print(flush=True)
        raise
    if line:
        print(flush=True)
        yield line


def _guarded[Read](source: Iterable, read: Callable[[Iterable], Read]) -> Read | None:
    """`read(source)`, or None when it raised — with the rest of `source` still read.

    A fault in reading a line must not close our end of the pipe: the child would die
    of it mid-transaction (ONEUP-0423). The rest is read unprinted, and the child's own
    status still decides the pass, as a line we failed to match must. Every reader of a
    running child goes through here (ONEUP-0487).
    """
    source = iter(source)
    try:
        return read(source)
    except Exception as exc:  # noqa: BLE001 — any reading fault must keep the pipe drained
        # Guarded itself: a console that has gone must not skip the drain below.
        with contextlib.suppress(Exception):
            markers.err(f"  OneUp stopped following this pass's output ({exc!r}); "
                        "it runs to its end.")
        with contextlib.suppress(Exception):
            for _ in source:
                pass
        return None


def _run_bounded(argv: Sequence[str], deadline: float, *, merge_stderr: bool,
                 env: Mapping[str, str] | None, stream: bool,
                 stdin: int | None = None) -> tuple[int, str]:
    """`run` with a budget. Its own SESSION, so expiry can kill the whole group.

    Killing only the child is not enough and that is the trap: a mock whose
    `flatpak` shell runs `sleep 300` leaves the sleep holding our read end, so
    the wait after the kill blocks on a pipe nobody will close — measured, the
    call never returned. Its own session makes one `killpg` reach the lot.
    """
    child = _spawn_bounded(argv, merge_stderr=merge_stderr or stream, env=env, stdin=stdin)
    return _finish_bounded(child, deadline, stream=stream)


class BoundedBatch:
    """Several bounded queries started together, collected in the order given.

    For read-only queries that each wait on a server (ONEUP-0413): run one after
    another, two Flathub queries took 3.2 s; together, the slower one's time.
    Everything happens on this thread, so output order is the caller's to keep,
    and a Stop or quit unwinding through `collect` kills every group, as
    `_run_bounded` does for one.
    """

    def __init__(self, argvs: Sequence[Sequence[str]], deadline: float, *,
                 env: Mapping[str, str] | None = None) -> None:
        """`env` overlays the engine's own environment, as in `run`."""
        overlay = {**os.environ, **env} if env else None
        self._deadline = deadline
        self._started = time.monotonic()
        self._children: list[subprocess.Popen] = []
        try:
            for argv in argvs:
                self._children.append(_spawn_bounded(argv, merge_stderr=False, env=overlay))
        except BaseException:
            self.kill()
            raise

    def collect(self) -> list[tuple[int, str]]:
        """Each child's (status, stdout), in the order the argvs were given.

        A child's budget runs from the batch's start, so a query that never answers
        still ends near `deadline`. But a caller may do other work before collecting,
        and a child that finished meanwhile must not read as expired: each gets at
        least `_COLLECT_GRACE` seconds once its turn comes.
        """
        results: list[tuple[int, str]] = []
        try:
            for child in self._children:
                left = self._deadline - (time.monotonic() - self._started)
                results.append(_finish_bounded(child, max(left, _COLLECT_GRACE),
                                               stream=False))
        except BaseException:
            self.kill()
            raise
        self._children = []
        return results

    def kill(self) -> None:
        """Kill every group not yet collected. Safe to call more than once."""
        for child in self._children:
            kill_group(child.pid)
        self._children = []


# The least a batch child gets once its turn to be collected comes.
_COLLECT_GRACE = 2.0


def _spawn_bounded(argv: Sequence[str], *, merge_stderr: bool,
                   env: Mapping[str, str] | None,
                   stdin: int | None = None) -> subprocess.Popen:
    """Start one bounded child in its own session; `_finish_bounded` collects it."""
    return subprocess.Popen(  # noqa: S603 — fixed argv list, no shell, as in `run`
        list(argv),
        stdin=stdin,
        # Captured on BOTH paths: a streaming child that inherited fd 1 would
        # bypass the log mirror and die on SIGPIPE when the window quits (see
        # `run`). Streamed output is relayed once the child has exited.
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT if merge_stderr else subprocess.DEVNULL,
        **_DECODE,
        env=env,
        start_new_session=True,
    )


def _finish_bounded(child: subprocess.Popen, deadline: float, *,
                    stream: bool) -> tuple[int, str]:
    """Wait up to `deadline` seconds for `child`; on expiry kill its whole group."""
    try:
        out, _ = child.communicate(timeout=deadline)
        if stream and out:
            print(out, end="" if out.endswith("\n") else "\n", flush=True)
            return _shell_status(child.returncode), ""
        return _shell_status(child.returncode), out or ""
    except subprocess.TimeoutExpired:
        kill_group(child.pid)
        try:
            child.communicate(timeout=_REAP_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        return DEADLINE_EXPIRED, ""
    except BaseException:
        # A Stop or quit unwinding through `communicate`: the child is in its own
        # session, so the signal that reached us missed it (security.md §2.4).
        kill_group(child.pid)
        raise


# How long to wait for a killed group to actually go before giving up on it.
_REAP_SECONDS = 5


def kill_group(pid: int) -> None:
    """`SIGKILL` a child's whole process group, if we are allowed to.

    The child must have been started in its OWN session: then its pid is its group's
    id, which still names the group once the child has exited and been reaped and only
    a grandchild is left. Asking for the group by pid fails there.

    A ROOT child is not ours to signal (`security.md` §2.2), so this can fail —
    which is exactly why §4.3.2 keeps the `sudo timeout` shape for a privileged
    call that must be stoppable. The deadline here is bookkeeping around that,
    never a replacement for it, and no privileged call passes one.
    """
    with contextlib.suppress(OSError):
        os.killpg(pid, signal.SIGKILL)


@contextlib.contextmanager
def _closing_quietly(handle):
    """Close `handle` on the way out without raising. Closing flushes, so a full disk
    would otherwise raise HERE, after the transaction, and fail a run that worked."""
    try:
        yield handle
    finally:
        with contextlib.suppress(OSError):
            handle.close()


def _has_exited(pid: int) -> bool:
    """Has our child `pid` exited? Asked without reaping it, so the pid stays ours."""
    try:
        return os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    except ChildProcessError:
        return True                        # already reaped: certainly not running


def succeeds(argv: Sequence[str]) -> bool:
    """True when `argv` exits 0. Output is discarded."""
    return run(argv)[0] == 0


# Whether this run has already announced the stop. The console block and the
# hint belong to the FIRST honoured stop only; every later boundary check is
# silent.
_STOP_ANNOUNCED = False


def stop_requested() -> bool:
    """Has the user asked to stop this run? The decision alone, announcing nothing.

    Called alone by the service route's Stop forwarder, which polls while the
    download's output is still streaming (ONEUP-0249 §4.6): announcing from there
    would put the stop's lines inside the transaction output, where the sudo route
    never prints them.

    Three tests, and the middle one is the one a natural translation drops.
    `stop.request` must exist; `run.state` must **also** exist; and the request
    must be NEWER. A `stat()` with a not-found fallback of 0 turns the middle
    test into its opposite — then a leftover request (the window never deletes
    one, and a `SIGKILL`ed engine never runs `cleanup`) aborts the next run
    before it starts. `docs/specs/ONEUP-0054-python-engine.md` §4.1.1 states it:
    with no `run.state` at all no stop is ever honoured.

    The newness test is load-bearing too. The run-state file's mtime is set to
    when the run began (`runstate.claim_run_state`), so it doubles as the run's
    start stamp — deleting a leftover request at start-up instead would race,
    silently swallowing a stop clicked in the moment before the engine got there.
    """
    stop, started = runstate.stop_and_run_mtimes()
    if stop is None or started is None:
        return False
    if started > time.time():
        # The clock has gone back since the run began, so a Stop pressed now is dated
        # before it. Any request that was not there at the start is this run's (ONEUP-0492).
        return runstate.stop_is_new()
    return stop > started


def stop_pending() -> bool:
    """Is a stop pending at this safe boundary? Decide (`stop_requested`), then
    announce it once (`announce_stop`)."""
    if not stop_requested():
        return False
    announce_stop()
    return True


def announce_stop() -> None:
    """Say once that the run is stopping at the user's request."""
    global _STOP_ANNOUNCED
    if not _STOP_ANNOUNCED:
        _STOP_ANNOUNCED = True
        markers.out("")
        markers.out("Stopping at your request — the step that was running has finished, and")
        markers.out("nothing further will be started.")
        markers.hint(
            "stopped",
            say="Stopped at your request. Anything already installed stays installed — a stop "
            "never interrupts an install half-way, because that can leave programs broken. "
            "Run the update again whenever you like."
        )


def stop_announced() -> bool:
    """Has a stop already been honoured this run? The Bash engine's `STOP_HONOURED`."""
    return _STOP_ANNOUNCED


# `timeout`'s own "I killed it" status, so a Python-side expiry and the
# `sudo timeout` wrapper's report the same thing to the same callers.
DEADLINE_EXPIRED = 124

# How many progress lines the DOWNLOAD pass recognised. The ONEUP-0046
# stale-parser canary reads it: a transaction that installed packages while this
# stayed zero is the signature of zypper having renamed the lines we parse, and
# silence is exactly how the "download size: 0 B" bug hid for weeks. None when a
# reading fault ended the count early: that says nothing about zypper's wording.
PROGRESS_SEEN: int | None = 0


# The transaction's lines from the first one its log could not take, a full disk for one:
# `transaction._log_text` adds them, so the step is still judged by all of it (ONEUP-0612).
UNLOGGED: list[str] = []


def _filter_lines(chunks: Iterable[bytes], *, step: str, phase: str, log: Path,
                  append: bool) -> int:
    """`stream_filtered`'s reading half: print the output as it comes, log and mark each
    line once it has ended; return the tally.

    Shared by both routes to root, so a transaction the system service runs is read
    by the same code, line for line, as one sudo runs (ONEUP-0249 INV-8).
    """
    preloaded = seen = got = 0
    want = 0
    # `In cache … (n/m)` lines, and the m they count to. A pass whose packages were
    # ALL cached prints nothing else, so they count as recognised then — and only
    # then, or a partly cached pass would hide renamed fetch lines (ONEUP-0444).
    cached = cached_of = 0
    # Each package's own progress, beside the counts above and never instead of
    # them: PROGRESS and the canary's `seen` are untouched (ONEUP-0259 INV-10).
    packages = parsers.PackageLines()
    if not append:
        UNLOGGED.clear()
    unlogged = bool(UNLOGGED)
    try:
        sink = log.open("a" if append else "w", encoding="utf-8", errors="replace")
    except OSError as exc:
        # The transaction is already running when this opens. Raising here left it
        # writing into a pipe nobody read, which ends a `zypper dup` mid-way — the
        # first engine trap (ONEUP-0423). The pass runs on, unlogged.
        markers.err(f"  Couldn't open the transaction log ({exc.strerror or exc}); "
                    "this pass is not logged.")
        sink = open(os.devnull, "w", encoding="utf-8")
        unlogged = True
    with _closing_quietly(sink) as handle:
        for line in _shown_lines(chunks):
            # Guarded as `_Mirror.write` guards the same operation: a full disk
            # must not unwind this loop mid-transaction (ONEUP-0176).
            if not unlogged:
                try:
                    handle.write(line + "\n")
                    handle.flush()
                except OSError:
                    unlogged = True
            if unlogged:
                UNLOGGED.append(line)
            total = parsers.progress_total_bytes(line)
            if total is not None:
                want = total
            elif line.startswith("Preloading:"):
                # The parallel prefetch: zypper gives it neither a counter nor a
                # size, so all we can pass on is the tally and the transaction
                # total. Emitted directly rather than through `emit_progress`,
                # which needs an `n/m` there is none of here.
                preloaded += 1
                seen += 1
                markers.marker("PROGRESS", step, preloaded, 0, phase, 0, want)
            elif line.startswith("Retrieving:"):
                got += parsers.retrieving_bytes(line)
                if markers.emit_progress(step, parsers.retrieving_fraction(line),
                                         phase, str(got), str(want)):
                    seen += 1
            elif line.startswith("In cache "):
                _, _, of = parsers.retrieving_fraction(line).partition("/")
                if of.isdigit():
                    cached += 1
                    cached_of = int(of)
            elif line.startswith("(") and (
                    "Installing:" in line or "Removing:" in line or "Upgrading:" in line):
                if markers.emit_progress(step, parsers.install_fraction(line), "install"):
                    seen += 1
            elif line.startswith("Running post-transaction scripts"):
                # Every package is in; their scripts can still take minutes (ONEUP-0363).
                markers.marker("PROGRESS", step, 0, 0, "finish")
            for package in packages.feed(line):
                _mark_package(step, package)
        # The pass's end also ends the last package's fetch (ONEUP-0239 §4.3.1).
        for package in packages.finish():
            _mark_package(step, package)
    if cached and cached == cached_of:
        seen += cached
    return seen


def _mark_package(step: str, package: tuple[str, str, str, int]) -> None:
    """One package's `PKG` marker; only `downloading` carries a size (marker-protocol §4.12)."""
    state, name, edition, size = package
    if state == "downloading":
        markers.marker("PKG", step, state, name, edition, size)
    else:
        markers.marker("PKG", step, state, name, edition)


def stream_filtered(argv: Sequence[str], *, step: str, phase: str, log: Path,
                    append: bool, deadline: float | None = None) -> int:
    """Run `argv`, print its output unchanged, log each line, and emit progress markers.

    `phase` is a parameter, never a constant: the COMMIT pass re-reads every
    cached package and prints `Preloading: … [already in cache]` for each, so a
    hard-coded "download" flips the window back to Downloading and resets its
    byte total to zero at the moment installing begins (ONEUP-0085).

    Whether the transaction log is TRUNCATED or appended to is likewise a
    per-pass argument. The download pass truncates and the commit pass appends,
    because the download pass's output is where a download failure's evidence
    lives — and the ONEUP-0094 retry reads a snapshot of it.

    Returns the child's exit status. A line we failed to match must never make
    the transaction itself look like it failed.
    """
    global PROGRESS_SEEN
    child = subprocess.Popen(  # noqa: S603 — fixed argv list, no shell, as in `run`
        list(argv),
        stdout=subprocess.PIPE,
        # Read as bytes, so `_shown_lines` can pass on a line that has not ended, and
        # decode it as `_DECODE` would: an undecodable byte must not unwind the read loop
        # mid-`zypper dup`. The log `_filter_lines` opens is `errors="replace"` too.
        stderr=subprocess.STDOUT,
        # Its own session only when there is a budget to enforce: expiry has to
        # reach a grandchild holding our read end, and a privileged transaction
        # with no budget must keep the session it authenticated in.
        start_new_session=deadline is not None,
    )
    expired = False
    read_out = False        # the child's output has ended
    # Settled once, before the child is reaped (ONEUP-0176). Cancelling the
    # watchdog only after `wait()` left a window in which it could fire on a
    # finished run — reporting it as a timeout, and `killpg`ing a group whose
    # pid was already reaped and could by then belong to anything.
    settle = threading.Lock()
    settled = False

    def _expire() -> None:
        nonlocal expired
        with settle:
            # An exited child whose output has not ended left a grandchild holding the
            # pipe: that is still over budget, and the group is still ours to kill.
            if settled or (read_out and _has_exited(child.pid)):
                return
            expired = True
            kill_group(child.pid)

    timer = None
    if deadline is not None:
        # A watchdog rather than a per-line check: a child that prints nothing
        # at all is exactly the case a budget exists for, and a check that only
        # runs when a line arrives can never fire on it.
        timer = threading.Timer(deadline, _expire)
        timer.daemon = True          # never what keeps the engine from exiting
        timer.start()
    try:
        seen = _guarded(iter(lambda: child.stdout.read1(65536), b""), lambda chunks: (
            _filter_lines(chunks, step=step, phase=phase, log=log, append=append)))
    except BaseException:
        # A Stop or quit unwinding through the read. A bounded child is in its own
        # session, so the signal that reached us missed it, as in `_finish_bounded`. An
        # unbounded one is a transaction and is never killed (security.md §6): it runs out.
        if timer is not None:
            timer.cancel()
            kill_group(child.pid)
        else:
            _run_out(child)
        raise
    read_out = True
    # Wait for the child to EXIT without reaping it, so its pid still names it
    # while the watchdog is live: a child that closed its output and kept going
    # stays under its budget. Once settled, the watchdog can no longer fire.
    with contextlib.suppress(ChildProcessError, InterruptedError):
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
    with settle:
        settled = True
    if timer is not None:
        timer.cancel()
    rc = _shell_status(child.wait())
    if expired:
        # A flag set by the watchdog itself, never `timer.is_alive()`: a timer
        # that fires in the moment between the child exiting and the check is
        # indistinguishable from one that never fired at all.
        return DEADLINE_EXPIRED
    if phase == "download":
        # The download pass OWNS the tally. Letting the commit pass write it too
        # would erase the download pass's count and trip the canary on a
        # perfectly healthy run.
        PROGRESS_SEEN = seen
    return rc


def stream_job(chunks: Iterable[bytes], wait: Callable[[], int], *, step: str, phase: str,
               log: Path, append: bool) -> int:
    """`stream_filtered` for a child this process did not start: the system service's.

    `chunks` is the job's output and `wait` returns its status once the output ends
    (ONEUP-0249 §4.3). Everything a line becomes is `_filter_lines`', as on the sudo
    route, so the window cannot tell which route ran the transaction.
    """
    global PROGRESS_SEEN
    seen = _guarded(chunks, lambda source: _filter_lines(
        source, step=step, phase=phase, log=log, append=append))
    rc = wait()
    if phase == "download":
        PROGRESS_SEEN = seen        # the download pass owns the tally, as above
    return rc
