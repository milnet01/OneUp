"""One root child at a time: started, read by its caller, never killed by either side.

§4.3. The child writes to a job file under the service's runtime directory, never to a
pipe: a child writing to a pipe whose reader vanished dies of `SIGPIPE` mid-`zypper
dup`, the shape of the engine's first trap. The client pulls the file with `Read`; no
descriptor is ever handed over, because SELinux stops the system bus passing one
(ONEUP-0282). When the client leaves, nothing reads the file; when the service dies,
the child still has it. Either way the transaction finishes (INV-5).
"""

from __future__ import annotations

import contextlib
import itertools
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Callable, Sequence
from pathlib import Path

from ..engine import scrub

CHUNK = 65536                     # the most one `Read` returns (§4.3)
ERR_CAP = 65536                   # the most of a job's stderr the journal gets: its tail

_SERIAL = itertools.count(1)


def clear_stale(runtime_dir: Path) -> None:
    """Delete job files an earlier instance left (§4.3). A child still writing to one
    is unaffected: an unlinked file stays writable."""
    for pattern in ("job-*.out", "job-*.err"):
        for path in runtime_dir.glob(pattern):
            path.unlink(missing_ok=True)


class Job:
    """A started child, its job file, and what the session needs when it ends."""

    def __init__(self, *, op: str, args: dict, argv: Sequence[str], merge_stderr: bool,
                 runtime_dir: Path, session, on_end: Callable[[Job], None]) -> None:
        self.op = op
        self.args = args
        self.session = session
        self.status: int | None = None
        self._on_end = on_end
        runtime_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        stem = runtime_dir / f"job-{os.getpid()}-{next(_SERIAL)}"
        self.path = stem.with_suffix(".out")
        # Unmerged stderr goes to a file of its own, for the same reason stdout does: a
        # pipe would die with the service and take the child with it. Its secrets are
        # hidden on the way to the journal when the child ends (ONEUP-0448).
        self.err_path = None if merge_stderr else stem.with_suffix(".err")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fds = [os.open(self.path, flags, 0o600)]
        self.child: subprocess.Popen | None = None
        spawned = threading.Event()
        try:
            # First: with no thread to wait on it, a started root child could be neither
            # reported nor taken back (ONEUP-0495).
            threading.Thread(target=self._wait, args=(spawned,), daemon=True).start()
            if self.err_path is not None:
                fds.append(os.open(self.err_path, flags, 0o600))
            self.child = subprocess.Popen(  # noqa: S603 — argv from rootops' table, no shell
                list(argv),
                stdin=subprocess.DEVNULL,
                stdout=fds[0],
                stderr=fds[1] if self.err_path is not None else subprocess.STDOUT,
                # Its own session: nothing aimed at the service's process group reaches it.
                start_new_session=True,
            )
        except (OSError, RuntimeError):      # RuntimeError: no thread to be had
            spawned.set()
            for fd in fds:
                os.close(fd)
            self.path.unlink(missing_ok=True)
            if self.err_path is not None:
                self.err_path.unlink(missing_ok=True)
            raise
        for fd in fds:
            os.close(fd)
        spawned.set()

    def size(self) -> int:
        try:
            return self.path.stat().st_size
        except OSError:
            return 0

    def read(self, offset: int) -> bytes:
        """At most `CHUNK` bytes of the output from `offset` on."""
        try:
            with open(self.path, "rb") as source:
                source.seek(offset)
                return source.read(CHUNK)
        except OSError:
            return b""

    def discard(self) -> None:
        """Delete the job file; only once the child has ended (§4.3)."""
        self.path.unlink(missing_ok=True)

    def stop(self) -> None:
        """`SIGTERM` to the child alone; zypper turns it into exit 105 (§4.6)."""
        if self.child.poll() is None:
            with contextlib.suppress(OSError):
                self.child.send_signal(signal.SIGTERM)

    def _journal_stderr(self) -> None:
        """Write an unmerged job's stderr to the journal with its secrets hidden, then
        delete it. A service that dies first never writes it; its next start deletes
        the file (`clear_stale`)."""
        if self.err_path is None:
            return
        try:
            with open(self.err_path, "rb") as source:
                offset = max(0, os.fstat(source.fileno()).st_size - ERR_CAP)
                source.seek(offset)
                text = source.read().decode("utf-8", errors="replace")
            if offset:              # a cut line could hide a URL's scheme from the scrub
                text = text.partition("\n")[2]
        except OSError:
            text = ""
        finally:
            self.err_path.unlink(missing_ok=True)
        for line in scrub.secrets(text).splitlines():
            print(f"oneup-service: {self.op} stderr: {line}", file=sys.stderr, flush=True)

    def _wait(self, spawned: threading.Event) -> None:
        spawned.wait()
        if self.child is None:              # it never started; the caller has been told
            return
        rc = self.child.wait()
        # The job must end whatever its stderr meets: unended, it kept the service busy
        # until a restart (ONEUP-0615).
        with contextlib.suppress(OSError):
            self._journal_stderr()
        # The shell's convention, which the engine already reads: 128+N for signal N.
        # Set only once the child has exited, so everything it wrote is in the file.
        self.status = 128 - rc if rc < 0 else rc
        self._on_end(self)


CAPTURED_SECONDS = 60


def run_captured(argv: Sequence[str]) -> tuple[int, str]:
    """A short root child run to completion inside the service, for its own checks.

    Used for `orphans-unneeded` before an `orphans-remove` (§4.2), for `restart-list`
    before a `service-restart` (ONEUP-0459), and for a session's
    re-enables (§4.5). Not a job: the caller sees none of it.

    Bounded by `CAPTURED_SECONDS`, because it runs on the service's only loop: a
    zypper that hung here stopped every Read, every reply and SIGTERM with it
    (ONEUP-0424). Expiry reads as a failure, which each caller already handles — a
    re-enable goes on the retry list, and the two list checks refuse the request.
    """
    try:
        done = subprocess.run(  # noqa: S603 — argv from rootops' table, no shell
            list(argv), stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", check=False, timeout=CAPTURED_SECONDS)
    except subprocess.TimeoutExpired:
        return 124, f"no answer within {CAPTURED_SECONDS} s"
    except OSError as exc:
        return 127, str(exc)
    return done.returncode, done.stdout
