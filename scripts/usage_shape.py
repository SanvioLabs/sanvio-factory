#!/usr/bin/env python3
"""The only shapes usage may leave this machine in: bundle v2 and the heartbeat (SPEC-004).

    problems(obj)   # [] when obj is a bundle or a heartbeat in exactly this shape, else every way it isn't

export.py checks a bundle against this before writing it, send_usage.py again before sending it, and the
store's validator a third time when it lands, all from this one file. A key not named here is a problem,
at every level, so a field added somewhere else can't ride along.

Every key also has to serve one of the questions the store answers (SPEC-004, *The questions the store
answers*), or be envelope: what's needed to read, order or de-duplicate any bundle. SERVES says which, and
tests/test_usage_shape.py fails on a key it doesn't list.

Values are checked as tightly as the store reads them: a node, user or id is letters, digits, dot, dash
and underscore (safe_name() makes one), a name chosen at run time (a skill, a rule, a project's label) is
at most 100 characters of a short set (tidy() folds any other into "other"), a day is a real date, a time is
UTC to the second, and a whole number fits in 53 bits. So one odd bundle can't break the store's views.

Standard library only, and nothing that opens a network connection or a process: the store's validator
packages this file as it is.
"""
import datetime
import re

V = 2

QUESTIONS = {
    "RQ-1": "Which skills, agents and slash commands did the team use, and which went unused?",
    "RQ-2": "What does a merged pull request cost, by project and by agent?",
    "RQ-3": "How many fix rounds does an issue take, by agent, reviewer and factory version?",
    "RQ-4": "Where does the guard refuse or ask most, and which asks do people always say yes to?",
    "RQ-5": "Is every node's loop running, and when did each last report?",
    "RQ-6": "Which shell commands do agents run most, and which get refused or asked about?",
    "RQ-8": "What is each node's loop working on now, at which step, and where can someone review it?",
    "RQ-9": "How many pull requests does the loop open, and how many get merged or closed, by project?",
    "RQ-10": "What did each node's loop work on through the day, step by step?",
    "RQ-11": "Which Claude plan does each node sign in on, and which model does each of its loops run?",
}


class Check:
    """One value's rule. problems() appends to out a line per way value breaks it."""

    def check(self, value, path, out):
        raise NotImplementedError


class Kind(Check):
    def __init__(self, name, test):
        self.name, self.test = name, test

    def check(self, value, path, out):
        if not self.test(value):
            out.append("{}: expected {}".format(path, self.name))


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


STR = Kind("text", lambda v: isinstance(v, str))
INT = Kind("a whole number", lambda v: isinstance(v, int) and not isinstance(v, bool) and abs(v) < 2 ** 53)
NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}\Z")
LABEL_RE = re.compile(r"[A-Za-z0-9:_./@ -]{1,100}\Z")
TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")
NAME = Kind("a name of letters, digits, dot, dash and underscore, at most 64", lambda v: isinstance(v, str)
            and bool(NAME_RE.match(v)))
LABEL = Kind("a label of at most 100 letters, digits, spaces and :_./@-", lambda v: isinstance(v, str)
             and bool(LABEL_RE.match(v)))
TS = Kind("a UTC time, YYYY-MM-DDTHH:MM:SSZ", lambda v: isinstance(v, str) and bool(TS_RE.match(v)))
REPO_RE = re.compile(r"[A-Za-z0-9._-]{1,100}/[A-Za-z0-9._-]{1,100}\Z")
REPO = Kind("a GitHub repository as owner/name", lambda v: isinstance(v, str) and bool(REPO_RE.match(v)))
# A word from the agent's own login or usage records: a plan or tier such as max_20x, a sign-in method such as
# claude.ai, or a model such as claude-opus-5-5 or opus[1m]. Never an email, an organization or an id.
WORD_RE = re.compile(r"[a-z0-9_.-]{1,40}\Z")
WORD = Kind("a lowercase word of at most 40 letters, digits and _.-", lambda v: isinstance(v, str)
            and bool(WORD_RE.match(v)))
MODEL_RE = re.compile(r"[A-Za-z0-9._:\[\]-]{1,80}\Z")
MODEL = Kind("a model name of at most 80 letters, digits and ._:[]-", lambda v: isinstance(v, str)
             and bool(MODEL_RE.match(v)))
STEPS = ("SHAPE", "BUILD", "TEST", "VALIDATE", "SCALE", "")  # the loop's steps, and "" before the first


def _day(value):
    if not isinstance(value, str) or not re.match(r"\d{4}-\d{2}-\d{2}\Z", value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


DAY = Kind("a date, YYYY-MM-DD", _day)


def safe_name(value):
    """value as a NAME: anything outside the set becomes _, cut to 64. The sender, the export and the store's
    validator all use this, so a node called "Pat's Mac" is Pat_s_Mac everywhere."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(value))[:64] or "unknown"


def tidy(counts):
    """A {name: count} with every name a LABEL: any other folds into "other"."""
    out = {}
    for name, n in counts.items():
        key = name if isinstance(name, str) and LABEL_RE.match(name) else "other"
        out[key] = out.get(key, 0) + n
    return out
NUM = Kind("a number", _number)
BOOL = Kind("true or false", lambda v: isinstance(v, bool))


def _jsonish(value, depth=0):
    """A scalar, or a list of them, nested at most four deep, and never an object."""
    if value is None or isinstance(value, (str, bool)) or _number(value):
        return True
    return isinstance(value, list) and depth < 4 and all(_jsonish(item, depth + 1) for item in value)


FLAT = Kind("a value or a list, never an object", _jsonish)


class Maybe(Check):
    def __init__(self, inner):
        self.inner = inner

    def check(self, value, path, out):
        if value is not None:
            self.inner.check(value, path, out)


class Optional(Check):
    """A key Obj lets be absent, so a sender from before the key existed still passes."""

    def __init__(self, inner):
        self.inner = inner

    def check(self, value, path, out):
        self.inner.check(value, path, out)


class OneOf(Check):
    def __init__(self, *values):
        self.values = values

    def check(self, value, path, out):
        if value not in self.values:
            out.append("{}: expected one of {}".format(path, ", ".join(map(str, self.values))))


class ListOf(Check):
    def __init__(self, inner):
        self.inner = inner

    def check(self, value, path, out):
        if not isinstance(value, list):
            out.append("{}: expected a list".format(path))
            return
        for i, item in enumerate(value):
            self.inner.check(item, "{}[{}]".format(path, i), out)


class MapOf(Check):
    """Names chosen at run time (a skill's name, a project's label) to values of one kind."""

    def __init__(self, inner):
        self.inner = inner

    def check(self, value, path, out):
        if not isinstance(value, dict):
            out.append("{}: expected an object".format(path))
            return
        for name, item in value.items():
            if not isinstance(name, str) or not LABEL_RE.match(name):
                out.append("{}: a name that isn't a label".format(path))
            self.inner.check(item, "{}.{}".format(path, name), out)


class Obj(Check):
    """Exactly these keys: one missing, or one more, is a problem."""

    def __init__(self, keys):
        self.keys = keys

    def check(self, value, path, out):
        if not isinstance(value, dict):
            out.append("{}: expected an object".format(path or "the file"))
            return
        prefix = path + "." if path else ""
        for name in sorted(set(value) - set(self.keys)):
            out.append("{}{}: not a key this shape allows".format(prefix, name))
        for name, rule in self.keys.items():
            if name not in value:
                if not isinstance(rule, Optional):
                    out.append("{}{}: missing".format(prefix, name))
            else:
                rule.check(value[name], prefix + name, out)


FACTORY = Obj({"commit": Maybe(STR), "changelog": Maybe(DAY)})
LOOP_RUN_KEYS = ("v", "run", "issue", "project", "started", "ended", "outcome", "rounds", "tests", "verdicts",
                 "fix_reasons", "tests_changed", "tokens", "cost_usd", "agent", "reviewer")


class Pair(Check):
    """A two-item list: a step a run worked at, or "" for the moment the run ended, and that moment in UTC (RQ-10)."""

    def check(self, value, path, out):
        if not isinstance(value, list) or len(value) != 2:
            out.append("{}: expected [step, start]".format(path))
            return
        OneOf(*STEPS).check(value[0], path + "[0]", out)
        TS.check(value[1], path + "[1]", out)


# Each step a run worked at and when it began, in order, then ["", when the run ended], all in UTC: export.py turns
# the loop's own clock into UTC on the machine that knows its zone. Optional, so a line from before #862 still
# passes, and export.py leaves the key out of such a line rather than sending it as null.
STEP_PAIRS = ListOf(Pair())
LOOP_RUN = Obj(dict({key: FLAT for key in LOOP_RUN_KEYS}, steps=Optional(STEP_PAIRS)))
LOOP_CONFIG = Obj({"agent": Maybe(STR), "reviewer": Maybe(STR), "max_workers": Maybe(INT),
                   "max_rounds": Maybe(INT), "max_issue_tokens": Maybe(INT)})
USAGE = Obj({"sessions": INT, "log_off": INT, "skills": MapOf(INT), "agents": MapOf(INT),
             "commands": MapOf(INT), "guard_deny": MapOf(INT), "guard_ask": MapOf(INT),
             "ask_approved": MapOf(INT)})
VERDICTS = ("ran", "refused", "asked")
COMMAND = Obj({"ts": TS, "session": STR, "verdict": OneOf(*VERDICTS), "text": STR, "redactions": INT})

BUNDLE_KEYS = {
    "v": OneOf(V), "kind": OneOf("bundle"), "mode": OneOf("general", "detailed"),
    "exported": DAY, "since": DAY, "period": Obj({"first": DAY, "last": DAY}),
    "user": NAME, "node": NAME, "factory": FACTORY, "loop_config": MapOf(LOOP_CONFIG),
    "chain_head": Maybe(STR), "bundle_id": NAME, "loop": ListOf(LOOP_RUN), "usage": USAGE,
}
DETAILED_KEYS = {"commands": ListOf(COMMAND)}  # in a detailed bundle only, and required there

# An issue a loop is working on: its number, step and round, its pull request's number once it has one,
# when the step began, and its tokens so far. Numbers and names only: never its title or text.
WORK = Obj({"issue": INT, "step": OneOf(*STEPS), "round": INT, "max_rounds": Maybe(INT), "pr": Maybe(INT),
            "since": Maybe(TS), "tokens": Maybe(INT)})
# A pull request a loop opened: its issue and number, whether it's open, merged or closed, when it was opened and
# GitHub's time it was merged or closed. Numbers and times only.
PULL = Obj({"issue": INT, "pr": INT, "state": OneOf("open", "merged", "closed"), "opened": Maybe(TS),
            "closed": Maybe(TS)})
LOOP_BEAT = Obj({"label": LABEL, "alive": BOOL, "on_purpose": Optional(BOOL), "waiting": INT, "issue": Maybe(INT), "tokens": Maybe(INT),
                 "budget": Maybe(INT), "repo": Optional(Maybe(REPO)), "work": Optional(ListOf(WORK)),
                 "prs": Optional(ListOf(PULL)), "model": Optional(Maybe(MODEL))})
# The machine's Claude login (RQ-11): how it signs in, its plan and its tier, as `claude auth status` names them.
CLAUDE = Obj({"method": Maybe(WORD), "plan": Maybe(WORD), "tier": Maybe(WORD)})
HEARTBEAT_KEYS = {"v": OneOf(V), "kind": OneOf("heartbeat"), "node": NAME, "ts": TS, "factory": FACTORY,
                  "loops": ListOf(LOOP_BEAT), "claude": Optional(Maybe(CLAUDE))}

ENVELOPE = "envelope: needed to read, order or de-duplicate any bundle"
SERVES = {
    "v": [ENVELOPE], "kind": [ENVELOPE], "mode": [ENVELOPE], "exported": [ENVELOPE], "since": [ENVELOPE],
    "period": [ENVELOPE], "period.first": [ENVELOPE], "period.last": [ENVELOPE], "bundle_id": [ENVELOPE],
    "chain_head": ["envelope: shows a bundle edited or missing between sends (REQ-016)"],
    "ts": [ENVELOPE, "RQ-5"],
    "user": ["RQ-1", "RQ-4"], "node": ["RQ-5", "RQ-2"],
    "factory": ["RQ-3"], "factory.commit": ["RQ-3"], "factory.changelog": ["RQ-3"],
    "loop_config": ["RQ-2", "RQ-3"], "loop_config.agent": ["RQ-2", "RQ-3"],
    "loop_config.reviewer": ["RQ-3"], "loop_config.max_workers": ["RQ-5"],
    "loop_config.max_rounds": ["RQ-3"], "loop_config.max_issue_tokens": ["RQ-2", "RQ-5"],
    "loop": ["RQ-2", "RQ-3"],
    "loop.v": [ENVELOPE], "loop.run": [ENVELOPE], "loop.issue": ["RQ-2", "RQ-3"], "loop.project": ["RQ-2"],
    "loop.started": ["RQ-2"], "loop.ended": ["RQ-2"], "loop.outcome": ["RQ-2", "RQ-3"],
    "loop.rounds": ["RQ-3"], "loop.tests": ["RQ-3"], "loop.verdicts": ["RQ-3"], "loop.fix_reasons": ["RQ-3"],
    "loop.tests_changed": ["RQ-3"], "loop.tokens": ["RQ-2"], "loop.cost_usd": ["RQ-2"],
    "loop.agent": ["RQ-2", "RQ-3"], "loop.reviewer": ["RQ-3"], "loop.steps": ["RQ-10"],
    "usage": ["RQ-1", "RQ-4"], "usage.sessions": ["RQ-1"], "usage.log_off": ["RQ-1"],
    "usage.skills": ["RQ-1"], "usage.agents": ["RQ-1"], "usage.commands": ["RQ-1"],
    "usage.guard_deny": ["RQ-4"], "usage.guard_ask": ["RQ-4"], "usage.ask_approved": ["RQ-4"],
    "commands": ["RQ-6"], "commands.ts": ["RQ-6"], "commands.session": ["RQ-6"],
    "commands.verdict": ["RQ-6"], "commands.text": ["RQ-6"], "commands.redactions": ["RQ-6"],
    "loops": ["RQ-5"], "loops.label": ["RQ-5"], "loops.alive": ["RQ-5"], "loops.on_purpose": ["RQ-5"], "loops.waiting": ["RQ-5"],
    "loops.issue": ["RQ-5"], "loops.tokens": ["RQ-5", "RQ-2"], "loops.budget": ["RQ-5"],
    "loops.repo": ["RQ-8"], "loops.work": ["RQ-8"], "loops.work.issue": ["RQ-8"], "loops.work.step": ["RQ-8"],
    "loops.work.round": ["RQ-8"], "loops.work.max_rounds": ["RQ-8"], "loops.work.pr": ["RQ-8"],
    "loops.work.since": ["RQ-8"], "loops.work.tokens": ["RQ-8"],
    "loops.prs": ["RQ-9"], "loops.prs.issue": ["RQ-9"], "loops.prs.pr": ["RQ-9"], "loops.prs.state": ["RQ-9"],
    "loops.prs.opened": ["RQ-9"], "loops.prs.closed": ["RQ-9"], "loops.model": ["RQ-11"],
    "claude": ["RQ-11"], "claude.method": ["RQ-11"], "claude.plan": ["RQ-11"], "claude.tier": ["RQ-11"],
}


def _walk(keys, prefix, out):
    for name, rule in keys.items():
        out.add(prefix + name)
        inner = rule
        while isinstance(inner, (ListOf, MapOf, Maybe, Optional)):
            inner = inner.inner
        if isinstance(inner, Obj):
            _walk(inner.keys, prefix + name + ".", out)


def all_keys():
    """Every key either shape names, nested ones as parent.child."""
    out = set()
    for keys in (BUNDLE_KEYS, DETAILED_KEYS, HEARTBEAT_KEYS):
        _walk(keys, "", out)
    return out


def problems(obj):
    """Every way obj isn't a v2 bundle or heartbeat. [] means it's exactly one."""
    if not isinstance(obj, dict):
        return ["the file: expected an object"]
    out = []
    kind = obj.get("kind")
    if kind == "heartbeat":
        Obj(HEARTBEAT_KEYS).check(obj, "", out)
    elif kind == "bundle":
        keys = dict(BUNDLE_KEYS, **DETAILED_KEYS) if obj.get("mode") == "detailed" else BUNDLE_KEYS
        Obj(keys).check(obj, "", out)
    else:
        out.append("kind: expected bundle or heartbeat")
    return out
