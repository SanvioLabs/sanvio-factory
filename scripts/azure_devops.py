"""Azure DevOps for the loop (SPEC-011 Goal 1): reading an Azure Repos origin, and the client the loop's Azure
DevOps host calls the REST API through.

Standard library only, as the rest of scripts/ is (NFR-002). Azure DevOps Services only, dev.azure.com and the
older <organisation>.visualstudio.com; Azure DevOps Server is out of scope (Q4).
"""

import collections
import json
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from urllib.parse import quote, unquote, urlencode

AzureRepo = collections.namedtuple("AzureRepo", "organisation project repository")

# An organisation's name as Azure DevOps allows it: letters, digits and hyphens, a letter or digit at each end.
ORGANISATION = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,48}[A-Za-z0-9])?")
# The characters Azure DevOps refuses in a project's or repository's name, control characters, and a percent
# sign, which only a name decoded twice would carry.
REFUSED_IN_NAME = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|;#$%{},+=\[\]]')

# Each form a clone URL takes, matched whole and case-blind on the host. A path segment is anything but a slash,
# a query or a fragment, so neither can hide in one; its name is checked once decoded.
_SEGMENT = r"[^/?#\s]+"
FORMS = (
    re.compile(r"https://(?:[^@/?#\s]*@)?dev\.azure\.com/(?P<org>{0})/(?:(?P<project>{0})/)?_git/(?P<repo>{0})/?"
               .format(_SEGMENT), re.I),
    re.compile(r"https://(?:[^@/?#\s]*@)?(?P<org>[A-Za-z0-9-]+)\.visualstudio\.com/(?:DefaultCollection/)?"
               r"(?:(?P<project>{0})/)?_git/(?P<repo>{0})/?".format(_SEGMENT), re.I),
    re.compile(r"(?:ssh://)?git@ssh\.dev\.azure\.com[:/]v3/(?P<org>{0})/(?P<project>{0})/(?P<repo>{0})/?"
               .format(_SEGMENT), re.I),
    re.compile(r"(?:ssh://)?[^@/?#\s]+@vs-ssh\.visualstudio\.com[:/]v3/(?P<org>{0})/(?P<project>{0})/(?P<repo>{0})/?"
               .format(_SEGMENT), re.I),
)


def _name(raw):
    """A project's or repository's name, decoded once, or None where Azure DevOps wouldn't have it."""
    name = unquote(raw)
    # A leading dot refuses "." and ".." too.
    if not name or len(name) > 64 or name.startswith(("_", ".")) or name.endswith(".") \
            or REFUSED_IN_NAME.search(name):
        return None
    return name


def repo_of(url):
    """The AzureRepo an Azure Repos clone URL names, or None for any other URL. Any user or password in the URL
    is dropped: only the three names are kept."""
    if not isinstance(url, str):
        return None
    for form in FORMS:
        found = form.fullmatch(url)
        if not found:
            continue
        organisation = found.group("org")
        if not ORGANISATION.fullmatch(organisation):
            return None
        repository = _name(found.group("repo"))
        project = _name(found.group("project")) if found.group("project") else repository
        if repository is None or project is None:
            return None
        return AzureRepo(organisation, project, repository)
    return None


# Where every call goes. Nothing in loop.json or the environment changes it, so a clone can't send the token
# anywhere else; a test patches it to reach the fake.
BASE = "https://dev.azure.com"
# Azure DevOps' application ID in Microsoft Entra, which az takes as --resource (Microsoft Learn, "Use Microsoft
# Entra tokens with the Azure CLI": "Use the Azure DevOps application ID, not our resource URI"; read 2026-12-11).
RESOURCE = "499b84ac-1321-427f-aa17-267ca6975798"
# Entra access tokens last an hour (Microsoft Learn, entra-oauth). Fetched again after this many seconds.
TOKEN_SECONDS = 50 * 60
AZ_TIMEOUT = 60  # seconds az may take to answer before the sign-in fails
CALL_TIMEOUT = 60  # seconds a call may take
# The longest wait the client takes for the request limit, Retry-After or X-RateLimit-Delay. A longer one fails
# the call instead: the loop's next poll tries again, rather than a worker sleeping for an hour.
MAX_WAIT = 300
JSON = "application/json"
JSON_PATCH = "application/json-patch+json"

Call = collections.namedtuple("Call", "method path version content_type query")


def _call(method, path, version, content_type=JSON, query=None):
    return Call(method, path, version, content_type, query or {})


# Every call the client can make: method, path after the organisation, api-version, content type and any query
# it always carries. A call not named here is refused before anything is sent, and the fake backend serves these
# alone. None of them completes, approves or votes on a pull request (REQ-009): that would be a PATCH or PUT on
# one, or its reviewers. This list is the barrier, not the identity's permissions, since contributing to a pull
# request includes voting on it. Two are preview api-versions, pinned: comments and policy evaluations.
CALLS = {
    "wiql": _call("POST", "{project}/_apis/wit/wiql", "7.1"),
    "work_items": _call("GET", "{project}/_apis/wit/workitems", "7.1"),
    "work_item": _call("GET", "{project}/_apis/wit/workitems/{id}", "7.1"),
    "update_work_item": _call("PATCH", "{project}/_apis/wit/workitems/{id}", "7.1", JSON_PATCH),
    "comments": _call("GET", "{project}/_apis/wit/workItems/{id}/comments", "7.1-preview.4"),
    "add_comment": _call("POST", "{project}/_apis/wit/workItems/{id}/comments", "7.1-preview.4",
                         query={"format": "markdown"}),
    "type_states": _call("GET", "{project}/_apis/wit/workitemtypes/{type}/states", "7.1"),
    "tags": _call("GET", "{project}/_apis/wit/tags", "7.1"),
    "project": _call("GET", "_apis/projects/{project}", "7.1"),
    "pull_requests": _call("GET", "{project}/_apis/git/repositories/{repo}/pullrequests", "7.1"),
    "pull_request": _call("GET", "{project}/_apis/git/repositories/{repo}/pullrequests/{id}", "7.1"),
    "create_pull_request": _call("POST", "{project}/_apis/git/repositories/{repo}/pullrequests", "7.1"),
    "create_thread": _call("POST", "{project}/_apis/git/repositories/{repo}/pullRequests/{id}/threads", "7.1"),
    "policy_evaluations": _call("GET", "{project}/_apis/policy/evaluations", "7.1-preview.1"),
    "permissions": _call("POST", "_apis/security/permissionevaluationbatch", "7.1"),
}
# The path names the client fills from the repo it was made for, which a caller can't set.
FIXED = frozenset(("project", "repo"))
NAMES = re.compile(r"\{(\w+)\}")


class AzureDevOpsError(Exception):
    """A call that failed: its operation and HTTP status, or why it never got one. Never the response's body or
    a header, which can carry what the request sent (OBS-002)."""

    def __init__(self, operation, status=None, why=None):
        self.operation, self.status = operation, status
        super().__init__("azure-devops {}: {}".format(operation, "HTTP {}".format(status) if status else why))


class SignInError(AzureDevOpsError):
    """az couldn't give a token: not installed, signed out, or no answer."""

    def __init__(self, why):
        super().__init__("sign-in", why=why)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would follow a redirect with the Authorization header still on it, to whatever host it names. The
    client follows none: a redirect is a failed call."""

    def redirect_request(self, *args, **kwargs):
        return None


def _seconds(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    return seconds if seconds >= 0 else None


class Client:
    """Calls Azure DevOps' REST API for one repo's organisation and project, as the identity az is signed in as.

    The token comes from az when it's first needed and again after TOKEN_SECONDS or a 401. It's held in memory
    and sent only in the Authorization header: never logged, written, put in a URL or a command line, or kept
    on an error (SEC-001). log takes one line for each call that fails, naming the operation and the status.
    sleep and clock are time's, swapped in tests."""

    def __init__(self, repo, log, az="az", sleep=time.sleep, clock=time.monotonic):
        self.repo, self.log, self.az, self.sleep, self.clock = repo, log, az, sleep, clock
        self._token, self._fetched, self._ready_at = None, None, None
        self._opener = urllib.request.build_opener(_NoRedirect())

    def call(self, name, query=None, body=None, **params):
        """The parsed JSON a call on CALLS answers with, or None for an empty answer. Raises AzureDevOpsError,
        after one log line, for a call off the list, a failed sign-in or a failed call."""
        try:
            return self._call(name, query, body, params)
        except AzureDevOpsError as err:
            self.log(str(err))
            raise

    def _call(self, name, query, body, params):
        call = CALLS.get(name) if isinstance(name, str) else None
        if call is None:
            raise AzureDevOpsError(repr(name)[:60], why="not a call the client makes")
        if FIXED & set(params) or "api-version" in (query or {}):
            raise AzureDevOpsError(name, why="a caller set the project, the repository or the api-version")
        values = dict(params, project=self.repo.project, repo=self.repo.repository)
        missing = [key for key in NAMES.findall(call.path) if values.get(key) in (None, "")]
        if missing:
            raise AzureDevOpsError(name, why="no {} given".format(", ".join(missing)))
        path = NAMES.sub(lambda found: quote(str(values[found.group(1)]), safe=""), call.path)
        url = "{}/{}/{}?{}".format(BASE, quote(self.repo.organisation, safe=""), path,
                                   urlencode(dict(query or {}, **call.query, **{"api-version": call.version})))
        data = None if body is None else json.dumps(body).encode("utf-8")
        retried_sign_in = retried_limit = False
        while True:
            self._wait()
            status, headers, raw = self._send(name, call, url, data)
            self._note_limits(headers)
            if status == 401 and not retried_sign_in:
                retried_sign_in, self._token = True, None
                continue
            if status == 429 and not retried_limit:
                wait = _seconds(headers.get("Retry-After"))
                if wait is not None and wait <= MAX_WAIT:
                    retried_limit, self._ready_at = True, None
                    self.sleep(wait)
                    continue
            if not 200 <= status < 300:
                raise AzureDevOpsError(name, status)
            if not raw:
                return None
            try:
                return json.loads(raw)
            except ValueError:
                raise AzureDevOpsError(name, why="answered with something that isn't JSON")

    def _send(self, name, call, url, data):
        """(status, headers, body) for one request. A status that isn't 2xx comes back as itself, redirects
        included; a request that never got an answer raises."""
        request = urllib.request.Request(url, data=data, method=call.method)
        request.add_header("Authorization", "Bearer " + self._fresh_token())
        request.add_header("Accept", JSON)
        if data is not None:
            request.add_header("Content-Type", call.content_type)
        try:
            # BASE is a fixed https address, never a setting, so no scheme a caller chose is opened.
            with self._opener.open(request, timeout=CALL_TIMEOUT) as answer:  # nosec B310
                return answer.status, answer.headers, answer.read()
        except urllib.error.HTTPError as err:
            with err:
                return err.code, err.headers, b""
        except (urllib.error.URLError, OSError):
            raise AzureDevOpsError(name, why="couldn't reach Azure DevOps")

    def _fresh_token(self):
        if self._token is None or self.clock() - self._fetched >= TOKEN_SECONDS:
            self._token, self._fetched = self._sign_in(), self.clock()
        return self._token

    def _sign_in(self):
        """A token from az, its exit code alone kept when it fails: az's own output can carry account details."""
        az = shutil.which(self.az)
        if az is None:
            raise SignInError("az isn't installed")
        try:
            # A fixed argv and no shell.
            done = subprocess.run(  # nosec B603
                [az, "account", "get-access-token", "--resource", RESOURCE, "--query", "accessToken", "-o", "tsv"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=AZ_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise SignInError("az didn't answer in {}s".format(AZ_TIMEOUT))
        except OSError:
            raise SignInError("az couldn't be run")
        if done.returncode != 0:
            raise SignInError("az exited {}; run az login".format(done.returncode))
        token = done.stdout.decode("utf-8", "replace").strip()
        if not token or any(c.isspace() for c in token):
            raise SignInError("az printed no token")
        return token

    def _note_limits(self, headers):
        """Azure DevOps' request limit (Microsoft Learn, "Rate and usage limits": 200 TSTUs in any sliding
        five-minute window): Retry-After, or no requests left with a delay given, puts off the next call."""
        wait = _seconds(headers.get("Retry-After"))
        if wait is None and (headers.get("X-RateLimit-Remaining") or "").strip() == "0":
            wait = _seconds(headers.get("X-RateLimit-Delay"))
        self._ready_at = self.clock() + min(wait, MAX_WAIT) if wait else None

    def _wait(self):
        if self._ready_at is not None:
            left = self._ready_at - self.clock()
            self._ready_at = None
            if left > 0:
                self.sleep(left)

