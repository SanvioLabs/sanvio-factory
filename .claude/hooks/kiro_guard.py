#!/usr/bin/env python3
"""Kiro guard: guard.py's rules, before every tool call a Kiro agent scripts/loop.py started makes.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory

A named kiro build or tester in loop.json (kiro or kiro:<model>) runs as a Kiro agent the loop writes for that one
session, whose preToolUse hook is this file (Loop.kiro_agent() in scripts/loop.py). It reads Kiro's event, puts each
path or command in it to guard.decide() as the Claude Code call that does the same thing, and refuses the call when
any of them is refused:

    read     each operation's path and image_paths, as Read; a Directory listing as Glob, a Search as Grep
    write    its path, as Write for create and Edit for any other command
    shell    its command, as Bash, in its working_dir
    grep     its path and include, as Grep's path and glob
    glob     its pattern and path, as Glob

Any other tool is refused: the agent the loop writes has these five and no other, so another name means the agent
isn't the loop's. A refusal is exit code 2 with the reason on stderr, which Kiro gives the agent. Kiro has no "ask":
a call guard.py would put to a person is refused, since nobody is watching a loop session.

The loop names the issue's worktree and the clone's .git on the hook command, each after a --confine, and the
calls are held to them as guard.py holds a caller project's claude build: no file tool reaches outside them, no
write lands in the clone's .git, and a shell command naming a path outside them is refused. Kiro's file tools
reach anywhere your user can, so without this a build could write your shell's start-up files or read your home
folder. Run by hand with no --confine, nothing is held.

For a metric-mode try it also names each of the metric's protected paths after a --protect, and a write to one, or to
anything under it, is refused as guard.py refuses it (#1180).

It also refuses a write, from a file tool or the shell, to a .kiro/agents, .kiro/settings or .kiro/hooks folder, or
anywhere under ~/.kiro: Kiro takes an agent from the session's own .kiro/agents/ ahead of the loop's, so a build
that wrote one there could choose the next session's tools and hooks.

Kiro lets a call through when its hook fails or runs past its timeout (measured on kiro-cli 3.1.0), so anything
this file can't read or check is refused here rather than left to fail.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import guard  # noqa: E402 (the import needs this folder on the path first)
except Exception:  # a guard.py that won't load checks nothing, so verdict() raises and main() refuses every call
    guard = None

# A Kiro folder whose files choose what an agent may do, by a path's parts.
KIRO_CONTROL = re.compile(r"(^|/)\.kiro/(agents|settings|hooks)(/|$)", re.IGNORECASE)
# The same folders named in a shell command, wherever the name starts. Best effort, as guard.py's shell checks are:
# a cd or a variable gets past it.
KIRO_CONTROL_SHELL = re.compile(r"\.kiro/(agents|settings|hooks)\b|(~|\$HOME|\$\{HOME\})/\.kiro\b", re.IGNORECASE)
KIRO_HOME = os.path.realpath(os.path.join(os.path.expanduser("~"), ".kiro"))
KIRO_REFUSED = ("{} is where Kiro finds an agent's tools and hooks, and a loop agent doesn't change those. "
                "Say what you needed in your report.")
UNKNOWN_TOOL = ("{} isn't one of the tools the loop gives a Kiro agent (read, write, shell, grep and glob), "
                "so the guard can't check it.")
UNREADABLE = "The guard couldn't read this {} call, and a loop agent's calls run only once checked."


def as_claude(event):
    """The Claude Code PreToolUse events that stand for Kiro's event, one for each path or command it carries.
    Raises ValueError for a call this can't read, and LookupError, carrying the tool's name, for a tool it doesn't
    know."""
    tool = event.get("tool_name")
    data = event.get("tool_input")
    if not isinstance(tool, str) or not isinstance(data, dict):
        raise ValueError("no tool_name or tool_input")
    cwd = event.get("cwd") or os.getcwd()

    def one(name, **tool_input):
        return {"tool_name": name, "tool_input": tool_input, "cwd": cwd}

    if tool == "read":
        operations = data.get("operations")
        if operations is None and isinstance(data.get("path"), str):  # the one-path shape older releases sent
            operations = [data]
        if not isinstance(operations, list) or not operations:
            raise ValueError("a read with no operations")
        out = []
        for op in operations:
            if not isinstance(op, dict):
                raise ValueError("an operation that isn't an object")
            paths = ([op["path"]] if isinstance(op.get("path"), str) else []) + list(op.get("image_paths") or [])
            if not paths or not all(isinstance(path, str) and path for path in paths):
                raise ValueError("an operation with no path")
            mode = str(op.get("mode", "")).lower()
            for path in paths:
                if mode == "directory":
                    out.append(one("Glob", pattern="*", path=path))
                elif mode == "search":
                    out.append(one("Grep", pattern=str(op.get("pattern", "")), path=path))
                else:
                    out.append(one("Read", file_path=path))
        return out
    if tool == "write":
        path = data.get("path")
        if not isinstance(path, str) or not path:
            raise ValueError("a write with no path")
        return [one("Write" if data.get("command") == "create" else "Edit", file_path=path)]
    if tool == "shell":
        command = data.get("command")
        if not isinstance(command, str):
            raise ValueError("a shell call with no command")
        where = data.get("working_dir")
        event = one("Bash", command=command)
        if isinstance(where, str) and where:
            event["cwd"] = where
        return [event]
    if tool == "grep":
        call = {key: data[key] for key in ("path", "pattern") if isinstance(data.get(key), str)}
        if isinstance(data.get("include"), str):
            call["glob"] = data["include"]
        return [one("Grep", **call)]
    if tool == "glob":
        if not isinstance(data.get("pattern"), str):
            raise ValueError("a glob with no pattern")
        call = {key: data[key] for key in ("path", "pattern") if isinstance(data.get(key), str)}
        return [one("Glob", **call)]
    raise LookupError(tool)


def kiro_control(event):
    """The path or command, when event is a write to a folder whose files choose a Kiro agent's tools, else None."""
    tool, data = event["tool_name"], event["tool_input"]
    if tool in ("Write", "Edit"):
        path = data["file_path"]
        full = os.path.realpath(os.path.join(event["cwd"], os.path.expanduser(path)))
        # Casefolded: the Mac's disk takes .KIRO/Agents for .kiro/agents.
        folded, home = full.casefold(), KIRO_HOME.casefold()
        if KIRO_CONTROL.search(full.replace(os.sep, "/")) or folded == home or folded.startswith(home + os.sep):
            return path
    if tool == "Bash" and KIRO_CONTROL_SHELL.search(data["command"]):
        return "That command"
    return None


def verdict(event, held=None, protect=()):
    """(refused, reason): whether the Kiro call event may run, and why not, held to the folders in held when it
    names any, as guard.py holds a caller's build, with no write to a path in protect. Raises when guard.py didn't
    load."""
    if guard is None:
        raise RuntimeError("guard.py didn't load")
    try:
        calls = as_claude(event)
    except LookupError as err:
        return True, UNKNOWN_TOOL.format(err.args[0])
    for call in calls:
        named = kiro_control(call)
        if named:
            return True, KIRO_REFUSED.format(named)
        decided = guard.decide(call, held, protect=protect)
        if decided is None or decided[0] == "allow":
            continue
        if decided[0] == "update":  # Kiro can't take a changed input, so the call doesn't run changed or not
            return True, guard.HEADLESS_UNCHECKED
        return True, decided[1]
    return False, ""


def main():
    tool = "tool"
    try:
        event = json.load(sys.stdin)
        tool = str(event.get("tool_name") or tool) if isinstance(event, dict) else tool
        # Before the event is checked: a command line it can't read refuses every call rather than hold to nothing.
        held, _, protect = guard.hook_args(sys.argv[1:])
        refused, reason = verdict(event, held, protect)
    except Exception:
        refused, reason = True, UNREADABLE.format(tool)
    if refused:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
