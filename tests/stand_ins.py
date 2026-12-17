"""Commands the tests stand in for, such as gh, claude or tmux, that run on every OS (#1052).

A stand-in is a short Python script put first on PATH. macOS and Linux run it by its #! line. Windows doesn't:
a process is started from a .exe, so a call to gh there found the real gh.exe instead, or nothing. install()
writes the script, and on Windows a <name>.exe beside it that runs it with this Python, built by the same
launcher pip uses for a package's console scripts. A stand-in written for /bin/sh can't run there at all, so a
test installing one on Windows is skipped, saying so.
"""
import os
import stat
import sys
import unittest
from pathlib import Path

PYTHON_SHEBANGS = ("#!/usr/bin/env python3", "#!/usr/bin/env python", "#!/usr/bin/python3")


def install(folder, name, source):
    """Write the stand-in folder/name from source and make it runnable. The path to run it by: the script itself,
    or on Windows the .exe beside it. A name on PATH finds either."""
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    if os.name != "nt":
        return path
    return launcher(path, source)


def launcher(path, source=None):
    """On Windows, path.exe, which runs the Python script at path with sys.executable. Raises unittest.SkipTest
    for a script that isn't Python, or where pip's launcher isn't there to build one."""
    source = path.read_text(encoding="utf-8") if source is None else source
    if not source.startswith(PYTHON_SHEBANGS):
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
