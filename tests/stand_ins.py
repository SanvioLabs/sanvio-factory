"""Commands the tests stand in for, such as gh, claude or tmux, that run on every OS (#1052).

A stand-in is a short Python script put first on PATH. macOS and Linux run it by its #! line. Windows doesn't:
a process is started from a .exe, so a call to gh there found the real gh.exe instead, or nothing. install()
writes the script, and on Windows a <name>.exe beside it that runs it with this Python, built by the same
launcher pip uses for a package's console scripts. A stand-in written for /bin/sh runs there through Git's
bash, from a Python script that launcher can make a .exe of, and a test installing one where there's no such
bash is skipped, saying so.

bash() is the bash a test runs a skill's shell command with. On Windows, a bare "bash" starts WSL's
System32\\bash.exe, which CreateProcess finds before PATH and whose errors come back in UTF-16, so it is Git's
bash instead, or the test is skipped.
"""
import functools
import os
import shlex
import shutil
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path, PureWindowsPath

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
    """The part of environ a bare test environment keeps so its programs start: WINDOWS_ESSENTIALS on Windows,
    nothing elsewhere."""
    environ = os.environ if environ is None else environ
    windows = os.name == "nt" if windows is None else windows
    return {key: environ[key] for key in WINDOWS_ESSENTIALS if key in environ} if windows else {}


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

def install(folder, name, source):
    """Write the stand-in folder/name from source and make it runnable. The path to run it by: the script itself,
    or on Windows the .exe beside it. A name on PATH finds either."""
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    if os.name != "nt":
        return path
    if not python_script(source):
        source = shell_wrapper(path, source, bash())
        path.write_text(source, encoding="utf-8")
    elif not source.startswith(PYTHON_SHEBANGS):
        # A #! naming a Python by its path: pip's launcher knows a python only by the shebangs it expects, and
        # runs sys.executable either way.
        source = PYTHON_SHEBANGS[0] + "\n" + source.split("\n", 1)[1] if "\n" in source else PYTHON_SHEBANGS[0]
        path.write_text(source, encoding="utf-8")
    return launcher(path, source)


def shell_wrapper(path, source, shell):
    """For a shell stand-in on Windows: source goes to path.sh, and what comes back is a Python script that runs
    it with shell, passing its arguments, stdin and exit code through, which launcher() can make a .exe of."""
    script = Path(str(path) + ".sh")
    script.write_bytes(source.encode("utf-8"))  # bytes, so no \r reaches bash
    return ("#!/usr/bin/env python3\nimport subprocess\nimport sys\n"
            "sys.exit(subprocess.call([{!r}, {!r}] + sys.argv[1:]))\n").format(str(shell), str(script))


def launcher(path, source=None):
    """On Windows, path.exe, which runs the Python script at path with sys.executable. Raises unittest.SkipTest
    for a script that isn't Python, or where pip's launcher isn't there to build one."""
    source = path.read_text(encoding="utf-8") if source is None else source
    if not python_script(source):
        raise unittest.SkipTest("{} is a shell script, which Windows can't run as a command".format(path.name))
    try:
        from pip._vendor.distlib.scripts import ScriptMaker
    except ImportError:
        raise unittest.SkipTest("pip's script launcher isn't installed, so {} can't stand in on Windows".format(
            path.name))
    maker = ScriptMaker(str(path.parent), str(path.parent))
    maker.executable = sys.executable
    maker.variants = {""}
    maker.clobber = True
    # The script and its .exe share a folder, so without force it sees the script as up to date and makes nothing.
    maker.force = True
    made = maker.make(path.name)
    exe = [Path(one) for one in made if one.lower().endswith(".exe")]
    if not exe:
        raise unittest.SkipTest("pip's script launcher made no .exe for {}".format(path.name))
    return exe[0]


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
