#!/usr/bin/env python3
"""Fill a folder store with invented factory usage, to try the dashboards and the SQL without a real factory.

    python3 examples/usage-store/demo_store.py --out ~/demo-store            # four weeks, three machines
    python3 examples/usage-store/demo_store.py --out ~/demo-store --days 60 --seed 3

Then start Grafana on it, from examples/usage-store/:

    USAGE_STORE=~/demo-store docker compose -f local/compose.yaml up -d --build

or query it without Grafana: python3 examples/usage-store/query.py --store ~/demo-store "SELECT ...".

Everything in it is made up: the machines, the projects, the issue numbers and every count. It's written in
the same shape a real factory sends (scripts/usage_shape.py checks each object before it's written), as one
general bundle a machine a day, one detailed bundle a machine (the commands RQ-6 reads) and each machine's
latest heartbeat, then sorted by validator.py, so every view and every panel reads it as it would a real store.
The same seed and the same moment give the same store; the dates end at the moment it's built.

The heartbeats are as of that moment, so after 30 minutes *Nodes now* reads every machine as silent and the
silent-machine alert fires, as it would for a real one. Build it again into a new folder to bring them back.

The values are the loop's own: a run's steps in the order it takes them (SHAPE, TEST once where a loop writes
tests first, then BUILD and VALIDATE each round, SCALE on the way to a pull request), tests "passed" or "failed",
review verdicts "PASS" or "FIX", and FIX's reasons from FIX_REASONS in scripts/loop.py. So a query written here
runs unchanged on a real store. The patterns are not real: how hard each project is, how often a review asks for
changes, how busy each machine is, all come from the numbers below. A finding on this store is about the method,
never about the factory.

Standard library only. It writes nothing outside --out, and --out must be empty or missing.
"""
import argparse
import datetime
import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _folder in (HERE, HERE.parent.parent / "scripts"):
    if (_folder / "usage_shape.py").is_file() and str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import usage_shape  # noqa: E402 (needs its folder on the path first)
import validator  # noqa: E402 (beside this file)

UTC = datetime.timezone.utc
OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"
# What each invented machine runs: its Claude login, and each loop with the model its agent uses. "factory" is
# the factory's own loop, as a real heartbeat labels it.
MACHINES = {
    "node-a": {"plan": ("pro", None), "loops": {"web-app": OPUS, "mobile": SONNET}},
    "node-b": {"plan": ("api", None), "loops": {"api": OPUS, "docs": SONNET}},
    "laptop": {"plan": ("enterprise", None), "loops": {"factory": OPUS}},
}
# Dollars per million tokens, blended across input, output and cache, as a run's cost_usd comes out.
PRICE = {OPUS: 1.10, SONNET: 0.45}
# How hard each project's issues are: the chance a round fails its tests or its review.
DIFFICULTY = {"web-app": 0.35, "mobile": 0.40, "api": 0.45, "docs": 0.15, "factory": 0.40}
# Loops that write tests before building, the TEST step (the loop's test_first setting).
TEST_FIRST = {"web-app", "api", "factory"}
# The reasons a review gives for FIX, as scripts/loop.py's FIX_REASONS names them.
FIX_REASONS = ("tests-failed", "untested-requirement", "worked-around-tests", "real-cost")
# The factory versions the machines ran, as each bundle's factory.changelog: the newest whose date has come.
VERSIONS = (28, 12, 3)  # days before the store's last day that each version came out
SKILLS = ("review-pr", "plan-issue", "write-tests", "triage", "release-notes")
AGENTS = ("reviewer", "tester", "reader")
COMMANDS = ("git", "pytest", "npm", "gh", "ls", "uv")
# Command lines for the detailed bundle, already scrubbed, as send_usage.py requires: no paths, no values.
COMMAND_LINES = ("git status", "git diff", "pytest -q", "npm test", "gh pr view", "ls", "uv run pytest",
                 "git push origin HEAD", "rm -rf build")


def stamp(when):
    """A UTC time in the shape's form."""
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def local(when):
    """A time as the loop writes it: the machine's own clock, no zone."""
    return when.strftime("%Y-%m-%dT%H:%M:%S")


def run_for(rng, project, model, issue, start, max_rounds=5, budget=8_000_000):
    """One invented loop run: its steps through the rounds, its outcome, tokens and cost."""
    hard = DIFFICULTY[project] + (0.12 if model == SONNET else 0.0)  # the smaller model fails a little more
    steps, tests, verdicts, fixes, changed = [], [], [], [], []
    t, tokens, outcome = start, 0, None
    speed = 0.8 if model == SONNET else 1.0

    def step(name, low, high):
        nonlocal t, tokens
        steps.append([name, stamp(t)])
        minutes = rng.uniform(low, high) * speed
        t += datetime.timedelta(minutes=minutes)
        tokens += int(minutes * rng.uniform(40_000, 90_000))

    step("SHAPE", 2, 8)
    if project in TEST_FIRST:
        step("TEST", 2, 10)  # the tester writes the tests the build has to pass, once, before the first round
    rounds = 0
    while rounds < max_rounds:
        rounds += 1
        step("BUILD", 8, 45)
        step("VALIDATE", 5, 30)  # the tests run and the reviewer reads the change, every round
        test_pass = rng.random() > hard
        tests.append("passed" if test_pass else "failed")
        reasons = [] if test_pass else ["tests-failed"]
        if rng.random() < hard * 0.5:
            reasons.append(rng.choice(FIX_REASONS[1:]))
        approve = not reasons
        verdicts.append("PASS" if approve else "FIX")
        fixes.append(reasons)
        changed.append(rng.random() < 0.5)
        if tokens > budget:
            outcome = "blocked"
            break
        if approve:
            step("SCALE", 0.5, 3)
            outcome = "pr"
            break
    if outcome is None:
        outcome = "blocked"
    if outcome == "pr" and rng.random() < 0.04:
        outcome = "stopped"  # someone stopped it on the way to the pull request
    steps.append(["", stamp(t)])
    return {
        "v": 2, "run": "{}-{}".format(issue, local(start)), "issue": issue,
        "project": None if project == "factory" else project, "started": local(start), "ended": local(t),
        "outcome": outcome, "rounds": rounds, "tests": tests, "verdicts": verdicts, "fix_reasons": fixes,
        "tests_changed": changed, "tokens": tokens, "cost_usd": round(tokens / 1e6 * PRICE[model], 4),
        "agent": "claude", "reviewer": "claude", "steps": steps,
    }, t


def machine_days(rng, loops, days, now):
    """Each day's runs on one machine, by day, and what each loop is at now. Weekdays are busier, and a loop runs
    one issue at a time, so a run starts when the one before it ends."""
    issue = {label: rng.randint(10, 400) for label in loops}
    by_day, last = {}, {}
    for label, model in loops.items():
        t = datetime.datetime.combine(now.date() - datetime.timedelta(days=days - 1), datetime.time(7),
                                      tzinfo=UTC) + datetime.timedelta(minutes=rng.randint(0, 120))
        end = now - datetime.timedelta(minutes=40)
        while t < end:
            weekend = t.weekday() >= 5
            if rng.random() < (0.8 if weekend else 0.55):  # an empty queue: wait for the next issue
                t += datetime.timedelta(hours=rng.uniform(3, 10) if weekend else rng.uniform(1, 5))
                continue
            issue[label] += rng.randint(1, 3)
            run, ended = run_for(rng, label, model, issue[label], t)
            if ended > end:
                break
            by_day.setdefault(t.date(), []).append(run)
            last.setdefault(label, []).append(run)
            t = ended + datetime.timedelta(minutes=rng.uniform(1, 20))
    return by_day, last


def nonzero(counts):
    """counts without the names counted zero times."""
    return {name: n for name, n in counts.items() if n}


def version_on(day, last):
    """The factory version a machine ran on day: the newest of VERSIONS out by then, as its changelog date."""
    out = [last - datetime.timedelta(days=ago) for ago in VERSIONS]
    return max((d for d in out if d <= day), default=min(out)).isoformat()


def bundle(node, day, runs, loops, rng, mode="general", last=None):
    """One machine's bundle for one day. A detailed one also carries the commands its agents ran."""
    user = "dev-" + node
    period = day.isoformat()
    asks = rng.randint(0, 3)
    approved = rng.randint(0, asks)  # never more approvals than asks
    # A name used no times isn't there, as in a real export's counts.
    usage = {"sessions": rng.randint(0, 6), "log_off": 0,
             "skills": nonzero({s: rng.randint(0, 4) for s in rng.sample(SKILLS, 3)}),
             "agents": nonzero({a: rng.randint(0, 5) for a in rng.sample(AGENTS, 2)}),
             "commands": {c: rng.randint(1, 40) for c in rng.sample(COMMANDS, 4)},
             "guard_deny": nonzero({"Bash: rm": rng.randint(0, 2)}), "guard_ask": nonzero({"Bash: git push": asks}),
             "ask_approved": nonzero({"Bash: git push": approved})}
    out = {
        "v": usage_shape.V, "kind": "bundle", "mode": mode, "exported": period, "since": period,
        "period": {"first": period, "last": period}, "user": user, "node": node,
        "factory": {"commit": "0" * 40, "changelog": version_on(day, last or day)},
        "loop_config": {label: {"agent": "claude", "reviewer": "claude", "max_workers": 1, "max_rounds": 5,
                                "max_issue_tokens": 8_000_000} for label in loops},
        "chain_head": None,
        "bundle_id": hashlib.sha256("|".join((user, node, mode, period, period)).encode()).hexdigest(),
        "loop": runs, "usage": usage,
    }
    if mode == "detailed":
        start = datetime.datetime.combine(day, datetime.time(9), tzinfo=UTC)
        out["commands"] = [{"ts": stamp(start + datetime.timedelta(minutes=7 * n)), "session": "s{}".format(n // 6),
                            "verdict": "refused" if line.startswith("rm ") else
                            ("asked" if line.startswith("git push") else "ran"),
                            "text": line, "redactions": 0}
                           for n, line in enumerate(rng.choice(COMMAND_LINES) for _ in range(rng.randint(15, 40)))]
    return out


def heartbeat(node, spec, last, rng, now):
    """One machine's latest heartbeat: each loop working or idle, the pull requests it opened, its model. At least
    one loop is working, so a running issue's panels, such as alert-budget.sql's, have a row on any date."""
    loops = []
    labels = list(spec["loops"])
    for label, model in spec["loops"].items():
        runs = last.get(label, [])
        prs = []
        for n, run in enumerate(runs):
            if run["outcome"] != "pr":
                continue
            opened = datetime.datetime.fromisoformat(run["ended"]).replace(tzinfo=UTC)
            age = (now - opened).days
            state = "open" if age < 1 and rng.random() < 0.6 else ("closed" if rng.random() < 0.08 else "merged")
            closed = None if state == "open" else stamp(min(now, opened + datetime.timedelta(hours=rng.uniform(1, 30))))
            prs.append({"issue": run["issue"], "pr": 1000 + run["issue"], "state": state, "opened": stamp(opened),
                        "closed": closed})
        working = rng.random() < 0.5 or (label == labels[-1] and not any(loop["issue"] for loop in loops))
        next_issue = (runs[-1]["issue"] + 1) if runs else 1
        step = rng.choice(["SHAPE", "BUILD", "TEST", "VALIDATE"])
        work = [{"issue": next_issue, "step": step, "round": 1, "max_rounds": 5, "pr": None,
                 "since": stamp(now - datetime.timedelta(minutes=rng.randint(2, 35))),
                 "tokens": rng.randint(100_000, 3_000_000)}] if working else []
        loops.append({"label": label, "alive": True, "on_purpose": False, "waiting": rng.randint(0, 4),
                      "issue": next_issue if working else None, "tokens": work[0]["tokens"] if working else None,
                      "budget": 8_000_000, "repo": "example-org/" + label, "work": work, "prs": prs,
                      "model": model})
    return {"v": usage_shape.V, "kind": "heartbeat", "node": node,
            "ts": stamp(now - datetime.timedelta(minutes=rng.randint(0, 4))),
            "factory": {"commit": "0" * 40, "changelog": version_on(now.date(), now.date())}, "loops": loops,
            "claude": {"method": "claude.ai", "plan": spec["plan"][0], "tier": spec["plan"][1]}}


def build(out, days=28, seed=7, now=None):
    """Write the invented store to out and sort it, its dates ending at now. Returns how many objects were sorted
    and rejected."""
    out = Path(out).expanduser()
    if out.exists() and any(out.iterdir()):
        raise SystemExit("{} isn't empty: give a new folder, so nothing real is mixed in or written over".format(out))
    rng = random.Random(seed)
    now = now or datetime.datetime.now(UTC)
    store = validator.FolderStore(out)
    for node, spec in MACHINES.items():
        by_day, last = machine_days(rng, spec["loops"], days, now)
        objects = [bundle(node, day, runs, spec["loops"], rng, last=now.date()) for day, runs in sorted(by_day.items())]
        objects.append(bundle(node, now.date(), [], spec["loops"], rng, mode="detailed", last=now.date()))
        objects.append(heartbeat(node, spec, last, rng, now))
        for obj in objects:
            problems = usage_shape.problems(obj)
            if problems:  # a bug here, never in the data: stop before writing a store the views misread
                raise SystemExit("invented {} for {} is off the shape: {}".format(obj["kind"], node, problems[:3]))
            if obj["kind"] == "heartbeat":
                key = "incoming/{}/heartbeat/{}.json".format(node, obj["ts"].replace(":", ""))
            else:
                key = "incoming/{}/{}/{}/{}.json".format(node, obj["user"], obj["mode"], obj["bundle_id"])
            store.write(key, json.dumps(obj).encode("utf-8"))
    results = validator.sort_all(store)
    return {"sorted": len(results), "rejected": sum(1 for _, reason in results if reason)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="an empty or new folder for the store")
    parser.add_argument("--days", type=int, default=28, help="how many days of runs, ending today (default 28)")
    parser.add_argument("--seed", type=int, default=7, help="the same seed gives the same store (default 7)")
    args = parser.parse_args(argv)
    counts = build(args.out, args.days, args.seed)
    print("{} objects sorted, {} rejected, in {}".format(counts["sorted"], counts["rejected"], args.out))
    return 1 if counts["rejected"] else 0


if __name__ == "__main__":
    sys.exit(main())
