"""Commands the tests stand in for, such as gh, claude or tmux (#1052).

A stand-in is a short script put first on PATH, which macOS and Linux run by its #! line. Windows doesn't: a
program there is started from a .exe, and this repo builds none, since an unsigned .exe named like a well-known
tool, made in a temp folder and run, is what endpoint security on a company machine stops (Pat, 2026-12-17).

So gh, which every script starts through loop.gh_argv() (#1059), stands in through SANVIO_GH_STANDIN instead:
install(folder, "gh", source, test) names the stand-in there until that test ends, on every OS, so macOS runs
the path Windows does. A gh written for /bin/sh is run by a Python wrapper, through bash. The script stays on
PATH as well, for a shell line that starts gh by name, which Git's bash finds on Windows too. Any other stand-in
on Windows is only a script: a test that starts one by name there skips, through skip_on_windows().

So that a test whose stand-in Windows can't find never reaches the real program instead, importing this module
on Windows takes off PATH each folder holding an agent the loop starts by name (REAL_AGENTS): such a test fails or
skips rather than starting a real, signed-in agent session.

bash() is the bash a test runs a skill's shell command with. On Windows, a bare "bash" starts WSL's
System32\\bash.exe, which CreateProcess finds before PATH and whose errors come back in UTF-16, so it is Git's
bash instead, or the test is skipped.
"""
import atexit
import functools
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

PYTHON_SHEBANGS = ("#!/usr/bin/env python3", "#!/usr/bin/env python", "#!/usr/bin/python3")


def python_script(source):
    """Whether source is a Python script by its first line: one of PYTHON_SHEBANGS, or a #! naming a Python
    program by its path, such as sys.executable, written with / or \\."""
    first = source.split("\n", 1)[0].strip()
    if first.startswith(PYTHON_SHEBANGS):
        return True
    return first.startswith("#!") and PureWindowsPath(first[2:].strip()).name.lower().startswith("python")


# What a program on Windows needs from its environment to start at all: Python reads SYSTEMROOT for its sockets and
# USERPROFILE for Path.home(), and a test that builds a bare environment passes these through.
WINDOWS_ESSENTIALS = ("SYSTEMROOT", "SYSTEMDRIVE", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "TEMP", "TMP", "PATHEXT",
                      "COMSPEC", "WINDIR", "APPDATA", "LOCALAPPDATA")


def essentials(environ=None, windows=None):
    """The part of environ a bare test environment keeps so its programs start: WINDOWS_ESSENTIALS on Windows, and
    on every OS the gh stand-in SANVIO_GH_STANDIN names while a test has one installed, so a script the test starts
    reaches the stand-in and not the real gh."""
    environ = os.environ if environ is None else environ
    windows = os.name == "nt" if windows is None else windows
    kept = {key: environ[key] for key in WINDOWS_ESSENTIALS if key in environ} if windows else {}
    if environ.get(GH_STANDIN):
        kept[GH_STANDIN] = environ[GH_STANDIN]
    return kept


def remove_tree(path):
    """shutil.rmtree, making each read-only file writable first: git makes its objects read-only, and Windows won't
    delete a read-only file."""
    def writable(func, name, _):
        os.chmod(name, stat.S_IWRITE)
        func(name)
    shutil.rmtree(str(path), **({"onexc": writable} if sys.version_info >= (3, 12) else {"onerror": writable}))


def remove_tree_within(path, seconds=60):
    """remove_tree, tried again for up to `seconds` while a process still holds a file there open, which Windows won't
    delete, then the OSError naming what's held. TemporaryDirectory's own cleanup retries such a folder forever on
    Windows, which hung a whole shard of the suite (#1052)."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            remove_tree(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


def command_line(*words, windows=None):
    """words as one line of shell text, quoted for the shell the loop runs it in: cmd.exe on Windows, sh elsewhere."""
    windows = os.name == "nt" if windows is None else windows
    return subprocess.list2cmdline([str(w) for w in words]) if windows else " ".join(shlex.quote(str(w)) for w in words)


GH_STANDIN = "SANVIO_GH_STANDIN"  # scripts/loop.py's GH_STANDIN (#1059): the file its gh_argv() runs for gh
# The agents scripts/loop.py starts by name (its AGENT_NAMES, kiro as kiro-cli). On Windows a stand-in for one isn't
# found by name, and a real one on PATH would run in its place, signed in, on the test's prompts.
REAL_AGENTS = ("claude", "codex", "ollama", "kiro-cli", "opencode", "copilot", "goose")


def without_real_agents(path_value, windows=None, which=shutil.which):
    """path_value without each folder holding one of REAL_AGENTS, by any PATHEXT name, on Windows; unchanged
    elsewhere, where a stand-in first on PATH is found before them."""
    if not ((os.name == "nt") if windows is None else windows):
        return path_value
    parts = (path_value or "").split(";")  # Windows' PATH separator, whatever this OS's is
    return ";".join(part for part in parts if not (part and any(which(name, path=part) for name in REAL_AGENTS)))


if os.name == "nt":
    os.environ["PATH"] = without_real_agents(os.environ.get("PATH", ""))


# Programs that install on Windows as a .cmd, which the scripts find with shutil.which and run by the path it gives:
# the Azure CLI is az.cmd. Their stand-in gets a .cmd beside it there, a line of text, so the same lookup finds it.
CMD_STAND_INS = ("az",)


def install(folder, name, source, test=None, windows=None):
    """Write the stand-in folder/name from source, make it runnable by its #! line, and return what runs it: its
    path, or on Windows, for a name in CMD_STAND_INS, the name.cmd written beside it by cmd_wrapper().

    For gh, test is the TestCase it stands in for: SANVIO_GH_STANDIN names it, or a Python wrapper that runs a
    shell one, until that test ends. A gh with no test is refused, so no test can forget the variable and reach
    the real gh on Windows."""
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(source.encode("utf-8"))  # bytes, so no \r reaches a shell
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    if name == "gh":
        if test is None:
            raise TypeError("install(folder, \"gh\", source, test): a gh stand-in needs its test, to name it in "
                            + GH_STANDIN)
        runs = path
        if not python_script(source):
            runs = path.parent / "gh-standin.py"
            runs.write_text(shell_wrapper(path, source, bash()), encoding="utf-8")
        patcher = mock.patch.dict(os.environ, {GH_STANDIN: str(runs)})
        patcher.start()
        test.addCleanup(patcher.stop)
    if name in CMD_STAND_INS and ((os.name == "nt") if windows is None else windows):
        runs = path.parent / (name + ".cmd")
        runs.write_bytes(cmd_wrapper(path, source).encode("utf-8"))
        return runs
    return path


def cmd_wrapper(path, source):
    """A Windows batch file that runs the stand-in at path, a Python script with this Python and a shell one with
    bash(), passing its arguments and exit code through. cmd.exe reads %* again, so an argument holding & | < > ^
    or % without a space in it doesn't reach the stand-in as written: the scripts pass az fixed words."""
    runner = sys.executable if python_script(source) else bash()
    return '@"{}" "{}" %*\r\n@exit /b %ERRORLEVEL%\r\n'.format(runner, path)


def is_gh(cmd):
    """Whether the command line cmd starts gh: gh by name, or this Python running the stand-in SANVIO_GH_STANDIN
    names, as loop.gh_argv() builds it while a test's stand-in is installed."""
    cmd = [str(word) for word in cmd or ()]
    standin = os.environ.get(GH_STANDIN)
    return cmd[:1] == ["gh"] or bool(standin and len(cmd) > 1 and cmd[1] == os.path.abspath(standin))


def shell_wrapper(path, source, shell):
    """A Python script that runs the shell stand-in source with shell, passing its arguments, stdin and exit code
    through. source also goes to path.sh, as bytes, so no \r reaches the shell."""
    script = Path(str(path) + ".sh")
    script.write_bytes(source.encode("utf-8"))
    return ("#!/usr/bin/env python3\nimport subprocess\nimport sys\n"
            "sys.exit(subprocess.call([{!r}, {!r}] + sys.argv[1:]))\n").format(str(shell), str(script))


@functools.lru_cache(maxsize=None)
def python3_folder():
    """A folder holding python3, a shell script that runs this Python, removed when the tests end. On Windows a
    python3 on PATH is often the Microsoft Store's alias, which only says to install Python."""
    folder = Path(tempfile.mkdtemp(prefix="python3-"))
    atexit.register(shutil.rmtree, folder, True)
    (folder / "python3").write_bytes('#!/bin/sh\nexec "{}" "$@"\n'.format(Path(sys.executable).as_posix()).encode("utf-8"))
    return folder


def shell_env(env, windows=None):
    """env for a workflow step a test runs with bash(), on top of essentials(): on Windows, its PATH starts with
    python3_folder(), so the step's python3 is this Python, as it is on the Linux runner the step is written for."""
    windows = os.name == "nt" if windows is None else windows
    env = {**essentials(windows=windows), **env}
    if windows:
        env["PATH"] = os.pathsep.join(part for part in (str(python3_folder()), env.get("PATH")) if part)
    return env


def skip_on_windows(name, windows=None):
    """Skip the test calling this on Windows, where the stand-in for name can't be started by name: it would need
    a .exe, which this repo doesn't build (#1052)."""
    if (os.name == "nt") if windows is None else windows:
        raise unittest.SkipTest("on Windows a stand-in for {} would need a built .exe, which the tests don't make "
                                "(#1052)".format(name))


def long_paths(windows=None, read=None):
    """Whether this machine takes a path past 260 characters: always off Windows, and on Windows only where
    LongPathsEnabled is 1. read is winreg's lookup, swapped in tests."""
    if not ((os.name == "nt") if windows is None else windows):
        return True
    if read is None:
        def read():
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as key:
                return winreg.QueryValueEx(key, "LongPathsEnabled")[0]
    try:
        return read() == 1
    except OSError:
        return False


def skip_without_long_paths(windows=None, read=None):
    """Skip the test calling this on a Windows machine with long paths off: it builds a path past 260 characters,
    which Windows refuses there. Turning on LongPathsEnabled lets it run."""
    if not long_paths(windows, read):
        raise unittest.SkipTest("Windows long paths are off on this machine (LongPathsEnabled), and this test "
                                "builds a path past 260 characters")


def windows_bash(path_value, system_root, git_exec_path):
    """The bash.exe to use on Windows: the first on path_value that isn't under system_root or a WindowsApps
    folder (both are WSL's), else the one Git for Windows ships beside git_exec_path, else None."""
    def outside(folder):
        here = os.path.normcase(os.path.normpath(folder))
        root = os.path.normcase(os.path.normpath(system_root)) if system_root else None
        return not (root and (here == root or here.startswith(root + os.sep))) and "windowsapps" not in here.lower()
    for folder in filter(None, path_value.split(os.pathsep)):
        candidate = Path(folder) / "bash.exe"
        if outside(folder) and candidate.is_file():
            return str(candidate)
    if git_exec_path:
        top = Path(git_exec_path).parents[2]
        for candidate in (top / "bin" / "bash.exe", top / "usr" / "bin" / "bash.exe"):
            if candidate.is_file():
                return str(candidate)
    return None


@functools.lru_cache(maxsize=None)
def _found_bash():
    if os.name != "nt":
        return shutil.which("bash")
    try:
        exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, encoding="utf-8",
                                   timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        exec_path = ""
    return windows_bash(os.environ.get("PATH", ""), os.environ.get("SystemRoot", r"C:\Windows"), exec_path)


def bash():
    """The bash to run a shell command with: bash itself, or on Windows Git's bash. Raises unittest.SkipTest
    where there's none."""
    found = _found_bash()
    if not found:
        raise unittest.SkipTest("no bash to run the command with" + (", other than WSL's" if os.name == "nt" else ""))
    return found
