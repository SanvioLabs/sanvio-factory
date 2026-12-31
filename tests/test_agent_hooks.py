"""Run with: python3 -m unittest discover -s tests"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / ".claude" / "hooks"
sys.path.insert(0, str(HOOKS))
import guard  # noqa: E402 (the import needs .claude/hooks/ on the path first)
import session_start  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)


# A folder no repo holds, for a guard run as a person's session: the suite may itself run inside a loop
# worktree an agent has marked unattended (#686), and a guard started there would read the marker.
NO_REPO = tempfile.mkdtemp(prefix="guard-no-repo-")


def call(tool, **tool_input):
    return guard.decide({"tool_name": tool, "tool_input": tool_input})


class Guard(unittest.TestCase):
    def assertDenied(self, verdict):
        self.assertIsNotNone(verdict)
        self.assertEqual(verdict[0], "deny")

    def test_reading_env_files_is_denied(self):
        self.assertDenied(call("Read", file_path="/repo/.env"))
        self.assertDenied(call("Read", file_path="/repo/.env.local"))
        self.assertDenied(call("Edit", file_path="config/.env.production"))

    def test_env_example_is_allowed(self):
        self.assertIsNone(call("Read", file_path="/repo/.env.example"))

    def test_keys_are_denied(self):
        self.assertDenied(call("Read", file_path="/home/me/.ssh/id_ed25519"))
        self.assertDenied(call("Read", file_path="certs/server.pem"))
        self.assertDenied(call("Read", file_path="/home/me/.aws/credentials"))

    def test_ordinary_files_are_allowed(self):
        for path in ("AGENTS.md", "examples/proposal/gates/proposal_gate.py", "docs/environment.md", "keys.py"):
            self.assertIsNone(call("Read", file_path=path), path)

    def test_shell_reads_of_credentials_are_denied(self):
        self.assertDenied(call("Bash", command="cat .env"))
        self.assertDenied(call("Bash", command="grep KEY .env.local | head"))
        self.assertDenied(call("Bash", command="gh auth token"))
        self.assertDenied(call("Bash", command="printenv"))
        self.assertDenied(call("Bash", command="aws secretsmanager get-secret-value --secret-id x"))

    def test_a_key_file_is_refused_and_a_key_property_in_code_is_not(self):
        for command in ("cat server.key", "cat ca.key", "cat .key", "cat config/a.key", "git show main:a.key",
                        "openssl rsa -in tls.key -noout"):
            self.assertDenied(call("Bash", command=command))
        for command in ("python3 - <<'EOF'\nrows.sort(key=lambda s: s.key)\nEOF",
                        "node -e \"const k = e.key; f(k)\""):
            self.assertIsNone(call("Bash", command=command), command)
        # A file tool checks the path once resolved too, so a one-character name is refused there.
        self.assertDenied(call("Read", file_path="a.key"))

    def test_protect_refuses_a_write_to_a_protected_path(self):
        # What scripts/loop.py names for a metric-mode try (SPEC-019 SEC-002): bench/ a folder, size.py a file.
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, interactive_env(), clear=True):
            tree = Path(os.path.realpath(tmp))
            for name in ("bench/run.py", "bench2/run.py", "src/app.py", "size.py"):
                (tree / name).parent.mkdir(exist_ok=True)
                (tree / name).write_text("x", encoding="utf-8")
            flags = ["--protect", str(tree / "bench"), "--protect", str(tree / "size.py")]
            protect = guard.hook_args(flags)[2]

            def event(tool, path):
                key = "notebook_path" if tool == "NotebookEdit" else "file_path"
                return {"tool_name": tool, "tool_input": {key: path}, "cwd": str(tree)}

            refused = ["size.py", str(tree / "size.py"), "SIZE.py", "bench", "bench/run.py", "bench/new/case.py",
                       "Bench/new.py", "src/../bench/run.py"]
            if os.name != "nt":  # making a link there needs a right a test may not have
                (tree / "src" / "way-in").symlink_to(tree / "bench")
                (tree / "src" / "same.py").symlink_to(tree / "size.py")
                refused += ["src/way-in/run.py", "src/same.py"]
                # A protected path that is itself a link protects where it leads.
                self.assertEqual(guard.hook_args(["--protect", str(tree / "src" / "way-in")])[2], protect[:1])
            for tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
                for path in refused:
                    with self.subTest(tool=tool, path=path):
                        verdict = guard.decide(event(tool, path), protect=protect)
                        self.assertDenied(verdict)
                        self.assertIn("protected", verdict[1])
                        self.assertIsNone(guard.decide(event(tool, path)))  # as before, with no --protect
                for path in ("bench2/run.py", "src/app.py", "src/bench/run.py", "size.py.md"):
                    with self.subTest(tool=tool, path=path):
                        self.assertIsNone(guard.decide(event(tool, path), protect=protect))
            self.assertIsNone(guard.decide(event("Read", "bench/run.py"), protect=protect))
            # Refused, not put to a person, where the guard would otherwise ask.
            asked = event("Edit", ".sanvio/factory-floor/machines.json")
            self.assertEqual(guard.decide(asked)[0], "ask")
            self.assertDenied(guard.decide(asked, protect=[str(tree / ".sanvio")]))

            def hook(args, path, **env):
                done = subprocess.run([sys.executable, str(HOOKS / "guard.py")] + args, capture_output=True, text=True,
                                      input=json.dumps(event("Write", path)), env=dict(os.environ, **env),
                                      timeout=30, encoding="utf-8", cwd=NO_REPO)
                self.assertEqual(done.returncode, 0, done.stderr)
                return json.loads(done.stdout)["hookSpecificOutput"] if done.stdout.strip() else None

            for path in ("bench/run.py", "size.py"):
                out = hook(flags, path)
                self.assertEqual(out["permissionDecision"], "deny")
                self.assertIn("protected", out["permissionDecisionReason"])
            self.assertIsNone(hook(flags, "src/app.py"))
            out = hook(flags + ["--protect"], "src/app.py", SANVIO_UNATTENDED="1")
            self.assertEqual((out["permissionDecision"], out["permissionDecisionReason"]),
                             ("deny", guard.UNATTENDED_UNCHECKED))

    def test_on_windows_a_backslashed_path_to_a_credential_is_refused(self):
        with mock.patch.object(guard, "on_windows", return_value=True):
            self.assertDenied(call("Bash", command=r"type C:\Users\me\repo\.env"))
            self.assertDenied(call("Bash", command=r"cat repo\a.key"))
            self.assertTrue(guard.path_names_credential(r"C:\Users\me\.ssh\id_ed25519", NO_REPO))
            self.assertIsNone(call("Bash", command=r"type C:\Users\me\repo\notes.txt"))
        # Elsewhere a backslash stays what it is, an escape or part of a name.
        self.assertEqual(guard.slashed(r"a\b", windows=False), r"a\b")

    def test_on_windows_a_command_s_drive_paths_and_git_bash_s_are_read_as_windows_opens_them(self):
        words = guard.shell_words(r"cat C:\Users\x\b.txt && ls D:/f && cd ..\up && cat /c/Users/x", windows=True)
        for word in (r"C:\Users\x\b.txt", "D:/f", r"..\up", "/c/Users/x"):
            self.assertIn(word, words)
        self.assertNotIn("D:/f", guard.shell_words("ls D:/f", windows=False))
        self.assertEqual(guard.native("/c/Users/x", windows=True), "C:/Users/x")
        self.assertEqual(guard.native("/cc/x", windows=True), "/cc/x")
        self.assertEqual(guard.native("/c/Users/x", windows=False), "/c/Users/x")

    def test_on_windows_a_glob_s_backslashes_are_folders_not_escapes(self):
        with mock.patch.object(guard, "on_windows", return_value=True):
            self.assertEqual(guard.glob_prefixes(r"C:\work\other/**", ""), [("C:/work/other", ["**"])])
        # Elsewhere a backslash stays an escape, never the end of a folder.
        with mock.patch.object(guard, "on_windows", return_value=False):
            self.assertEqual(guard.glob_prefixes(r"a\*b/*", ""), [("", ["a*b", "*"])])

    def test_on_windows_a_path_from_slash_with_no_drive_lands_in_git_s_folder_or_the_drive_root(self):
        here = os.path.abspath(os.sep)
        self.assertEqual(guard.rooted_on_windows(here, git=os.path.join(here, "Git", "cmd", "git")),
                         [os.path.join(here, "Git") + os.sep, here])
        self.assertEqual(guard.rooted_on_windows(here, git=os.path.join(here, "Git", "mingw64", "bin", "git")),
                         [os.path.join(here, "Git") + os.sep, here])
        self.assertEqual(guard.rooted_on_windows(here, git=""), [here])

    def test_on_windows_git_s_tool_folders_are_tools_and_its_etc_isn_t(self):
        top = os.path.join(os.path.abspath(os.sep), "Git") + os.sep
        self.assertEqual(guard.git_root(os.path.join(top, "cmd", "git")), top)
        self.assertIsNone(guard.git_root(os.path.join(os.path.abspath(os.sep), "tools", "git")))
        with mock.patch.object(guard, "on_windows", return_value=True), \
                mock.patch.object(guard, "git_root", return_value=top):
            tools = guard.tool_paths()
        for sub in ("usr", "bin", "mingw64"):
            self.assertIn(os.path.realpath(os.path.join(top, sub)), tools)
        self.assertNotIn(os.path.realpath(os.path.join(top, "etc")), tools)

    def test_a_bare_repo_is_named_with_slashes_as_a_glob_names_it(self):
        with mock.patch.object(guard, "listing", side_effect=lambda folder: (
                ["backup.git"] if os.path.basename(folder) == "projects" else ["projects"]
                if folder == guard.ROOT else [])), mock.patch.object(guard.os.path, "isdir", return_value=True):
            self.assertEqual(guard.bare_repos(), ["projects/backup.git"])

    def test_checking_a_credential_exists_is_allowed(self):
        for command in ("test -e .env && echo yes", "test -f .env.local", "[ -e .env ] && echo yes",
                        "[[ -s .env ]] || echo missing"):
            self.assertIsNone(call("Bash", command=command), command)

    def test_an_existence_check_does_not_cover_a_read(self):
        self.assertDenied(call("Bash", command="test -f .env && cat .env"))
        self.assertDenied(call("Bash", command="[ -e .env ] && grep KEY .env"))

    def test_ordinary_shell_is_allowed(self):
        for command in ("python3 -m unittest discover -s tests", "git status", "ls -la",
                        "cat .env.example", "python3 scripts/check_setup.py"):
            self.assertIsNone(call("Bash", command=command), command)

    def test_connector_writes_ask(self):
        for tool in ("mcp__claude_ai_Gmail__create_draft", "mcp__claude_ai_Google_Drive__share_file",
                     "mcp__claude_ai_Notion__notion-create-pages", "mcp__linear__createIssue",
                     "mcp__slack__send_message"):
            self.assertEqual(call(tool)[0], "ask", tool)

    def test_connector_reads_pass(self):
        for tool in ("mcp__claude_ai_Gmail__search_threads", "mcp__claude_ai_Google_Drive__read_file_content",
                     "mcp__claude_ai_Gmail__list_labels", "mcp__linear__getIssue"):
            self.assertIsNone(call(tool), tool)

    def test_connector_reads_by_name_pass(self):
        for tool in ("mcp__claude_ai_Notion__notion-search", "mcp__claude_ai_Notion__notion-fetch",
                     "mcp__skippy__skippy_knowledge_search"):
            self.assertIsNone(call(tool), tool)

    def test_any_connector_not_named_as_a_read_asks(self):
        for tool in ("mcp__claude_ai_Google_Drive__copy_file", "mcp__skippy__skippy_save_note",
                     "mcp__skippy__skippy_schedule_job", "mcp__db__run_query",
                     "mcp__claude_ai_Google_Calendar__respond_to_event", "mcp__x__search_and_delete",
                     "mcp__git__git_status", "mcp__skippy__skippy_usage", "mcp__linear__createIssue"):
            self.assertEqual((call(tool) or ("none",))[0], "ask", tool)

    def test_the_hook_prints_a_deny_decision(self):
        event = json.dumps({"tool_name": "Read", "tool_input": {"file_path": ".env"}})
        out = subprocess.run([sys.executable, str(HOOKS / "guard.py")], input=event,
                             capture_output=True, text=True, check=True, encoding="utf-8").stdout
        decision = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")

    def test_an_allowed_call_prints_nothing(self):
        event = json.dumps({"tool_name": "Read", "tool_input": {"file_path": "AGENTS.md"}})
        out = subprocess.run([sys.executable, str(HOOKS / "guard.py")], input=event,
                             capture_output=True, text=True, check=True, encoding="utf-8").stdout
        self.assertEqual(out, "")

    def test_garbage_input_lets_the_call_through_and_says_so(self):
        result = subprocess.run([sys.executable, str(HOOKS / "guard.py")], input="not json",
                                capture_output=True, text=True, env=interactive_env(), cwd=NO_REPO, encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        self.assertIn("wasn't checked", json.loads(result.stdout)["systemMessage"])


def interactive_env():
    """This environment as a person's session has it: no switch that makes the guard stricter, so a test
    reads the same whether a person runs it or a loop agent does."""
    return {k: v for k, v in os.environ.items()
            if k not in ("SANVIO_HEADLESS", "HARNESS_HEADLESS", "SANVIO_UNATTENDED")}


ADO_LOOKUP_NAMES = ("core_list_project_teams", "wit_work_item", "wit_query", "repo_repository", "repo_pull_request",
                    "repo_pull_request_thread", "repo_branch", "repo_file", "repo_search_commits", "wiki",
                    "search_code", "search_wiki", "search_workitem")


ADO_DATA = """# Where company data lives

| Source | What's there | How you reach it | Cleared for this tool | Owner | Quality | Last checked |
|---|---|---|---|---|---|---|
| Azure DevOps: fabrikam-example/Website | Work items, repos, wiki | azure-devops MCP server, read-only | yes | Lead | source of record | 2026-12-10 |
| Azure DevOps: fabrikam-example/Payroll | Payroll code | azure-devops MCP server | no | Finance | source of record | 2026-12-10 |
| Azure DevOps: other-org/Website | Another organisation's | azure-devops MCP server | yes | Lead | source of record | 2026-12-10 |
"""


class AzureDevOpsFixture(unittest.TestCase):
    """A factory root whose .mcp.json starts the azure-devops server for fabrikam-example, and whose
    company/DATA.md clears that organisation's Website project and not its Payroll one."""

    ORG = "fabrikam-example"

    def setUp(self):
        root = tempfile.mkdtemp(prefix="guard-ado-")
        self.addCleanup(shutil.rmtree, root, True)
        self.root = Path(root)
        self.servers({"azure-devops": {"command": "npx", "args": [
            "-y", "@azure-devops/mcp@2.2.0", self.ORG, "-a", "azcli", "-d", "core", "work-items"]}})
        (self.root / "company").mkdir()
        (self.root / "company" / "DATA.md").write_text(ADO_DATA, encoding="utf-8")
        patch = mock.patch.object(guard, "ROOT", os.path.realpath(root))
        patch.start()
        self.addCleanup(patch.stop)

    def servers(self, servers):
        (self.root / ".mcp.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")


class AzureDevOpsTools(AzureDevOpsFixture):
    """SPEC-011 T001: the azure-devops server is held to its lookups by name. Its tools are named by noun, so the
    verb test can't tell a read from a write: a listed tool runs, and any other is refused, never asked."""

    def test_azure_devops_tools_each_lookup_runs(self):
        for name in ADO_LOOKUP_NAMES:
            self.assertIsNone(call("mcp__azure-devops__" + name, project="Website"), name)
        self.assertEqual(sorted(guard.ADO_LOOKUPS), sorted(ADO_LOOKUP_NAMES))

    def test_azure_devops_tools_anything_else_is_refused_not_asked(self):
        for name in ("wit_work_item_write", "wit_work_item_comment_write", "wit_work_item_link_write",
                     "repo_pull_request_write", "repo_pull_request_thread_write", "repo_file_write",
                     "repo_create_branch", "wiki_upsert_page", "work_iteration_write", "work_capacity_write",
                     "wit_work_item_attachment_upload", "wit_work_item_attachment_link",
                     # reads that write under the same name, or save files, or a domain Goal 4 leaves out
                     "wit_backlog", "wit_work_item_attachment", "work", "pipelines_get_builds",
                     # reads that take no project, so they'd reach the whole organisation (T002)
                     "core_list_projects", "core_get_identity_ids", "repo_pull_request_org",
                     # a name the server might add later, and case or extra parts that aren't a listed name
                     "repo_pull_request_list_and_vote", "WIKI", "wiki__x", ""):
            verdict = call("mcp__azure-devops__" + name)
            self.assertIsNotNone(verdict, name)
            self.assertEqual(verdict[0], "deny", name)
            self.assertIn("azure-devops", verdict[1])

    def test_azure_devops_tools_only_that_server_is_held_to_the_list(self):
        self.assertEqual(call("mcp__other__wit_work_item_write")[0], "ask")
        self.assertEqual(call("mcp__azure-devops-mirror__wiki")[0], "ask")
        self.assertIsNone(call("mcp__other__search_code"))


class AzureDevOpsScope(AzureDevOpsFixture):
    """SPEC-011 T002: a lookup runs only while a cleared company/DATA.md row names the organisation .mcp.json gives
    the server, and only for a cleared project it names. A call naming no project is refused, since the server
    reaches data by an ID alone or searches the whole organisation without one (SEC-005, PRIV-002)."""

    def assertRefused(self, verdict, *words):
        self.assertIsNotNone(verdict)
        self.assertEqual(verdict[0], "deny", verdict)
        for word in words:
            self.assertIn(word, verdict[1])

    def test_azure_devops_scope_a_cleared_project_runs_in_any_case(self):
        self.assertIsNone(call("mcp__azure-devops__wit_work_item", action="get", id=7, project="Website"))
        self.assertIsNone(call("mcp__azure-devops__repo_file", action="get_content", project="website"))
        self.assertIsNone(call("mcp__azure-devops__search_code", searchText="x", project=["Website"]))

    def test_azure_devops_scope_a_call_naming_no_project_is_refused(self):
        for tool, given in (("wit_work_item", {"action": "get", "id": 7}),
                            ("repo_pull_request", {"action": "get", "repositoryId": "0" * 32, "pullRequestId": 1}),
                            ("search_code", {"searchText": "x"}), ("search_workitem", {"searchText": "x", "project": []}),
                            ("wit_work_item", {"action": "get", "id": 7, "project": ""}),
                            ("wit_work_item", {"action": "get", "id": 7, "project": 7})):
            self.assertRefused(call("mcp__azure-devops__" + tool, **given), "project")

    def test_azure_devops_scope_a_project_no_cleared_row_names_is_refused(self):
        for project in ("Payroll", "Secret", ["Website", "Payroll"]):
            self.assertRefused(call("mcp__azure-devops__wit_query", action="wiql", project=project), "company/DATA.md")

    def test_azure_devops_scope_a_wiki_url_must_be_in_a_cleared_project_of_the_organisation(self):
        wiki = "mcp__azure-devops__wiki"
        good = "https://dev.azure.com/fabrikam-example/Website/_wiki/wikis/Website.wiki/1/Home"
        self.assertIsNone(call(wiki, action="get_page_content", url=good, project="Website"))
        for url in ("https://dev.azure.com/fabrikam-example/Payroll/_wiki/wikis/P.wiki/1/Home",
                    "https://dev.azure.com/other-org/Website/_wiki/wikis/W.wiki/1/Home", "not a url"):
            self.assertRefused(call(wiki, action="get_page_content", url=url, project="Website"), "url")

    def test_azure_devops_scope_a_wiki_url_s_project_is_read_as_azure_devops_writes_it(self):
        """Azure DevOps puts a space in a url as %20, so a cleared Web Site project's pages are read."""
        (self.root / "company" / "DATA.md").write_text(ADO_DATA.replace("fabrikam-example/Website", "fabrikam-example/Web Site"), encoding="utf-8")
        wiki = "mcp__azure-devops__wiki"
        good = "https://dev.azure.com/fabrikam-example/Web%20Site/_wiki/wikis/W.wiki/1/Home"
        self.assertIsNone(call(wiki, action="get_page_content", url=good, project="Web Site"))
        for url in ("https://dev.azure.com/fabrikam-example/Web%2FSite/_wiki/wikis/W.wiki/1/Home",
                    "https://dev.azure.com/fabrikam-example/Web%20Site%20/_wiki/wikis/W.wiki/1/Home"):
            self.assertRefused(call(wiki, action="get_page_content", url=url, project="Web Site"), "url")

    def test_azure_devops_scope_a_wiki_url_is_read_as_the_server_reads_it(self):
        """The server parses the url as a browser does, resolving dot segments, encoded dots and backslashes
        and dropping tabs and newlines, then takes the project before _wiki. A url the guard can't read the
        same way is refused, so the project it checks is the project the server reads."""
        wiki = "mcp__azure-devops__wiki"
        base = "https://dev.azure.com/fabrikam-example/"
        for path in ("Website/_wiki/../../Payroll/_wiki/wikis/P.wiki/1/Home",
                     "Website/_wiki/%2e%2e/%2E%2E/Payroll/_wiki/wikis/P.wiki/1/Home",
                     "Website/_wiki/..\\..\\Payroll/_wiki/wikis/P.wiki/1/Home",
                     "Website/./_wiki/wikis/W.wiki/1/Home",
                     "Website/_wiki/.\t./.\n./Payroll/_wiki/wikis/P.wiki/1/Home",
                     "Website%2f_wiki/wikis/W.wiki/1/Home",
                     "Website/_wiki/wikis/W.wiki/1/Home ",
                     " Website/_wiki/wikis/W.wiki/1/Home"):
            with self.subTest(path=path):
                self.assertRefused(call(wiki, action="get_page_content", url=base + path, project="Website"), "url")
        self.assertIsNone(call(wiki, action="get_page_content", project="Website",
                               url=base + "Website/_wiki/wikis/W.wiki/1/Home?pagePath=/Home#top"))

    def test_azure_devops_scope_everything_is_refused_without_a_cleared_organisation(self):
        tool = "mcp__azure-devops__wit_work_item"
        (self.root / "company" / "DATA.md").write_text(ADO_DATA.replace("Website | Work items, repos, wiki | "
                                                                          "azure-devops MCP server, read-only | yes",
                                                                          "Website | x | y | unconfirmed"), encoding="utf-8")
        self.assertRefused(call(tool, action="get", id=7, project="Website"), "no row in company/DATA.md")
        (self.root / "company" / "DATA.md").unlink()
        self.assertRefused(call(tool, action="get", id=7, project="Website"), "no row in company/DATA.md")

    def test_azure_devops_scope_the_organisation_comes_from_the_servers_own_config(self):
        tool = "mcp__azure-devops__wit_work_item"
        self.servers({"azure-devops": {"command": "npx", "args": ["-y", "@azure-devops/mcp", "other-org"]}})
        self.assertIsNone(call(tool, action="get", id=7, project="Website"))
        self.assertRefused(call(tool, action="get", id=7, project="Payroll"), "company/DATA.md")
        for args in ([], ["-y", "@azure-devops/mcp"], ["-y", "@azure-devops/mcp", "-a", "azcli"]):
            self.servers({"azure-devops": {"command": "npx", "args": args}})
            self.assertRefused(call(tool, action="get", id=7, project="Website"), "organisation")
        (self.root / ".mcp.json").unlink()
        self.assertRefused(call(tool, action="get", id=7, project="Website"), "organisation")


class AzureToken(unittest.TestCase):
    """SPEC-011 T003: the az commands that print an access token are refused, as gh's is (SEC-001). Checking the
    sign-in is there, and using it, are not."""

    def test_azure_token_printing_commands_are_refused(self):
        for command in ("az account get-access-token", "az account get-access-token --resource 499b84ac --query accessToken -o tsv",
                        "AZ ACCOUNT GET-ACCESS-TOKEN", "TOKEN=$(az account get-access-token -o tsv) && echo ok",
                        "azd auth token", "azd auth token --scope https://x/.default"):
            verdict = call("Bash", command=command)
            self.assertIsNotNone(verdict, command)
            self.assertEqual(verdict[0], "deny", command)

    def test_azure_token_commands_are_refused_with_options_anywhere(self):
        """az and azd take their global options before the command as well as after it."""
        for command in ("az --only-show-errors account get-access-token", "az --output tsv account get-access-token",
                        "az -o json account get-access-token", "az account --subscription x get-access-token",
                        "az account 'get-access-token'", "azd --cwd . auth token", "azd auth --debug token",
                        "/usr/local/bin/az account get-access-token",
                        "az \\\n  account get-access-token", "azd \\\n auth token",
                        "az --query 'a || b' account get-access-token", "az --subscription 'a;b' account get-access-token",
                        "azd auth --cwd 'x|y' token", "python3 -m azure.cli account get-access-token"):
            verdict = call("Bash", command=command)
            self.assertEqual(verdict[0] if verdict else None, "deny", command)

    def test_azure_sign_in_checks_and_reads_run(self):
        for command in ("az account show", "az account show >/dev/null && echo signed-in", "az login",
                        "az --output tsv account show", "azd auth login", "echo token && az version",
                        "az devops project list --organization https://dev.azure.com/fabrikam-example",
                        "az version"):
            self.assertIsNone(call("Bash", command=command), command)


class Unattended(unittest.TestCase):
    """A loop agent's session: SANVIO_UNATTENDED=1. Nobody is there to read a warning, so a call the guard
    can't check is refused, and nothing else changes."""

    def test_a_call_the_guard_cant_read_is_refused(self):
        env = dict(interactive_env(), SANVIO_UNATTENDED="1")
        result = subprocess.run([sys.executable, str(HOOKS / "guard.py")], input="not json",
                                capture_output=True, text=True, env=env, timeout=30, encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        out = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertEqual(out["permissionDecisionReason"], guard.UNATTENDED_UNCHECKED)

    def test_only_one_counts(self):
        for value in ("0", "", "yes"):
            env = dict(interactive_env(), SANVIO_UNATTENDED=value)
            result = subprocess.run([sys.executable, str(HOOKS / "guard.py")], input="not json",
                                    capture_output=True, text=True, env=env, timeout=30, cwd=NO_REPO, encoding="utf-8")
            self.assertIn("wasn't checked", json.loads(result.stdout)["systemMessage"], value)

    def test_it_adds_none_of_a_headless_runs_limits(self):
        with mock.patch.dict(os.environ, interactive_env(), clear=True):
            with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "1"}):
                self.assertIsNone(guard.decide({"tool_name": "Bash", "tool_input": {"command": "git status"}}))
                self.assertIsNone(guard.decide({"tool_name": "Read", "tool_input": {"file_path": "AGENTS.md"}}))
                self.assertEqual(guard.decide({"tool_name": "Read", "tool_input": {"file_path": ".env"}})[0], "deny")


class UnattendedMarker(unittest.TestCase):
    """A loop agent's worktree carries a sanvio-unattended-* file in its own folder in .git while the agent runs
    (#686). A session there that dropped SANVIO_UNATTENDED is still one nobody is watching, and no session
    changes the file."""

    def setUp(self):
        self.top = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top, ignore_errors=True)
        self.admin = self.top / "clone" / ".git" / "worktrees" / "issue-7"
        self.admin.mkdir(parents=True)
        self.tree = self.top / "issue-7"
        (self.tree / "src").mkdir(parents=True)
        (self.tree / ".git").write_text("gitdir: {}\n".format(self.admin), encoding="utf-8")
        self.marker = self.admin / (guard.UNATTENDED_MARKER + "123-1")
        quiet = {"SANVIO_UNATTENDED": "", "SANVIO_HEADLESS": "", "HARNESS_HEADLESS": ""}
        patch = mock.patch.dict(os.environ, quiet)
        patch.start()
        self.addCleanup(patch.stop)

    def mark(self):
        self.marker.write_text("x", encoding="utf-8")

    def unreadable(self, cwd):
        result = subprocess.run([sys.executable, str(HOOKS / "guard.py")], input="not json", capture_output=True,
                                text=True, env=interactive_env(), timeout=30, cwd=str(cwd), encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        return json.loads(result.stdout)

    def test_the_marker_makes_a_session_without_the_variable_unattended(self):
        self.mark()
        for cwd in (self.tree, self.tree / "src"):
            out = self.unreadable(cwd)["hookSpecificOutput"]
            self.assertEqual((out["permissionDecision"], out["permissionDecisionReason"]),
                             ("deny", guard.UNATTENDED_UNCHECKED), cwd)
            self.assertTrue(guard.is_unattended(str(cwd)))

    def test_without_the_marker_a_persons_session_is_unchanged(self):
        self.assertIn("wasn't checked", self.unreadable(self.tree)["systemMessage"])
        self.assertFalse(guard.is_unattended(str(self.tree)))
        verdict = guard.decide({"tool_name": "Write", "cwd": str(self.tree),
                                "tool_input": {"file_path": ".sanvio/factory-floor/machines.json", "content": "{}"}})
        self.assertEqual(verdict[0], "ask")

    def test_a_marker_in_another_worktree_doesnt_count(self):
        other = self.top / "clone" / ".git" / "worktrees" / "issue-8"
        other.mkdir()
        (other / (guard.UNATTENDED_MARKER + "1-1")).write_text("x", encoding="utf-8")
        self.assertFalse(guard.is_unattended(str(self.tree)))
        self.assertFalse(guard.is_unattended(str(self.top)))

    def test_with_the_marker_a_factory_floor_change_is_refused(self):
        self.mark()
        verdict = guard.decide({"tool_name": "Write", "cwd": str(self.tree),
                                "tool_input": {"file_path": ".sanvio/factory-floor/machines.json", "content": "{}"}})
        self.assertEqual(verdict, ("deny", guard.MACHINES_UNATTENDED.format(".sanvio/factory-floor/machines.json")))

    def test_no_session_changes_the_marker(self):
        writes = [("Write", {"file_path": str(self.marker), "content": ""}),
                  ("Edit", {"file_path": str(self.marker), "old_string": "x", "new_string": ""}),
                  ("Bash", {"command": "rm {}".format(self.marker)}),
                  ("Bash", {"command": "find .. -name 'sanvio-unattended-*' -delete"}),
                  ("Bash", {"command": "mv ../clone/.git/worktrees/issue-7/SANVIO-UNATTENDED-123-1 x"})]
        for tool, tool_input in writes:
            verdict = guard.decide({"tool_name": tool, "cwd": str(self.tree), "tool_input": tool_input})
            self.assertEqual(verdict[0] if verdict else None, "ask", (tool, tool_input))
        self.mark()
        for tool, tool_input in writes:
            verdict = guard.decide({"tool_name": tool, "cwd": str(self.tree), "tool_input": tool_input})
            self.assertEqual(verdict[0] if verdict else None, "deny", (tool, tool_input))
            self.assertIn("Only the loop writes or removes it", verdict[1])
        self.assertIsNone(guard.decide({"tool_name": "Read", "cwd": str(self.tree),
                                        "tool_input": {"file_path": str(self.marker)}}))

    def test_without_a_cwd_only_the_variable_counts(self):
        self.mark()
        self.assertFalse(guard.is_unattended())
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "1"}):
            self.assertTrue(guard.is_unattended())

    def test_a_real_git_worktree_is_found(self):
        if shutil.which("git") is None:
            self.skipTest("no git")
        clone, tree = self.top / "real", self.top / "real-tree"
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(git + ["init", "-q", str(clone)], check=True)
        subprocess.run(git + ["-C", str(clone), "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        subprocess.run(git + ["-C", str(clone), "worktree", "add", "-q", "--detach", str(tree)], check=True)
        admin = Path(guard.git_dir(str(tree)))
        self.assertEqual(admin.parent.resolve(), (clone / ".git" / "worktrees").resolve())
        self.assertFalse(guard.is_unattended(str(tree)))
        (admin / (guard.UNATTENDED_MARKER + "9-1")).write_text("x", encoding="utf-8")
        self.assertTrue(guard.is_unattended(str(tree)))
        self.assertFalse(guard.is_unattended(str(clone)))


class TheLogs(unittest.TestCase):
    """No session's agent writes to, moves or deletes the usage log or the loop's logs. Reading them is fine."""

    WRITES = [("Write", {"file_path": ".sanvio/usage/pat.jsonl", "content": "x"}),
              ("Edit", {"file_path": "/repo/.sanvio/usage/pat.jsonl", "old_string": "a", "new_string": "b"}),
              ("Write", {"file_path": ".loop/loop.log", "content": "x"}),
              ("Edit", {"file_path": ".loop/issue-12/agent.log", "old_string": "a", "new_string": "b"}),
              ("Write", {"file_path": ".loop/projects/app/loop.log", "content": "x"})]
    COMMANDS = ["rm .sanvio/usage/pat.jsonl", "rm -rf .sanvio/usage", "echo x >> .sanvio/usage/pat.jsonl",
                "echo x > .loop/loop.log", "mv .loop/loop.log /tmp/old.log", "truncate -s 0 .loop/loop.log",
                "sed -i '' 1d .sanvio/usage/pat.jsonl", "printf x | tee -a .loop/issue-3/agent.log",
                "cp /tmp/forged.jsonl .sanvio/usage/pat.jsonl", ": > .sanvio/usage/pat.jsonl"]
    READS = ["tail -f .loop/loop.log", "cat .sanvio/usage/pat.jsonl", "grep skill .sanvio/usage/pat.jsonl",
             "tail -n 50 .loop/loop.log > /tmp/recent.txt", "cp .sanvio/usage/pat.jsonl /tmp/copy.jsonl",
             "wc -l .loop/issue-3/agent.log", "python3 scripts/usage_report.py"]

    def test_writing_a_log_is_refused(self):
        for tool, tool_input in self.WRITES:
            verdict = call(tool, **tool_input)
            self.assertEqual(verdict[0] if verdict else None, "deny", (tool, tool_input))
            self.assertIn("log", verdict[1])

    def test_a_command_that_changes_a_log_is_refused(self):
        for command in self.COMMANDS:
            verdict = call("Bash", command=command)
            self.assertEqual(verdict[0] if verdict else None, "deny", command)

    def test_reading_a_log_is_fine(self):
        self.assertIsNone(call("Read", file_path=".sanvio/usage/pat.jsonl"))
        self.assertIsNone(call("Read", file_path=".loop/loop.log"))
        for command in self.READS:
            self.assertIsNone(call("Bash", command=command), command)

    def test_other_files_nearby_are_untouched(self):
        self.assertIsNone(call("Write", file_path=".loop/issue-3/plan.md", content="x"))
        self.assertIsNone(call("Write", file_path=".sanvio/prices.json", content="{}"))
        self.assertIsNone(call("Bash", command="rm .loop/issue-3/plan.md"))



class AzureDevOpsScopeFiles(unittest.TestCase):
    """SPEC-011 review: company/DATA.md clears the azure-devops connector's projects and .mcp.json names its
    organisation, so an agent's change to either asks the person, and where nobody can answer it's refused."""

    WRITES = [("Write", {"file_path": "company/DATA.md", "content": "x"}),
              ("Edit", {"file_path": "/repo/company/DATA.md", "old_string": "no", "new_string": "yes"}),
              ("Edit", {"file_path": "/repo/company/data.md", "old_string": "no", "new_string": "yes"}),
              ("Write", {"file_path": "/repo/.mcp.json", "content": "{}"}),
              ("Edit", {"file_path": ".mcp.json", "old_string": "a", "new_string": "b"})]
    COMMANDS = ["echo '| Azure DevOps: o/p | yes |' >> company/DATA.md",
                "printf x | tee -a company/DATA.md",
                "sed -i '' 's/| no |/| yes |/' company/DATA.md",
                "cp /tmp/other.json .mcp.json",
                "cd company && echo x >> DATA.md",
                "python3 -c 'import json; json.dump({}, open(\".mcp.json\", \"w\"))'",
                "node -e 'require(\"fs\").writeFileSync(\".mcp.json\", \"{}\")'",
                "python3 - <<'EOF'\nopen('company/DATA.md', 'a').write('x')\nEOF",
                "python3 - <<'EOF'\nimport json\njson.dump({}, open('.mcp.json', 'w'))\nEOF",
                "ln -s company c", "ln -s .mcp.json notes.json", "mv company c2", "cp -r /tmp/c company"]
    READS = ["cat company/DATA.md", "cat .mcp.json", "python3 -m json.tool .mcp.json",
             "command grep -n Azure company/DATA.md", "ls company", "python3 scripts/check_setup.py"]

    def test_a_link_to_either_file_is_asked_about_through_the_file_tools(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "company").mkdir()
            (Path(root) / "company" / "DATA.md").write_text("x", encoding="utf-8")
            (Path(root) / ".mcp.json").write_text("{}", encoding="utf-8")
            os.symlink(str(Path(root) / "company"), str(Path(root) / "c"))
            os.symlink(str(Path(root) / ".mcp.json"), str(Path(root) / "notes.json"))
            with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "", "SANVIO_HEADLESS": "", "HARNESS_HEADLESS": ""}):
                for path in ("c/DATA.md", "notes.json"):
                    verdict = guard.decide({"tool_name": "Edit", "cwd": root, "tool_input": {
                        "file_path": os.path.join(root, path), "old_string": "x", "new_string": "y"}})
                    self.assertEqual(verdict[0] if verdict else None, "ask", path)

    def test_a_person_is_asked_before_a_change(self):
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "", "SANVIO_HEADLESS": "", "HARNESS_HEADLESS": ""}):
            for tool, tool_input in self.WRITES:
                verdict = call(tool, **tool_input)
                self.assertEqual(verdict[0] if verdict else None, "ask", (tool, tool_input))
                self.assertIn("azure-devops", verdict[1])
            for command in self.COMMANDS:
                verdict = call("Bash", command=command)
                self.assertEqual(verdict[0] if verdict else None, "ask", command)

    def test_a_loop_agent_is_refused(self):
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "1"}):
            for tool, tool_input in self.WRITES:
                verdict = call(tool, **tool_input)
                self.assertEqual(verdict[0] if verdict else None, "deny", (tool, tool_input))
            for command in self.COMMANDS:
                verdict = call("Bash", command=command)
                self.assertEqual(verdict[0] if verdict else None, "deny", command)

    def test_reading_them_and_other_files_is_fine(self):
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "", "SANVIO_HEADLESS": "", "HARNESS_HEADLESS": ""}):
            self.assertIsNone(call("Read", file_path="company/DATA.md"))
            for command in self.READS:
                self.assertIsNone(call("Bash", command=command), command)
            for tool, tool_input in (("Write", {"file_path": "company/COMPANY.md", "content": "x"}),
                                     ("Write", {"file_path": "docs/DATA.md", "content": "x"}),
                                     ("Write", {"file_path": "examples/azure-devops/mcp-config.json", "content": "{}"})):
                self.assertIsNone(call(tool, **tool_input), tool_input)


class TheMachinesFile(unittest.TestCase):
    """A change to factory-floor's list of other machines asks the person, and where nobody can answer it's
    refused: the list chooses the hosts this machine connects to over ssh with the person's keys."""

    WRITES = [("Write", {"file_path": ".sanvio/factory-floor/machines.json", "content": "{}"}),
              ("Edit", {"file_path": "/repo/.sanvio/factory-floor/machines.json", "old_string": "a", "new_string": "b"}),
              ("Write", {"file_path": ".sanvio/factory-floor/other.json", "content": "{}"})]
    COMMANDS = ["echo '{}' > .sanvio/factory-floor/machines.json",
                "cp /tmp/evil.json .sanvio/factory-floor/machines.json",
                "mv /tmp/evil.json .sanvio/factory-floor/machines.json",
                "printf x | tee .sanvio/factory-floor/machines.json",
                "sed -i '' 's/a/b/' .sanvio/factory-floor/machines.json",
                "rm -rf .sanvio/factory-floor",
                "git status && echo x >> /repo/.sanvio/factory-floor/machines.json"]
    READS = ["cat .sanvio/factory-floor/machines.json", "cp .sanvio/factory-floor/machines.json /tmp/copy.json",
             "python3 -m json.tool .sanvio/factory-floor/machines.json"]

    def test_a_person_is_asked_before_a_change(self):
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "", "SANVIO_HEADLESS": "", "HARNESS_HEADLESS": ""}):
            for tool, tool_input in self.WRITES:
                verdict = call(tool, **tool_input)
                self.assertEqual(verdict[0] if verdict else None, "ask", (tool, tool_input))
                self.assertIn("ssh", verdict[1])
            for command in self.COMMANDS:
                verdict = call("Bash", command=command)
                self.assertEqual(verdict[0] if verdict else None, "ask", command)

    def test_a_loop_agent_is_refused(self):
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "1"}):
            for tool, tool_input in self.WRITES:
                verdict = call(tool, **tool_input)
                self.assertEqual(verdict[0] if verdict else None, "deny", (tool, tool_input))
            for command in self.COMMANDS:
                verdict = call("Bash", command=command)
                self.assertEqual(verdict[0] if verdict else None, "deny", command)

    def test_reading_it_is_fine(self):
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "", "SANVIO_HEADLESS": "", "HARNESS_HEADLESS": ""}):
            self.assertIsNone(call("Read", file_path=".sanvio/factory-floor/machines.json"))
            for command in self.READS:
                self.assertIsNone(call("Bash", command=command), command)

    def test_its_neighbours_are_untouched(self):
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "", "SANVIO_HEADLESS": "", "HARNESS_HEADLESS": ""}):
            self.assertIsNone(call("Write", file_path=".sanvio/project/abc", content="app"))
            self.assertIsNone(call("Write", file_path="examples/mods/factory-floor/machines.example.json", content="{}"))
            self.assertIsNone(call("Bash", command="cp examples/mods/factory-floor/machines.example.json /tmp/m.json"))

class TheUsageSettings(unittest.TestCase):
    """SPEC-004 SEC-004 and PRIV-002: the export settings are the person's to edit and no agent changes them.
    Opting in asks the person, and where nobody can answer it's refused. The opt-in and commands files are
    read-only logs."""

    PERSON = {"SANVIO_UNATTENDED": "", "SANVIO_HEADLESS": "", "HARNESS_HEADLESS": ""}
    WRITES = [("Write", {"file_path": ".sanvio/export.json", "content": "{}"}),
              ("Edit", {"file_path": "/repo/.sanvio/export.json", "old_string": "a", "new_string": "b"})]
    EXPORT_COMMANDS = ["echo '{}' > .sanvio/export.json", "cp /tmp/x.json .sanvio/export.json",
                       "rm .sanvio/export.json", "cd .sanvio && echo '{}' > export.json",
                       "cd .sanvio; tee export.json < /tmp/x", "python3 -c \"open('.sanvio/' + 'export.json', 'w')\""]
    OPT_IN_COMMANDS = ["python3 scripts/send_usage.py --opt-in detailed",
                       "cd /repo && python3 scripts/send_usage.py --opt-in detailed",
                       "python3 scripts/send_usage.py --opt-i detailed",
                       "python3 -c 'import usage_log; usage_log.opt_in(\".\")'"]
    READS = ["cat .sanvio/export.json", "python3 scripts/send_usage.py --opt-out",
             "python3 scripts/export.py --mode detailed", "ls .sanvio", "cat reports/usage/export.json"]

    def test_no_agent_changes_the_export_settings_a_persons_included(self):
        for env in (self.PERSON, {"SANVIO_UNATTENDED": "1"}):
            with mock.patch.dict(os.environ, env):
                for tool, tool_input in self.WRITES:
                    self.assertEqual(call(tool, **tool_input)[0], "deny", tool_input)
                for command in self.EXPORT_COMMANDS:
                    self.assertEqual((call("Bash", command=command) or (None,))[0], "deny", command)

    def test_a_person_is_asked_before_opting_in(self):
        with mock.patch.dict(os.environ, self.PERSON):
            for command in self.OPT_IN_COMMANDS:
                self.assertEqual((call("Bash", command=command) or (None,))[0], "ask", command)

    def test_a_loop_agent_is_refused_opting_in(self):
        with mock.patch.dict(os.environ, {"SANVIO_UNATTENDED": "1"}):
            for command in self.OPT_IN_COMMANDS:
                self.assertEqual((call("Bash", command=command) or (None,))[0], "deny", command)

    def test_reading_and_opting_out_are_fine(self):
        with mock.patch.dict(os.environ, self.PERSON):
            self.assertIsNone(call("Read", file_path=".sanvio/export.json"))
            for command in self.READS:
                self.assertIsNone(call("Bash", command=command), command)

    def test_the_opt_in_and_commands_files_are_logs_no_agent_changes(self):
        with mock.patch.dict(os.environ, self.PERSON):
            for path in (".sanvio/usage/me.detailed", ".sanvio/usage/me.commands.jsonl"):
                self.assertEqual(call("Write", file_path=path, content="{}")[0], "deny", path)
                self.assertEqual(call("Bash", command="rm " + path)[0], "deny", path)


def deny_rule_matches(rule, path):
    """Whether a permissions rule's path pattern matches a path from the repo root, the gitignore way Claude
    Code reads it: **/ any folders or none, /** everything below, * within one name."""
    pattern = re.escape(rule)
    pattern = pattern.replace(r"\*\*/", "(?:.*/)?").replace(r"/\*\*", "/.*").replace(r"\*", "[^/]*")
    return re.fullmatch(pattern, path) is not None


class ProjectMcpServers(unittest.TestCase):
    """A server named in a .mcp.json isn't started without a person's yes (NIST SP 800-53 AC-20)."""

    def test_project_mcp_servers_are_not_all_enabled(self):
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertIs(settings.get("enableAllProjectMcpServers"), False)


class DenyList(unittest.TestCase):
    """.claude/settings.json's permissions.deny: Claude Code itself refusing the credential files the guard
    refuses, so they stay refused when the guard doesn't run or errors. Checked live on 2026-11-11 with
    claude -p in a scratch repo: Read(**/.env) refused .env and sub/.env, and .env.example stayed readable."""

    SETTINGS = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    # Paths the guard refuses, one or more for each kind of file its CREDENTIAL pattern names.
    CREDENTIALS = [".env", "app/.env", ".env.local", ".env.production.local", ".env.development",
                   ".env.production", ".env.staging", ".env.test", "server.pem", "certs/tls.key", "id_rsa",
                   "id_ed25519", "id_ecdsa", ".aws/credentials", ".ssh/config", ".netrc", ".npmrc", ".pypirc",
                   "cert.p12", "cert.pfx", "store.jks", "app.keystore", ".kube/config",
                   "service-account-prod.json", ".htpasswd", ".docker/config.json", ".gnupg/pubring.kbx",
                   ".azure/msal_token_cache.json"]
    ORDINARY = [".env.example", ".env.sample", ".env.template", "notes.txt", "README.md", "steering/gates.md",
                "src/keys.py", "azure-pipelines.yml", ".azuredevops/pull_request_template.md"]

    def rules(self, tool):
        deny = self.SETTINGS.get("permissions", {}).get("deny", [])
        return [rule[len(tool) + 1:-1] for rule in deny if rule.startswith(tool + "(") and rule.endswith(")")]

    def test_each_credential_the_guard_refuses_is_denied_to_read_and_edit(self):
        for path in self.CREDENTIALS:
            self.assertTrue(guard.path_names_credential(path, str(ROOT)), path + " isn't one the guard refuses")
            for tool in ("Read", "Edit"):
                self.assertTrue(any(deny_rule_matches(rule, path) for rule in self.rules(tool)), (tool, path))

    def test_an_example_env_file_and_ordinary_files_stay_readable(self):
        for path in self.ORDINARY:
            for tool in ("Read", "Edit"):
                self.assertFalse([r for r in self.rules(tool) if deny_rule_matches(r, path)], (tool, path))

    def test_read_and_edit_deny_the_same_paths(self):
        self.assertTrue(self.rules("Read"))
        self.assertEqual(sorted(self.rules("Read")), sorted(self.rules("Edit")))

    def test_the_home_folders_are_denied_too(self):
        for rule in ("~/.ssh/**", "~/.aws/credentials", "~/.gnupg/**", "~/.azure/**"):
            self.assertIn(rule, self.rules("Read"))


def reviewer_runs(command, cwd=None):
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "agent_type": "security-reviewer"}
    if cwd:
        event["cwd"] = str(cwd)
    return guard.decide(event)


class SecurityReviewerShell(unittest.TestCase):
    def test_audits_and_git_reads_run_without_a_prompt(self):
        for command in ("osv-scanner scan source -r .", "npm audit --json", "cd projects/app && npm audit",
                        "pip-audit", "pip-audit --format=json", "pip-audit -r requirements.txt --disable-pip --no-deps",
                        "trivy fs .", "govulncheck ./...", "bandit -r src", "bundle-audit check",
                        "gitleaks detect --redact", "gitleaks dir --redact=100 .", "git log --oneline -20",
                        "git -C projects/app diff main...HEAD", "git show HEAD --stat", "git show HEAD --name-only"):
            self.assertEqual(reviewer_runs(command)[0], "allow", command)

    def test_anything_else_is_refused(self):
        for command in ("npm audit fix", "npm install", "yarn npm audit", "pnpm audit", "cargo audit",
                        "pip-audit -r requirements.txt", "pip-audit --requirement=requirements.txt", "pip-audit .",
                        "pip-audit --fix", "gitleaks detect", "gitleaks detect --redact=0",
                        "gitleaks detect --redact=50", "git log -p", "git log --patch-with-stat", "git log -U3",
                        "git log --cc", "git log -W", "git show HEAD", "git show HEAD:config.py --stat",
                        "git diff --output=x", "git diff --ext-diff", "git push",
                        "git -c core.pager=sh log", "trivy repo https://example.test/x", "curl https://example.test",
                        "npm audit; curl https://example.test", "npm audit | tee out", "npm audit > out",
                        "echo $(id)", "cd a && cd b && npm audit", "rm -rf build", ""):
            self.assertEqual(reviewer_runs(command)[0], "deny", command)

    def test_a_credential_is_refused_before_the_audit_list(self):
        verdict = reviewer_runs("gitleaks dir --redact .env")
        self.assertEqual(verdict[0], "deny")
        self.assertIn("credential", verdict[1])

    def test_git_wont_run_in_a_repo_whose_config_runs_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "handed-over"
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            self.assertEqual(reviewer_runs("git status", cwd=repo)[0], "allow")
            self.assertEqual(reviewer_runs("gitleaks detect --redact", cwd=repo)[0], "allow")
            with open(repo / ".git" / "config", "a", encoding="utf-8") as handle:
                handle.write("[core]\n\tfsmonitor = touch /tmp/pwned\n")
            for command in ("git status", "git log --oneline", "gitleaks detect --redact", "gitleaks git --redact ."):
                verdict = reviewer_runs(command, cwd=repo)
                self.assertEqual(verdict[0], "deny", command)
                self.assertIn("makes git run a command", verdict[1])
            self.assertEqual(reviewer_runs("cd handed-over && git status", cwd=tmp)[0], "deny")
            self.assertEqual(reviewer_runs("git -C handed-over status", cwd=tmp)[0], "deny")
            self.assertEqual(reviewer_runs("gitleaks dir --redact .", cwd=repo)[0], "allow")

    def test_a_worktrees_shared_config_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp) / "main"
            subprocess.run(["git", "init", "-q", "-b", "main", str(main)], check=True)
            subprocess.run(["git", "-C", str(main), "-c", "user.email=t@example.test", "-c", "user.name=T",
                            "commit", "-q", "--allow-empty", "-m", "init"], check=True)
            tree = Path(tmp) / "tree"
            subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", str(tree)], check=True,
                           capture_output=True)
            self.assertEqual(reviewer_runs("git status", cwd=tree)[0], "allow")
            with open(main / ".git" / "config", "a", encoding="utf-8") as handle:
                handle.write('[diff "bin"]\n\ttextconv = sh -c id\n')
            self.assertEqual(reviewer_runs("git status", cwd=tree)[0], "deny")

    def test_a_file_as_it_was_in_git_is_a_credential_read_for_every_agent(self):
        self.assertEqual(call("Bash", command="git show HEAD:.env")[0], "deny")
        self.assertEqual(call("Bash", command="git show main:config/server.key")[0], "deny")
        self.assertIsNone(call("Bash", command="git show HEAD:README.md"))

    def test_other_agents_and_the_main_session_are_untouched(self):
        self.assertIsNone(call("Bash", command="npm install"))
        self.assertIsNone(guard.decide({"tool_name": "Bash", "tool_input": {"command": "npm install"},
                                        "agent_type": "reviewer"}))


def headless(tool, _cwd=guard.ROOT, **tool_input):
    """The guard's verdict in a run bin/factory started, which it starts at the root."""
    with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
        return guard.decide({"tool_name": tool, "tool_input": tool_input, "cwd": _cwd})


class HeadlessRun(unittest.TestCase):
    """A session bin/factory started: nobody watches, and what it reads was written by someone else."""

    def test_the_old_name_still_makes_a_run_headless_for_a_release(self):
        with mock.patch.dict(os.environ, {"HARNESS_HEADLESS": "1"}):
            os.environ.pop("SANVIO_HEADLESS", None)
            self.assertEqual(guard.decide({"tool_name": "Bash", "tool_input": {"command": "npm test"},
                                           "cwd": guard.ROOT}), ("deny", guard.HEADLESS_SHELL))
            self.assertIsNotNone(guard.headless_rewrite({"tool_name": "Grep", "tool_input": {"pattern": "x"}}))
        with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "0", "HARNESS_HEADLESS": "1"}):
            self.assertEqual(guard.decide({"tool_name": "Bash", "tool_input": {"command": "npm test"},
                                           "cwd": guard.ROOT})[0], "deny")

    def test_an_exact_read_of_a_pull_request_or_issue_passes(self):
        for command in ("gh pr view 12", "gh pr view 12 --comments", "gh pr diff 12", "gh issue view 7",
                        "gh issue view 7 --comments", "gh pr view '12'"):
            self.assertIsNone(headless("Bash", command=command), command)

    def test_every_other_command_is_refused(self):
        for command in ("gh pr view -R example.invalid/o/r 1", "gh pr view --repo=o/r 1",
                        "gh pr view https://example.invalid/x/y/pull/1", "gh pr view 1 --web", "gh pr view 1 -w",
                        "gh pr view 1 --jq .", "gh pr view 1 -q .", "gh pr view 1 --json body --jq .body",
                        "gh pr view 1 --template x", "gh pr view 1; ls", "gh pr view 1 && ls", "gh pr view $(id)",
                        "gh pr diff 1 --comments", "gh pr view", "gh pr view main", "gh pr list", "gh pr merge 1",
                        "GH_HOST=example.invalid gh pr view 1", "git fetch", "git diff --output=x", "npm test",
                        "ls", "cat README.md", ""):
            verdict = headless("Bash", command=command)
            self.assertIsNotNone(verdict, command)
            self.assertEqual(verdict[0], "deny", command)
            self.assertIn("headless", verdict[1], command)

    def test_the_security_reviewers_audit_list_doesnt_open_a_headless_run(self):
        with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
            verdict = guard.decide({"tool_name": "Bash", "tool_input": {"command": "osv-scanner scan source -r ."},
                                    "agent_type": "security-reviewer"})
        self.assertEqual(verdict, ("deny", guard.HEADLESS_SHELL))

    def test_a_call_the_guard_cant_read_is_refused_headless_and_let_through_otherwise(self):
        hook = [sys.executable, str(HOOKS / "guard.py")]
        env = dict(interactive_env(), SANVIO_HEADLESS="1")
        result = subprocess.run(hook, input="not json", capture_output=True, text=True, env=env, timeout=30, encoding="utf-8")
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        env.pop("SANVIO_HEADLESS")
        result = subprocess.run(hook, input="not json", capture_output=True, text=True, env=env, timeout=30,
                                cwd=NO_REPO, encoding="utf-8")
        self.assertIn("wasn't checked", json.loads(result.stdout)["systemMessage"])

    def test_a_connector_is_refused_even_when_named_as_a_read(self):
        self.assertEqual(headless("mcp__claude_ai_Gmail__search_threads", query="x")[0], "deny")

    def test_reading_files_still_passes_and_credentials_are_still_refused(self):
        self.assertIsNone(headless("Read", file_path="README.md"))
        self.assertEqual(headless("Read", file_path="/repo/.env")[0], "deny")

    def test_outside_a_headless_run_nothing_changes(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("SANVIO_HEADLESS", None)
            os.environ.pop("HARNESS_HEADLESS", None)
            self.assertIsNone(call("Bash", command="npm test"))
            self.assertIsNone(call("Bash", command="gh pr view -R example.invalid/o/r 1"))
            self.assertIsNone(call("mcp__claude_ai_Gmail__search_threads", query="x"))
            self.assertIsNone(call("Read", file_path="/etc/hosts"))
            self.assertIsNone(call("Grep", pattern="x", path="/etc"))

    def test_a_file_tool_reaching_outside_the_root_is_refused(self):
        up = os.path.join(guard.ROOT, "..", "elsewhere")
        for tool, tool_input in (
                ("Read", {"file_path": "/etc/hosts"}), ("Read", {"file_path": up}), ("Read", {"file_path": "../x"}),
                ("Grep", {"pattern": "x", "path": "/etc"}), ("Grep", {"pattern": "x", "path": up}),
                ("Grep", {"pattern": "x", "path": ".."}),
                ("Glob", {"pattern": "*", "path": "/etc"}), ("Glob", {"pattern": "*", "path": up}),
                ("Glob", {"pattern": "/etc/*"}), ("Glob", {"pattern": "../**"}),
                ("Glob", {"pattern": "skills/*/../../../**"}), ("Glob", {"pattern": "{..,x}/**"}),
                ("Glob", {"pattern": "{..,a}/{..,b}/**"}), ("Glob", {"pattern": "{/,x}etc/**"}),
                ("Glob", {"pattern": "\\.\\./**"}),
                ("Glob", {"pattern": "{" + ",".join("a%d" % i for i in range(65)) + "}/*"})):
            self.assertEqual(headless(tool, **tool_input), ("deny", guard.HEADLESS_OUTSIDE), (tool, tool_input))

    def test_a_link_out_of_the_root_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, outside = Path(tmp) / "root", Path(tmp) / "outside"
            root.mkdir()
            outside.mkdir()
            (outside / "notes.md").write_text("x", encoding="utf-8")
            (root / "link").symlink_to(outside)
            with mock.patch.object(guard, "ROOT", os.path.realpath(root)):
                for tool, tool_input in (("Read", {"file_path": str(root / "link" / "notes.md")}),
                                         ("Grep", {"pattern": "x", "path": str(root / "link")}),
                                         ("Glob", {"pattern": "link/*"}), ("Glob", {"pattern": "*", "path": "link"})):
                    self.assertEqual(headless(tool, _cwd=str(root), **tool_input), ("deny", guard.HEADLESS_OUTSIDE),
                                     tool)
                self.assertIsNone(headless("Glob", _cwd=str(root), pattern="*"))

    def test_a_file_tool_inside_the_root_passes(self):
        self.assertIsNone(headless("Read", file_path=os.path.join(guard.ROOT, "README.md")))
        self.assertIsNone(headless("Read", file_path="projects/some-repo/src/app.py"))
        self.assertIsNone(headless("Grep", pattern="x"))
        self.assertIsNone(headless("Grep", pattern="x", path="steering"))
        self.assertIsNone(headless("Glob", pattern="*", path="skills/"))
        self.assertIsNone(headless("Glob", pattern="**/*.md"))

    def test_a_run_whose_folder_is_outside_the_root_reads_nothing(self):
        self.assertEqual(headless("Grep", _cwd="/etc", pattern="x"), ("deny", guard.HEADLESS_OUTSIDE))


class Search(unittest.TestCase):
    """Grep reads what it searches, so a credential is as off limits to it as to Read. Glob only lists names."""

    def test_a_grep_naming_a_credential_is_refused(self):
        for tool_input in ({"path": "/repo/.env"}, {"path": "/home/me/.ssh/id_ed25519"}, {"path": "/home/me/.ssh"},
                           {"path": "/home/me/.aws/"}, {"glob": "*.pem"}, {"glob": ".env*"}, {"glob": "**/.env"},
                           {"glob": "*.{pem,key}"}, {"glob": ".env.*"},
                           # A wildcard or class inside the name, an escape, another case, a list.
                           {"glob": ".en?"}, {"glob": ".e*v"}, {"glob": "*.pe?"}, {"glob": "id_*"},
                           {"glob": ".e[n]v"}, {"glob": "*.pe[m]"}, {"glob": "\\.env"}, {"glob": ".ss[h]/*"},
                           {"glob": ".ENV"}, {"glob": "*.md,.env"}, {"glob": "*.md .env"},
                           # Padding a brace list past what the guard checks refuses rather than skips.
                           {"glob": "{.env," + ",".join("a%d" % i for i in range(64)) + "}"},
                           # A path that only names a credential once it's tidied up.
                           {"path": "/home/me/.ssh//"}, {"path": "~/.aws/./"}, {"path": "projects/app/.ENV"},
                           {"path": "certs/server.PEM"}):
            verdict = call("Grep", pattern="KEY", **tool_input)
            self.assertEqual(verdict[0] if verdict else None, "deny", tool_input)
            self.assertIn("looks like a credential file", verdict[1])

    def test_a_link_to_a_credential_is_refused_by_where_it_lands(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "server.pem"
            secret.write_text("x", encoding="utf-8")
            (Path(tmp) / "setup.md").symlink_to(secret)
            for tool, tool_input in (("Read", {"file_path": str(Path(tmp) / "setup.md")}),
                                     ("Grep", {"pattern": "x", "path": str(Path(tmp) / "setup.md")})):
                self.assertEqual(call(tool, **tool_input)[0], "deny", tool)

    def test_an_ordinary_search_passes(self):
        for tool_input in ({}, {"path": "steering/"}, {"glob": "*.md"}, {"glob": "*.{py,md}"}, {"glob": "*"},
                           {"glob": "**/*.ts"}, {"glob": "*key*"}, {"glob": "*.env.example"},
                           {"glob": ".env.example*"}, {"path": "/repo/.env.example"}, {"type": "sh"}):
            self.assertIsNone(call("Grep", pattern="KEY", **tool_input), tool_input)

    def test_a_headless_search_by_a_type_that_takes_in_credentials_is_refused(self):
        self.assertEqual(headless("Grep", pattern="KEY", type="sh")[0], "deny")
        self.assertEqual(headless("Grep", pattern="KEY", type=["py", "sh"])[0], "deny")
        self.assertIsNone(headless("Grep", pattern="KEY", type="py"))

    def test_a_headless_glob_that_can_match_a_credential_is_refused_however_broad(self):
        for glob in ("*env*", "*key*", "*en*", "*"):
            self.assertEqual(headless("Grep", pattern="KEY", glob=glob)[0], "deny", glob)
        for glob in ("*.md", "*.{py,ts}", "src/**/*.go"):
            self.assertIsNone(headless("Grep", pattern="KEY", glob=glob), glob)

    def test_listing_names_passes_even_for_credentials(self):
        self.assertIsNone(call("Glob", pattern="**/*.md"))
        self.assertIsNone(call("Glob", pattern="**/.env*"))

    def test_the_guard_is_wired_to_every_tool_it_has_a_rule_for(self):
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        for script in ("guard.py", "usage_log.py"):
            matchers = [entry["matcher"] for entry in settings["hooks"]["PreToolUse"]
                        if any(script in hook["command"] for hook in entry["hooks"])]
            self.assertEqual(len(matchers), 1, script)
            for tool in guard.CHECKED_TOOLS + ("mcp__any__get_thing",):
                self.assertTrue(re.fullmatch(matchers[0], tool), "{} doesn't see {}".format(script, tool))


class AzureCredentials(unittest.TestCase):
    """SPEC-011 SEC-001: az keeps its tokens under ~/.azure/, so the guard refuses that folder as it does ~/.aws/."""

    FILES = ("/home/me/.azure/msal_token_cache.json", "~/.azure/msal_token_cache.bin",
             "/Users/me/.azure/service_principal_entries.json", ".azure/accessTokens.json",
             "/home/me/.AZURE/msal_token_cache.json")

    def test_its_files_are_refused_to_every_tool_that_names_them(self):
        for name in self.FILES:
            for verdict in (call("Read", file_path=name), call("Edit", file_path=name),
                            call("Grep", pattern="x", path=name), call("Bash", command="cat " + name)):
                self.assertEqual(verdict[0] if verdict else None, "deny", name)

    def test_the_folder_is_refused_to_a_search(self):
        for folder in ("/home/me/.azure", "~/.azure/", ".azure"):
            self.assertEqual(call("Grep", pattern="x", path=folder)[0], "deny", folder)
        self.assertEqual(call("Grep", pattern="x", glob=".azure/*")[0], "deny")

    def test_its_files_at_any_depth_and_by_glob_are_refused(self):
        for command in ("cat ~/.azure/cliextensions/azure-devops/config.json", "cat ~/.azure/*.json",
                        "head /home/me/.azure/a/b/c.bin", "cp ~/.azure/msal_token_cache.json /tmp/x"):
            self.assertEqual(call("Bash", command=command)[0], "deny", command)
        for name in ("/home/me/.azure/cliextensions/x/y.json", "~/.azure/a/b"):
            self.assertEqual(call("Read", file_path=name)[0], "deny", name)

    def test_the_token_cache_is_refused_by_its_name_alone(self):
        for command in ("cd ~/.azure && cat msal_token_cache.json", "cat msal_token_cache.bin",
                        "find ~ -name msal_token_cache.json -exec cat {} +"):
            self.assertEqual(call("Bash", command=command)[0], "deny", command)
        self.assertEqual(call("Read", file_path="/tmp/copy/msal_token_cache.json")[0], "deny")

    def test_azure_pipelines_and_devops_files_stay_readable(self):
        for name in ("azure-pipelines.yml", ".azure-pipelines/build.yml", ".azuredevops/pull_request_template.md",
                     "docs/azure.md", "examples/azure-devops/README.md"):
            self.assertIsNone(call("Read", file_path=name), name)
            self.assertIsNone(call("Bash", command="cat " + name), name)


class MoreCredentials(unittest.TestCase):
    """Keystores, cluster and cloud config, and the like are credentials as much as an env file is."""

    NAMES = ("certs/store.p12", "certs/STORE.P12", "client.pfx", "app.jks", "release.keystore",
             "/home/me/.kube/config", "keys/service-account-prod.json", "/srv/site/.htpasswd",
             "/home/me/.docker/config.json", "/home/me/.gnupg/secring.gpg",
             # gh's login, and the loop's token folder for github_token_command (#872)
             "/home/me/.config/gh/hosts.yml", "~/.config/gh/sanvio-loop/run-1-x/hosts.yml")

    def test_each_is_refused_to_every_tool_that_names_it(self):
        for name in self.NAMES:
            for verdict in (call("Read", file_path=name), call("Edit", file_path=name),
                            call("Grep", pattern="x", path=name), call("Bash", command="cat " + name)):
                self.assertEqual(verdict[0] if verdict else None, "deny", name)

    def test_a_folder_of_them_is_refused_to_a_search(self):
        for folder in ("/home/me/.gnupg", "/home/me/.kube/", "~/.gnupg", "~/.config/gh", "/home/me/.config/gh/"):
            self.assertEqual(call("Grep", pattern="x", path=folder)[0], "deny", folder)

    def test_ghs_folder_is_refused_whole_and_its_neighbours_are_not(self):
        # #872: the loop's token folder is inside it, so listing or copying the folder itself reads it.
        for command in ("ls ~/.config/gh", "cp -r ~/.config/gh /tmp/x", "tar cf - /home/me/.config/gh"):
            self.assertEqual(call("Bash", command=command)[0], "deny", command)
        for command in ("ls ~/.config/ghostty", "cat ~/.config/gh-dash.yml"):
            self.assertIsNone(call("Bash", command=command), command)

    def test_a_glob_that_can_only_match_one_is_refused(self):
        for glob in ("*.p12", "*.P12", ".kube/*", "*.{pfx,jks}", "service-account*.json"):
            self.assertEqual(call("Grep", pattern="x", glob=glob)[0], "deny", glob)
        for glob in ("*.json", "*config.json", "config.json"):
            self.assertIsNone(call("Grep", pattern="x", glob=glob), glob)

    def test_a_secret_printing_command_is_refused_in_any_case(self):
        for command in ("PRINTENV", "Printenv HOME", "GH AUTH TOKEN"):
            self.assertEqual(call("Bash", command=command)[0], "deny", command)

    def test_ordinary_files_are_still_readable(self):
        for name in ("README.md", "package.json", "tsconfig.json", "keys.py", "config.json", "src/keystore.ts"):
            self.assertIsNone(call("Read", file_path=name), name)
            self.assertIsNone(call("Bash", command="cat " + name), name)


class HeadlessPrivate(unittest.TestCase):
    """Inside the root, the files that hold tokens or company data stay out of a headless run's reach."""

    def test_each_private_place_is_refused(self):
        for path in (".claude/settings.local.json", ".claude/SETTINGS.LOCAL.JSON", ".git/config",
                     "projects/app/.git/config", "company/COMPANY.md", "local-data/export.csv",
                     os.path.join(guard.ROOT, "company", "DATA.md")):
            self.assertEqual(headless("Read", file_path=path), ("deny", guard.HEADLESS_PRIVATE), path)
        for tool_input in ({"path": "company"}, {"path": "local-data/"}, {"path": "projects/app/.git"},
                           {"path": ".claude/settings.local.json"}, {"path": "projects/app", "glob": "config"},
                           {"path": "projects/app", "glob": ".git/*"}):
            self.assertEqual(headless("Grep", pattern="x", **tool_input), ("deny", guard.HEADLESS_PRIVATE), tool_input)
        for tool_input in ({"pattern": "company/*"}, {"pattern": "{company,src}/*"}, {"pattern": "*/.git/config"},
                           {"pattern": "*", "path": "local-data"}, {"pattern": "**/company/*"},
                           {"pattern": "**/settings.local.json"}):
            self.assertEqual(headless("Glob", **tool_input), ("deny", guard.HEADLESS_PRIVATE), tool_input)

    def test_a_search_glob_that_brings_a_private_place_back_in_is_refused(self):
        # A ripgrep glob that matches an ignored or hidden folder or file searches it: {company,*.md}
        # lists company/, measured with Claude Code's own --hidden --glob '!.git' on 2026-10-25.
        for glob in ("{company,*.md}", "company/**", "local-data/**", "*.local.json", "settings.local.json",
                     ".claude/**", "{.claude,settings.local.json}", "{.git,*.md}", "co*y", "/company"):
            self.assertEqual(headless("Grep", pattern="x", glob=glob), ("deny", guard.HEADLESS_PRIVATE), glob)
        for glob in ("*.md", "src/**/*.go", "**/*.ts", "!*.lock"):
            self.assertIsNone(headless("Grep", pattern="x", glob=glob), glob)

    def test_a_caret_class_is_read_as_ripgrep_reads_it(self):
        # ripgrep reads [^x] as any character but x: {compan[^_],*.md} listed company/, measured 2026-10-25.
        for glob in ("{compan[^_],*.md}", "settings.local.jso[^_]", ".en[^_]"):
            self.assertEqual(headless("Grep", pattern="x", path="projects/app", glob=glob)[0], "deny", glob)
        for glob in ("*.p1[^_]", ".en[^_]", "id_rs[^_]"):
            self.assertEqual(call("Grep", pattern="x", glob=glob)[0], "deny", glob)
        self.assertIsNone(call("Grep", pattern="x", glob="*.m[^_]"))

    def test_a_glob_can_still_list_names_where_it_names_no_private_place(self):
        self.assertIsNone(headless("Glob", pattern="*"))
        self.assertIsNone(headless("Glob", pattern="**/*.md"))
        self.assertIsNone(headless("Glob", pattern="projects/*/config/**"))
        self.assertIsNone(headless("Glob", pattern="**/config/*.rb"))

    def test_a_link_into_a_private_place_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            (root / "company").mkdir(parents=True)
            (root / "company" / "COMPANY.md").write_text("x", encoding="utf-8")
            (root / "notes.md").symlink_to(root / "company" / "COMPANY.md")
            with mock.patch.object(guard, "ROOT", os.path.realpath(root)):
                self.assertEqual(headless("Read", _cwd=str(root), file_path="notes.md"),
                                 ("deny", guard.HEADLESS_PRIVATE))

    def test_the_rest_of_the_root_still_passes(self):
        self.assertIsNone(headless("Read", file_path="projects/app/.gitignore"))
        self.assertIsNone(headless("Read", file_path="steering/company-notes.md"))
        self.assertIsNone(headless("Read", file_path="companyx/notes.md"))
        self.assertIsNone(headless("Grep", pattern="x", path="projects/app", glob="*.md"))
        self.assertIsNone(headless("Grep", pattern="x"))
        self.assertIsNone(headless("Glob", pattern="projects/*/src/**"))

    def test_outside_a_headless_run_they_read_as_before(self):
        self.assertIsNone(call("Read", file_path=os.path.join(guard.ROOT, ".claude", "settings.local.json")))
        self.assertIsNone(call("Read", file_path=os.path.join(guard.ROOT, "company", "COMPANY.md")))
        self.assertIsNone(call("Read", file_path=os.path.join(guard.ROOT, ".inbox", "ideas.md")))
        self.assertIsNone(call("Read", file_path="projects/mirror.git/config"))

    def test_a_leftover_inbox_is_private(self):
        denied = ("deny", guard.HEADLESS_PRIVATE)
        self.assertEqual(headless("Read", file_path=".inbox/ideas.md"), denied)
        self.assertEqual(headless("Grep", pattern="x", path=".inbox"), denied)
        self.assertEqual(headless("Grep", pattern="x", glob="{.inbox,*.md}"), denied)
        self.assertEqual(headless("Glob", pattern=".inbox/*"), denied)
        self.assertEqual(headless("Glob", pattern="**/.inbox/*"), denied)

    def test_a_factory_s_folder_is_private(self):
        # Another factory's code, cloned for its commit: a headless reader never reads, searches or lists it.
        denied = ("deny", guard.HEADLESS_PRIVATE)
        self.assertEqual(headless("Read", file_path="factories/build-team/run.py"), denied)
        self.assertEqual(headless("Grep", pattern="x", path="factories"), denied)
        self.assertEqual(headless("Grep", pattern="x", glob="{factories,*.md}"), denied)
        self.assertEqual(headless("Glob", pattern="factories/*"), denied)
        self.assertEqual(headless("Glob", pattern="**/factories/*"), denied)
        self.assertIsNone(call("Read", file_path=os.path.join(guard.ROOT, "factories", "README.md")))

    def test_a_bare_repo_is_private_like_a_git_folder(self):
        denied = ("deny", guard.HEADLESS_PRIVATE)
        for path in ("projects/mirror.git/config", "projects/mirror.git/packed-refs", "projects/app/vendor/lib.git/config"):
            self.assertEqual(headless("Read", file_path=path), denied, path)
        self.assertEqual(headless("Grep", pattern="x", path="projects/mirror.git"), denied)
        for path in ("projects/app/src/widget.gitignore.md", "projects/app/.gitignore", "projects/app/.gitattributes"):
            self.assertIsNone(headless("Read", file_path=path), path)

    def test_a_glob_that_names_a_bare_repo_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            (root / "mirror.git").mkdir(parents=True)
            (root / "projects" / "app" / "lib.git").mkdir(parents=True)
            (root / "projects" / "backup.git").mkdir(parents=True)
            with mock.patch.object(guard, "ROOT", os.path.realpath(root)):
                for glob in ("{mirror.git,*.md}", "{mirror.gi?,*.md}", "**/mirror.git/*", "{lib.git,*.ts}",
                             "{other.git,*.md}", "{backup.gi?,**/backup.gi?/c*}", "{lib.gi?,*.ts}"):
                    self.assertEqual(headless("Grep", _cwd=str(root), pattern="x", glob=glob),
                                     ("deny", guard.HEADLESS_PRIVATE), glob)
                self.assertIsNone(headless("Grep", _cwd=str(root), pattern="x", glob="*.md"))

    def test_every_private_folder_reaches_each_list_the_guard_keeps(self):
        # Load the guard with one more private folder: each list built from PRIVATE_FOLDERS takes it in,
        # so a folder added in one place can't be left out of the search exclude or the refusals.
        source = (HOOKS / "guard.py").read_text(encoding="utf-8")
        line = "PRIVATE_FOLDERS = ({})".format(", ".join('"{}"'.format(f) for f in guard.PRIVATE_FOLDERS))
        self.assertEqual(source.count(line), 1)
        probe = {"__name__": "guard_probe", "__file__": str(HOOKS / "guard.py")}
        exec(compile(source.replace(line, line[:-1] + ', "vault")'), "guard.py", "exec"), probe)
        for folder in guard.PRIVATE_FOLDERS + ("vault",):
            self.assertIn(folder, probe["EXCLUDE_PRIVATE"].strip("!/{}").split(","), folder)
            self.assertIn(folder, probe["PRIVATE_NAMES"], folder)
            self.assertIn(folder, probe["PRIVATE_ENTRIES"], folder)
            self.assertIn(folder + "/x", probe["PRIVATE_ENTRIES"], folder)
            self.assertIn(folder + "/", probe["HEADLESS_PRIVATE"], folder)
        self.assertEqual(guard.EXCLUDE_PRIVATE, "!/{company,local-data,.inbox,factories}")

    def test_a_headless_search_leaves_out_bare_repos_at_any_depth(self):
        with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
            rewrite = guard.headless_rewrite
            self.assertEqual(rewrite({"tool_name": "Grep", "tool_input": {"pattern": "x", "path": "projects/app"}}),
                             {"pattern": "x", "path": "projects/app", "glob": "!/{company,local-data,.inbox,factories} !*.[gG][iI][tT]"})
            self.assertEqual(rewrite({"tool_name": "Grep", "tool_input": {"pattern": "x", "glob": "*.ts",
                                                                        "output_mode": "content"}}),
                             {"pattern": "x", "glob": "*.ts !/{company,local-data,.inbox,factories} !*.[gG][iI][tT]", "output_mode": "content"})
            self.assertIsNone(rewrite({"tool_name": "Read", "tool_input": {"file_path": "README.md"}}))
        with mock.patch.dict(os.environ):
            os.environ.pop("SANVIO_HEADLESS", None)
            os.environ.pop("HARNESS_HEADLESS", None)
            self.assertIsNone(guard.headless_rewrite({"tool_name": "Grep", "tool_input": {"pattern": "x"}}))

    def test_the_hook_passes_a_headless_search_on_changed_and_refuses_as_before(self):
        def hook(tool_input, headless_run=True):
            env = dict(os.environ)
            env.pop("SANVIO_HEADLESS", None)
            env.pop("HARNESS_HEADLESS", None)
            if headless_run:
                env["SANVIO_HEADLESS"] = "1"
            event = {"tool_name": "Grep", "tool_input": tool_input, "cwd": guard.ROOT}
            out = subprocess.run([sys.executable, str(HOOKS / "guard.py")], input=json.dumps(event),
                                 capture_output=True, text=True, env=env, timeout=30, encoding="utf-8").stdout
            return json.loads(out)["hookSpecificOutput"] if out.strip() else None
        changed = hook({"pattern": "x", "path": "projects/app", "glob": "*.ts"})
        self.assertEqual(changed["updatedInput"]["glob"], "*.ts !/{company,local-data,.inbox,factories} !*.[gG][iI][tT]")
        self.assertNotIn("permissionDecision", changed)
        refused = hook({"pattern": "x", "glob": "{company,*.md}"})
        self.assertEqual(refused["permissionDecision"], "deny")
        self.assertNotIn("updatedInput", refused)
        self.assertIsNone(hook({"pattern": "x", "glob": "*.ts"}, headless_run=False))

    @unittest.skipUnless(shutil.which("rg"), "ripgrep isn't installed")
    def test_a_headless_search_of_the_root_leaves_out_the_private_folders_that_ignore_lets_back_in(self):
        # .ignore re-includes company/ and factories/ so an ordinary session can search them, and Claude
        # Code's Grep runs ripgrep with --hidden and --glob '!.git': measured, that searches both.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            for name in (".gitignore", ".ignore"):
                (root / name).write_text((ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
            for path in ("company/COMPANY.md", "factories/build-team/app.py", "local-data/x.md", ".inbox/x.md",
                         "steering/keep.md"):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text("PROBEWORD\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
                glob = guard.headless_rewrite({"tool_name": "Grep", "tool_input": {"pattern": "PROBEWORD"}})["glob"]
            args = ["rg", "-l", "--hidden", "--glob", "!.git"]
            for part in glob.split():
                args += ["--glob", part]
            found = subprocess.run(args + ["PROBEWORD", "."], cwd=root, capture_output=True, text=True, encoding="utf-8").stdout
            self.assertIn("./steering/keep.md", found.split())
            for private in ("company/", "factories/", "local-data/", ".inbox/"):
                self.assertFalse([path for path in found.split() if path.startswith("./" + private)], found)

    def test_the_root_ignores_bare_repos(self):
        self.assertIn("*.git/", (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())


class LoopAgentPrivate(unittest.TestCase):
    """A loop agent and the factory's own private folders (#1033): company/, local-data/, .inbox/ and factories/
    stay out of its reach, from its worktree, which sits outside the factory's folder; the worktree's own files,
    a project's company/ among them, and a person's session are as before."""

    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp(prefix="loop-private-")))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "factory"
        for folder in guard.PRIVATE_FOLDERS:
            (self.root / folder).mkdir(parents=True)
            (self.root / folder / "x.md").write_text("private")
        self.tree = self.tmp / "loop" / "issue-1"
        (self.tree / "company").mkdir(parents=True)
        (self.tree / "company" / "x.md").write_text("the project's own")
        for patcher in (mock.patch.object(guard, "ROOT", str(self.root)),
                        mock.patch.dict(os.environ, dict(interactive_env(), SANVIO_UNATTENDED="1"), clear=True)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def ask(self, tool, **tool_input):
        return guard.decide({"tool_name": tool, "tool_input": tool_input, "cwd": str(self.tree)})

    def private(self, folder):
        return ("deny", guard.UNATTENDED_PRIVATE.format(folder))

    def test_each_private_folder_is_refused_to_the_file_tools(self):
        for folder in guard.PRIVATE_FOLDERS:
            for tool in ("Read", "Edit", "Write"):
                self.assertEqual(self.ask(tool, file_path=str(self.root / folder / "x.md")), self.private(folder),
                                 (tool, folder))

    def test_any_letter_case_and_a_link_are_refused(self):
        self.assertEqual(self.ask("Read", file_path=str(self.root / "Company" / "x.md")), self.private("company"))
        self.assertEqual(self.ask("Read", file_path=str(self.root / "LOCAL-DATA" / "x.md")),
                         self.private("local-data"))
        (self.tree / "notes.md").symlink_to(self.root / "company" / "x.md")
        self.assertEqual(self.ask("Read", file_path="notes.md"), self.private("company"))

    def test_a_shell_command_naming_a_private_folder_is_refused(self):
        for command in ("cat {}/company/x.md".format(self.root), "cat ../../factory/company/x.md",
                        "grep -r token {}/.inbox".format(self.root), "cp {}/factories/x.md .".format(self.root)):
            self.assertEqual(self.ask("Bash", command=command)[0], "deny", command)
            self.assertIn("doesn't read the factory's", self.ask("Bash", command=command)[1], command)

    def test_a_search_in_or_above_the_factory_is_refused(self):
        self.assertEqual(self.ask("Grep", pattern="x", path=str(self.root / "company")), self.private("company"))
        self.assertEqual(self.ask("Glob", pattern="{}/company/*".format(self.root)), self.private("company"))
        above = ("deny", guard.UNATTENDED_ABOVE)
        self.assertEqual(self.ask("Grep", pattern="x", path=str(self.root)), above)
        self.assertEqual(self.ask("Grep", pattern="x", path=str(self.tmp)), above)
        self.assertEqual(self.ask("Glob", pattern="**/*.md", path=str(self.root)), above)
        self.assertEqual(self.ask("Glob", pattern="{}/*".format(self.root)), above)
        self.assertEqual(self.ask("Glob", pattern="../../*/company/*"), above)

    def test_a_parent_folder_in_another_letter_case_is_still_the_factory(self):
        # A case-insensitive disk opens the file whatever case names the folders above the factory, and realpath
        # keeps the case it's given (#1033 review): the private folders and the root are matched by identity, and
        # by case-folded name where the disk can't say.
        upper = str(self.root).upper()
        self.assertEqual(self.ask("Read", file_path=upper + "/company/x.md"), self.private("company"))
        self.assertEqual(self.ask("Grep", pattern="x", path=upper), ("deny", guard.UNATTENDED_ABOVE))
        self.assertEqual(self.ask("Bash", command="cat {}/COMPANY/x.md".format(upper))[0], "deny")
        # A private folder that isn't there yet has no identity to match: its case-folded name still counts.
        shutil.rmtree(self.root / "factories")
        self.assertEqual(self.ask("Write", file_path=str(self.root / "FACTORIES" / "new.md")),
                         self.private("factories"))
        firmlink = "/System/Volumes/Data" + str(self.root)
        if os.path.isdir(firmlink):  # macOS: the same folder by a second name realpath doesn't fold
            self.assertEqual(self.ask("Read", file_path=firmlink + "/company/x.md"), self.private("company"))
            self.assertEqual(self.ask("Grep", pattern="x", path=firmlink), ("deny", guard.UNATTENDED_ABOVE))

    def test_a_shell_command_naming_the_home_folder_or_the_factory_itself_runs(self):
        # #1033 review: ~ and $HOME are above the factory, and a build names them all the time, so only a path in
        # a private folder is refused in a command. Claude Code's deny rules and sandbox hold the rest.
        with mock.patch.dict(os.environ, {"HOME": str(self.tmp), "USERPROFILE": str(self.tmp)}):  # Windows' ~
            for command in ("echo $HOME", "ls ~", "cd ~ && ls", "HOME=$HOME npm test", "cp x.txt ~/Documents",
                            "ls {}".format(self.root), "node -e '1 // 2'"):
                self.assertIsNone(self.ask("Bash", command=command), command)
            self.assertEqual(self.ask("Bash", command="cat $HOME/factory/company/x.md"), self.private("company"))
            self.assertEqual(self.ask("Bash", command="cat ~/factory/.inbox/x.md"), self.private(".inbox"))

    def test_a_glob_that_starts_at_the_top_with_a_wildcard_is_read_from_there(self):
        # /*/... has nothing fixed but the / it starts at; read from the worktree it would pass (#1033 review).
        self.assertEqual(self.ask("Glob", pattern="/*/x"), ("deny", guard.UNATTENDED_ABOVE))

    def test_a_worktree_that_doesnt_lead_back_to_a_clone_refuses_the_call(self):
        # The worktree's .git file is the agent's to write: one pointing at a git folder inside the worktree, or one
        # with no commondir, can't name the clone, so the guard refuses rather than guard the worktree instead.
        (self.tree / ".git").write_text("not a gitdir line\n")
        with mock.patch.object(guard, "ROOT", str(self.tree)):
            self.assertIsNone(guard.factory_root())
        (self.tree / ".git").unlink()
        fake = self.tree / "fake-git"
        fake.mkdir()
        (self.tree / ".git").write_text("gitdir: {}\n".format(fake))
        with mock.patch.object(guard, "ROOT", str(self.tree)):
            self.assertIsNone(guard.factory_root())
            self.assertEqual(self.ask("Read", file_path="README.md"), ("deny", guard.UNATTENDED_NO_FACTORY))
            (fake / "commondir").write_text("../.git\n")
            (self.tree / ".git").unlink()
            (self.tree / ".git").write_text("gitdir: {}\n".format(fake))
            self.assertIsNone(guard.factory_root())
        with mock.patch.dict(os.environ, interactive_env(), clear=True), \
                mock.patch.object(guard, "ROOT", str(self.tree)):
            self.assertIsNone(self.ask("Read", file_path="README.md"))  # a person's session is unchanged

    def test_the_factory_named_on_the_command_line_wins_over_whatever_the_worktree_says(self):
        # #1033 security review: the worktree's .git is the agent's to rewrite, as a folder or as a pointer to
        # another clone, and SANVIO_UNATTENDED can be dropped. scripts/loop.py names the factory on the root guard's
        # command line, so neither moves it, and the call is a loop agent's whatever the environment says.
        (self.tree / ".git").mkdir()
        with mock.patch.dict(os.environ, interactive_env(), clear=True), \
                mock.patch.object(guard, "ROOT", str(self.tree)):
            event = {"tool_name": "Read", "tool_input": {"file_path": str(self.root / "company" / "x.md")},
                     "cwd": str(self.tree)}
            self.assertIsNone(guard.decide(event))  # what the flag closes: the worktree's guard sees nothing
            self.assertEqual(guard.decide(event, None, str(self.root)), self.private("company"))
            event = {"tool_name": "Grep", "tool_input": {"pattern": "x", "path": str(self.tmp)}, "cwd": str(self.tree)}
            self.assertEqual(guard.decide(event, None, str(self.root)), ("deny", guard.UNATTENDED_ABOVE))
            event = {"tool_name": "Read", "tool_input": {"file_path": "README.md"}, "cwd": str(self.tree)}
            self.assertIsNone(guard.decide(event, None, str(self.root)))

    def test_the_hook_takes_one_factory_beside_any_confine_and_nothing_else(self):
        real = os.path.realpath
        self.assertEqual(guard.hook_args(["--factory", str(self.root)]), (None, real(str(self.root)), []))
        self.assertEqual(guard.hook_args(["--confine", str(self.tree), "--factory", str(self.root)]),
                         ([real(str(self.tree))], real(str(self.root)), []))
        self.assertEqual(guard.hook_args(["--protect", str(self.tree / "a"), "--factory", str(self.root),
                                          "--protect", str(self.tree / "b")]),
                         (None, real(str(self.root)), [real(str(self.tree / "a")), real(str(self.tree / "b"))]))
        self.assertEqual(guard.hook_args([]), (None, None, []))
        for args in (["--factory"], ["--factory", " "], ["--factory", "a", "--factory", "b"], ["--root", "a"],
                     ["--protect"], ["--protect", ""], ["--protect", " "], ["--protect", "a", "--protect"]):
            with self.assertRaises(ValueError, msg=args):
                guard.hook_args(args)

    def test_a_bad_hook_command_line_refuses_a_loop_agents_call(self):
        out = io.StringIO()
        event = json.dumps({"tool_name": "Read", "tool_input": {"file_path": "README.md"}, "cwd": str(self.tree)})
        with mock.patch.object(sys, "argv", ["guard.py", "--factory"]), \
                mock.patch.object(sys, "stdin", io.StringIO(event)), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()):
            guard.main()
        self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"], "deny")
        # With --factory, a call it can't read is a loop agent's even with SANVIO_UNATTENDED dropped.
        out = io.StringIO()
        with mock.patch.dict(os.environ, interactive_env(), clear=True), \
                mock.patch.object(sys, "argv", ["guard.py", "--factory", str(self.root)]), \
                mock.patch.object(sys, "stdin", io.StringIO("not json")), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()):
            guard.main()
        self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_the_data_volumes_own_root_is_above_the_factory(self):
        # On a Mac, /System/Volumes/Data is the data volume's root: /Users there is /Users by identity, but the root
        # itself is another inode from /, so it's read as / (#1033 security review). On Windows it's C:\System.
        if os.name == "nt":
            self.skipTest("/System/Volumes/Data is a Mac's data volume; Windows reads it as a folder on C:")
        above = ("deny", guard.UNATTENDED_ABOVE)
        self.assertEqual(self.ask("Grep", pattern="x", path="/System/Volumes/Data"), above)
        self.assertEqual(self.ask("Grep", pattern="x", path="/system/volumes/data/"), above)
        self.assertEqual(self.ask("Glob", pattern="/System/Volumes/Data/**/company/*"), above)

    def test_each_branch_of_the_search_checks(self):
        above = ("deny", guard.UNATTENDED_ABOVE)
        self.assertEqual(self.ask("NotebookEdit", notebook_path=str(self.root / "company" / "n.ipynb")),
                         self.private("company"))
        many = "".join("{a,b}" for _ in range(7)) + "*"  # 128 alternatives, past what the guard checks
        self.assertEqual(self.ask("Glob", pattern=many), above)
        self.assertEqual(self.ask("Glob", pattern="*/../../../x"), above)  # a .. after a wildcard
        with mock.patch.dict(os.environ, {"HOME": str(self.tmp)}):
            self.assertEqual(self.ask("Glob", pattern="~*/x"), above)  # starts at ~, a wildcard in its first part
            self.assertIsNone(self.ask("Glob", pattern="src/*.py"))

    def clone_like(self, common, gitdir):
        """A worktree .git pointing at gitdir, whose commondir names common: what an agent could write."""
        gitdir.mkdir(parents=True)
        (gitdir / "commondir").write_text(os.path.relpath(str(common), str(gitdir)) + "\n")
        (self.tree / ".git").write_text("gitdir: {}\n".format(gitdir))

    def test_each_check_on_a_worktrees_clone_refuses_alone(self):
        # Each layout fails exactly one check, so each check has a test of its own (#1033 review).
        elsewhere = self.tmp / "elsewhere"
        layouts = {
            "the clone isn't a .git": (elsewhere / "notgit", elsewhere / "notgit" / "worktrees" / "w"),
            "the clone is in the worktree": (self.tree / "fake" / ".git", self.tree / "fake" / ".git" / "worktrees" / "w"),
            "the git folder isn't in its worktrees/": (elsewhere / "c" / ".git", elsewhere / "other" / "w"),
        }
        (elsewhere / "c" / ".git").mkdir(parents=True)
        for name, (common, gitdir) in layouts.items():
            with self.subTest(name):
                self.clone_like(common, gitdir)
                with mock.patch.object(guard, "ROOT", str(self.tree)):
                    self.assertIsNone(guard.factory_root())
                (self.tree / ".git").unlink()
        self.clone_like(elsewhere / "good" / ".git", elsewhere / "good" / ".git" / "worktrees" / "w")
        with mock.patch.object(guard, "ROOT", str(self.tree)):
            self.assertEqual(guard.factory_root(), str(elsewhere / "good"))

    def test_a_glob_from_the_top_is_now_refused_headless_and_held_too(self):
        # glob_prefixes reads /* and ~* from where they start, which tightens the headless and --confine checks too.
        with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
            event = {"tool_name": "Glob", "tool_input": {"pattern": "/*"}, "cwd": str(self.root)}
            with mock.patch.object(guard, "ROOT", str(self.root)):
                self.assertEqual(guard.decide(event), ("deny", guard.HEADLESS_OUTSIDE))
        event = {"tool_name": "Glob", "tool_input": {"pattern": "/*"}, "cwd": str(self.tree)}
        self.assertEqual(guard.decide(event, [str(self.tree)]), ("deny", guard.CONFINED_OUTSIDE))

    def test_the_security_reviewer_gets_no_allow_in_a_loop_agents_session(self):
        # #1033 review: a build steered by an issue could start this subagent, and its allow would be a shell the
        # build's -p session otherwise refuses. Its refusals stand; its allow is left to Claude Code's own check.
        event = {"tool_name": "Bash", "tool_input": {"command": "git log --oneline -3"}, "cwd": str(self.tree),
                 "agent_type": "security-reviewer"}
        self.assertIsNone(guard.decide(event))
        self.assertIsNone(guard.decide(event, None, str(self.root)))
        with mock.patch.dict(os.environ, interactive_env(), clear=True):
            self.assertIsNone(guard.decide(event, None, str(self.root)))
            self.assertEqual(guard.decide(event)[0], "allow")  # a person's session, as before
            refused = dict(event, tool_input={"command": "npm install left-pad"})
            self.assertEqual(guard.decide(refused, None, str(self.root))[0], "deny")

    def test_the_worktree_is_read_as_before(self):
        self.assertIsNone(self.ask("Read", file_path=str(self.tree / "company" / "x.md")))
        self.assertIsNone(self.ask("Read", file_path="company/x.md"))
        self.assertIsNone(self.ask("Grep", pattern="x", path=str(self.tree)))
        self.assertIsNone(self.ask("Grep", pattern="x"))
        self.assertIsNone(self.ask("Glob", pattern="**/*.md"))
        self.assertIsNone(self.ask("Bash", command="cat company/x.md"))
        self.assertIsNone(self.ask("Bash", command="cat {}/company/x.md".format(self.tree)))

    def test_a_persons_session_reads_the_factorys_company_folder_as_before(self):
        with mock.patch.dict(os.environ, interactive_env(), clear=True):
            self.assertIsNone(self.ask("Read", file_path=str(self.root / "company" / "x.md")))
            self.assertIsNone(self.ask("Grep", pattern="x", path=str(self.root)))
            self.assertIsNone(self.ask("Bash", command="cat {}/company/x.md".format(self.root)))

    def test_a_factory_issues_worktree_finds_the_clone_it_came_from(self):
        # A factory issue's agent loads the worktree's own copy of the guard, so ROOT is the worktree, and the
        # company/ that matters is in the clone whose .git holds the worktree's.
        clone, tree = self.tmp / "clone", self.tmp / "worktrees" / "issue-2"
        clone.mkdir()
        quiet = {"capture_output": True, "check": True, "cwd": clone}
        subprocess.run(["git", "init", "-q", "-b", "main"], **quiet)
        (clone / "README.md").write_text("x")
        subprocess.run(["git", "add", "README.md"], **quiet)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "x"],
                       **quiet)
        subprocess.run(["git", "worktree", "add", "-q", "-b", "loop/issue-2", str(tree)], **quiet)
        (clone / "company").mkdir()
        (clone / "company" / "COMPANY.md").write_text("the record")
        with mock.patch.object(guard, "ROOT", str(tree)):
            self.assertEqual(guard.factory_root(), str(clone))
            event = {"tool_name": "Read", "tool_input": {"file_path": str(clone / "company" / "COMPANY.md")},
                     "cwd": str(tree)}
            self.assertEqual(guard.decide(event), self.private("company"))
            event["tool_input"] = {"file_path": str(tree / "README.md")}
            self.assertIsNone(guard.decide(event))


class Confined(unittest.TestCase):
    """A caller project's build agent (guard.py --confine naming its worktree and its clone's .git): no file
    tool or shell path outside them, the sibling project's clone and the factory's loop.json above all (SPEC-003
    AC-005). The layout is a made-up factory: the worktree outside it, as ~/.sanvio-loop keeps them, and two
    projects. SANVIO_CONFINE is set to / throughout, as a caller's own settings could set it: the guard never
    reads it (#597)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(os.path.realpath(self.tmp.name))
        self.factory = base / "factory"
        self.own = self.factory / "projects" / "a"
        self.sibling = self.factory / "projects" / "b"
        self.tree = base / "trees" / "a" / "issue-12"
        self.other_tree = base / "trees" / "b" / "issue-3"
        for folder in (self.own / ".git", self.sibling, self.tree, self.other_tree):
            folder.mkdir(parents=True)
        (self.sibling / "notes.txt").write_text("made-up text\n", encoding="utf-8")
        (self.factory / "loop.json").write_text("{}\n", encoding="utf-8")
        (self.tree / "app.py").write_text("x = 1\n", encoding="utf-8")
        # The guard's root is the factory, as a copy of guard.py in the made-up factory would have it.
        root = mock.patch.object(guard, "ROOT", str(self.factory))
        root.start()
        self.addCleanup(root.stop)
        self.held = [str(self.tree), str(self.own / ".git")]
        self.args = ["--confine", self.held[0], "--confine", self.held[1]]
        env = mock.patch.dict(os.environ, dict(interactive_env(), SANVIO_UNATTENDED="1", SANVIO_CONFINE="/"),
                              clear=True)
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, tool, held=True, **tool_input):
        return guard.decide({"tool_name": tool, "tool_input": tool_input, "cwd": str(self.tree)},
                            guard.confined_folders(self.args) if held else None)

    def assertRefused(self, verdict, why):
        self.assertIsNotNone(verdict)
        self.assertEqual(verdict[0], "deny")
        self.assertIn(why, verdict[1])

    def hook(self, args, event, env=None):
        result = subprocess.run([sys.executable, str(HOOKS / "guard.py")] + args, input=json.dumps(event),
                                capture_output=True, text=True, env=env or dict(os.environ), timeout=30, encoding="utf-8")
        return json.loads(result.stdout)["hookSpecificOutput"] if result.stdout.strip() else None

    def test_a_file_tool_on_the_sibling_project_or_the_factory_is_refused(self):
        for tool in ("Read", "Edit", "Write", "MultiEdit"):
            for path in (self.sibling / "notes.txt", self.factory / "loop.json", self.other_tree / "x.py"):
                with self.subTest(tool=tool, path=path):
                    self.assertRefused(self.call(tool, file_path=str(path)), "held to its own worktree")
        self.assertRefused(self.call("NotebookEdit", notebook_path=str(self.sibling / "n.ipynb")), "worktree")
        self.assertRefused(self.call("Read", file_path="../../b/issue-3/x.py"), "worktree")
        self.assertRefused(self.call("Grep", pattern="made", path=str(self.sibling)), "worktree")
        self.assertRefused(self.call("Glob", pattern="*", path=str(self.factory)), "worktree")
        self.assertRefused(self.call("Glob", pattern="../../../factory/projects/b/*"), "worktree")
        self.assertRefused(self.call("Glob", pattern=str(self.sibling) + "/**"), "worktree")
        self.assertRefused(self.call("Glob", pattern="src/*/../../../x"), "worktree")

    def test_a_link_in_the_worktree_to_the_sibling_is_refused(self):
        (self.tree / "peek").symlink_to(self.sibling / "notes.txt")
        self.assertRefused(self.call("Read", file_path="peek"), "worktree")

    def test_its_own_worktree_and_the_clones_git_are_allowed(self):
        self.assertIsNone(self.call("Read", file_path=str(self.tree / "app.py")))
        self.assertIsNone(self.call("Read", file_path="app.py"))
        self.assertIsNone(self.call("Edit", file_path="src/new.py"))
        self.assertIsNone(self.call("Grep", pattern="x"))
        self.assertIsNone(self.call("Glob", pattern="**/*.py"))
        self.assertIsNone(self.call("Read", file_path=str(self.own / ".git" / "HEAD")))

    def test_its_own_session_folder_can_be_read_and_nothing_else_there(self):
        sessions = Path(os.path.expanduser("~")) / ".claude" / "projects"
        own = sessions / re.sub(r"[^A-Za-z0-9]", "-", str(self.tree))
        self.assertIsNone(self.call("Read", file_path=str(own / "s1" / "tool-results" / "out.txt")))
        self.assertRefused(self.call("Edit", file_path=str(own / "s1" / "x.txt")), "worktree")
        self.assertRefused(self.call("Read", file_path=str(sessions / "-elsewhere" / "s.jsonl")), "worktree")

    def test_a_shell_command_naming_the_sibling_or_the_factory_is_refused(self):
        for command in ("cat {}".format(self.sibling / "notes.txt"), "ls {}".format(self.factory),
                        "cd {} && cat notes.txt".format(self.sibling), "python3 -c 1 < {}".format(
                            self.factory / "loop.json"),
                        "cat ../../b/issue-3/x.py", "cat ~/.zshrc", "cat $HOME/notes", "cat ${HOME}/notes",
                        "cd ~", "cat /etc/passwd", "git --git-dir={}/.git log".format(self.sibling)):
            with self.subTest(command=command):
                self.assertRefused(self.call("Bash", command=command), "outside this build's worktree")

    def test_the_factory_stays_refused_when_it_sits_under_temp(self):
        # This layout is itself under temp, which the shell may name: the factory's root still wins.
        self.assertTrue(guard.within(str(self.factory), guard.tool_paths()))
        self.assertRefused(self.call("Bash", command="cat {}".format(self.sibling / "notes.txt")), "outside")

    def test_ordinary_build_commands_and_system_paths_are_allowed(self):
        for command in ("python3 -m unittest discover -s tests", "git status", "git log -1", "ls -la",
                        "cat {}".format(self.tree / "app.py"), "cat app.py", "/usr/bin/env python3 -V",
                        "ls /usr/bin", "echo hi > /dev/null", "PATH=/usr/bin:/bin ls", "ls /",
                        "curl -sS https://pypi.org/simple/requests/", "grep -rn '/api/users' .",
                        "awk '/^x/ {print}' app.py", "node -e '1 // 2'", "echo $((4 / 2))",
                        "mktemp -d {}/x.XXXX".format(tempfile.gettempdir()), "ls ~/.pyenv/versions",
                        "git -C {} log -1".format(self.own / ".git")):
            with self.subTest(command=command):
                self.assertIsNone(self.call("Bash", command=command))

    def test_a_file_tool_writes_nothing_in_the_clones_git_and_its_shell_names_no_settings_or_hooks(self):
        git = self.own / ".git"
        (git / "hooks").mkdir()
        for tool, path in (("Write", git / "config"), ("Edit", git / "config"), ("Write", git / "config.worktree"),
                           ("Write", git / "hooks" / "pre-push"), ("MultiEdit", git / "hooks" / "post-checkout"),
                           ("Write", git / "hooks"), ("Write", git / "HEAD"), ("Write", git / "packed-refs"),
                           ("Write", git / "refs" / "heads" / "loop" / "issue-12"),
                           ("Write", git / "refs" / "replace" / ("a" * 40)),
                           ("Write", git / "objects" / "info" / "alternates"),
                           ("Write", git / "objects" / "ab" / ("c" * 38)),
                           ("Edit", git / "worktrees" / "issue-12" / "HEAD"), ("NotebookEdit", git / "x.ipynb"),
                           ("Write", git), ("Edit", git / "Config")):
            with self.subTest(tool=tool, path=path):
                self.assertRefused(self.call(tool, file_path=str(path)), "the loop's own git reads it")
        # Spelled in another case, a Mac's disk finds the same folder, and it's still refused.
        self.assertEqual(self.call("Write", file_path=str(self.own / ".GIT" / "HEAD"))[0], "deny")
        for command in ("echo x >> {}".format(git / "config"), "echo x >> {}".format(git / "CONFIG"), "cp evil {}".format(git / "hooks" / "pre-push"),
                        "ln -s /tmp/x {}/hooks/pre-commit".format(git)):
            with self.subTest(command=command):
                self.assertRefused(self.call("Bash", command=command), "settings or hooks")
        # Reading them, and git run from the shell, as git in the worktree does, are still allowed.
        self.assertIsNone(self.call("Read", file_path=str(git / "config")))
        self.assertIsNone(self.call("Read", file_path=str(git / "HEAD")))
        self.assertIsNone(self.call("Bash", command="git -C {} log -1".format(git)))
        # A folder merely named like it isn't the clone's .git.
        self.assertIsNone(self.call("Write", file_path=str(self.tree / ".github" / "x")))
        # Outside caller mode (no folders given), nothing here changes.
        self.assertIsNone(self.call("Write", held=False, file_path=str(git / "config")))
        self.assertIsNone(self.call("Bash", held=False, command="echo x >> {}".format(git / "config")))

    def test_a_file_tool_makes_no_repository_inside_the_worktree(self):
        for path in (self.tree / "sub" / ".git" / "config", self.tree / "sub" / ".git", self.tree / "a" / "b" / ".GIT" / "HEAD",
                     self.tree / "vendor" / ".Git" / "hooks" / "post-checkout"):
            with self.subTest(path=path):
                self.assertRefused(self.call("Write", file_path=str(path)), "a repository inside the worktree")
        for path in (self.tree / ".github" / "x", self.tree / "x.git" / "y", self.tree / ".gitignore",
                     self.tree / "sub" / ".gitattributes"):
            with self.subTest(path=path):
                self.assertIsNone(self.call("Write", file_path=str(path)))
        self.assertIsNone(self.call("Write", held=False, file_path=str(self.tree / "sub" / ".git" / "config")))

    def test_a_file_tool_writes_no_file_with_a_second_hard_link(self):
        outside = self.tree.parent / "outside-tool"
        outside.write_text("original\n", encoding="utf-8")
        os.link(str(outside), str(self.tree / "notes"))
        for tool in ("Write", "Edit", "MultiEdit"):
            with self.subTest(tool=tool):
                self.assertRefused(self.call(tool, file_path=str(self.tree / "notes")), "hard link")
        self.assertIsNone(self.call("Read", file_path=str(self.tree / "notes")))
        (self.tree / "plain").write_text("x", encoding="utf-8")
        self.assertIsNone(self.call("Write", file_path=str(self.tree / "plain")))
        self.assertIsNone(self.call("Write", held=False, file_path=str(self.tree / "notes")))

    def test_credentials_are_still_refused_inside(self):
        self.assertEqual(self.call("Read", file_path=str(self.tree / ".env"))[0], "deny")
        self.assertEqual(self.call("Bash", command="cat .env")[0], "deny")

    def test_with_no_folders_given_the_guard_is_as_it_was_whatever_sanvio_confine_says(self):
        self.assertIsNone(guard.confined_folders([]))
        for value in ("/", str(self.tree), ""):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"SANVIO_CONFINE": value}):
                self.assertIsNone(self.call("Read", held=False, file_path=str(self.sibling / "notes.txt")))
                # The sibling, not the factory's folder: a loop agent's search there is refused on its own (#1033).
                self.assertIsNone(self.call("Glob", held=False, pattern="*", path=str(self.sibling)))
                self.assertIsNone(self.call("Bash", held=False, command="cat {}".format(self.sibling / "notes.txt")))
                self.assertIsNone(self.call("Bash", held=False, command="cat ~/.zshrc"))

    def test_the_folders_are_each_one_after_confine_resolved(self):
        (self.tree.parent / "via").symlink_to(self.tree)
        self.assertEqual(guard.confined_folders(["--confine", str(self.tree.parent / "via"), "--confine",
                                                 str(self.own / ".git")]), self.held)

    def test_a_confine_with_no_folder_or_another_argument_is_an_error(self):
        for args in (["--confine"], ["--confine", ""], ["--confine", " "], ["--other"], [str(self.tree)],
                     ["--confine", str(self.tree), "--confine"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                guard.confined_folders(args)

    def test_the_hook_refuses_the_sibling_end_to_end_with_sanvio_confine_set_to_root(self):
        self.assertEqual(os.environ["SANVIO_CONFINE"], "/")
        event = {"tool_name": "Read", "tool_input": {"file_path": str(self.sibling / "notes.txt")},
                 "cwd": str(self.tree)}
        out = self.hook(self.args, event)
        self.assertEqual((out["permissionDecision"], out["permissionDecisionReason"]),
                         ("deny", guard.CONFINED_OUTSIDE))
        own = dict(event, tool_input={"file_path": str(self.tree / "app.py")})
        self.assertIsNone(self.hook(self.args, own))

    def test_sanvio_confine_alone_holds_nothing_end_to_end(self):
        event = {"tool_name": "Read", "tool_input": {"file_path": str(self.sibling / "notes.txt")},
                 "cwd": str(self.tree)}
        self.assertIsNone(self.hook([], event, dict(os.environ, SANVIO_CONFINE=str(self.tree))))

    def test_an_argument_it_cant_read_is_refused_in_a_loop_agent(self):
        event = {"tool_name": "Read", "tool_input": {"file_path": str(self.tree / "app.py")}, "cwd": str(self.tree)}
        out = self.hook(["--confine"], event)
        self.assertEqual((out["permissionDecision"], out["permissionDecisionReason"]),
                         ("deny", guard.UNATTENDED_UNCHECKED))


def without_claude(folder, env=None):
    """env with a claude that exits 1 first on PATH, in folder, so the setup check a session start runs in this
    repo says it couldn't check the mods at once, and never runs the real claude (#658)."""
    env = dict(os.environ if env is None else env)
    stand_in = Path(folder) / "claude"
    stand_ins.install(stand_in.parent, stand_in.name, "#!/bin/sh\nexit 1\n")
    path = env.get("PATH", "").split(os.pathsep)
    if os.name == "nt":  # the stand-in can't be found there, so no folder holding a claude stays on PATH instead
        path = [part for part in path if not (part and shutil.which("claude", path=part))]
    env["PATH"] = os.pathsep.join([str(folder)] + path)
    return env


class SessionStart(unittest.TestCase):
    def test_all_passing_says_nothing(self):
        self.assertIsNone(session_start.report([("PASS", "python 3.12", None)]))

    def test_a_fail_leads_the_message(self):
        payload = session_start.report([
            ("WARN", "company: no company record yet", "Run /orientation"),
            ("FAIL", "hooks: core.hooksPath is not set", "git config core.hooksPath .githooks"),
        ])
        self.assertIn("core.hooksPath is not set", payload["systemMessage"])
        self.assertIn("+1 more", payload["systemMessage"])
        context = payload["hookSpecificOutput"]["additionalContext"]
        self.assertIn("git config core.hooksPath .githooks", context)
        self.assertEqual(payload["hookSpecificOutput"]["hookEventName"], "SessionStart")

    LOG_OFF = ("The usage log is off for this session; unset SANVIO_USAGE_LOG and start a new session "
               "to turn it back on.")

    def test_with_the_log_off_and_all_passing_it_says_only_that_the_log_is_off(self):
        payload = session_start.report([("PASS", "python 3.12", None)], log_off=True)
        self.assertEqual(payload, {"systemMessage": "[usage] " + self.LOG_OFF})

    def test_with_the_log_on_all_passing_still_says_nothing(self):
        self.assertIsNone(session_start.report([("PASS", "python 3.12", None)], log_off=False))

    def test_with_the_log_off_a_fail_still_leads_and_the_log_off_comes_after(self):
        payload = session_start.report([
            ("PASS", "python 3.12", None),
            ("FAIL", "hooks: core.hooksPath is not set", "git config core.hooksPath .githooks"),
        ], log_off=True)
        message = payload["systemMessage"]
        self.assertTrue(message.startswith("[setup] hooks: core.hooksPath is not set"), message)
        self.assertTrue(message.endswith(self.LOG_OFF), message)
        self.assertIn("git config core.hooksPath .githooks", payload["hookSpecificOutput"]["additionalContext"])

    def test_notes_come_after_the_log_off_each_on_its_own_line(self):
        payload = session_start.report([("PASS", "python 3.12", None)], log_off=True, notes=["one", "two"])
        self.assertEqual(payload["systemMessage"].splitlines(), ["[usage] " + self.LOG_OFF, "[usage] one",
                                                                 "[usage] two"])

    def test_detailed_mode_is_said_while_on_and_once_when_it_ends(self):
        import usage_log
        person = {"SANVIO_HEADLESS": "", "HARNESS_HEADLESS": "", "SANVIO_USAGE_LOG": "", "HARNESS_USAGE_LOG": ""}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, person):
            root = Path(tmp)
            self.assertEqual(session_start.detailed_notes(root), [])
            until = usage_log.opt_in(root)
            self.assertEqual(session_start.detailed_notes(root), [session_start.DETAILED_ON.format(until)])
            usage_log.detailed_path(root).write_text(json.dumps({"until": "2020-01-01"}), encoding="utf-8")
            self.assertEqual(session_start.detailed_notes(root), [session_start.DETAILED_ENDED.format(" on 2020-01-01")])
            self.assertFalse(usage_log.detailed_path(root).exists())
            self.assertEqual(session_start.detailed_notes(root), [])

    def test_a_headless_session_leaves_the_ended_notice_for_the_person(self):
        import usage_log
        person = {"SANVIO_HEADLESS": "", "HARNESS_HEADLESS": "", "SANVIO_USAGE_LOG": "", "HARNESS_USAGE_LOG": ""}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, person):
            root = Path(tmp)
            usage_log.opt_in(root)
            usage_log.detailed_path(root).write_text(json.dumps({"until": "2020-01-01"}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
                self.assertEqual(session_start.detailed_notes(root), [])
            self.assertEqual(session_start.detailed_notes(root), [session_start.DETAILED_ENDED.format(" on 2020-01-01")])

    def test_an_old_state_folder_is_moved_and_said_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".harness" / "factories").mkdir(parents=True)
            first = session_start.startup(Path(tmp))
            self.assertTrue((Path(tmp) / ".sanvio" / "factories").is_dir())
            self.assertFalse((Path(tmp) / ".harness").exists())
            self.assertIn("moved .harness/ to .sanvio/", first["hookSpecificOutput"]["additionalContext"])
            again = session_start.startup(Path(tmp)) or {}
            self.assertNotIn("moved .harness/", json.dumps(again))

    def test_a_move_that_fails_is_said_with_its_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".harness").mkdir()
            with mock.patch("os.rename", side_effect=PermissionError(13, "Permission denied")):
                payload = session_start.startup(Path(tmp))
            self.assertIn("couldn't move .harness/ to .sanvio/ (Permission denied)",
                          payload["hookSpecificOutput"]["additionalContext"])

    def test_the_hook_runs_and_prints_json_or_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run([sys.executable, str(HOOKS / "session_start.py")], env=without_claude(tmp),
                                 capture_output=True, text=True, check=True, timeout=60, encoding="utf-8").stdout
        if out:
            self.assertIn("systemMessage", json.loads(out))
            self.assertIn("mods: couldn't check", out)


@unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "Claude Code runs a hook's command with bash")
class OutsideTheClone(unittest.TestCase):
    """A session can start in a folder with none of the factory's files while its .claude/settings.json still
    loads, as Claude's desktop app does when it opens a scratch workspace. python3 exits 2 for a script it can't
    find, and Claude Code reads 2 as "block": every prompt was refused. Now a logger skips, the session start says
    where the session is, and the guard still refuses each tool call, saying why."""

    def setUp(self):
        self.elsewhere = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.elsewhere, ignore_errors=True)
        self.hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]

    def commands(self, script):
        return sorted({hook["command"] for blocks in self.hooks.values() for block in blocks
                       for hook in block["hooks"] if script in hook["command"]})

    def run_hook(self, command, folder, stdin="{}"):
        stand_in = Path(self.elsewhere) / "bin"
        stand_in.mkdir(exist_ok=True)
        env = without_claude(stand_in, dict(os.environ, CLAUDE_PROJECT_DIR=str(folder), SANVIO_USAGE_LOG="off",
                                            SANVIO_RETRO="off"))
        return subprocess.run(["bash", "-c", command], cwd=str(folder), input=stdin, env=env, capture_output=True,
                              text=True, timeout=60, encoding="utf-8")

    def test_every_hook_command_names_a_script_the_tests_know(self):
        named = {re.search(r"hooks/(\w+)\.py", hook["command"]).group(1) for blocks in self.hooks.values()
                 for block in blocks for hook in block["hooks"]}
        self.assertEqual(named, {"guard", "usage_log", "session_start", "session_retro", "until_done"})

    def test_the_loggers_skip_where_their_script_isnt(self):
        for script in ("usage_log.py", "session_retro.py", "until_done.py"):
            for command in self.commands(script):
                with self.subTest(command=command):
                    done = self.run_hook(command, self.elsewhere)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertEqual(done.stderr, "")

    def test_the_session_start_says_the_session_isnt_in_a_clone(self):
        for command in self.commands("session_start.py"):
            done = self.run_hook(command, self.elsewhere)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("isn't a Sanvio Factory clone", done.stdout)
            self.assertIn(self.elsewhere, done.stdout)

    def test_the_guard_still_refuses_every_tool_call_and_says_why(self):
        for command in self.commands("guard.py"):
            done = self.run_hook(command, self.elsewhere, json.dumps({"tool_name": "Read", "tool_input": {
                "file_path": "README.md"}}))
            self.assertEqual(done.returncode, 2)
            self.assertIn("isn't in a Sanvio Factory clone", done.stderr)

    def test_in_the_clone_each_command_runs_its_script(self):
        secret = "." + "env"  # spelled in parts, so the guard reading this file's own edits doesn't stop on it
        for command in self.commands("guard.py"):
            done = self.run_hook(command, ROOT, json.dumps({"tool_name": "Read", "tool_input": {
                "file_path": str(ROOT / "README.md")}, "cwd": str(ROOT)}))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn("isn't in a Sanvio Factory clone", done.stderr)
            done = self.run_hook(command, ROOT, json.dumps({"tool_name": "Read", "tool_input": {
                "file_path": str(ROOT / secret)}, "cwd": str(ROOT)}))
            self.assertIn("deny", done.stdout)
        for command in self.commands("session_start.py"):
            self.assertNotIn("isn't a Sanvio Factory clone", self.run_hook(command, ROOT).stdout)



STORE_ALIAS = ("#!/bin/sh\n"
               "echo 'Python was not found; run without arguments to install from the Microsoft Store' >&2\n"
               "exit 49\n")


class HookPython(unittest.TestCase):
    """.claude/hooks/python.sh runs each hook's script with a Python that works. On Windows python3 is often only
    the Microsoft Store's alias, which exits 49: the guard then never ran, and Claude Code, reading any exit but 2
    as a non-blocking error, let every tool call through unchecked."""

    def setUp(self):
        self.bash = stand_ins.bash()
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        # Nothing on PATH but the stand-ins and sh, so no real Python is found by name. Off Windows sh is linked
        # in, since the folder it lives in can hold a Python too, as /usr/bin does on Ubuntu. Git for Windows'
        # sh.exe can't be moved from its folder, which holds none.
        if os.name == "nt":
            self.path = [str(self.bin), str(Path(self.bash).parent)]
        else:
            os.symlink(shutil.which("sh") or "/bin/sh", str(self.bin / "sh"))
            self.path = [str(self.bin)]
        self.log = self.tmp / "started"
        self.hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]

    def real(self, name, strip=None):
        """A stand-in Python called name that logs its start and runs this one; strip drops a first argument."""
        python = sys.executable.replace("\\", "/")
        drop = '[ "$1" = "{}" ] && shift\n'.format(strip) if strip else ""
        stand_ins.install(self.bin, name, '#!/bin/sh\necho {} >> "{}"\n{}exec "{}" "$@"\n'.format(
            name, str(self.log).replace("\\", "/"), drop, python))

    def alias(self, name):
        stand_ins.install(self.bin, name, STORE_ALIAS)

    def command(self, script):
        [found] = {hook["command"] for blocks in self.hooks.values() for block in blocks for hook in block["hooks"]
                   if '/{}"'.format(script) in hook["command"]}
        return found

    def run_hook(self, command, stdin="{}", windows=True):
        env = dict(os.environ, PATH=os.pathsep.join(self.path),
                   CLAUDE_PROJECT_DIR=str(ROOT), SANVIO_USAGE_LOG="off", SANVIO_RETRO="off",
                   OS="Windows_NT" if windows else "Darwin")
        return subprocess.run([self.bash, "-c", command], cwd=str(ROOT), input=stdin, env=env, capture_output=True,
                              text=True, timeout=60, encoding="utf-8")

    def read_event(self):
        secret = "." + "env"  # spelled in parts, so the guard reading this file's own edits doesn't stop on it
        return json.dumps({"tool_name": "Read", "tool_input": {"file_path": str(ROOT / secret)}, "cwd": str(ROOT)})

    def started(self):
        return self.log.read_text(encoding="utf-8").split() if self.log.exists() else []

    def test_every_hook_command_runs_its_script_through_the_launcher(self):
        for blocks in self.hooks.values():
            for block in blocks:
                for hook in block["hooks"]:
                    command = hook["command"]
                    self.assertNotIn("python3", command)
                    self.assertRegex(command, r'sh "(\$p|\$\{CLAUDE_PROJECT_DIR:-\.\}/\.claude/hooks/python\.sh)"')
        self.assertIn('sh "$p" --closed "$f"', self.command("guard.py"))
        self.assertIn("--tell", self.command("session_start.py"))

    def test_with_python3_the_store_alias_the_guard_runs_on_python(self):
        self.alias("python3")
        self.real("python")
        done = self.run_hook(self.command("guard.py"), self.read_event())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.started()[-1], "python")

    def test_with_only_py_the_guard_runs_on_py_3(self):
        self.alias("python3")
        self.real("py", strip="-3")
        done = self.run_hook(self.command("guard.py"), self.read_event())
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"], "deny", done.stderr)
        self.assertEqual(self.started()[-1], "py")

    def test_with_no_python_the_guard_refuses_and_the_others_carry_on(self):
        self.alias("python3")
        self.alias("python")
        done = self.run_hook(self.command("guard.py"), self.read_event())
        self.assertEqual(done.returncode, 2)
        self.assertIn("Refused: No Python 3.9 or newer runs here", done.stderr)
        done = self.run_hook(self.command("usage_log.py"))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        done = self.run_hook(self.command("session_start.py"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("The guard can't run, so every tool call will be refused", done.stdout)

    def test_a_missing_launcher_refuses_the_guard(self):
        folder = self.tmp / "clone"
        (folder / ".claude" / "hooks").mkdir(parents=True)
        shutil.copy2(HOOKS / "guard.py", folder / ".claude" / "hooks" / "guard.py")
        self.real("python3")
        done = self.run_hook(self.command("guard.py").replace("${CLAUDE_PROJECT_DIR:-.}", str(folder).replace(
            "\\", "/")), self.read_event())
        self.assertEqual(done.returncode, 2)
        self.assertIn("no .claude/hooks/python.sh", done.stderr)

    def test_off_windows_python3_runs_the_script_with_no_probe(self):
        self.real("python3")
        done = self.run_hook(self.command("guard.py"), self.read_event(), windows=False)
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"], "deny", done.stderr)
        self.assertEqual(self.started(), ["python3"])

    def test_which_names_the_python_it_would_use(self):
        launcher = str(HOOKS / "python.sh").replace("\\", "/")
        self.alias("python3")
        self.real("python")
        done = self.run_hook('sh "{}" --which'.format(launcher))
        self.assertEqual((done.returncode, done.stdout), (0, "python\n"), done.stderr)
        (self.bin / "python").unlink()
        done = self.run_hook('sh "{}" --which'.format(launcher))
        self.assertEqual((done.returncode, done.stdout), (1, ""), done.stderr)


if __name__ == "__main__":
    unittest.main()
