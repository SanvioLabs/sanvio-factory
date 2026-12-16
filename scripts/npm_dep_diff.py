#!/usr/bin/env python3
"""Report what a pull request changes in a project's npm dependencies.

It reads package.json, package-lock.json and .npmrc from a base tree and a
head tree, as data, and the JSON osv-scanner wrote for each lockfile. It writes
the findings as JSON, and a short markdown summary for the pull request. It
never installs, builds or runs anything from either tree, fetches nothing, and
always exits 0: it reports, and a person decides.

    python3 npm_dep_diff.py --base base --head head \\
        --osv-base osv-base.json --osv-head osv-head.json \\
        --out npm-dep-diff.json --summary npm-dep-diff.md

docs/npm-dependency-diff.md in Sanvio Factory has the rules and the setup.
Standard library only, so a project copies this one file.
"""
import argparse
import json
import os
import re
import sys
import unicodedata

FORMAT_VERSION = 1
NPMRC = ".npmrc"
# Read from the base only, so a pull request can't approve its own mirror.
CONFIG = ".npm-dep-diff.json"
DEFAULT_REGISTRY = "https://registry.npmjs.org"
SECTIONS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
# Every rule, in the order findings are listed: what most needs a person's eyes comes first,
# so the summary's cap cuts the plain additions and bumps before anything else.
RULES = (
    "NPM-OSV-NEW",
    "NPM-GIT-OR-URL",
    "NPM-SOURCE-CHANGED",
    "NPM-INTEGRITY-CHANGED",
    "NPM-REGISTRY-CONFIG",
    "NPM-MANIFEST-WITHOUT-LOCK",
    "NPM-LOCK-WITHOUT-MANIFEST",
    "NPM-INPUT-ERROR",
    "NPM-LOCK-UNSUPPORTED",
    "NPM-ADDED",
    "NPM-REMOVED",
    "NPM-VERSION",
)
SUMMARY_LIMIT = 50
CUT = 200
VIA_SHOWN = 5

URL = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://([^/?#]*)(.*)$", re.S)
HOST_PORT = re.compile(r"^(\[[^\]]*\]|[^:]*)(?::(\d*))?$")
DEFAULT_PORTS = {"http": 80, "https": 443}
GIT_SOURCE = re.compile(r"^(?:git\+|git:|github:|gitlab:|bitbucket:|gist:|ssh:)", re.I)
GIT_SUFFIX = re.compile(r"\.git(?:#|$)", re.I)
HTTP = re.compile(r"^https?://", re.I)
# user/repo, npm's shorthand for a GitHub repository. No semver range has a /.
GITHUB_SHORTHAND = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:#.*)?$")


class Findings:
    """The findings, each kept with its template and values so the summary can escape the values alone."""

    def __init__(self):
        self.items = []

    def add(self, rule, package, template, *values, **kwargs):
        assert rule in RULES, rule
        values = tuple(str(v) for v in values)
        item = {"rule": rule, "package": str(package), "detail": template.format(*values)}
        via = kwargs.get("via")
        if via:
            item["via"] = sorted(via)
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
        with open(path, encoding="utf-8") as handle:
            return "ok", handle.read()
    except (OSError, UnicodeDecodeError) as error:
        findings.add("NPM-INPUT-ERROR", label, "{} couldn't be read ({})", label, type(error).__name__)
        return "error", None


def read_json(root, name, label, findings):
    """('ok', object), ('absent', None) or ('error', None)."""
    status, text = read_text(root, name, label, findings)
    if status != "ok":
        return status, None
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        findings.add("NPM-INPUT-ERROR", label, "{} isn't valid JSON", label)
        return "error", None
    if not isinstance(data, dict):
        findings.add("NPM-INPUT-ERROR", label, "{} isn't a JSON object", label)
        return "error", None
    return "ok", data


def read_tree(root, side, findings, npmrc_name=NPMRC):
    manifest_status, manifest = read_json(root, "package.json", side + "/package.json", findings)
    lock_status, lock = read_json(root, "package-lock.json", side + "/package-lock.json", findings)
    npmrc_status, npmrc = read_text(root, npmrc_name, side + "/" + NPMRC, findings)
    packages = None
    if lock_status == "ok":
        packages = parse_lock(lock, side + "/package-lock.json", findings)
    return {
        "manifest_status": manifest_status,
        "manifest": manifest or {},
        "lock_status": lock_status,
        "packages": packages,
        "npmrc_status": npmrc_status,
        "npmrc": npmrc,
    }


def parse_lock(lock, label, findings):
    """The lockfile's packages by install path, or None when it isn't lockfileVersion 2 or 3."""
    version = lock.get("lockfileVersion")
    packages = lock.get("packages")
    if isinstance(version, bool) or version not in (2, 3) or not isinstance(packages, dict):
        findings.add("NPM-LOCK-UNSUPPORTED", label,
                     "{} is lockfileVersion {}, and only 2 and 3 are read, so its packages weren't compared",
                     label, json.dumps(version))
        return None
    return {path: entry for path, entry in packages.items() if isinstance(path, str) and isinstance(entry, dict)}


def text_field(entry, key):
    value = entry.get(key)
    return value if isinstance(value, str) else ""


def name_of(path, entry):
    if "node_modules/" in path:
        return path.rsplit("node_modules/", 1)[1]
    return text_field(entry, "name") or path


def index(packages):
    """{name: [entry, ...]} for every installed package: the root and the links to workspaces left out."""
    found = {}
    for path, entry in (packages or {}).items():
        if not path or entry.get("link"):
            continue
        name = name_of(path, entry)
        if name:
            found.setdefault(name, []).append(entry)
    return found


def dependency_names(entry):
    names = set()
    for section in SECTIONS:
        block = entry.get(section)
        if isinstance(block, dict):
            names.update(name for name in block if isinstance(name, str))
    return names


def specs(entry):
    """{(section, name): spec} for a package.json or a lockfile's root entry."""
    found = {}
    for section in SECTIONS:
        block = entry.get(section) if isinstance(entry, dict) else None
        if isinstance(block, dict):
            for name, spec in block.items():
                if isinstance(name, str):
                    found[(section, name)] = spec if isinstance(spec, str) else json.dumps(spec)
    return found


def resolve(packages, start, name):
    """The install path Node would load `name` from, looking up from the package at `start`."""
    base = start
    while True:
        candidate = base + "/node_modules/" + name if base else "node_modules/" + name
        entry = packages.get(candidate)
        if entry is not None:
            target = text_field(entry, "resolved")
            if entry.get("link") and target in packages:
                return target
            return candidate
        if not base:
            return None
        cut = base.rfind("/node_modules/")
        base = base[:cut] if cut != -1 else ""


def roots(packages):
    """The project and its workspaces: every entry that isn't under a node_modules folder."""
    return [path for path in packages if "node_modules/" not in path]


def direct_names(packages):
    names = set()
    for root in roots(packages):
        names.update(dependency_names(packages[root]))
    return names


def brought_in_by(packages):
    """{name: set of direct dependencies whose tree reaches it}, by walking `dependencies` from each root."""
    via = {}
    if not packages:
        return via
    for root in roots(packages):
        for direct in sorted(dependency_names(packages[root])):
            start = resolve(packages, root, direct)
            if start is None:
                continue
            seen = {start}
            queue = [start]
            while queue:
                path = queue.pop()
                entry = packages.get(path, {})
                via.setdefault(name_of(path, entry), set()).add(direct)
                for name in sorted(dependency_names(entry)):
                    found = resolve(packages, path, name)
                    if found is not None and found not in seen:
                        seen.add(found)
                        queue.append(found)
    return via


def indirect_via(name, packages, via_map, directs):
    """The direct dependencies behind `name`, or None when the project names it itself."""
    if packages is None or name in directs:
        return None
    return via_map.get(name) or None


# URLs.

def canonical(url, mirrors=()):
    """A URL in one spelling: scheme and host lowercased, any user and password dropped (they can hold a token),
    the default port and a trailing / dropped, and an approved mirror's prefix replaced by the public registry."""
    text = url.strip()
    match = URL.match(text)
    if not match:
        return text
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
    result = scheme + "://" + host + path.rstrip("/") + tail
    for mirror in mirrors:
        if result == mirror or result.startswith(mirror + "/"):
            return DEFAULT_REGISTRY + result[len(mirror):]
    return result


def registry_of(url, name):
    """The registry a canonical tarball URL came from: the part before /<name>/-/, or else its scheme and host."""
    marker = "/" + name + "/-/"
    if marker in url:
        return url.split(marker, 1)[0]
    match = URL.match(url)
    return match.group(1) + "://" + match.group(2) if match else url


def taken_from(source):
    """'git' or 'a tarball URL' for a dependency from git or a URL outside a registry, else None."""
    text = source.strip()
    if GIT_SOURCE.match(text) or GIT_SUFFIX.search(text):
        return "git"
    if HTTP.match(text) and "/-/" not in text:
        return "a tarball URL"
    return None


def spec_taken_from(spec):
    if GITHUB_SHORTHAND.match(spec.strip()):
        return "git"
    return taken_from(spec)


def mirrors_from(config, label, findings):
    if not config:
        return []
    mirrors = config.get("registry_mirrors", [])
    if not isinstance(mirrors, list) or not all(isinstance(m, str) for m in mirrors):
        findings.add("NPM-INPUT-ERROR", label, "{} has a registry_mirrors that isn't a list of URLs", label)
        return []
    return sorted({canonical(m) for m in mirrors if m.strip()})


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

def compare_packages(base, head, mirrors, findings):
    old, new = index(base["packages"]), index(head["packages"])
    head_via, base_via = brought_in_by(head["packages"]), brought_in_by(base["packages"])
    head_direct = direct_names(head["packages"] or {})
    base_direct = direct_names(base["packages"] or {})

    def versions(entries):
        return sorted({text_field(e, "version") for e in entries})

    def urls(entries, version):
        return {canonical(text_field(e, "resolved"), mirrors) for e in entries
                if text_field(e, "version") == version and text_field(e, "resolved")}

    for name in sorted(set(old) | set(new)):
        via = indirect_via(name, head["packages"], head_via, head_direct)
        if name not in old:
            sources = sorted({registry_of(canonical(text_field(e, "resolved"), mirrors), name)
                              for e in new[name] if HTTP.match(text_field(e, "resolved"))} - {DEFAULT_REGISTRY})
            if sources:
                findings.add("NPM-ADDED", name, "added at {}, from {}", ", ".join(versions(new[name])),
                             ", ".join(sources), via=via)
            else:
                findings.add("NPM-ADDED", name, "added at {}", ", ".join(versions(new[name])), via=via)
            continue
        if name not in new:
            findings.add("NPM-REMOVED", name, "removed, was {}", ", ".join(versions(old[name])),
                         via=indirect_via(name, base["packages"], base_via, base_direct))
            continue
        before, after = versions(old[name]), versions(new[name])
        if before != after:
            findings.add("NPM-VERSION", name, "{} to {}", ", ".join(before), ", ".join(after), via=via)

        # Same version, another URL; or another version, another registry. One finding a package.
        for version in sorted(set(before) & set(after)):
            was, now = urls(old[name], version), urls(new[name], version)
            if was and now and was != now:
                findings.add("NPM-SOURCE-CHANGED", name, "{} now resolves from {}, was {}", version,
                             ", ".join(sorted(now)), ", ".join(sorted(was)), via=via)
                break
        else:
            if before != after:
                was = {registry_of(u, name) for v in before for u in urls(old[name], v)}
                now = {registry_of(u, name) for v in after for u in urls(new[name], v)}
                if was and now and now - was:
                    findings.add("NPM-SOURCE-CHANGED", name, "now from {}, was {}", ", ".join(sorted(now)),
                                 ", ".join(sorted(was)), via=via)

        for version in sorted(set(before) & set(after)):
            was = {text_field(e, "integrity") for e in old[name] if text_field(e, "version") == version}
            now = {text_field(e, "integrity") for e in new[name] if text_field(e, "version") == version}
            was.discard("")
            if was and now != was:
                findings.add("NPM-INTEGRITY-CHANGED", name,
                             "the integrity hash of {} changed, though its version didn't", version, via=via)

    # Git and tarball URLs, where the pull request brings them in.
    reported = set()
    for name in sorted(new):
        was = {canonical(text_field(e, "resolved")) for e in old.get(name, [])}
        for entry in new[name]:
            source = text_field(entry, "resolved")
            kind = taken_from(source) if source else None
            if kind and canonical(source) not in was and name not in reported:
                reported.add(name)
                findings.add("NPM-GIT-OR-URL", name, "taken from {}: {}", kind, canonical(source),
                             via=indirect_via(name, head["packages"], head_via, head_direct))
    old_specs, new_specs = specs(base["manifest"]), specs(head["manifest"])
    for (section, name), spec in sorted(new_specs.items()):
        kind = spec_taken_from(spec)
        if kind and old_specs.get((section, name)) != spec and name not in reported:
            reported.add(name)
            findings.add("NPM-GIT-OR-URL", name, "{} in package.json takes it from {}: {}", section, kind,
                         canonical(spec))


def compare_osv(base, head, osv_base, osv_head, findings):
    if head["lock_status"] == "absent":
        return
    new = advisories(osv_head, "osv-scanner output for head/package-lock.json", findings)
    old = [] if base["lock_status"] == "absent" else advisories(
        osv_base, "osv-scanner output for base/package-lock.json", findings)
    if new is None or old is None:
        return
    known = set()
    for name, _version, ident, aliases in old:
        known.update((name, i) for i in [ident] + aliases)
    via_map = brought_in_by(head["packages"])
    directs = direct_names(head["packages"] or {})
    grouped = {}
    for name, version, ident, aliases in new:
        if any((name, i) in known for i in [ident] + aliases):
            continue
        key = (name, ident)
        grouped.setdefault(key, {"versions": set(), "aliases": set()})
        grouped[key]["versions"].add(version)
        grouped[key]["aliases"].update(aliases)
    for (name, ident), seen in sorted(grouped.items()):
        malicious = any(i.startswith("MAL-") for i in [ident] + sorted(seen["aliases"]))
        kind = "malicious-package advisory" if malicious else "advisory"
        findings.add("NPM-OSV-NEW", name, "new " + kind + " {} on {}", ident, ", ".join(sorted(seen["versions"])),
                     via=indirect_via(name, head["packages"], via_map, directs))


def npmrc_settings(text):
    """{key: value} for each setting. A line with no = is keyed by its number, so its text is never shown."""
    settings = {}
    for number, line in enumerate((text or "").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped[0] in "#;":
            continue
        if "=" in stripped:
            key, value = stripped.split("=", 1)
            settings[key.strip()] = value.strip()
        else:
            settings["(line {} without a key)".format(number)] = stripped
    return settings


def compare_registry_config(base, head, base_config, head_config, findings):
    # .npmrc: only the names of changed keys are shown, never a value, since a value can be a token.
    if "error" not in (base["npmrc_status"], head["npmrc_status"]):
        was, now = npmrc_settings(base["npmrc"]), npmrc_settings(head["npmrc"])
        for key in sorted(set(was) | set(now)):
            if key not in was:
                findings.add("NPM-REGISTRY-CONFIG", NPMRC, "setting {} added", key)
            elif key not in now:
                findings.add("NPM-REGISTRY-CONFIG", NPMRC, "setting {} removed", key)
            elif was[key] != now[key]:
                findings.add("NPM-REGISTRY-CONFIG", NPMRC, "setting {} changed", key)
    if "error" not in (base["manifest_status"], head["manifest_status"]):
        def publish(manifest):
            block = manifest.get("publishConfig")
            value = text_field(block, "registry") if isinstance(block, dict) else ""
            return canonical(value) if value else ""
        was, now = publish(base["manifest"]), publish(head["manifest"])
        if was != now:
            findings.add("NPM-REGISTRY-CONFIG", "package.json", "publishConfig.registry changed to {}, was {}",
                         now or "none", was or "none")
    if base_config is not None and head_config is not None:
        was = mirrors_from(base_config, "base/" + CONFIG, Findings())
        now = mirrors_from(head_config, "head/" + CONFIG, Findings())
        if was != now:
            findings.add("NPM-REGISTRY-CONFIG", CONFIG,
                         "registry_mirrors changed to {}, was {}; the base's list applies until this merges",
                         ", ".join(now) or "none", ", ".join(was) or "none")


def compare_manifest_and_lock(base, head, findings):
    if base["packages"] is None or head["packages"] is None:
        return
    if "ok" != base["manifest_status"] or "ok" != head["manifest_status"]:
        return
    manifest_was, manifest_now = specs(base["manifest"]), specs(head["manifest"])
    lock_was, lock_now = specs(base["packages"].get("", {})), specs(head["packages"].get("", {}))
    for key in sorted(set(manifest_was) | set(manifest_now)):
        if manifest_was.get(key) != manifest_now.get(key) and lock_was.get(key) == lock_now.get(key):
            findings.add("NPM-MANIFEST-WITHOUT-LOCK", key[1],
                         "{} changed in package.json from {} to {}, and package-lock.json didn't change to match",
                         key[0], manifest_was.get(key, "none"), manifest_now.get(key, "none"))
    for key in sorted(set(lock_was) | set(lock_now)):
        if lock_was.get(key) != lock_now.get(key) and manifest_was.get(key) == manifest_now.get(key):
            findings.add("NPM-LOCK-WITHOUT-MANIFEST", key[1],
                         "{} changed in package-lock.json from {} to {}, and package.json didn't change",
                         key[0], lock_was.get(key, "none"), lock_now.get(key, "none"))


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
    if not items:
        return ("### npm dependency changes\n\n"
                "No change to the npm packages, their sources or the registry settings.\n")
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
    for item, template, values in items[:SUMMARY_LIMIT]:
        line = "- **{}** {}: {}".format(item["rule"], code(item["package"]),
                                        template.format(*(code(v) for v in values)))
        via = item.get("via") or []
        if via:
            shown = ", ".join(code(v) for v in via[:VIA_SHOWN])
            more = ", and {} more".format(len(via) - VIA_SHOWN) if len(via) > VIA_SHOWN else ""
            line += " (via {}{})".format(shown, more)
        lines.append(line)
    if len(items) > SUMMARY_LIMIT:
        lines.append("- and {} more in the JSON report.".format(len(items) - SUMMARY_LIMIT))
    return "\n".join(lines) + "\n"


def compare(base_dir, head_dir, osv_base, osv_head, npmrc_name=NPMRC):
    findings = Findings()
    base = read_tree(base_dir, "base", findings, npmrc_name)
    head = read_tree(head_dir, "head", findings, npmrc_name)
    base_status, base_config = read_json(base_dir, CONFIG, "base/" + CONFIG, findings)
    head_status, head_config = read_json(head_dir, CONFIG, "head/" + CONFIG, findings)
    mirrors = mirrors_from(base_config, "base/" + CONFIG, findings)
    # A lockfile that's there but couldn't be read would make every package on the other side look added or
    # removed. Its finding says why the packages weren't compared. A missing one is a real add or remove.
    unread = [side for side in (base, head) if side["lock_status"] != "absent" and side["packages"] is None]
    if not unread:
        compare_packages(base, head, mirrors, findings)
    compare_osv(base, head, osv_base, osv_head, findings)
    compare_registry_config(base, head,
                            base_config or {} if base_status != "error" else None,
                            head_config or {} if head_status != "error" else None, findings)
    compare_manifest_and_lock(base, head, findings)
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
        findings = compare(base_dir, head_dir, osv_base, osv_head, npmrc_name)
    except Exception as error:  # A report, never a failed build: an unexpected input becomes a finding.
        findings = Findings()
        findings.add("NPM-INPUT-ERROR", "npm_dep_diff.py", "the comparison stopped early ({})", type(error).__name__)
    try:
        write(findings, out, summary_path)
    except OSError as error:
        print("npm_dep_diff: couldn't write the report: {}".format(type(error).__name__), file=sys.stderr)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Report what a pull request changes in its npm dependencies.")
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
