#!/usr/bin/env python3
"""Goose guard: guard.py's rules, before every tool call a Goose build scripts/loop.py started makes.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory

A named goose build or tester in loop.json (goose:ollama/<model>) runs as `goose run`, with a Goose home folder the
loop makes for that one session (GOOSE_PATH_ROOT, Loop.goose_env() in scripts/loop.py). The only thing in it is a
plugin whose PreToolUse hook is this file, with on_failure: block. Goose hands it the call on stdin, and each one goes
to guard.decide() as the Claude Code call that does the same thing:

    shell       its command, as Bash, in the session's working_dir; and the whole command must match one of the
                --shell patterns: read-only commands on plain arguments (Goose has no tool that reads a file, so its
                agent reads with cat, head, sed -n and the like), and for a build git rm and the test command
    write       its path and content, as Write
    edit        its path and the text it swaps, as Edit
    tree        its path, as Glob

Any other tool is refused: load_skill, read_image, and anything an extension the loop didn't start would add. A
refusal prints Goose's block with the reason, which Goose gives the agent; an allow prints Goose's allow. Both exit 0,
and nothing else this file runs can print to stdout, since Goose takes empty output from a hook that exited 0 as an
allow (measured on 1.63.0). There's no "ask": a call guard.py would put to a person is refused, since nobody is
watching.

The loop names the issue's worktree and the clone's .git, each after a --confine, and the calls are held to them as
guard.py holds a caller project's claude build. It also refuses a write, from a file tool or the shell, to where Goose
finds plugins and plugin settings (.agents and .config/goose, in any folder) or to a Goose home folder, the session's
own included: Goose loads those from the session's folder with no trust step, and a plugin there can switch this hook
off or run commands of its own. The loop refuses a worktree that holds either, so this is the second of two locks.

For a metric-mode try the loop also names each of the metric's protected paths after a --protect, and a write to one,
or to anything under it, is refused as guard.py refuses it (#1180).

Goose refuses a call when this hook fails, times out or prints something it can't read, with on_failure: block. This
file answers within its own deadline anyway, and anything it can't read or check is refused.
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

# Seconds this file takes at most before it refuses the call. The loop gives the hook a timeout well above it.
DEADLINE = 20
# A Goose file or folder whose contents choose a session's plugins and hooks, by a path's parts.
GOOSE_CONTROL = re.compile(r"(^|/)(\.agents|\.config/goose)(/|$)", re.IGNORECASE)
# The same named in a shell command. Best effort, as guard.py's shell checks are: a cd or a variable gets past it.
GOOSE_CONTROL_SHELL = re.compile(r"\.agents\b|\.config/goose\b|GOOSE_PATH_ROOT", re.IGNORECASE)
GOOSE_REFUSED = ("{} is where Goose finds a session's plugins and hooks, and a loop agent doesn't change those. "
                 "Say what you needed in your report.")
UNKNOWN_TOOL = ("{} isn't one of the tools the loop gives a Goose build (shell, write, edit and tree), so the guard "
                "can't check it.")
SHELL_REFUSED = ("{} isn't a command the loop lets a Goose build run: reading with cat, head, tail, sed -n, wc, nl, ls "
                 "or grep on plain arguments, git rm with plain arguments, and the test command where the build runs "
                 "the tests.")
UNREADABLE = "The guard couldn't read this {} call, and a loop agent's calls run only once checked."
TOO_SLOW = "The guard couldn't check this call in time, and a loop agent's calls run only once checked."
TOOLS = ("shell", "write", "edit", "tree")


def arguments(args):
    """(guard.py's own arguments, the --shell patterns) from this file's command line. Raises ValueError for anything
    else, so main() refuses every call rather than hold to nothing."""
    own, shell = [], []
    rest = list(args)
    while rest:
        flag = rest.pop(0)
        if flag not in ("--confine", "--protect", "--shell") or not rest or not rest[0].strip():
            raise ValueError("goose_guard.py takes only --confine <folder>, --protect <path> and --shell <pattern>")
        value = rest.pop(0)
        if flag in ("--confine", "--protect"):
            own += [flag, value]
        else:
            re.compile(value)
            shell.append(value)
    return own, shell


def as_claude(event):
    """The Claude Code PreToolUse event that stands for Goose's call. Raises ValueError for a call this can't read,
    and LookupError, carrying the tool's name, for a tool it doesn't know. A relative path resolves against the
    session's working_dir, never this file's own folder, which is where Goose runs it."""
    tool = event.get("tool_name")
    data = event.get("tool_input")
    if not isinstance(tool, str) or not isinstance(data, dict):
        raise ValueError("no tool or input")
    if tool not in TOOLS:
        raise LookupError(tool)
    cwd = event.get("working_dir")
    if not isinstance(cwd, str) or not os.path.isabs(cwd):
        raise ValueError("no working_dir")

    def one(name, **tool_input):
        return {"tool_name": name, "tool_input": tool_input, "cwd": cwd}

    def text(key, required=True):
        value = data.get(key)
        if isinstance(value, str) and (value or not required):
            return value
        if required:
            raise ValueError("a {} with no {}".format(tool, key))
        return None

    if tool == "write":
        return one("Write", file_path=text("path"), content=text("content", required=False) or "")
    if tool == "edit":
        return one("Edit", file_path=text("path"), old_string=text("before", required=False) or "",
                   new_string=text("after", required=False) or "")
    if tool == "shell":
        return one("Bash", command=text("command"))
    return one("Glob", path=text("path", required=False) or cwd, pattern="**")


def goose_homes():
    """The Goose home folders a write mustn't reach, resolved: the session's own, GOOSE_PATH_ROOT."""
    homes = []
    if os.environ.get("GOOSE_PATH_ROOT"):
        homes.append(os.environ["GOOSE_PATH_ROOT"])
    return tuple(os.path.realpath(home) for home in homes)


def goose_control(event):
    """The path or command, when event is a write to where Goose finds a session's plugins and hooks, else None."""
    tool, data = event["tool_name"], event["tool_input"]
    if tool in ("Write", "Edit"):
        path = data["file_path"]
        full = os.path.realpath(os.path.join(event["cwd"], os.path.expanduser(path)))
        folded = full.casefold()  # the Mac's disk takes .Agents for .agents
        if GOOSE_CONTROL.search(full.replace(os.sep, "/")) or any(
                folded == home.casefold() or folded.startswith(home.casefold() + os.sep) for home in goose_homes()):
            return path
    if tool == "Bash" and GOOSE_CONTROL_SHELL.search(data["command"]):
        return "That command"
    return None


def shell_refused(command, patterns):
    """The reason a shell call is refused by the --shell patterns, else None: the whole command must match one."""
    if not any(re.fullmatch(pattern, command.strip()) for pattern in patterns):
        return SHELL_REFUSED.format("`{}`".format(command.strip()[:200]))
    return None


def verdict(event, held=None, shell=(), protect=()):
    """(refused, reason): whether the Goose call event may run, and why not, held to the folders in held when it
    names any, as guard.py holds a caller's build, and a shell call to the patterns in shell, with no write to a path
    in protect. Raises when guard.py didn't load."""
    if guard is None:
        raise RuntimeError("guard.py didn't load")
    try:
        call = as_claude(event)
    except LookupError as err:
        return True, UNKNOWN_TOOL.format(err.args[0])
    named = goose_control(call)
    if named:
        return True, GOOSE_REFUSED.format(named)
    if call["tool_name"] == "Bash":
        why = shell_refused(call["tool_input"]["command"], shell)
        if why:
            return True, why
    decided = guard.decide(call, held, protect=protect)
    if decided is None or decided[0] == "allow":
        return False, ""
    if decided[0] == "update":  # Goose can't run the input changed, so the call doesn't run changed or not
        return True, guard.HEADLESS_UNCHECKED
    return True, decided[1]


def answer(out, refused, reason=""):
    """Write Goose's answer to out, one line of JSON, and give the exit code, 0. Goose takes empty output from a hook
    that exited 0 as an allow, so an answer is always written, and it is the only thing written to out."""
    decision = {"decision": "block", "reason": reason} if refused else {"decision": "allow"}
    out.write(json.dumps(decision) + "\n")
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
