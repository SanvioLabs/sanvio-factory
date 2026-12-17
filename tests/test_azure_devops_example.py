"""Run with: python3 -m unittest tests.test_azure_devops_example

SPEC-011 T006: examples/azure-devops/ sets up the server the way check_setup.py and guard.py expect, and its
README names no tool the guard wouldn't treat as it says."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "azure-devops"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
import check_setup  # noqa: E402 (the import needs scripts/ on the path first)
import guard  # noqa: E402 (the same, for .claude/hooks/)
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)

# A tool name of the server's, as the README writes one in backticks.
TOOL = re.compile(r"`((?:core|wit|repo|search|work|wiki|pipelines|testplan|advsec)(?:_[a-z_]+)?)`")


def readme():
    return (EXAMPLE / "README.md").read_text(encoding="utf-8")


def section(heading):
    """The text under a ## heading, up to the next one."""
    text = readme()
    start = text.index("\n## " + heading + "\n")
    end = text.find("\n## ", start + 1)
    return text[start:end if end > 0 else len(text)]


def server():
    return json.loads((EXAMPLE / "mcp-config.json").read_text(encoding="utf-8"))["mcpServers"]["azure-devops"]


class Example(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def data_row(self):
        """The company/DATA.md table the README shows, header and row."""
        table = []
        for line in section("Set it up").splitlines():
            if line.strip().startswith("|"):
                table.append(line)
            elif table:
                break
        self.assertIn("Cleared for this tool", table[0] if table else "")
        self.assertGreaterEqual(len(table), 3, "the README shows the DATA.md header, its rule and a row")
        return "\n".join(line.strip() for line in table) + "\n"

    def test_the_config_names_one_server_and_passes_the_setup_check(self):
        config = json.loads((EXAMPLE / "mcp-config.json").read_text(encoding="utf-8"))
        self.assertEqual(list(config["mcpServers"]), [guard.ADO_SERVER])
        (self.root / ".mcp.json").write_text((EXAMPLE / "mcp-config.json").read_text(encoding="utf-8"), encoding="utf-8")
        (self.root / "company").mkdir()
        (self.root / "company" / "DATA.md").write_text(self.data_row(), encoding="utf-8")
        stand_ins.skip_on_windows("az")  # check_setup runs the az it's given, which a script can't be there
        az = self.root / "az"
        run = stand_ins.install(az.parent, az.name, "#!/bin/sh\nexit 0\n", test=self)
        status, line, fix = check_setup.check_azure_devops(self.root, which=lambda name: str(run))
        self.assertEqual(status, "PASS", (line, fix))

    def test_the_row_the_readme_shows_clears_the_project_its_ask_names(self):
        (self.root / "company").mkdir()
        (self.root / "company" / "DATA.md").write_text(self.data_row(), encoding="utf-8")
        organisation = server()["args"][server()["args"].index("@azure-devops/mcp@" + self.version()) + 1]
        self.assertEqual(guard.ado_cleared(organisation, str(self.root)), {"website"})
        self.assertIn("in the Website project", readme())

    def version(self):
        return [arg for arg in server()["args"] if arg.startswith("@azure-devops/mcp@")][0].rsplit("@", 1)[1]

    def test_the_pin_is_the_release_the_readme_says_was_read(self):
        self.assertRegex(self.version(), r"^\d+\.\d+\.\d+$")
        self.assertIn("v{}".format(self.version()), readme())

    def test_the_lookups_it_lists_are_exactly_the_guard_s(self):
        self.assertEqual(set(TOOL.findall(section("What it can read"))), set(guard.ADO_LOOKUPS))

    def test_every_tool_it_says_it_can_t_use_is_refused(self):
        refused = set(TOOL.findall(section("What it can't do")))
        self.assertTrue({"wit_work_item_write", "repo_pull_request_write", "repo_file_write",
                         "wiki_upsert_page", "core_list_projects"} <= refused, refused)
        with mock.patch.object(guard, "ROOT", str(self.root)):
            for tool in refused:
                with self.subTest(tool=tool):
                    why = guard.ado_refusal("mcp__azure-devops__" + tool, {"project": "Website"})
                    self.assertIn("isn't one of the azure-devops server's lookups", why or "")

    def test_every_tool_it_names_is_a_lookup_or_one_it_says_it_can_t_use(self):
        named = set(TOOL.findall(readme()))
        listed = set(TOOL.findall(section("What it can read"))) | set(TOOL.findall(section("What it can't do")))
        self.assertEqual(named - listed, set())

    def test_it_asks_for_a_sign_in_that_sees_only_the_cleared_projects(self):
        text = section("Set it up")
        self.assertIn("az login", text)
        self.assertIn("sees only the projects", text)

    def test_the_organisation_is_invented_and_no_tracked_config_names_one(self):
        """PRIV-001: the example's organisation is invented, and no config git tracks names a server. A person's
        own untracked .mcp.json, set up as the README says, is theirs: it isn't read, and a failure prints no
        file's contents."""
        self.assertIn("fabrikam-example", server()["args"])
        for name in check_setup.MCP_SOURCES:
            tracked = subprocess.run(["git", "-C", str(ROOT), "show", ":" + name], capture_output=True, text=True, encoding="utf-8")
            if tracked.returncode == 0:
                self.assertFalse("@azure-devops/mcp" in tracked.stdout,
                                 "{} is tracked and names an Azure DevOps server".format(name))

    def test_the_example_is_listed_in_agents_md(self):
        """T008: AGENTS.md's Examples table points an agent at this folder, and says when to read it."""
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        examples = text.split("## Examples", 1)[1]
        rows = [line for line in examples.splitlines() if line.startswith("| [`examples/azure-devops/`]")]
        self.assertEqual(len(rows), 1, "no row for examples/azure-devops/ in AGENTS.md's Examples table")
        for words in ("Azure DevOps", "Read it when"):
            self.assertIn(words, rows[0])

    def test_the_figure_parses_and_its_alt_text_names_both_layers(self):
        ET.parse(str(EXAMPLE / "how-it-fits.svg"))
        alt = re.search(r"!\[([^\]]+)\]\(how-it-fits\.svg\)", readme())
        self.assertIsNotNone(alt)
        for words in ("az login", "company/DATA.md", "lookup"):
            self.assertIn(words, alt.group(1))


if __name__ == "__main__":
    unittest.main()


class LoopDocs(unittest.TestCase):
    """SPEC-011 T022: the docs for the loop on Azure Repos say what the code does: the permissions it reads
    before a run, the sign-in it should have, what it refuses, and the setup check's line."""

    def setUp(self):
        import loop
        self.loop = loop
        self.text = section("The loop on Azure Repos")

    def test_the_loop_section_names_each_permission_the_loop_checks_before_a_run(self):
        for name, _ in self.loop.AzureCodeHost.GIT_NEEDED:
            self.assertIn("*{}*".format(name), self.text)
        for never in ("Bypass policies", "Force push", "Manage\npermissions", "Edit policies", "Delete repository"):
            self.assertIn(never, self.text)

    def test_the_loop_gets_an_az_sign_in_of_its_own_that_the_sandbox_denies(self):
        self.assertIn('AZURE_CONFIG_DIR="$HOME/.azure-loop" az login', self.text)
        moved = Path(tempfile.mkdtemp()) / ".azure-loop"
        denied, _ = self.loop.sandbox_denials(Path.home(), ROOT, {"AZURE_CONFIG_DIR": str(moved)})
        self.assertIn(moved.resolve(), denied)

    def test_the_loop_section_names_git_credential_manager_and_the_setup_checks_line(self):
        self.assertIn("Git Credential Manager", self.text)
        status, line, _ = check_setup.check_azure_devops_loop(Path(tempfile.mkdtemp()))
        self.assertTrue(line.startswith("azure-devops loop: "))
        self.assertIn("`azure-devops loop` line", self.text)

    def test_how_it_works_names_everything_the_loop_refuses_at_start(self):
        text = (ROOT / "HOW-IT-WORKS.md").read_text(encoding="utf-8")
        start = text.index("**On a project on Azure Repos.**")
        part = text[start:text.index("\n**From a conversation,**", start)]
        for key in ("fork", "auto_merge", "review_label", "label_own_prs", "caller mode", "company/DATA.md",
                    "`review` and `grade`", "Retry-After", "POLICY"):
            self.assertIn(key, part)

    def test_the_ticket_steering_and_the_loop_skill_cover_a_work_item(self):
        tickets = (ROOT / "steering" / "tickets.md").read_text(encoding="utf-8")
        self.assertIn("**On Azure Boards,**", tickets)
        self.assertIn("Description", tickets)
        skill = (ROOT / "skills" / "loop-control" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("A project whose `origin` is on Azure Repos", skill)
        self.assertIn("ready tag", skill)

