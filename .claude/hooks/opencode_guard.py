#!/usr/bin/env python3
"""OpenCode guard: guard.py's rules, before every tool call an OpenCode build scripts/loop.py started makes.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory

A named opencode build or tester in loop.json (opencode:<provider>/<model>) runs as `opencode run`, with a config
the loop writes for that one session (Loop.opencode_env() in scripts/loop.py). That config denies every action but
the few a build needs, and sets those to ask. Nobody answers an ask in a run with no terminal, so OpenCode rejects
it, unless the plugin in .claude/hooks/opencode_guard/ answers first. The plugin answers allow only when this file
says so, and hands this file one JSON object on stdin:

    tool       the tool's name, from OpenCode's execute.before event for the same call
    input      that tool's input, as the agent sent it
    action     the permission OpenCode asked about: read, edit, glob, grep or shell
    resources  what OpenCode asked about: paths, patterns, or the parts of a shell command
    cwd        the folder the session runs in

Each path or command in it goes to guard.decide() as the Claude Code call that does the same thing:

    read            its path, as Read
    write, edit     its path, as Write or Edit
    glob            its pattern and path, as Glob
    grep            its pattern, path and include, as Grep
    shell           its command, as Bash, in its workdir; and each resource OpenCode split it into must match
                    one of the --shell patterns whole, so `git rm a && curl ...` or `git rm $(curl ...)` isn't
                    a git rm

Any other tool or action is refused: the config the loop writes allows these and no other, so another name means
the call isn't one the loop gave the agent. A refusal is exit code 2 with the reason on stderr, which the plugin
gives the agent. There's no "ask": a call guard.py would put to a person is refused, since nobody is watching.

The loop names the issue's worktree and the clone's .git, each after a --confine, and the calls are held to them as
guard.py holds a caller project's claude build. It also refuses a write, from a file tool or the shell, to an
.opencode folder or an opencode.json or opencode.jsonc file in any case, or anywhere under OpenCode's own config,
data and cache folders: a session that wrote one there could choose the next session's permissions and plugins.
The loop also turns OpenCode's project config off for its sessions, so this is the second of two locks.

For a metric-mode try the loop also names each of the metric's protected paths after a --protect, and a write to one,
or to anything under it, is refused as guard.py refuses it (#1180).

Anything this file can't read or check is refused.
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

# An OpenCode file or folder whose contents choose an agent's permissions, plugins or agents, by a path's parts.
OPENCODE_CONTROL = re.compile(r"(^|/)(\.opencode(/|$)|opencode\.jsonc?$)", re.IGNORECASE)
# The same named in a shell command, wherever the name starts. Best effort, as guard.py's shell checks are: a cd or
# a variable gets past it.
OPENCODE_CONTROL_SHELL = re.compile(r"\.opencode\b|opencode\.jsonc?\b|(~|\$HOME|\$\{HOME\})/\.(config|local/share|cache)"
                                    r"/opencode\b", re.IGNORECASE)
OPENCODE_HOMES = tuple(os.path.realpath(os.path.join(os.path.expanduser("~"), *parts)) for parts in (
    (".config", "opencode"), (".local", "share", "opencode"), (".cache", "opencode")))
OPENCODE_REFUSED = ("{} is where OpenCode finds an agent's permissions and plugins, and a loop agent doesn't change "
                    "those. Say what you needed in your report.")
UNKNOWN_TOOL = ("{} isn't one of the tools the loop gives an OpenCode build (read, write, edit, glob, grep and shell), "
                "so the guard can't check it.")
SHELL_REFUSED = ("{} isn't a command the loop lets an OpenCode build run: git rm with plain arguments, and the test "
                 "command where the build runs the tests.")
UNREADABLE = "The guard couldn't read this {} call, and a loop agent's calls run only once checked."
# The action OpenCode asks about for each tool the guard knows.
ACTIONS = {"read": "read", "write": "edit", "edit": "edit", "glob": "glob", "grep": "grep", "shell": "shell"}


def arguments(args):
    """(guard.py's own arguments, the --shell patterns) from this file's command line. Raises ValueError for anything
    else, so main() refuses every call rather than hold to nothing."""
    own, shell = [], []
    rest = list(args)
    while rest:
        flag = rest.pop(0)
        if flag not in ("--confine", "--protect", "--shell") or not rest or not rest[0].strip():
            raise ValueError("opencode_guard.py takes only --confine <folder>, --protect <path> and --shell <pattern>")
        value = rest.pop(0)
        if flag in ("--confine", "--protect"):
            own += [flag, value]
        else:
            re.compile(value)
            shell.append(value)
    return own, shell


def as_claude(event):
    """The Claude Code PreToolUse events that stand for OpenCode's call. Raises ValueError for a call this can't read,
    and LookupError, carrying the tool's name, for a tool it doesn't know."""
    tool = event.get("tool")
    data = event.get("input")
    action = event.get("action")
    if not isinstance(tool, str) or not isinstance(data, dict) or not isinstance(action, str):
        raise ValueError("no tool, input or action")
    if tool not in ACTIONS:
        raise LookupError(tool)
    if ACTIONS[tool] != action:
        raise ValueError("the call's tool and the permission asked about don't match")
    cwd = event.get("cwd") or os.getcwd()

    def one(name, **tool_input):
        return {"tool_name": name, "tool_input": tool_input, "cwd": cwd}

    if tool in ("read", "write", "edit"):
        path = data.get("path")
        if not isinstance(path, str) or not path:
            raise ValueError("a {} with no path".format(tool))
        return [one({"read": "Read", "write": "Write", "edit": "Edit"}[tool], file_path=path)]
    if tool == "glob":
        if not isinstance(data.get("pattern"), str):
            raise ValueError("a glob with no pattern")
        return [one("Glob", **{key: data[key] for key in ("path", "pattern") if isinstance(data.get(key), str)})]
    if tool == "grep":
        call = {key: data[key] for key in ("path", "pattern") if isinstance(data.get(key), str)}
        if isinstance(data.get("include"), str):
            call["glob"] = data["include"]
        return [one("Grep", **call)]
    command = data.get("command")
    if not isinstance(command, str):
        raise ValueError("a shell call with no command")
    bash = one("Bash", command=command)
    if isinstance(data.get("workdir"), str) and data["workdir"]:
        bash["cwd"] = data["workdir"]
    return [bash]


def opencode_control(event):
    """The path or command, when event is a write to where OpenCode finds an agent's permissions and plugins, else
    None."""
    tool, data = event["tool_name"], event["tool_input"]
    if tool in ("Write", "Edit"):
        path = data["file_path"]
        full = os.path.realpath(os.path.join(event["cwd"], os.path.expanduser(path)))
        folded = full.casefold()  # the Mac's disk takes .OpenCode for .opencode
        if OPENCODE_CONTROL.search(full.replace(os.sep, "/")) or any(
                folded == home.casefold() or folded.startswith(home.casefold() + os.sep) for home in OPENCODE_HOMES):
            return path
    if tool == "Bash" and OPENCODE_CONTROL_SHELL.search(data["command"]):
        return "That command"
    return None


def shell_refused(event, patterns):
    """The reason a shell call is refused by the --shell patterns, else None: every part OpenCode split the command
    into, and the whole command, must each match one pattern whole."""
    parts = event.get("resources")
    command = event["input"]["command"]
    if not isinstance(parts, list) or not parts or not all(isinstance(part, str) for part in parts):
        raise ValueError("a shell call with no parts")
    for text in parts + [command]:
        if not any(re.fullmatch(pattern, text.strip()) for pattern in patterns):
            return SHELL_REFUSED.format("`{}`".format(text.strip()[:200]))
    return None


def verdict(event, held=None, shell=(), protect=()):
    """(refused, reason): whether the OpenCode call event may run, and why not, held to the folders in held when it
    names any, as guard.py holds a caller's build, and a shell call to the patterns in shell, with no write to a path
    in protect. Raises when guard.py didn't load."""
    if guard is None:
        raise RuntimeError("guard.py didn't load")
    try:
        calls = as_claude(event)
    except LookupError as err:
        return True, UNKNOWN_TOOL.format(err.args[0])
    for call in calls:
        named = opencode_control(call)
        if named:
            return True, OPENCODE_REFUSED.format(named)
        if call["tool_name"] == "Bash":
            why = shell_refused(event, shell)
            if why:
                return True, why
        decided = guard.decide(call, held, protect=protect)
        if decided is None or decided[0] == "allow":
            continue
        if decided[0] == "update":  # the plugin can't change the input, so the call doesn't run changed or not
            return True, guard.HEADLESS_UNCHECKED
        return True, decided[1]
    return False, ""


def main():
    tool = "tool"
    try:
        event = json.load(sys.stdin)
        tool = str(event.get("tool") or tool)[:40] if isinstance(event, dict) else tool
        # Before the event is checked: a command line it can't read refuses every call rather than hold to nothing.
        own, shell = arguments(sys.argv[1:])
        held, _, protect = guard.hook_args(own)
        refused, reason = verdict(event, held, shell, protect)
    except Exception:
        refused, reason = True, UNREADABLE.format(tool)
    if refused:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
