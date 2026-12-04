#!/usr/bin/env python3
"""Gemini guard: guard.py's rules, before every tool call a Gemini CLI session scripts/loop.py started makes.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory

A named gemini build or tester in loop.json (gemini or gemini:<model>) runs Gemini CLI with a settings file the loop
writes for that one session, whose BeforeTool hook is this file (Loop.gemini_settings() in scripts/loop.py). It
reads Gemini CLI's event, puts each path or command in it to guard.decide() as the Claude Code call that does the
same thing, and refuses the call when any of them is refused:

    read_file          its file_path, as Read
    write_file         its file_path, as Write
    replace            its file_path, as Edit
    glob               its pattern and dir_path, as Glob
    grep_search        its dir_path and include_pattern, as Grep's path and glob
    list_directory     its dir_path, as a Glob of *
    run_shell_command  its command, as Bash, in its dir_path, and only a command a --shell pattern matches whole

Any other tool is refused, an MCP server's included: the session's settings give it these and no other, so another
name means something else added it. A refusal is exit code 2 with the reason on stderr, which Gemini CLI gives the
agent as the tool's error. A call guard.py would put to a person is refused, since nobody is watching a loop session.

The loop names the issue's worktree and the clone's .git on the hook command, each after a --confine, and the
calls are held to them as guard.py holds a caller project's claude build: no file tool reaches outside them, no
write lands in the clone's .git, and a shell command naming a path outside them is refused. Each --shell is a
regular expression a shell command must match whole, the test command and git rm, as the loop's
gemini_shell_patterns() gives them: with none, the shell is refused.

It also refuses a write, from a file tool or the shell, to a .gemini folder or anywhere under ~/.gemini: Gemini CLI
loads settings, hooks and an .env from a trusted folder's .gemini/, and the user's own from ~/.gemini, so a build
that wrote one could choose the next session's tools and hooks.

Gemini CLI lets a call through when its hook exits 1 or runs past its timeout (its hook runner, 0.71.1), so
anything this file can't read or check is refused here, and the loop's hook command exits 2 when this file
can't start.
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

# A .gemini folder anywhere in a path, by its parts. Casefolded: the Mac's disk takes .GEMINI for .gemini.
GEMINI_CONTROL = re.compile(r"(^|/)\.gemini(/|$)", re.IGNORECASE)
# The same folder named in a shell command. Best effort, as guard.py's shell checks are: a cd or a variable gets
# past it.
GEMINI_CONTROL_SHELL = re.compile(r"\.gemini\b", re.IGNORECASE)
GEMINI_HOME = os.path.realpath(os.path.join(os.path.expanduser("~"), ".gemini"))
GEMINI_REFUSED = ("{} is where Gemini CLI finds its settings, hooks and keys, and a loop agent doesn't change "
                  "those. Say what you needed in your report.")
UNKNOWN_TOOL = ("{} isn't one of the tools the loop gives a Gemini session (read_file, write_file, replace, glob, "
                "grep_search, list_directory and run_shell_command), so the guard can't check it.")
SHELL_REFUSED = ("This session's shell runs only the commands the loop allows it (git rm, and the test command "
                 "when the build runs tests), with plain arguments: no chaining, pipes, redirects or substitution. "
                 "Use the file tools for everything else.")
NO_SHELL = "This session has no shell. Use the file tools."
UNREADABLE = "The guard couldn't read this {} call, and a loop agent's calls run only once checked."


def as_claude(event):
    """The Claude Code PreToolUse events that stand for Gemini CLI's event, one for each path or command it
    carries. Raises ValueError for a call this can't read, and LookupError, carrying the tool's name, for a tool
    it doesn't know."""
    tool = event.get("tool_name")
    data = event.get("tool_input")
    if not isinstance(tool, str) or not isinstance(data, dict):
        raise ValueError("no tool_name or tool_input")
    cwd = event.get("cwd") or os.getcwd()

    def one(name, **tool_input):
        return {"tool_name": name, "tool_input": tool_input, "cwd": cwd}

    def text(key, required=True):
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
        if required:
            raise ValueError("a {} with no {}".format(tool, key))
        return None

    if tool in ("read_file", "write_file", "replace"):
        return [one({"read_file": "Read", "write_file": "Write", "replace": "Edit"}[tool], file_path=text("file_path"))]
    if tool == "glob":
        call = {"pattern": text("pattern")}
        if text("dir_path", False):
            call["path"] = data["dir_path"]
        return [one("Glob", **call)]
    if tool == "grep_search":
        call = {"pattern": text("pattern")}
        if text("dir_path", False):
            call["path"] = data["dir_path"]
        if text("include_pattern", False):
            call["glob"] = data["include_pattern"]
        return [one("Grep", **call)]
    if tool == "list_directory":
        return [one("Glob", pattern="*", path=text("dir_path"))]
    if tool == "run_shell_command":
        call = one("Bash", command=text("command"))
        where = text("dir_path", False)
        if where:
            call["cwd"] = os.path.join(cwd, where)
        return [call]
    raise LookupError(tool)


def gemini_control(event):
    """The path or command, when event is a write to a folder whose files choose a Gemini session's tools, else
    None."""
    tool, data = event["tool_name"], event["tool_input"]
    if tool in ("Write", "Edit"):
        path = data["file_path"]
        full = os.path.realpath(os.path.join(event["cwd"], os.path.expanduser(path)))
        folded, home = full.casefold(), GEMINI_HOME.casefold()
        if GEMINI_CONTROL.search(full.replace(os.sep, "/")) or folded == home or folded.startswith(home + os.sep):
            return path
    if tool == "Bash" and GEMINI_CONTROL_SHELL.search(data["command"]):
        return "That command"
    return None


def shell_args(args):
    """(the --shell patterns, everything else) from the hook's command line."""
    patterns, rest = [], []
    args = list(args)
    while args:
        word = args.pop(0)
        if word == "--shell":
            if not args or not args[0]:
                raise ValueError("--shell needs a pattern")
            patterns.append(re.compile(args.pop(0)))
        else:
            rest.append(word)
    return patterns, rest


def verdict(event, held=None, shell=()):
    """(refused, reason): whether the Gemini call event may run, and why not, held to the folders in held when it
    names any, as guard.py holds a caller's build, its shell to the patterns in shell. Raises when guard.py didn't
    load."""
    if guard is None:
        raise RuntimeError("guard.py didn't load")
    try:
        calls = as_claude(event)
    except LookupError as err:
        return True, UNKNOWN_TOOL.format(err.args[0])
    for call in calls:
        named = gemini_control(call)
        if named:
            return True, GEMINI_REFUSED.format(named)
        if call["tool_name"] == "Bash":
            if not shell:
                return True, NO_SHELL
            command = call["tool_input"]["command"].strip()
            if not any(pattern.fullmatch(command) for pattern in shell):
                return True, SHELL_REFUSED
        decided = guard.decide(call, held)
        if decided is None or decided[0] == "allow":
            continue
        if decided[0] == "update":  # the call doesn't run changed, so it doesn't run
            return True, guard.HEADLESS_UNCHECKED
        return True, decided[1]
    return False, ""


def main():
    tool = "tool"
    try:
        event = json.load(sys.stdin)
        tool = str(event.get("tool_name") or tool) if isinstance(event, dict) else tool
        # Before the event is checked: a command line it can't read refuses every call rather than hold to nothing.
        shell, rest = shell_args(sys.argv[1:])
        refused, reason = verdict(event, guard.confined_folders(rest), shell)
    except Exception:
        refused, reason = True, UNREADABLE.format(tool)
    if refused:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
