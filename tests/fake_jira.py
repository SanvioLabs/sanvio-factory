"""A fake Jira Cloud for the loop's tests (SPEC-014 FS-004): an HTTP server on 127.0.0.1 that serves exactly the calls in
jira.CALLS and records each one, with one site's tickets behind it.

A request that isn't on the list gets a 405 and goes in refused, which a test fails on. So a test can pass only by
making the calls it asserts, never by a fake that says yes to anything.

Its search is an index that a change doesn't reach until reindex(), as Jira's can lag, except for a ticket named in
reconcileIssues. Its bulk read answers in id order whatever was asked, and an old key answers with the ticket it was
moved to, as Jira's do.
It comes from the jira extension of Sanvio Factory Extensions by Sanvio Labs, MIT:
https://github.com/SanvioLabs/sanvio-factory-extensions
From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""

import copy
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, unquote, urlsplit

DONE = ("Done", "done")
OPEN = ("To Do", "new")


def doc(*content):
    return {"type": "doc", "version": 1, "content": list(content)}


def para(*content):
    return {"type": "paragraph", "content": [{"type": "text", "text": c} if isinstance(c, str) else c
                                              for c in content]}


class FakeJira:
    def __init__(self, calls, cloud_id):
        self.calls, self.cloud_id = calls, cloud_id
        self.tickets, self.index, self.moved, self.comments = {}, {}, {}, {}
        self.recorded, self.refused, self.fail, self.waits = [], [], {}, []
        self.account, self.page, self.locked = "acct-me", 100, set()
        self.permissions = {"BROWSE_PROJECTS": True, "EDIT_ISSUES": True, "ADD_COMMENTS": True}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # quiet: the test reads recorded, not stderr
                pass

            def answer(self):
                fake.serve(self)
            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = answer

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = "http://127.0.0.1:{}".format(self.server.server_address[1])
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def add(self, key, summary="A ticket", description=None, labels=(), status=OPEN, assigned=None, level=0,
            blocked_by=(), blocks=()):
        """A ticket, in the search's index too, with its links as Jira gives them from its own side."""
        kind = {"name": "Blocks", "inward": "is blocked by", "outward": "blocks"}
        fields = dict({"summary": summary, "description": description, "labels": list(labels),
                       "status": {"name": status[0], "statusCategory": {"key": status[1]}},
                       "assignee": {"accountId": assigned} if assigned else None,
                       "issuetype": {"name": "Epic" if level else "Story", "hierarchyLevel": level},
                       "issuelinks": [{"type": kind, "inwardIssue": {"key": k}} for k in blocked_by]
                       + [{"type": kind, "outwardIssue": {"key": k}} for k in blocks]})
        id = str(10000 + len(self.tickets))
        self.tickets[id] = {"id": id, "key": key, "fields": fields}
        self.reindex()
        return id

    def reindex(self):
        self.index = copy.deepcopy(self.tickets)

    def ticket(self, key):
        key = self.moved.get(key, key)
        return next((t for t in self.tickets.values() if key in (t["key"], t["id"])), None)

    def named(self, name):
        return [call for call in self.recorded if call["name"] == name]

    @staticmethod
    def shown(ticket, fields):
        return {"id": ticket["id"], "key": ticket["key"],
                "fields": {f: ticket["fields"][f] for f in fields if f in ticket["fields"]}}

    def serve(self, request):
        split = urlsplit(request.path)
        raw = request.rfile.read(int(request.headers.get("Content-Length") or 0))
        prefix = "/{}/rest/api/3/".format(self.cloud_id)
        seen = {"method": request.command, "path": split.path, "query": dict(parse_qsl(split.query)),
                "body": json.loads(raw) if raw else None, "authorization": request.headers.get("Authorization")}
        status, body, headers = 405, {"message": "not a call the tracker may make"}, {}
        for name, call in self.calls.items():
            route = re.escape(call.path).replace(re.escape("{key}"), "(?P<key>[^/]+)")
            found = re.fullmatch(re.escape(prefix) + route, split.path)
            if found and call.method == request.command and split.path.startswith(prefix):
                # issue/bulkfetch would also match issue/{key}, but no call posts to that.
                seen.update(name=name, key=unquote(found.groupdict().get("key") or ""))
                self.recorded.append(seen)
                if self.waits:
                    status, body, headers = 429, {}, {"Retry-After": self.waits.pop(0)}
                elif name in self.fail:
                    # A list fails one call each, in order, and then no more. Anything else fails every call.
                    now = self.fail[name].pop(0) if isinstance(self.fail[name], list) else self.fail[name]
                    if self.fail[name] == []:
                        del self.fail[name]
                    status, body, headers = (tuple(now) + ({},))[:3]
                else:
                    status, body = getattr(self, "on_" + name)(seen)
                break
        else:
            self.refused.append(seen)
        data = b"" if body is None else json.dumps(body).encode()
        request.send_response(status)
        for key, value in headers.items():
            request.send_header(key, value)
        request.send_header("Content-Length", str(len(data)))
        request.end_headers()
        request.wfile.write(data)

    def on_myself(self, call):
        return 200, {"accountId": self.account, "displayName": "Loop"}

    def on_permissions(self, call):
        if "issueKey" in call["query"] and call["query"]["issueKey"] in self.locked:
            return 200, {"permissions": {name: {"key": name, "havePermission": name == "BROWSE_PROJECTS"}
                                         for name in call["query"]["permissions"].split(",")}}
        return 200, {"permissions": {name: {"key": name, "havePermission": self.permissions.get(name, False)}
                                     for name in call["query"]["permissions"].split(",")}}

    def on_search(self, call):
        body = call["body"]
        if len(body.get("reconcileIssues", [])) > 50 or not all(isinstance(i, int) for i in body.get("reconcileIssues", [])):
            return 400, {"errorMessages": ["reconcileIssues takes at most 50 numbers"]}
        jql, fresh = body["jql"], {str(i) for i in body.get("reconcileIssues", [])}
        rows = [self.tickets[i] if i in fresh else t for i, t in self.index.items()]
        labelled = re.fullmatch(r'project = "([^"]+)" AND labels = "((?:[^"\\]|\\.)+)" AND statusCategory != Done '
                                r"ORDER BY key ASC", jql)
        if labelled:
            word = re.sub(r"\\(.)", r"\1", labelled.group(2)).lower()
            rows = [t for t in rows if t["key"].startswith(labelled.group(1) + "-")
                    and word in [label.lower() for label in t["fields"]["labels"]]
                    and t["fields"]["status"]["statusCategory"]["key"] != "done"]
        else:
            return 400, {"errorMessages": ["the fake doesn't know this search"]}
        start = int(body.get("nextPageToken") or 0)
        found = {"issues": [{"id": t["id"], "key": t["key"]} for t in rows[start:start + self.page]],
                 "isLast": start + self.page >= len(rows)}
        if not found["isLast"]:
            found["nextPageToken"] = str(start + self.page)
        return 200, found

    def on_issues(self, call):
        wanted = call["body"]["issueIdsOrKeys"]
        if len(wanted) > 100 or not wanted:
            return 400, {}
        rows = sorted((t for t in (self.ticket(k) for k in wanted) if t), key=lambda t: int(t["id"]))
        return 200, {"issues": [self.shown(t, call["body"]["fields"]) for t in rows]}

    def on_issue(self, call):
        ticket = self.ticket(call["key"])
        return (200, self.shown(ticket, call["query"]["fields"].split(","))) if ticket else (404, {})

    def on_labels(self, call):
        ticket = self.ticket(call["key"])
        for change in call["body"]["update"]["labels"]:
            labels = ticket["fields"]["labels"]
            if "remove" in change:
                ticket["fields"]["labels"] = [label for label in labels if label != change["remove"]]
            elif change["add"] not in labels:
                ticket["fields"]["labels"] = labels + [change["add"]]
        return 204, None

    def on_comment(self, call):
        self.comments.setdefault(call["key"], []).append(call["body"]["body"])
        return 201, {"id": "1"}
