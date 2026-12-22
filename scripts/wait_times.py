#!/usr/bin/env python3
"""Where an issue's time went between ready and merged (SPEC-005).

Each loop run that opened a pull request has a version 2 line in .loop/history.jsonl, or a project's
.loop/projects/<name>/history.jsonl, saying when the issue was ready, picked, held and when its rounds ended.
The pull request's heads, check runs, reviews and merge come from gh, read-only, one GraphQL call each, in the
repo the line belongs to: this one, or the project's clone's origin. Together they split the issue's time,
from ready to merged or closed, into spans with no gap and no overlap:

  pickup       ready to the run starting, with held, the part of it spent held, by reason, inside it
  first_pass   the run starting to its first round's review
  rework       that review to the run ending, when the pull request opened
  then, from the run ending to the merge or close, each second to the first of these that fits:
  ci           a required check on the current head is queued or running
  review_wait  open, not a draft, before the first review by someone other than its author
  changes      a review asked for changes, before the next head is pushed
  merge_wait   from the later of the last approval and the merged head's checks passing, to the merge
  other        anything else, such as a draft with nothing running

A span whose ending never happened is null, not zero. Each carries ended_hour, the local hour (0 to 23) it
ended in. A merged or closed pull request's timeline can't change, so it's read once and kept in
.sanvio/cache/waits.json, which holds times, states and check names, never a login or any text.

  wait_times.py [--since YYYY-MM-DD] [--project NAME]    prints the spans as JSON
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import names  # noqa: E402 (needs scripts/ on the path first)

CACHE = Path("cache") / "waits.json"  # under names.state_dir(), beside loop_rework.json
GH_TIMEOUT = 30
LOOP_SPANS = ("pickup", "first_pass", "rework")
GITHUB_SPANS = ("ci", "review_wait", "changes", "merge_wait", "other")
SPANS = LOOP_SPANS + GITHUB_SPANS
HOLD_REASONS = ("workers_busy", "scope_overlap", "not_accepted", "dependency")
OPENED_SLACK = 60  # a pull request opened up to this many seconds before its run's start still counts as the run's
LOOP_BRANCH = re.compile(r"^loop/issue-(\d+)$")

QUERY = """query($owner: String!, $name: String!, $head: String!) {
  repository(owner: $owner, name: $name) {
    pullRequests(headRefName: $head, first: 5, orderBy: {field: CREATED_AT, direction: ASC}) {
      nodes {
        number createdAt mergedAt closedAt author { login }
        timelineItems(first: 100, itemTypes: [READY_FOR_REVIEW_EVENT, CONVERT_TO_DRAFT_EVENT]) {
          nodes { __typename ... on ReadyForReviewEvent { createdAt } ... on ConvertToDraftEvent { createdAt } }
        }
        reviews(first: 100) { nodes { author { login } state submittedAt } }
        commits(last: 50) {
          nodes { commit { oid committedDate checkSuites(first: 10) {
            nodes { createdAt checkRuns(first: 30) { nodes { name startedAt completedAt conclusion } } }
          } } }
        }
      }
    }
  }
}"""


def gh_json(cwd, args):
    """What gh prints, parsed as JSON, or None when gh is missing, fails, times out or prints something else."""
    import loop
    try:
        done = subprocess.run(loop.gh_argv(args), cwd=str(cwd), capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=GH_TIMEOUT, encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:  # gh prints a failed call's error as JSON on stdout, so it's never parsed
        return None
    try:
        return json.loads(done.stdout)
    except ValueError:
        return None


def folder_of(root, project):
    return Path(root) / "projects" / project if project else Path(root)


def repo_of(root, project):
    """OWNER/NAME of this repo, or of the project's clone, from its origin, or None."""
    import loop
    return loop.origin_slug(folder_of(root, project))


def base_of(root, project):
    """The branch the loop opens pull requests against, for this repo or the project."""
    import loop
    try:
        cfg = loop.load_project_config(root, folder_of(root, project)) if project else loop.load_config(root)
    except (OSError, ValueError):
        cfg = loop.DEFAULTS
    return cfg.get("base") or loop.DEFAULTS["base"]


def required_for(repo, base):
    """The names of the checks base requires, or None when they couldn't be read."""
    import factory_checks
    _, _, found, why = factory_checks.required_checks(repo, base)
    return None if why else set(found)


# ---- times


def stamp(text, tz):
    """Seconds since the epoch for a GitHub time (2026-11-02T10:29:00Z) or a loop one, which is local with no
    zone and is read in tz. None when it can't be read."""
    if not isinstance(text, str):
        return None
    try:
        found = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if found.tzinfo is None:
        found = found.replace(tzinfo=tz)
    return int(found.timestamp())


def hour(seconds, tz):
    return None if seconds is None else datetime.datetime.fromtimestamp(seconds, tz).hour


def span(seconds, ended, tz):
    return {"seconds": seconds, "ended_hour": None if seconds is None else hour(ended, tz)}


# ---- one pull request


def login(person):
    return person.get("login") if isinstance(person, dict) and isinstance(person.get("login"), str) else None


def nodes(value, key):
    found = value.get(key) if isinstance(value, dict) else None
    found = found.get("nodes") if isinstance(found, dict) else None
    return [n for n in found if isinstance(n, dict)] if isinstance(found, list) else []


def text(value):
    return value if isinstance(value, str) else None


def normalize(pr, required):
    """The parts of a pull request the spans need, from the GraphQL query's node: times, review states, whether
    each review was its author's own, and each head's check runs. No login or text leaves this."""
    own = login(pr.get("author"))
    reviews = [{"state": text(r.get("state")), "at": text(r.get("submittedAt")),
                "own": own is not None and login(r.get("author")) == own} for r in nodes(pr, "reviews")]
    events = sorted((text(e.get("createdAt")) or "", e.get("__typename")) for e in nodes(pr, "timelineItems"))
    drafts, since = [], None
    if events and events[0][1] == "ReadyForReviewEvent":
        since = text(pr.get("createdAt"))  # marked ready first, so it opened as a draft
    for at, kind in events:
        if kind == "ConvertToDraftEvent" and since is None:
            since = at
        elif kind == "ReadyForReviewEvent" and since is not None:
            drafts.append([since, at])
            since = None
    if since is not None:
        drafts.append([since, None])
    heads = []
    for node in nodes(pr, "commits"):
        found = node.get("commit") if isinstance(node.get("commit"), dict) else {}
        suites = nodes(found, "checkSuites")
        pushed = sorted(t for t in (text(s.get("createdAt")) for s in suites) if t)
        if not pushed:
            continue  # pushed with a later commit, so never a head of its own
        heads.append({"pushed": pushed[0], "checks": [
            {"name": text(r.get("name")), "started": text(r.get("startedAt")),
             "completed": text(r.get("completedAt")), "conclusion": text(r.get("conclusion"))}
            for s in suites for r in nodes(s, "checkRuns")]})
    heads.sort(key=lambda h: h["pushed"])
    return {"number": pr.get("number"), "created": text(pr.get("createdAt")), "merged": text(pr.get("mergedAt")),
            "closed": text(pr.get("closedAt")), "drafts": drafts, "reviews": reviews, "heads": heads,
            "required": sorted(required)}


def checks_done(head, required, tz):
    """(when the last required check on head finished, or None while one hasn't, whether they all passed), or
    None when head ran none of them."""
    runs = [c for c in head["checks"] if c["name"] in required]
    if not runs:
        return None
    ends = [stamp(c["completed"], tz) for c in runs]
    if any(e is None for e in ends):
        return None, False
    return max(ends), all(c["conclusion"] == "SUCCESS" for c in runs)


def github_spans(start, pr, tz):
    """Each of GITHUB_SPANS from start, when the loop's run ended, to the merge or close: (seconds by span, the
    time each ended)."""
    required = set(pr.get("required") or [])
    end = stamp(pr.get("merged") or pr.get("closed"), tz)
    heads = [(stamp(h["pushed"], tz), checks_done(h, required, tz)) for h in pr["heads"]]
    heads = [(p, d) for p, d in heads if p is not None]
    drafts = [(stamp(a, tz), stamp(b, tz) if b else end) for a, b in pr["drafts"]]
    others = [(stamp(r["at"], tz), r["state"]) for r in pr["reviews"] if not r["own"]]
    others = sorted((t, s) for t, s in others if t is not None)
    first_review = others[0][0] if others else None
    opened = stamp(pr.get("created"), tz)
    pushes = sorted(p for p, _ in heads)
    changes = []
    for t, s in others:
        if s == "CHANGES_REQUESTED":
            later = [p for p in pushes if p > t]
            changes.append((t, later[0] if later else end))
    merge_from = None
    if pr.get("merged"):
        approvals = [t for t, s in others if s == "APPROVED"]
        last = heads[-1][1] if heads else None
        passed = last[0] if last and last[0] is not None and last[1] else None
        found = [t for t in (max(approvals) if approvals else None, passed) if t is not None]
        merge_from = max(found) if found else None
    if end is None or start is None:
        return {name: None for name in GITHUB_SPANS}, {}

    def ci(t):
        current = [d for p, d in heads if p <= t]
        if not current or current[-1] is None:
            return False
        done = current[-1][0]
        return done is None or t < done

    def kind(t):
        if ci(t):
            return "ci"
        draft = any(a <= t < b for a, b in drafts if a is not None)
        if opened is not None and first_review is not None and opened <= t < first_review and not draft:
            return "review_wait"
        if any(a <= t < b for a, b in changes):
            return "changes"
        if merge_from is not None and merge_from <= t:
            return "merge_wait"
        return "other"

    points = {start, end}
    for p, d in heads:
        points.add(p)
        if d is not None and d[0] is not None:
            points.add(d[0])
    for a, b in drafts + changes:
        points.update(x for x in (a, b) if x is not None)
    points.update(x for x in (first_review, opened, merge_from) if x is not None)
    points = sorted(p for p in points if start <= p <= end)
    total = {name: 0 for name in GITHUB_SPANS}
    for a, b in zip(points, points[1:]):
        total[kind(a)] += b - a
    ends = {"ci": max([d[0] for _, d in heads if d is not None and d[0] is not None], default=None),
            "review_wait": first_review, "changes": max([b for _, b in changes], default=None),
            "merge_wait": end, "other": None}
    happened = {"ci": any(d is not None for _, d in heads), "review_wait": first_review is not None,
                "changes": bool(changes), "merge_wait": merge_from is not None, "other": True}
    return {name: total[name] if happened[name] else None for name in GITHUB_SPANS}, ends


def spans(line, pr, tz):
    """The spans of one issue, from its history line and its pull request's normalized timeline, or with every
    GitHub span unknown when pr is None. Each span is {seconds, ended_hour}."""
    ready, started, ended = (stamp(line.get(k), tz) for k in ("ready_at", "started", "ended"))
    rounds = line.get("round_ends") if isinstance(line.get("round_ends"), list) else []
    first = stamp(rounds[0], tz) if rounds else None
    out = {
        "pickup": span(started - ready if ready is not None and started is not None and ready <= started else None,
                       started, tz),
        "first_pass": span(first - started if first is not None and started is not None else None, first, tz),
        "rework": span(ended - first if first is not None and ended is not None else None, ended, tz),
    }
    if pr is None:
        out.update({name: span(None, None, tz) for name in GITHUB_SPANS})
    else:
        found, ends = github_spans(ended, pr, tz)
        out.update({name: span(found[name], ends.get(name), tz) for name in GITHUB_SPANS})
        out["other"]["ended_hour"] = None
    held = line.get("held_seconds") if isinstance(line.get("held_seconds"), dict) else {}
    return {"spans": out, "held": {k: v for k, v in held.items()
                                   if k in HOLD_REASONS and isinstance(v, int) and not isinstance(v, bool)}}


# ---- every issue


def history(path, since):
    """The history lines in path that ended on or after since, skipping any that can't be read."""
    try:
        raw = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):  # ValueError: not UTF-8. The dashboard's loop_history says it's unreadable
        return []
    out = []
    for text_line in raw:
        try:
            found = json.loads(text_line)
        except (ValueError, RecursionError):  # a list nested too deep to read is a line that can't be read
            continue
        if isinstance(found, dict) and isinstance(found.get("ended"), str) and found["ended"][:10] >= since:
            out.append(found)
    return out


def read_cache(root):
    try:
        found = json.loads((names.state_dir(root) / CACHE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def write_cache(root, cache):
    path = names.state_dir(root) / CACHE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        part.write_text(json.dumps(cache, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(part, path)
    except OSError:
        pass  # the spans stand without the cache; the next run asks gh again


def read_timeline(root, repo, base, line, tz, required):
    """The normalized timeline of the pull request line's run opened in repo, or None when gh couldn't say, or
    "none" when the run opened none of its own. required is a cache of each base's required checks."""
    owner, _, name = repo.partition("/")
    head = "loop/issue-{}".format(line.get("issue"))
    found = gh_json(root, ["api", "graphql", "-f", "query=" + QUERY, "-F", "owner=" + owner,
                                                   "-F", "name=" + name, "-F", "head=" + head])
    try:
        prs = found["data"]["repository"]["pullRequests"]["nodes"]
    except (KeyError, TypeError):
        return None
    started, ended = stamp(line.get("started"), tz), stamp(line.get("ended"), tz)
    for pr in prs if isinstance(prs, list) else []:
        opened = stamp(pr.get("createdAt"), tz) if isinstance(pr, dict) else None
        if opened is not None and started is not None and ended is not None \
                and started - OPENED_SLACK <= opened <= ended + OPENED_SLACK:
            key = (repo, base)
            if key not in required:
                required[key] = required_for(repo, base)
            if required[key] is None:
                return None
            return normalize(pr, required[key])
    return "none"


def merged_since(root, repo, since):
    """The numbers of repo's pull requests merged on or after since, or None when gh couldn't say."""
    found = gh_json(root, ["pr", "list", "--repo", repo, "--state", "merged", "--json", "number,mergedAt",
                           "--limit", "200"])
    if not isinstance(found, list):
        return None
    return {p["number"] for p in found if isinstance(p, dict) and isinstance(p.get("number"), int)
            and isinstance(p.get("mergedAt"), str) and p["mergedAt"][:10] >= since}


def sources(root, project=None):
    """(project or None, history path) for this repo and each project, or the one project asked for."""
    state = Path(root) / ".loop"
    found = [(None, state / "history.jsonl")]
    found += [(p.parent.name, p) for p in sorted(state.glob("projects/*/history.jsonl"))]
    found = [(name, path) for name, path in found if path.is_file()]
    return [(name, path) for name, path in found if project is None or name == project]


def waits(root, since, tz=None, project=None):
    """Every issue's spans since since, from this repo and each project's history, or project's alone.

    {issues: [{issue, project, spans, held, unread}], unread, left_out, open}: unread counts the issues gh
    couldn't read, whose GitHub spans are unknown; left_out the pull requests merged since that no loop run here
    opened, and the version 1 lines, which carry no ready time; open the pull requests not yet merged or closed,
    which are left for a later read."""
    tz = tz or datetime.datetime.now().astimezone().tzinfo
    cache, required = read_cache(root), {}
    issues, unread, left_out, still_open, changed = [], 0, 0, 0, False
    for name, path in sources(root, project):
        lines = history(path, since)
        repo, base = repo_of(root, name), base_of(root, name)
        matched = set()
        for found in lines:
            if found.get("v") != 2:
                left_out += 1
                continue
            if found.get("outcome") != "pr" or not isinstance(found.get("issue"), int):
                continue
            label = "{}issue-{}".format(name + "/" if name else "", found["issue"])
            key = "{}|{}|{}".format(repo, label, found.get("started"))
            pr = cache.get(key)
            if not isinstance(pr, dict):
                pr = read_timeline(root, repo, base, found, tz, required) if repo else None
                if pr == "none":
                    continue
                if isinstance(pr, dict) and not (pr.get("merged") or pr.get("closed")):
                    still_open += 1
                    continue
                if isinstance(pr, dict):
                    cache[key], changed = pr, True
            if isinstance(pr, dict) and isinstance(pr.get("number"), int):
                matched.add(pr["number"])
            unread += pr is None
            issues.append(dict({"issue": label, "project": name, "unread": pr is None}, **spans(found, pr, tz)))
        merged = merged_since(root, repo, since) if repo and lines else None
        left_out += len(merged - matched) if merged is not None else 0
    if changed:
        write_cache(root, cache)
    return {"issues": issues, "unread": unread, "left_out": left_out, "open": still_open}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--since", default=(datetime.date.today() - datetime.timedelta(days=14)).isoformat())
    parser.add_argument("--project", help="one project's issues alone, by its folder under projects/")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parent.parent
    print(json.dumps(waits(root, args.since, project=args.project), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
