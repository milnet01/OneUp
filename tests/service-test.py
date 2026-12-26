#!/usr/bin/env python3
"""The system service's own suite: ONEUP-0249 §7.

Starts a private `dbus-daemon`, a fake polkit authority on it, and the service with
mock binaries first on its PATH, then talks to it as clients do. Nothing here needs
root: the mocks only log their argv. It locks INV-1, INV-2, INV-3, INV-5, INV-6,
INV-7, INV-9, INV-14, INV-15, INV-17, INV-18's route half and INV-20 of
`docs/specs/ONEUP-0249-system-service.md`.

It cannot see SELinux: the private bus is an unconfined `dbus-daemon`, which is how a
reply carrying descriptors once passed here and failed on the real system bus
(ONEUP-0282). INV-17 therefore checks that no descriptor is ever sent at all.

Exits 0 on success, 1 on a failed check, and 77 (skipped) when `dbus-daemon` or
`jeepney` is missing, like `tests/gui-smoke.py` without PySide6.

Two helper modes, run as child processes of this file:
  --fake-polkit DIR   the polkit authority; answers per DIR/polkit.answers, and lists
                      actions per DIR/polkit.actions
  --client DIR        opens a session, starts a slow commit, then waits to be killed
And one for `tests/run-tests.sh`, whose engine scenarios need a service to talk to:
  --serve DIR         bus + fake polkit + service over the mocks in DIR; writes the
                      bus address to DIR/bus.address; stops on SIGTERM
"""

from __future__ import annotations

import ast
import contextlib
import inspect
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

import harness
from harness import check

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))     # the tests below import `oneup` in this process
BUS_NAME = "za.co.antsprojectshub.OneUp1"
OBJECT_PATH = "/za/co/antsprojectshub/OneUp1"
SYSTEM_UPDATE = "org.freedesktop.packagekit.system-update"
SIGNING_KEY = "org.freedesktop.packagekit.system-trust-signing-key"

try:
    from jeepney import (
        DBusAddress,
        HeaderFields,
        MessageType,
        new_error,
        new_method_call,
        new_method_return,
    )
    from jeepney.io.blocking import open_dbus_connection as open_blocking
    from jeepney.io.threading import DBusRouter, open_dbus_connection
except ImportError:
    DBusAddress = None

SERVICE = None if DBusAddress is None else DBusAddress(
    OBJECT_PATH, bus_name=BUS_NAME, interface=BUS_NAME)
BUS = None if DBusAddress is None else DBusAddress(
    "/org/freedesktop/DBus", bus_name="org.freedesktop.DBus",
    interface="org.freedesktop.DBus")

BUS_CONFIG = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:path={dir}/bus</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
    <allow user="*"/>
  </policy>
</busconfig>
"""

# The mock zypper. Logs "LC_ALL|argv" per call. `packages --unneeded` lists two
# packages; a transaction prints, sleeps for DIR/dup-sleep seconds, and then writes
# DIR/done; while DIR/dup-hold exists it does not finish; it turns SIGTERM into 105, as
# zypper does. `clean` prints to both streams; DIR/clean-dies makes it die of SIGKILL
# instead, DIR/clean-termed of SIGTERM, and DIR/clean-chunks print a chunk with no line
# ending, wait for DIR/clean-release, finish the line, exit 3. Both waits give up after
# 30 s, so a failed scenario leaves no child behind.
# While DIR/locked exists, both lists fail as a held zypp lock makes them.
# While DIR/enable-fails exists, `modifyrepo --enable` fails as a held zypp lock does.
# `ps -sss` names two services, sshd and cups, as zypper prints them: bare.
ZYPPER = r"""#!/usr/bin/env bash
d="$ONEUP_MOCK_DIR"
printf '%s|%s\n' "$LC_ALL" "$*" >> "$d/calls.log"
case " $* " in
  *" modifyrepo --enable "*)
    [[ -e "$d/enable-fails" ]] && exit 7 ;;
  *" ps -sss "*)
    [[ -e "$d/locked" ]] && exit 7
    printf 'sshd\ncups\n' ;;
  *" packages --unneeded "*)
    [[ -e "$d/locked" ]] && exit 7
    printf 'Loading repository data...\nS | Repository | Name | Version | Arch\n'
    printf '%s\n' '--+------------+------+---------+-------'
    printf 'i | @System    | alpha | 1.0 | x86_64\ni | @System    | beta  | 2.0 | x86_64\n' ;;
  *" dup "*|*" update "*)
    trap 'echo "Trying to exit gracefully..."; exit 105' TERM
    echo "Retrieving: alpha-1.0.x86_64 (Main) (1/1), 10.0 KiB"
    sleep "$(cat "$d/dup-sleep" 2>/dev/null || echo 0)" & wait $!
    for ((i = 0; i < 600; i++)); do [[ -e "$d/dup-hold" ]] || break; sleep 0.05; done
    echo "done"; touch "$d/done" ;;
  *" clean "*)
    [[ -e "$d/clean-dies" ]] && kill -KILL $$
    [[ -e "$d/clean-termed" ]] && kill -TERM $$
    if [[ -e "$d/clean-chunks" ]]; then
      printf 'part-one'
      for ((i = 0; i < 600; i++)); do [[ -e "$d/clean-release" ]] && break; sleep 0.05; done
      printf ' part-two\n'; exit 3
    fi
    echo "out-line"; echo "err-line https://h.example/r?tok=SECRET" >&2 ;;
esac
exit 0
"""


# The mock systemctl. Logs "systemctl|argv" per call to the same file as zypper.
SYSTEMCTL = r"""#!/usr/bin/env bash
printf 'systemctl|%s\n' "$*" >> "$ONEUP_MOCK_DIR/calls.log"
exit 0
"""


def write_mocks(d: Path) -> None:
    """The zypper and systemctl mocks, and the repository files whose aliases the
    service may name.

    `offrepo` is one an administrator has switched off.
    """
    (d / "zypper").write_text(ZYPPER)
    (d / "zypper").chmod(0o755)
    (d / "systemctl").write_text(SYSTEMCTL)
    (d / "systemctl").chmod(0o755)
    (d / "repos.d").mkdir(exist_ok=True)
    for alias, on in (("oss", 1), ("packman", 1), ("offrepo", 0)):
        (d / "repos.d" / f"{alias}.repo").write_text(
            f"[{alias}]\nname={alias}\nenabled={on}\nbaseurl=http://download.opensuse.org/x/\n")


# --- the fake polkit -------------------------------------------------------------

def fake_polkit(d: Path) -> int:
    """Owns org.freedesktop.PolicyKit1 on the private bus and answers from a file.

    DIR/polkit.answers maps an action id to yes, no, challenge, dismissed or error
    (anything unlisted is yes). Each call is logged to DIR/polkit.log as JSON.

    `EnumerateActions` answers per DIR/polkit.actions: `listed` (the default) lists
    both PackageKit actions, `unlisted` lists another action only, as on a computer
    without PackageKit, `error` fails, and `silent` never replies (ONEUP-0286).
    """
    conn = open_blocking(bus=os.environ["ONEUP_SERVICE_BUS"])
    conn.send_and_get_reply(new_method_call(
        BUS, "RequestName", "su", ("org.freedesktop.PolicyKit1", 0x4)))
    (d / "polkit.ready").touch()
    while True:
        msg = conn.receive()
        if msg.header.message_type != MessageType.method_call:
            continue
        if msg.header.fields.get(HeaderFields.member) == "EnumerateActions":
            try:
                mode = (d / "polkit.actions").read_text().strip()
            except OSError:
                mode = "listed"
            if mode == "error":
                conn.send(new_error(msg, "org.freedesktop.PolicyKit1.Error.Failed", "s",
                                    ("fake failure",)))
            elif mode != "silent":
                ids = ([SYSTEM_UPDATE, SIGNING_KEY] if mode == "listed" else []) \
                    + ["org.freedesktop.udisks2.filesystem-mount"]
                conn.send(new_method_return(msg, "a(ssssssuuua{ss})", (
                    [(i, "", "", "", "", "", 0, 0, 0, {}) for i in ids],)))
            continue
        if msg.header.fields.get(HeaderFields.member) != "CheckAuthorization":
            conn.send(new_error(msg, "org.freedesktop.DBus.Error.UnknownMethod"))
            continue
        subject, action, _details, flags, _cancel = msg.body
        try:
            answers = json.loads((d / "polkit.answers").read_text())
        except (OSError, ValueError):
            answers = {}
        answer = answers.get(action, "yes")
        with open(d / "polkit.log", "a") as log:
            log.write(json.dumps({"action": action, "flags": flags, "kind": subject[0],
                                  "name": subject[1].get("name", ("", ""))[1]}) + "\n")
        if answer == "error":
            conn.send(new_error(msg, "org.freedesktop.PolicyKit1.Error.Failed", "s",
                                ("fake failure",)))
            continue
        result = {"yes": (True, False, {}), "no": (False, False, {}),
                  "challenge": (False, True, {}),
                  "dismissed": (False, False, {"polkit.dismissed": "true"})}[answer]
        conn.send(new_method_return(msg, "(bba{ss})", (result,)))


# --- the rig: bus, polkit, service -----------------------------------------------

class Rig:
    """One private bus with a fake polkit and a running service, over mocks in `d`."""

    def __init__(self, d: Path, *, idle: str = "600") -> None:
        self.d = d
        self.procs: list[subprocess.Popen] = []
        self.service = None
        # The socket gets its own short folder: a socket path is capped near
        # 108 bytes, and a long TMPDIR under `d` passes that (ONEUP-0439).
        self.sock_dir = Path(tempfile.mkdtemp(
            prefix="oneup-bus-", dir=os.environ.get("XDG_RUNTIME_DIR") or "/tmp"))  # noqa: S108 — mkdtemp: private, unique
        (d / "bus.conf").write_text(BUS_CONFIG.format(dir=self.sock_dir))
        self.bus = subprocess.Popen(  # noqa: S603 — fixed argv
            [shutil.which("dbus-daemon") or "dbus-daemon", f"--config-file={d}/bus.conf",
             "--nofork", "--print-address"],
            stdout=subprocess.PIPE, text=True)
        self.address = self.bus.stdout.readline().strip()
        if not self.address:
            self.stop()
            raise RuntimeError(f"dbus-daemon gave no address; its socket was {self.sock_dir}/bus")
        (d / "bus.address").write_text(self.address + "\n")
        self.env = {**os.environ, "ONEUP_SERVICE_BUS": self.address,
                    "ONEUP_MOCK_DIR": str(d), "PATH": f"{d}{os.pathsep}{os.environ['PATH']}",
                    "PYTHONPATH": str(REPO), "ONEUP_REPOS_DIR": str(d / "repos.d"),
                    "ONEUP_SERVICE_RUNTIME_DIR": str(d / "run"),
                    "ONEUP_SERVICE_STATE_DIR": str(d / "state"),
                    "ONEUP_SERVICE_IDLE_SECONDS": idle,
                    "ONEUP_SERVICE_RETRY_SECONDS": "0.5"}
        self.procs.append(subprocess.Popen(  # noqa: S603 — this file, fixed argv
            [sys.executable, __file__, "--fake-polkit", str(d)], env=self.env))
        wait_for(lambda: (d / "polkit.ready").exists(), 10)
        self.start_service()

    def start_service(self) -> None:
        self.log = open(self.d / "service.log", "a")
        self.service = subprocess.Popen(
            [sys.executable, "-m", "oneup.service"], env=self.env, cwd=self.d,
            stdout=self.log, stderr=subprocess.STDOUT)
        probe = self.client()
        try:
            wait_for(lambda: call(probe, BUS, "NameHasOwner", "s", (BUS_NAME,))
                     == ("ok", (True,)), 10)
        finally:
            close(probe)

    def client(self):
        # No descriptor passing, as the engine's own client opens it (INV-17).
        return DBusRouter(open_dbus_connection(bus=self.address))

    def answers(self, **by_action: str) -> None:
        (self.d / "polkit.answers").write_text(json.dumps(by_action))

    def audit(self) -> str:
        self.log.flush()
        return (self.d / "service.log").read_text()

    def calls(self) -> list[str]:
        try:
            return (self.d / "calls.log").read_text().splitlines()
        except OSError:
            return []

    def stop(self) -> None:
        for p in [self.service, *self.procs, self.bus]:
            if p is not None and p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        shutil.rmtree(self.sock_dir, ignore_errors=True)


def wait_for(test, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if test():
            return True
        time.sleep(0.05)
    return test()


def call(router, address, method: str, signature: str | None = None, body: tuple = (),
         timeout: float = 15):
    """("ok", body), or (the error's last word, its text); "Unreachable" if no reply came."""
    try:
        reply = router.send_and_get_reply(
            new_method_call(address, method, signature, body), timeout=timeout)
    except (TimeoutError, OSError) as exc:
        return "Unreachable", repr(exc)
    if reply.header.message_type == MessageType.error:
        name = reply.header.fields.get(HeaderFields.error_name, "")
        return name.rsplit(".", 1)[-1], (reply.body[0] if reply.body else "")
    return "ok", reply.body


def close(router) -> None:
    with contextlib.suppress(Exception):
        router.close()
    with contextlib.suppress(Exception):
        router.conn.close()


def open_session(router, **options: bool):
    return call(router, SERVICE, "OpenSession", "a{sv}",
                ({k: ("b", v) for k, v in options.items()},), timeout=30)


def read(router, offset: int):
    """One `Read`: ("ok", (data, status)), or (code, text) on a refusal."""
    return call(router, SERVICE, "Read", "t", (offset,))


PULL_SECONDS = 60      # past the longest job a scenario holds or sleeps


def pull(router):
    """`Read` from 0 to the job's end; ("ok", output, status), or (code, text)."""
    output, offset = b"", 0
    deadline = time.monotonic() + PULL_SECONDS
    while True:
        # ONEUP-0625: an end that is never reported is a failure, not a hang.
        if time.monotonic() > deadline:
            check(f"Read reaches the job's end within {PULL_SECONDS} s", False, output[-300:])
            return "Hung", output.decode(errors="replace")
        got = read(router, offset)
        if got[0] != "ok":
            return got
        data, status = got[1]
        output += data
        offset += len(data)
        if status != -1:
            return "ok", output.decode(), str(status)


def _run_call(router, op: str, args: dict, merge: bool):
    sigs = {bool: "b", int: "u", str: "s", list: "as"}
    return call(router, SERVICE, "Run", "sa{sv}b",
                (op, {k: (sigs[type(v)], v) for k, v in args.items()}, merge))


def run(router, op: str, args: dict, merge: bool = False):
    """Run `op` and read it to the end; (code, text) on refusal, or ("ok", output, status)."""
    result = _run_call(router, op, args, merge)
    if result[0] != "ok":
        return result
    return pull(router)


def start(router, op: str, args: dict) -> None:
    """Run `op` and read none of it yet."""
    result = _run_call(router, op, args, True)
    if result[0] != "ok":
        raise RuntimeError(f"Run {op} was refused: {result}")


# --- the checks ------------------------------------------------------------------


def scenario(title: str):
    print(f"\n--- {title}")


def test_polkit(rig: Rig) -> None:
    scenario("INV-2: a session opens only on polkit's yes, and each refusal says why")
    c = rig.client()
    check("Run with no session is NoSession", run(c, "cache-clean", {})[0] == "NoSession")
    close(c)
    for answer, expected in (("no", "denied"), ("challenge", "challenge"),
                             ("dismissed", "dismissed"), ("error", "denied")):
        rig.answers(**{SYSTEM_UPDATE: answer})
        c = rig.client()
        got = open_session(c)
        check(f"polkit '{answer}' refuses with NotAuthorized/{expected}",
              got == ("NotAuthorized", expected), got)
        close(c)
    rig.answers()
    (rig.d / "polkit.log").unlink(missing_ok=True)
    c = rig.client()
    check("polkit 'yes' opens the session", open_session(c) == ("ok", ()))
    asked = [json.loads(line) for line in (rig.d / "polkit.log").read_text().splitlines()]
    check("the subject is the caller's own unique bus name, as system-bus-name",
          asked and asked[0]["kind"] == "system-bus-name"
          and asked[0]["name"] == c.unique_name, asked)
    check("the action is Discover's system-update", asked and asked[0]["action"] == SYSTEM_UPDATE)
    check("an interactive session lets polkit ask (flags 1)", asked and asked[0]["flags"] == 1)
    close(c)
    (rig.d / "polkit.log").unlink(missing_ok=True)
    c = rig.client()
    open_session(c, interactive=False)
    asked = [json.loads(line) for line in (rig.d / "polkit.log").read_text().splitlines()]
    check("a non-interactive session never lets polkit ask (flags 0, INV-16)",
          asked and asked[0]["flags"] == 0, asked)
    close(c)
    rig.answers(**{SYSTEM_UPDATE: "no"})
    c = rig.client()
    check("CanUpdate answers no when polkit says no",
          call(c, SERVICE, "CanUpdate") == ("ok", ("no",)))
    rig.answers()
    check("CanUpdate answers yes when polkit says yes",
          call(c, SERVICE, "CanUpdate") == ("ok", ("yes",)))
    props = DBusAddress(OBJECT_PATH, bus_name=BUS_NAME,
                        interface="org.freedesktop.DBus.Properties")
    check("the Version property is 1",
          call(c, props, "Get", "ss", (BUS_NAME, "Version")) == ("ok", (("u", 1),)))
    close(c)


def test_import_keys(rig: Rig) -> None:
    scenario("INV-3: a session's authorisation cannot be widened after it opens")
    rig.answers(**{SIGNING_KEY: "no"})
    c = rig.client()
    got = open_session(c, import_keys=True)
    check("import_keys needs the signing-key action too", got[0] == "NotAuthorized", got)
    close(c)
    c = rig.client()
    check("a plain session opens", open_session(c) == ("ok", ()))
    before = len(rig.calls())
    got = run(c, "repo-refresh", {"alias": "oss", "import_keys": True, "budget": 5})
    check("a refresh with import_keys is refused in a session opened without it",
          got[0] == "NotAuthorized", got)
    got = run(c, "repo-refresh-all", {"import_keys": True})
    check("so is the bulk refresh", got[0] == "NotAuthorized", got)
    check("and neither ran anything", len(rig.calls()) == before, rig.calls()[before:])
    close(c)
    rig.answers()
    # The other half: a session polkit allowed to import keys runs both refreshes.
    c = rig.client()
    got = open_session(c, import_keys=True)
    check("a session polkit allows to import keys opens", got == ("ok", ()), got)
    for label, op, args in (
            ("a refresh", "repo-refresh", {"alias": "oss", "import_keys": True, "budget": 5}),
            ("the bulk refresh", "repo-refresh-all", {"import_keys": True})):
        got = run(c, op, args)
        last = (rig.calls() or [""])[-1]
        check(f"{label} with import_keys runs in it, importing the keys",
              got[0] == "ok" and got[2] == "0" and "--gpg-auto-import-keys" in last, (got, last))
    close(c)


def test_validation(rig: Rig) -> None:
    scenario("INV-1: nothing runs that the table did not build from valid arguments")
    c = rig.client()
    open_session(c)
    before = len(rig.calls())
    for label, op, args in (
            ("a bogus operation", "rm-rf", {}),
            ("an extra argument", "cache-clean", {"extra": True}),
            ("a missing argument", "repo-refresh", {"alias": "oss", "import_keys": False}),
            ("an alias with a space", "repo-disable", {"alias": "oss packman"}),
            ("a path-shaped alias", "repo-disable", {"alias": "../../etc/passwd"}),
            ("an alias no repository file defines", "repo-disable", {"alias": "nosuch"}),
            ("a budget of zero", "repo-refresh",
             {"alias": "oss", "import_keys": False, "budget": 0}),
            ("an unknown snapper algorithm", "snapshot-thin", {"algorithm": "all"}),
            ("an option-shaped package name", "orphans-remove", {"names": ["--force"]})):
        got = run(c, op, args)
        check(f"{label} is Invalid", got[0] == "Invalid", got)
    sigs_wrong = call(c, SERVICE, "Run", "sa{sv}b",
                      ("repo-disable", {"alias": ("as", ["oss"])}, False))
    check("an argument of the wrong D-Bus type is Invalid", sigs_wrong[0] == "Invalid", sigs_wrong)
    check("none of them started a child", len(rig.calls()) == before, rig.calls()[before:])
    close(c)


def test_relay(rig: Rig) -> None:
    scenario("§4.3: output and status come back as the engine reads them")
    c = rig.client()
    open_session(c)
    got = run(c, "cache-clean", {}, merge=False)
    check("unmerged: stdout alone, then status 0", got == ("ok", "out-line\n", "0"), got)
    # ONEUP-0448: unmerged stderr reaches the journal, with secrets hidden first.
    check("unmerged: stderr reaches the journal with its secret hidden",
          wait_for(lambda: "err-line https://h.example/r?<hidden>" in rig.audit(), 5)
          and "tok=SECRET" not in rig.audit(), rig.audit()[-400:])
    got = run(c, "cache-clean", {}, merge=True)
    check("merged: stderr joins the one stream", got[0] == "ok" and "err-line" in got[1], got)
    (rig.d / "clean-dies").touch()
    got = run(c, "cache-clean", {})
    (rig.d / "clean-dies").unlink()
    check("a child killed by SIGKILL reports 137 (128+N)",
          got[:1] == ("ok",) and got[2] == "137", got)
    got = run(c, "system-commit", {"cdn": False})
    check("the transaction runs under LC_ALL=C, as the table builds it",
          got[0] == "ok" and rig.calls()[-1].startswith("C|") and " dup " in f" {rig.calls()[-1]} ",
          rig.calls()[-1:])
    close(c)
    check("no job file is left once the session ends",
          wait_for(lambda: not list((rig.d / "run").glob("job-*")), 5),
          list((rig.d / "run").glob("job-*")))


def passes_descriptors(source: str) -> bool:
    """Whether any call in `source` could open a connection with descriptor passing:
    an `enable_fds` keyword that is not a literal False, or `open_dbus_connection`'s
    second positional argument."""
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg == "enable_fds" and not (
                    isinstance(kw.value, ast.Constant) and kw.value.value is False):
                return True
        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
        if name.startswith("open_") and len(node.args) > 1:
            return True
    return False


def test_read(rig: Rig) -> None:
    scenario("INV-17: output and status reach the client only through Read")
    c = rig.client()
    open_session(c)
    release = rig.d / "clean-release"
    release.unlink(missing_ok=True)
    (rig.d / "clean-chunks").touch()
    began = time.monotonic()
    got = _run_call(c, "cache-clean", {}, False)
    check("Run answers with no descriptors", got == ("ok", ()), got)
    replies, offset, status = [], 0, -1
    while status == -1 and time.monotonic() - began < 15:
        got = read(c, offset)
        if got[0] != "ok":
            replies.append(got)
            break
        data, status = got[1]
        replies.append((data, status, round(time.monotonic() - began, 2)))
        offset += len(data)
        if data:                # the mock finishes its line only once a chunk is here
            release.touch()
    release.touch()             # a chunk that never came must not leave the mock waiting
    (rig.d / "clean-chunks").unlink()
    chunks = [r for r in replies if len(r) == 3 and r[0]]
    check("the first chunk arrives unsplit, before the child has finished its line",
          bool(chunks) and chunks[0][0] == b"part-one", replies)
    check("the bytes, joined, are exactly what the child wrote",
          b"".join(r[0] for r in chunks) == b"part-one part-two\n", replies)
    check("a reply carrying bytes has status -1", all(r[1] == -1 for r in chunks), replies)
    check("the final status is the child's exit, 3, on a reply with no bytes",
          replies[-1:] and replies[-1][:2] == (b"", 3), replies[-1:])
    check("a second Read at the end returns the same status",
          read(c, offset) == ("ok", (b"", 3)), read(c, offset))
    got = read(c, offset + 1)
    check("an offset past the end is Invalid", got[0] == "Invalid", got)
    (rig.d / "clean-termed").touch()
    got = run(c, "cache-clean", {})
    (rig.d / "clean-termed").unlink()
    check("a child killed by SIGTERM reports 143", got[:1] == ("ok",) and got[2] == "143", got)
    other = rig.client()
    got = read(other, 0)
    check("Read from a connection with no session is NoSession", got[0] == "NoSession", got)
    open_session(other)
    got = read(other, 0)
    check("Read from a session with no job of its own is Invalid", got[0] == "Invalid", got)
    xml = call(c, DBusAddress(OBJECT_PATH, bus_name=BUS_NAME,
                              interface="org.freedesktop.DBus.Introspectable"), "Introspect")
    check("introspection lists Read and no descriptor type",
          xml[0] == "ok" and '<method name="Read">' in xml[1][0] and 'type="h"' not in xml[1][0],
          xml)
    sources = [*sorted((REPO / "oneup" / "service").glob("*.py")),
               REPO / "oneup" / "engine" / "service_client.py"]
    passing = [p.name for p in sources if passes_descriptors(p.read_text())]
    check("no connection in the service or its client enables descriptor passing",
          not passing, passing)
    close(other)
    close(c)


def test_orphans(rig: Rig) -> None:
    scenario("INV-7: orphans-remove takes only what zypper just called unneeded")
    c = rig.client()
    open_session(c)
    start_at = len(rig.calls())
    got = run(c, "orphans-remove", {"names": ["alpha", "gamma"]})
    check("a name zypper did not list is Invalid", got[0] == "Invalid", got)
    made = rig.calls()[start_at:]
    check("the service asked zypper for the list itself",
          any("packages --unneeded" in line for line in made), made)
    check("and nothing was removed", not any(" remove " in f" {line} " for line in made), made)
    # ONEUP-0609: zypper could not give the list, which is not an empty one.
    (rig.d / "locked").touch()
    for op, args in (("orphans-remove", {"names": ["alpha"]}),
                     ("service-restart", {"units": ["sshd.service"]})):
        got = run(c, op, args)
        check(f"a held package lock makes {op} Busy, not Invalid", got[0] == "Busy", got)
    (rig.d / "locked").unlink()
    got = run(c, "orphans-remove", {"names": ["alpha"]})
    check("a listed name is removed", got[0] == "ok" and got[2] == "0", got)
    check("with the table's argv",
          rig.calls()[-1].endswith("--non-interactive remove --clean-deps alpha"), rig.calls()[-1:])
    close(c)


def test_service_restart(rig: Rig) -> None:
    scenario("ONEUP-0459: service-restart takes only units zypper ps names, never the session's")
    c = rig.client()
    open_session(c)
    before = len(rig.calls())
    for label, units in (("a bare name", ["sshd"]), ("a target", ["reboot.target"]),
                         ("an option-shaped unit", ["--now.service"]),
                         ("the session's dbus", ["dbus.service"]),
                         ("the user's own manager", ["user@1000.service"]),
                         ("an empty list", [])):
        got = run(c, "service-restart", {"units": units})
        check(f"{label} is Invalid", got[0] == "Invalid", got)
    check("none of them started a child", len(rig.calls()) == before, rig.calls()[before:])
    got = run(c, "service-restart", {"units": ["sshd.service", "systemd-reboot.service"]})
    check("a unit zypper ps does not name is Invalid", got[0] == "Invalid", got)
    made = rig.calls()[before:]
    check("the service asked zypper ps itself", any("ps -sss" in line for line in made), made)
    check("and restarted nothing", not any(line.startswith("systemctl|") for line in made), made)
    got = run(c, "service-restart", {"units": ["sshd.service", "cups.service"]})
    check("units zypper ps names are restarted", got[0] == "ok" and got[2] == "0", got)
    check("with the table's argv",
          rig.calls()[-1] == "systemctl|restart -- sshd.service cups.service", rig.calls()[-1:])
    close(c)


def test_repo_restore(rig: Rig) -> None:
    scenario("INV-6: repo-enable undoes only this session's disable; leaving undoes the rest")
    c = rig.client()
    open_session(c)
    got = run(c, "repo-enable", {"alias": "packman"})
    check("enabling an alias this session never disabled is Invalid", got[0] == "Invalid", got)
    got = run(c, "repo-disable", {"alias": "oss"})
    check("disabling a real alias runs", got[0] == "ok" and got[2] == "0", got)
    close(c)     # the caller drops off the bus without CloseSession
    check("dropping the connection re-enables it",
          wait_for(lambda: any(line.endswith("modifyrepo --enable oss")
                               for line in rig.calls()), 10),
          rig.calls()[-3:])
    check("and the audit line names it",
          wait_for(lambda: "re-enabled=oss" in rig.audit(), 5), rig.audit()[-300:])
    c = rig.client()
    open_session(c)
    run(c, "repo-disable", {"alias": "packman"})
    got = run(c, "repo-enable", {"alias": "packman"})
    check("enabling its own disable runs", got[0] == "ok" and got[2] == "0", got)
    count = len(rig.calls())
    ended = rig.audit().count("why=closed re-enabled=-")
    check("CloseSession is accepted", call(c, SERVICE, "CloseSession") == ("ok", ()))
    # The service writes that line after any re-enable it runs for the session.
    check("the session ends re-enabling nothing",
          wait_for(lambda: rig.audit().count("why=closed re-enabled=-") > ended, 10),
          rig.audit()[-300:])
    check("an alias already re-enabled is not enabled twice", len(rig.calls()) == count,
          rig.calls()[count:])
    close(c)


def test_repo_already_off(rig: Rig) -> None:
    scenario("ONEUP-0393: a session never switches on a repository it found switched off")
    c = rig.client()
    open_session(c)
    got = run(c, "repo-disable", {"alias": "offrepo"})
    check("disabling an already-off alias runs", got[0] == "ok" and got[2] == "0", got)
    got = run(c, "repo-enable", {"alias": "offrepo"})
    check("but enabling it is Invalid: this session did not switch it off",
          got[0] == "Invalid", got)
    ended = rig.audit().count("why=closed re-enabled=-")
    check("CloseSession is accepted", call(c, SERVICE, "CloseSession") == ("ok", ()))
    check("the session ends re-enabling nothing",
          wait_for(lambda: rig.audit().count("why=closed re-enabled=-") > ended, 5),
          rig.audit()[-300:])
    check("and it is never switched on",
          not any(line.endswith("modifyrepo --enable offrepo") for line in rig.calls()),
          rig.calls()[-3:])
    close(c)


def test_repo_retry(rig: Rig) -> None:
    scenario("ONEUP-0393: a re-enable that fails at a session's end is tried again")
    flag = rig.d / "enable-fails"
    flag.touch()
    try:
        c = rig.client()
        open_session(c)
        run(c, "repo-disable", {"alias": "oss"})
        start_at = len(rig.calls())
        call(c, SERVICE, "CloseSession")
        check("the first re-enable fails and is audited",
              wait_for(lambda: "re-enable failed" in rig.audit(), 5), rig.audit()[-300:])
        check("and is tried again while it keeps failing",
              wait_for(lambda: sum(line.endswith("modifyrepo --enable oss")
                                   for line in rig.calls()[start_at:]) >= 2, 5),
              rig.calls()[start_at:])
    finally:
        flag.unlink(missing_ok=True)
    check("once zypper can, the retry switches it back on",
          wait_for(lambda: "re-enabled on retry" in rig.audit(), 5), rig.audit()[-300:])
    close(c)


def test_stop_with_a_retry_owed(rig: Rig) -> None:
    scenario("ONEUP-0615: a stop does not wait out a re-enable that keeps failing")
    flag = rig.d / "enable-fails"
    flag.touch()
    try:
        c = rig.client()
        open_session(c)
        run(c, "repo-disable", {"alias": "oss"})
        failed = rig.audit().count("re-enable failed")
        call(c, SERVICE, "CloseSession")
        wait_for(lambda: rig.audit().count("re-enable failed") > failed, 5)
        close(c)
        rig.service.send_signal(signal.SIGTERM)
        check("the service exits at once",
              wait_for(lambda: rig.service.poll() is not None, 5), rig.audit()[-300:])
        if rig.service.poll() is None:
            rig.service.kill()
            rig.service.wait()
    finally:
        flag.unlink(missing_ok=True)
    start_at = len(rig.calls())
    rig.start_service()
    check("and its next start switches the source back on",
          wait_for(lambda: any(line.endswith("modifyrepo --enable oss")
                               for line in rig.calls()[start_at:]), 5), rig.calls()[start_at:])


def test_retry_yields_to_live_session(rig: Rig) -> None:
    scenario("ONEUP-0426: a retried re-enable never switches a source on under a live session")
    flag = rig.d / "enable-fails"
    repo = rig.d / "repos.d" / "oss.repo"
    on = repo.read_text()
    flag.touch()
    try:
        c = rig.client()
        open_session(c)
        run(c, "repo-disable", {"alias": "oss"})
        repo.write_text(on.replace("enabled=1", "enabled=0"))   # what a real disable leaves
        failed = rig.audit().count("re-enable failed")
        call(c, SERVICE, "CloseSession")
        check("the session's re-enable fails and waits to be retried",
              wait_for(lambda: rig.audit().count("re-enable failed") > failed, 5),
              rig.audit()[-300:])
        c2 = rig.client()
        open_session(c2)
        got = run(c2, "repo-disable", {"alias": "oss"})
        check("a new session switches the same source off", got[0] == "ok", got)
        start_at = len(rig.calls())
        flag.unlink()                     # a retry would now succeed
        time.sleep(2)                     # four retry intervals
        check("no retry switches it on while that session holds it",
              not any(line.endswith("modifyrepo --enable oss")
                      for line in rig.calls()[start_at:]), rig.calls()[start_at:])
        call(c2, SERVICE, "CloseSession")
        check("the session that holds it switches it on at its end",
              wait_for(lambda: any(line.endswith("modifyrepo --enable oss")
                                   for line in rig.calls()[start_at:]), 5),
              rig.calls()[start_at:])
        close(c)
        close(c2)
    finally:
        flag.unlink(missing_ok=True)
        repo.write_text(on)


def test_retry_gives_up(base: Path) -> None:
    scenario("§4.5: a re-enable that never works is given up on, and the source stays owed")
    # No bus: RETRY_FOR is ten minutes, so the deadline is set in the past here.
    from oneup.service import server
    d = base / "give-up"
    os.environ["ONEUP_SERVICE_STATE_DIR"] = str(d / "state")
    os.environ["ONEUP_SERVICE_RUNTIME_DIR"] = str(d / "run")
    srv = server.Service(None)
    os.environ.pop("ONEUP_SERVICE_STATE_DIR")
    os.environ.pop("ONEUP_SERVICE_RUNTIME_DIR")
    lines: list[str] = []
    real_audit, real_run = server.audit, server.jobs.run_captured
    server.audit = lines.append
    server.jobs.run_captured = lambda _argv: (7, "")
    try:
        srv.retry = [(os.getuid(), "oss", time.monotonic() - 1)]
        srv._retry_reenables()
    finally:
        server.audit, server.jobs.run_captured = real_audit, real_run
    check("past its time the retry stops, and says so",
          not srv.retry and any("re-enable gave up" in line and "alias=oss" in line
                                for line in lines), (srv.retry, lines))
    record = srv.paused_file.read_text() if srv.paused_file.exists() else ""
    check("the source stays on record for the next start to switch on",
          record.split() == ["oss"], record)


def test_second_copy(rig: Rig) -> None:
    scenario("ONEUP-0426: a second copy that cannot own the name leaves the first's jobs alone")
    c = rig.client()
    open_session(c)
    (rig.d / "dup-sleep").write_text("4")
    start(c, "system-download", {"cdn": False})
    time.sleep(0.5)
    files = sorted((rig.d / "run").glob("job-*.out"))
    second = subprocess.run(
        [sys.executable, "-m", "oneup.service"], env=rig.env, cwd=rig.d,
        capture_output=True, text=True, timeout=30, check=False)
    check("the second copy refuses to run", second.returncode == 1, second.stderr)
    check("and the running job's output is still there",
          files and all(path.exists() for path in files), files)
    pull(c)
    close(c)
    (rig.d / "dup-sleep").unlink()


def test_repo_after_crash(rig: Rig) -> None:
    scenario("ONEUP-0406: a source switched off survives the service dying, and comes back on")
    paused = rig.d / "state" / "paused-sources"
    c = rig.client()
    open_session(c)
    got = run(c, "repo-disable", {"alias": "oss"})
    check("disabling a real alias runs", got[0] == "ok" and got[2] == "0", got)
    run(c, "repo-disable", {"alias": "offrepo"})
    check("the record on disk names it",
          paused.exists() and paused.read_text().split() == ["oss"],
          paused.read_text() if paused.exists() else "no record")
    rig.service.kill()                  # no CloseSession, no clean-up: the in-memory list dies
    rig.service.wait()
    close(c)
    start_at = len(rig.calls())
    rig.start_service()
    check("a restarted service switches the recorded source back on",
          wait_for(lambda: any(line.endswith("modifyrepo --enable oss")
                               for line in rig.calls()[start_at:]), 10),
          rig.calls()[start_at:])
    check("but never one it found already off",
          not any(line.endswith("modifyrepo --enable offrepo")
                  for line in rig.calls()[start_at:]), rig.calls()[start_at:])
    check("and the record is gone once nothing is off",
          wait_for(lambda: not paused.exists(), 5), paused.read_text() if paused.exists() else "")


def test_caps(rig: Rig) -> None:
    scenario("INV-9: one session per caller, eight in all, one job in the service")
    first = rig.client()
    check("the first session opens", open_session(first) == ("ok", ()))
    got = open_session(first)
    check("a second from the same caller is Busy", got[0] == "Busy", got)
    others = [rig.client() for _ in range(8)]
    results = [open_session(c)[0] for c in others]
    check("seven more open, and the ninth is Busy", results == ["ok"] * 7 + ["Busy"], results)
    # ONEUP-0426: INV-14 wants a line for every refused session, these two included.
    check("both Busy refusals are audited",
          "reason=busy-own-session" in rig.audit() and "reason=busy-too-many" in rig.audit(),
          rig.audit()[-400:])
    # ONEUP-0625: held, so the commit cannot end before the calls below.
    (rig.d / "dup-hold").touch()
    (rig.d / "done").unlink(missing_ok=True)
    start(first, "system-commit", {"cdn": False})
    got = run(first, "cache-clean", {})
    check("a second Run from the same session is Busy", got[0] == "Busy", got)
    got = run(others[0], "cache-clean", {})
    check("a Run from another session is Busy", got[0] == "Busy", got)
    got = call(others[0], SERVICE, "Stop")
    check("Stop from another session is NoSession", got[0] == "NoSession", got)
    got = call(first, SERVICE, "Stop")
    check("Stop on a commit is NotStoppable (INV-5)", got[0] == "NotStoppable", got)
    (rig.d / "dup-hold").unlink()
    got = pull(first)
    check("the commit finishes with status 0", got[:1] == ("ok",) and got[2] == "0", got)
    for c in [first, *others]:
        close(c)


def test_stop_download(rig: Rig, op: str = "system-download") -> None:
    scenario(f"§4.6: Stop reaches a download ({op}), as SIGTERM, which zypper makes 105")
    c = rig.client()
    open_session(c)
    (rig.d / "dup-sleep").write_text("30")
    start(c, op, {"cdn": False})
    # The mock sets its SIGTERM trap before it prints: a Stop sent sooner kills it (143).
    check("the download is under way",
          wait_for(lambda: b"Retrieving" in read(c, 0)[1][0], 15))
    began = time.monotonic()
    check("Stop is accepted", call(c, SERVICE, "Stop") == ("ok", ()))
    got = pull(c)
    code, text = (got[2], got[1]) if got[0] == "ok" else (got[0], "")
    check("the download ends 105, promptly", code == "105" and time.monotonic() - began < 10,
          (code, round(time.monotonic() - began, 1)))
    check("with zypper's own words relayed", "Trying to exit gracefully" in text, text)
    close(c)
    (rig.d / "dup-sleep").unlink()


def test_lost_bus(base: Path) -> None:
    scenario("ONEUP-0615: a service nothing reaches any more ends, whatever it still holds")
    import threading
    from types import SimpleNamespace

    from oneup.service import server
    os.environ["ONEUP_SERVICE_STATE_DIR"] = str(base / "lost-bus" / "state")
    os.environ["ONEUP_SERVICE_RUNTIME_DIR"] = str(base / "lost-bus" / "run")
    srv = server.Service(SimpleNamespace(
        _rcv_thread=SimpleNamespace(is_alive=lambda: False), send=lambda *_a, **_k: None))
    os.environ.pop("ONEUP_SERVICE_STATE_DIR")
    os.environ.pop("ONEUP_SERVICE_RUNTIME_DIR")
    srv.sessions[":1.1"] = server.Session(owner=":1.1", uid=1, user="t", import_keys=False)
    ended: list[int] = []
    loop = threading.Thread(target=lambda: ended.append(srv.serve()), daemon=True)
    loop.start()
    loop.join(5)
    check("it exits, as a failure", ended == [1], ended)


def test_client_killed(rig: Rig) -> None:
    scenario("INV-5: a commit outlives its caller")
    (rig.d / "dup-sleep").write_text("2")
    (rig.d / "done").unlink(missing_ok=True)
    ended = rig.audit().count("op=system-commit status=0")
    client = subprocess.Popen(  # noqa: S603 — this file, fixed argv
        [sys.executable, __file__, "--client", str(rig.d)], env=rig.env,
        stdout=subprocess.PIPE, text=True)
    line = client.stdout.readline().strip()
    check("the client started a commit", line == "started", line)
    client.kill()
    client.wait()
    check("the commit still finishes after its caller is killed",
          wait_for(lambda: (rig.d / "done").exists(), 15))
    check("and the service records its end",
          wait_for(lambda: rig.audit().count("op=system-commit status=0") > ended, 5),
          rig.audit()[-300:])
    (rig.d / "dup-sleep").unlink()


def test_service_killed(rig: Rig) -> None:
    scenario("INV-5: a commit outlives the service")
    (rig.d / "dup-sleep").write_text("2")
    (rig.d / "done").unlink(missing_ok=True)
    c = rig.client()
    open_session(c)
    start(c, "system-commit", {"cdn": False})
    time.sleep(0.3)
    rig.service.kill()
    rig.service.wait()
    got = pull(c)
    check("the client's next Read fails, which it counts as a failed job", got[0] != "ok", got)
    check("the commit still finishes after the service is killed",
          wait_for(lambda: (rig.d / "done").exists(), 15))
    close(c)
    (rig.d / "dup-sleep").unlink()
    rig.start_service()


def test_audit(rig: Rig) -> None:
    scenario("INV-14: every session and job leaves one audit line")
    mark = len(rig.audit())

    def since() -> list[str]:
        return rig.audit()[mark:].splitlines()

    rig.answers(**{SYSTEM_UPDATE: "dismissed"})
    c = rig.client()
    open_session(c)
    close(c)
    rig.answers()
    c = rig.client()
    open_session(c)
    run(c, "repo-disable", {"alias": "oss"})
    call(c, SERVICE, "CloseSession")
    wait_for(lambda: any("session ended uid=" in line for line in since()), 10)
    close(c)
    lines = since()
    for label, parts in (
            ("a refused session", ("session refused uid=", "reason=dismissed")),
            ("an opened session", ("session opened uid=",)),
            ("a job's start", ("job started uid=", "op=repo-disable args=alias=oss")),
            ("a job's end", ("job ended uid=", "op=repo-disable status=0")),
            ("a session's end", ("session ended uid=", "why=closed re-enabled=oss"))):
        found = [line for line in lines if all(part in line for part in parts)]
        check(f"{label} leaves one line in the journal", len(found) == 1, lines)


def test_sigterm(rig: Rig) -> None:
    scenario("§4.8: on SIGTERM the service refuses new sessions and waits for its job")
    c = rig.client()
    open_session(c)
    bystander = rig.client()
    open_session(bystander)
    (rig.d / "dup-hold").touch()
    (rig.d / "done").unlink(missing_ok=True)
    start(c, "system-commit", {"cdn": False})
    rig.service.send_signal(signal.SIGTERM)
    # The bystander's session going is what shows the service has taken the signal;
    # the job is held, so it cannot end first.
    check("a session with no job ends while the job runs",
          wait_for(lambda: read(bystander, 0)[0] == "NoSession", 10), read(bystander, 0))
    late = rig.client()
    got = open_session(late)
    check("a new session is Busy", got[0] == "Busy", got)
    check("the service is still running while the job runs", rig.service.poll() is None)
    (rig.d / "dup-hold").unlink()
    got = pull(c)
    check("the job's output and status stay readable to the end",
          got[:1] == ("ok",) and got[2] == "0", got)
    check("and then the service exits", wait_for(lambda: rig.service.poll() is not None, 10))
    close(c)
    close(bystander)
    close(late)
    rig.start_service()


@contextlib.contextmanager
def time_limits():
    """The time limits handed to `jeepney`'s blocking connection while this is open:
    the connection's set-up, then each reply's. A reply with no limit is capped at
    30 s for the real call, so it is reported rather than waited on for ever."""
    from jeepney.io import blocking

    limits: list = []
    real_open = blocking.open_dbus_connection
    default = inspect.signature(real_open).parameters["auth_timeout"].default

    def open_and_watch(*args, **kwargs):
        limits.append(kwargs.get("auth_timeout", default))
        conn = real_open(*args, **kwargs)
        real_reply = conn.send_and_get_reply

        def reply(msg, *, timeout=None):
            limits.append(timeout)
            return real_reply(msg, timeout=30 if timeout is None else timeout)

        conn.send_and_get_reply = reply
        return conn

    blocking.open_dbus_connection = open_and_watch
    try:
        yield limits
    finally:
        blocking.open_dbus_connection = real_open


def test_route(rig: Rig) -> None:
    scenario("INV-18: the auto route takes sudo exactly when polkit lacks PackageKit's action")
    from oneup.engine import route
    # The activation file present and the real jeepney, so only the polkit check can
    # choose sudo; the environment points the check at this rig's bus.
    saved = route.ACTIVATION_FILE
    route.ACTIVATION_FILE = str(rig.d / "activation")
    Path(route.ACTIVATION_FILE).touch()
    env = {"ONEUP_SERVICE_BUS": rig.address}
    try:
        for mode, want in (("listed", route.SERVICE), ("unlisted", route.SUDO),
                           ("error", route.SERVICE), ("silent", route.SERVICE)):
            (rig.d / "polkit.actions").write_text(mode)
            with time_limits() as limits:
                got = route.engine_route(env)
            check(f"polkit '{mode}' → {want}", got == want, got)
            if mode == "silent":
                # The limits, not a clock: a busy machine adds seconds of its own.
                check("a silent polkit costs under 4 seconds",
                      len(limits) == 2 and None not in limits and sum(limits) < 4, limits)
    finally:
        route.ACTIVATION_FILE = saved
        (rig.d / "polkit.actions").unlink(missing_ok=True)


def test_end_after_bookkeeping(base: Path) -> None:
    scenario("ONEUP-0387: a Read reports a job's end only once the service has finished it")
    # The child's waiter thread learns the exit first and posts the bookkeeping to the
    # loop. A Read answered in that gap told the engine "done" while the service still
    # held the job, so the engine's next Start met Busy and waited out a poll for nothing.
    # The gap is a thread switch wide and cannot be forced over the bus, so this holds the
    # posted event back and asks the loop's own Read path directly, in this process.
    from types import SimpleNamespace

    from oneup.service import jobs, server
    d = base / "end-order"
    d.mkdir()
    srv = object.__new__(server.Service)
    replies: list[tuple] = []
    srv._reply = lambda _msg, _sig="", body=(): replies.append(body)
    held: list = []
    session = SimpleNamespace(uid=os.getuid(), disabled=[], job=None, told=False)
    job = jobs.Job(op="cache-clean", args={}, argv=["sh", "-c", "exit 3"], merge_stderr=True,
                   runtime_dir=d / "run", session=session, on_end=held.append)
    srv.job = session.job = job
    ended = wait_for(lambda: bool(held), 10)
    check("the child ended and its end was posted", ended)
    check("a Read before the loop ran the end reports no end",
          srv._answer(None, session, 0) is False and not session.told, replies)
    srv._job_ended(job)
    check("a Read after the loop ran the end reports the child's status",
          srv._answer(None, session, 0) is True and replies[-1:] == [(b"", 3)], replies)
    job.discard()


def test_captured_runs_are_bounded(_base: Path) -> None:
    scenario("ONEUP-0424: a captured run that never answers is ended")
    from oneup.service import jobs

    # ONEUP-0424: the service's own captured runs sit on its only loop, and had no
    # bound: one hung zypper there stopped every Read and reply with it.
    captured_seconds = jobs.CAPTURED_SECONDS
    jobs.CAPTURED_SECONDS = 0.5
    try:
        began = time.monotonic()
        rc, _ = jobs.run_captured(["sleep", "5"])
        took = time.monotonic() - began
    finally:
        jobs.CAPTURED_SECONDS = captured_seconds
    check("a captured run that never answers is ended, and reads as a failure",
          rc != 0 and took < 3, (rc, round(took, 1)))


def test_can_update_cap_and_idle(base: Path) -> None:
    scenario("ONEUP-0424/0433: CanUpdate checks are capped, and keep the service up")
    from types import SimpleNamespace

    from oneup.service import server
    d = base / "can-update"
    d.mkdir()

    # ONEUP-0424: CanUpdate started a thread per call and counted none of them.
    import threading
    cap = server.MAX_CHECKS
    gate = threading.Event()
    real_check = server.polkit.check
    server.polkit.check = lambda *_a, **_k: (gate.wait(5), server.polkit.YES)[1]
    errors: list[str] = []
    answers: list[tuple] = []
    os.environ["ONEUP_SERVICE_STATE_DIR"] = str(d / "state")
    os.environ["ONEUP_SERVICE_RUNTIME_DIR"] = str(d / "run")
    srv = server.Service(None)
    os.environ.pop("ONEUP_SERVICE_STATE_DIR")
    os.environ.pop("ONEUP_SERVICE_RUNTIME_DIR")
    srv._error = lambda _msg, name, _text: errors.append(name)
    srv._reply = lambda _msg, _sig="", body=(): answers.append(body)

    def answered(count: int) -> bool:
        """Run the results the checks posted, as the loop would; are `count` in?"""
        while not srv.events.empty():
            srv.events.get()()
        return len(answers) >= count

    asking = SimpleNamespace(header=SimpleNamespace(fields={}))
    try:
        for _ in range(cap + 1):
            srv._can_update(asking)
        busy = list(errors)
        gate.set()
        wait_for(lambda: answered(cap), 10)
        check("past the cap, CanUpdate answers Busy instead of starting another thread",
              len(busy) == 1 and busy[0].endswith("Busy") and len(answers) == cap,
              (busy, len(answers)))
        srv._can_update(asking)                       # the slots came back with the answers
        check("once those are answered, the next CanUpdate is answered too",
              wait_for(lambda: answered(cap + 1), 10) and len(errors) == 1,
              (errors, len(answers)))

        # ONEUP-0433: a CanUpdate still with polkit did not count as busy, so a service
        # past its idle time exited with that caller's answer still owed.
        gate.clear()
        srv.idle_seconds = 0
        loop = threading.Thread(target=srv.serve, daemon=True)
        srv._can_update(asking)
        loop.start()
        time.sleep(0.5)
        waited = loop.is_alive()
        gate.set()
        loop.join(10)
        check("the service stays up while a CanUpdate is with polkit", waited)
        check("and exits idle once that caller has its answer",
              not loop.is_alive() and len(answers) == cap + 2, len(answers))
    finally:
        gate.set()
        server.polkit.check = real_check


def test_failed_starts(base: Path) -> None:
    scenario("ONEUP-0495: a start that fails leaves nothing half set, and a refusal is audited")
    # No bus: a thread that cannot start is forced here by replacing the class.
    import threading

    from oneup.service import jobs, server
    d = base / "failed-starts"
    (d / "repos.d").mkdir(parents=True)
    os.environ["ONEUP_SERVICE_STATE_DIR"] = str(d / "state")
    os.environ["ONEUP_SERVICE_RUNTIME_DIR"] = str(d / "run")
    srv = server.Service(None)
    os.environ.pop("ONEUP_SERVICE_STATE_DIR")
    os.environ.pop("ONEUP_SERVICE_RUNTIME_DIR")
    lines: list[str] = []
    errors: list[str] = []
    saves: list[int] = []
    srv._error = lambda _msg, name, _text: errors.append(name.rsplit(".", 1)[-1])
    srv._reply = lambda *_a, **_k: errors.append("replied")
    srv._save_paused = lambda: saves.append(1)
    real_audit, real_thread, real_popen = server.audit, threading.Thread, subprocess.Popen
    server.audit = lines.append

    class NoThread(real_thread):
        def start(self):
            raise RuntimeError("can't start new thread")

    spawned: list = []

    def message(member: str, signature: str = "", body: tuple = ()):
        msg = new_method_call(SERVICE, member, signature or None, body)
        msg.header.fields[HeaderFields.sender] = ":1.7"
        return msg

    try:
        srv._message(message("OpenSession", "a{sv}", ({"bogus": ("b", True)},)))
        check("a session refused for its options is audited (INV-14)",
              errors == ["Invalid"] and any("session refused" in ln for ln in lines),
              (errors, lines))
        threading.Thread = NoThread
        errors.clear()
        srv._message(message("OpenSession", "a{sv}", ({},)))
        check("an OpenSession with no thread to check it is refused, and may be tried again",
              errors == ["Busy"] and not srv.checking, (errors, srv.checking))
        errors.clear()
        srv._message(message("CanUpdate"))
        free = server._CHECK_SLOTS.acquire(blocking=False)
        if free:
            server._CHECK_SLOTS.release()
        check("so is a CanUpdate, and the service is not left waiting for its answer",
              errors == ["Busy"] and srv.answering == 0 and free, (errors, srv.answering))
        srv.sessions[":1.7"] = server.Session(":1.7", os.getuid(), "me", False)
        jobs.subprocess.Popen = lambda *a, **k: (spawned.append(a), real_popen(["true"]))[1]
        errors.clear()
        srv._message(message("Run", "sa{sv}b", ("cache-clean", {}, True)))
        check("a job with no thread to wait on it never starts its child",
              errors == ["Invalid"] and not spawned and srv.job is None
              and not list((d / "run").glob("job-*")), (errors, spawned))
        threading.Thread = real_thread

        def no_child(*_a, **_k):
            raise OSError(2, "No such file or directory")

        jobs.subprocess.Popen = no_child
        errors.clear()
        srv._message(message("Run", "sa{sv}b", ("cache-clean", {}, True)))
        check("a failed start that disabled no source leaves the paused record alone",
              errors == ["Invalid"] and not saves, (errors, saves))
    finally:
        threading.Thread, jobs.subprocess.Popen = real_thread, real_popen
        server.audit = real_audit


def test_late_call(base: Path) -> None:
    scenario("ONEUP-0447: a call that arrives as the service exits idle is answered")
    # A call the bus routes here just before the name is released sits in the queue,
    # and an exit then leaves its caller waiting out its own time limit. The moment
    # cannot be forced over a real bus, so the fake router below queues one call in
    # answer to ReleaseName, as the bus would, and grants the name back on request.
    import threading
    from types import SimpleNamespace

    from oneup.service import server
    d = base / "late-call"
    os.environ["ONEUP_SERVICE_STATE_DIR"] = str(d / "state")
    os.environ["ONEUP_SERVICE_RUNTIME_DIR"] = str(d / "run")
    asked: list[str] = []
    sent: list = []
    late = new_method_call(DBusAddress(server.OBJECT_PATH, bus_name=server.BUS_NAME,
                                       interface="org.freedesktop.DBus.Introspectable"),
                           "Introspect")
    late.header.serial = 7

    class Router:
        def send_and_get_reply(self, msg, timeout=None):
            member = msg.header.fields[HeaderFields.member]
            asked.append(member)
            if member == "ReleaseName" and asked.count("ReleaseName") == 1:
                srv.events.put(late)
            granted = server._PRIMARY_OWNER if member == "RequestName" else 1
            return SimpleNamespace(header=SimpleNamespace(
                message_type=MessageType.method_return), body=(granted,))

        def send(self, msg):
            sent.append(msg)

    srv = server.Service(Router())
    os.environ.pop("ONEUP_SERVICE_STATE_DIR")
    os.environ.pop("ONEUP_SERVICE_RUNTIME_DIR")
    srv.idle_seconds = 0
    loop = threading.Thread(target=srv.serve, daemon=True)
    loop.start()
    loop.join(10)
    answered = [m for m in sent if m.header.message_type == MessageType.method_return
                and m.header.fields.get(HeaderFields.reply_serial) == 7]
    check("the late call is answered", len(answered) == 1, (asked, len(sent)))
    check("the service took its name back, then exited once idle again",
          not loop.is_alive() and asked == ["ReleaseName", "RequestName", "ReleaseName"],
          asked)


def test_idle(base: Path) -> None:
    scenario("INV-15: with no session and no job, the service exits")
    d = base / "idle"
    d.mkdir()
    write_mocks(d)
    # Short, to keep the suite quick, but long enough to open the session before the
    # service's first idle exit on a busy machine (ONEUP-0625); the sleep runs past it.
    rig = Rig(d, idle="4")
    try:
        c = rig.client()
        got = open_session(c)
        check("the session opens before the first idle exit", got == ("ok", ()), got)
        time.sleep(5)
        check("a session keeps it running past the idle period", rig.service.poll() is None)
        call(c, SERVICE, "CloseSession")
        close(c)
        check("it exits once idle", wait_for(lambda: rig.service.poll() is not None, 12))
        check("and says so", "idle; exiting" in rig.audit())
    finally:
        rig.stop()


def client_mode(d: Path) -> int:
    """The INV-5 caller: open a session, start a commit, then wait to be killed."""
    router = DBusRouter(open_dbus_connection(bus=os.environ["ONEUP_SERVICE_BUS"]))
    open_session(router)
    start(router, "system-commit", {"cdn": False})
    print("started", flush=True)
    time.sleep(600)
    return 0


def serve_mode(d: Path) -> int:
    """For tests/run-tests.sh: serve until SIGTERM, then tear everything down."""
    rig = Rig(d)
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(1))
    (d / "serve.ready").touch()
    try:
        while not stopping:
            time.sleep(0.1)
    finally:
        rig.stop()
    return 0


def test_bounds(base: Path) -> None:
    """ONEUP-0399: no call to or from the service may wait for ever. A fake router
    records each call's timeout and then times out, as a wedged peer would."""
    scenario("ONEUP-0399: polkit and the service's Read and Run are bounded")
    from oneup.engine import service_client
    from oneup.service import polkit

    class _Wedged:
        def __init__(self):
            self.timeouts = []
            self.asked = []
            self.sent = []

        def send_and_get_reply(self, msg, timeout=None):
            self.asked.append(msg)
            self.timeouts.append(timeout)
            raise TimeoutError("no reply")

        def send(self, msg):
            self.sent.append(msg)

    fake = _Wedged()
    for interactive in (False, True):
        answer = polkit.check(fake, ":1.1", SYSTEM_UPDATE, interactive=interactive)
        check(f"a polkit check that never answers refuses (interactive={interactive})",
              answer == polkit.DENIED, answer)
    check("both polkit checks carry a time limit, the prompt's the longer",
          len(fake.timeouts) == 2 and None not in fake.timeouts
          and fake.timeouts[0] < fake.timeouts[1], fake.timeouts)
    # ONEUP-0426: a prompt that ran out left polkit's password box on screen.
    cancels = [m.body for m in fake.sent
               if m.header.fields.get(HeaderFields.member) == "CancelCheckAuthorization"]
    # ONEUP-0626: by the id its own check was asked under, the check's last argument.
    named = [m.body[-1] for m in fake.asked]
    check("a timed-out check takes its password box down, by its own id",
          len(named) == 2 and all(named) and [body[0] for body in cancels] == named,
          (cancels, named))

    fake = _Wedged()
    saved = service_client._router
    service_client._router = lambda: fake
    try:
        try:
            service_client.run("cache-clean", {}, merge_stderr=False)
            ran = "returned"
        except service_client.Unreachable:
            ran = "unreachable"
        status = service_client.Job().wait()
    finally:
        service_client._router = saved
    check("a Run that never answers is Unreachable, not a hang", ran == "unreachable", ran)
    check("a Read that never answers ends the job as failed", status == 1, status)
    check("Run and Read carry their time limits",
          len(fake.timeouts) == 2 and None not in fake.timeouts, fake.timeouts)


def test_bad_replies(base: Path) -> None:
    scenario("ONEUP-0426: a malformed uid reply or paused record costs only itself")
    from oneup.service import polkit

    class _Odd:
        def send_and_get_reply(self, _msg, timeout=None):
            return types.SimpleNamespace(
                header=types.SimpleNamespace(message_type=MessageType.method_return),
                body=("not-a-number",))

    try:
        uid = polkit.caller_uid(_Odd(), ":1.1")
    except Exception as exc:  # noqa: BLE001 — the escape is the failure
        uid = repr(exc)
    check("a malformed uid reply refuses the caller, not the check thread (ONEUP-0426)",
          uid is None, uid)

    from oneup.service import server
    srv = object.__new__(server.Service)
    srv.paused_file = base / "paused-garbled"
    srv.paused_file.write_bytes(b"oss\n\xff\xfe\n")
    # Only a source some repository file defines is restored, so one defines `oss`.
    defined = base / "garbled.repos.d"
    defined.mkdir()
    (defined / "oss.repo").write_text("[oss]\nenabled=0\n")
    saved, server.repos.REPOS_DIR = server.repos.REPOS_DIR, defined
    try:
        kept = srv._read_paused()
    except Exception as exc:  # noqa: BLE001 — the escape is the failure
        kept = repr(exc)
    finally:
        server.repos.REPOS_DIR = saved
    check("a record with a line that does not decode still gives up its good line, not a "
          "crash on every start (ONEUP-0426, ONEUP-0626)", kept == {"oss"}, kept)


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="oneup-servicetest-"))
    try:
        d = base / "main"
        d.mkdir()
        write_mocks(d)
        rig = Rig(d)
        try:
            # One rig, so the order matters: `test_audit` reads journal lines the earlier
            # scenarios left, `test_sigterm` restarts the service, and a scenario
            # inherits whatever an earlier one left on the rig.
            for test in (test_polkit, test_import_keys, test_validation, test_relay,
                         test_read, test_orphans, test_service_restart,
                         test_repo_restore, test_repo_already_off,
                         test_repo_retry, test_stop_with_a_retry_owed,
                         test_retry_yields_to_live_session,
                         test_repo_after_crash, test_second_copy, test_caps,
                         test_stop_download,
                         lambda rig: test_stop_download(rig, "system-download-held"),
                         test_client_killed, test_service_killed, test_sigterm, test_audit,
                         test_route):
                test(rig)
        finally:
            rig.stop()
        test_retry_gives_up(base)
        test_end_after_bookkeeping(base)
        test_captured_runs_are_bounded(base)
        test_can_update_cap_and_idle(base)
        test_failed_starts(base)
        test_late_call(base)
        test_lost_bus(base)
        test_idle(base)
        test_bounds(base)
        test_bad_replies(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print()
    print("======================================")
    print(f"  {harness.tally()}")
    print("======================================")
    return 1 if harness.FAIL else 0


if __name__ == "__main__":
    if DBusAddress is None or shutil.which("dbus-daemon") is None:
        print("SKIP: service-test needs dbus-daemon and the jeepney module")
        sys.exit(77)
    if len(sys.argv) == 3 and sys.argv[1] in ("--fake-polkit", "--client", "--serve"):
        mode = {"--fake-polkit": fake_polkit, "--client": client_mode,
                "--serve": serve_mode}[sys.argv[1]]
        sys.exit(mode(Path(sys.argv[2])))
    code = 1
    try:
        code = main()
    except Exception:  # noqa: BLE001 — any crash; reported, then exits 1
        traceback.print_exc()
        print(f"  ABORTED after {harness.PASS + harness.FAIL} checks — {harness.tally()}")
    sys.exit(code)
