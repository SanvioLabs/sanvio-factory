#!/usr/bin/env python3
"""One way in and one way out for every call a caller makes to run a job (SPEC-007).

    python3 scripts/gateway.py invoke <job> --caller NAME --as chat|loop|schedule [--request ID] [--parent RUN]
                                            [--timeout SECONDS]
    python3 scripts/gateway.py at <run> <pre:STEP|post:STEP> [--field KEY=VALUE ...]
    python3 scripts/gateway.py finish <run> [--outcome done|failed] [--field KEY=VALUE ...]

A caller, such as an extension that runs named jobs, imports this or runs it. `invoke` opens a request and prints
`run <run id>`, or refuses. `finish` closes it. Between the two, in this order, every time:

    envelope  a run id, the request id, who asked
    dedupe    a request id that is open or finished is refused; a refused one isn't finished, so it can be retried
    policy    the caller's own refusals, when it passes one
    lock      another open run of the same job is refused, from every door; one older than its timeout is
              closed first as abandoned

Hooks, in SPEC-006's format (scripts/hooks.py runs them), sit around all of that: the entries in loop.json's
`hooks` whose "for" names the caller, or the caller and the job as "caller/job", then the job's own, which the caller
passes and which only add. They run at pre:handoff (a call with a parent), pre:request, pre:invoke, pre: and post:
each step the caller names (`at` runs those), post:invoke and post:request (`finish`), and during:request and
during:invoke beside a process the caller starts (`during`). A failing hook warns; one marked "on_fail": "block" at a
pre: point stops the call there, recorded as refused at that point. Each gets one JSON event on stdin and never a
caller's input. The hooks are read once, when the call opens. In a checkout linked to another folder with `git
worktree`, as the loop's are, loop.json is that main folder's and every hook runs from there. The call log stays the
checkout's own.

Every request that gets past the name checks leaves exactly one line in the call log, .loop/calls/<job>.jsonl:
done, failed, refused (naming the step) or abandoned. Open requests and finished request ids are kept beside it in
<job>.json, each job's files read and written only under <job>.lock. Lines and finished ids older than
SANVIO_KEEP_DAYS (90 by default) are pruned, and nothing is pruned while SANVIO_HOLD is on. A line that can't be
read, as a power cut can leave, is moved to <job>.jsonl.bad with a warning. SANVIO_GATEWAY_CALLS moves the folder,
for tests. A refusal is one line on stderr and exit 1; an unexpected error is one line naming the
step and the run, never a caller's input, and exit 2, and the call log still gets its line.

Standard library only, Python 3.9+. README.md, *The gateway*, has how a caller uses it.
"""
import argparse
import getpass
import json
import os
import re
import sys
import time
import uuid
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import hooks as hook_runner  # noqa: E402 (beside this file, however this one was loaded)


def main_folder(root):
    """The folder a linked checkout belongs to, root itself when it isn't one, or None when that can't be read."""
    link = root / ".git"
    try:
        if not link.is_file():
            return root
        text = link.read_text(encoding="utf-8")
        if not text.startswith("gitdir: "):
            return None
        own = root / text[len("gitdir: "):].strip()
        shared = own / "commondir"
        if not shared.exists():  # a submodule, or a git folder kept elsewhere: a main folder all the same
            return root if own.is_dir() else None
        common = (own / shared.read_text(encoding="utf-8").strip()).resolve()
    except (OSError, ValueError):
        return None
    # A bare repo has no main folder, and a git folder kept elsewhere doesn't say where its main folder is.
    main = common.parent
    return main if common.name == ".git" and (main / "scripts" / "gateway.py").is_file() else None


MAIN = main_folder(ROOT)  # where the hooks come from and run
CONFIG = (MAIN or ROOT) / "loop.json"
CALLS = Path(os.environ.get("SANVIO_GATEWAY_CALLS") or ROOT / ".loop" / "calls")
DOORS = ("chat", "loop", "schedule")
TIMEOUT = 1800  # seconds a request may stay open before the next invoke of its job closes it as abandoned
KEEP_DAYS = 90
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
LOCK_WAIT = 60  # seconds invoke or finish waits for a job's lock
LOCK_STALE = 30  # seconds after which a lock nobody released is taken: it's only held for a read and a write
VERSION = 1
OUTCOMES = ("done", "failed", "refused", "abandoned")
OWN_POINTS = ["pre:handoff", "pre:request", "during:request", "post:request", "pre:invoke", "during:invoke",
              "post:invoke"]
OWN_BLOCKS = ["pre:handoff", "pre:request", "pre:invoke"]


class Refused(Exception):
    """The request may not go on. Its message is one line, fit to show wherever the call came from."""


class Failed(Exception):
    """An unexpected error. Its message names the step and the run, never the error's own text."""


def clock():
    return datetime.now()


def keep_days():
    """SANVIO_KEEP_DAYS as a whole number of days above 0, else KEEP_DAYS. A hundred years is the most: a date
    can't go back further than its calendar does."""
    try:
        days = int(os.environ.get("SANVIO_KEEP_DAYS") or KEEP_DAYS)
    except ValueError:
        return KEEP_DAYS
    return min(days, 36500) if days > 0 else KEEP_DAYS


def held():
    return (os.environ.get("SANVIO_HOLD") or "").strip().lower() in ("on", "1", "true", "yes")


def job_of(run):
    job = run.rsplit("-", 1)[0]
    if not NAME.match(job):
        raise Refused("{} isn't a run this gateway made".format(run))
    return job


@contextmanager
def locked(job):
    """Hold <job>.lock for one read and write. It waits rather than refuses, and takes a lock older than
    LOCK_STALE, which only a killed process leaves behind."""
    CALLS.mkdir(parents=True, exist_ok=True)
    path = CALLS / (job + ".lock")
    give_up = time.monotonic() + LOCK_WAIT
    while True:
        try:
            os.close(os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > LOCK_STALE:
                    path.unlink()
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > give_up:
                raise Failed("couldn't take {}'s lock in {} seconds".format(job, LOCK_WAIT))
            time.sleep(0.02)
    try:
        yield
    finally:
        try:
            path.unlink()
        except FileNotFoundError:
            pass  # taken as stale by a waiter after LOCK_STALE: the work under it is already written


def read_state(job):
    path = CALLS / (job + ".json")
    if not path.exists():
        return {"open": {}, "done": {}}
    state = json.loads(path.read_text(encoding="utf-8"))
    state.setdefault("open", {})
    state.setdefault("done", {})
    return state


def replace(source, target):
    """os.replace, tried again for a moment on Windows, where a reader holding the file refuses it."""
    for attempt in range(20):
        try:
            os.replace(str(source), str(target))
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def write_synced(path, data, mode="wb"):
    """Write data and wait until it's on the disk, before a file takes another's name or lines leave the one they were
    in: a power cut could otherwise keep the second step and lose the first."""
    with open(str(path), mode) as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def write_state(job, state):
    path = CALLS / (job + ".json")
    spare = path.with_suffix(".json.new")
    write_synced(spare, (json.dumps(state, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    replace(spare, path)


def append_line(job, line):
    """Add one line to the job's call log, on a line of its own even where a power cut left half of one."""
    with open(str(CALLS / (job + ".jsonl")), "ab+") as out:
        if out.seek(0, os.SEEK_END):
            out.seek(-1, os.SEEK_END)
            if out.read(1) != b"\n":
                out.write(b"\n")
        out.write((json.dumps(line, sort_keys=True) + "\n").encode("utf-8"))


def read_lines(job):
    """([(raw, entry)] for the call log's lines, [raw] for those the gateway didn't write whole)."""
    path, good, bad = CALLS / (job + ".jsonl"), [], []
    for raw in path.read_bytes().split(b"\n") if path.exists() else []:
        if not raw.strip():
            continue
        try:
            entry = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError):  # the second for one nested past reading
            entry = None
        if isinstance(entry, dict) and isinstance(entry.get("time"), str):
            good.append((raw, entry))
        else:
            bad.append(raw)
    return good, bad


def logged(entry):
    """The outcome the call log already has for this request's run, or None. A duplicate refused in the clock tick the
    run opened in has the same run and request, and isn't the run's own line."""
    for _, line in read_lines(entry["job"])[0]:
        ours = (line.get("run"), line.get("request")) == (entry["run"], entry["request"])
        if ours and line.get("outcome") in OUTCOMES and line.get("step") != "dedupe":
            return line["outcome"]
    return None


def prune(job, state, now):
    """Drop finished ids and call-log lines older than the keep days, unless a hold is on. A line the gateway didn't
    write whole, as a power cut leaves, has no date to go by, so it's moved to <job>.jsonl.bad with a warning, and
    that file goes once nothing has been added to it for the keep days."""
    if held():
        return
    oldest = now - timedelta(days=keep_days())
    cutoff = oldest.isoformat()
    state["done"] = {request: done for request, done in state["done"].items() if done["closed"] >= cutoff}
    path, aside = CALLS / (job + ".jsonl"), CALLS / (job + ".jsonl.bad")
    if aside.exists() and datetime.fromtimestamp(aside.stat().st_mtime) < oldest:
        aside.unlink()
    good, bad = read_lines(job)
    if bad:
        write_synced(aside, b"".join(raw + b"\n" for raw in bad), "ab")
        print("WARN {} of {}'s call-log lines can't be read, as a power cut can leave one: moved to {}".format(
            len(bad), job, aside), file=sys.stderr)
    kept = [raw for raw, entry in good if entry["time"] >= cutoff]
    if bad or len(kept) != len(good):
        spare = path.with_suffix(".jsonl.new")
        write_synced(spare, b"".join(raw + b"\n" for raw in kept))
        replace(spare, path)


def record(entry, outcome, now, step=None, fields=None):
    """The request's one call-log line."""
    started = datetime.fromisoformat(entry["started"])
    append_line(entry["job"], {
        "v": VERSION, "time": now.isoformat(), "caller": entry["caller"], "job": entry["job"],
        "door": entry["door"], "run": entry["run"], "request": entry["request"], "parent": entry["parent"],
        "asked_by": entry["asked_by"], "outcome": outcome, "step": step,
        "minutes": round((now - started).total_seconds() / 60, 1), "fields": fields or {}})


def close(state, entry, outcome, now, step=None, fields=None):
    """Take the request off the open ones, and return its outcome: the one in the call log where an earlier close got
    that far and no further, so a request never has two lines."""
    earlier = logged(entry)
    if earlier is None:
        record(entry, outcome, now, step, fields)
    outcome = earlier or outcome
    state["open"].pop(entry["run"], None)
    state["done"][entry["request"]] = {"run": entry["run"], "closed": now.isoformat(), "outcome": outcome}
    return outcome


def holder(state, request):
    """The run that has this request id, open or finished, or None."""
    for run, entry in state["open"].items():
        if entry["request"] == request:
            return run
    done = state["done"].get(request)
    return done["run"] if done else None


def points(steps):
    """Every point a call with these steps has, and the ones where a hook may block."""
    every = OWN_POINTS + [when + ":" + step for step in steps for when in ("pre", "post")]
    return every, OWN_BLOCKS + ["pre:" + step for step in steps]


def factory_hooks(caller, job):
    """loop.json's hooks entries for this caller or this job, each with its place in the list, or a reason."""
    if MAIN is None:
        return None, "this checkout's main folder can't be found, so its hooks can't be read"
    try:
        hooks = json.loads(CONFIG.read_text(encoding="utf-8")).get("hooks") if CONFIG.exists() else None
    except (OSError, ValueError, AttributeError):
        return None, "loop.json can't be read"
    if hooks is None:
        return [], None
    if not isinstance(hooks, list):
        return None, "hooks isn't a list"
    ours = [(position, hook) for position, hook in enumerate(hooks, 1)
            if isinstance(hook, dict) and hook.get("for") in (caller, "{}/{}".format(caller, job))]
    return ours, None


def hook_problem(caller, job, steps, job_hooks):
    """The hooks a call runs, factory's first, or why they can't be used, naming the entry by its place."""
    every, blocks = points(steps)
    ours, why = factory_hooks(caller, job)
    if why:
        return None, why
    chosen = []
    for position, hook in ours:
        entry = {key: value for key, value in hook.items() if key != "for"}
        why = hook_runner.entry_problem(entry, every, blocks)
        if why:
            return None, "hooks entry {} {}".format(position, why)
        chosen.append(entry)
    factory = {(hook["at"], hook["run"]): hook.get("on_fail", "warn") for hook in chosen}
    if job_hooks is not None and not isinstance(job_hooks, (list, tuple)):
        return None, "the job's hooks aren't a list"
    for position, hook in enumerate(job_hooks or [], 1):
        why = hook_runner.entry_problem(hook, every, blocks)
        if not why and (hook["at"], hook["run"]) in factory:
            why = "changes the factory's entry for the same command"
        if why:
            return None, "the job's hooks entry {} {}".format(position, why)
        chosen.append(hook)
    return chosen, None


def event(entry, at, outcome=None, fields=None):
    now = clock()
    return json.dumps({
        "v": VERSION, "at": at, "time": now.isoformat(), "caller": entry["caller"], "job": entry["job"],
        "door": entry["door"], "run": entry["run"], "request": entry["request"], "parent": entry["parent"],
        "outcome": outcome, "minutes": round((now - datetime.fromisoformat(entry["started"])).total_seconds() / 60, 1),
        "fields": fields or {}, "folder": entry.get("folder")})


class Runner(hook_runner.Runner):
    """hooks.py's, whose warning leaves the command out: a caller may show it where other people read (SEC-005)."""

    def failed(self, hook, code, subject):
        return super().failed(dict(hook, run="see its entry in the hooks list"), code, subject)


def runner(entry):
    return Runner(
        entry.get("hooks"), MAIN or ROOT, lambda at, subject, **told: event(subject, at, **told),
        lambda subject: CALLS / (subject["job"] + ".hooks.log"),
        lambda text, subject: print("WARN " + text, file=sys.stderr))


def run_hooks(entry, at, outcome=None, fields=None):
    """Run a point's hooks. The reason one that may block failed, or None."""
    return runner(entry).run(at, entry, outcome=outcome, fields=fields) if entry.get("hooks") else None


def invoke(caller, job, door, request=None, parent=None, policy=None, timeout=TIMEOUT, steps=(), job_hooks=None,
           folder=None):
    """Open a request for one run of job and return its run id, or raise Refused or Failed. policy(job, door)
    returns a reason the job may not run, or None. steps are the caller's own step names, which `at` runs hooks
    around; job_hooks are the job's own entries; folder is where the job lives, for a hook that wants it."""
    if not NAME.match(caller or "") or not NAME.match(job or ""):
        raise Refused("a caller and a job are lowercase letters, digits, - and _: {!r}, {!r}".format(caller, job))
    if door not in DOORS:
        raise Refused("a call comes in by {}, not {!r}".format(", ".join(DOORS), door))
    if any(not NAME.match(step or "") or step in ("request", "invoke", "handoff") for step in steps):
        raise Refused("a step is a lowercase name other than request, invoke and handoff: {!r}".format(list(steps)))
    if request is None:
        if door != "chat":
            raise Refused("a {} call needs a request id".format(door))
        request = "chat-" + uuid.uuid4().hex
    now = clock()
    run = "{}-{}".format(job, now.strftime("%Y%m%dT%H%M%S%f"))
    entry = {"caller": caller, "job": job, "door": door, "run": run, "request": request, "parent": parent,
             "asked_by": parent or (getpass.getuser() if door == "chat" else request),
             "started": now.isoformat(), "timeout": timeout, "steps": list(steps), "folder": folder}
    step = "hooks"
    try:
        chosen, why = hook_problem(caller, job, steps, job_hooks)
        if why:
            with locked(job):
                refuse(read_state(job), entry, now, step, why)
        entry["hooks"] = chosen
        with locked(job):
            state = read_state(job)
            prune(job, state, now)
            step = "lock"
            sweep(state, now)
            step = "dedupe"
            duplicate(state, entry, now)
            write_state(job, state)
        for point in (["pre:handoff"] if parent else []) + ["pre:request"]:
            step = point
            why = run_hooks(entry, point)
            if why:
                with locked(job):
                    refuse(read_state(job), entry, now, step, "{} stopped: {}".format(run, why))
        with locked(job):
            state = read_state(job)
            step = "dedupe"
            duplicate(state, entry, now)
            step = "policy"
            reason = policy(job, door) if policy else None
            if reason:
                refuse(state, entry, now, step, "{} may not run: {}".format(job, reason))
            step = "lock"
            if state["open"]:
                refuse(state, entry, now, step, "{} is already open: {}".format(job, next(iter(state["open"]))))
            state["open"][run] = entry
            write_state(job, state)
        step = "pre:invoke"
        why = run_hooks(entry, step)
        check_hook_result(entry, step, why)
        return run
    except (Refused, Failed):
        raise
    except Exception:
        with locked(job):
            state = read_state(job)
            if step == "pre:invoke":
                require_open(state, entry, step)
            if state["open"].pop(run, None) is not None:
                write_state(job, state)
            if logged(entry) is None:
                record(entry, "failed", now, step)
        raise Failed("the gateway failed at {} for {}".format(step, run))


def sweep(state, now):
    """Close every open run older than its own timeout as abandoned."""
    for other in list(state["open"].values()):
        if now - datetime.fromisoformat(other["started"]) > timedelta(seconds=other["timeout"]):
            close(state, other, "abandoned", now)


def duplicate(state, entry, now):
    has = holder(state, entry["request"])
    if has:
        refuse(state, entry, now, "dedupe", "duplicate request {}: {} has it".format(entry["request"], has))


def refuse(state, entry, now, step, why):
    """Record a refused request and raise. A refused request id isn't finished, so it isn't added to done."""
    record(entry, "refused", now, step)
    write_state(entry["job"], state)
    raise Refused(why)


def require_open(state, entry, step):
    """Another caller may have closed this request while the hooks ran outside the job lock."""
    current = state["open"].get(entry["run"])
    if current is None or current["request"] != entry["request"]:
        raise Refused("{} was closed while its {} hooks ran".format(entry["run"], step)) from None


def check_hook_result(entry, step, why):
    """Only a still-open request can start or be closed as refused by a hook."""
    with locked(entry["job"]):
        state = read_state(entry["job"])
        require_open(state, entry, step)
        if why:
            del state["open"][entry["run"]]
            if logged(entry) is None:
                refuse(state, entry, clock(), step, "{} stopped: {}".format(entry["run"], why))
            write_state(entry["job"], state)  # an earlier try got as far as its line
            raise Refused("{} stopped: {}".format(entry["run"], why))


def open_entry(run):
    job = job_of(run)
    with locked(job):
        state = read_state(job)
    entry = state["open"].get(run)
    if entry is None:
        for done in state["done"].values():
            if done["run"] == run:
                raise Refused("{} was already closed as {}".format(run, done["outcome"]))
        raise Refused("no open run {}".format(run))
    return entry


def at(run, point, fields=None):
    """Run the hooks at pre: or post: one of the caller's steps for an open run. A block closes the run as refused
    at that point and raises Refused; otherwise None."""
    entry = open_entry(run)
    when, _, step = point.partition(":")
    if when not in ("pre", "post") or step not in entry.get("steps", []):
        raise Refused("{} isn't a step point of {}: pre: or post: one of {}".format(
            point, run, ", ".join(entry.get("steps", [])) or "none"))
    why = run_hooks(entry, point, fields=fields)
    if why:
        check_hook_result(entry, point, why)


@contextmanager
def during(run):
    """Run during:request and during:invoke hooks beside the with block, for a caller that starts the process
    doing the run, and end them when it ends."""
    entry = open_entry(run)
    if not entry.get("hooks"):
        yield
        return
    beside = runner(entry)
    with ExitStack() as stack:
        stack.enter_context(beside.during("request", entry))
        stack.enter_context(beside.during("invoke", entry))
        yield


def finish(run, outcome="done", fields=None):
    """Close an open request with done or failed, writing its call-log line, with post:invoke hooks before and
    post:request hooks after. Refused when the run isn't open."""
    if outcome not in ("done", "failed"):
        raise Refused("a run finishes done or failed, not {!r}".format(outcome))
    entry = open_entry(run)
    run_hooks(entry, "post:invoke", fields=fields)
    job, now = entry["job"], clock()
    with locked(job):
        state = read_state(job)
        entry = state["open"].get(run)
        if entry is None:
            raise Refused("{} was closed while its post:invoke hooks ran".format(run))
        try:
            asked, outcome = outcome, close(state, entry, outcome, now, fields=fields)
            prune(job, state, now)
            write_state(job, state)
        except Exception:
            raise Failed("the gateway failed at finish for {}".format(run))
    if outcome != asked:
        print("WARN {0} was already logged as {1}, so it stays {1}".format(run, outcome), file=sys.stderr)
    run_hooks(entry, "post:request", outcome=outcome, fields=fields)


def fields_of(pairs):
    out = {}
    for pair in pairs or []:
        key, sep, value = pair.partition("=")
        if not sep or not NAME.match(key):
            raise Refused("--field takes KEY=VALUE, with a lowercase key: {!r}".format(pair))
        out[key] = value
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Open and close a call to run a job.")
    commands = parser.add_subparsers(dest="command", required=True)
    opening = commands.add_parser("invoke", help="open a request and print its run id, or refuse")
    opening.add_argument("job")
    opening.add_argument("--caller", required=True)
    opening.add_argument("--as", dest="door", required=True, choices=DOORS)
    opening.add_argument("--request")
    opening.add_argument("--parent")
    opening.add_argument("--timeout", type=int, default=TIMEOUT)
    stepping = commands.add_parser("at", help="run the hooks at pre: or post: one of the caller's steps")
    stepping.add_argument("run")
    stepping.add_argument("point")
    stepping.add_argument("--field", action="append", default=[], metavar="KEY=VALUE")
    closing = commands.add_parser("finish", help="close an open request")
    closing.add_argument("run")
    closing.add_argument("--outcome", default="done", choices=("done", "failed"))
    closing.add_argument("--field", action="append", default=[], metavar="KEY=VALUE")
    args = parser.parse_args(argv)
    try:
        if args.command == "invoke":
            print("run " + invoke(args.caller, args.job, args.door, args.request, args.parent,
                                  timeout=args.timeout))
        elif args.command == "at":
            at(args.run, args.point, fields_of(args.field))
        else:
            finish(args.run, args.outcome, fields_of(args.field))
            print("closed " + args.run)
    except Refused as why:
        print(why, file=sys.stderr)
        return 1
    except Failed as why:
        print(why, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
