"""Run with: python3 -m unittest tests.test_loop_windows

The loop's lock, signals and agent stops on Windows (#480), and its files and guard under Windows' defaults
(#482). The patched tests run everywhere: each answers loop.on_windows itself and stands in for what Windows
has. The real-Windows tests at the end skip elsewhere.
"""
import ast
import builtins
import contextlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import hooks  # noqa: E402 (needs scripts/ on the path first)
import loop  # noqa: E402

STILL_ACTIVE, ACCESS_DENIED, INVALID_PARAMETER = 259, 5, 87


class Kernel32:
    """A stand-in for ctypes.windll.kernel32: OpenProcess hands out handle, or 0 with error."""

    def __init__(self, exit_code=STILL_ACTIVE, handle=7, error=0):
        self.exit_code, self.handle, self.error = exit_code, handle, error
        self.calls = []

    def OpenProcess(self, access, inherit, pid):
        self.calls.append(("OpenProcess", access, inherit, pid))
        return self.handle

    def GetLastError(self):
        self.calls.append(("GetLastError",))
        return self.error

    def GetExitCodeProcess(self, handle, ref):
        self.calls.append(("GetExitCodeProcess", handle))
        ref._obj.value = self.exit_code  # ref is ctypes.byref(c_ulong): _obj is the c_ulong
        return 1

    def CloseHandle(self, handle):
        self.calls.append(("CloseHandle", handle))
        return 1


class Msvcrt:
    """A stand-in for msvcrt: one lock per file, which a different handle can't take while it's held."""
    LK_UNLCK, LK_NBLCK = 0, 2

    def __init__(self):
        self.calls = []  # (fileno, mode, bytes, offset, whether the file was open)
        self.held = {}  # (st_dev, st_ino) -> the fileno that holds it

    def locking(self, fileno, mode, nbytes):
        offset = os.lseek(fileno, 0, os.SEEK_CUR)
        try:
            os.fstat(fileno)
            still_open = True
        except OSError:
            still_open = False
        self.calls.append((fileno, mode, nbytes, offset, still_open))
        stat = os.fstat(fileno)
        key = (stat.st_dev, stat.st_ino)
        if mode == self.LK_NBLCK:
            if key in self.held and self.held[key] != fileno:
                raise OSError(36, "Resource deadlock avoided")
            self.held[key] = fileno
        elif mode == self.LK_UNLCK:
            self.held.pop(key, None)


class Fcntl:
    """A stand-in for fcntl that grants every lock."""
    LOCK_EX, LOCK_NB = 2, 4

    def __init__(self):
        self.calls = []

    def flock(self, handle, flags):
        self.calls.append(flags)


def imports():
    """A patch on builtins.__import__ that records each name imported, and the list it records into."""
    real = builtins.__import__
    names = []

    def record(name, *args, **kwargs):
        names.append(name)
        return real(name, *args, **kwargs)

    return mock.patch.object(builtins, "__import__", side_effect=record), names


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def loop(self, **cfg):
        return loop.Loop(self.root, dict(loop.DEFAULTS, **cfg))


class Lock(Folder):
    """take_lock reads the pid in .loop/lock and asks pid_alive whether it still runs."""

    def take(self, k32, windows=True):
        lp = self.loop()
        (lp.dir / "lock").write_text("4242", encoding="utf-8")
        with mock.patch.object(loop, "on_windows", return_value=windows), \
                mock.patch.object(loop, "kernel32", return_value=k32), \
                mock.patch.object(os, "kill") as kill:
            took = lp.take_lock()
        held = (lp.dir / "lock").read_text(encoding="utf-8")
        if took:
            lp.release_lock()
        return took, held, kill

    def test_a_live_pid_on_windows_keeps_the_lock_and_never_calls_os_kill(self):
        k32 = Kernel32(exit_code=STILL_ACTIVE)
        took, held, kill = self.take(k32)
        self.assertFalse(took)
        self.assertEqual(held, "4242")
        self.assertEqual(kill.call_count, 0)
        self.assertIn(("OpenProcess", 0x1000, False, 4242), k32.calls)
        self.assertIn(("CloseHandle", 7), k32.calls)

    def test_a_dead_pid_on_windows_is_replaced_by_ours(self):
        for name, k32 in (("exited", Kernel32(exit_code=0)),
                          ("gone", Kernel32(handle=0, error=INVALID_PARAMETER))):
            with self.subTest(name):
                took, held, kill = self.take(k32)
                self.assertTrue(took)
                self.assertEqual(held, str(os.getpid()))
                self.assertEqual(kill.call_count, 0)

    def test_an_exited_pid_still_closes_its_handle(self):
        k32 = Kernel32(exit_code=0)
        self.take(k32)
        self.assertIn(("CloseHandle", 7), k32.calls)

    def test_access_denied_on_windows_counts_as_alive(self):
        took, held, kill = self.take(Kernel32(handle=0, error=ACCESS_DENIED))
        self.assertFalse(took)
        self.assertEqual(held, "4242")
        self.assertEqual(kill.call_count, 0)

    def test_on_posix_it_asks_os_kill_and_never_touches_kernel32(self):
        k32 = Kernel32()
        took, held, kill = self.take(k32, windows=False)
        kill.assert_called_once_with(4242, 0)
        self.assertEqual(k32.calls, [])

    def test_on_posix_another_users_process_keeps_the_lock(self):
        k32 = Kernel32()
        lp = self.loop()
        (lp.dir / "lock").write_text("4242", encoding="utf-8")
        with mock.patch.object(loop, "on_windows", return_value=False), \
                mock.patch.object(loop, "kernel32", return_value=k32), \
                mock.patch.object(os, "kill", side_effect=PermissionError()) as kill:
            self.assertFalse(lp.take_lock())
        kill.assert_called_once_with(4242, 0)
        self.assertEqual((lp.dir / "lock").read_text(encoding="utf-8"), "4242")
        self.assertEqual(k32.calls, [])

    def test_on_posix_a_gone_process_is_replaced(self):
        lp = self.loop()
        (lp.dir / "lock").write_text("4242", encoding="utf-8")
        with mock.patch.object(loop, "on_windows", return_value=False), \
                mock.patch.object(os, "kill", side_effect=ProcessLookupError()):
            self.assertTrue(lp.take_lock())
        self.assertEqual((lp.dir / "lock").read_text(encoding="utf-8"), str(os.getpid()))
        lp.release_lock()

    def killed(self):
        """A folder another process took and was killed in, as in a power cut. Returns that process's pid."""
        code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import loop; from pathlib import Path\n"
                "lp = loop.Loop(Path(sys.argv[2]), dict(loop.DEFAULTS)); print(lp.take_lock(), flush=True); time.sleep(60)")
        proc = subprocess.Popen([sys.executable, "-c", code, str(Path(loop.__file__).parent), str(self.root)],
                                stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(), "True")
            lp = self.loop()
            self.assertEqual(loop.loop_holding(lp.dir), proc.pid)
            self.assertFalse(lp.take_lock())  # it's running
        finally:
            proc.kill()
            proc.communicate()
        return proc.pid

    def test_a_killed_loops_pid_that_another_process_has_now_doesnt_keep_the_lock(self):
        pid = self.killed()
        lp = self.loop()
        self.assertEqual((lp.dir / "lock").read_text(encoding="utf-8"), str(pid))
        with mock.patch.object(loop, "pid_alive", return_value=True):
            self.assertIsNone(loop.loop_holding(lp.dir))
            self.assertTrue(lp.take_lock())
            self.assertEqual(loop.loop_holding(lp.dir), os.getpid())
            self.assertFalse(self.loop().take_lock())
        lp.release_lock()
        self.assertFalse((lp.dir / "lock").exists())
        self.assertTrue(self.loop_taken_and_released())

    def loop_taken_and_released(self):
        lp = self.loop()
        took = lp.take_lock()
        lp.release_lock()
        return took

    def test_a_loop_from_before_the_guard_still_keeps_the_lock(self):
        self.killed()
        lp = self.loop()
        (lp.dir / "lock").write_text(str(os.getpid()), encoding="utf-8")  # an older version's, running now
        self.assertEqual(loop.loop_holding(lp.dir), os.getpid())
        self.assertFalse(lp.take_lock())
        self.assertEqual((lp.dir / "lock").read_text(encoding="utf-8"), str(os.getpid()))

    def test_with_no_file_locks_the_pid_alone_decides(self):
        lp = self.loop()
        with mock.patch.object(loop.FileLock, "acquire", side_effect=ImportError):
            self.assertTrue(lp.take_lock())
            self.assertFalse(self.loop().take_lock())
            (lp.dir / "lock.guard").write_text("", encoding="utf-8")
            self.assertEqual(loop.loop_holding(lp.dir), os.getpid())
            lp.release_lock()
            self.assertIsNone(loop.loop_holding(lp.dir))

    def test_a_look_at_the_lock_never_turns_a_starting_loop_away(self):
        lp = self.loop()
        looking = loop.FileLock(lp.dir / "lock.guard")
        self.assertTrue(looking.acquire())
        with mock.patch.object(loop.time, "sleep", side_effect=lambda seconds: looking.release()):
            self.assertTrue(lp.take_lock())
        lp.release_lock()


class AgentStart(Folder):
    """stream starts an agent apart from the loop's terminal: its own process group or session."""

    def options(self, windows):
        seen = []

        real = subprocess.Popen

        def popen(*args, **kwargs):
            # The loop's own reads: git's of .gitmodules, before the agent (#843), and, off Windows, ps's of the
            # agent's start time for its record (note_agent()).
            if Path(args[0][0]).name in ("git", "ps"):
                return real(*args, **kwargs)
            seen.append(kwargs)
            raise FileNotFoundError()  # stream returns 127 at once, with nothing to stop

        lp = self.loop()
        with mock.patch.object(loop, "on_windows", return_value=windows), \
                mock.patch.object(loop.subprocess, "Popen", side_effect=popen):
            code, _ = lp.stream(["agent-stand-in"], self.root, "prompt", self.root / "agent.log", "agent")
        self.assertEqual(code, 127)
        self.assertEqual(len(seen), 1)
        return seen[0]

    def test_on_windows_an_agent_gets_a_process_group_of_its_own(self):
        kwargs = self.options(True)
        self.assertEqual(kwargs.get("creationflags"), 0x200)
        self.assertNotIn("start_new_session", kwargs)

    def test_on_posix_an_agent_gets_a_session_of_its_own(self):
        kwargs = self.options(False)
        self.assertIs(kwargs.get("start_new_session"), True)
        self.assertNotIn("creationflags", kwargs)


class KillTree(unittest.TestCase):
    def test_on_windows_taskkill_ends_the_tree_and_killpg_is_never_called(self):
        proc = types.SimpleNamespace(pid=4242)
        with mock.patch.object(loop, "on_windows", return_value=True), \
                mock.patch.object(loop.subprocess, "run") as run, \
                mock.patch.object(loop.os, "killpg", create=True) as killpg:
            loop.kill_tree(proc)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ["taskkill", "/T", "/F", "/PID", "4242"])
        self.assertEqual(run.call_args.kwargs.get("check"), False)
        self.assertEqual(killpg.call_count, 0)

    def test_on_posix_killpg_ends_the_group_and_taskkill_never_runs(self):
        proc = types.SimpleNamespace(pid=4242)
        # create=True for both: Windows has no os.killpg and no signal.SIGKILL.
        with mock.patch.object(loop, "on_windows", return_value=False), \
                mock.patch.object(loop.subprocess, "run") as run, \
                mock.patch.object(loop.os, "killpg", create=True) as killpg, \
                mock.patch.object(loop.signal, "SIGKILL", 9, create=True):
            loop.kill_tree(proc)
        killpg.assert_called_once_with(4242, 9)
        self.assertEqual(run.call_count, 0)


class LeftAgents(Folder):
    """A loop killed outright leaves an agent end_left_agents() can't confirm on Windows, so none is recorded."""

    def test_on_windows_no_agent_is_recorded_and_ps_never_runs(self):
        lp = self.loop()
        with mock.patch.object(loop, "on_windows", return_value=True), \
                mock.patch.object(loop, "process_seen") as seen:
            self.assertIsNone(lp.note_agent(types.SimpleNamespace(pid=4242), "agent", 12, self.root))
        seen.assert_not_called()
        self.assertEqual(sorted(lp.dir.glob("agent-*.json")), [])


class StopSites(Folder):
    """Both places the loop ends an agent go through kill_tree, with that agent alone."""

    def test_a_timeout_in_stream_kills_that_agent_tree(self):
        started = []
        real = subprocess.Popen

        def popen(*args, **kwargs):
            # The loop's own reads: git's of .gitmodules, before the agent (#843), and, off Windows, ps's of the
            # agent's start time for its record (note_agent()).
            if Path(args[0][0]).name in ("git", "ps"):
                return real(*args, **kwargs)
            started.append(real(*args, **kwargs))
            return started[-1]

        lp = self.loop(agent_timeout=0.2)
        cmd = [sys.executable, "-c", "import time; time.sleep(30)"]
        with mock.patch.object(loop.subprocess, "Popen", side_effect=popen), \
                mock.patch.object(loop, "kill_tree", side_effect=lambda proc: proc.kill()) as kill:
            began = time.time()
            code, _ = lp.stream(cmd, self.root, "", self.root / "agent.log", "agent")
        self.assertLess(time.time() - began, 20)
        self.assertEqual(code, 124)
        self.assertEqual(len(started), 1)
        kill.assert_called_once_with(started[0])

    def test_an_interrupt_in_work_kills_each_running_agent(self):
        lp = self.loop()
        agent = mock.Mock(pid=4242)  # hashable, unlike a SimpleNamespace: self.agents is a set
        lp.agents.add(agent)
        with mock.patch.object(loop.Loop, "stopped", side_effect=KeyboardInterrupt), \
                mock.patch.object(loop, "kill_tree") as kill, \
                mock.patch.object(loop.Loop, "log"):
            with self.assertRaises(KeyboardInterrupt):
                lp.work(False, None, False)
        kill.assert_called_once_with(agent)
        self.assertTrue(lp.interrupted.is_set())


class Signals(unittest.TestCase):
    def test_a_system_without_sighup_catches_sigterm_alone(self):
        stand_in = types.SimpleNamespace(SIGTERM=15, signal=mock.Mock(return_value="before"))
        handler = object()
        with mock.patch.object(loop, "signal", stand_in):
            caught = loop.catch_signals(handler)
        stand_in.signal.assert_called_once_with(15, handler)
        self.assertEqual(caught, {15: "before"})


class MsvcrtLock(Folder):
    """Where there's no fcntl, FileLock takes msvcrt's lock on the file's first byte."""

    def setUp(self):
        super().setUp()
        self.msvcrt = Msvcrt()
        self.handles = []

        def opened(*args, **kwargs):
            self.handles.append(open(*args, **kwargs))
            return self.handles[-1]

        for patch in (mock.patch.dict(sys.modules, {"fcntl": None, "msvcrt": self.msvcrt}),
                      mock.patch.object(loop, "open", create=True, side_effect=opened)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_first_lock_holds_and_a_second_is_refused_and_closes_its_file(self):
        path = self.root / ".loop" / "review-pr-7.lock"
        first, second = loop.FileLock(path), loop.FileLock(path)
        self.assertTrue(first.acquire())
        fileno, mode, nbytes, offset, _ = self.msvcrt.calls[0]
        self.assertEqual((fileno, mode, nbytes, offset), (self.handles[0].fileno(), Msvcrt.LK_NBLCK, 1, 0))
        self.assertFalse(second.acquire())
        self.assertEqual(self.msvcrt.calls[1][1:4], (Msvcrt.LK_NBLCK, 1, 0))
        self.assertTrue(self.handles[1].closed)
        self.assertIsNone(second.handle)
        first.release()

    def test_release_unlocks_before_it_closes_the_file(self):
        lock = loop.FileLock(self.root / "x.lock")
        self.assertTrue(lock.acquire())
        fileno = self.handles[0].fileno()
        lock.release()
        self.assertEqual(self.msvcrt.calls[-1], (fileno, Msvcrt.LK_UNLCK, 1, 0, True))
        self.assertTrue(self.handles[0].closed)
        self.assertIsNone(lock.handle)

    def test_once_released_another_can_take_it(self):
        path = self.root / "x.lock"
        with loop.FileLock(path) as held:
            self.assertTrue(held)
        with loop.FileLock(path) as held:
            self.assertTrue(held)


class FileLocks(unittest.TestCase):
    def test_msvcrt_alone_is_a_file_lock(self):
        with mock.patch.dict(sys.modules, {"fcntl": None, "msvcrt": Msvcrt()}):
            self.assertTrue(loop.file_locks())

    def test_neither_is_no_file_lock(self):
        with mock.patch.dict(sys.modules, {"fcntl": None, "msvcrt": None}):
            self.assertFalse(loop.file_locks())

    def test_the_fcntl_path_never_imports_msvcrt(self):
        fcntl = Fcntl()
        patch, names = imports()
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(sys.modules, {"fcntl": fcntl, "msvcrt": None}), patch:
                self.assertTrue(loop.file_locks())
                lock = loop.FileLock(Path(tmp) / "x.lock")
                self.assertTrue(lock.acquire())
                lock.release()
        self.assertEqual(fcntl.calls, [Fcntl.LOCK_EX | Fcntl.LOCK_NB])
        self.assertIn("fcntl", names)
        self.assertNotIn("msvcrt", names)


BINARY_MODE = re.compile(r"^[rwxat+]*b[rwxat+]*$")


OS_OPEN = ast.dump(ast.parse("os.open").body[0].value)


def missing_encoding(source):
    """The line of each open, read_text or write_text call in source that doesn't pass encoding="utf-8".
    An open in a binary mode can't take one, so it's left out, and so is os.open, which gives a descriptor."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
        if name not in ("open", "read_text", "write_text") or ast.dump(func) == OS_OPEN:
            continue
        if name == "open":
            given = node.args[1:] if isinstance(func, ast.Name) else node.args
            modes = list(given) + [kw.value for kw in node.keywords if kw.arg == "mode"]
            if any(isinstance(m, ast.Constant) and isinstance(m.value, str) and BINARY_MODE.match(m.value)
                   for m in modes):
                continue
        encoding = next((kw.value for kw in node.keywords if kw.arg == "encoding"), None)
        if not (isinstance(encoding, ast.Constant) and encoding.value == "utf-8"):
            found.append(node.lineno)
    return sorted(found)


class Encodings(unittest.TestCase):
    """Windows' default encoding isn't UTF-8, so every text file the loop opens names it."""

    def test_every_text_file_call_in_loop_py_names_utf_8(self):
        source = (SCRIPTS / "loop.py").read_text(encoding="utf-8")
        self.assertEqual(missing_encoding(source), [], "scripts/loop.py lines without encoding=\"utf-8\"")

    def test_the_check_reports_a_text_call_without_it_and_skips_a_binary_open(self):
        self.assertEqual(missing_encoding('open(p, "w")\n'), [1])
        self.assertEqual(missing_encoding('p.read_text()\nq.write_text("x")\n'), [1, 2])
        self.assertEqual(missing_encoding('open(p, "rb")\nopen(p, mode="wb")\n'), [])
        self.assertEqual(missing_encoding('open(p, "a", encoding="utf-8")\np.read_text(encoding="utf-8")\n'), [])
        self.assertEqual(missing_encoding('p.read_text(encoding="latin-1")\n'), [1])
        self.assertEqual(missing_encoding('open(os.open(p, flags), "rb")\nopen(os.open(p, flags))\n'), [2])


def pipes_without_encoding(source):
    """The line of each subprocess.run or Popen call in source that decodes text (text=True) without
    encoding="utf-8"."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("run", "Popen", "check_output")
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess"):
            continue
        given = {kw.arg: kw.value for kw in node.keywords}
        text = given.get("text")
        if not (isinstance(text, ast.Constant) and text.value is True):
            continue
        encoding = given.get("encoding")
        if not (isinstance(encoding, ast.Constant) and encoding.value == "utf-8"):
            found.append(node.lineno)
    return sorted(found)


class PipeEncodings(unittest.TestCase):
    """What git, gh and the agents print is UTF-8, and so is the prompt an agent reads: Windows' default
    code page would turn a character outside it into ? or worse."""

    def test_every_text_pipe_in_loop_py_names_utf_8(self):
        source = (SCRIPTS / "loop.py").read_text(encoding="utf-8")
        self.assertEqual(pipes_without_encoding(source), [], "scripts/loop.py lines decoding a pipe without utf-8")

    def test_the_check_reports_a_text_pipe_without_it_and_skips_bytes(self):
        self.assertEqual(pipes_without_encoding('subprocess.run(c, text=True)\n'), [1])
        self.assertEqual(pipes_without_encoding('subprocess.Popen(c, text=True, errors="replace")\n'), [1])
        self.assertEqual(pipes_without_encoding('subprocess.run(c, text=True, encoding="utf-8")\n'), [])
        self.assertEqual(pipes_without_encoding('subprocess.run(c, capture_output=True)\n'), [])


class StatusReplace(Folder):
    """save_status tries status.json's replace again while a reader holds it, as Windows refuses then."""

    def setUp(self):
        super().setUp()
        self.lp = self.loop()
        self.status = self.lp.dir / "status.json"
        self.status.write_text(json.dumps({"updated": "before"}), encoding="utf-8")
        self.real = os.replace
        self.sleeps = []

    def save(self, side_effect):
        with mock.patch.object(loop.os, "replace", side_effect=side_effect) as replace, \
                mock.patch.object(loop.time, "sleep", side_effect=self.sleeps.append), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.lp.save_status(queue=[5])
        return replace

    def warnings(self):
        path = self.lp.dir / "loop.log"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        return [line for line in text.splitlines() if "WARN" in line]

    def written(self):
        return json.loads(self.status.read_text(encoding="utf-8"))

    def test_refused_twice_then_allowed_it_writes_status_json_and_warns_nothing(self):
        tries = []

        def replace(part, path):
            tries.append(path)
            if len(tries) < 3:
                raise PermissionError(13, "The process cannot access the file")
            self.real(part, path)

        self.save(replace)
        self.assertEqual(len(tries), 3)
        self.assertEqual(self.written()["updated"], self.lp.status["updated"])
        self.assertNotEqual(self.written()["updated"], "before")
        self.assertEqual(self.written()["queue"], [5])
        self.assertEqual(self.warnings(), [])

    def test_refused_every_time_it_tries_five_times_warns_once_and_the_run_goes_on(self):
        replace = self.save(PermissionError(13, "The process cannot access the file"))
        self.assertEqual(replace.call_count, 5)
        self.assertLessEqual(sum(self.sleeps), 1.0)
        warned = self.warnings()
        self.assertEqual(len(warned), 1)
        self.assertIn("status.json", warned[0])
        self.assertEqual(self.written()["updated"], "before")
        self.save(self.real)  # the next save still runs, and writes it
        self.assertEqual(self.written()["updated"], self.lp.status["updated"])
        self.assertEqual(len(self.warnings()), 1)

    def test_any_other_error_still_raises_at_once(self):
        with mock.patch.object(loop.os, "replace", side_effect=FileNotFoundError(2, "No such file")) as replace, \
                mock.patch.object(loop.time, "sleep", side_effect=self.sleeps.append):
            with self.assertRaises(FileNotFoundError):
                self.lp.save_status(queue=[5])
        self.assertEqual(replace.call_count, 1)
        self.assertEqual(self.sleeps, [])
        self.assertEqual(self.warnings(), [])

    def test_a_review_pr_write_still_replaces_once_and_isnt_retried(self):
        self.lp.only_pr = 7
        self.lp.status["reviews"]["7"] = {"verdict": "PASS"}
        path = self.lp.pr_file(7, "json")
        with mock.patch.object(loop.os, "replace", side_effect=PermissionError(13, "in use")) as refused, \
                mock.patch.object(loop.time, "sleep", side_effect=self.sleeps.append):
            with self.assertRaises(PermissionError):
                self.lp.save_status()
        self.assertEqual(refused.call_count, 1)
        with mock.patch.object(loop.os, "replace", side_effect=self.real) as replace:
            self.lp.save_status()
        replace.assert_called_once_with(path.with_name(path.name + ".part"), path)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"verdict": "PASS"})
        self.assertEqual(self.sleeps, [])
        self.assertEqual(self.warnings(), [])
        self.assertEqual(self.written()["updated"], "before")  # status.json isn't touched under review --pr


class GuardCommand(Folder):
    """A project's build agent runs guard.py with the Python running the loop: Windows has no python3."""

    def test_the_hook_runs_guard_py_with_this_python_and_keeps_the_rest(self):
        hooks = self.root / ".claude"
        hooks.mkdir()
        (hooks / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Read|Bash", "hooks": [{"type": "command", "command": "python3 .claude/hooks/guard.py"}]}]}}),
            encoding="utf-8")
        guard = self.root.absolute() / ".claude" / "hooks" / "guard.py"
        with mock.patch.object(loop.sys, "executable", "/opt/My Python/python.exe"):
            settings = json.loads(self.loop().guard_settings())
        entries = settings["hooks"]["PreToolUse"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["matcher"], "Read|Bash")
        self.assertEqual(entries[0]["hooks"], [{"type": "command", "timeout": 10,
                                                "command": "'/opt/My Python/python.exe' " + shlex.quote(str(guard))}])


class Multiplexer(Folder):
    """The session and issue windows run in psmux on Windows when it's installed, and tmux everywhere else."""

    def where(self, found):
        """A stand-in for shutil.which that finds only the names in found."""
        return lambda name: "/bin/" + name if name in found else None

    def on(self, windows, found=("psmux",)):
        return mock.patch.object(loop, "on_windows", return_value=windows), \
            mock.patch.object(loop.shutil, "which", side_effect=self.where(found))

    def pick(self, windows, found):
        a, b = self.on(windows, found)
        with a, b:
            return loop.multiplexer()

    def test_windows_with_psmux_installed_uses_psmux(self):
        self.assertEqual(self.pick(True, ("psmux",)), "psmux")

    def test_windows_without_psmux_uses_tmux(self):
        self.assertEqual(self.pick(True, ()), "tmux")

    def test_off_windows_it_is_tmux_even_when_psmux_is_found(self):
        self.assertEqual(self.pick(False, ("psmux", "tmux")), "tmux")

    def test_in_a_psmux_session_the_session_name_comes_from_psmux(self):
        lp = self.loop()
        seen = []

        def sh(cmd, *args, **kwargs):
            seen.append(cmd)
            return 0, "loop-work\n"

        a, b = self.on(True)
        with a, b, mock.patch.dict(os.environ, {"TMUX": "psmux-socket,1,0", "TMUX_PANE": "%3"}), \
                mock.patch.object(lp, "sh", side_effect=sh):
            self.assertEqual(lp.tmux_session(), "loop-work")
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][:6], ["psmux", "display-message", "-p", "-t", "%3", "#S"])

    def test_outside_a_session_nothing_is_run(self):
        lp = self.loop()
        a, b = self.on(True)
        with a, b, mock.patch.dict(os.environ), mock.patch.object(lp, "sh") as sh:
            os.environ.pop("TMUX", None)
            os.environ.pop("TMUX_PANE", None)
            self.assertIsNone(lp.tmux_session())
        self.assertEqual(sh.call_count, 0)

    def start_line(self, windows, session):
        """The START line a run logs inside the named session, with nothing to work."""
        lp = self.loop()
        a, b = self.on(windows)
        with a, b, mock.patch.object(lp, "tmux_session", return_value=session), \
                mock.patch.object(lp, "write_watch"), mock.patch("builtins.print"):
            self.assertEqual(lp.locked(lambda: None), 0)
        lines = [line for line in (lp.dir / "loop.log").read_text(encoding="utf-8").splitlines() if " START " in line]
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_on_windows_in_psmux_the_start_line_says_to_attach_with_psmux(self):
        line = self.start_line(True, "loop-work")
        self.assertTrue(line.endswith(" START in psmux session loop-work: psmux attach -t loop-work"), line)

    def test_on_windows_a_session_name_is_quoted_for_powershell_in_the_start_line(self):
        line = self.start_line(True, "it's work")
        self.assertTrue(line.endswith(": psmux attach -t 'it''s work'"), line)

    def test_off_windows_the_start_line_still_says_tmux(self):
        line = self.start_line(False, "loop-work")
        self.assertTrue(line.endswith(" START in tmux session loop-work: tmux attach -t loop-work"), line)

    def test_shell_quote_leaves_a_plain_word_alone_on_both(self):
        for windows in (True, False):
            with mock.patch.object(loop, "on_windows", return_value=windows):
                self.assertEqual(loop.shell_quote("loop-sanvio-factory"), "loop-sanvio-factory")

    def test_shell_quote_doubles_a_quote_for_powershell_and_quotes_posix_style_elsewhere(self):
        with mock.patch.object(loop, "on_windows", return_value=True):
            self.assertEqual(loop.shell_quote("it's"), "'it''s'")
            self.assertEqual(loop.shell_quote("a,b"), "'a,b'")
            self.assertEqual(loop.shell_quote("@x"), "'@x'")
        with mock.patch.object(loop, "on_windows", return_value=False):
            self.assertEqual(loop.shell_quote("it's"), loop.shlex.quote("it's"))

    def open(self, windows):
        """open_window for issue 12 under a root whose path holds a ', and the argv it ran, and the log."""
        root = self.root / "it's here"
        root.mkdir()
        lp = loop.Loop(root, dict(loop.DEFAULTS))
        lp.session = "loop-work"
        seen = []

        def sh(cmd, *args, **kwargs):
            seen.append(cmd)
            return 0, ""

        found = ("psmux",) if windows else ("tmux",)
        a, b = self.on(windows, found)
        with a, b, mock.patch.object(lp, "sh", side_effect=sh):
            self.assertEqual(lp.open_window(12), "issue-12")
        self.assertEqual(len(seen), 1)
        return seen[0], lp.dir / "issue-12" / "agent.log"

    def test_on_windows_an_issue_window_follows_its_log_with_powershell_in_psmux(self):
        argv, log = self.open(True)
        quoted = str(log).replace("'", "''")
        self.assertIn("''", quoted)
        self.assertEqual(argv, ["psmux", "new-window", "-d", "-t", "loop-work", "-n", "issue-12",
                                "powershell -NoProfile -Command \"Get-Content -Wait -LiteralPath '{}'\"".format(quoted)])

    def test_on_posix_an_issue_window_still_tails_its_log_in_tmux(self):
        argv, log = self.open(False)
        self.assertEqual(argv, ["tmux", "new-window", "-d", "-t", "loop-work", "-n", "issue-12",
                                "tail -n +1 -f " + loop.shlex.quote(str(log))])

    def test_on_windows_the_issue_window_is_closed_with_psmux(self):
        lp = self.loop()
        lp.session = "loop-work"
        lp.windows[12] = "issue-12"
        seen = []

        def sh(cmd, *args, **kwargs):
            seen.append(cmd)
            return 0, ""

        a, b = self.on(True)
        with a, b, mock.patch.object(lp, "sh", side_effect=sh), mock.patch.object(lp, "process"):
            lp.worker({"number": 12}, "issue-12")
        self.assertIn(["psmux", "kill-window", "-t", "loop-work:issue-12"], seen)
        self.assertNotIn(12, lp.windows)


CHILD_PATH = "import sys; sys.path.insert(0, {!r}); ".format(str(SCRIPTS))


@unittest.skipUnless(sys.platform == "win32", "needs a real Windows")
class RealWindows(unittest.TestCase):
    def test_a_lock_another_process_holds_is_refused_until_it_ends(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.lock"
            child = subprocess.Popen(
                [sys.executable, "-c", CHILD_PATH + "import loop; lock = loop.FileLock(sys.argv[1]); "
                 "print(lock.acquire(), flush=True); sys.stdin.read()", str(path)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
            try:
                self.assertEqual(child.stdout.readline().strip(), "True")
                lock = loop.FileLock(path)
                self.assertFalse(lock.acquire())
            finally:
                child.stdin.close()
                child.wait(10)
                child.stdout.close()
            self.assertTrue(lock.acquire())
            lock.release()

    def test_our_pid_is_alive_and_an_exited_childs_is_not(self):
        self.assertTrue(loop.pid_alive(os.getpid()))
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait(10)
        self.assertFalse(loop.pid_alive(child.pid))

    def test_kill_tree_ends_the_agent_and_what_it_started(self):
        grandchild = "import time; time.sleep(60)"
        child = subprocess.Popen(
            [sys.executable, "-c", "import subprocess, sys, time; "
             "p = subprocess.Popen([sys.executable, '-c', {!r}]); print(p.pid, flush=True); "
             "time.sleep(60)".format(grandchild)],
            stdout=subprocess.PIPE, text=True, creationflags=0x200, encoding="utf-8")
        try:
            grandchild_pid = int(child.stdout.readline())
            loop.kill_tree(child)
            child.wait(10)  # reaps it, so its pid reads as gone
            deadline = time.time() + 10
            while time.time() < deadline and (loop.pid_alive(child.pid) or loop.pid_alive(grandchild_pid)):
                time.sleep(0.2)
            self.assertFalse(loop.pid_alive(child.pid))
            self.assertFalse(loop.pid_alive(grandchild_pid))
        finally:
            child.stdout.close()
            if child.poll() is None:
                child.kill()



class Commands(unittest.TestCase):
    """A command line from loop.json, split and named the way Windows runs it (#1063)."""

    def test_on_windows_a_command_keeps_its_backslashes_and_loses_its_quotes(self):
        with mock.patch.object(loop, "on_windows", return_value=True):
            self.assertEqual(loop.split_command('"C:\\Program Files\\Claude\\claude.exe" -p --model x'),
                             ["C:\\Program Files\\Claude\\claude.exe", "-p", "--model", "x"])
            self.assertEqual(loop.split_command("C:\\tools\\agent.exe -p"), ["C:\\tools\\agent.exe", "-p"])

    def test_on_posix_a_command_splits_as_a_shell_would(self):
        with mock.patch.object(loop, "on_windows", return_value=False):
            self.assertEqual(loop.split_command("claude -p --allowedTools 'Bash(git diff:*)'"),
                             ["claude", "-p", "--allowedTools", "Bash(git diff:*)"])

    def test_on_windows_claude_exe_and_claude_cmd_are_claude(self):
        with mock.patch.object(loop, "on_windows", return_value=True):
            for word in ("claude", "claude.exe", "C:\\bin\\Claude.EXE", "C:\\npm\\claude.cmd"):
                self.assertEqual(loop.tool_name(word), "claude", word)
            self.assertEqual(loop.tool_name("C:\\bin\\claude.py"), "claude.py")
            self.assertEqual(loop.tool_name("git.exe"), "git")

    def test_on_posix_a_name_is_its_last_path_part_as_it_was(self):
        with mock.patch.object(loop, "on_windows", return_value=False):
            self.assertEqual(loop.tool_name("/usr/local/bin/claude"), "claude")
            self.assertEqual(loop.tool_name("claude.exe"), "claude.exe")

    def test_a_windows_command_line_agent_is_run_as_written(self):
        cfg = dict(loop.DEFAULTS, agent='"C:\\Program Files\\Claude\\claude.exe" -p')
        with mock.patch.object(loop, "on_windows", return_value=True):
            argv, why = loop.command(cfg, "agent")
            self.assertIsNone(why)
            self.assertEqual(argv, ["C:\\Program Files\\Claude\\claude.exe", "-p"])
            self.assertEqual(loop.command_name(cfg["agent"]), "claude")

if __name__ == "__main__":
    unittest.main()


class TokenCommandOnWindows(unittest.TestCase):
    """github_token_command is refused on Windows before anything starts, where git can't be handed a pipe."""

    def test_it_is_refused_on_windows_alone(self):
        run = loop.Loop.__new__(loop.Loop)
        run.cfg = {"github_token_command": "op read x"}
        with mock.patch.object(loop, "on_windows", return_value=True):
            self.assertEqual(run.token_start_problem(), "the loop can't hand git a token through a pipe on Windows")
        run.cfg = {"github_token_command": ""}
        with mock.patch.object(loop, "on_windows", return_value=True):
            self.assertIsNone(run.token_start_problem())


class LogLine(unittest.TestCase):
    """One event, one log line: a failure's output, or a Windows tool's \\r\\n, never splits it (#1052)."""

    def test_a_crlf_in_the_text_leaves_no_cr_in_the_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = loop.Loop.__new__(loop.Loop)
            run.dir, run.write_lock, run.only_pr = Path(tmp), loop.threading.Lock(), None
            with contextlib.redirect_stdout(io.StringIO()):
                run.log("WARN", "gh said: HTTP 502\r\nretry later\r", 12)
            data = (Path(tmp) / "loop.log").read_bytes()
        self.assertNotIn(b"\r\n" if os.name != "nt" else b"\r\r", data)
        lines = data.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertEqual(lines[0].split()[1:3], ["#12", "WARN"])
        self.assertTrue(lines[0].endswith("gh said: HTTP 502  retry later "), lines)


class ProgramsComeFromPath(Folder):
    """Windows looks for a program in the current folder first. The loop's don't come from there."""

    def test_the_loop_and_the_hook_runner_agree_on_the_setting(self):
        self.assertEqual((loop.PATH_ONLY, loop.PATH_ONLY_OURS), (hooks.PATH_ONLY, hooks.OURS))
        for name in (hooks.PATH_ONLY, hooks.PATH_ONLY.upper()):
            for value in (hooks.OURS, "1"):
                given = {"PATH": "p", name: value}
                self.assertEqual(loop.shell_env(given), hooks.shell_env(given))

    def test_an_agent_keeps_the_setting_and_a_shell_command_loses_it(self):
        given = {"PATH": "p", hooks.PATH_ONLY: hooks.OURS}
        self.assertEqual(loop.env_for_agents(given)[hooks.PATH_ONLY], hooks.OURS)
        with mock.patch.object(loop.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="", stderr="")) as run, \
                mock.patch.object(loop, "on_windows", return_value=False):
            self.loop().sh("tests", shell=True, env=dict(given))
            self.loop().sh(["agent"], env=dict(given))
        self.assertEqual([call.kwargs["env"] for call in run.call_args_list], [{"PATH": "p"}, given])

    @unittest.skipUnless(sys.platform == "win32", "needs a real Windows")
    def test_a_program_in_the_worktree_is_never_the_one_that_runs(self):
        for folder in ("path", "work"):
            (self.root / folder).mkdir()
            (self.root / folder / "zzagent.cmd").write_text("@echo {}\n".format(folder), encoding="utf-8")
        (self.root / "work" / "only-here.cmd").write_text("@echo only-here\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"PATH": str(self.root / "path") + os.pathsep + os.environ["PATH"]}):
            agent = self.loop().sh(["zzagent.cmd"], cwd=self.root / "work")
            tests = self.loop().sh("only-here", cwd=self.root / "work", shell=True)
        self.assertEqual([(code, out.strip()) for code, out in (agent, tests)], [(0, "path"), (0, "only-here")])
