#!/usr/bin/env python3
"""OpenCode session guard: guard.py's rules, before every tool call in an OpenCode session a person started.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory

.opencode/plugins/factory-guard/ hands this file each call as JSON on stdin:

    {"tool": "shell", "input": {"command": "ls", "workdir": "..."}, "cwd": "<the session's folder>"}

It prints {"effect": "allow" | "ask" | "deny", "message": "..."}. opencode_guard.py does the same job for the
loop's own OpenCode builds, which are held to one worktree and a few commands, with nobody to ask. Here a person is
there, so what guard.py would ask in Claude Code is asked in OpenCode:

    read, write, edit, glob, grep, shell    checked by guard.decide() as the Claude Code call that does the same
    patch                                   each file it names, as an Edit
    CHANGES_NOTHING_HERE                    allowed, as OpenCode allows them itself
    any other tool, a connector's included  asked. OpenCode joins a connector's name and its tool's into one, so
                                            guard.py's connector rules can't be read from it

Your own OpenCode permission rules still apply after an "allow" here.

A write to an opencode.json or .opencode/ file, or under OpenCode's own folders, is asked: those choose what this
guard sees. A call this can't read is refused, and so is one it fails on.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import guard  # noqa: E402 (the import needs this folder on the path first)
    import opencode_guard  # noqa: E402 (as above)
except Exception:  # with either missing nothing is checked, so verdict() raises and main() refuses every call
    guard = opencode_guard = None

# OpenCode's own tools that touch no file and run no command: a question to the person, a skill's text, a subagent
# (whose own calls each come here), and the web reads.
CHANGES_NOTHING_HERE = ("question", "skill", "subagent", "webfetch", "websearch")
PATCH_FILE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", re.MULTILINE)
CONTROL_ASK = ("{} is where OpenCode finds a session's permissions and plugins, the factory's guard among them. "
               "A human says yes to each change.")
UNKNOWN_ASK = "{} isn't a tool the factory's guard knows, so a human says yes to each call."
UNREADABLE = "The factory's guard couldn't read this {} call, so it's refused."
RANK = {"allow": 0, "ask": 1, "deny": 2}


def as_claude(tool, data, cwd):
    """The Claude Code calls that stand for OpenCode's. Raises ValueError for a call this can't read."""
    if tool != "patch":
        calls = opencode_guard.as_claude({"tool": tool, "input": data, "action": opencode_guard.ACTIONS[tool],
                                          "cwd": cwd})
        return [dict(call, cwd=os.path.join(cwd, call["cwd"])) for call in calls]  # a workdir may be relative
    paths = PATCH_FILE.findall(data["patchText"]) if isinstance(data.get("patchText"), str) else []
    if not paths:
        raise ValueError("a patch that names no file")
    return [{"tool_name": "Edit", "tool_input": {"file_path": path}, "cwd": cwd} for path in paths]


def judge(call):
    """(effect, message) for one Claude Code call."""
    decided = guard.decide(call)
    effect, message = decided if decided else ("allow", "")
    if effect not in RANK:  # guard.py's "update" rewrites a headless run's input, and nothing here can
        effect, message = "deny", guard.HEADLESS_UNCHECKED
    named = opencode_guard.opencode_control(call)
    if named and effect == "allow":
        return "ask", CONTROL_ASK.format(named)
    return effect, message if effect != "allow" else ""


def verdict(event):
    """(effect, message) for OpenCode's call: the strictest answer any part of it gets."""
    if guard is None or opencode_guard is None or opencode_guard.guard is None:
        raise RuntimeError("guard.py didn't load")
    tool, data, cwd = event.get("tool"), event.get("input"), event.get("cwd")
    if not isinstance(tool, str) or not tool or not isinstance(data, dict) or not isinstance(cwd, str) or not cwd:
        raise ValueError("no tool, input or cwd")
    if tool in CHANGES_NOTHING_HERE:
        return "allow", ""
    if tool != "patch" and tool not in opencode_guard.ACTIONS:
        return "ask", UNKNOWN_ASK.format(tool[:80])
    return max((judge(call) for call in as_claude(tool, data, cwd)), key=lambda answer: RANK[answer[0]])


def main():
    tool = "tool"
    try:
        event = json.load(sys.stdin)
        tool = str(event.get("tool") or tool)[:40]
        effect, message = verdict(event)
    except Exception:
        effect, message = "deny", UNREADABLE.format(tool)
    print(json.dumps({"effect": effect, "message": message}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
