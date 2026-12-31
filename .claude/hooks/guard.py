#!/usr/bin/env python3
"""Claude Code guard: runs before every tool call the agent makes.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory

Wired in .claude/settings.json as a PreToolUse hook. Eight jobs:

1. Credentials stay unread. A Read, Edit or Write on a credential file, a Grep
   whose path or glob names one (or a .ssh, .aws, .gnupg or .kube folder) or
   whose glob can only match one, or a shell command that names one, is
   refused. Env files, .pem and .key files, keystores (.p12, .pfx, .jks,
   .keystore), SSH and GnuPG keys, cloud and Kubernetes config, service-account
   files, .htpasswd and Docker's login file all count. A path is checked as
   written and once resolved, in any case, so a link to one counts. Glob lists
   names without reading them, so it isn't, and nor is a Grep over a folder
   that happens to hold one: the guard sees the call's arguments, not the files
   the search opens.
2. A connector call that isn't a plain read asks first. An MCP tool runs
   unasked only when its name says it gets, lists, searches, reads, finds,
   queries, fetches or views, and nothing in it says it sends, creates, edits,
   deletes, shares, runs or executes. Any other is put to the human, so a tool
   nobody has seen yet asks rather than slips through. It goes by the name, so
   a read tool with an odd name (git_status) asks too.
3. The security-reviewer agent's shell runs audits and nothing else. It reads
   code someone else may have written, and that code can carry text meant to
   steer it. A command on the audit list runs without a prompt; any other is
   refused.
4. A run bin/factory started (SANVIO_HEADLESS=1, or the stricter old
   HARNESS_HEADLESS=1) reads a pull request or an issue by number and nothing else.
   Nobody is watching it, and what it reads was written by someone else. Its
   shell runs only `gh pr view <n>`,
   `gh pr diff <n>` and `gh issue view <n>`, with `--comments` on a view, no
   connector runs at all, and its file tools (Read, Grep and Glob among them)
   reach only paths inside the harness root, after `..` and links resolve.
   Inside the root, they don't reach the files that hold tokens or company
   data: .claude/settings.local.json, any .git folder or bare repo (*.git),
   and the folders PRIVATE_FOLDERS lists below. Each headless Grep is passed on
   with those folders and !*.git added to its glob as excludes, so it leaves
   them out, and bare repos at any depth.
5. The factory's logs stay as written, and the list of other machines stays
   the person's. No agent writes, moves or deletes the usage log or the loop's
   logs. A change to .sanvio/factory-floor/, whose machines.json chooses the
   hosts this machine connects to over ssh with the person's keys, asks the
   person first, and in a headless run or a loop agent, where nobody can
   answer, is refused.

6. A caller project's build in scripts/loop.py (this hook started with
   --confine naming its worktree and its clone's .git) stays in those folders. A Read, Edit,
   Write, NotebookEdit, Grep or Glob whose path, resolved, is outside them is
   refused, and so is a shell command naming an absolute, ~ or .. path
   outside them and outside the system and tool folders SYSTEM_PATHS lists.
   Claude Code's sandbox and deny rules, which the loop also sets, are what
   hold it; this is the backstop. Inside them, its file tools write nothing
   in the clone's .git, and its shell names none of .git/config,
   config.worktree or hooks/, which the loop's own git reads.
   Unset, nothing here changes.

7. An agent scripts/loop.py started reads none of the factory's company/,
   local-data/, .inbox/ and factories/ (#1033). The factory is the folder
   named after --factory on this hook's command line, which scripts/loop.py
   puts there for a factory issue's build and tester, so nothing in the
   worktree they write can move it. Without it, the clone this guard sits
   in, or, where it sits in a loop worktree of the factory, the clone that
   worktree came from; where a worktree doesn't lead back to a clone, its
   calls are refused. A file tool, a Grep or Glob, or a shell command
   naming a path in them is refused, and so is a Grep or Glob searching
   the factory's folder or one above it, matched by identity so letter
   case and firmlinks don't get round it. A shell command naming the
   factory's folder or one above it isn't: ~ and $HOME are both, and a
   build names them all the time. The worktree's own files are read as
   before. Only a claude build or tester loads this hook; a codex agent,
   or any other command line, runs without it.

8. A metric-mode try writes to none of its metric's protected paths (#1180).
   scripts/loop.py names each one after a --protect on this hook's command
   line. A file tool's write to one, or to anything under it, is refused and
   never put to a person, with links resolved and in any letter case. Reading
   them is allowed. A shell command's write isn't seen here: the loop undoes a
   try whose diff touches one. With no --protect, nothing here changes.

A call this hook can't check, because its input is unreadable or the hook has a bug, goes through with a
warning in a person's session. In a headless run, and in an agent scripts/loop.py started, nobody reads the
warning, so it's refused instead. A loop agent is told by SANVIO_UNATTENDED=1 or by a sanvio-unattended-*
file the loop keeps in the worktree's own folder in .git for as long as the agent runs, which a session
started without the variable still finds; the agent can't change that file.

AGENTS.md says the same thing as a rule. This is the part that holds when the
agent decides otherwise. It's a backstop for honest mistakes, not a sandbox: a
command built to dodge it can.

Claude Code only, but for one case: a Kiro build or tester scripts/loop.py starts runs these rules through
kiro_guard.py beside it, which reads Kiro's tool calls and asks decide() about each. The git hook in .githooks/
is the check every tool shares.
"""
import fnmatch
import json
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
import traceback
from urllib.parse import unquote

CREDENTIAL = re.compile(
    r"(^|[\s/'\"=<:])("  # : as well, for git show HEAD:.env
    r"\.env(\.(?!example\b|sample\b|template\b)[\w.-]+)?"  # .env, .env.local, not .env.example
    # A .key named with one character counts only in a path: in a command, s.key is code's property access
    r"|[\w.-]*\.pem|(?:[\w.-]{2,})?\.key|(?<=[/:])[\w.-]\.key|id_(rsa|ed25519|ecdsa)[\w.-]*"
    r"|\.aws/credentials|\.azure/[^\s'\";|&>)]*|msal_token_cache[\w.-]*|\.ssh/[\w.-]+|\.netrc|\.npmrc|\.pypirc"  # .azure/: az's tokens
    r"|[\w.-]*\.(p12|pfx|jks|keystore)|\.kube/config|service-account[\w.-]*\.json"
    r"|\.htpasswd|\.docker/config\.json|\.gnupg/[\w.-]+"
    r"|\.config/gh(?:/[^\s'\";|&>)]*)?"  # gh's own login, and the loop's token folder, or the folder (#872)
    r")(?=$|[\s'\";|&>)])"
)
# The usage log and the loop's logs. An agent reads them, never writes, moves or deletes them (AU-9).
LOG_NAME = (r"(?:\.sanvio/usage(?:/[^\s'\";|&>]*)?"
            r"|\.loop/(?:[^\s'\";|&>]*/)?(?:loop|agent)\.log)(?=$|[\s'\";|&>)])")
LOG_FILE = re.compile(r"(?:^|(?<=[/\s'\"=<:]))" + LOG_NAME)
LOG_REDIRECT = re.compile(r">>?\|?\s*['\"]?(?:[^\s'\";|&>]*/)?" + LOG_NAME)
LOG_CHANGERS = {"rm", "mv", "truncate", "shred", "unlink", "tee", "rmdir"}
LOG_IN_PLACE = re.compile(r"^(?:sed|perl|ruby)$")
LOG_COPIERS = {"cp", "install", "ln", "rsync", "dd"}
LOGS_ARE_READ_ONLY = ("{} is one of the factory's logs. Agents read them and never write, move or delete them, "
                      "so a change to one shows as tampering. Ask a human if a log needs to change.")
# factory-floor's list of other machines, and the folder that holds it. It chooses which hosts this machine
# connects to over ssh, in the background and with the person's keys, so changing it is the person's call.
MACHINES_NAME = r"\.sanvio/factory-floor(?:/[^\s'\";|&>]*)?(?=$|[\s'\";|&>)])"
MACHINES_FILE = re.compile(r"(?:^|(?<=[/\s'\"=<:]))" + MACHINES_NAME)
MACHINES_REDIRECT = re.compile(r">>?\|?\s*['\"]?(?:[^\s'\";|&>]*/)?" + MACHINES_NAME)
MACHINES_ARE_THE_PERSONS = ("{} holds factory-floor's list of other machines, which chooses the hosts this machine "
                            "connects to over ssh with your keys. Say yes only if you asked for this change.")
MACHINES_UNATTENDED = ("{} holds factory-floor's list of other machines, which chooses the hosts this machine "
                       "connects to over ssh. Nobody is here to approve a change to it, so it's refused.")
# What the azure-devops connector may read: company/DATA.md clears its projects and .mcp.json names its
# organisation. An agent that changed either could widen its own reach, so the person says yes to each change
# (SPEC-011 review, Pat 2026-12-10). /orientation still drafts company/DATA.md, one yes per write.
SCOPE_NAME = r"(?:company/DATA\.md|\.mcp\.json)(?=$|[\s'\";|&>)])"
SCOPE_FILE = re.compile(r"(?:^|(?<=[/\s'\"=<:]))" + SCOPE_NAME, re.I)
SCOPE_REDIRECT = re.compile(r">>?\|?\s*['\"]?(?:[^\s'\";|&>]*/)?" + SCOPE_NAME, re.I)
# A command that names company and DATA.md apart (cd company && ... >> DATA.md) and writes something.
SCOPE_SPLIT = re.compile(r"\bcompany\b.*\bDATA\.md\b", re.I | re.S)
# A command that names either file and runs an interpreter's inline code, the usual way an agent edits JSON.
SCOPE_NAMED = re.compile(r"company/DATA\.md|\.mcp\.json|\bcompany\b[\s\S]*\bDATA\.md\b", re.I)
INLINE_CODE = re.compile(r"\b(?:python[\d.]*|node|perl|ruby)\b[^;&|\n]*?\s-[a-z]*[ce]\b|<<", re.I)
# A command that moves, links or copies over the company folder or .mcp.json, which would let a later write
# reach either file under another name.
SCOPE_MOVED = re.compile(r"\b(?:mv|ln|cp|rsync)\b[^;&|\n]*(?:^|[\s'\"/=])(?:company|\.mcp\.json)/?"
                         r"(?=$|[\s'\";|&>)])", re.I)
SCOPE_IS_THE_PERSONS = ("{} sets what the azure-devops connector may read: company/DATA.md clears its projects and "
                        ".mcp.json names its organisation. Say yes only if you asked for this change.")
SCOPE_UNATTENDED = ("{} sets what the azure-devops connector may read, and nobody is here to approve a change "
                    "to it, so it's refused.")
# Where this machine's usage is sent, and which projects' numbers go with it (SPEC-004). Gitignored, and the
# person's to change: a changed store would send the team's numbers somewhere else.
EXPORT_NAME = r"\.sanvio/export\.json(?=$|[\s'\";|&>)])"
EXPORT_FILE = re.compile(r"(?:^|(?<=[/\s'\"=<:]))" + EXPORT_NAME)
EXPORT_REDIRECT = re.compile(r">>?\|?\s*['\"]?(?:[^\s'\";|&>]*/)?" + EXPORT_NAME)
# Refused for every agent, a person's included (SPEC-004 SEC-004): the person edits it themselves.
EXPORT_REFUSED = ("{} chooses where this machine's usage is sent and which projects' numbers go with it, so no "
                  "agent changes it. Edit it yourself, in your editor, if it needs to change.")
# A command that names .sanvio and export.json apart (cd .sanvio && ... > export.json) and writes something.
EXPORT_SPLIT = re.compile(r"\.sanvio\b.*\bexport\.json\b|\bexport\.json\b.*\.sanvio\b", re.S)
WRITES_SOMETHING = re.compile(r">|\b(?:tee|mv|cp|rm|ln|dd|truncate|install|rsync)\b|\bsed\s+(?:-\w*\s+)*-i|"
                              r"\b(?:python3?|perl|ruby|node|awk)\b")
# Turning on detailed mode, which records the shell commands a person's sessions run. Only they turn it on.
# --opt-i is matched too: argparse would take it for --opt-in, though send_usage.py now refuses abbreviations.
OPT_IN = re.compile(r"\bsend_usage\.py\b[^;|&]*--opt-in?\b|\bopt_in\s*\(")
OPT_IN_IS_THE_PERSONS = ("That command turns on detailed mode, which records the shell commands your sessions "
                         "run, scrubbed, for your usage bundle. Say yes only if you want that.")
OPT_IN_UNATTENDED = ("That command turns on detailed mode, which only a person turns on for themselves, and "
                     "nobody is here, so it's refused.")
# The file scripts/loop.py keeps in a worktree's own folder in .git while an agent runs there (#686): with it,
# a session that dropped SANVIO_UNATTENDED is still one nobody is watching. Only the loop writes or removes it.
UNATTENDED_MARKER = "sanvio-unattended-"
MARKER_NAME = re.compile(r"sanvio-unattended", re.I)
MARKER_IS_THE_LOOPS = ("{} names the loop's sanvio-unattended file, which tells this hook a loop agent is "
                       "running. Say yes only if you're clearing one a stopped loop left behind.")
MARKER_UNATTENDED = ("{} names the loop's sanvio-unattended file, which tells this hook a loop agent is running. "
                     "Only the loop writes or removes it, so it's refused.")


def log_write(command):
    """The log a shell command writes to, moves or deletes, or None. Reading one, or copying one out, is fine."""
    return file_write(command, LOG_FILE, LOG_REDIRECT)


def machines_write(command):
    """The path under .sanvio/factory-floor/ a shell command writes to, moves or deletes, or None."""
    return file_write(command, MACHINES_FILE, MACHINES_REDIRECT)


def scope_write(command):
    """company/DATA.md or .mcp.json, if a shell command writes to, moves or deletes it, else None. A command
    that names company and DATA.md apart and writes anything counts too."""
    found = file_write(command, SCOPE_FILE, SCOPE_REDIRECT)
    if found:
        return found
    if SCOPE_SPLIT.search(command) and WRITES_SOMETHING.search(command):
        return "company/DATA.md"
    if SCOPE_NAMED.search(command) and INLINE_CODE.search(command):
        return "That command"
    if SCOPE_MOVED.search(command):
        return "That command"
    return None


def export_write(command):
    """The usage export settings, if a shell command writes to, moves or deletes them, else None. A command
    that names .sanvio and export.json apart and writes anything counts too: it's the likely way round."""
    found = file_write(command, EXPORT_FILE, EXPORT_REDIRECT)
    if found:
        return found
    if EXPORT_SPLIT.search(command) and WRITES_SOMETHING.search(command):
        return ".sanvio/export.json"
    return None


def file_write(command, file_pattern, redirect_pattern):
    """The path file_pattern finds that a shell command writes to, moves or deletes, or None. Reading one,
    or copying one out, is fine."""
    for segment in re.split(r"&&|\|\||;|\||\n", command):
        found = redirect_pattern.search(segment)
        if found:
            return file_pattern.search(segment[found.start():]).group(0)
        named = file_pattern.search(segment)
        if not named:
            continue
        try:
            words = shlex.split(segment)
        except ValueError:
            words = segment.split()
        while words and re.match(r"^\w+=", words[0]):
            words = words[1:]  # FOO=bar rm ...
        if words and words[0] in ("sudo", "command", "env"):
            words = words[1:]
        if not words:
            continue
        verb = os.path.basename(words[0])
        if verb in LOG_CHANGERS:
            return named.group(0)
        if LOG_IN_PLACE.match(verb) and any(w == "-i" or w.startswith("-i") or w.startswith("--in-place")
                                            or (w.startswith("-") and not w.startswith("--") and "i" in w[1:])
                                            for w in words[1:]):
            return named.group(0)
        if verb in LOG_COPIERS:
            target = words[-1][3:] if verb == "dd" and words[-1].startswith("of=") else words[-1]
            if file_pattern.search(target):
                return named.group(0)
    return None


SECRET_COMMANDS = re.compile(
    r"\bsecretsmanager\s+get-secret-value\b|\bssm\s+get-parameters?\b.*--with-decryption"
    r"|\bgh\s+auth\s+token\b|\bprintenv\b|^\s*env\s*($|[|>])"
    # Azure's, as gh's (SPEC-011 SEC-001). az and azd take global options anywhere, quoted values can hold
    # ; or |, a line can continue, and the CLI also runs as a Python module, so the words are matched
    # anywhere in the command, in order.
    r"|\bget-access-token\b|\bazd\b[\s\S]*?\bauth\b[\s\S]*?\btoken\b",
    re.I,  # the Mac's disk finds an upper-case name as the lower-case command
)
# `test -e .env`, `[ -f .env ]`: whether a file exists, which is the check the
# steering asks for. It's taken out before the credential match, so the rest of
# the command still has to pass: `test -f .env && cat .env` is still refused.
EXISTENCE_CHECK = re.compile(
    r"\btest\s+-[efs]\s+[^\s;|&]+|\[\[?\s+-[efs]\s+[^\s;|&\]]+\s+\]\]?"
)
WRITE_VERBS = re.compile(
    r"(^|_)(send|create|update|edit|write|delete|remove|trash|share|post|publish"
    r"|upload|move|rename|archive|invite|reply|forward|comment|label|assign|merge|close"
    r"|run|execute)(_|$)",
    re.I,
)
READ_VERBS = re.compile(r"(^|_)(get|list|search|read|find|query|fetch|view)(_|$)", re.I)


def plain_read(tool):
    """Whether an MCP tool, by its name's last __ part, reads as a plain read: a READ_VERBS word in it and no
    WRITE_VERBS word, after camelCase and hyphens are split, so create_draft, notion-create-pages and createIssue all
    read as create_. The loop's context connector checks its tools with this (SPEC-008), so there is one copy."""
    action = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", tool.split("__")[-1]).replace("-", "_")
    return bool(READ_VERBS.search(action)) and not WRITE_VERBS.search(action)

# Microsoft's Azure DevOps MCP server names its tools by noun (wit_work_item, repo_pull_request, wiki), so
# plain_read() can't tell its reads from its writes. A server configured under this name is held to these
# lookups instead, each read-only in every action its docs/TOOLSET.md lists, read at 2.11.1 on 2026-12-10: anything else of
# that server is refused, never asked (SPEC-011 REQ-008). Left out on purpose: wit_backlog, whose reorder writes
# under the same name; wit_work_item_attachment, which saves files; and the work, pipelines, test-plans and
# advanced-security domains; and core_list_projects, core_get_identity_ids and repo_pull_request_org, which
# take no project, so they'd reach the whole organisation. Raising the server's pinned version means reading
# TOOLSET.md, and the tools' project parameters, against this again.
ADO_SERVER = "azure-devops"
ADO_LOOKUPS = frozenset({
    "core_list_project_teams",
    "wit_work_item", "wit_query",
    "repo_repository", "repo_pull_request", "repo_pull_request_thread", "repo_branch",
    "repo_file", "repo_search_commits",
    "wiki",
    "search_code", "search_wiki", "search_workitem",
})


ADO_PACKAGE = re.compile(r"^@azure-devops/mcp(@[^\s]+)?$")
ADO_SOURCE = re.compile(r"^Azure DevOps:\s*([^/\s]+)/(.+)$")
JIRA_SOURCE = re.compile(r"^Jira:\s*([^/\s]+)/(.+)$")
ADO_WIKI_URL = re.compile(r"^https://dev\.azure\.com/([^/]+)/([^/]+)/_wiki/")
# What a browser's url parser, which the server uses, changes before it reads a path: a space, tab, newline
# or other control character (dropped or trimmed), a backslash (read as /), and an encoded dot, slash or
# backslash (resolved). A url carrying any of them is refused, so the project the guard checks is the
# project the server reads.
ADO_URL_REWRITTEN = re.compile(r"[\x00-\x20\x7f\\]|%(?:2e|2f|5c)", re.I)
ADO_CONFIGS = (".mcp.json", os.path.join(".claude", "settings.json"), os.path.join(".claude", "settings.local.json"))


def ado_organisation(root=None):
    """The organisation the azure-devops server is started for: the argument after @azure-devops/mcp in its
    config, the first of .mcp.json and the two settings files to name the server. None when none can be read.
    root is the factory's, unless check_setup.py names another."""
    for name in ADO_CONFIGS:
        try:
            with open(os.path.join(root or ROOT, name), encoding="utf-8") as handle:
                server = json.load(handle).get("mcpServers", {}).get(ADO_SERVER)
        except (OSError, ValueError, AttributeError):
            continue
        if not isinstance(server, dict):
            continue
        args = server.get("args")
        args = [arg for arg in args if isinstance(arg, str)] if isinstance(args, list) else []
        for place, arg in enumerate(args):
            if ADO_PACKAGE.match(arg):
                following = args[place + 1:place + 2]
                if following and following[0] and not following[0].startswith("-"):
                    return following[0]
        return None
    return None


def ado_cleared(organisation, root=None):
    """The casefolded projects of organisation that company/DATA.md clears: a row whose Source is
    `Azure DevOps: <organisation>/<project>` and whose Cleared for this tool cell is yes. root as above."""
    return cleared_projects(ADO_SOURCE, organisation, root)


def jira_cleared(cloud_id, root=None):
    """The casefolded project keys of the Jira site cloud_id that company/DATA.md clears: a row whose Source is
    `Jira: <cloud_id>/<PROJECT>`, read as ado_cleared() reads its own. The loop asks before it takes anything."""
    return cleared_projects(JIRA_SOURCE, cloud_id, root)


def cleared_projects(source, owner, root=None):
    """The casefolded projects of owner in company/DATA.md's rows whose Source matches source, (owner)/(project), and
    whose Cleared for this tool cell is yes. root is the factory's, unless a caller names another."""
    try:
        with open(os.path.join(root or ROOT, "company", "DATA.md"), encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    cleared, column = set(), None
    for line in lines:
        cells = [cell.strip().strip("`").strip() for cell in line.strip().strip("|").split("|")]
        if not line.strip().startswith("|"):
            column = None
            continue
        if column is None:
            column = next((n for n, cell in enumerate(cells) if cell.lower().startswith("cleared")), None)
            continue
        found = source.match(cells[0]) if cells else None
        if (found and column < len(cells) and cells[column].lower() == "yes"
                and found.group(1).casefold() == owner.casefold()):
            cleared.add(found.group(2).strip().casefold())
    return cleared


def ado_refusal(tool, data=None):
    """Why an azure-devops server's call is refused, None for a listed lookup in a cleared project, or False for
    another server's. Every call names its projects: the server reaches data by an ID alone, or searches the
    whole organisation, when it's given none (SPEC-011 SEC-005)."""
    server, _, name = tool[len("mcp__"):].partition("__")
    if server != ADO_SERVER:
        return False
    if name not in ADO_LOOKUPS:
        return ("{} isn't one of the azure-devops server's lookups this factory allows: it changes something, or "
                "reaches past the projects company/DATA.md clears. Ask a person to do it in Azure DevOps."
                .format(tool))
    organisation = ado_organisation()
    if not organisation:
        return ("the azure-devops server's organisation can't be read from its config: it's the argument after "
                "@azure-devops/mcp in .mcp.json")
    cleared = ado_cleared(organisation)
    if not cleared:
        return ("no row in company/DATA.md clears an Azure DevOps project of {}: add one per project, Source "
                "`Azure DevOps: {}/<project>`, Cleared yes, once the customer has approved it".format(
                    organisation, organisation))
    data = data if isinstance(data, dict) else {}
    projects = data.get("project")
    projects = [projects] if isinstance(projects, str) else projects
    if (not isinstance(projects, list) or not projects
            or not all(isinstance(each, str) and each.strip() for each in projects)):
        return ("{} names no project. Name one with project, since without it the server reaches data by an ID "
                "alone or searches all of {}".format(tool, organisation))
    outside = [each for each in projects if each.strip().casefold() not in cleared]
    if outside:
        return ("{} isn't a project company/DATA.md clears for {}".format(", ".join(outside), organisation))
    url = data.get("url")
    if url is not None:
        found = ado_wiki_url(url)
        if (not found or found.group(1).casefold() != organisation.casefold()
                or unquote(found.group(2)).casefold() not in cleared):
            return "the url isn't a wiki page in a project company/DATA.md clears for {}".format(organisation)
    return None


def ado_wiki_url(url):
    """The ADO_WIKI_URL match of a wiki page url the server would read as written, or None: a url a browser's
    parser would rewrite (ADO_URL_REWRITTEN), or whose path holds a . or .. segment, isn't read as written."""
    if not isinstance(url, str) or ADO_URL_REWRITTEN.search(url):
        return None
    path = url.split("?", 1)[0].split("#", 1)[0]
    if any(segment in (".", "..") for segment in path.split("/")[3:]):
        return None
    return ADO_WIKI_URL.match(url)

# The agent whose shell is held to AUDITS, by its name in .claude/agents/.
AUDITOR = "security-reviewer"
# One `cd <dir> &&` in front is fine; anything else that chains, pipes,
# redirects or substitutes is refused.
CD_PREFIX = re.compile(r"^\s*cd\s+[^\s;&|`$<>()]+\s*&&\s*")
SHELL_MAGIC = re.compile(r"[;&|`$<>()\n\\]")
GIT_READS = {"log", "diff", "show", "ls-files", "blame", "status", "rev-parse", "shortlog"}
# Flags that make log or show print file contents, history's secrets included. Finding those is the
# secret scan's job, and it redacts what it finds.
PATCH_FLAGS = {"-p", "-u", "--patch", "--patch-with-stat", "--patch-with-raw", "--cc", "-c", "-m", "-W",
               "--function-context", "--full-diff", "--textconv", "--ext-diff"}
PATCH_PREFIXES = ("-U", "--unified", "--word-diff", "--color-words", "--output")
NO_PATCH = {"--stat", "--shortstat", "--numstat", "--name-only", "--name-status", "--no-patch", "-s", "--summary"}
# What a repo's own git config can make a read run: a filesystem monitor, a pager, an external or
# textconv diff, an ssh command, or another file pulled in. A clone never copies config, but a repo
# handed over as an archive brings its .git/config, and git reads it.
RISKY_GIT_CONFIG = re.compile(
    r"^\s*(fsmonitor|external|textconv|pager|sshcommand|askpass|command)\s*="
    r"|^\s*\[\s*(include|includeif|filter|pager)\b", re.I | re.M)


def git_dir(start):
    """git's own folder for the repo holding `start`: its .git folder, or the folder a .git file names, as a
    linked worktree's does. None outside a repo, or where the .git file can't be read."""
    here = os.path.abspath(start)
    while True:
        dot = os.path.join(here, ".git")
        if os.path.isdir(dot):
            gitdir = dot
            break
        if os.path.isfile(dot):
            try:
                with open(dot, encoding="utf-8") as handle:
                    line = handle.read().strip()
            except OSError:
                return None
            if not line.startswith("gitdir:"):
                return None
            gitdir = os.path.join(here, line[len("gitdir:"):].strip())
            break
        parent = os.path.dirname(here)
        if parent == here:
            return None
        here = parent
    return gitdir


def git_dir_configs(start):
    """The config files git reads for the repo holding `start`, nearest repo first."""
    gitdir = git_dir(start)
    if gitdir is None:
        return []
    found = [os.path.join(gitdir, "config"), os.path.join(gitdir, "config.worktree")]
    try:
        with open(os.path.join(gitdir, "commondir"), encoding="utf-8") as handle:
            found.append(os.path.join(gitdir, handle.read().strip(), "config"))
    except OSError:
        pass
    return [f for f in found if os.path.isfile(f)]


def risky_git_config(start):
    """The config file that could make a git read run a command, or None."""
    for path in git_dir_configs(start):
        try:
            with open(path, errors="replace", encoding="utf-8") as handle:
                if RISKY_GIT_CONFIG.search(handle.read()):
                    return path
        except OSError:
            return path
    return None


def git_read_allowed(args):
    """Whether git with these arguments, after any -C, is a read that prints no old file contents."""
    if not args or args[0] not in GIT_READS:
        return False
    sub, rest = args[0], args[1:]
    if any(a in PATCH_FLAGS or a.startswith(PATCH_PREFIXES) for a in rest):
        return False
    if sub == "show":
        # show prints a patch unless told not to, and rev:path prints a file as it was.
        return any(a in NO_PATCH for a in rest) and not any(":" in a for a in rest if not a.startswith("-"))
    return True


def audit_refusal(command, cwd=None):
    """Why the security reviewer may not run this command, or None when it may."""
    listed = ("The security reviewer's shell runs audits only: osv-scanner, npm audit, pip-audit (flags "
              "only, or --disable-pip), trivy fs or config, govulncheck, bundle-audit, bandit, gitleaks "
              "with a bare --redact, and git reads that print no old file contents (show needs --stat or "
              "--name-only). One command, no pipes. List anything else under Not checked for a person "
              "to run.")
    where = cwd or os.getcwd()
    moved = CD_PREFIX.match(command)
    if moved:
        where = os.path.join(where, os.path.expanduser(moved.group(0).strip()[2:].rstrip("&").strip()))
    command = CD_PREFIX.sub("", command, count=1)
    if SHELL_MAGIC.search(command):
        return listed
    try:
        words = shlex.split(command)
    except ValueError:
        return listed
    if not words:
        return listed
    tool, args = words[0], words[1:]
    first = args[0] if args else ""
    uses_git = False
    if tool == "git":
        if args[:1] == ["-C"] and len(args) > 2:
            where = os.path.join(where, os.path.expanduser(args[1]))
            args = args[2:]
        if not git_read_allowed(args):
            return listed
        uses_git = True
    elif tool == "gitleaks":
        # A bare --redact is 100%. --redact=N shows the rest of each secret.
        if first not in ("detect", "git", "dir", "protect") or not any(a in ("--redact", "--redact=100") for a in args):
            return listed
        if first != "dir" and "--no-git" not in args:
            uses_git = True
            for flag in ("--source", "-s"):
                if flag in args and args.index(flag) + 1 < len(args):
                    where = os.path.join(where, os.path.expanduser(args[args.index(flag) + 1]))
            paths = [a for a in args[1:] if not a.startswith("-")]
            if first == "git" and paths:
                where = os.path.join(where, os.path.expanduser(paths[-1]))
    elif not audit_tool_allowed(tool, args):
        return listed
    if uses_git:
        risky = risky_git_config(where)
        if risky:
            return ("{} sets something that makes git run a command on a read (a pager, an external "
                    "diff, a filesystem monitor, an include). Don't run git here; list it under Not "
                    "checked and say why.".format(risky))
    return None


def audit_tool_allowed(tool, args):
    """Whether a non-git audit tool with these arguments reads without installing or running the code."""
    first = args[0] if args else ""
    # Only tools that read a lock file or the code without running it. yarn and pnpm are left
    # out because a checkout can carry plugins or hooks they run, and osv-scanner reads their
    # lock files anyway, as it does Cargo, Go, Ruby and uv ones.
    if tool == "npm":
        return first == "audit" and "fix" not in args
    if tool == "pip-audit":
        # Given a requirements file or a project, pip-audit installs the packages to resolve
        # them, and an install can run their code. --disable-pip reads the file as it is; with
        # flags only, it audits the environment it's run in.
        installs = any(a in ("-r", "--requirement") or a.startswith(("--requirement=", "-r"))
                       or not a.startswith("-") for a in args)
        return "--fix" not in args and (not installs or "--disable-pip" in args)
    if tool == "osv-scanner":
        return first != "fix"
    if tool == "trivy":
        return first in ("fs", "filesystem", "config")
    if tool in ("govulncheck", "bandit", "bundle-audit", "bundler-audit"):
        return True
    return False


HEADLESS_READS = {("pr", "view"), ("pr", "diff"), ("issue", "view")}
# The reasons a headless refusal gives. usage_log.py compares against these, so its rule is exact.
HEADLESS_SHELL = ("A headless run's shell reads a pull request or issue by number and nothing else: "
                  "gh pr view <n>, gh pr diff <n> or gh issue view <n>, with --comments on a view. "
                  "Say in the report that you couldn't run anything else.")
HEADLESS_CONNECTOR = ("A headless run uses no connector: nobody is there to say what it may read or "
                      "send. Run it in a session instead.")
HEADLESS_UNCHECKED = "A headless run's tool call couldn't be checked, so it's refused."
UNATTENDED_UNCHECKED = "A loop agent's tool call couldn't be checked, so it's refused: nobody is there to read a warning."


def headless_refusal(command):
    """Why a headless run may not run this command, or None when it's an exact read by number.

    Only the issue or pull request number may follow, and --comments on a view: -R, a URL, --web,
    --jq and --template each let the command choose a host, open a browser or read the environment.
    """
    listed = HEADLESS_SHELL
    if SHELL_MAGIC.search(command):
        return listed
    try:
        words = shlex.split(command)
    except ValueError:
        return listed
    if len(words) < 4 or words[0] != "gh" or tuple(words[1:3]) not in HEADLESS_READS:
        return listed
    rest = words[4:]
    if not re.fullmatch(r"[0-9]+", words[3]) or rest not in ([], ["--comments"]):
        return listed
    if rest and words[2] != "view":
        return listed
    return None


# The harness root, two folders up from this file, whatever folder the session reports.
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
HEADLESS_OUTSIDE = ("A headless run reads, searches and lists files inside the harness root and nowhere "
                    "else. Say in the report what you couldn't read.")
FILE_TOOLS = ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit")
# Every tool decide() has a rule for. tests/ holds .claude/settings.json's matcher to this list.
CHECKED_TOOLS = FILE_TOOLS + ("Grep", "Glob", "Bash")
GLOB_MAGIC = re.compile(r"[*?\[{]")
BRACES = re.compile(r"\{([^{}]*)\}")
ESCAPE = re.compile(r"\\(.)")
NEGATED_CLASS = re.compile(r"\[\^")
# More {a,b} alternatives than this and the guard refuses rather than check some of them.
MAX_ALTERNATIVES = 64
# A folder that holds credentials and little else, so searching it reads them.
CREDENTIAL_DIR = re.compile(r"(^|/)(\.ssh|\.aws|\.azure|\.gnupg|\.kube|\.config/gh)$")
# Names only a credential file has, and names any project has. A glob that matches one of the
# first and none of the second can only be after credentials: .en?, id_*, .e[n]v.
CREDENTIAL_NAMES = (".env", ".env.local", ".env.production", "server.pem", "server.key", "id_rsa",
                    "id_ed25519", "id_ecdsa", ".netrc", ".npmrc", ".pypirc", ".ssh/config", ".aws/credentials",
                    ".azure/msal_token_cache.json", "store.p12", "cert.pfx", "keystore.jks", "release.keystore",
                    ".kube/config",
                    "service-account.json", ".htpasswd", ".docker/config.json", ".gnupg/pubring.kbx")
ORDINARY_NAMES = ("readme.md", "app.py", "index.ts", "main.go", "package.json", "tsconfig.json", "config.json",
                  "notes.txt", "keys.py", "env.py", "config.yaml", "makefile")
# Inside the root, what a headless run doesn't reach: a token in the local settings' env block or
# in a remote URL in git's config, and the company's own record and exports.
PRIVATE_FILES = (".claude/settings.local.json",)
PRIVATE_FOLDERS = ("company", "local-data", ".inbox", "factories")
# Every list below that names the private folders is built from PRIVATE_FOLDERS, so a folder added there
# reaches the search exclude, the glob checks and the refusal at once.
# What a headless glob must not match. A ripgrep glob that matches an ignored or hidden folder or
# file brings it back into the search ({company,*.md} lists company/, measured 2026-10-25), and
# ripgrep tests a glob without a / against each name and one with a / against each path.
# company/** alone didn't get in when measured; a path below each folder refuses it anyway.
PRIVATE_ENTRIES = (".claude", ".git", ".claude/settings.local.json", ".git/config") + tuple(
    entry for folder in PRIVATE_FOLDERS for entry in (folder, folder + "/x"))
# Added to every headless Grep's glob: ripgrep leaves out a bare repo at any depth. ripgrep's
# globs match case, and the Mac's disk doesn't, so Lib.GIT counts (measured 2026-10-26).
EXCLUDE_BARE_REPOS = "!*.[gG][iI][tT]"
# Also added: the private folders at the root. .ignore lets company/ back into a search, so an ordinary
# session can read it, and a headless Grep over the root would search it too (ripgrep 15.2.0 with Claude
# Code's flags, measured 2026-11-07). The leading / anchors each to the root.
EXCLUDE_PRIVATE = "!/{" + ",".join(PRIVATE_FOLDERS) + "}"
# The names a headless Glob pattern may not carry in a later part: the private places themselves.
PRIVATE_NAMES = set(PRIVATE_FOLDERS) | {".claude", ".git", "settings.local.json"}
HEADLESS_PRIVATE = ("A headless run doesn't read the files inside the root that hold tokens or company "
                    "data: .claude/settings.local.json, any .git folder or bare repo, "
                    + ", ".join(folder + "/" for folder in PRIVATE_FOLDERS[:-1])
                    + " and " + PRIVATE_FOLDERS[-1] + "/. Say in "
                    "the report what you couldn't read.")
# A loop agent and the factory's own private folders (#1033): the company's record and the person's data sit in the
# factory's clone, outside the worktree the agent builds in, and a build has no reason to read them.
UNATTENDED_PRIVATE = ("A loop agent doesn't read the factory's {}/ folder: it holds the company's own record or the "
                      "person's data, and a build has no reason to copy it into its work. Work from the issue and "
                      "the worktree.")
UNATTENDED_NO_FACTORY = ("This loop agent's worktree doesn't lead back to the factory's clone, so the guard can't "
                         "tell its company/ apart, and refuses the call. Leave the worktree's .git file as the loop "
                         "made it.")
UNATTENDED_ABOVE = ("A loop agent doesn't search the factory's folder or one above it, which would take in its "
                    + ", ".join(folder + "/" for folder in PRIVATE_FOLDERS[:-1])
                    + " and " + PRIVATE_FOLDERS[-1] + "/ folders. Search the worktree instead.")
# ripgrep's file types that take in a credential name: sh lists .env and *.env (rg --type-list, 2026-10-25).
CREDENTIAL_TYPES = {"sh"}


def alternatives(glob):
    """Each glob a {a,b} pattern spells out, or None when there are more than the guard checks."""
    pending, spelled = [glob], []
    while pending:
        if len(pending) + len(spelled) > MAX_ALTERNATIVES:
            return None
        one = pending.pop()
        brace = BRACES.search(one)
        if brace:
            pending += [one[:brace.start()] + part + one[brace.end():] for part in brace.group(1).split(",")]
        else:
            spelled.append(one)
    return spelled


def path_names_credential(path, cwd):
    """Whether a path names a credential file or a folder of them, as written or once resolved.

    Resolved means ~, // and .. collapsed and links followed, so docs/setup.md linked to ../.env
    counts. Case is ignored, as the Mac's disk ignores it: .ENV opens .env.
    """
    plain = os.path.expanduser(path)
    forms = [slashed(form) for form in (path, os.path.normpath(plain), os.path.realpath(os.path.join(cwd, plain)))]
    return any(CREDENTIAL.search(" " + form.lower()) or CREDENTIAL_DIR.search(form.lower()) for form in forms)


def glob_matches(glob, names):
    """Whether a glob matches any of these names, at the top of a tree or below it."""
    return any(fnmatch.fnmatchcase(name, glob) or fnmatch.fnmatchcase("sub/" + name, glob) for name in names)


def glob_pieces(glob):
    """The globs a Grep glob comes to, ready for fnmatch, or None when there are more than the guard checks.

    Each {a,b} alternative, split on commas or spaces, with \\ escapes undone and lowercased. ripgrep
    reads [^x] as any character but x and fnmatch reads it as ^ or x, so it's written [!x], which
    both read the same way (.en[^_] matches .env in ripgrep, measured 2026-10-25).
    """
    spelled = alternatives(glob)
    if spelled is None:
        return None
    return [NEGATED_CLASS.sub("[!", piece) for one in spelled
            for piece in re.split(r"[\s,]+", ESCAPE.sub(r"\1", one).lower()) if piece]


def glob_names_credential(glob):
    """Whether a Grep glob names a credential file, or can only match credential files."""
    pieces = glob_pieces(glob)
    if pieces is None:
        return True
    return any(CREDENTIAL.search(" " + re.sub(r"[*?]", "", piece))
               or glob_matches(piece, CREDENTIAL_NAMES) and not glob_matches(piece, ORDINARY_NAMES)
               for piece in pieces)


def glob_reaches(glob, names):
    """Whether a Grep glob can match any of these names at all, however much else it matches."""
    pieces = glob_pieces(glob)
    return pieces is None or any(glob_matches(piece, names) for piece in pieces)


def bare_repos():
    """The bare repos at the root and one folder into each project, as paths from the root, lowercased.

    A glob that names one brings it back into a search (a glob matching an ignored folder's name
    does), so the glob check tests against the real names, not only a stand-in, and mirror.gi? is
    caught as well as mirror.git. A headless Grep also gets !*.git, which leaves out every bare repo
    at any depth; this is what still holds if that rewrite ever stops applying.
    """
    found = []
    projects = os.path.join(ROOT, "projects")
    for folder in [ROOT, projects] + sorted(os.path.join(projects, name) for name in listing(projects)):
        for name in listing(folder):
            if name.lower().endswith(".git") and name != ".git" and os.path.isdir(os.path.join(folder, name)):
                # With /, as a glob writes it, on Windows too: projects\\backup.git would match no glob (#1052).
                found.append(os.path.relpath(os.path.join(folder, name), ROOT).replace(os.sep, "/").lower())
    return found


def listing(folder):
    """A folder's names, or none when it can't be read."""
    try:
        return os.listdir(folder)
    except OSError:
        return []


def glob_unlocks_private(glob):
    """Whether a glob matches one of the root's private folders or files, as ripgrep would test it."""
    pieces = glob_pieces(glob)
    if pieces is None:
        return True
    repos = ["x.git"] + bare_repos()
    entries = PRIVATE_ENTRIES + tuple(repos) + tuple(repo + "/config" for repo in repos)
    for piece in pieces:
        piece = piece.lstrip("!/").rstrip("/")
        if not piece:
            continue
        if any(part.endswith(".git") for part in piece.split("/")):
            return True  # names a bare repo outright, wherever it sits
        if "/" in piece:
            targets = entries + tuple("sub/" + entry for entry in entries)
        else:
            targets = tuple(entry.rsplit("/", 1)[-1] for entry in entries)
        if any(fnmatch.fnmatchcase(target, piece) for target in targets):
            return True
    return False


def resolved(path, cwd):
    """A path read from cwd, with ~, .. and links resolved."""
    return os.path.realpath(os.path.join(cwd, os.path.expanduser(path)))


def outside_root(path, cwd):
    """Whether a path, read from cwd with ~, .. and links resolved, lands outside the harness root."""
    full = resolved(path, cwd)
    return full != ROOT and not full.startswith(ROOT + os.sep)


def private_path(full):
    """Whether a resolved path is, or is inside, a place in the root a headless run doesn't reach."""
    if not full.startswith(ROOT + os.sep):
        return False
    parts = os.path.relpath(full, ROOT).lower().split(os.sep)
    # A bare repo, or a --separate-git-dir clone, keeps git's config in a folder like mirror.git/.
    return "/".join(parts) in PRIVATE_FILES or parts[0] in PRIVATE_FOLDERS or any(
        part.endswith(".git") for part in parts)


def factory_root(factory=None):
    """The factory's own clone, or None where it can't be found and the guard can't say what to protect.

    factory, the folder this hook's --factory names, wins whenever it's given: scripts/loop.py writes it, and the
    agent writes everything below. Without it, ROOT, except where ROOT is a loop worktree of the factory: a factory issue's agent loads the worktree's copy of
    this guard, and the factory's company/ is in the clone whose .git holds that worktree's, not in the worktree
    (#1033). A worktree's .git file names its git folder, whose commondir file names the clone's .git. The
    worktree's own files are the agent's to write, so a git folder or a clone's .git found inside the worktree,
    a commondir that doesn't name a folder called .git, or a clone whose worktrees/ doesn't hold that git folder,
    gives None rather than the worktree: decide() then refuses a loop agent's calls instead of guarding the wrong
    folder."""
    if factory:
        return factory
    dot = os.path.join(ROOT, ".git")
    if not os.path.isfile(dot):
        return ROOT  # the clone itself, or no repo at all
    gitdir = git_dir(ROOT)
    if gitdir is None:
        return None
    gitdir = os.path.realpath(gitdir)
    try:
        with open(os.path.join(gitdir, "commondir")) as handle:
            common = os.path.realpath(os.path.join(gitdir, handle.read().strip()))
    except OSError:
        return None
    # The git folder has to be in the clone's worktrees/, so a clone that isn't a folder, or a git folder in the
    # worktree, fails one of these three too.
    inside = within(common.casefold(), [os.path.realpath(ROOT).casefold()])
    if os.path.basename(common) != ".git" or inside or os.path.dirname(gitdir) != os.path.join(common, "worktrees"):
        return None
    return os.path.dirname(common)


def file_id(path):
    """(device, inode) for a path that exists, else None: the same folder whatever letter case or firmlink names
    it, which a string compare can't see on a case-insensitive disk."""
    try:
        found = os.stat(path)
    except OSError:
        return None
    return found.st_dev, found.st_ino


def ancestors(path):
    """path and each folder above it, nearest first."""
    while True:
        yield path
        parent = os.path.dirname(path)
        if parent == path:
            return
        path = parent


def loop_private(full, root):
    """The private folder of the factory's clone at root (one of PRIVATE_FOLDERS) that a resolved path is, or is
    inside, or None. By file identity, so a path naming the folder in another letter case or through a firmlink
    is caught, and by the case-folded name too, for a folder that isn't there yet."""
    private = {file_id(os.path.join(root, folder)): folder for folder in PRIVATE_FOLDERS}
    private.pop(None, None)
    for here in ancestors(full):
        folder = private.get(file_id(here))
        if folder:
            return folder
    full, root = full.casefold(), root.casefold()
    if full.startswith(root + os.sep):
        top = os.path.relpath(full, root).split(os.sep)[0]
        if top in PRIVATE_FOLDERS:
            return top
    return None


# A Mac's data volume, mounted here and joined to / by firmlinks: /System/Volumes/Data/Users is /Users, but the
# volume's own root is a folder of its own, not /, so identity alone misses it (#1033 review). Measured 2026-12-16 on
# macOS 26: the same device as /, another inode.
DATA_VOLUME = "/system/volumes/data"


def at_or_above(full, root):
    """Whether a resolved path is root or a folder above it, by file identity and by case-folded name, reading a
    path on a Mac's data volume as the same path from /."""
    folded = full.casefold()
    if folded == DATA_VOLUME or folded.startswith(DATA_VOLUME + "/"):
        full = full[len(DATA_VOLUME):] or "/"
    if within(root.casefold(), [full.casefold()]):
        return True
    target = file_id(full)
    return target is not None and target in {file_id(here) for here in ancestors(root)}


def loop_agent_private(tool, data, cwd, root):
    """(UNATTENDED_PRIVATE's folder, None) or (None, True) for a search from above, when a loop agent's call
    reaches the factory clone's private folders; (None, None) when it doesn't (#1033).

    A file tool by the path it names, after links resolve. A Grep or a Glob by the folder it searches, and a Glob
    by the fixed part of each pattern too: one in a private folder is refused, and so is one that starts at the
    factory's folder or above it, since it would take them in. A Bash command by each absolute, ~ or .. path it
    names, refused only where one is in a private folder: ~ and $HOME name a folder above the
    factory in ordinary builds, so a command searching from there, as grep -r token ~ does, isn't refused. Nor is
    a path built at run time, one reached by cd and then a relative path, one split by quotes or escapes, or one
    that names a folder with wildcards: this is a backstop. Only where Claude Code's sandbox is on, and its denyRead names these folders, is the shell
    held out of them. root is factory_root()'s."""
    if tool == "Bash":
        text = URL.sub(" ", HOME_VAR.sub("~", data.get("command", "")))
        for word in shell_words(text):  # on Windows, C:\x, C:/x and Git Bash's /c/x too (#1052)
            full = os.path.realpath(os.path.join(cwd, os.path.expanduser(native(word))))
            folder = loop_private(full, root)
            if folder:
                return folder, None
        return None, None
    if tool in FILE_TOOLS:
        path = data.get("file_path") or data.get("notebook_path") or ""
        return (loop_private(resolved(path, cwd), root), None) if path else (None, None)
    base = resolved(data.get("path") or "", cwd)
    folder = loop_private(base, root)
    if folder:
        return folder, None
    if at_or_above(base, root):
        return None, True
    if tool == "Glob":
        prefixes = glob_prefixes(data.get("pattern") or "", data.get("path") or "")
        if prefixes is None:
            return None, True
        for fixed, rest in prefixes:
            full = resolved(fixed, cwd)
            folder = loop_private(full, root)
            if folder:
                return folder, None
            if ".." in rest or (rest and at_or_above(full, root)):
                return None, True
    return None, None


def glob_prefixes(pattern, base):
    """For each {a,b} alternative of a Glob pattern, \\ escapes undone, the folder its fixed parts name
    and the parts after them. None when there are more alternatives than the guard checks.

    The pattern can carry the folder itself: ../other/** or /etc/*. Its parts up to the first
    wildcard are a path, and a .. after a wildcard climbs from wherever that matched.
    """
    spelled = alternatives(pattern)
    if spelled is None:
        return None
    found = []
    for one in spelled:
        parts = ESCAPE.sub(r"\1", slashed(one)).split("/")  # on Windows \\ is a folder's end, not an escape
        fixed = []
        for part in parts:
            if GLOB_MAGIC.search(part):
                break
            fixed.append(part)
        # A pattern that starts at / or ~ with a wildcard in its first part has nothing fixed but where it starts:
        # keep that, or it would be read from base, as if it searched there (#1033 review).
        start = "/".join(fixed) or ("/" if one.startswith("/") else "~" if one.startswith("~") else "")
        found.append((os.path.join(base, start), parts[len(fixed):]))
    return found


def glob_outside(pattern, base, cwd):
    """Whether a Glob pattern climbs out of the root."""
    prefixes = glob_prefixes(pattern, base)
    return prefixes is None or any(".." in rest or outside_root(folder, cwd) for folder, rest in prefixes)


def headless_outside(tool, data, cwd):
    """Whether a headless file tool's call reaches outside the harness root."""
    if tool == "Glob":
        base = data.get("path") or ""
        return outside_root(base, cwd) or glob_outside(data.get("pattern") or "", base, cwd)
    if tool == "Grep":
        return outside_root(data.get("path") or "", cwd)
    return outside_root(data.get("file_path") or data.get("notebook_path") or "", cwd)


def headless_private(tool, data, cwd):
    """Whether a headless file tool's call reaches a place in the root that holds tokens or company data.

    A Grep over the root leaves them out: headless_rewrite adds them to its glob as excludes, since .ignore
    lets company/ back in, and Claude Code's Grep passes --glob '!.git' (with --hidden, so
    hidden protects nothing; Claude Code 2.1.310, measured 2026-10-25). So the guard checks the path it
    names, and refuses a glob that would bring one back in. Glob
    lists names and reads nothing, so a pattern is refused when the folder its fixed parts name is
    private, or a later part names a private folder or file outright (**/company/*); c*/** can
    still list the names under company/.
    """
    if tool == "Glob":
        base = data.get("path") or ""
        prefixes = glob_prefixes(data.get("pattern") or "", base)
        return prefixes is None or private_path(resolved(base, cwd)) or any(
            private_path(resolved(folder, cwd)) or PRIVATE_NAMES & {part.lower() for part in rest}
            for folder, rest in prefixes)
    if tool == "Grep":
        glob = data.get("glob") or ""
        return private_path(resolved(data.get("path") or "", cwd)) or bool(glob) and glob_unlocks_private(glob)
    return private_path(resolved(data.get("file_path") or data.get("notebook_path") or "", cwd))


def is_headless():
    """A run bin/factory started. Either name counts, so the stricter reading always wins: the old name
    stays honoured, since it only ever makes the guard stricter. Kept here, not imported, so the guard stands alone."""
    return os.environ.get("SANVIO_HEADLESS") == "1" or os.environ.get("HARNESS_HEADLESS") == "1"


CONFINED_OUTSIDE = ("This build is held to its own worktree: no file outside it is read, "
                    "searched, listed or written. Work inside the worktree.")
CONFINED_SHELL = ("{} is outside this build's worktree, and the build is held to it. Name "
                  "paths inside the worktree, and system tools by name.")
CONFINED_GIT = ("This build may not change the clone's {}: the loop's own git reads it, outside any sandbox. "
                "Change the worktree's files and the loop commits them; leave everything in .git to the loop.")
CONFINED_NESTED = ("{} would be a repository inside the worktree, and the loop's own git, outside any sandbox, would "
                   "read its config when it looked inside a submodule. A held build makes no .git there.")
CONFINED_LINKED = ("{} has another hard link, which can be a file outside the worktree. A held build writes no file "
                   "with more than one: write a new file instead.")
CONFINED_GIT_SHELL = ("{} is the clone's git settings or hooks, which the loop's own git reads outside any sandbox. "
                      "A held build's shell doesn't name them.")
PROTECTED = ("{} is one of this metric's protected paths, or inside one. A try never changes what its number is "
             "measured with. Improve the number by changing other files.")
# What a held build's shell may still name outside its folders: system and tool install paths it reads to run
# at all, temp, and the device files a command writes to. Each a folder with all it holds, or a file. Nothing
# here holds a project, a token or the factory's data. The home folder only through the tool homes below it.
# Bandit reads the temp paths as a temp file the code makes (B108); they're names a command may reach, never opened.
SYSTEM_PATHS = ("/usr", "/bin", "/sbin", "/opt/homebrew", "/opt/local", "/System", "/Library/Developer",
                "/Library/Frameworks/Python.framework", "/Applications/Xcode.app", "/tmp", "/private/tmp",  # nosec B108
                "/var/folders", "/private/var/folders", "/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr",
                "/dev/tty", "/dev/fd", "/dev/zero", "/dev/random", "/dev/urandom")
# Under the home folder: where version managers and uv keep the interpreters and tools a build runs. Only the
# bin folders of .cargo and .local, since .cargo also keeps the registry's token.
HOME_TOOL_PATHS = (".nvm", ".pyenv", ".rbenv", ".rustup", ".volta", ".cargo/bin", ".local/bin", ".local/share/uv",
                   ".bun/bin")
# A path in a command: after a start, a space, a quote or a shell or option separator, a ~ path, an absolute
# one, or one that climbs with ... A : ends one too, so PATH=/a:/b gives both.
SHELL_PATH = re.compile(r"(?:^|(?<=[\s'\"=<>:;|&(,]))(~[^\s'\";|&<>(),:]*|/[^\s'\";|&<>(),:]+"
                        r"|\.\.(?:/[^\s'\";|&<>(),:]*)?)")
# On Windows, a path a command names can also be a drive's, C:\x or C:/x, or climb with ..\, and Git Bash's /c/x
# is C:/x. SHELL_PATH reads none of the three as Windows opens them.
WIN_SHELL_PATH = re.compile(r"(?:^|(?<=[\s'\"=<>;|&(,]))([A-Za-z]:[\\/][^\s'\";|&<>(),]*|\.\.\\[^\s'\";|&<>(),]*)")
MSYS_DRIVE = re.compile(r"\A/([A-Za-z])(?=/|\Z)")
URL = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s'\"]*")
HOME_VAR = re.compile(r"\$\{?HOME\}?(?![A-Za-z0-9_])")


def hook_args(args):
    """(held, factory, protect) from this hook's command line, each path resolved.

    held is the folders named each after a --confine, or None when it names none. scripts/loop.py puts them in
    the hook command of a caller project's build and tester agents: the issue's worktree and the clone's .git
    (SPEC-003 REQ-008). factory is the folder after --factory, or None: scripts/loop.py names the factory's clone
    there for a factory issue's build and tester, whose worktree is theirs to write, so the guard doesn't take the
    factory's place from it (#1033). protect is the paths named each after a --protect, [] when it names none:
    what a metric-mode try may not write (#1180). The command line, not the environment, since an env block in the
    caller's own settings could change a variable (#597). Any other argument, a flag without a path, or a second
    --factory is a ValueError: main() then refuses every call in a loop agent rather than hold it to nothing."""
    folders, factory, protect = [], None, []
    rest = list(args)
    while rest:
        flag = rest.pop(0)
        if flag not in ("--confine", "--factory", "--protect") or not rest or not rest[0].strip() or (
                flag == "--factory" and factory is not None):
            raise ValueError("guard.py takes only --confine <folder>, --protect <path>, and --factory <folder> once")
        path = os.path.realpath(os.path.expanduser(rest.pop(0)))
        if flag == "--factory":
            factory = path
        elif flag == "--protect":
            protect.append(path)
        else:
            folders.append(path)
    return folders or None, factory, protect


def confined_folders(args):
    """The folders this hook's command line names, each after a --confine: hook_args()'s held."""
    return hook_args(args)[0]


def held_git_part(full, folders):
    """The part of a held .git folder a resolved path lands on that the loop's own git takes settings or commands
    from, as .git/config, .git/config.worktree or .git/hooks/, or None. Only a held folder named .git counts:
    scripts/loop.py holds a caller's build to the clone's .git, which git in the worktree reads (#640)."""
    full = full.casefold()  # a Mac's disk ignores case: .git/Config is .git/config
    for folder in folders:
        if os.path.basename(folder.rstrip(os.sep)) != ".git":
            continue
        folder = folder.casefold()
        for name in ("config", "config.worktree"):
            if full == os.path.join(folder, name):
                return ".git/" + name
        hooks = os.path.join(folder, "hooks")
        if full == hooks or full.startswith(hooks + os.sep):
            return ".git/hooks/"
    return None


def in_held_git(full, folders):
    """Where in a held .git folder a resolved path lands, as .git/<rest>, or None. A held build's file tools write
    nothing there: git's refs, objects, alternates and replace refs are what the loop's own git reads and pushes,
    and the build changes the worktree, which the loop commits (#640). Reading is still allowed."""
    for folder in folders:
        if os.path.basename(folder.rstrip(os.sep)) != ".git":
            continue
        # A Mac's disk ignores case, so .git/Config is .git/config.
        here, folder = full.casefold(), folder.rstrip(os.sep).casefold()
        if here == folder or here.startswith(folder + os.sep):
            rest = os.path.relpath(here, folder)
            return ".git" if rest == "." else ".git/" + rest.replace(os.sep, "/")
    return None


def nested_git(full, folders):
    """The path below a held folder that isn't itself a .git, relative to it, where a resolved path has a .git
    part, in any case, or None: a .git inside the worktree, which the loop's own git would read (#640)."""
    for folder in folders:
        folder = folder.rstrip(os.sep)
        if os.path.basename(folder).casefold() == ".git":
            continue
        here, base = full.casefold(), folder.casefold()
        if here.startswith(base + os.sep):
            rest = os.path.relpath(full, folder)
            if any(part.casefold() == ".git" for part in rest.split(os.sep)):
                return rest.replace(os.sep, "/")
    return None


def hard_linked(path):
    """Whether path is a file with another hard link: realpath can't see one, and a write through it lands in
    every name the file has, one outside the worktree included (#640)."""
    try:
        found = os.lstat(os.path.expanduser(path))
    except OSError:
        return False
    return stat.S_ISREG(found.st_mode) and found.st_nlink > 1


def shell_held_git(command, cwd, folders):
    """The first path a held build's shell command names on held_git_part(), or None: absolute, ~ or .. paths, as
    shell_outside() reads them. git config with no path names none, so the loop hashes the files as well."""
    text = URL.sub(" ", HOME_VAR.sub("~", command))
    for word in shell_words(text):
        full = os.path.realpath(os.path.join(cwd, os.path.expanduser(native(word))))
        if held_git_part(full, folders):
            return word
    return None


def within(full, folders):
    """Whether a resolved path is one of folders, or inside one."""
    return any(full == folder or full.startswith(folder.rstrip(os.sep) + os.sep) for folder in folders)


def session_folder(folders):
    """Claude Code's folder for sessions started in the first of folders, the worktree: it keeps a tool's
    output there when it's too long to show, and tells the agent to Read it. Its name is the folder's path with
    each character but a letter or digit as -."""
    if not folders:
        return None
    return os.path.realpath(os.path.join(os.path.expanduser("~"), ".claude", "projects",
                                         re.sub(r"[^A-Za-z0-9]", "-", folders[0])))


def confined_outside(tool, data, cwd, folders):
    """Whether a file tool's call reaches outside the folders a held build may use. Read may also open its own
    session folder's files (session_folder()), where a long tool output is kept for it."""
    if tool == "Glob":
        base = data.get("path") or ""
        prefixes = glob_prefixes(data.get("pattern") or "", base)
        return (not within(resolved(base, cwd), folders) or prefixes is None
                or any(".." in rest or not within(resolved(folder, cwd), folders) for folder, rest in prefixes))
    if tool == "Grep":
        return not within(resolved(data.get("path") or "", cwd), folders)
    full = resolved(data.get("file_path") or data.get("notebook_path") or "", cwd)
    own = session_folder(folders)
    return not within(full, folders) and not (tool == "Read" and own and within(full, [own]))


def tool_paths():
    """SYSTEM_PATHS, the tool homes under the home folder, and the prefix of the Python running this guard, the
    loop's own, each resolved. A prefix that holds the home folder or the factory's root counts for nothing."""
    home = os.path.realpath(os.path.expanduser("~"))
    found = [os.path.realpath(path) for path in SYSTEM_PATHS]
    found += [os.path.realpath(os.path.join(home, path)) for path in HOME_TOOL_PATHS]
    found.append(os.path.realpath(tempfile.gettempdir()))
    top = git_root() if on_windows() else None
    if top:  # Git bash's /usr/bin, /bin and /mingw64, the system tools there; never its /etc
        found += [os.path.realpath(os.path.join(top, sub)) for sub in ("usr", "bin", "mingw64", "cmd")]
        # and SYSTEM_PATHS as Git bash finds them under its own folder, such as /dev/null and /tmp (#1052)
        found += [os.path.realpath(os.path.join(top, path.lstrip("/"))) for path in SYSTEM_PATHS]
    for prefix in {os.path.realpath(sys.prefix), os.path.realpath(sys.base_prefix)}:
        if not within(home, [prefix]) and not within(ROOT, [prefix]):
            found.append(prefix)
    return found


def on_windows():
    """Whether paths here are Windows paths. A test can answer it."""
    return os.name == "nt"


def shell_words(text, windows=None):
    """The path words a command's text names, as SHELL_PATH finds them, and on Windows WIN_SHELL_PATH's too."""
    windows = on_windows() if windows is None else windows
    words = [found.group(1) for found in SHELL_PATH.finditer(text)]
    return words + ([found.group(1) for found in WIN_SHELL_PATH.finditer(text)] if windows else [])


def native(word, windows=None):
    """A path word as this system opens it: on Windows, Git Bash's /c/x is C:/x."""
    windows = on_windows() if windows is None else windows
    return MSYS_DRIVE.sub(lambda found: found.group(1).upper() + ":", word) if windows else word


def slashed(path, windows=None):
    """A path with Windows' \\ as /, on Windows, so a pattern written with / reads it. Elsewhere \\ is part of a name,
    or an escape, and stays."""
    windows = on_windows() if windows is None else windows
    return path.replace("\\", "/") if windows else path


def git_root(git=None):
    """Git for Windows' own folder, which its bash takes as /, from where git is: git.exe sits in cmd\\, bin\\
    or mingw64\\bin\\ under it. None when git isn't found there."""
    found = git if git is not None else shutil.which("git")
    if not found:
        return None
    parts = os.path.normpath(found).split(os.sep)
    lowered = [part.lower() for part in parts]
    for marker in ("mingw64", "cmd", "bin"):
        if marker in lowered[:-1]:
            return os.sep.join(parts[:lowered.index(marker)]) + os.sep
    return None


def rooted_on_windows(cwd, git=None):
    """Where a path written from / with no drive, as /etc/hosts, can land on Windows (#1052): Git for Windows'
    own folder, which its bash takes as /, then the root of cwd's drive, which cmd.exe takes as \\. Python
    3.13 doesn't call such a path absolute, so without this it wouldn't be checked at all."""
    top = git_root(git)
    drive = os.path.splitdrive(os.path.abspath(cwd or os.sep))[0]
    return ([top] if top else []) + [drive + os.sep]


def shell_outside(command, cwd, folders):
    """The first path a held build's shell command names outside its folders and tool_paths(), or None. A path
    in the factory's root, or one that climbs out with .., always counts, even with the root kept under temp.

    A path counts when it is absolute or starts with ~ (with $HOME read as ~), or climbs with .., read from
    cwd. An absolute one is checked only when its first folder exists, so a regular expression or a URL path in
    a command (grep '/api/users', awk '/^x/') isn't taken for one. This is a backstop like the rest of this
    guard, not a sandbox: a path built at run time, by a variable, a substitution or a script, isn't seen.
    Claude Code's sandbox denyRead is what holds the shell."""
    text = URL.sub(" ", HOME_VAR.sub("~", command))
    tools = None
    for word in shell_words(text):
        climbs = word.startswith("..")
        if climbs:
            full = os.path.realpath(os.path.join(cwd, word))
        else:
            plain = os.path.normpath(os.path.expanduser(native(word)))
            drive, rest = os.path.splitdrive(plain)  # no drive but on Windows
            top = rest.lstrip(os.sep).split(os.sep)[0]
            if os.path.isabs(plain):
                roots = [drive + os.sep]
            elif on_windows() and not drive and rest.startswith(os.sep):
                roots = rooted_on_windows(cwd)  # /etc/hosts: Git bash's own /etc, or cmd.exe's drive
            else:
                roots = []
            root = next((r for r in roots if top and os.path.lexists(os.path.join(r, top))), None)
            if root is None:
                continue  # ~someone with no such user, the root alone, or a first folder that isn't there
            full = os.path.realpath(os.path.join(root, rest.lstrip(os.sep)))
        if within(full, folders):
            continue
        if tools is None:
            tools = tool_paths()
        # The factory's root before the tool paths: a factory kept under temp still keeps its projects apart.
        # And a build has no reason to climb to a tool path, so .. out of the folders always counts.
        if climbs or within(full, [ROOT]) or not within(full, tools):
            return word
    return None


def is_unattended(cwd=None):
    """An agent scripts/loop.py started. Nobody reads a warning in its session, so a call this hook can't check
    is refused there. Nothing else changes: the agent still has to edit and run tests.

    Either sign is enough: SANVIO_UNATTENDED=1, which the loop sets in each agent's environment, or a
    sanvio-unattended-* file in git's own folder for the repo holding cwd, which the loop writes there for as
    long as an agent runs in that worktree (#686). The variable alone could be dropped by the agent it
    describes, with env -u in a session it starts; the file sits outside the worktree, and this hook refuses
    any change to it. A session started outside the worktree loads no guard at all, and Claude Code's own
    sandbox is what holds it there. cwd is the session's folder, as the tool call's event gives it; without
    one, only the variable counts."""
    if os.environ.get("SANVIO_UNATTENDED") == "1":
        return True
    if not cwd:
        return False
    gitdir = git_dir(cwd)
    try:
        return gitdir is not None and any(name.startswith(UNATTENDED_MARKER) for name in os.listdir(gitdir))
    except OSError:
        return False


def marker_verdict(where, headless, cwd):
    """A change that names the loop's unattended marker: the person is asked, and in a session nobody is
    watching it's refused, since the marker is how this hook knows that."""
    if headless or is_unattended(cwd):
        return ("deny", MARKER_UNATTENDED.format(where))
    return ("ask", MARKER_IS_THE_LOOPS.format(where))


def machines_verdict(path, headless, cwd=None):
    """A change under .sanvio/factory-floor/: the person is asked, and where nobody can answer it's refused."""
    if headless or is_unattended(cwd):
        return ("deny", MACHINES_UNATTENDED.format(path))
    return ("ask", MACHINES_ARE_THE_PERSONS.format(path))


def persons_verdict(headless, cwd, ask, deny):
    """A change only the person may make: asked where someone's there, refused where nobody is."""
    if headless or is_unattended(cwd):
        return ("deny", deny)
    return ("ask", ask)


def decide(event, held=None, factory=None, protect=()):
    """(decision, reason) for one tool call, or None to let it through untouched. held, factory and protect are
    hook_args()'s."""
    tool = event.get("tool_name", "")
    data = event.get("tool_input") or {}
    headless = is_headless()
    cwd = event.get("cwd") or os.getcwd()

    if tool in FILE_TOOLS or tool == "Grep":
        if tool == "Grep":
            path, glob = data.get("path") or "", data.get("glob") or ""
        else:
            path, glob = data.get("file_path") or data.get("notebook_path") or "", ""
        named = ""
        if path and path_names_credential(path, cwd):
            named = path
        elif glob and glob_names_credential(glob):
            named = glob
        if named:
            return ("deny", "{} looks like a credential file. Agents never read or write those. "
                    "Reference the secret by name and let the runtime load it.".format(named))
        # Ordinary sessions keep broad globs (*env*) and type sh for shell scripts; a headless run has
        # nobody to notice what else they took in, so there any glob that can match a credential is refused.
        if headless and tool == "Grep":
            if glob and glob_reaches(glob, CREDENTIAL_NAMES):
                return ("deny", "{} can match a credential file, and a headless run searches none. Name the "
                        "files more narrowly, or leave the glob out.".format(glob))
            types = data.get("type") or []
            for kind in types if isinstance(types, list) else [types]:
                if str(kind).lower() in CREDENTIAL_TYPES:
                    return ("deny", "ripgrep's {} type takes in credential files. Name the files with a glob "
                            "instead.".format(kind))

    if tool in FILE_TOOLS and tool != "Read":
        path = data.get("file_path") or data.get("notebook_path") or ""
        # Before any rule that asks a person: nobody is watching a try. Casefolded: on a Mac's disk Bench/ is bench/.
        if path and protect and within(resolved(path, cwd).casefold(), [kept.casefold() for kept in protect]):
            return ("deny", PROTECTED.format(path))
        if path and LOG_FILE.search(os.path.normpath(path).replace(os.sep, "/")):
            return ("deny", LOGS_ARE_READ_ONLY.format(path))
        if path and MACHINES_FILE.search(os.path.normpath(path).replace(os.sep, "/")):
            return machines_verdict(path, headless, event.get("cwd"))
        real = os.path.realpath(os.path.join(event.get("cwd") or os.getcwd(), os.path.expanduser(path))) if path else ""
        if path and (SCOPE_FILE.search(os.path.normpath(path).replace(os.sep, "/"))
                     or SCOPE_FILE.search(real.replace(os.sep, "/"))):
            return persons_verdict(headless, event.get("cwd"), SCOPE_IS_THE_PERSONS.format(path),
                                   SCOPE_UNATTENDED.format(path))
        if path and EXPORT_FILE.search(os.path.normpath(path).replace(os.sep, "/")):
            return ("deny", EXPORT_REFUSED.format(path))
        if path and MARKER_NAME.search(os.path.basename(os.path.normpath(path))):
            return marker_verdict(path, headless, event.get("cwd"))

    if held is not None and (tool in FILE_TOOLS or tool in ("Grep", "Glob")):
        if confined_outside(tool, data, cwd, held):
            return ("deny", CONFINED_OUTSIDE)
        path = data.get("file_path") or data.get("notebook_path") or ""
        part = in_held_git(resolved(path, cwd), held) if path and tool in FILE_TOOLS and tool != "Read" else None
        if part:
            return ("deny", CONFINED_GIT.format(part))
        nested = nested_git(resolved(path, cwd), held) if path and tool in FILE_TOOLS and tool != "Read" else None
        if nested:
            return ("deny", CONFINED_NESTED.format(nested))
        if path and tool in FILE_TOOLS and tool != "Read" and hard_linked(os.path.join(cwd or "", path)):
            return ("deny", CONFINED_LINKED.format(path))

    if headless and (tool in FILE_TOOLS or tool in ("Grep", "Glob")):
        if headless_outside(tool, data, cwd):
            return ("deny", HEADLESS_OUTSIDE)
        if headless_private(tool, data, cwd):
            return ("deny", HEADLESS_PRIVATE)

    # A held build is kept to its worktree above, which keeps it out of these too.
    if held is None and (tool in FILE_TOOLS or tool in ("Grep", "Glob", "Bash")) and (
            factory is not None or is_unattended(cwd)):
        root = factory_root(factory)
        if root is None:
            return ("deny", UNATTENDED_NO_FACTORY)
        folder, above = loop_agent_private(tool, data, cwd, root)
        if folder:
            return ("deny", UNATTENDED_PRIVATE.format(folder))
        if above:
            return ("deny", UNATTENDED_ABOVE)

    if tool == "Bash":
        command = data.get("command", "")
        named = EXISTENCE_CHECK.sub(" ", command)
        if (any(CREDENTIAL.search(" " + form.lower()) for form in {named, slashed(named)})
                or SECRET_COMMANDS.search(command)):
            return ("deny", "That command reads a credential or prints secrets. Agents never do "
                    "that. Check the secret exists without showing its value, or ask a human.")
        written = log_write(command)
        if written:
            return ("deny", LOGS_ARE_READ_ONLY.format(written))
        if held is not None:
            outside = shell_outside(command, cwd, held)
            if outside:
                return ("deny", CONFINED_SHELL.format(outside))
            named = shell_held_git(command, cwd, held)
            if named:
                return ("deny", CONFINED_GIT_SHELL.format(named))
        changed = machines_write(command)
        if changed:
            return machines_verdict(changed, headless, event.get("cwd"))
        changed = scope_write(command)
        if changed:
            return persons_verdict(headless, event.get("cwd"), SCOPE_IS_THE_PERSONS.format(changed),
                                   SCOPE_UNATTENDED.format(changed))
        changed = export_write(command)
        if changed:
            return ("deny", EXPORT_REFUSED.format(changed))
        if OPT_IN.search(command):
            return persons_verdict(headless, event.get("cwd"), OPT_IN_IS_THE_PERSONS, OPT_IN_UNATTENDED)
        if MARKER_NAME.search(command):
            return marker_verdict("That command", headless, event.get("cwd"))
        # Before the auditor's list: a headless run is held to its reads whichever agent asks.
        if headless:
            why = headless_refusal(command)
            if why:
                return ("deny", why)
        if event.get("agent_type") == AUDITOR:
            why = audit_refusal(command, event.get("cwd"))
            if why:
                return ("deny", why)
            # Never in a loop agent's session (#1033 review): a build steered by an issue could start this subagent,
            # and its allow would be a shell the build's own permission mode refuses. The command then goes to
            # that permission check like any other.
            if factory is None and not is_unattended(cwd):
                return ("allow", "a read-only audit on the security reviewer's list")

    if tool.startswith("mcp__"):
        if headless:
            return ("deny", HEADLESS_CONNECTOR)
        why = ado_refusal(tool, event.get("tool_input"))
        if why:
            return ("deny", why)
        if why is None:
            return None
        if not plain_read(tool):
            return ("ask", "{} isn't named as a plain read, so it may change something outside "
                    "this repo. A human says yes to each one.".format(tool))

    return None


def headless_rewrite(event):
    """The input a headless Grep the guard let through goes on with, or None to leave it as it is.

    Claude Code's Grep leaves out folders named exactly .git, and ripgrep stops applying the root's
    .gitignore at a project's own repo, so a bare repo deeper inside a project (vendor/lib.git) would
    be searched. A trailing !*.git wins over any glob before it, and Claude Code passes each
    space-separated part as its own --glob (Claude Code 2.1.310 and ripgrep 15.2.0, measured
    2026-10-26), so every headless search gets one. decide() still refuses a glob that names a bare
    repo, in case the rewrite ever stops applying.
    """
    if not is_headless() or event.get("tool_name") != "Grep":
        return None
    data = event.get("tool_input") or {}
    return dict(data, glob=" ".join(part for part in (data.get("glob") or "", EXCLUDE_PRIVATE, EXCLUDE_BARE_REPOS)
                                    if part))


def main():
    headless = is_headless()
    event = None
    factory = None
    try:
        held, factory, protect = hook_args(sys.argv[1:])
        event = json.load(sys.stdin)
        verdict = decide(event, held, factory, protect)
        if verdict is None and headless_rewrite(event) is not None:
            verdict = ("update", headless_rewrite(event))
    except Exception:
        # The session's folder: the event's, or where Claude Code started this hook when the input never parsed.
        where = (event.get("cwd") if isinstance(event, dict) else None) or os.getcwd()
        if not headless and factory is None and not is_unattended(where):
            # Unreadable input, or a bug here: let the call through and say so, rather than block every
            # tool, and leave the traceback on stderr so a guard bug doesn't fail quietly.
            traceback.print_exc()
            print(json.dumps({"systemMessage": "[guard] couldn't check the tool call, so it wasn't checked"}))
            return 0
        # Nobody is watching a headless run or a loop agent, so a call the guard couldn't check doesn't run.
        verdict = ("deny", HEADLESS_UNCHECKED if headless else UNATTENDED_UNCHECKED)
    if verdict and verdict[0] == "update":
        # No decision with it: the call goes on to the usual permission check, with this input.
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": verdict[1]}}))
    elif verdict:
        decision, reason = verdict
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
