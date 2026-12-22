#!/usr/bin/env python3
"""Report what a pull request changes in a project's npm dependencies and its GitHub Actions workflows.

It reads package.json, .npmrc and the lockfile npm would use (npm-shrinkwrap.json,
or else package-lock.json) from a base tree and a head tree, as data, and the
JSON osv-scanner wrote for each lockfile. It also reads the workflows in
.github/workflows/, for the actions they use and the permissions they ask for. It
writes the findings as JSON, and a short markdown summary for the pull request.
It never installs, builds or runs anything from either tree, fetches nothing, and
always exits 0: it reports, and a person decides.

    python3 npm_dep_diff.py --base base --head head \\
        --osv-base osv-base.json --osv-head osv-head.json \\
        --out npm-dep-diff.json --summary npm-dep-diff.md

docs/npm-dependency-diff.md in Sanvio Factory has the rules and the setup.
Standard library only, so a project copies this one file.
"""
import argparse
import collections
import json
import os
import posixpath
import re
import sys
import unicodedata

FORMAT_VERSION = 1
NPMRC = ".npmrc"
# Read from the base only, so a pull request can't approve its own mirror.
CONFIG = ".npm-dep-diff.json"
DEFAULT_REGISTRY = "https://registry.npmjs.org"
# npm reads the first of these that exists and ignores the other.
LOCKFILES = ("npm-shrinkwrap.json", "package-lock.json")
SECTIONS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
# Every rule, in the order findings are listed: what most needs a person's eyes comes first,
# so the summary's cap cuts the plain additions and bumps before anything else.
RULES = (
    "NPM-OSV-NEW",
    "NPM-INPUT-ERROR",
    "NPM-LOCK-UNSUPPORTED",
    "NPM-SOURCE-UNEXPECTED",
    "ACTIONS-UNREADABLE",
    "ACTIONS-PERMISSIONS",
    "ACTIONS-UNPINNED",
    "ACTIONS-NEW-OWNER",
    "NPM-GIT-OR-URL",
    "NPM-SOURCE-CHANGED",
    "NPM-INTEGRITY-CHANGED",
    "NPM-ALIAS",
    "NPM-LINK",
    "NPM-REGISTRY-CONFIG",
    "NPM-LOCKFILE-CHANGED",
    "NPM-LOCK-INCOMPLETE",
    "NPM-MANIFEST-WITHOUT-LOCK",
    "NPM-LOCK-WITHOUT-MANIFEST",
    "ACTIONS-ADDED",
    "ACTIONS-REMOVED",
    "ACTIONS-MOVED",
    "NPM-ADDED",
    "NPM-REMOVED",
    "NPM-VERSION",
)
SUMMARY_LIMIT = 50
SUMMARY_BYTES = 55000  # GitHub refuses a comment over 65,536 characters, and the last one would stay up
CUT = 200
VIA_SHOWN = 5
STEPS = 2000000  # the most work spent tracing who needs what, so a huge lockfile can't stall the job

URL = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://([^/?#]*)(.*)$", re.S)
HOST_PORT = re.compile(r"^(\[[^\]]*\]|[^:]*)(?::([0-9]{0,5}))?$")
DEFAULT_PORTS = {"http": 80, "https": 443}
GIT_SOURCE = re.compile(r"^(?:git\+|git:|github:|gitlab:|bitbucket:|gist:|ssh:)", re.I)
GIT_SUFFIX = re.compile(r"\.git(?:#|$)", re.I)
HTTP = re.compile(r"^https?:", re.I)
HTTP_WELL_FORMED = re.compile(r"^https?://[^/]", re.I)
DOT_SEGMENT = re.compile(r"/(?:\.|%2e){1,2}(?:[/?#]|$)", re.I)
ESCAPED_SCOPE = re.compile(r"/(@[^/%]+)%2f", re.I)
ARCHIVE = re.compile(r"\.(?:tgz|tar\.gz|tar)$", re.I)  # npm takes a bare express.tgz for a file
LOCAL = re.compile(r"^(?:file:|link:|\.{1,2}(?:/|$)|/|~/)", re.I)
# user/repo, npm's shorthand for a GitHub repository. No semver range has a /.
GITHUB_SHORTHAND = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:#.*)?$")
# What a shown value never holds: a URL's user and password, and the values in its query. Either can be a token.
USERINFO = re.compile(r"(:/+|//)[^/\\?#\s]*@")
BARE_USERINFO = re.compile(r"^(?!npm:|workspace:)[^\s/@:]+:[^\s/@]+@")
QUERY_VALUE = re.compile(r"([?&][^=?&#\s]*=)[^&#\s]+")
# The keys at a lockfile's top level that decide what's installed or scanned.
LOCK_KEYS = frozenset(("lockfileVersion", "packages", "dependencies", "name", "version"))
FOLDED_LOCK_KEYS = frozenset(key.casefold() for key in LOCK_KEYS)
# Every key npm writes in a package's entry. Another one is reported, since tools can act on it: npm downloads
# from _resolved when there's no resolved, and osv-scanner takes Version for version.
ENTRY_KEYS = frozenset("""
    name version resolved integrity link inBundle bundled dev optional devOptional peer extraneous
    hasInstallScript hasShrinkwrap deprecated license licenses engines os cpu libc funding bin workspaces
    dependencies devDependencies optionalDependencies peerDependencies peerDependenciesMeta
    bundleDependencies bundledDependencies acceptDependencies
""".split())
PACKAGE_NAME = re.compile(r"^(?:@[a-z0-9~_.-]+/)?[a-z0-9~_.-]+\Z", re.I)
BUILD = r"[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*"
VERSION = re.compile(r"^(?=.{1,200}\Z)([0-9]{1,15})\.([0-9]{1,15})\.([0-9]{1,15})(?:-(" + BUILD + r"))?(?:\+" + BUILD + r")?\Z")
# What JavaScript's trim() takes off. Python's strip() takes off more, and a setting npm no longer knows would
# look unchanged.
JS_SPACE = "\t\n\x0b\x0c\r \xa0\u1680\u2028\u2029\u202f\u205f\u3000\ufeff" + "".join(map(chr, range(0x2000, 0x200b)))
# The .npmrc settings whose names are shown. Any other line is named by its number: on a malformed line, what
# comes before the = can be the secret itself.
NPMRC_KEYS = frozenset("""
    registry replace-registry-host omit-lockfile-registry-resolved _auth _authToken _password username email
    always-auth strict-ssl ca cafile cert certfile key keyfile proxy https-proxy noproxy ignore-scripts
    allow-scripts allow-git allow-remote allow-file allow-directory script-shell node-options package-lock
    package-lock-only lockfile-version shrinkwrap legacy-peer-deps strict-peer-deps force engine-strict omit
    include only optional production install-strategy install-links global-style legacy-bundling prefer-dedupe
    prefer-offline prefer-online offline before min-release-age cache prefix userconfig globalconfig git scope
    access tag provenance save save-exact save-prefix audit audit-level fund loglevel progress
    update-notifier workspaces workspace include-workspace-root foreground-scripts
""".split())
NPMRC_SCOPED = re.compile(r"^@[a-z0-9._~-]+:registry\Z", re.I)
NPMRC_HOST = re.compile(r"^//[a-z0-9.-]+(?::[0-9]{1,5})?/(?:[a-z0-9._~/-]*/)?:"
                        r"(?:_authToken|_auth|_password|username|email|always-auth|certfile|keyfile)\Z", re.I)
WORKFLOWS = ".github/workflows"
WORKFLOW_BYTES = 1000000  # far past any real workflow, so a huge one can't stall the job
COMMIT_SHA = re.compile(r"^[0-9a-f]{40}\Z", re.I)
DOCKER = "docker://"
LEVELS = ("none", "read", "write")  # a permission's levels, each granting more than the one before
FLOW_PERMISSION = re.compile(r"[ \t]*(['\"]?)([A-Za-z0-9_-]+)\1[ \t]*:[ \t]+(['\"]?)(none|read|write)\3[ \t]*\Z")
# What YAML parsers disagree on, or don't allow: most control characters, and the line breaks only some of them know.
YAML_REFUSED = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ufeff]")
YAML_COMMENT = re.compile(r"[ \t]#")
YAML_COLON = re.compile(r":(?=[ \t]|\Z)")
YAML_MARKER = re.compile(r"(?:---|\.\.\.)(?=[ \t]|\Z)")
YAML_BLOCK = re.compile(r"[|>](?:([1-9])[+-]?|[+-]([1-9])?)?(?:[ \t]+#.*)?\Z")
YAML_NULLS = frozenset(("~", "null", "Null", "NULL"))


def redact(text):
    """A value as it can be shown: no user or password from a URL, and no value from its query."""
    return QUERY_VALUE.sub(r"\1...", BARE_USERINFO.sub("", USERINFO.sub(r"\1", text)))


class Findings:
    """The findings, each kept with its template and values so the summary can escape the values alone."""

    def __init__(self):
        self.items = []
        self.same = False  # whether everything compared is the same on both sides

    def add(self, rule, package, template, *values, **kwargs):
        assert rule in RULES, rule
        values = tuple(redact(str(v)) for v in values)
        item = {"rule": rule, "package": redact(str(package)), "detail": template.format(*values)}
        via = kwargs.get("via")
        if via:
            item["via"] = sorted(redact(v) for v in via)
        self.items.append((item, template, values))

    def ordered(self):
        return sorted(self.items, key=lambda i: (RULES.index(i[0]["rule"]), i[0]["package"], i[0]["detail"]))


# Reading the trees, as data.

def read_text(root, name, label, findings):
    """('ok', text), ('absent', None) or ('error', None). A symlink isn't followed: it could point anywhere on the runner."""
    path = os.path.join(root, name)
    if os.path.islink(path):
        findings.add("NPM-INPUT-ERROR", label, "{} is a symlink, so it wasn't read", label)
        return "error", None
    if not os.path.exists(path):
        return "absent", None
    if not os.path.isfile(path):
        findings.add("NPM-INPUT-ERROR", label, "{} isn't a file, so it wasn't read", label)
        return "error", None
    try:
        # As npm reads it: a byte-order mark dropped, and bytes that aren't UTF-8 replaced rather than refused.
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
            return "ok", handle.read()
    except OSError as error:
        findings.add("NPM-INPUT-ERROR", label, "{} couldn't be read ({})", label, type(error).__name__)
        return "error", None


def parse_int(digits):
    """A number of any length. Newer Pythons refuse to make an int of thousands of digits, and npm doesn't."""
    return int(digits) if len(digits) < 16 else float(digits)


def read_json(root, name, label, findings):
    """('ok', object), ('absent', None) or ('error', None)."""
    status, text = read_text(root, name, label, findings)
    if status != "ok":
        return status, None
    repeated = []

    def pairs(found):
        made = dict(found)
        if len(made) != len(found):
            repeated.append(True)
        return made

    try:
        data = json.loads(text, parse_int=parse_int, object_pairs_hook=pairs)
    except (ValueError, RecursionError):
        findings.add("NPM-INPUT-ERROR", label, "{} isn't valid JSON", label)
        return "error", None
    if not isinstance(data, dict):
        findings.add("NPM-INPUT-ERROR", label, "{} isn't a JSON object", label)
        return "error", None
    if repeated:
        findings.add("NPM-INPUT-ERROR", label,
                     "{} has the same key twice in one object, and tools can disagree on which one counts", label)
    return "ok", data


def lockfile_of(root):
    """The name of the lockfile npm would read in this folder, or None. It passes over an empty npm-shrinkwrap.json."""
    for name in LOCKFILES:
        path = os.path.join(root, name)
        if os.path.lexists(path):
            if name == LOCKFILES[0] and os.path.isfile(path) and not os.path.getsize(path):
                continue
            return name
    return None


def read_tree(root, side, findings, npmrc_name=NPMRC):
    manifest_status, manifest = read_json(root, "package.json", side + "/package.json", findings)
    lock_name = lockfile_of(root)
    lock_status, lock, packages = "absent", None, None
    if lock_name:
        lock_status, lock = read_json(root, lock_name, side + "/" + lock_name, findings)
    if lock_status == "ok":
        packages = parse_lock(lock, side + "/" + lock_name, findings)
    npmrc_status, npmrc = read_text(root, npmrc_name, side + "/" + NPMRC, findings)
    return {
        "side": side,
        "manifest_status": manifest_status,
        "manifest": manifest or {},
        "lock_name": lock_name,
        "lock_status": lock_status,
        "packages": packages,
        "npmrc_status": npmrc_status,
        "npmrc": npmrc,
        "raw": (manifest, lock_name, lock, npmrc),
    }


def unread_tree(side):
    return {"side": side, "manifest_status": "error", "manifest": {}, "lock_name": None, "lock_status": "error",
            "packages": None, "npmrc_status": "error", "npmrc": None, "raw": None}


def parse_lock(lock, label, findings):
    """The lockfile's packages by install path, or None when it isn't lockfileVersion 2 or 3."""
    version = lock.get("lockfileVersion")
    packages = lock.get("packages")
    if isinstance(version, bool) or version not in (2, 3, "2", "3") or not isinstance(packages, dict):
        findings.add("NPM-LOCK-UNSUPPORTED", label,
                     "{} is lockfileVersion {}, and only 2 and 3 are read, so its packages weren't compared",
                     label, json.dumps(version))
        return None
    near = [key for key in sorted(lock) if key not in LOCK_KEYS and key.casefold() in FOLDED_LOCK_KEYS]
    if near:
        findings.add("NPM-INPUT-ERROR", label, "{} has a key spelled {}, which npm ignores and a scanner may not",
                     label, ", ".join(near))
    return {path: entry if isinstance(entry, dict) else {"not an object": entry} for path, entry in packages.items()}


def text_field(entry, key):
    value = entry.get(key)
    return value if isinstance(value, str) else ""


def installed_name(path):
    """The name a package is installed under: what follows the path's last node_modules folder. None for the
    project itself, a workspace or another local folder, which aren't installed packages."""
    parts = path.split("/")
    if "node_modules" not in parts:
        return None
    return "/".join(parts[len(parts) - parts[::-1].index("node_modules"):]) or None


def is_link(entry):
    """As JavaScript reads it: anything but these counts as true."""
    return entry.get("link") not in (None, False, 0, "")


def index(packages):
    """{name: [(path, entry), ...]} for every installed package. Links and the folders they point at are left out:
    a folder's entry names itself, so it could pass for a package it isn't. compare_links reports them."""
    found = {}
    for path, entry in (packages or {}).items():
        name = installed_name(path)
        if name and not is_link(entry):
            found.setdefault(name, []).append((path, entry))
    return found


def links(packages):
    return {path: text_field(entry, "resolved") for path, entry in (packages or {}).items() if is_link(entry)}


def specs(entry):
    """{(section, name): spec} for a package.json or a lockfile entry. As npm has it, a name that's in
    optionalDependencies too isn't one of the dependencies."""
    found = {}
    for section in SECTIONS:
        block = entry.get(section)
        if isinstance(block, dict):
            for name, spec in block.items():
                found[(section, name)] = spec if isinstance(spec, str) else json.dumps(spec)
    for section, name in list(found):
        if section == "optionalDependencies":
            found.pop(("dependencies", name), None)
    return found


def dependency_names(entry):
    return {name for _section, name in specs(entry)}


def resolve(packages, start, name):
    """The install path npm finds `name` at for the package at `start`: in its own node_modules, or in the nearest
    folder above it that has an entry. npm never looks in one that hasn't, so a copy planted there isn't found."""
    base = start
    while True:
        candidate = base + "/node_modules/" + name if base else "node_modules/" + name
        entry = packages.get(candidate)
        if entry is not None:
            target = text_field(entry, "resolved")
            if is_link(entry) and target in packages:
                return target
            return candidate
        while base:
            inside, installed, _name = base.rpartition("/node_modules/")
            # A workspace can sit in another one's folder.
            base = inside if installed else base.rpartition("/")[0]
            if base in packages if base else not start.startswith("../"):
                break  # what's outside the project never gets to the project's own copies
        else:
            return None


class TooMuch(Exception):
    pass


class Steps:
    """A limit on work, counted so that a deep path or a long one costs what it takes to walk."""

    def __init__(self):
        self.taken = 0

    def take(self, count=1):
        self.taken += count
        if self.taken > STEPS:
            raise TooMuch()

    def take_path(self, path):
        self.take((path.count("/node_modules/") + 1) * (1 + len(path) // 200))


class Via:
    """Which direct dependencies brought in a copy of a package. Worked out only for the copies a finding is about,
    up from each one to the project and its workspaces, and given up on, with a finding that says so, after STEPS
    steps."""

    def __init__(self, tree, findings):
        self.packages = tree["packages"] or {}
        self.label = tree["side"] + "/" + (tree["lock_name"] or LOCKFILES[-1])
        self.findings = findings
        self.steps = Steps()
        self.parents = None  # {path: [the paths that need it]}
        self.starts = {}  # {path: the names a package.json calls it by}

    def build(self):
        self.parents = {}
        for path, entry in self.packages.items():
            from_project = installed_name(path) is None
            for needed in dependency_names(entry):
                self.steps.take_path(path)
                found = resolve(self.packages, path, needed)
                if found is None:
                    continue
                if from_project:
                    self.starts.setdefault(found, set()).add(needed)
                if path:
                    self.parents.setdefault(found, []).append(path)

    def of(self, paths):
        """The direct dependencies behind these copies, leaving out a copy the project names itself. None when
        there are none."""
        if self.steps.taken > STEPS:
            return None
        try:
            if self.parents is None:
                self.build()
            queue = [path for path in paths if path not in self.starts]
            seen, found = set(queue), set()
            while queue:
                path = queue.pop()
                self.steps.take()
                found.update(self.starts.get(path, ()))
                for parent in self.parents.get(path, ()):
                    self.steps.take()
                    if parent not in seen:
                        seen.add(parent)
                        queue.append(parent)
            self.steps.take(len(found))
            return found or None
        except TooMuch:
            self.findings.add("NPM-INPUT-ERROR", self.label,
                              "{} is too large to trace, so some findings don't say what brought a package in",
                              self.label)
            return None


# URLs.

def odd(url):
    """Whether tools can read this URL differently: it has a backslash, a space, a control or non-ASCII character,
    a . or .. segment, or http: without exactly two slashes. npm takes the backslash in https://a\\@b/ for a slash
    and goes to a. Another parser goes to b."""
    if any(ord(ch) <= 32 or ord(ch) > 126 or ch == "\\" for ch in url):
        return True
    return bool(HTTP.match(url)) and (not HTTP_WELL_FORMED.match(url) or bool(DOT_SEGMENT.search(url)))


def canonical(url, mirrors=()):
    """A URL in one spelling: scheme and host lowercased, any user and password dropped, the default port and a
    trailing / dropped, a scope's %2f written as /, and an approved mirror's prefix replaced by the public registry.
    An odd one is left as it is, so it never passes for the URL it imitates."""
    match = URL.match(url)
    if not match or odd(url):
        return url
    scheme, netloc, rest = match.groups()
    scheme = scheme.lower()
    host = netloc.rsplit("@", 1)[-1].lower()
    parts = HOST_PORT.match(host)
    if parts:
        hostname, port = parts.groups()
        if not port or DEFAULT_PORTS.get(scheme) == int(port):
            host = hostname
        else:
            host = hostname + ":" + str(int(port))
    path, tail = re.match(r"^([^?#]*)(.*)$", rest, re.S).groups()
    result = scheme + "://" + host + ESCAPED_SCOPE.sub(r"/\1/", path).rstrip("/") + tail
    for mirror in mirrors:
        if result == mirror or result.startswith(mirror + "/"):
            return DEFAULT_REGISTRY + result[len(mirror):]
    return result


def source_of(entry, name, mirrors):
    """(kind, where) for the place a lockfile entry says its package comes from.

    'registry' is only the exact tarball URL of this name and version, on the public registry or an approved mirror.
    Everything else says what it is instead: 'none' (no URL, so npm asks its registry for the name and version),
    'other' (that tarball on another registry), 'mismatch' (something else on the public registry or a mirror),
    'git', 'url', 'local' or 'odd'."""
    raw = entry.get("resolved")
    if raw in (None, "", False):
        return "none", ""
    if not isinstance(raw, str):
        return "odd", json.dumps(raw)
    if LOCAL.match(raw):
        return "local", raw
    if odd(raw):
        return "odd", raw
    if GIT_SOURCE.match(raw) or GIT_SUFFIX.search(raw):
        return "git", canonical(raw)
    if not HTTP.match(raw):
        return "odd", raw
    url, version = canonical(raw, mirrors), text_field(entry, "version")
    for filename in (name.rsplit("/", 1)[-1], name):  # Artifactory repeats the scope in the file's name
        tarball = "/{}/-/{}-{}.tgz".format(name, filename, version)
        if url.endswith(tarball):
            registry = url[:-len(tarball)]
            return ("registry" if registry == DEFAULT_REGISTRY else "other"), registry
    if url.startswith(DEFAULT_REGISTRY + "/"):
        # GitHub Packages, as an approved mirror, serves /download/<name>/<version>/<hash>.
        download = "{}/download/{}/{}/".format(DEFAULT_REGISTRY, name, version)
        if canonical(raw) != url and url.startswith(download) and re.match(r"^[0-9a-f]+\Z", url[len(download):]):
            return "registry", DEFAULT_REGISTRY
        return "mismatch", url
    return "url", url


def spec_taken_from(spec):
    """Where a spec takes its package from when that isn't a registry. None for a version, a range or a tag, which
    never hold a slash, a colon or a backslash, and for an npm: alias. Two ways of writing one source aren't matched
    up anywhere: a new spec like this is always reported, as it's written."""
    text = spec.strip()
    if text.startswith("npm:"):
        return None
    if LOCAL.match(text) or text.startswith("."):
        return "a local path"
    if GITHUB_SHORTHAND.match(text) or GIT_SOURCE.match(text) or GIT_SUFFIX.search(text):
        return "git"
    if HTTP.match(text):
        return "a URL"
    if ARCHIVE.search(text):
        return "a local path"
    if any(ch in text for ch in "/:\\"):
        return "somewhere other than a registry"
    return None


def alias_of(spec):
    """evil for npm:evil@1.0.0, @a/b for npm:@a/b@^1, or None for a spec that isn't an alias."""
    text = spec.strip()
    if not text.startswith("npm:"):
        return None
    target = text[len("npm:"):]
    cut = target.find("@", 1)
    return target if cut == -1 else target[:cut]


# npm's version ranges.

NUMBER = r"(0|[1-9][0-9]{0,14})"
WORD = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
# Only a well-formed part. npm reads some of what's left in ways of its own, so that counts as unread.
PART = re.compile(r"^(?=.{1,100}\Z)(\^|~>?|>=|<=|>|<|=)?v?(?:[xX*]|" + NUMBER + r"(?:\.(?:[xX*](?:\.[xX*])?|" + NUMBER + r"(?:\.(?:[xX*]|"
                  + NUMBER + "(?:-(" + WORD + r"(?:\." + WORD + r")*))?(?:\+" + BUILD + r")?))?))?)\Z")
# A tag, such as latest: one word npm can't take for a version.
TAG = re.compile(r"^(?![vV]*(?:[0-9xX]|\Z))[A-Za-z][A-Za-z0-9._-]*\Z")
LOWEST = ((0, 0, ""),)  # the prerelease that sorts before every other: 2.0.0-0


def prerelease(text):
    """What orders one prerelease before another: numbers by value and before words, a longer one after its start,
    and no prerelease after them all."""
    if not text:
        return ((2, 0, ""),)
    return tuple((0, float(part), "") if part.isdigit() else (1, 0, part) for part in text.split("."))


def bounds(part):
    """One range part, such as ^1.2 or >=3, as [(operator, (release, prerelease))], or None if it isn't one."""
    match = PART.match(part)
    if not match:
        return None
    op, pre = match.group(1) or "=", match.group(5)
    numbers = [int(number) for number in match.groups()[1:4] if number is not None]
    known = len(numbers)
    if not known:
        return [("<", ((0, 0, 0), LOWEST))] if op in "<>" else []
    release = tuple(numbers + [0] * (3 - known))
    low = (release, prerelease(pre))

    def after(position):
        """The first release past every one that shares the numbers up to this position."""
        return release[:position] + (release[position] + 1,) + (0,) * (2 - position)
    if op == "^":
        first = next((i for i, n in enumerate(numbers) if n), known - 1)
        return [(">=", low), ("<", (after(first), LOWEST))]
    if op.startswith("~"):
        return [(">=", low), ("<", (after(min(1, known - 1)), LOWEST))]
    if op == ">=" and low == ((0, 0, 0), prerelease("")):
        return []  # npm takes this for a *
    if known == 3:
        return [(op, low)]
    if op == "=":
        return [(">=", low), ("<", (after(known - 1), LOWEST))]
    if op == ">":
        return [(">=", (after(known - 1), prerelease("")))]
    if op == "<=":
        return [("<", (after(known - 1), LOWEST))]
    return [(op, (release, LOWEST) if op == "<" else low)]


def fits(version, spec):
    """Whether npm takes this version for this range. None when no well-formed part of it does, and some of it isn't."""
    if not re.match(r"[ -~]*\Z", spec):
        return None  # what counts as a space isn't the same here as in npm
    match = VERSION.match(version)
    options, unread = [], False
    for option in spec.split("||"):
        option = re.sub(r"^\s*(\S+)\s+-\s+(\S+)\s*\Z", r">=\1 <=\2", option)
        parts = [bounds(part) for part in re.sub(r"(\^|~>?|>=|<=|>|<|=)\s+", r"\1", option).split()]
        if None in parts or re.search(r"[<>=^~] +[<>=^~]", option):
            if not TAG.match(option.strip()):
                return None
            unread = True  # npm drops a word such as next from a range
        else:
            options.append([bound for part in parts for bound in part])
    if spec in ("", "*"):
        return True
    if [] in options:
        options = [[]]  # as npm has it, a range with a * in it is only the *
    if not match:
        return None if unread else False
    have = (tuple(int(n) for n in match.groups()[:3]), prerelease(match.group(4)))
    tests = {"=": have.__eq__, ">=": have.__ge__, ">": have.__gt__, "<": have.__lt__, "<=": have.__le__}
    for option in options:
        # A prerelease only fits a range that names a prerelease of the same release.
        if all(tests[op](bound) for op, bound in option) and (not match.group(4) or any(
                bound[0] == have[0] and bound[1] != prerelease("") for _op, bound in option)):
            return True
    return None if unread else False


def mirrors_from(config, label, findings):
    if not config:
        return []
    mirrors = config.get("registry_mirrors", [])
    if not isinstance(mirrors, list) or not all(
            isinstance(m, str) and HTTP_WELL_FORMED.match(m) and not odd(m) for m in mirrors):
        findings.add("NPM-INPUT-ERROR", label, "{} has a registry_mirrors that isn't a list of URLs", label)
        return []
    return sorted({canonical(m).rstrip("/") for m in mirrors})


# Advisories, from osv-scanner's JSON.

def advisories(path, label, findings):
    """[(package, version, id, aliases)] from osv-scanner's JSON output, or None when it's missing or unreadable."""
    if not path or not os.path.isfile(path):
        findings.add("NPM-INPUT-ERROR", label,
                     "{} is missing, so osv-scanner didn't finish and advisories weren't compared", label)
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, RecursionError):
        findings.add("NPM-INPUT-ERROR", label, "{} isn't valid JSON, so advisories weren't compared", label)
        return None
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(data, dict) or not isinstance(results, (list, type(None))):
        findings.add("NPM-INPUT-ERROR", label,
                     "{} isn't osv-scanner's JSON output, so advisories weren't compared", label)
        return None
    found = []
    for result in results or []:
        for package in (result.get("packages") or []) if isinstance(result, dict) else []:
            if not isinstance(package, dict):
                continue
            info = package.get("package") if isinstance(package.get("package"), dict) else {}
            name, version = text_field(info, "name"), text_field(info, "version")
            for vuln in package.get("vulnerabilities") or []:
                if not isinstance(vuln, dict) or not text_field(vuln, "id"):
                    continue
                aliases = [a for a in vuln.get("aliases") or [] if isinstance(a, str)]
                found.append((name, version, vuln["id"], aliases))
    return found


# The rules.

def compared(base, head):
    """Whether the two lockfiles' packages can be compared. One that couldn't be read, or was deleted, would make
    every package on the other side look added or removed. Either has a finding of its own."""
    return head["packages"] is not None and (base["packages"] is not None or base["lock_status"] == "absent")


def version_of(copy):
    return text_field(copy[1], "version")


def paths_of(copies, versions=None):
    return [copy[0] for copy in copies if versions is None or version_of(copy) in versions]


def compare_lockfiles(base, head, findings):
    was, now = base["lock_name"], head["lock_name"]
    if was and not now and head["lock_status"] == "absent":
        findings.add("NPM-LOCKFILE-CHANGED", was,
                     "{} was removed, so nothing pins what gets installed and the packages weren't compared", was)
    elif now and was != now and LOCKFILES[0] in (was, now):
        findings.add("NPM-LOCKFILE-CHANGED", now, "npm now reads {}, and read {} before", now, was or "no lockfile")


def odd_sections(entry):
    """The dependency sections that aren't an object of text. npm takes a list for names 0, 1, 2 and their specs."""
    for section in SECTIONS:
        block = entry.get(section)
        if block and not (isinstance(block, dict) and all(isinstance(spec, str) for spec in block.values())):
            yield section


def entry_problems(path, entry):
    """What's in a lockfile entry that npm wouldn't write. npm, this script and a scanner could each take it for
    something else, so it's reported rather than read."""
    name, parts = installed_name(path), path.split("/")
    while parts and parts[0] == "..":  # a workspace or a linked folder beside the project
        parts = parts[1:]
    if path and (parts[-1:] == ["node_modules"] or any(part in ("", ".", "..") for part in parts) or any(ord(c) < 32 or c == "\\" for c in path)):
        yield "its path, {}, can be read differently by different tools", path
    if name and not PACKAGE_NAME.match(name):
        yield "{} isn't a package's name", name
    for key in sorted(set(entry) - ENTRY_KEYS):
        yield "it has a key npm doesn't write, {}", key
    for key in ("name", "version", "integrity"):
        if entry.get(key) is not None and not isinstance(entry[key], str):
            yield "its " + key + " isn't text but a {}", type(entry[key]).__name__
    for section in odd_sections(entry):
        yield "its {} aren't names with a version each", section
    version = text_field(entry, "version")
    if name and not is_link(entry):
        if version and not VERSION.match(version):
            yield "its version is {}, which isn't one", version
        elif not version and not entry.get("resolved"):
            yield "{} has no version and no source", path


def declared(entry):
    """What a package says it needs: {(section, name): text}."""
    found = specs(entry)
    metas, inside = entry.get("peerDependenciesMeta"), entry.get("bundleDependencies")
    for name, meta in (metas.items() if isinstance(metas, dict) else ()):
        found[("peerDependenciesMeta", name)] = json.dumps(meta, sort_keys=True)
    for name in (inside if isinstance(inside, list) else ["all of them"] if inside else ()):
        found[("bundleDependencies", name if isinstance(name, str) else json.dumps(name))] = "bundled"
    return found


def compare_declared(base, head, via, findings):
    """A published version's dependencies never change, so a lockfile that says they did was edited. A local
    folder's can, and so can a git package's from one commit to another."""
    if not compared(base, head):
        return

    def published(name, path, entry):
        source = text_field(entry, "resolved")
        return (name, text_field(entry, "name") or name, version_of((path, entry)), canonical(source) if GIT_SOURCE.match(source) else "")
    old = {}
    for name, copies in index(base["packages"]).items():
        for path, entry in copies:
            old.setdefault(published(name, path, entry), []).append(declared(entry))
    found = {}
    for name, copies in index(head["packages"]).items():
        for path, entry in copies:
            before, now = old.get(published(name, path, entry)), declared(entry)
            if before and now not in before and not LOCAL.match(text_field(entry, "resolved")):
                changes = ["{} {} is {}, was {}".format(key[0], key[1], redact(now.get(key, "gone")),
                                                        redact(before[0].get(key, "not there")))
                           for key in sorted(set(now) | set(before[0])) if now.get(key) != before[0].get(key)]
                found.setdefault((name, version_of((path, entry)), "; ".join(changes)), []).append(path)
    for (name, version, shown), paths in sorted(found.items()):
        findings.add("NPM-SOURCE-UNEXPECTED", name, "it's still {}, and what it needs changed: {}", version, shown,
                     via=via["head"].of(paths))


UNLINKED = "nothing in the lockfile links to {}"


def left_behind(base, head):
    """The folders of removed workspaces. npm before version 12 keeps their entries, marked extraneous. One that asks
    for anything the base's entry didn't isn't taken for one."""
    old, linked = base["packages"] or {}, {posixpath.normpath(to) for to in links(head["packages"]).values()}
    return {path for path, entry in head["packages"].items() if path and installed_name(path) is None
            and entry.get("extraneous") is True and path not in linked
            and path in old and declared(entry) == declared(old[path])}


def problems(packages, steps):
    """(path, what's wrong, a value) for each entry npm wouldn't write, on its own or where it sits. Where npm looks
    for a copy depends on the folders in the lockfile and on their order, so a layout of another kind is reported."""
    linked = {target for target in links(packages).values()}
    place = {path: number for number, path in enumerate(packages)}
    folders = {path for path in packages if path and installed_name(path) is None}
    lengths = sorted({len(path) for path in folders})
    for path, entry in packages.items():
        for template, value in entry_problems(path, entry):
            yield path, template, value
        if path in folders and path not in linked:
            yield path, UNLINKED, path
        inside, installed, _name = path.rpartition("/node_modules/")
        if installed and (inside not in packages or is_link(packages[inside])):
            yield path, "it's inside {}, which the lockfile has no folder for", inside
        elif installed and place[inside] > place[path]:
            yield path, "it's listed before {}, the folder it's inside", inside
        # npm takes a folder for the parent of what's already listed when the names only start the same, as pack
        # and packages/web do.
        above = path.rpartition("/")[0]
        for length in lengths:
            if length > len(above):
                break
            steps.take(1 + length // 200)
            if place.get(above[:length], -1) > place[path] and above[:length] in folders:
                yield above[:length], "it's listed after {}, so npm can take it for that one's parent", path
                break


def compare_entries(base, head, via, findings):
    if not compared(base, head):
        return

    def collect(tree):
        found = []
        try:
            for problem in problems(tree["packages"] or {}, Steps()):
                found.append(problem)
        except TooMuch:
            label = tree["side"] + "/" + tree["lock_name"]
            findings.add("NPM-INPUT-ERROR", label, "{} is too large to check that npm wrote every entry", label)
        return found
    old, removed = set(collect(base)), left_behind(base, head)
    for path, template, value in collect(head):
        if (path, template, value) in old:
            continue
        if template == UNLINKED and path in removed:
            findings.add("NPM-LINK", path, "the lockfile doesn't link to this local folder any more. npm before version "
                         "12 leaves the entry of a removed workspace behind. If it's still a workspace, npm installs what it "
                         "needs")
        else:
            name = installed_name(path) or path or head["lock_name"]
            findings.add("NPM-SOURCE-UNEXPECTED", name, "its lockfile entry isn't one npm writes: " + template,
                         value, via=via["head"].of([path]))


def satisfied(copy, needed, spec):
    """Whether npm would leave this copy in place for a version, a range, a tag or an alias, going by its own rule
    (dep-valid.js). Where that takes a source on trust, this doesn't: an alias has to be of the same package."""
    alias = alias_of(spec)
    if alias is not None:
        if alias != (text_field(copy, "name") or needed) or spec != spec.strip():
            return False
        spec = spec[len("npm:" + alias):][1:]
        if spec_taken_from(spec):
            return False
    fit = fits(text_field(copy, "version"), spec)
    return bool(TAG.match(spec) and HTTP.match(text_field(copy, "resolved"))) if fit is None else fit


def unmet_needs(packages, steps, skip=()):
    """[(who needs it, its name, the spec, what the lockfile has)] for each dependency npm would fetch, or that isn't
    from a registry, the project's own first, leaving out the paths in `skip`. It yields as it goes, so running out of
    steps keeps what was found."""
    for path in sorted(packages, key=lambda path: (installed_name(path) is not None, path)):
        entry, name = packages[path], installed_name(path)
        if path in skip or name is None and path.startswith("../"):
            continue  # a folder outside the project: npm lists what it needs and doesn't install it
        who = name + " " + text_field(entry, "version") if name else path or "the project"
        # What an installed package bundles comes in its own tarball, so npm doesn't look for it.
        inside = entry.get("bundleDependencies") if name else None
        metas = entry.get("peerDependenciesMeta")
        wanted = specs(entry)
        for (section, needed), spec in sorted(wanted.items()):
            meta = metas.get(needed) if isinstance(metas, dict) else None
            if isinstance(inside, list) and needed in inside:
                continue
            if name and section == "peerDependencies" and any(
                    (other, needed) in wanted for other in ("dependencies", "optionalDependencies")):
                continue  # npm goes by the other section
            steps.take_path(path)
            found = resolve(packages, path, needed)
            if found is None:
                if section != "peerDependencies" or not isinstance(meta, dict) or meta.get("optional") is not True:
                    yield who, needed, spec, None
                continue
            steps.take(len(spec) // 200)
            copy = packages[found]
            if spec_taken_from(spec):
                yield name or who, needed, spec, "a copy"  # no versions, so the same request again isn't new
            elif not satisfied(copy, needed, spec) or (
                    name and section == "peerDependencies" and path + "/node_modules/" + needed in packages):
                # npm doesn't take a package's own nested copy for its peer.
                yield who, needed, spec, (text_field(copy, "name") or needed) + " " + (
                    text_field(copy, "version") or "with no version")


def compare_needs(base, head, findings):
    """Everything the lockfile says is needed has a copy npm would accept. npm install fetches what hasn't, so a
    lockfile that leaves a package out, or asks for another, would hide it."""
    if not compared(base, head):
        return

    def collect(tree, skip=()):
        found = set()
        try:
            for need in unmet_needs(tree["packages"] or {}, Steps(), skip):
                found.add(need)
        except TooMuch:
            label = tree["side"] + "/" + tree["lock_name"]
            findings.add("NPM-INPUT-ERROR", label, "{} is too large to check that everything needed is in it", label)
        return found

    # What compare_specs reports from package.json isn't said again.
    said = new_specs(base, head)
    grouped = {}
    for who, needed, spec, has in collect(head, left_behind(base, head)) - collect(base):
        if has and who == "the project" and spec_taken_from(spec) and (needed, spec) in said:
            continue
        grouped.setdefault((needed, spec, has or ""), []).append(who)
    for (needed, spec, has), who in sorted(grouped.items()):
        names = ", ".join(sorted(who)[:VIA_SHOWN]) + (
            " and {} more".format(len(who) - VIA_SHOWN) if len(who) > VIA_SHOWN else "")
        if not has:
            findings.add("NPM-LOCK-INCOMPLETE", needed, "{} is needed by {}, and the lockfile has no copy of it",
                         spec, names)
        elif spec_taken_from(spec):
            findings.add("NPM-GIT-OR-URL", needed, "{} asks for it from {}: {}",
                         names, spec_taken_from(spec), spec)
        else:
            findings.add("NPM-LOCK-INCOMPLETE", needed, "{} is needed by {}, and the lockfile's copy is {}", spec,
                         names, has)


def compare_packages(base, head, via, findings):
    if not compared(base, head):
        return
    old, new = index(base["packages"]), index(head["packages"])
    for name in sorted(set(old) | set(new)):
        was, now = {version_of(c) for c in old.get(name, [])}, {version_of(c) for c in new.get(name, [])}
        if not was:
            findings.add("NPM-ADDED", name, "added at {}", ", ".join(sorted(now)), via=via["head"].of(paths_of(new[name])))
        elif not now:
            findings.add("NPM-REMOVED", name, "removed, was {}", ", ".join(sorted(was)),
                         via=via["base"].of(paths_of(old[name])))
        elif was != now:
            # What brought in the versions that came, or, when none did, what had brought in the ones that went.
            behind = (via["head"].of(paths_of(new[name], now - was)) if now - was
                      else via["base"].of(paths_of(old[name], was - now)))
            findings.add("NPM-VERSION", name, "{} to {}", ", ".join(sorted(was)), ", ".join(sorted(now)), via=behind)


KINDS = {"git": "git", "url": "a tarball URL", "local": "a local file"}


def compare_sources(base, head, mirrors, via, findings):
    """Where each package comes from. Every copy is looked at and every difference said, so one copy can't stand in
    front of another."""
    if not compared(base, head):
        return
    old, new = index(base["packages"]), index(head["packages"])

    def bundled(path, entry):
        """A package that comes in its parent's tarball has no URL or hash of its own. The lockfile only says so,
        so one the base didn't have as bundled in the same place isn't taken at its word."""
        if entry.get("inBundle") is not True or entry.get("resolved") or entry.get("integrity"):
            return False
        before = (base["packages"] or {}).get(path)
        return before is None or before is entry or before.get("inBundle") is True

    def described(name, copies):
        """{(version, real name, kind, where, URL): [path, ...]}, bundled copies left out."""
        found = {}
        for path, entry in copies:
            real = text_field(entry, "name") or name
            kind, where = source_of(entry, real, mirrors)
            if bundled(path, entry):
                continue
            url = where if kind in ("odd", "none") else canonical(entry["resolved"], mirrors)
            found.setdefault((version_of((path, entry)), real, kind, where, url), []).append(path)
        return found

    def hashes(copies, version):
        return {path: text_field(entry, "integrity") for path, entry in copies
                if text_field(entry, "version") == version and not bundled(path, entry)}

    for name in sorted(new):
        was, now = described(name, old.get(name, [])), described(name, new[name])
        old_versions = {key[0] for key in was}
        old_registries = {key[3] for key in was if key[2] in ("registry", "other")}

        def say(rule, paths, template, *values):
            findings.add(rule, name, template, *values, via=via["head"].of(paths))

        for key in sorted(set(now) - set(was)):
            version, real, kind, where, _url = key
            if kind in KINDS:
                say("NPM-GIT-OR-URL", now[key], "taken from {}: {}", KINDS[kind], where)
            elif kind == "odd":
                say("NPM-SOURCE-UNEXPECTED", now[key], "{} has a source that tools can read differently: {}",
                    version, where)
            elif kind == "mismatch":
                say("NPM-SOURCE-UNEXPECTED", now[key], "says it's {} {}, and its tarball is {}", real, version, where)
            elif kind == "other" and where not in old_registries and (
                    not was or version in old_versions and not any(k[0] == version and k[4] for k in was)):
                say("NPM-SOURCE-UNEXPECTED", now[key],
                    "{} comes from {}, which isn't the public registry or an approved mirror", version, where)
        # Same version, another URL.
        for version in sorted(old_versions):
            urls_was = {key[4] for key in was if key[0] == version}
            came = {key[4]: paths for key, paths in now.items() if key[0] == version and key[4] not in urls_was}
            paths = [path for found in came.values() for path in found]
            if set(came) - {""} and urls_was - {""}:
                say("NPM-SOURCE-CHANGED", paths, "{} now resolves from {}, was {}", version,
                    ", ".join(sorted(set(came) - {""})), ", ".join(sorted(urls_was - {""})))
            elif "" in came:
                say("NPM-SOURCE-CHANGED", paths, "{} no longer says where it comes from, was {}", version,
                    ", ".join(sorted(urls_was)))
        # Another version, another registry.
        moved = {key: paths for key, paths in now.items() if key[0] not in old_versions
                 and key[2] in ("registry", "other") and key[3] not in old_registries}
        unsaid = {key[2] for key in was} == {"none"} and {key[2] for key in moved} == {"registry"}
        if was and moved and not unsaid:
            say("NPM-SOURCE-CHANGED", [path for found in moved.values() for path in found], "now from {}, was {}",
                ", ".join(sorted({key[3] for key in moved})), ", ".join(sorted(old_registries)) or "no registry")
        for version in sorted({version_of(copy) for copy in old.get(name, [])}):
            hashes_was, hashes_now = hashes(old[name], version), hashes(new[name], version)
            known = set(hashes_was.values())
            lost = [path for path, value in hashes_now.items()
                    if known - {""} and value not in known or hashes_was.get(path) and value != hashes_was[path]]
            if lost:
                findings.add("NPM-INTEGRITY-CHANGED", name,
                             "the integrity hash of {} changed, though its version didn't", version,
                             via=via["head"].of(lost))


def compare_aliases(base, head, via, findings, flagged):
    """A package installed under another's name: npm: in package.json, and a name of its own in the lockfile."""
    if not compared(base, head):
        return

    def aliases(packages):
        found = {}
        for name, copies in index(packages).items():
            for path, entry in copies:
                if text_field(entry, "name") not in ("", name):
                    found.setdefault((name, text_field(entry, "name")), []).append(path)
        return found

    was, now = aliases(base["packages"]), aliases(head["packages"])
    for name, real in sorted(set(now) - set(was)):
        flagged.setdefault(name, set()).add(real)
        findings.add("NPM-ALIAS", name, "installs {} under this name", real, via=via["head"].of(now[(name, real)]))


def compare_links(base, head, findings):
    if not compared(base, head):
        return
    old, was, now = index(base["packages"]), links(base["packages"]), links(head["packages"])
    for path in sorted(now):
        if was.get(path) == now[path]:
            continue
        name = installed_name(path) or path
        if path in was:
            findings.add("NPM-LINK", name, "now links to the local folder {}, was {}", now[path], was[path])
        elif name in old:
            findings.add("NPM-LINK", name, "was an installed package, and now links to the local folder {}", now[path])
        else:
            findings.add("NPM-LINK", name, "links to the local folder {}, which the lockfile lists as {}", now[path],
                         text_field(head["packages"].get(now[path]) or {}, "version") or "having no version")
    new_links = {now[path] for path in now if path not in was and installed_name(path) not in old}
    # npm goes by the version in the folder's own package.json, so the lockfile's can say what isn't so.
    for path, entry in sorted(head["packages"].items()):
        version, before = text_field(entry, "version"), text_field((base["packages"] or {}).get(path) or {}, "version")
        if path and installed_name(path) is None and version != before and (
                path in (base["packages"] or {}) or path not in new_links):
            findings.add("NPM-LINK", path, "the lockfile now lists this local folder as {}, was {}",
                         version or "having no version", before or "without one")
    # Two paths can lead to one folder, and npm keeps the entry it reads last.
    outside = [{path.split("/node_modules/")[0] for path in side["packages"] or {} if path.startswith("..")}
               for side in (base, head)]
    for path in sorted(outside[1] - outside[0]):
        findings.add("NPM-LINK", path, "the lockfile now has entries for {}, which is outside the project", path)


def new_specs(base, head):
    """{(name, spec): section} for what package.json asks for now and didn't before."""
    if "error" in (base["manifest_status"], head["manifest_status"]):
        return {}
    old = {(name, spec) for (_section, name), spec in specs(base["manifest"]).items()}
    return {(name, spec): section for (section, name), spec in sorted(specs(head["manifest"]).items(), reverse=True)
            if (name, spec) not in old}


def same_json(value):
    """Text to compare two JSON values by. Python alone takes false for 0 and true for 1, and order counts for npm."""
    return json.dumps(value)


def compare_overrides(base, head, findings):
    """What package.json tells npm to do with packages the lockfile lists, which the lockfile doesn't record."""
    if "error" in (base["manifest_status"], head["manifest_status"]):
        return

    def clean(value):
        if isinstance(value, dict):
            return {redact(key): clean(inner) for key, inner in value.items()}
        return [clean(inner) for inner in value] if isinstance(value, list) else (
            redact(value) if isinstance(value, str) else value)
    for key in ("overrides", "allowScripts"):
        was, now = base["manifest"].get(key), head["manifest"].get(key)
        if same_json(was or None) != same_json(now or None):
            findings.add("NPM-MANIFEST-WITHOUT-LOCK", "package.json", "{} changed from {} to {}, and the lockfile doesn't "
                         "say so. npm acts on it, so read what it changes", key, *(
                             json.dumps(clean(value)) if value else "none" for value in (was, now)))


def compare_specs(base, head, findings, flagged):
    """package.json's own specs, whether or not there's a lockfile. An alias the lockfile already gave isn't listed
    twice."""
    if "error" in (base["manifest_status"], head["manifest_status"]):
        return
    for section in sorted(set(odd_sections(head["manifest"])) - set(odd_sections(base["manifest"]))):
        findings.add("NPM-SOURCE-UNEXPECTED", "package.json", "its {} aren't names with a version each", section)
    for (name, spec), section in sorted(new_specs(base, head).items()):
        kind, real = spec_taken_from(spec), alias_of(spec)
        if kind:
            findings.add("NPM-GIT-OR-URL", name, "{} in package.json takes it from {}: {}", section, kind,
                         canonical(spec.strip()))
        elif real and real != name and real not in flagged.get(name, ()):
            findings.add("NPM-ALIAS", name, "{} in package.json installs {} under this name", section, real)


def compare_osv(base, head, osv_base, osv_head, via, findings):
    if head["lock_name"] is None:
        return
    new = advisories(osv_head, "osv-scanner output for head/" + head["lock_name"], findings)
    old = [] if base["lock_name"] is None else advisories(
        osv_base, "osv-scanner output for base/" + base["lock_name"], findings)
    if new is None or old is None:
        return
    known = set()
    for name, _version, ident, aliases in old:
        known.update((name, i) for i in [ident] + aliases)
    # osv-scanner names a package by what it is, and an alias is installed under another name.
    copies = {}
    for name, found in index(head["packages"]).items():
        for path, entry in found:
            copies.setdefault((text_field(entry, "name") or name, text_field(entry, "version")), []).append(path)
    grouped = {}
    for name, version, ident, aliases in new:
        if any((name, i) in known for i in [ident] + aliases):
            continue
        seen = grouped.setdefault((name, ident), {"versions": set(), "aliases": set()})
        seen["versions"].add(version)
        seen["aliases"].update(aliases)
    for (name, ident), seen in sorted(grouped.items()):
        malicious = any(i.startswith("MAL-") for i in [ident] + sorted(seen["aliases"]))
        kind = "malicious-package advisory" if malicious else "advisory"
        paths = [path for version in sorted(seen["versions"]) for path in copies.get((name, version), [])]
        findings.add("NPM-OSV-NEW", name, "new " + kind + " {} on {}", ident, ", ".join(sorted(seen["versions"])),
                     via=via["head"].of(paths))


def npmrc_settings(text):
    """[(key, value, line number)] in order, split into lines as npm splits them: on \\r and \\n and nothing else. A
    setting under a [section] keeps the section in its key, since npm doesn't read it as a setting of its own."""
    settings, section = [], ""
    for number, line in enumerate(re.split(r"\r\n|\r|\n", text or ""), 1):
        stripped = line.strip(JS_SPACE)
        if not stripped or stripped[0] in "#;":
            continue
        if stripped[0] == "[" and stripped[-1] == "]":
            section = stripped
            settings.append((section, "", number))
            continue
        key, _equals, value = stripped.partition("=")
        settings.append((section + key.strip(JS_SPACE), value.strip(JS_SPACE), number))
    return settings


def shown_key(key, number):
    """A known setting's name, or the number of its line. An unknown one could be a secret on a malformed line."""
    if key in NPMRC_KEYS or NPMRC_SCOPED.match(key) or NPMRC_HOST.match(key):
        return "setting " + key
    return "the setting on line {}".format(number)


def compare_npmrc(base, head, findings):
    if "error" in (base["npmrc_status"], head["npmrc_status"]):
        return
    was, now = npmrc_settings(base["npmrc"]), npmrc_settings(head["npmrc"])
    if [setting[:2] for setting in was] == [setting[:2] for setting in now]:
        return
    lines_was, lines_now = {}, {}
    for lines, settings in ((lines_was, was), (lines_now, now)):
        for key, value, number in settings:
            lines.setdefault(key, []).append((value, number))
    changed = False
    for key in sorted(set(lines_was) | set(lines_now)):
        old, new = lines_was.get(key, []), lines_now.get(key, [])
        if [value for value, _number in old] == [value for value, _number in new]:
            continue
        changed = True
        what = "added" if not old else "removed" if not new else "changed"
        findings.add("NPM-REGISTRY-CONFIG", NPMRC, "{} " + what, shown_key(key, (new or old)[0][1]))
    if not changed:
        findings.add("NPM-REGISTRY-CONFIG", NPMRC, "the settings are in another order, and npm takes the last of two")


def compare_registry_config(base, head, base_config, head_config, findings):
    if "error" not in (base["manifest_status"], head["manifest_status"]):
        def publish(manifest):
            block = manifest.get("publishConfig")
            if not isinstance(block, dict):
                return {}
            return {key: canonical(value) if isinstance(value, str) else json.dumps(value)
                    for key, value in block.items() if key == "registry" or NPMRC_SCOPED.match(key)}
        was, now = publish(base["manifest"]), publish(head["manifest"])
        for key in sorted(set(was) | set(now)):
            if was.get(key) != now.get(key):
                findings.add("NPM-REGISTRY-CONFIG", "package.json", "publishConfig.{} changed to {}, was {}",
                             key, now.get(key) or "none", was.get(key) or "none")
    if base_config is not None and head_config is not None:
        was = mirrors_from(base_config, "base/" + CONFIG, Findings())
        now = mirrors_from(head_config, "head/" + CONFIG, Findings())
        if was != now:
            findings.add("NPM-REGISTRY-CONFIG", CONFIG,
                         "registry_mirrors changed to {}, was {}; the base's list applies until this merges",
                         ", ".join(now) or "none", ", ".join(was) or "none")


def compare_manifest_and_lock(base, head, findings):
    if "error" in (base["manifest_status"], head["manifest_status"]):
        return
    manifest_was, manifest_now = specs(base["manifest"]), specs(head["manifest"])
    if head["packages"] is None:
        for key in sorted(set(manifest_was) | set(manifest_now)):
            if manifest_was.get(key) != manifest_now.get(key):
                findings.add("NPM-MANIFEST-WITHOUT-LOCK", key[1],
                             "{} changed in package.json from {} to {}, and there's no lockfile this check can read to "
                             "say what that installs",
                             key[0], manifest_was.get(key, "none"), manifest_now.get(key, "none"))
        return
    lock = head["lock_name"]
    lock_was, lock_now = specs((base["packages"] or {}).get("", {})), specs(head["packages"].get("", {}))
    for key in sorted(set(manifest_was) | set(manifest_now) | set(lock_was) | set(lock_now)):
        said, locked = manifest_now.get(key, "none"), lock_now.get(key, "none")
        if said == locked:
            continue
        manifest_moved = manifest_was.get(key, "none") != said
        lock_moved = lock_was.get(key, "none") != locked
        if manifest_moved and lock_moved:
            findings.add("NPM-MANIFEST-WITHOUT-LOCK", key[1],
                         "{} is now {} in package.json and {} in " + lock + ", which don't match", key[0], said, locked)
        elif manifest_moved:
            findings.add("NPM-MANIFEST-WITHOUT-LOCK", key[1],
                         "{} changed in package.json from {} to {}, and " + lock + " didn't change to match",
                         key[0], manifest_was.get(key, "none"), said)
        elif lock_moved:
            findings.add("NPM-LOCK-WITHOUT-MANIFEST", key[1],
                         "{} changed in " + lock + " from {} to {}, and package.json didn't change",
                         key[0], lock_was.get(key, "none"), locked)


# The workflows, as data. This file is copied alone and has no YAML library to call on, so it reads the part of YAML
# that workflows are written in and refuses the rest: a file it can't follow is reported, never guessed at.

class Unread(Exception):
    """Why a workflow file couldn't be read."""


class Flow(str):
    """A [list] or a {mapping} written on one line, as its text."""


# A value that's there and that nothing here looks inside: a block of text, a value over several lines, or one with
# an escape in it.
OPAQUE = object()


def quote_end(text, start):
    """Where the quoted value that opens at `start` ends, just past its closing quote. None when it's left open."""
    quote, at = text[start], start + 1
    while at < len(text):
        if quote == '"' and text[at] == "\\":
            at += 2
        elif text[at] != quote:
            at += 1
        elif quote == "'" and text[at + 1:at + 2] == "'":
            at += 2
        else:
            return at + 1
    return None


def flow_end(text):
    """Where the bracket that `text` starts with is closed, just past it. None when it's left open."""
    depth, at, fresh = 0, 0, True  # fresh: a value can start here, so a quote opens one and isn't an apostrophe
    while at < len(text):
        ch = text[at]
        if fresh and ch in "'\"":
            at, fresh = quote_end(text, at), False
            if at is None:
                return None
            continue
        if ch == "#" and text[at - 1] in " \t":
            return None  # a comment, so the bracket is closed on a later line if at all
        if ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
            if not depth:
                return at + 1
        if ch not in " \t":
            fresh = ch in "[{,:"
        at += 1
    return None


class WorkflowYaml:
    """Reads a workflow file into dicts, lists, text, Flow, OPAQUE and None. A line is only ever passed over as part of
    a value when it's indented past the key that value belongs to, where YAML can't have another key either."""

    def __init__(self, text):
        self.lines = []  # [number, indent, the text after it]
        for number, line in enumerate(re.split(r"\r\n|\r|\n", text), 1):
            rest = line.lstrip(" ")
            self.lines.append([number, len(line) - len(rest), rest.rstrip(" \t")])
        self.at = 0
        self.passed_comment = False  # whether the last peek went past one

    def refuse(self, why):
        raise Unread("line {}: {}".format(self.lines[min(self.at, len(self.lines) - 1)][0], why))

    def peek(self):
        """The next line that isn't blank or a comment, or None at the end."""
        self.passed_comment = False
        while self.at < len(self.lines):
            line = self.lines[self.at]
            _number, indent, text = line
            if text.startswith("#"):
                self.passed_comment = True
            elif text:
                if text[0] == "\t":
                    self.refuse("a tab in the indentation")
                if not indent and YAML_MARKER.match(text):
                    self.refuse("more than one document")
                return line
            self.at += 1
        return None

    def parse(self):
        for place, (_number, indent, text) in enumerate(self.lines):
            if text and text[0] != "#":
                if not indent and re.match(r"---(?:[ \t]+#.*)?\Z", text):
                    self.at = place + 1
                break
        line = self.peek()
        found = None if line is None else self.block(line[1])
        if self.peek() is not None:
            self.refuse("indentation it can't follow")
        return found

    def dash(self, text):
        if text.startswith("-\t"):
            self.refuse("a tab after a dash")
        return text == "-" or text.startswith("- ")

    def block(self, indent):
        return self.sequence(indent) if self.dash(self.peek()[2]) else self.mapping(indent)

    def split_key(self, text):
        """(key, what follows its colon), or None when the text doesn't start with a key."""
        if text[0] in "[{|>":
            return None
        if text[0] in "'\"":
            end = quote_end(text, 0)
            if end is None:
                self.refuse("a quote left open")
            rest = text[end:].lstrip(" \t")
            if not YAML_COLON.match(rest):
                return None
            key, rest = self.unquote(text[:end]), rest[1:]
            if key is OPAQUE:
                self.refuse("an escape in a key")
        else:
            self.refuse_forms(text)
            colon, comment = YAML_COLON.search(text), YAML_COMMENT.search(text)
            if not colon or comment and comment.start() < colon.start():
                return None
            key, rest = text[:colon.start()].rstrip(" \t"), text[colon.end():]
        if key in ("", "<<"):
            self.refuse("a merge key or an empty one")
        rest = rest.lstrip(" \t")
        return key, "" if rest.startswith("#") else rest

    def refuse_forms(self, text):
        if text[0] in "&*!%@`,]}" or re.match(r"[?:](?:[ \t]|\Z)", text):
            self.refuse("an anchor, an alias, a tag or another form it doesn't read")

    @staticmethod
    def unquote(text):
        if text[0] == "'":
            return text[1:-1].replace("''", "'")
        return OPAQUE if "\\" in text else text[1:-1]

    def mapping(self, indent):
        found = {}
        while True:
            line = self.peek()
            if line is None or line[1] < indent:
                return found
            if line[1] > indent:
                self.refuse("indentation it can't follow")
            pair = None if self.dash(line[2]) else self.split_key(line[2])
            if pair is None:
                self.refuse("something other than a key and its value")
            key, rest = pair
            if key in found:
                self.refuse("the same key twice")
            found[key] = self.inline(rest, indent) if rest else self.below(indent, True)

    def sequence(self, indent):
        found = []
        while True:
            line = self.peek()
            if line is None or line[1] < indent or line[1] == indent and not self.dash(line[2]):
                return found
            if line[1] > indent:
                self.refuse("indentation it can't follow")
            content = line[2][1:].lstrip(" ")
            if content.startswith("\t"):
                self.refuse("a tab after a dash")
            if not content or content[0] == "#":
                found.append(self.below(indent, False))
            elif self.dash(content) or self.split_key(content):
                # The rest of the item's keys, or of its own list, line up with this first one.
                line[1], line[2] = indent + len(line[2]) - len(content), content
                found.append(self.block(line[1]))
            else:
                found.append(self.inline(content, indent))

    def below(self, indent, in_mapping):
        """The value on the lines under a key or a dash that has none beside it."""
        self.at += 1
        line = self.peek()
        if line is None or line[1] < indent:
            return None
        if line[1] == indent:
            return self.sequence(indent) if in_mapping and self.dash(line[2]) else None
        if self.dash(line[2]) or self.split_key(line[2]):
            return self.block(line[1])
        self.inline(line[2], indent)
        return OPAQUE

    def inline(self, text, indent):
        """The value that starts on this line, for the key or the dash at `indent`."""
        if text[0] in "|>":
            self.block_text(text, indent)
            return OPAQUE
        if text[0] in "'\"[{":
            quoted = text[0] in "'\""
            end = quote_end(text, 0) if quoted else flow_end(text)
            if end is None:
                self.refuse("a quote or a bracket left open")
            if text[end:] and not re.match(r"[ \t]+#", text[end:]):
                self.refuse("something after a closing quote or bracket")
            self.at += 1
            line = self.peek()
            if line is not None and line[1] > indent:
                self.refuse("indentation it can't follow")
            return self.unquote(text[:end]) if quoted else Flow(text[:end])
        self.refuse_forms(text)
        if self.dash(text):
            self.refuse("a list beside its key")
        found, commented = self.plain(text)
        while True:
            self.at += 1
            line = self.peek()
            if line is None or line[1] <= indent:
                return None if found in YAML_NULLS else found
            if commented or self.passed_comment:
                self.refuse("a value that goes on after a comment")
            commented = self.plain(line[2])[1]
            found = OPAQUE

    def plain(self, text):
        """(one line of an unquoted value, whether a comment follows it)"""
        comment = YAML_COMMENT.search(text)
        value = text[:comment.start()].rstrip(" \t") if comment else text
        if YAML_COLON.search(value):
            self.refuse("a key inside a value")
        return value, bool(comment)

    def block_text(self, header, indent):
        """Pass over the lines of a | or > value."""
        match = YAML_BLOCK.match(header)
        if not match:
            self.refuse("a | or > with something else after it")
        width = match.group(1) or match.group(2)
        least = indent + int(width) if width else None
        self.at += 1
        while self.at < len(self.lines):
            _number, at, text = self.lines[self.at]
            if text:
                least = max(at, indent + 1) if least is None else least
                if at < least:
                    return
            self.at += 1


def child(mapping, key, where):
    """mapping[key], or None without one. One with nothing in it, or spelled in another case, is refused."""
    if key in mapping and mapping[key] is None:
        raise Unread("{} has {} with nothing in it".format(where, key))
    if any(other != key and other.casefold() == key for other in mapping):
        raise Unread("{} has {} spelled in another case".format(where, key))
    return mapping.get(key)


def permissions_of(mapping, where):
    """{scope: level}, with the level of every scope it doesn't name under None. None when there's no block."""
    node, unknown = child(mapping, "permissions", where), Unread(where + " has permissions it can't read")
    if node is None:
        return None
    if node in ("read-all", "write-all"):
        return {None: LEVELS.index(node[:-len("-all")])}
    if isinstance(node, Flow):
        inside = node[1:-1].strip(" \t")
        found = [FLOW_PERMISSION.match(part) for part in inside.split(",")] if inside else []
        if node[0] != "{" or None in found or len({match.group(2) for match in found}) != len(found):
            raise unknown
        node = {match.group(2): match.group(4) for match in found}
    if not isinstance(node, dict) or not all(isinstance(level, str) and level in LEVELS for level in node.values()):
        raise unknown
    granted = {scope: LEVELS.index(level) for scope, level in node.items()}
    granted[None] = 0
    return granted


def read_workflow(there):
    """(the workflow's permissions, {job: its own permissions}, [what each uses: says]) for one of workflow_files'
    values. Raises Unread when any of it can't be followed."""
    kind, data = there
    if kind != "file":
        raise Unread(data if kind == "error" else "it's a symlink" if kind == "link" else "it isn't a file")
    if len(data) > WORKFLOW_BYTES:
        raise Unread("it's over {} bytes".format(WORKFLOW_BYTES))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Unread("it isn't UTF-8")
    text = text[1:] if text.startswith("\ufeff") else text
    if YAML_REFUSED.search(text):
        raise Unread("it has a control character, or a line break only some tools read as one")
    tree = WorkflowYaml(text).parse()
    if not isinstance(tree, dict):
        raise Unread("it isn't a workflow's keys and values")
    jobs, granted, uses = child(tree, "jobs", "the workflow"), {}, []
    if not isinstance(jobs, dict):
        raise Unread("it has no jobs it can read")
    for name, job in jobs.items():
        where = "job " + name
        if not isinstance(job, dict):
            raise Unread(where + " isn't one it can read")
        granted[name] = permissions_of(job, where)
        steps = child(job, "steps", where)
        if steps is not None and not (isinstance(steps, list) and all(isinstance(step, dict) for step in steps)):
            raise Unread(where + " has steps it can't read")
        for holder in [job] + (steps or []):
            said = child(holder, "uses", where)
            if said is None:
                continue
            if not isinstance(said, str) or isinstance(said, Flow) or not said.strip():
                raise Unread(where + " has a uses: that isn't one value on its line")
            uses.append(said)
    return permissions_of(tree, "the workflow"), granted, uses


def workflow_files(root):
    """(link, files). `link` is where .github or .github/workflows points when either is a symlink, and None
    otherwise. `files` has, by name, what each workflow file is and holds. No symlink is followed."""
    folder = root
    for part in WORKFLOWS.split("/"):
        folder = os.path.join(folder, part)
        if os.path.islink(folder):
            return (part, os.readlink(folder)), {}
        if not os.path.isdir(folder):
            return None, {}
    files = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not name.endswith((".yml", ".yaml")):
            continue
        if os.path.islink(path):
            files[name] = ("link", os.readlink(path))
        elif not os.path.isfile(path):
            files[name] = ("other", None)
        else:
            try:
                with open(path, "rb") as handle:
                    files[name] = ("file", handle.read())
            except OSError as error:
                files[name] = ("error", type(error).__name__)
    return None, files


def action_of(uses):
    """(what it's compared by, name, reference, owner) for an external action or image, and None for a local one. The
    name and the reference stay apart: joined, redact would take docker://image@ for a login."""
    if uses.startswith("./"):
        return None
    name, _at, ref = uses.partition("@")
    if uses[:len(DOCKER)].lower() == DOCKER:
        image = name[len(DOCKER):]
        folder, slash, last = image.rpartition("/")
        last, _colon, tag = last.partition(":")
        image = folder + slash + last
        # As Docker reads it, a first part with a dot or a port is the registry.
        parts = image.lower().split("/")
        host = parts[:1] if len(parts) > 1 and re.search(r"[.:]|^localhost\Z", parts[0]) else []
        owner = DOCKER + "/".join(host + (parts[len(host):-1][:1] or ([] if host else ["library"])))
        return DOCKER + image.lower(), DOCKER + image, "@".join(part for part in (tag, ref) if part), owner
    parts = name.split("/")
    return ("/".join([part.lower() for part in parts[:2]] + parts[2:]), name,
            ref.lower() if COMMIT_SHA.match(ref) else ref, parts[0].lower())


def compare_actions(path, was, now, owners, findings):
    """One file's actions. Each use counts, so a step that goes from one reference to another shows even where the
    file already had both."""
    names = {}

    def counted(uses):
        found = {}
        for action in filter(None, map(action_of, uses)):
            key, name, ref, owner = action
            names[key] = (name, owner)
            found.setdefault(key, collections.Counter())[ref] += 1
        return found

    def shown(refs):
        return ", ".join(ref or "no reference" for ref in sorted(refs))
    old, new = counted(was), counted(now)
    for key in sorted(set(old) | set(new)):
        name, owner = names[key]
        before, after = old.get(key, collections.Counter()), new.get(key, collections.Counter())
        gone, came = before - after, after - before
        if not before:
            findings.add("ACTIONS-ADDED", name, "added at {} in {}", shown(after), path)
        elif not after:
            findings.add("ACTIONS-REMOVED", name, "removed from {}, was at {}", path, shown(before))
        elif gone and came:
            findings.add("ACTIONS-MOVED", name, "{} to {} in {}", shown(gone), shown(came), path)
        elif came:
            findings.add("ACTIONS-ADDED", name, "used in more places in {}, at {}", path, shown(came))
        elif gone:
            findings.add("ACTIONS-REMOVED", name, "used in fewer places in {}, was at {}", path, shown(gone))
        for ref in sorted(set(after) - set(before)):
            if name.startswith(DOCKER) or not COMMIT_SHA.match(ref):
                findings.add("ACTIONS-UNPINNED", name, "{} uses it at {}, which isn't a full 40-character commit SHA",
                             path, shown([ref]))
        if after and owner not in owners:
            findings.add("ACTIONS-NEW-OWNER", name, "{} uses it, and no workflow this check could read on the base "
                         "uses anything from {}", path, owner)


def more_granted(was, now):
    """What `now` grants over `was`, as text, or "" for nothing. Without a block on the base, what applied is a
    setting this can't see, so only a write counts as more."""
    found = []
    for scope in set(now) | set(was or ()):
        before = LEVELS.index("read") if was is None else was.get(scope, was[None])
        after = now.get(scope, now[None])
        if after > before:
            others = "every scope" if len(now) == 1 else "every other scope"
            found.append((-after, scope or "", (scope or others) + ": " + LEVELS[after] + (
                "" if was is None else " (was {})".format(LEVELS[before]))))
    return ", ".join(text for _after, _scope, text in sorted(found))


def compare_permissions(path, was, now, findings):
    """One file's permissions: the workflow's own block, then each job where either side has one, by what applies to
    that job. A job without a block of its own gets the workflow's."""
    (whole_was, jobs_was, _), (whole_now, jobs_now, _) = was, now
    pairs = [("the workflow", (), whole_was, whole_now)]
    for job in sorted(jobs_now):
        own_was, own_now = jobs_was.get(job), jobs_now[job]
        if own_was is not None or own_now is not None:
            pairs.append(("job {}", (job,), whole_was if own_was is None else own_was,
                          whole_now if own_now is None else own_now))
    for who, job, before, after in pairs:
        if after is None:
            if before is not None:
                findings.add("ACTIONS-PERMISSIONS", path, who + " has no permissions block any more, so the "
                             "repository's default applies, which this check can't see", *job)
            continue
        more = more_granted(before, after)
        if more and before is None:
            findings.add("ACTIONS-PERMISSIONS", path, who + " now asks for {}, and had no permissions block on the "
                         "base", *(job + (more,)))
        elif more:
            findings.add("ACTIONS-PERMISSIONS", path, who + " now grants {}", *(job + (more,)))


def compare_workflows(base_dir, head_dir, findings):
    """The workflow files that differ, each on its own, so one that can't be read costs no other its findings. Returns
    whether they're all the same."""
    sides = []
    for side, root in (("base", base_dir), ("head", head_dir)):
        try:
            sides.append(workflow_files(root))
        except OSError as error:
            findings.add("ACTIONS-UNREADABLE", WORKFLOWS, "{} couldn't be listed ({}), so no workflow was compared",
                         side + "/" + WORKFLOWS, type(error).__name__)
            return False
    (link_was, was), (link_now, now) = sides
    if link_was != link_now:
        findings.add("ACTIONS-UNREADABLE", WORKFLOWS, "{} is a symlink or inside one, which is never followed, so no "
                     "workflow was compared", ("head/" if link_now else "base/") + WORKFLOWS)
        return False
    # Two files that couldn't be opened might differ, so they count as changed.
    changed = [name for name in sorted(set(was) | set(now))
               if was.get(name) != now.get(name) or was[name][0] == "error"]
    if not changed:
        return True

    def read(there):
        """(what read_workflow makes of it, None), or (None, why it couldn't)."""
        try:
            return (read_workflow(there) if there else (None, {}, [])), None
        except Unread as error:
            return None, str(error)
        except Exception as error:  # nested past Python's limit, say
            return None, type(error).__name__
    before = {name: read(there) for name, there in was.items()}
    owners = {action[3] for found, _why in before.values() if found for action in map(action_of, found[2]) if action}
    for name in changed:
        path = WORKFLOWS + "/" + name
        old, new = before.get(name) or read(None), read(now.get(name))
        for side, (found, why) in (("head", new), ("base", old)):
            if found is None:
                findings.add("ACTIONS-UNREADABLE", path, "{} couldn't be read, so what changed in it wasn't compared: "
                             "{}", side + "/" + path, why)
                break
        else:
            compare_actions(path, old[0][2], new[0][2], owners, findings)
            if name in now:  # a deleted workflow asks for nothing
                compare_permissions(path, old[0], new[0], findings)
    return False


# Output.

def code(value):
    """A value from the trees as an inert code span: no backticks, angle brackets, newlines or other control
    or format characters, and at most CUT characters."""
    text = "".join(ch for ch in str(value) if ch not in "`<>" and unicodedata.category(ch)[0] != "C").strip()
    if len(text) > CUT:
        text = text[:CUT - 3] + "..."
    return "`" + (text or "?") + "`"


def summary(findings):
    items = findings.ordered()
    if not items and not findings.same:
        return ("### npm dependency changes\n\n"
                "The npm files or the workflows changed, and nothing in them is what this check looks for. "
                "Read their diff.\n")
    if not items:
        return ("### npm dependency changes\n\n"
                "No change to the npm packages, their sources, the registry settings or the workflows.\n")
    counts = {}
    for item, _template, _values in items:
        counts[item["rule"]] = counts.get(item["rule"], 0) + 1
    lines = [
        "### npm dependency changes",
        "",
        "{} finding{}: {}. This check reports and never fails the build.".format(
            len(items), "" if len(items) == 1 else "s",
            ", ".join("{} {}".format(counts[rule], rule) for rule in RULES if rule in counts)),
        "",
    ]
    listed, size = 0, sum(len(line) + 1 for line in lines)
    for item, template, values in items[:SUMMARY_LIMIT]:
        line = "- **{}** {}: {}".format(item["rule"], code(item["package"]),
                                        template.format(*(code(v) for v in values)))
        via = item.get("via") or []
        if via:
            shown = ", ".join(code(v) for v in via[:VIA_SHOWN])
            more = ", and {} more".format(len(via) - VIA_SHOWN) if len(via) > VIA_SHOWN else ""
            line += " (via {}{})".format(shown, more)
        size += len(line.encode("utf-8")) + 1
        if size > SUMMARY_BYTES:
            break
        lines.append(line)
        listed += 1
    if len(items) > listed:
        lines.append("- and {} more in the JSON report.".format(len(items) - listed))
    return "\n".join(lines) + "\n"


def compare(base_dir, head_dir, osv_base, osv_head, npmrc_name=NPMRC):
    findings = Findings()

    def attempt(what, default, function, *args):
        """Run one part. An input nobody expected ends that part, with a finding, and never the others."""
        try:
            return function(*args)
        except Exception as error:
            findings.add("NPM-INPUT-ERROR", "npm_dep_diff.py", "{} stopped early ({})", what, type(error).__name__)
            return default

    base = attempt("reading the base", unread_tree("base"), read_tree, base_dir, "base", findings, npmrc_name)
    head = attempt("reading the head", unread_tree("head"), read_tree, head_dir, "head", findings, npmrc_name)
    base_status, base_config = attempt("reading the base's config", ("error", None),
                                       read_json, base_dir, CONFIG, "base/" + CONFIG, findings)
    head_status, head_config = attempt("reading the head's config", ("error", None),
                                       read_json, head_dir, CONFIG, "head/" + CONFIG, findings)
    mirrors = attempt("reading the approved mirrors", [], mirrors_from, base_config, "base/" + CONFIG, findings)
    via = {"base": Via(base, findings), "head": Via(head, findings)}
    flagged = {}  # {name: the packages its aliases were reported for}
    findings.same = attempt("comparing the files", False, lambda: None not in (base["raw"], head["raw"]) and
                            same_json([base["raw"], base_config]) == same_json([head["raw"], head_config]))
    attempt("comparing the advisories", None, compare_osv, base, head, osv_base, osv_head, via, findings)
    attempt("comparing the lockfiles", None, compare_lockfiles, base, head, findings)
    attempt("comparing the lockfile entries", None, compare_entries, base, head, via, findings)
    attempt("comparing what each version needs", None, compare_declared, base, head, via, findings)
    attempt("comparing the sources", None, compare_sources, base, head, mirrors, via, findings)
    attempt("comparing the aliases", None, compare_aliases, base, head, via, findings, flagged)
    attempt("comparing the links", None, compare_links, base, head, findings)
    attempt("comparing package.json", None, compare_specs, base, head, findings, flagged)
    attempt("comparing .npmrc", None, compare_npmrc, base, head, findings)
    attempt("comparing the registry settings", None, compare_registry_config, base, head,
            (base_config or {}) if base_status != "error" else None,
            (head_config or {}) if head_status != "error" else None, findings)
    attempt("comparing the overrides", None, compare_overrides, base, head, findings)
    attempt("comparing package.json with the lockfile", None, compare_manifest_and_lock, base, head, findings)
    attempt("comparing what the packages need", None, compare_needs, base, head, findings)
    attempt("comparing the packages", None, compare_packages, base, head, via, findings)
    same = attempt("comparing the workflows", False, compare_workflows, base_dir, head_dir, findings)
    findings.same = findings.same and same
    return findings


def write(findings, out, summary_path):
    report = {"version": FORMAT_VERSION, "findings": [item for item, _t, _v in findings.ordered()]}
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write(summary(findings))


def run(base_dir, head_dir, osv_base, osv_head, out, summary_path, npmrc_name=NPMRC):
    try:
        write(compare(base_dir, head_dir, osv_base, osv_head, npmrc_name), out, summary_path)
    except Exception as error:  # A report, never a failed build.
        print("npm_dep_diff: couldn't write the report: {}".format(type(error).__name__), file=sys.stderr)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Report what a pull request changes in its npm dependencies and its "
                                                 "workflows.")
    parser.add_argument("--base", required=True, help="the base branch's checkout")
    parser.add_argument("--head", required=True, help="the pull request's checkout")
    parser.add_argument("--osv-base", required=True, help="osv-scanner's JSON output for the base lockfile")
    parser.add_argument("--osv-head", required=True, help="osv-scanner's JSON output for the head lockfile")
    parser.add_argument("--out", required=True, help="where to write the JSON report")
    parser.add_argument("--summary", required=True, help="where to write the markdown summary")
    args = parser.parse_args(argv)
    return run(args.base, args.head, args.osv_base, args.osv_head, args.out, args.summary)


if __name__ == "__main__":
    sys.exit(main())
