#!/usr/bin/env python3
"""Copilot guard: guard.py's rules, before every tool call a GitHub Copilot CLI build scripts/loop.py started makes.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory

A named copilot build or tester in loop.json (copilot:<model> or copilot:ollama/<model>) runs as `copilot -p`, with
a Copilot home folder the loop makes for that one session (Loop.copilot_env() in scripts/loop.py). The only thing in
it is a hook file naming this file as the session's PreToolUse hook. Copilot hands it the call on stdin under Claude
Code's own names, and each one goes to guard.decide() as the Claude Code call that does the same thing:

    Read      Copilot's view: its path, as Read
    Write     Copilot's create: its path and text, as Write
    Edit      Copilot's edit: its path and the text it swaps, as Edit
    Bash      Copilot's bash: its command, as Bash; and the whole command must match one of the --shell patterns
              (mkdir -p, and for a build git rm and the test command), so `git rm a && curl ...` or
              `git rm $(curl ...)` isn't a git rm
    Grep      Copilot's grep: its pattern, path and glob, as Grep
    Glob      Copilot's glob: its pattern and path, as Glob

Any other tool is refused: the loop runs Copilot with --available-tools naming these six and no other, so another
name means the call isn't one the loop gave the agent. A refusal prints Copilot's deny with the reason, which
Copilot gives the agent, and exits 0: measured, an exit of 2 denies too but gives the agent only "hook exited with
code 2". Nothing else this file runs can print to stdout, so the answer is always one line of JSON. There's no
"ask": a call guard.py would put to a person is refused, since nobody is watching.

The loop names the issue's worktree and the clone's .git, each after a --confine, and the calls are held to them as
guard.py holds a caller project's claude build. It also refuses a write, from a file tool or the shell, to where
Copilot finds a repository's hooks and settings (.github/hooks, .github/copilot, .claude/settings*.json) or to a
Copilot home folder, the session's own included: a session that wrote one there could choose the next session's
hooks. The loop never trusts the worktree, so Copilot doesn't load a repository's hooks anyway; this is the second
of two locks.

For a metric-mode try the loop also names each of the metric's protected paths after a --protect, and a write to one,
or to anything under it, is refused as guard.py refuses it (#1180).

Measured on Copilot CLI 1.0.125: a hook that exits non-zero denies the call, but one that times out, or prints
nothing or something that isn't JSON, lets the call fall through to Copilot's own permission rules, and those let a
read inside the session's folder run. So this file answers within its own deadline, well inside the hook's
timeoutSec, and anything it can't read or check is refused rather than left to fail.
"""
import json
import os
import re
import signal
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import guard  # noqa: E402 (the import needs this folder on the path first)
except Exception:  # a guard.py that won't load checks nothing, so verdict() raises and main() refuses every call
    guard = None

# Seconds this file takes at most before it refuses the call. The loop gives the hook a timeoutSec well above it.
DEADLINE = 20
# A Copilot file or folder whose contents choose a session's hooks or settings, by a path's parts.
COPILOT_CONTROL = re.compile(r"(^|/)(\.github/(hooks|copilot)(/|$)|\.claude/settings(\.local)?\.json$|\.copilot(/|$))",
                             re.IGNORECASE)
# The same named in a shell command. Best effort, as guard.py's shell checks are: a cd or a variable gets past it.
COPILOT_CONTROL_SHELL = re.compile(r"\.github/(hooks|copilot)\b|\.claude/settings|\.copilot\b|COPILOT_HOME",
                                   re.IGNORECASE)
COPILOT_REFUSED = ("{} is where Copilot finds a session's hooks and settings, and a loop agent doesn't change those. "
                   "Say what you needed in your report.")
UNKNOWN_TOOL = ("{} isn't one of the tools the loop gives a Copilot build (view, create, edit, bash, grep and glob), "
                "so the guard can't check it.")
SHELL_REFUSED = ("{} isn't a command the loop lets a Copilot build run: mkdir -p and git rm with plain arguments, and "
                 "the test command where the build runs the tests.")
UNREADABLE = "The guard couldn't read this {} call, and a loop agent's calls run only once checked."
TOO_SLOW = "The guard couldn't check this call in time, and a loop agent's calls run only once checked."
TOOLS = ("Read", "Write", "Edit", "Bash", "Grep", "Glob")


def arguments(args):
    """(guard.py's own arguments, the --shell patterns) from this file's command line. Raises ValueError for anything
    else, so main() refuses every call rather than hold to nothing."""
    own, shell = [], []
    rest = list(args)
    while rest:
        flag = rest.pop(0)
        if flag not in ("--confine", "--protect", "--shell") or not rest or not rest[0].strip():
            raise ValueError("copilot_guard.py takes only --confine <folder>, --protect <path> and --shell <pattern>")
        value = rest.pop(0)
        if flag in ("--confine", "--protect"):
            own += [flag, value]
        else:
            re.compile(value)
            shell.append(value)
    return own, shell


def as_claude(event):
    """The Claude Code PreToolUse event that stands for Copilot's call. Raises ValueError for a call this can't read,
    and LookupError, carrying the tool's name, for a tool it doesn't know."""
    tool = event.get("tool_name")
    data = event.get("tool_input")
    if not isinstance(tool, str) or not isinstance(data, dict):
        raise ValueError("no tool or input")
    if tool not in TOOLS:
        raise LookupError(tool)
    cwd = event.get("cwd") or os.getcwd()

    def one(name, **tool_input):
        return {"tool_name": name, "tool_input": tool_input, "cwd": cwd}

    def text(key, required=True):
        value = data.get(key)
        if isinstance(value, str) and (value or not required):
            return value
        if required:
            raise ValueError("a {} with no {}".format(tool, key))
        return None

    if tool == "Read":
        return one("Read", file_path=text("path"))
    if tool == "Write":
        return one("Write", file_path=text("path"), content=text("file_text", required=False) or "")
    if tool == "Edit":
        return one("Edit", file_path=text("path"), old_string=text("old_str", required=False) or "",
                   new_string=text("new_str", required=False) or "")
    if tool == "Bash":
        return one("Bash", command=text("command"))
    call = {key: data[key] for key in ("pattern", "path") if isinstance(data.get(key), str)}
    if "pattern" not in call:
        raise ValueError("a {} with no pattern".format(tool))
    if tool == "Grep" and isinstance(data.get("glob"), str):
        call["glob"] = data["glob"]
    return one(tool, **call)


def copilot_homes():
    """The Copilot home folders a write mustn't reach: ~/.copilot and the session's own, resolved."""
    homes = [os.path.join(os.path.expanduser("~"), ".copilot")]
    if os.environ.get("COPILOT_HOME"):
        homes.append(os.environ["COPILOT_HOME"])
    return tuple(os.path.realpath(home) for home in homes)


def copilot_control(event):
    """The path or command, when event is a write to where Copilot finds a session's hooks and settings, else None."""
    tool, data = event["tool_name"], event["tool_input"]
    if tool in ("Write", "Edit"):
        path = data["file_path"]
        full = os.path.realpath(os.path.join(event["cwd"], os.path.expanduser(path)))
        folded = full.casefold()  # the Mac's disk takes .GitHub/Hooks for .github/hooks
        if COPILOT_CONTROL.search(full.replace(os.sep, "/")) or any(
                folded == home.casefold() or folded.startswith(home.casefold() + os.sep) for home in copilot_homes()):
            return path
    if tool == "Bash" and COPILOT_CONTROL_SHELL.search(data["command"]):
        return "That command"
    return None


def shell_refused(command, patterns):
    """The reason a shell call is refused by the --shell patterns, else None: the whole command must match one."""
    if not any(re.fullmatch(pattern, command.strip()) for pattern in patterns):
        return SHELL_REFUSED.format("`{}`".format(command.strip()[:200]))
    return None


def verdict(event, held=None, shell=(), protect=()):
    """(refused, reason): whether the Copilot call event may run, and why not, held to the folders in held when it
    names any, as guard.py holds a caller's build, and a shell call to the patterns in shell, with no write to a path
    in protect. Raises when guard.py didn't load."""
    if guard is None:
        raise RuntimeError("guard.py didn't load")
    try:
        call = as_claude(event)
    except LookupError as err:
        return True, UNKNOWN_TOOL.format(err.args[0])
    named = copilot_control(call)
    if named:
        return True, COPILOT_REFUSED.format(named)
    if call["tool_name"] == "Bash":
        why = shell_refused(call["tool_input"]["command"], shell)
        if why:
            return True, why
    decided = guard.decide(call, held, protect=protect)
    if decided is None or decided[0] == "allow":
        return False, ""
    if decided[0] == "update":  # Copilot can't run the input changed, so the call doesn't run changed or not
        return True, guard.HEADLESS_UNCHECKED
    return True, decided[1]


def answer(out, refused, reason=""):
    """Write Copilot's answer to out, one line of JSON, and give the exit code, 0. Copilot runs the call only on
    allow, and takes anything that isn't one JSON line as no answer at all, so this is the only thing written to it."""
    decision = {"hookEventName": "PreToolUse", "permissionDecision": "deny" if refused else "allow"}
    if refused:
        decision["permissionDecisionReason"] = reason
    out.write(json.dumps({"hookSpecificOutput": decision}) + "\n")
    out.flush()
    return 0


def deadline(too_slow):
    """Call too_slow after DEADLINE seconds, and return what cancels it. SIGALRM where there is one; Windows has
    none, so a timer thread there."""
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, too_slow)
        signal.alarm(DEADLINE)
        return lambda: signal.alarm(0)
    timer = threading.Timer(DEADLINE, too_slow)
    timer.daemon = True
    timer.start()
    return timer.cancel


def main():
    out, sys.stdout = sys.stdout, sys.stderr  # anything else printed goes to stderr, so stdout holds only the answer

    def too_slow(*_):
        os._exit(answer(out, True, TOO_SLOW))

    stop = deadline(too_slow)
    tool = "tool"
    try:
        event = json.load(sys.stdin)
        tool = str(event.get("tool_name") or tool)[:40] if isinstance(event, dict) else tool
        # Before the event is checked: a command line it can't read refuses every call rather than hold to nothing.
        own, shell = arguments(sys.argv[1:])
        held, _, protect = guard.hook_args(own)
        refused, reason = verdict(event, held, shell, protect)
    except Exception:
        refused, reason = True, UNREADABLE.format(tool)
    stop()
    sys.stdout = out
    return answer(out, refused, reason)


if __name__ == "__main__":
    sys.exit(main())
