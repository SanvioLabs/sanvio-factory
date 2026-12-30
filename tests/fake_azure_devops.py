"""A fake Azure DevOps for the loop's tests (SPEC-011 FS-002): an HTTP server on 127.0.0.1 that serves exactly the
calls in azure_devops.CALLS, at their api-version and content type, and records each one.

A request that isn't on the list, or carries the wrong api-version or content type, gets a 405 and goes in
refused, which a test fails on. So a test can pass only by making the calls it asserts, never by a fake that
says yes to anything.
"""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, unquote, urlsplit


def _route(template):
    """A template's path as a pattern: each {name} one path segment, as sent (quoted)."""
    parts = re.split(r"(\{\w+\})", template)
    return re.compile("/".join([r"/(?P<organisation>[^/]+)", "".join(
        "(?P<{}>[^/]+)".format(p[1:-1]) if p.startswith("{") else re.escape(p) for p in parts)]) + "$")


class FakeAzureDevOps:
    """reply(name, ...) sets what a call answers, in order, the last one standing for every later call; without
    one, a call answers 200 and {}. handle(name, fn) answers it with fn(call) -> (status, body, headers) instead,
    for a fake that keeps state. Each call is recorded as a dict: name, method, path, params (the path's names,
    decoded), query, body (parsed JSON), content_type and authorization."""

    def __init__(self, calls):
        self.calls = calls
        # A call whose query is fixed is matched on it too, and before one at the same path that has none.
        self.routes = sorted(((name, call.method, _route(call.path)) for name, call in calls.items()),
                             key=lambda route: -len(calls[route[0]].query))
        self.recorded, self.refused = [], []
        self.replies, self.handlers = {}, {}
        self.lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # quiet: the test reads recorded, not stderr
                pass

            def answer(self, method):
                fake.serve(self, method)

            def do_GET(self):
                self.answer("GET")

            def do_POST(self):
                self.answer("POST")

            def do_PATCH(self):
                self.answer("PATCH")

            def do_PUT(self):
                self.answer("PUT")

            def do_DELETE(self):
                self.answer("DELETE")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = "http://127.0.0.1:{}".format(self.server.server_address[1])
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    def reply(self, name, status=200, body=None, headers=None):
        assert name in self.calls, name
        self.replies.setdefault(name, []).append((status, {} if body is None else body, headers or {}))

    def handle(self, name, fn):
        assert name in self.calls, name
        self.handlers[name] = fn

    def named(self, name):
        return [c for c in self.recorded if c["name"] == name]

    def serve(self, request, method):
        split = urlsplit(request.path)
        length = int(request.headers.get("Content-Length") or 0)
        raw = request.rfile.read(length) if length else b""
        query = dict(parse_qsl(split.query, keep_blank_values=True))
        seen = {"method": method, "path": split.path, "query": query,
                "content_type": request.headers.get("Content-Type"),
                "authorization": request.headers.get("Authorization")}
        for name, want, route in self.routes:
            found = route.fullmatch(split.path)
            call = self.calls[name]
            if not found or method != want or any(query.get(k) != v for k, v in call.query.items()):
                continue
            if query.get("api-version") != call.version or \
                    (raw and seen["content_type"] != call.content_type):
                break
            try:
                body = json.loads(raw) if raw else None
            except ValueError:
                break
            seen.update(name=name, body=body, params={k: unquote(v) for k, v in found.groupdict().items()})
            with self.lock:
                self.recorded.append(seen)
                if name in self.handlers:
                    status, out, headers = self.handlers[name](seen)
                else:
                    queue = self.replies.get(name) or [(200, {}, {})]
                    status, out, headers = queue.pop(0) if len(queue) > 1 else queue[0]
            return self.send(request, status, out, headers)
        with self.lock:
            self.refused.append(seen)
        return self.send(request, 405, {"message": "not a call the client may make"}, {})

    @staticmethod
    def send(request, status, body, headers):
        data = json.dumps(body).encode() if body is not None else b""
        request.send_response(status)
        for key, value in headers.items():
            request.send_header(key, str(value))
        request.send_header("Content-Type", "application/json")
        request.send_header("Content-Length", str(len(data)))
        request.end_headers()
        request.wfile.write(data)


class Boards:
    """State behind the fake for the loop's issue side: work items, the project's tags and states, and pull requests.

    add(id, title, ...) puts a work item in. Its tags are a list; its state a name the type's states map to a
    category, as Azure Boards' Basic process does unless states says otherwise. depends_on lists its
    predecessors, prs the pull request ids it links to. A tag change carrying a stale /rev test gets the 412 a
    failed JSON Patch test gets. With edit_denied True, or a set holding its id, a change to a work item,
    validated or saved, gets the 403 an identity without Edit work items in this node gets; a validated one is
    never saved.

    pull(id, ...) puts a pull request in, in the shape Azure Repos returns, and evaluation(id, ...) a policy
    evaluation on one. Opening a pull request with no workItemRefs, or a description over DESCRIPTION_MOST, is
    refused with a 400, and a second active one from the same branch into the same target with a 409. fail[name]
    = (status, body) makes that call fail."""

    DESCRIPTION_MOST = 4000

    STATES = {"Issue": [{"name": "To Do", "category": "Proposed"}, {"name": "Doing", "category": "InProgress"},
                        {"name": "Done", "category": "Completed"}, {"name": "Removed", "category": "Removed"}]}

    def __init__(self, fake, organisation="fabrikam-example", project="Fabrikam Fiber", visibility="private"):
        self.fake, self.organisation, self.project, self.visibility = fake, organisation, project, visibility
        self.items, self.pulls, self.comments, self.tags = {}, {}, {}, []
        self.threads, self.policies, self.fail = {}, {}, {}
        self.denied, self.drop_evaluation = set(), None  # permission bits the identity lacks; one left unanswered
        self.edit_denied = False
        self.needs_work_item = True  # False for a project whose issues are in another tracker (SPEC-014)
        self.project_id, self.repo_id, self.next_pr = "p-guid", "r-guid", 100
        self.states = dict(self.STATES)
        for name, fn in (("wiql", self.wiql), ("work_items", self.work_items), ("work_item", self.work_item),
                         ("update_work_item", self.update), ("validate_work_item", self.validate),
                         ("add_comment", self.add_comment),
                         ("type_states", self.type_states), ("tags", self.list_tags), ("project", self.read_project),
                         ("pull_request", self.pull_request), ("pull_requests", self.pull_requests),
                         ("create_pull_request", self.create_pull_request), ("create_thread", self.create_thread),
                         ("policy_evaluations", self.policy_evaluations), ("repository", self.repository),
                         ("permissions", self.permissions)):
            fake.handle(name, self.failing(name, fn))

    def failing(self, name, fn):
        return lambda call: (*self.fail[name], {}) if name in self.fail else fn(call)

    def web_url(self):
        return "https://dev.azure.com/{}/{}/_git/web".format(self.organisation, self.project.replace(" ", "%20"))

    def pull(self, id, source="loop/issue-3", target="main", status="active", head="a" * 40, fork=False,
             closed=None, **more):
        pr = {"pullRequestId": id, "status": status, "sourceRefName": "refs/heads/" + source,
              "targetRefName": "refs/heads/" + target, "lastMergeSourceCommit": {"commitId": head},
              "repository": {"id": self.repo_id, "name": "web", "webUrl": self.web_url(),
                             "project": {"id": self.project_id, "name": self.project}}}
        if closed:
            pr["closedDate"] = closed
        if fork:
            pr["forkSource"] = {"name": "refs/heads/" + source, "repository": {"id": "someone-elses"}}
        pr.update(more)
        self.pulls[id] = pr
        return pr

    def evaluation(self, pr, name, status, blocking=True):
        artifact = "vstfs:///CodeReview/CodeReviewId/{}/{}".format(self.project_id, pr)
        self.policies.setdefault(artifact, []).append({
            "evaluationId": "e{}".format(len(self.policies.get(artifact, []))), "artifactId": artifact,
            "status": status, "configuration": {"isBlocking": blocking, "type": {"displayName": name}}})

    def add(self, id, title="A work item", description="", tags=(), state="To Do", kind="Issue", assigned=None,
            depends_on=(), prs=()):
        relations = [{"rel": "System.LinkTypes.Dependency-Reverse",
                      "url": "https://dev.azure.com/{}/_apis/wit/workItems/{}".format(self.organisation, d),
                      "attributes": {"isLocked": False, "name": "Predecessor"}} for d in depends_on]
        relations += [{"rel": "ArtifactLink", "url": "vstfs:///Git/PullRequestId/p-guid%2Fr-guid%2F{}".format(pr),
                       "attributes": {"name": "Pull Request"}} for pr in prs]
        fields = {"System.Title": title, "System.Description": description, "System.State": state,
                  "System.WorkItemType": kind, "System.TeamProject": self.project}
        if tags:
            fields["System.Tags"] = "; ".join(tags)
        if assigned:
            fields["System.AssignedTo"] = {"displayName": assigned.split("@")[0], "uniqueName": assigned}
        self.items[id] = {"id": id, "rev": 1, "fields": fields, "relations": relations}
        for tag in tags:
            if tag not in self.tags:
                self.tags.append(tag)

    def item_tags(self, id):
        return [t.strip() for t in (self.items[id]["fields"].get("System.Tags") or "").split(";") if t.strip()]

    def wiql(self, call):
        found = re.search(r"\[System\.Tags\] CONTAINS '((?:[^']|'')*)'", (call["body"] or {}).get("query", ""))
        word = found.group(1).replace("''", "'").lower() if found else None
        ids = [i for i, item in sorted(self.items.items())
               if word is None or word in (item["fields"].get("System.Tags") or "").lower()]
        return 200, {"workItems": [{"id": i} for i in ids]}, {}

    def work_items(self, call):
        ids = [int(i) for i in call["query"].get("ids", "").split(",") if i]
        if len(ids) > 200:
            return 400, {"message": "too many ids"}, {}
        return 200, {"count": len(ids), "value": [self.items[i] for i in ids if i in self.items]}, {}

    def work_item(self, call):
        item = self.items.get(int(call["params"]["id"])) if call["params"]["id"].isdigit() else None
        return (200, item, {}) if item else (404, {"message": "not found"}, {})

    def validate(self, call):
        item = self.items.get(int(call["params"]["id"]))
        if item is None:
            return 404, {}, {}
        if self.edit_denied is True or item["id"] in (self.edit_denied or ()):
            return 403, {"message": "no permission to edit work items in this area"}, {}
        return 200, json.loads(json.dumps(item)), {}

    def update(self, call):
        id = int(call["params"]["id"])
        item = self.items.get(id)
        if item is None:
            return 404, {}, {}
        if self.edit_denied is True or item["id"] in (self.edit_denied or ()):
            return 403, {"message": "no permission to edit work items in this area"}, {}
        for op in call["body"]:
            if op["op"] == "test" and op["path"] == "/rev" and op["value"] != item["rev"]:
                return 412, {"message": "rev mismatch"}, {}
        for op in call["body"]:
            if not op["path"].startswith("/fields/"):
                continue
            name = op["path"][len("/fields/"):]
            if op["op"] == "remove":
                item["fields"].pop(name, None)
            elif name != "System.Tags" or op["value"]:  # Azure leaves the tags as they were when they're set to ""
                item["fields"][name] = op["value"]
        item["rev"] += 1
        return 200, item, {}

    def add_comment(self, call):
        self.comments.setdefault(int(call["params"]["id"]), []).append(call["body"]["text"])
        return 200, {"id": 1}, {}

    def type_states(self, call):
        states = self.states.get(call["params"]["type"])
        return (200, {"count": len(states), "value": states}, {}) if states else (404, {}, {})

    def list_tags(self, call):
        return 200, {"count": len(self.tags), "value": [{"name": t} for t in self.tags]}, {}

    def read_project(self, call):
        return 200, {"id": self.project_id, "name": self.project, "visibility": self.visibility}, {}

    def repository(self, call):
        return 200, {"id": self.repo_id, "name": "web", "webUrl": self.web_url(),
                     "project": {"id": self.project_id, "name": self.project}}, {}

    def permissions(self, call):
        asked = (call["body"] or {}).get("evaluations") or []
        return 200, {"alwaysAllowAdministrators": (call["body"] or {}).get("alwaysAllowAdministrators"),
                     "evaluations": [dict(e, value=e.get("permissions") not in self.denied) for e in asked
                                     if e.get("permissions") != self.drop_evaluation]}, {}

    def pull_request(self, call):
        pr = self.pulls.get(int(call["params"]["id"])) if call["params"]["id"].isdigit() else None
        return (200, pr, {}) if pr else (404, {"message": "not found"}, {})

    def pull_requests(self, call):
        query = call["query"]
        source = query.get("searchCriteria.sourceRefName")
        status = query.get("searchCriteria.status", "active")
        found = [pr for _, pr in sorted(self.pulls.items())
                 if (source is None or pr.get("sourceRefName") == source)
                 and (status == "all" or pr.get("status") == status)]
        found = found[:int(query.get("$top", "101"))]
        return 200, {"count": len(found), "value": found}, {}

    def create_pull_request(self, call):
        body = call["body"] or {}
        if self.needs_work_item and not body.get("workItemRefs"):
            return 400, {"message": "the fake refuses a pull request linked to no work item"}, {}
        # Azure Repos counts a description in UTF-16 code units, so a character past U+FFFF counts twice
        # (measured 2026-12-21: 4,000 code points with one emoji were refused as over 4000 characters).
        if len((body.get("description") or "").encode("utf-16-le")) // 2 > self.DESCRIPTION_MOST:
            return 400, {"message": "description too long"}, {}
        for pr in self.pulls.values():
            if pr.get("status") == "active" and pr.get("sourceRefName") == body.get("sourceRefName") and \
                    pr.get("targetRefName") == body.get("targetRefName"):
                return 409, {"message": "an active pull request for the source and target branch already exists"}, {}
        self.next_pr += 1
        source, target = (body.get(k, "")[len("refs/heads/"):] for k in ("sourceRefName", "targetRefName"))
        pr = self.pull(self.next_pr, source, target, title=body.get("title"), description=body.get("description"),
                       workItemRefs=body.get("workItemRefs"))
        return 201, pr, {}

    def create_thread(self, call):
        id = int(call["params"]["id"]) if call["params"]["id"].isdigit() else None
        if id not in self.pulls:
            return 404, {"message": "not found"}, {}
        self.threads.setdefault(id, []).append(call["body"])
        return 200, dict(call["body"], id=len(self.threads[id])), {}

    def policy_evaluations(self, call):
        found = self.policies.get(call["query"].get("artifactId"), [])
        return 200, {"count": len(found), "value": found}, {}
