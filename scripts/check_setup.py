#!/usr/bin/env python3
"""Setup check: is this clone wired up the way the factory assumes?

Usage:
    python3 scripts/check_setup.py

Read-only. Prints one PASS, WARN or FAIL line per check, with the fix on the
line below. Exits 1 when anything FAILs, so you can run it in a script. A WARN
doesn't fail: it's something to decide, not something broken.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / ".claude" / "hooks"))
import guard  # noqa: E402 (the azure-devops server's name and package, so there's one copy)
import azure_devops  # noqa: E402 (beside this file: the loop's Azure DevOps client)
import names  # noqa: E402 (beside this file: the new names)
import old_names  # noqa: E402 (beside it: the names from before Sanvio Factory)

ROOT = Path(__file__).resolve().parent.parent
# The public repo.
STARTER = re.compile(r"[/:]SanvioLabs/sanvio-factory(\.git)?/?$", re.I)


def git(root, *args):
    """A git command's output, or None when it fails (unset key, no remote)."""
    try:
        result = subprocess.run(["git", "-C", str(root)] + list(args),
                                capture_output=True, text=True, encoding="utf-8")
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def check_python(version=None):
    version = version or sys.version_info[:3]
    shown = ".".join(str(n) for n in version)
    if tuple(version[:2]) >= (3, 9):
        return ("PASS", "python " + shown, None)
    return ("FAIL", "python " + shown + " is older than 3.9",
            "Install Python 3.9 or newer. No packages are needed.")


def hook_shell(windows=None, exec_path=None):
    """The sh the hooks' commands run in: sh on PATH, or on Windows Git's, beside what git --exec-path names
    (<Git>/mingw64/libexec/git-core), since Claude Code runs hooks with Git's bash there, and the bash.exe in
    System32 is WSL's. None when there's none."""
    if not ((os.name == "nt") if windows is None else windows):
        return shutil.which("sh")
    if exec_path is None:
        try:
            exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, encoding="utf-8",
                                       timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            exec_path = ""
    if exec_path:
        top = Path(exec_path).parents[2]
        for found in (top / "bin" / "sh.exe", top / "usr" / "bin" / "sh.exe"):
            if found.is_file():
                return str(found)
    return None


NO_HOOK_PYTHON_FIX = ("Install Python 3.9 or newer from python.org, then run this again. On Windows, if python3 "
                      "is the Microsoft Store's alias, turn it off in Settings > Apps > Advanced app settings > App "
                      "execution aliases.")


def check_hook_python(root, run=subprocess.run, shell=None):
    """Whether .claude/hooks/python.sh finds a Python for the hooks, asked of the launcher itself, so this check
    and the hooks can't pick differently. Without one the guard refuses every tool call (#1052)."""
    launcher = Path(root) / ".claude" / "hooks" / "python.sh"
    if not launcher.is_file():
        return ("FAIL", "hooks' python: .claude/hooks/python.sh isn't there, so the guard refuses every tool call",
                "Take this copy's .claude/hooks/ from Sanvio Factory again.")
    shell = hook_shell() if shell is None else shell
    if not shell:
        return ("FAIL", "hooks' python: no sh to run the hooks with",
                "Install Git for Windows: Claude Code runs hooks with its bash.")
    try:
        done = run([shell, str(launcher), "--which"], capture_output=True, text=True, encoding="utf-8", timeout=60)
    except (OSError, subprocess.SubprocessError) as err:
        return ("FAIL", "hooks' python: the launcher couldn't run ({})".format(type(err).__name__),
                NO_HOOK_PYTHON_FIX)
    which = done.stdout.strip()
    if done.returncode == 0 and which:
        return ("PASS", "hooks' python: {}".format(which), None)
    return ("FAIL", "hooks' python: none of python3, python or py -3 runs Python 3.9 or newer, so the guard "
                    "refuses every tool call", NO_HOOK_PYTHON_FIX)


def check_hooks(root):
    path = git(root, "config", "core.hooksPath")
    if path == ".githooks":
        return ("PASS", "hooks: core.hooksPath is .githooks", None)
    fix = "git config core.hooksPath .githooks"
    if not path:
        return ("FAIL", "hooks: core.hooksPath is not set, so the pre-commit hook never runs",
                fix + "   (every check in the hook silently does nothing until you do)")
    return ("FAIL", "hooks: core.hooksPath is {}, not .githooks".format(path),
            fix + "   (hooks in {} stop running, so decide first)".format(path))


def check_links(root):
    """CLAUDE.md, .claude/skills and the Kiro steering link all lead back to the real files."""
    problems = []
    claude = root / "CLAUDE.md"
    if not claude.is_file() or "@AGENTS.md" not in claude.read_text(encoding="utf-8"):
        problems.append("CLAUDE.md doesn't import @AGENTS.md")
    skills = root / ".claude" / "skills"
    if not skills.is_dir() or skills.resolve() != (root / "skills").resolve():
        problems.append(".claude/skills isn't a link to skills/")
    steering = root / ".kiro" / "steering" / "project.md"
    if not steering.is_file() or steering.resolve() != (root / "AGENTS.md").resolve():
        problems.append(".kiro/steering/project.md isn't a link to AGENTS.md")
    for link in sorted((root / ".kiro" / "steering").glob("*.md")):
        if link.name != "project.md" and link.resolve() != (root / "steering" / link.name).resolve():
            problems.append(".kiro/steering/{} isn't a link to steering/{}".format(link.name, link.name))
    if not problems:
        return ("PASS", "links: CLAUDE.md, .claude/skills and .kiro/steering lead to the real files", None)
    return ("FAIL", "links: " + "; ".join(problems),
            "Re-clone with symlinks on (Windows: git clone -c core.symlinks=true, "
            "with Developer Mode on). Without them Claude Code won't find the skills.")


def safe_url(url):
    """The remote URL with any user:token@ part removed, up to the last @ before the host since a password can
    hold one, whatever else it holds, so a credential never gets printed. loop.py's url_alone has the same
    rule; this script runs before the harness is set up, so it keeps its own, and tests/test_check_setup.py
    holds the two alike."""
    return re.sub(r"^([A-Za-z][A-Za-z0-9+.-]*://)[^/\s]*@", r"\1", url)


# A remote as gh is asked about it and as a command to copy prints it: an https URL of plain characters, short
# enough to print whole. Anything else, a shell character, a leading - gh would read as a flag, or a URL cut
# short, never reaches gh or the command.
PLAIN_REF = re.compile(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._~-]+)+")


def marked(text):
    """text with each character that doesn't print shown as ?, and cut, so a remote can't add a line."""
    return "".join(c if c.isprintable() else "?" for c in text)[:200]


def repo_ref(url):
    """The remote as a credential-free https URL gh accepts: git@host:owner/repo and
    ssh://[user@]host[:port]/owner/repo become https://host/owner/repo, as .githooks/pre-commit reads them, and
    a trailing slash and .git go."""
    url = safe_url(url)
    url = re.sub(r"^(?:git\+ssh|ssh\+git|ssh)://", "ssh://", url, flags=re.I)
    url = re.sub(r"^https://", "https://", url, flags=re.I)
    scp = re.match(r"^[^/@:]+@([^/:]+):(.+)$", url)
    if scp:
        url = "https://{}/{}".format(scp.group(1), scp.group(2))
    ssh = re.match(r"^ssh://(?:[^@/]+@)?([^/:]+)(?::[0-9]+)?/(.+)$", url)
    if ssh:
        url = "https://{}/{}".format(ssh.group(1), ssh.group(2))
    return re.sub(r"\.git$", "", url.rstrip("/"))


def check_remote(root):
    url = git(root, "remote", "get-url", "origin")
    if not url:
        return ("PASS", "remote: no origin, so nothing gets pushed anywhere yet", None)
    shown = marked(safe_url(url))
    if STARTER.search(url):
        return ("WARN", "remote: origin is the public Sanvio Factory ({})".format(shown),
                "Make your own private copy before you push your own work: anything pushed to "
                "a public repo is public, and the pre-commit hook refuses company/ there.")
    return ("WARN", "remote: origin is {}".format(shown),
            "If that repo is public, keep company material out of it. "
            "Check: gh repo view --json visibility")


def check_gate(root):
    example_dir = root / "examples" / "proposal"
    example = example_dir / "proposals" / "juniper-bakery.md"
    if not example.is_file():
        return ("WARN", "gate: examples/proposal/ is gone, so the example gate wasn't run",
                "Fine if you've removed the example on purpose.")
    result = subprocess.run([sys.executable, str(example_dir / "gates" / "proposal_gate.py"), str(example)],
                            capture_output=True, text=True, encoding="utf-8")
    if result.returncode == 0:
        return ("PASS", "gate: the example proposal passes", None)
    return ("FAIL", "gate: the example proposal fails on a clone where it should pass",
            "Run python3 examples/proposal/gates/proposal_gate.py "
            "examples/proposal/proposals/juniper-bakery.md and "
            "git status to see what changed.")


# How long `gh repo view` may take. It and CLAUDE_TIMEOUT both run in the session-start hook, inside its timeout.
GH_TIMEOUT = 15


def repo_visibility(ref):
    """PUBLIC, PRIVATE or INTERNAL as gh reports it for ref, or "" when gh can't say."""
    import loop  # noqa: E402 (beside this file; here because only a check that asks gh needs it)
    if not loop.gh_installed():
        return ""
    try:
        result = subprocess.run(loop.gh_argv(["repo", "view", ref, "--json", "visibility", "-q", ".visibility"]),
                                capture_output=True, text=True, timeout=GH_TIMEOUT, encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip().upper() if result.returncode == 0 else ""


def check_company_repo(company):
    """company/ is its own clone: ask GitHub whether the repo it pushes to is private."""
    origin = git(company, "remote", "get-url", "origin")
    if not origin:
        return ("WARN", "company: company/ is a git repo with no origin, so its visibility can't be checked",
                "Push it to a private repo, then check: gh repo view <url> --json visibility")
    ref = repo_ref(origin)
    shown = marked(ref)
    if not PLAIN_REF.fullmatch(ref) or len(ref) > 200:
        return ("WARN", "company: company/ is a clone of {}, which isn't a plain https URL, so its visibility "
                "wasn't checked".format(shown),
                "Check by hand: gh repo view <company/'s origin URL> --json visibility -q .visibility")
    command = "gh repo view {} --json visibility -q .visibility".format(shlex.quote(ref))
    import loop  # noqa: E402 (as in repo_visibility)
    if not loop.gh_installed():
        return ("WARN", "company: company/ is a clone of {}, and without gh its visibility can't be "
                "checked".format(shown), "Install gh, or check by hand: " + command)
    visibility = repo_visibility(ref)
    if visibility == "PUBLIC":
        return ("FAIL", "company: company/ is a clone of {}, which is public".format(shown),
                "Make that repo private now: anyone can read what's in it.")
    if visibility in ("PRIVATE", "INTERNAL"):
        return ("PASS", "company: company/ is a clone of {}, which is {}".format(shown, visibility.lower()), None)
    return ("WARN", "company: couldn't check whether {} is private".format(shown),
            "Check by hand: " + command)


def push_visibilities(root):
    """[(ref, visibility)] for each URL origin pushes to, pushurl and pushInsteadOf as git expands them.
    visibility is "" where gh can't say or the URL isn't a plain https one gh can be asked about."""
    seen = []
    for url in (git(root, "remote", "get-url", "--push", "--all", "origin") or "").splitlines():
        ref = repo_ref(url.strip())
        plain = PLAIN_REF.fullmatch(ref) and len(ref) <= 200
        seen.append((ref, repo_visibility(ref) if plain else ""))
    return seen


def confirmed_private(seen):
    """True when origin has a push URL and gh says every one is private or internal."""
    return bool(seen) and all(visibility in ("PRIVATE", "INTERNAL") for _, visibility in seen)


def check_company_unshared(root):
    """company/ is gitignored, and a private copy shares it with `git add -f`. A WARN when it's written, not
    committed, and not ignored here (someone took the line out of .gitignore), unless gh confirms every
    URL origin pushes to is private: there `git add -A` would stage it on the way to a public repo. A
    repo gh can't say about warns too, since the copy most likely to have no gh is the one with no hooks."""
    if git(root, "check-ignore", "-q", "company/COMPANY.md") is not None:
        return None
    pushes = git(root, "remote", "get-url", "--push", "--all", "origin")
    if not pushes:
        return None
    if STARTER.search(pushes):
        where = "the public Sanvio Factory"
    else:
        seen = push_visibilities(root)
        if confirmed_private(seen):
            return None
        public = [marked(ref) for ref, visibility in seen if visibility == "PUBLIC"]
        where = ("public ({})".format(", ".join(public)) if public
                 else "a repo gh couldn't confirm is private")
    return ("WARN", "company: company/COMPANY.md isn't gitignored here, and origin is {}".format(where),
            "Put company/ back in .gitignore, where the starter keeps it, so git add -A can't stage it. "
            "A private copy shares the record with git add -f company/.")


def check_company(root):
    if (root / "company" / ".git").exists():
        return check_company_repo(root / "company")
    if git(root, "ls-files", "company/"):
        seen = push_visibilities(root)
        public = [marked(ref) for ref, visibility in seen if visibility == "PUBLIC"]
        if public:
            return ("FAIL", "company: the company record is committed in this repo, and origin pushes to {}, "
                    "which is public".format(", ".join(public)),
                    "Make that repo private now, or stop sharing the record: git rm -r --cached company, "
                    "then commit.")
        if confirmed_private(seen):
            return ("PASS", "company: the company record is committed in this repo, which pushes only to "
                    "private repos", None)
        return ("WARN", "company: the company record is committed in this repo, so it goes wherever "
                "the repo is pushed, and gh couldn't confirm that's private",
                "Keep this repo private. Check: gh repo view --json visibility")
    record = root / "company" / "COMPANY.md"
    if record.is_file():
        return check_company_unshared(root) or ("PASS", "company: company/COMPANY.md is written", None)
    return ("WARN", "company: no company record yet, so the agent doesn't know who it works for",
            "Run /orientation, or say \"get me started\", and it interviews you for it.")


def skill_names(folder):
    """{name: path} for every skill in a skills folder, by folder name and frontmatter name."""
    names = {}
    for skill in sorted(Path(folder).glob("*/SKILL.md")):
        names[skill.parent.name] = skill
        match = re.search(r"^name:\s*(\S+)", skill.read_text(errors="replace", encoding="utf-8"), re.M)
        if match:
            names[match.group(1)] = skill
    return names


def check_shadowed_skills(root, home=None):
    """A personal skill with the same name as one of this repo's wins, so the repo's never runs."""
    personal = Path(home or Path.home()) / ".claude" / "skills"
    clashes = sorted(set(skill_names(root / "skills")) & set(skill_names(personal)))
    if not clashes:
        return ("PASS", "skills: no personal skill hides one of this repo's", None)
    return ("WARN", "skills: your personal ~/.claude/skills has {} too, and in Claude Code the personal "
            "copy wins, so this repo's never runs".format(", ".join(clashes)),
            "Keep one copy. Move what you want into skills/ here, then rename or remove the personal "
            "one, so everyone using this factory runs the same skill.")


API_SECURITY_TOOL = Path(__file__).resolve().parent.parent / "tools" / "api-security" / "api_security_levels.py"


def _api_security_tool():
    """The levels, the files each needs, the identity-file parser and the content stamp come from
    the tool itself, so this check and apply.py cannot disagree."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_api_security_levels", str(API_SECURITY_TOOL))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_security_levels(root):
    """Each project's API security level (steering/api-security.md). Off is never a problem on its
    own; a live or regulated project at off is, and so is a level its files don't back, or a copy
    of the tool that no longer matches its stamp."""
    try:
        tool = _api_security_tool()
    except Exception as exc:  # report it; the setup check never stops on one line
        return ("WARN", "security: tools/api-security/api_security_levels.py could not be loaded ({})".format(exc),
                "Restore tools/api-security/ from Sanvio Factory.")
    levels, warnings = [], []
    for folder in sorted(p for p in (root / "projects").glob("*") if p.is_dir()):
        identity = folder / ".studio-project.yaml"
        if not identity.is_file():
            continue
        fields = tool.workspace_fields(identity.read_text(errors="replace", encoding="utf-8"))
        raw = fields.get("security_level", "off")
        level = raw if raw in tool.LEVELS else "off"
        levels.append("{} {}".format(folder.name, level))
        if raw not in tool.LEVELS:
            warnings.append("{} says security_level {!r}, which is not a level".format(folder.name, raw))
        if level == "off":
            why = [k + ": true" for k in ("live_users", "regulated") if fields.get(k) == "true"]
            if why:
                warnings.append("{} is off with {}".format(folder.name, " and ".join(why)))
            continue
        missing = [] if list((folder / ".claude" / "rules").glob("api-security-*.md")) else [".claude/rules"]
        missing += [f for f in tool.required_files(level) if not (folder / f).exists()]
        if missing:
            warnings.append("{} is {} but {} missing".format(folder.name, level, ", ".join(missing)))
        stamp = folder / "security" / "VERSION"
        digest = stamp.read_text(encoding="utf-8").strip().partition("+")[2] if stamp.is_file() else ""
        if digest and tool.project_hash(folder) != digest:
            warnings.append("{}'s security/api_security or security workflows differ from its stamp".format(folder.name))
        elif digest:
            ours = (tool.TOOL / "VERSION").read_text(encoding="utf-8").strip()
            if stamp.read_text(encoding="utf-8").strip() != ours:
                warnings.append("{}'s security/VERSION {} is not this factory's {}".format(
                    folder.name, stamp.read_text(encoding="utf-8").strip(), ours))
    if warnings:
        return ("WARN", "security: " + "; ".join(warnings),
                "Run python3 tools/api-security/apply.py --level <level> projects/<name>. "
                "steering/api-security.md has what each level means.")
    if not levels:
        return ("PASS", "security: no project under projects/ declares an API security level", None)
    return ("PASS", "security: " + ", ".join(levels), None)


# Where this repo's MCP servers are configured. The person's own config under their home folder is theirs,
# and this check never reads it.
MCP_SOURCES = (".mcp.json", ".claude/settings.json", ".claude/settings.local.json")
APPROVED_TOOLS = "steering/data-and-tools.md"
TABLE_RULE = re.compile(r"^\|[\s:|-]*-[\s:|-]*$")


def approved_tools(root):
    """The casefolded first cell of each row in the Approved tools table. The header row, the |---| row and
    an italic placeholder row don't count, and neither does any other table in the file. A missing or
    unreadable file is an empty table, so every server warns."""
    try:
        text = (Path(root) / APPROVED_TOOLS).read_text(errors="replace", encoding="utf-8")
    except OSError:
        return set()
    names, inside, rows = set(), False, 0
    for line in text.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
        if heading:
            if len(heading.group(1)) <= 2:
                inside = heading.group(1) == "##" and heading.group(2) == "Approved tools"
            rows = 0
            continue
        line = line.strip()
        if not inside or not line.startswith("|"):
            rows = 0
            continue
        rows += 1
        if rows == 1 or TABLE_RULE.match(line):
            continue
        cell = line[1:].split("|")[0].strip().strip("`").strip()
        if not cell or (len(cell) > 1 and cell[0] == cell[-1] and cell[0] in "_*"):
            continue
        names.add(cell.casefold())
    return names


def mcp_server_names(path):
    """The keys of a config file's mcpServers object, and nothing else from it. ValueError when the file
    can't be read as JSON or mcpServers isn't an object."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(str(exc))
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    servers = data.get("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError("mcpServers is not an object")
    return list(servers)


def check_mcp(root):
    """Each MCP server this repo configures is in the Approved tools table, since a server is a tool
    customer information can reach (steering/data-and-tools.md)."""
    approved = approved_tools(root)
    listed, unlisted, unreadable = [], [], []
    for source in MCP_SOURCES:
        path = Path(root) / source
        if not path.exists():
            continue
        try:
            found = mcp_server_names(path)
        except ValueError:
            unreadable.append(source)
            continue
        for name in found:
            shown = marked(str(name))
            if str(name).strip().casefold() in approved:
                listed.append(shown)
            else:
                unlisted.append("{} ({})".format(shown, source))
    if not unlisted and not unreadable:
        if not listed:
            return ("PASS", "mcp: no MCP server is configured in {}".format(", ".join(MCP_SOURCES)), None)
        return ("PASS", "mcp: every MCP server is in the Approved tools table: " + ", ".join(listed), None)
    said, fixes = [], []
    if unlisted:
        said.append("not in the Approved tools table: " + ", ".join(unlisted))
        fixes.append("Add it to the Approved tools table in steering/data-and-tools.md once the customer "
                     "has agreed to it, or remove it.")
    for source in unreadable:
        said.append("{} can't be read".format(source))
    if unreadable:
        fixes.append("Make each file that can't be read valid JSON, with mcpServers as an object, "
                     "so its servers can be checked.")
    return ("WARN", "mcp: " + "; ".join(said), " ".join(fixes))


# The Azure DevOps domains a session's server may load: the ones holding ADO_LOOKUPS (SPEC-011 SEC-004).
ADO_DOMAINS = ("core", "work-items", "repositories", "wiki", "search")
ADO_PINNED = re.compile(r"^@azure-devops/mcp@\d+\.\d+\.\d+$")


def option_values(args, short, long):
    """The values after an option, up to the next one, or None when the option isn't there. Takes
    -x a b, --long a b and --long=a."""
    for place, arg in enumerate(args):
        if arg.startswith(long + "="):
            return [arg[len(long) + 1:]]
        if arg in (short, long):
            values = []
            for value in args[place + 1:]:
                if value.startswith("-"):
                    break
                values.append(value)
            return values
    return None


def azure_devops_servers(root):
    """(source, name, args) for each MCP server that runs @azure-devops/mcp or is named azure-devops, from
    the same files check_mcp reads. Only the name and args are read, never env or headers. A file or entry
    that can't be read is skipped: check_mcp names it."""
    found = []
    for source in MCP_SOURCES:
        try:
            data = json.loads((Path(root) / source).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if not isinstance(servers, dict):
            continue
        for name, server in servers.items():
            if not isinstance(server, dict):
                continue
            args = server.get("args")
            args = [arg for arg in args if isinstance(arg, str)] if isinstance(args, list) else []
            if name == guard.ADO_SERVER or any(guard.ADO_PACKAGE.match(arg) for arg in args):
                found.append((source, str(name), args))
    return found


def check_azure_devops(root, which=azure_devops.on_path):
    """An Azure DevOps server is set up as SPEC-011 plans: named so the guard holds it to its lookups, at an
    exact version, signed in through az, and loading only the domains those lookups need. Then, for the server
    the guard reads, its organisation has a cleared company/DATA.md row and az is signed in. It never prints
    an argument's value, and keeps nothing az prints."""
    servers = azure_devops_servers(root)
    if not servers:
        return ("PASS", "azure-devops: no Azure DevOps server is configured", None)
    said, fixes = [], []

    def problem(text, fix):
        said.append(text)
        if fix not in fixes:
            fixes.append(fix)

    for source, name, args in servers:
        where = "{} ({})".format(marked(name), source)
        if name != guard.ADO_SERVER:
            problem("{} isn't named {}, so the guard doesn't hold it to its lookups".format(where, guard.ADO_SERVER),
                    "Rename the server {}.".format(guard.ADO_SERVER))
        package = [arg for arg in args if guard.ADO_PACKAGE.match(arg)]
        if not package:
            problem("{} doesn't run @azure-devops/mcp".format(where),
                    "Run @azure-devops/mcp@<version>, an exact version, as docs/specs/011-azure-devops-connector/ "
                    "says.")
        elif not ADO_PINNED.match(package[0]):
            problem("{} isn't pinned to an exact version".format(where),
                    "Name an exact version, as @azure-devops/mcp@<version>, so the code it runs is the code "
                    "you reviewed.")
        if option_values(args, "-a", "--authentication") != ["azcli"]:
            problem("{} doesn't sign in with -a azcli".format(where),
                    "Add -a azcli, so it signs in with your az login and no token sits in a config file.")
        domains = option_values(args, "-d", "--domains")
        if domains is None:
            problem("{} has no -d, so every domain loads, writes included".format(where),
                    "Set -d core work-items repositories wiki search.")
        elif not domains or any(domain not in ADO_DOMAINS for domain in domains):
            problem("{} -d names a domain beyond core, work-items, repositories, wiki and search".format(where),
                    "Set -d core work-items repositories wiki search.")
    if any(name == guard.ADO_SERVER for _, name, _ in servers):
        signed_in(root, which, problem)
    if not said:
        return ("PASS", "azure-devops: " + ", ".join(
            "{} ({})".format(marked(name), source) for source, name, _ in servers) +
            " is pinned, loads only the lookups' domains, its organisation has a cleared row, and az is signed "
            "in", None)
    return ("WARN", "azure-devops: " + "; ".join(said), " ".join(fixes))


def signed_in(root, which, problem):
    """The guard's half of the setup (SPEC-011 PRIV-002, REQ-010): a cleared company/DATA.md row for the
    organisation the guard reads, and az signed in. az account show's exit code is all that's kept: its output
    goes to DEVNULL, since it names the account."""
    organisation = guard.ado_organisation(str(root))
    if not organisation:
        problem("{} names no organisation after @azure-devops/mcp, so the guard refuses every call".format(
            guard.ADO_SERVER),
            "Put the organisation right after the package: @azure-devops/mcp@<version> <organisation>.")
    elif not guard.ado_cleared(organisation, str(root)):
        problem("no row in company/DATA.md clears a project of its organisation, so the guard refuses every call",
                "Once the company clears a project, add its row to company/DATA.md: Source "
                "`Azure DevOps: <organisation>/<project>`, Cleared `yes`.")
    if not which("npx"):
        problem("npx isn't installed, so the server can't start", "Install Node.js, which brings npx.")
    az = which("az")
    if not az:
        problem("az isn't installed, so the server can't sign in",
                "Install the Azure CLI, then run az login.")
        return
    try:
        answer = subprocess.run([az, "account", "show"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        problem("az account show didn't answer", "Run az login, then run this check again.")
        return
    if answer.returncode != 0:
        problem("az isn't signed in, so the server can't sign in",
                "Run az login as an identity that sees only the cleared projects.")


def reaches(folder):
    """Whether git can reach folder's origin: git ls-remote's exit code alone, with every prompt off, so a
    missing credential fails rather than waits, and nothing it prints kept."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    try:
        done = subprocess.run(["git", "-C", str(folder), "ls-remote", "origin", "HEAD"], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def projects_seen(repo, az):
    """The names of the projects the sign-in sees in repo's organisation, read through the loop's client. Raises
    azure_devops.AzureDevOpsError when they can't be read. The names stay here: only a count is said."""
    found = azure_devops.Client(repo, lambda line: None, az=az).call("projects", query={"$top": 1000}) or {}
    return [p.get("name") for p in found.get("value") or [] if isinstance(p, dict) and p.get("name")]


def az_profile(environ=None):
    """Which az sign-in a command started here reads: the folder AZURE_CONFIG_DIR names, home shown as ~, or the
    default. The loop reads the one its own environment names, so the check is run with the same."""
    environ = os.environ if environ is None else environ
    folder = (environ.get("AZURE_CONFIG_DIR") or "").strip()
    if not folder:
        return "the default az profile"
    home = str(Path.home())
    shown = "~" + folder[len(home):] if folder == home or folder.startswith(home + os.sep) else folder
    return "the az profile in " + shown


def check_azure_devops_loop(root, which=azure_devops.on_path, projects_seen=projects_seen, environ=None):
    """For each project under projects/ whose origin is on Azure Repos (SPEC-011 T021): what the loop would refuse
    at start, from loop.py's own azure_problems(), az signed in, and git reaching origin, each by its exit code
    alone. Then the projects the sign-in sees that company/DATA.md doesn't clear, as a count and never by name,
    since the identity should see the cleared ones alone (SEC-004). az reads the profile AZURE_CONFIG_DIR names
    in this environment, as the loop's does, and the line says which. A project whose loop.json can't be read is
    a line of its own, not a crash."""
    profile = az_profile(environ)
    folders = sorted(f for f in (Path(root) / "projects").glob("*") if (f / ".git").exists())
    import loop  # noqa: E402 (beside this file: one copy of which origin is Azure Repos and what's refused)
    found = [(f, repo) for f, repo in ((f, loop.azure_origin(f)) for f in folders) if repo is not None]
    if not found:
        return ("PASS", "azure-devops loop: no project under projects/ is on Azure Repos", None)
    said, fixes = [], []

    def problem(line, fix):
        said.append(line)
        if fix not in fixes:
            fixes.append(fix)

    unreadable = set()
    for folder, repo in found:
        try:
            problems = loop.azure_problems(root, folder, repo)
        except (OSError, ValueError, AttributeError) as err:  # a file that isn't JSON, or JSON that isn't an object
            unreadable.add(folder)
            problem("projects/{}: its loop.json or the factory's can't be read ({})".format(
                folder.name, type(err).__name__), "Make each loop.json a JSON object, then run this check again.")
            continue
        for why in problems:
            problem("projects/{}: {}".format(folder.name, why),
                    "Clear it in company/DATA.md once the customer approves in writing, and take out what "
                    "Goal 1 doesn't do, as docs/specs/011-azure-devops-connector/ says.")
    az = which("az")
    signed = False
    if not az:
        problem("az isn't installed, so the loop can't sign in", "Install the Azure CLI, then run az login.")
    else:
        try:
            answer = subprocess.run([az, "account", "show"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    stdin=subprocess.DEVNULL, timeout=30)
            signed = answer.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            pass
        if not signed:
            problem("az isn't signed in in {}, so the loop can't sign in".format(profile),
                    "Run az login, with the AZURE_CONFIG_DIR the loop starts with, as an identity that sees only "
                    "the cleared projects.")
    for folder, repo in found:
        if folder in unreadable or loop.load_project_config(root, folder).get("caller") is True:
            continue  # a caller's repo is refused above, and its git runs nothing here
        if not reaches(folder):
            problem("projects/{}: git can't reach origin".format(folder.name),
                    "Sign git in to Azure Repos as the identity az uses, usually through Git Credential Manager.")
    if signed:
        for organisation in dict.fromkeys(repo.organisation for _, repo in found):
            repo = next(r for _, r in found if r.organisation == organisation)
            try:
                seen = projects_seen(repo, az)
            except azure_devops.AzureDevOpsError as err:
                problem("couldn't list the projects the sign-in sees in {}: {}".format(organisation, err),
                        "Run az login, then run this check again.")
                continue
            cleared = guard.ado_cleared(organisation, str(root))
            beyond = sum(1 for name in seen if name.casefold() not in cleared)
            if beyond:
                problem("the sign-in in {} sees {} project{} company/DATA.md doesn't clear in {}".format(
                    profile, beyond, "" if beyond == 1 else "s", organisation),
                    "Have the customer's admin give the identity az signs in as the cleared projects alone.")
    if said:
        return ("WARN", "azure-devops loop: " + "; ".join(said), " ".join(fixes))
    return ("PASS", "azure-devops loop: {} project{} on Azure Repos, each cleared, signed in through {} and "
            "reachable".format(len(found), "" if len(found) == 1 else "s", profile), None)


def jira_client(settings):
    """A client for the site a project's settings name, on the sign-in main() took."""
    import jira  # noqa: E402 (beside this file: the loop's Jira client)
    email, token = jira.credentials()
    return jira.Client(settings["cloud_id"], email, token)


# What an account the loop signs in to Jira as has no use for (SPEC-014 SEC-004), by Jira's own permission keys.
JIRA_NEEDS = (("BROWSE_PROJECTS", "see its issues"), ("EDIT_ISSUES", "change labels"), ("ADD_COMMENTS", "comment"))
JIRA_BEYOND = (("ADMINISTER", "administer the site"), ("ADMINISTER_PROJECTS", "administer the project"),
               ("DELETE_ISSUES", "delete issues"))


def any_on_jira(root):
    """Whether a project under projects/ takes its issues from Jira, so there's a use for a token."""
    import loop  # noqa: E402 (beside this file)
    for folder in (Path(root) / "projects").glob("*"):
        try:
            if (folder / ".git").exists() and loop.load_project_config(root, folder).get("tracker") == "jira":
                return True
        except (OSError, ValueError, AttributeError):  # check_jira_loop() says so
            continue
    return False


def check_jira_loop(root, client=jira_client):
    """For each project under projects/ whose entry sets a tracker (SPEC-014): what the loop would refuse at start,
    from loop.py's own jira_problems(), then the sign-in, and whether its account can do what the loop needs there and
    no more. Asks Jira who it is and what it may do, and reads no issue."""
    import loop  # noqa: E402 (beside this file: one copy of what's refused)
    import jira  # noqa: E402 (beside this file)
    folders = sorted(f for f in (Path(root) / "projects").glob("*") if (f / ".git").exists())
    said, fixes, found = [], [], 0

    def problem(line, fix):
        said.append(line)
        if fix not in fixes:
            fixes.append(fix)

    if loop.top_level_tracker(root):
        problem("tracker or jira is at the top level of the factory's loop.json, where nothing reads it",
                'Move them into the project\'s entry under "projects".')
    for folder in folders:
        try:
            cfg = loop.load_project_config(root, folder)
            if not cfg.get("tracker"):
                continue
            found += 1
            problems = loop.jira_problems(root, folder)
        except (OSError, ValueError, AttributeError) as err:  # a file that isn't JSON, or JSON that isn't an object
            problem("projects/{}: its loop.json or the factory's can't be read ({})".format(
                folder.name, type(err).__name__), "Make each loop.json a JSON object, then run this check again.")
            continue
        for why in problems:
            problem("projects/{}: {}".format(folder.name, why),
                    "HOW-IT-WORKS.md, On a project whose issues are in Jira, has each setting.")
        if problems:
            continue
        key, api = cfg["jira"]["project"], client(cfg["jira"])
        try:
            api.call("myself")
            held = (api.call("permissions", query={"projectKey": key, "permissions": ",".join(
                name for name, _ in JIRA_NEEDS + JIRA_BEYOND)}) or {}).get("permissions") or {}
        except jira.JiraError as err:
            problem("projects/{}: couldn't use the Jira sign-in: {}".format(folder.name, err),
                    "Check cloud_id, the project's key and the API token, which lasts a year at most.")
            continue
        has = {name for name, value in held.items() if isinstance(value, dict) and value.get("havePermission") is True}
        lacks = [does for name, does in JIRA_NEEDS if name not in has]
        beyond = [does for name, does in JIRA_BEYOND if name in has]
        if lacks:
            problem("projects/{}: the Jira account can't {} in {}".format(folder.name, " or ".join(lacks), key),
                    "Have a Jira admin let the account browse the project, edit issues and add comments.")
        if beyond:
            problem("projects/{}: the Jira account can also {}".format(folder.name, " and ".join(beyond)),
                    "Use an account that can only browse the project, edit issues and add comments.")
    if said:
        return ("WARN", "jira loop: " + "; ".join(said), " ".join(fixes))
    if not found:
        return ("PASS", "jira loop: no project under projects/ takes its issues from Jira", None)
    return ("PASS", "jira loop: {} project{} on Jira, each cleared and signed in".format(
        found, "" if found == 1 else "s"), None)


def check_old_names(root, environ=None):
    """The names this repo had before Sanvio Factory, still in use. Nothing reads them now."""
    said, fixes = [], []
    if (Path(root) / old_names.OLD_STATE).exists():
        said.append("both .harness/ and .sanvio/ are here, and only .sanvio/ is read"
                    if (Path(root) / names.STATE).exists() else ".harness/ is still here, and nothing reads it")
        fixes.append("move what you need from .harness/ into .sanvio/, then delete .harness/")
    found = old_names.old_variables(environ)
    if found:
        said.append("{} still set under the old name, which does nothing now".format(", ".join(found)))
        fixes.append("rename it in your shell profile: " + ", ".join(
            names.PREFIX + name[len(old_names.OLD_PREFIX):] for name in found))
    if said:
        fix = "; ".join(fixes)
        return ("WARN", "names: " + "; ".join(said), fix[0].upper() + fix[1:])
    return ("PASS", "names: nothing here uses a name from before Sanvio Factory", None)


# How long `claude plugin list` may take before the check gives up on it. With GH_TIMEOUT it has to leave room
# inside the session-start hook's 30 seconds, or the hook is killed and its setup message is lost.
CLAUDE_TIMEOUT = 10
# A mod this repo ships has its marketplace source here, and its version in that folder's plugin.json.
MOD_SOURCE = "./examples/mods/"
# A plugin or marketplace name that can go into a command to copy as it is.
PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def read_json(path):
    """A JSON file's contents, or None when it's missing or isn't JSON."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def version_tuple(text):
    """1.10.0 as (1, 10, 0), so 1.10.0 is newer than 1.2.0. One that doesn't parse is older than any that does."""
    try:
        return tuple(int(part) for part in str(text).strip().split("."))
    except ValueError:
        return (-1,)


def shown(text):
    """A name or version from a file or from claude, safe to print: no unprintable character, at most 40 long."""
    return marked(str(text))[:40]


def plugin_switches(path, marketplace):
    """({mod name: True or False}, [names that can't go in a command]) for the enabledPlugins entries of a
    settings file that name the marketplace. A name that isn't plain isn't checked, and is said so."""
    data = read_json(path)
    plugins = data.get("enabledPlugins") if isinstance(data, dict) else None
    if not isinstance(plugins, dict):
        return {}, []
    switches, unplain = {}, []
    for key, value in plugins.items():
        name, _, market = str(key).rpartition("@")
        if market != marketplace:
            continue
        if not PLAIN_NAME.fullmatch(name):
            unplain.append(shown(name))
        elif isinstance(value, bool):
            switches[name] = value
    return switches, unplain


def same_folder(path, root):
    try:
        return isinstance(path, str) and Path(path).resolve() == Path(root).resolve()
    except (OSError, RuntimeError):
        return False


def installed_here(entry, plugin_id, root):
    """Whether one `claude plugin list` entry is this plugin, installed for every project or for this checkout."""
    if not isinstance(entry, dict) or entry.get("id") != plugin_id:
        return False
    scope = entry.get("scope")
    if scope == "user":
        return True
    return scope in ("local", "project") and same_folder(entry.get("projectPath"), root)


def listed_plugins(root, which):
    """The entries `claude plugin list --json` prints, or the reason it couldn't be read."""
    claude = which("claude")
    if not claude:
        return None, "claude isn't on PATH"
    try:
        result = subprocess.run([claude, "plugin", "list", "--json"], capture_output=True, text=True,
                                timeout=CLAUDE_TIMEOUT, cwd=str(root), encoding="utf-8")
    except subprocess.TimeoutExpired:
        return None, "claude plugin list took longer than {} seconds".format(CLAUDE_TIMEOUT)
    except OSError:
        return None, "claude couldn't be started"
    if result.returncode != 0:
        return None, "claude plugin list exited {}".format(result.returncode)
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return None, "claude plugin list didn't print JSON"
    if not isinstance(data, list):
        return None, "claude plugin list didn't print a list of plugins"
    return data, None


def check_mods(root, which=shutil.which):
    """Each mod .claude/settings.json turns on is installed for this checkout, on, and no older than the copy
    in examples/mods/. Prints only names and versions from `claude plugin list`, never a path."""
    root = Path(root)
    market = read_json(root / ".claude-plugin" / "marketplace.json")
    marketplace = market.get("name") if isinstance(market, dict) else None
    if not isinstance(marketplace, str) or not PLAIN_NAME.fullmatch(marketplace):
        return ("WARN", "mods: couldn't check, as .claude-plugin/marketplace.json has no plain name",
                "Restore .claude-plugin/marketplace.json from Sanvio Factory.")
    sources = {}
    for plugin in market.get("plugins") or []:
        if isinstance(plugin, dict) and isinstance(plugin.get("name"), str):
            sources[plugin["name"]] = plugin.get("source")
    local, unplain_local = plugin_switches(root / ".claude" / "settings.local.json", marketplace)
    switches, unplain = plugin_switches(root / ".claude" / "settings.json", marketplace)
    unplain = sorted(set(unplain + unplain_local))
    switched_off = sorted(name for name, on in local.items() if on is False)
    wanted = sorted(name for name, on in switches.items() if on and name not in switched_off)
    off_note = "; switched off for you: " + ", ".join(switched_off) if switched_off else ""
    good, missing, disabled, older, uncompared, fixes, by_hand = [], [], [], [], [], [], []
    if unplain:
        by_hand.append("Check enabledPlugins in .claude/settings.json and .claude/settings.local.json by hand.")
    if wanted:
        entries, reason = listed_plugins(root, which)
        if reason:
            return ("WARN", "mods: couldn't check whether the mods are installed and current: " + reason,
                    "Check by hand: claude plugin list")
    for name in wanted:
        plugin_id = "{}@{}".format(name, marketplace)
        found = [entry for entry in entries if installed_here(entry, plugin_id, root)]
        on = [entry for entry in found if entry.get("enabled") is not False]
        if not found:
            missing.append(name)
            fixes.append("claude plugin install {} --scope local".format(plugin_id))
            continue
        if not on:
            disabled.append(name)
            fixes.append("claude plugin enable {}".format(plugin_id))
            continue
        have = max((entry.get("version") for entry in on), key=version_tuple)
        source = sources.get(name)
        if not (isinstance(source, str) and source.startswith(MOD_SOURCE)):
            good.append(name)  # not shipped in examples/mods/, such as Stelliad: installed and on is all there is
            continue
        manifest_path = "examples/mods/{}/.claude-plugin/plugin.json".format(name)
        manifest = read_json(root / manifest_path)
        ours = manifest.get("version") if isinstance(manifest, dict) else None
        if not isinstance(ours, str) or version_tuple(ours) == (-1,):
            uncompared.append(name)
            by_hand.append("Check the version in {}.".format(manifest_path))
        elif version_tuple(have) < version_tuple(ours):
            older.append("{} {} (this repo has {})".format(name, shown(have), shown(ours)))
            fixes.append("claude plugin update {}".format(plugin_id))
        else:
            good.append("{} {}".format(name, shown(have)))
    said = []
    if missing:
        said.append("not installed: " + ", ".join(missing))
    if disabled:
        said.append("installed but turned off: " + ", ".join(disabled))
    if older:
        said.append("older than this repo's: " + ", ".join(older))
    if uncompared:
        said.append("version not compared, as this repo's copy has no version that parses: " + ", ".join(uncompared))
    if unplain:
        said.append("not checked, as the name can't go in a command: " + ", ".join(unplain))
    if not said:
        if not good:
            return ("PASS", "mods: .claude/settings.json turns on no mod from {}{}".format(marketplace, off_note),
                    None)
        return ("PASS", "mods: installed, on and current: {}{}".format(", ".join(good), off_note), None)
    note = []
    if fixes:
        note.append("Run " + "; ".join(fixes) + ", then start a new Claude Code session.")
    return ("WARN", "mods: " + "; ".join(said) + off_note, " ".join(note + by_hand))


def run(root, home=None):
    return [check_python(), check_hook_python(root), check_hooks(root), check_links(root), check_gate(root),
            check_company(root), check_shadowed_skills(root, home), check_security_levels(root),
            check_mcp(root), check_azure_devops(root), check_azure_devops_loop(root), check_jira_loop(root), check_mods(root),
            check_remote(root), check_old_names(root)]


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    if "JIRA_EMAIL" in os.environ or "JIRA_API_TOKEN" in os.environ:
        # Off the environment and stdin before a check starts git or a hook (SPEC-014).
        import jira  # noqa: E402 (beside this file)
        given = "JIRA_EMAIL" in os.environ
        jira.clear_environment()
        pipe = jira.private_stdin() if given else None
        if given and any_on_jira(ROOT):
            jira.read_token(pipe)
        elif pipe is not None:
            os.close(pipe)
    results = run(ROOT)
    for status, line, fix in results:
        print("{} {}".format(status, line))
        if fix:
            print("     {}: {}".format("fix" if status == "FAIL" else "note", fix))
    return 1 if any(status == "FAIL" for status, _, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
