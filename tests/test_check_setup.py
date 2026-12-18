"""Run with: python3 -m unittest discover -s tests"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_setup  # noqa: E402 (the import needs scripts/ on the path first)
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)

# Keep the person's own git config out of these repos, so an unset key is unset.
ISOLATED = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


class SetupCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.env = os.environ.copy()
        os.environ.update(ISOLATED)
        self.addCleanup(self.restore_env)

    def restore_env(self):
        os.environ.clear()
        os.environ.update(self.env)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root)] + list(args), check=True, env=ISOLATED)

    def wire_links(self):
        (self.root / "skills").mkdir()
        (self.root / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
        (self.root / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "skills").symlink_to(Path("..", "skills"), target_is_directory=True)
        (self.root / ".kiro" / "steering").mkdir(parents=True)
        (self.root / ".kiro" / "steering" / "project.md").symlink_to(Path("..", "..", "AGENTS.md"))

    def test_no_old_name_passes(self):
        self.assertEqual(check_setup.check_old_names(self.root, environ={})[0], "PASS")

    def test_an_old_variable_still_set_warns_with_its_new_name_and_never_its_value(self):
        status, line, fix = check_setup.check_old_names(self.root, environ={"HARNESS_RETRO": "secret-ish"})
        self.assertEqual(status, "WARN")
        self.assertIn("HARNESS_RETRO", line)
        self.assertIn("SANVIO_RETRO", fix)
        self.assertNotIn("secret-ish", line + fix)

    def test_an_old_state_folder_still_here_warns(self):
        (self.root / ".harness").mkdir()
        status, line, _ = check_setup.check_old_names(self.root, environ={})
        self.assertEqual(status, "WARN")
        self.assertIn(".harness/", line)

    def test_an_old_folder_and_an_old_variable_are_both_named(self):
        (self.root / ".harness").mkdir()
        status, line, fix = check_setup.check_old_names(self.root, environ={"HARNESS_RETRO": "on"})
        self.assertEqual(status, "WARN")
        self.assertIn(".harness/", line)
        self.assertIn("HARNESS_RETRO", line)
        self.assertIn("SANVIO_RETRO", fix)

    def test_the_check_runs_with_the_others(self):
        self.fake_gh()  # no claude on PATH, so the mods check never runs the real one
        self.assertIn("names:", " ".join(line for _, line, _ in check_setup.run(self.root)))

    def test_python_39_passes_and_38_fails(self):
        self.assertEqual(check_setup.check_python((3, 9, 0))[0], "PASS")
        self.assertEqual(check_setup.check_python((3, 8, 18))[0], "FAIL")

    def test_unset_hooks_path_fails_with_the_fix(self):
        status, line, fix = check_setup.check_hooks(self.root)
        self.assertEqual(status, "FAIL")
        self.assertIn("not set", line)
        self.assertIn("git config core.hooksPath .githooks", fix)

    def test_githooks_passes(self):
        self.git("config", "core.hooksPath", ".githooks")
        self.assertEqual(check_setup.check_hooks(self.root)[0], "PASS")

    def test_another_hooks_path_fails_and_names_it(self):
        self.git("config", "core.hooksPath", ".husky")
        status, line, _ = check_setup.check_hooks(self.root)
        self.assertEqual(status, "FAIL")
        self.assertIn(".husky", line)

    def test_wired_links_pass(self):
        self.wire_links()
        self.assertEqual(check_setup.check_links(self.root)[0], "PASS")

    def test_a_link_that_arrived_as_text_fails(self):
        self.wire_links()
        (self.root / ".claude" / "skills").unlink()
        (self.root / ".claude" / "skills").write_text("../skills", encoding="utf-8")
        status, line, _ = check_setup.check_links(self.root)
        self.assertEqual(status, "FAIL")
        self.assertIn(".claude/skills", line)

    def test_no_remote_passes(self):
        self.assertEqual(check_setup.check_remote(self.root)[0], "PASS")

    def test_the_public_factory_as_origin_warns(self):
        self.git("remote", "add", "origin", "git@github.com:SanvioLabs/sanvio-factory.git")
        status, line, fix = check_setup.check_remote(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("public Sanvio Factory", line)
        self.assertIn("private copy", fix)

    def test_its_old_address_is_not_recognised(self):
        # A clone still on the address from before the GitHub rename is told to set the new one by the upgrade page.
        self.git("remote", "add", "origin", "https://github.com/SanvioLabs/sanvio-harness-starter")
        status, line, _ = check_setup.check_remote(self.root)
        self.assertNotIn("public Sanvio Factory", line)

    def test_a_token_in_the_remote_url_is_never_printed(self):
        self.git("remote", "add", "origin", "https://someone:ghp_notarealtoken@github.com/acme/harness.git")
        _, line, _ = check_setup.check_remote(self.root)
        self.assertNotIn("ghp_notarealtoken", line)
        self.assertIn("https://github.com/acme/harness.git", line)

    def test_a_remote_s_control_characters_print_marked(self):
        # Before T076 a newline in origin printed a line of its own (review after Phase 13, security).
        self.git("remote", "add", "origin", "https://gitlab.example/o/r\n- forged \x1b[2J")
        _, line, _ = check_setup.check_remote(self.root)
        self.assertNotIn("\n", line)
        self.assertNotIn("\x1b", line)
        self.assertIn("r?- forged ?[2J", line)

    def test_the_example_proposal_passes_the_gate_in_this_repo(self):
        self.assertEqual(check_setup.check_gate(ROOT)[0], "PASS")

    def test_a_missing_example_warns_rather_than_fails(self):
        self.assertEqual(check_setup.check_gate(self.root)[0], "WARN")

    def test_no_company_record_warns_and_points_at_orientation(self):
        status, _, fix = check_setup.check_company(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("/orientation", fix)

    def test_a_written_company_record_passes(self):
        (self.root / "company").mkdir()
        (self.root / "company" / "COMPANY.md").write_text("# Company\n", encoding="utf-8")
        self.assertEqual(check_setup.check_company(self.root)[0], "PASS")

    def company_repo(self, origin="https://user:tok@github.com/acme/company.git"):
        company = self.root / "company"
        company.mkdir()
        subprocess.run(["git", "-C", str(company), "init", "-q"], check=True, env=ISOLATED)
        if origin:
            subprocess.run(["git", "-C", str(company), "remote", "add", "origin", origin],
                           check=True, env=ISOLATED)

    def fake_gh(self, script=None):
        """PATH holds only git and, given a script, a fake gh that runs it. Its arguments go to gh.args."""
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        folders = [str(bin_dir)]
        if os.name == "nt":
            # Windows starts git.exe by that name alone, and Git's launcher finds the rest of Git from its own
            # folder, so that folder goes on PATH instead: it holds git and none of gh.
            folders.append(str(Path(shutil.which("git")).parent))
        else:
            (bin_dir / "git").symlink_to(shutil.which("git"))
        if script is not None:
            gh = bin_dir / "gh"
            stand_ins.install(gh.parent, gh.name, '#!/bin/sh\necho "$@" >> "{}"\n{}\n'.format(self.root / "gh.args", script), test=self)
        os.environ["PATH"] = os.pathsep.join(folders)

    def assert_no_token(self, result):
        _, line, fix = result
        self.assertNotIn("tok", line + (fix or ""))
        args = self.root / "gh.args"
        if args.exists():
            self.assertNotIn("tok", args.read_text(encoding="utf-8"))

    def test_a_public_company_repo_fails(self):
        self.company_repo()
        self.fake_gh("echo PUBLIC")
        status, line, _ = check_setup.check_company(self.root)
        self.assertEqual(status, "FAIL")
        self.assertIn("https://github.com/acme/company", line)

    def test_a_remote_that_isn_t_a_plain_url_prints_as_a_placeholder_in_the_command(self):
        # Before T076 it printed the remote as it came, so a ; or $( in it ran as a command (review after
        # Phase 13, security). Before T080 it was quoted, which fish reads otherwise, and cut after quoting
        # (review after Phase 14, security).
        self.fake_gh()
        for origin in ("https://github.com/acme/co;touch x", "https://github.com/acme/co\\'\";touch pwned;#",
                       "https://github.com/acme/" + "a" * 300):
            with self.subTest(origin=origin[:40]):
                shutil.rmtree(self.root / "company", ignore_errors=True)
                self.company_repo(origin=origin)
                _, _, fix = check_setup.check_company(self.root)
                self.assertIn("gh repo view <company/'s origin URL> --json visibility", fix)
                self.assertNotIn("touch", fix)

    def test_a_plain_remote_prints_as_it_is_in_the_command(self):
        self.company_repo(origin="https://github.com/acme/company.git")
        self.fake_gh()
        _, _, fix = check_setup.check_company(self.root)
        self.assertIn("gh repo view https://github.com/acme/company --json visibility", fix)

    def test_a_remote_starting_with_a_dash_never_reaches_gh(self):
        # Before T080 it went to gh as a flag, --web opening a browser (review after Phase 14, security).
        self.company_repo(origin=None)
        with open(self.root / "company" / ".git" / "config", "a", encoding="utf-8") as config:
            config.write('[remote "origin"]\n\turl = --web\n')
        self.fake_gh("echo PRIVATE")
        status, _, fix = check_setup.check_company(self.root)
        self.assertEqual(status, "WARN")
        self.assertFalse((self.root / "gh.args").exists())
        self.assertIn("<company/'s origin URL>", fix)

    def test_a_private_company_repo_passes(self):
        self.company_repo()
        self.fake_gh("echo PRIVATE")
        result = check_setup.check_company(self.root)
        self.assertEqual(result[0], "PASS")
        self.assert_no_token(result)

    def test_an_internal_company_repo_passes(self):
        self.company_repo()
        self.fake_gh("echo INTERNAL")
        result = check_setup.check_company(self.root)
        self.assertEqual(result[0], "PASS")
        self.assert_no_token(result)

    def test_a_gh_error_warns_with_the_command(self):
        self.company_repo()
        self.fake_gh('echo "could not resolve $3 tok" >&2; exit 1')
        result = check_setup.check_company(self.root)
        self.assertEqual(result[0], "WARN")
        self.assertIn("gh repo view https://github.com/acme/company --json visibility", result[2])
        self.assert_no_token(result)

    def test_no_gh_warns_with_the_command(self):
        self.company_repo()
        self.fake_gh()
        status, _, fix = check_setup.check_company(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("gh repo view https://github.com/acme/company --json visibility", fix)

    def test_a_company_repo_with_no_origin_warns(self):
        self.company_repo(origin=None)
        self.fake_gh("echo PRIVATE")
        status, line, fix = check_setup.check_company(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("no origin", line)
        self.assertIn("gh repo view", fix)

    def test_an_ssh_origin_is_asked_about_as_https(self):
        self.company_repo(origin="git@github.com:acme/company.git")
        self.fake_gh("echo PRIVATE")
        self.assertEqual(check_setup.check_company(self.root)[0], "PASS")
        self.assertIn("https://github.com/acme/company", (self.root / "gh.args").read_text(encoding="utf-8"))

    def test_a_company_record_committed_in_the_harness_warns(self):
        (self.root / "company").mkdir()
        (self.root / "company" / "COMPANY.md").write_text("# Company\n", encoding="utf-8")
        self.git("add", "company/COMPANY.md")
        status, line, fix = check_setup.check_company(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("committed in this repo", line)
        self.assertIn("gh repo view --json visibility", fix)

    def test_the_company_record_never_gets_committed_by_default(self):
        def ignored(path):
            return subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", path],
                                  env=ISOLATED).returncode == 0
        self.assertTrue(ignored("company/README.md"))
        self.assertTrue(ignored("company/COMPANY.md"))
        self.assertTrue(ignored("company/x/y"))

    def written_record(self, origin):
        """A record in a copy whose .gitignore no longer holds company/: these test repos have none."""
        (self.root / "company").mkdir()
        (self.root / "company" / "COMPANY.md").write_text("# Company\n", encoding="utf-8")
        self.git("remote", "add", "origin", origin)

    def test_a_record_not_ignored_in_a_copy_of_the_public_starter_warns_until_ignored(self):
        self.written_record("https://github.com/SanvioLabs/sanvio-factory.git")
        status, line, fix = check_setup.check_company(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("public Sanvio Factory", line)
        self.assertIn("Put company/ back in .gitignore", fix)
        (self.root / ".gitignore").write_text("company/\n", encoding="utf-8")
        self.assertEqual(check_setup.check_company(self.root)[0], "PASS")

    def test_a_record_not_ignored_in_a_copy_that_pushes_to_a_public_repo_warns(self):
        self.written_record("git@github.com:acme/factory.git")
        self.fake_gh('case "$*" in *acme/public*) echo PUBLIC ;; *) echo PRIVATE ;; esac')
        self.assertEqual(check_setup.check_company(self.root)[0], "PASS")
        self.git("config", "remote.origin.pushurl", "https://github.com/acme/public.git")
        status, line, _ = check_setup.check_company(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("https://github.com/acme/public", line)

    def test_a_record_not_ignored_where_gh_cant_say_warns(self):
        self.written_record("https://github.com/acme/factory.git")
        self.fake_gh("exit 1")
        status, line, _ = check_setup.check_company(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("couldn't confirm", line)

    def test_a_record_not_ignored_in_a_private_copy_passes(self):
        for said in ("PRIVATE", "INTERNAL"):
            with self.subTest(said=said):
                shutil.rmtree(self.root / "company", ignore_errors=True)
                subprocess.run(["git", "-C", str(self.root), "remote", "remove", "origin"],
                               capture_output=True, env=ISOLATED)
                self.written_record("https://github.com/acme/factory.git")
                shutil.rmtree(self.root / "bin", ignore_errors=True)
                os.environ["PATH"] = self.env.get("PATH", "")
                self.fake_gh("echo " + said)
                self.assertEqual(check_setup.check_company(self.root)[0], "PASS")

    def test_a_committed_record_with_a_public_origin_fails_in_every_remote_form(self):
        for remote in ("git@github.com:acme/pub.git", "ssh://git@github.com/acme/pub.git",
                       "ssh://github.com:22/acme/pub.git", "https://github.com/acme/pub/",
                       "https://github.com/acme/pub.git/", "git+ssh://git@github.com/acme/pub.git",
                       "SSH://git@github.com/acme/pub.git", "HTTPS://github.com/acme/pub.git"):
            with self.subTest(remote=remote):
                shutil.rmtree(self.root / "company", ignore_errors=True)
                subprocess.run(["git", "-C", str(self.root), "remote", "remove", "origin"],
                               capture_output=True, env=ISOLATED)
                self.written_record(remote)
                self.git("add", "-f", "company/COMPANY.md")
                shutil.rmtree(self.root / "bin", ignore_errors=True)
                os.environ["PATH"] = self.env.get("PATH", "")
                self.fake_gh("echo PUBLIC")
                status, line, _ = check_setup.check_company(self.root)
                self.assertEqual(status, "FAIL", line)
                self.assertIn("https://github.com/acme/pub,", line)

    def test_a_committed_record_is_checked_against_every_push_url(self):
        self.written_record("git@github.com:acme/factory.git")
        self.git("add", "-f", "company/COMPANY.md")
        self.fake_gh('case "$*" in *acme/public*) echo PUBLIC ;; *) echo PRIVATE ;; esac')
        status, line, _ = check_setup.check_company(self.root)
        self.assertEqual(status, "PASS")
        self.assertIn("pushes only to private repos", line)
        self.git("config", "remote.origin.pushurl", "https://github.com/acme/public.git")
        status, line, fix = check_setup.check_company(self.root)
        self.assertEqual(status, "FAIL")
        self.assertIn("https://github.com/acme/public", line)
        self.assertIn("git rm -r --cached company", fix)

    def write_skill(self, folder, name):
        path = Path(folder) / name / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("---\nname: {}\ndescription: x\n---\n".format(name), encoding="utf-8")

    def test_a_personal_skill_with_a_repo_skills_name_warns(self):
        home = self.root / "home"
        self.write_skill(self.root / "skills", "review-pr")
        self.write_skill(home / ".claude" / "skills", "review-pr")
        status, line, _ = check_setup.check_shadowed_skills(self.root, home)
        self.assertEqual(status, "WARN")
        self.assertIn("review-pr", line)

    def test_a_personal_skill_renamed_by_frontmatter_still_counts(self):
        home = self.root / "home"
        self.write_skill(self.root / "skills", "review-pr")
        folder = home / ".claude" / "skills" / "my-pr-review"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: review-pr\ndescription: x\n---\n", encoding="utf-8")
        self.assertEqual(check_setup.check_shadowed_skills(self.root, home)[0], "WARN")

    def test_different_personal_skills_pass(self):
        home = self.root / "home"
        self.write_skill(self.root / "skills", "review-pr")
        self.write_skill(home / ".claude" / "skills", "archify")
        self.assertEqual(check_setup.check_shadowed_skills(self.root, home)[0], "PASS")

    def test_no_personal_skills_folder_passes(self):
        self.write_skill(self.root / "skills", "review-pr")
        self.assertEqual(check_setup.check_shadowed_skills(self.root, self.root / "nohome")[0], "PASS")

    MCP_FIX = ("Add it to the Approved tools table in steering/data-and-tools.md once the customer "
               "has agreed to it, or remove it")

    def write_approved(self, *rows, extra=""):
        table = "".join("| {} | business | 2026-11-01 |\n".format(row) for row in rows)
        path = self.root / "steering" / "data-and-tools.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Data and tools\n\n## Approved tools\n\nIntro.\n\n| Tool | Plan | Checked |\n"
                        "|---|---|---|\n| _your coding agent_ | _personal_ | _the date_ |\n" + table +
                        "\nAfter the table.\n\n## What may go to an AI coding tool\n\n"
                        "| Fine | Not without written permission |\n|---|---|\n"
                        "| Source code | Customers' personal data |\n" + extra, encoding="utf-8")

    def write_servers(self, source, servers):
        path = self.root / source
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")

    def test_no_mcp_config_passes(self):
        self.write_approved("github")
        status, line, fix = check_setup.check_mcp(self.root)
        self.assertEqual(status, "PASS")
        self.assertTrue(line.startswith("mcp: "))
        self.assertIsNone(fix)

    def test_a_listed_server_in_another_letter_case_passes_and_is_named(self):
        self.write_approved("`GitHub`")
        self.write_servers(".mcp.json", {"github": {"command": "gh-mcp"}})
        status, line, _ = check_setup.check_mcp(self.root)
        self.assertEqual(status, "PASS")
        self.assertIn("github", line)

    def assert_unlisted_warns(self, source):
        self.write_approved("github")
        self.write_servers(source, {"linear": {"command": "linear-mcp"}})
        status, line, fix = check_setup.check_mcp(self.root)
        self.assertEqual(status, "WARN")
        self.assertTrue(line.startswith("mcp: "))
        self.assertIn("linear ({})".format(source), line)
        self.assertIn(self.MCP_FIX, fix)

    def test_an_unlisted_server_in_mcp_json_warns(self):
        self.assert_unlisted_warns(".mcp.json")

    def test_an_unlisted_server_in_claude_settings_warns(self):
        self.assert_unlisted_warns(".claude/settings.json")

    def test_an_unlisted_server_in_claude_local_settings_warns(self):
        self.assert_unlisted_warns(".claude/settings.local.json")

    def test_a_server_matching_only_an_italic_placeholder_warns(self):
        self.write_approved("_github_", "*linear*")
        self.write_servers(".mcp.json", {"github": {}, "linear": {}})
        status, line, _ = check_setup.check_mcp(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("github (.mcp.json)", line)
        self.assertIn("linear (.mcp.json)", line)

    def test_a_config_that_isn_t_json_warns_without_a_crash(self):
        self.write_approved("github")
        (self.root / ".mcp.json").write_text("{not json", encoding="utf-8")
        status, line, _ = check_setup.check_mcp(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn(".mcp.json can't be read", line)

    def test_an_mcp_servers_that_isn_t_an_object_warns_beside_an_unlisted_server(self):
        self.write_approved("github")
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "settings.json").write_text(json.dumps({"mcpServers": ["github"]}), encoding="utf-8")
        self.write_servers(".mcp.json", {"linear": {}})
        status, line, fix = check_setup.check_mcp(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn(".claude/settings.json can't be read", line)
        self.assertIn("linear (.mcp.json)", line)
        self.assertIn(self.MCP_FIX, fix)

    def test_a_server_s_env_headers_and_args_are_never_printed(self):
        self.write_approved("github")
        self.write_servers(".mcp.json", {"linear": {
            "command": "npx", "args": ["--api-key-arg-text"], "env": {"TOKEN": "s3cret-value"},
            "headers": {"Authorization": "Bearer header-value"}}})
        status, line, fix = check_setup.check_mcp(self.root)
        self.assertEqual(status, "WARN")
        for value in ("s3cret-value", "header-value", "--api-key-arg-text", "TOKEN", "Authorization"):
            self.assertNotIn(value, line + fix)

    def test_a_name_only_in_the_plan_column_or_another_table_is_not_approved(self):
        self.write_approved("github", extra="| linear | x |\n")
        (self.root / "steering" / "data-and-tools.md").write_text(
            (self.root / "steering" / "data-and-tools.md").read_text(encoding="utf-8").replace(
                "| github | business |", "| github | slack |"), encoding="utf-8")
        self.write_servers(".mcp.json", {"slack": {}, "source code": {}, "linear": {}})
        status, line, _ = check_setup.check_mcp(self.root)
        self.assertEqual(status, "WARN")
        for name in ("slack", "source code", "linear"):
            self.assertIn("{} (.mcp.json)".format(name), line)

    def test_servers_under_the_home_folder_are_never_named(self):
        self.write_approved("github")
        home = self.root / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "settings.json").write_text(json.dumps({"mcpServers": {"homeonly": {}}}), encoding="utf-8")
        (home / ".claude.json").write_text(json.dumps({"mcpServers": {"homeuser": {}}}), encoding="utf-8")
        self.fake_gh()
        lines = [line for _, line, _ in check_setup.run(self.root, home) if line.startswith("mcp:")]
        self.assertEqual(len(lines), 1)
        self.assertNotIn("homeonly", lines[0])
        self.assertNotIn("homeuser", lines[0])

    def test_an_env_key_named_like_a_tool_is_not_a_server(self):
        self.write_approved("github")
        self.write_servers(".mcp.json", {"linear": {"env": {"github": "x"}}})
        status, line, _ = check_setup.check_mcp(self.root)
        self.assertEqual(status, "WARN")
        self.assertIn("linear (.mcp.json)", line)
        self.assertNotIn("github", line)

    def test_the_mcp_check_runs_with_the_others(self):
        self.fake_gh()
        self.assertTrue(any(line.startswith("mcp:") for _, line, _ in check_setup.run(self.root)))

    def test_azure_devops_config_check_runs_with_the_others(self):
        self.fake_gh()
        self.assertTrue(any(line.startswith("azure-devops:") for _, line, _ in check_setup.run(self.root)))

    def test_projects_are_never_committed_but_stay_searchable(self):
        def ignored(path):
            return subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", path],
                                  env=ISOLATED).returncode == 0
        self.assertTrue(ignored("projects/billing/app.py"))
        self.assertFalse(ignored("projects/README.md"))
        searchable = (ROOT / ".ignore").read_text(encoding="utf-8")
        self.assertIn("!/projects/", searchable)
        self.assertIn("!/company/", searchable)


ADO_DATA = """# Where company data lives

| Source | What's there | How you reach it | Cleared for this tool | Owner | Quality | Last checked |
|---|---|---|---|---|---|---|
| Azure DevOps: fabrikam-example/Website | Work items, repos, wiki | azure-devops MCP server, read-only | yes | Lead | source of record | 2026-12-10 |
| Azure DevOps: fabrikam-example/Payroll | Payroll code | azure-devops MCP server | no | Finance | source of record | 2026-12-10 |
| Azure DevOps: other-org/Website | Another organisation's | azure-devops MCP server | yes | Lead | source of record | 2026-12-10 |
"""


class HookPython(unittest.TestCase):
    """check_setup asks .claude/hooks/python.sh which Python the hooks would run on, and fails where there's none."""

    def done(self, code, out=""):
        return subprocess.CompletedProcess([], code, out, "")

    def test_a_python_the_launcher_finds_passes_and_names_it(self):
        run = mock.Mock(return_value=self.done(0, "py -3\n"))
        self.assertEqual(check_setup.check_hook_python(ROOT, run=run, shell="sh"),
                         ("PASS", "hooks' python: py -3", None))
        argv = run.call_args[0][0]
        self.assertEqual(argv, ["sh", str(ROOT / ".claude" / "hooks" / "python.sh"), "--which"])

    def test_no_python_fails_and_says_the_guard_refuses(self):
        status, line, fix = check_setup.check_hook_python(ROOT, run=mock.Mock(return_value=self.done(1)), shell="sh")
        self.assertEqual(status, "FAIL")
        self.assertIn("the guard refuses every tool call", line)
        self.assertIn("App execution aliases", fix)

    def test_no_sh_or_no_launcher_fails(self):
        self.assertEqual(check_setup.check_hook_python(ROOT, run=mock.Mock(), shell="")[0], "FAIL")
        with tempfile.TemporaryDirectory() as tmp:
            status, line, _ = check_setup.check_hook_python(tmp, run=mock.Mock(), shell="sh")
        self.assertEqual(status, "FAIL")
        self.assertIn("python.sh isn't there", line)

    def test_a_launcher_that_cant_start_fails(self):
        run = mock.Mock(side_effect=OSError(2, "no such file"))
        self.assertEqual(check_setup.check_hook_python(ROOT, run=run, shell="sh")[0], "FAIL")

    def test_on_windows_the_shell_is_gits_beside_its_exec_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp) / "Git"
            (top / "bin").mkdir(parents=True)
            (top / "bin" / "sh.exe").write_bytes(b"")
            exec_path = str(top / "mingw64" / "libexec" / "git-core")
            self.assertEqual(check_setup.hook_shell(windows=True, exec_path=exec_path), str(top / "bin" / "sh.exe"))
            (top / "bin" / "sh.exe").unlink()
            self.assertIsNone(check_setup.hook_shell(windows=True, exec_path=exec_path))
        self.assertIsNone(check_setup.hook_shell(windows=True, exec_path=""))

    @unittest.skipUnless(shutil.which("sh") or os.name == "nt", "no sh here")
    def test_on_this_machine_the_hooks_python_is_found(self):
        self.assertEqual(check_setup.check_hook_python(ROOT)[0], "PASS")


class AzureDevOpsFixture(unittest.TestCase):
    """A root with company/DATA.md clearing fabrikam-example/Website, and a fake az signed in."""
    GOOD = ["-y", "@azure-devops/mcp@2.2.0", "fabrikam-example", "-a", "azcli",
            "-d", "core", "work-items", "repositories", "wiki", "search"]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "company").mkdir()
        (self.root / "company" / "DATA.md").write_text(ADO_DATA, encoding="utf-8")
        self.fake_az("exit 0")

    def fake_az(self, script):
        """An az that records its arguments in az.args and then runs script."""
        self.az = self.root / "bin" / "az"
        self.az.parent.mkdir(exist_ok=True)
        run = stand_ins.install(self.az.parent, self.az.name, '#!/bin/sh\necho "$@" >> "{}"\n{}\n'.format(self.root / "az.args", script), test=self)
        self.which = lambda name: (str(run) if name == "az" and self.az.exists()
                                   else "/usr/bin/npx" if name == "npx" else None)

    def write(self, args, name="azure-devops", source=".mcp.json", **extra):
        path = self.root / source
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"mcpServers": {name: dict({"command": "npx", "args": args}, **extra)}}), encoding="utf-8")

    def check(self):
        return check_setup.check_azure_devops(self.root, which=self.which)


class AzureDevOpsConfig(AzureDevOpsFixture):
    """SPEC-011 T004: an @azure-devops/mcp server's config, read from its name and args, never its env."""

    def with_args(self, old, new):
        args = list(self.GOOD)
        place = args.index(old)
        return args[:place] + new + args[place + 1:]

    def assert_warns(self, said, fix):
        status, line, note = self.check()
        self.assertEqual(status, "WARN", line)
        self.assertTrue(line.startswith("azure-devops: "), line)
        self.assertIn(said, line)
        self.assertIn(fix, note)

    def test_no_server_passes(self):
        status, line, fix = self.check()
        self.assertEqual(status, "PASS")
        self.assertEqual(line, "azure-devops: no Azure DevOps server is configured")
        self.assertIsNone(fix)

    def test_a_server_set_up_as_the_plan_says_passes(self):
        for source in check_setup.MCP_SOURCES:
            with self.subTest(source=source):
                for name in check_setup.MCP_SOURCES:
                    if (self.root / name).exists():
                        (self.root / name).unlink()
                self.write(self.GOOD, source=source)
                status, line, fix = self.check()
                self.assertEqual(status, "PASS", line)
                self.assertIn("azure-devops ({})".format(source), line)
                self.assertIsNone(fix)

    def test_the_long_options_pass(self):
        args = ["-y", "@azure-devops/mcp@2.2.0", "fabrikam-example", "--authentication=azcli",
                "--domains", "core", "search"]
        self.write(args)
        self.assertEqual(self.check()[0], "PASS")

    def test_the_package_under_another_name_warns(self):
        self.write(self.GOOD, name="ado")
        self.assert_warns("ado (.mcp.json) isn't named azure-devops", "Rename the server azure-devops")

    def test_a_server_named_azure_devops_that_isn_t_the_package_warns(self):
        self.write(["-y", "some-other-mcp"])
        self.assert_warns("doesn't run @azure-devops/mcp", "@azure-devops/mcp@<version>")

    def test_a_version_that_isn_t_exact_warns(self):
        for package in ("@azure-devops/mcp", "@azure-devops/mcp@latest", "@azure-devops/mcp@^2.2.0",
                        "@azure-devops/mcp@2", "@azure-devops/mcp@2.x"):
            with self.subTest(package=package):
                self.write(self.with_args("@azure-devops/mcp@2.2.0", [package]))
                self.assert_warns("isn't pinned to an exact version", "@azure-devops/mcp@<version>")

    def test_a_sign_in_other_than_azcli_warns(self):
        for auth in (["-a", "pat"], ["-a", "envvar"], ["--authentication", "interactive"], ["-a"],
                     ["-a", "azcli", "pat"], []):
            with self.subTest(auth=auth):
                self.write([a for a in self.GOOD if a not in ("-a", "azcli")] + auth)
                self.assert_warns("doesn't sign in with -a azcli", "-a azcli")

    def test_no_domains_warns_that_every_domain_loads(self):
        self.write([a for a in self.GOOD if a not in ("-d", "core", "work-items", "repositories", "wiki", "search")])
        self.assert_warns("has no -d, so every domain loads, writes included",
                          "-d core work-items repositories wiki search")

    def test_a_domain_beyond_the_five_warns(self):
        for extra in (["pipelines"], ["work"], ["test-plans"], ["advanced-security"], ["all"], ["core,work-items"]):
            with self.subTest(extra=extra):
                self.write(["-y", "@azure-devops/mcp@2.2.0", "fabrikam-example", "-a", "azcli", "-d", "core"] + extra)
                self.assert_warns("-d names a domain beyond core, work-items, repositories, wiki and search",
                                  "-d core work-items repositories wiki search")

    def test_every_problem_is_named_with_its_fix(self):
        self.write(["-y", "@azure-devops/mcp", "fabrikam-example", "-a", "pat"], name="ado")
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        for said in ("isn't named azure-devops", "isn't pinned", "doesn't sign in with -a azcli", "has no -d"):
            self.assertIn(said, line)
        for note in ("Rename the server azure-devops", "@azure-devops/mcp@<version>", "-a azcli",
                     "-d core work-items repositories wiki search"):
            self.assertIn(note, fix)

    def test_its_env_headers_and_arg_values_are_never_printed(self):
        args = ["-y", "@azure-devops/mcp", "org-s3cret", "-a", "pat-s3cret", "-d", "core", "dom-s3cret"]
        self.write(args, env={"AZURE_TOKEN": "env-s3cret"}, headers={"Authorization": "hdr-s3cret"})
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        for value in ("s3cret", "AZURE_TOKEN", "Authorization"):
            self.assertNotIn(value, line + fix)

    def test_a_config_that_can_t_be_read_is_left_to_the_mcp_check(self):
        (self.root / ".mcp.json").write_text("{not json", encoding="utf-8")
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "settings.json").write_text(json.dumps({"mcpServers": ["azure-devops"]}), encoding="utf-8")
        (self.root / ".claude" / "settings.local.json").write_text(json.dumps(
            {"mcpServers": {"azure-devops": "npx", "other": {"args": "not a list"}}}), encoding="utf-8")
        self.assertEqual(self.check(), ("PASS", "azure-devops: no Azure DevOps server is configured", None))


class AzureDevOpsSignIn(AzureDevOpsFixture):
    """SPEC-011 T005: the server's organisation has a cleared row, and az is there and signed in, read from
    az account show's exit code alone."""

    def assert_warns(self, said, fix):
        status, line, note = self.check()
        self.assertEqual(status, "WARN", line)
        self.assertTrue(line.startswith("azure-devops: "), line)
        self.assertIn(said, line)
        self.assertIn(fix, note)

    def test_a_cleared_organisation_and_a_signed_in_az_pass_and_ask_az_once(self):
        self.write(self.GOOD)
        self.assertEqual(self.check()[0], "PASS")
        self.assertEqual((self.root / "az.args").read_text(encoding="utf-8"), "account show\n")

    def test_an_organisation_no_row_clears_warns(self):
        for organisation in ("contoso-example", "other-org-2"):
            with self.subTest(organisation=organisation):
                self.write(self.with_organisation(organisation))
                self.assert_warns("no row in company/DATA.md clears a project of its organisation",
                                  "Azure DevOps: <organisation>/<project>")

    def test_a_row_that_isn_t_cleared_yes_doesn_t_count(self):
        (self.root / "company" / "DATA.md").write_text(ADO_DATA.replace("| yes | Lead | source of record | 2026-12-10 |\n| Azure DevOps: fabrikam-example/Payroll", "| no | Lead | source of record | 2026-12-10 |\n| Azure DevOps: fabrikam-example/Payroll"), encoding="utf-8")
        self.write(self.GOOD)
        self.assert_warns("no row in company/DATA.md clears", "Cleared `yes`")

    def test_no_data_file_warns(self):
        (self.root / "company" / "DATA.md").unlink()
        self.write(self.GOOD)
        self.assert_warns("no row in company/DATA.md clears", "Azure DevOps: <organisation>/<project>")

    def test_an_organisation_in_another_letter_case_is_cleared(self):
        self.write(self.with_organisation("Fabrikam-Example"))
        self.assertEqual(self.check()[0], "PASS")

    def test_no_organisation_after_the_package_warns(self):
        self.write(["-y", "@azure-devops/mcp@2.2.0", "-a", "azcli", "-d", "core"])
        self.assert_warns("names no organisation after @azure-devops/mcp",
                          "@azure-devops/mcp@<version> <organisation>")

    def test_no_npx_warns(self):
        self.write(self.GOOD)
        az = str(self.az)
        status, line, fix = check_setup.check_azure_devops(self.root, which=lambda name: az if name == "az" else None)
        self.assertEqual(status, "WARN")
        self.assertIn("npx isn't installed, so the server can't start", line)
        self.assertIn("Install Node.js", fix)

    def test_no_az_warns(self):
        self.az.unlink()
        self.write(self.GOOD)
        self.assert_warns("az isn't installed", "Install the Azure CLI")

    def test_az_not_signed_in_warns_and_its_output_is_never_kept(self):
        self.fake_az("echo out-s3cret; echo err-s3cret >&2; exit 1")
        self.write(self.GOOD)
        self.assert_warns("az isn't signed in", "az login")
        _, line, fix = self.check()
        self.assertNotIn("s3cret", line + fix)

    def test_az_s_output_goes_nowhere(self):
        self.write(self.GOOD)
        with mock.patch.object(check_setup.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 0)) as run:
            self.check()
        args, kwargs = run.call_args
        self.assertEqual(args[0][1:], ["account", "show"])
        self.assertEqual(kwargs.get("stdout"), subprocess.DEVNULL)
        self.assertEqual(kwargs.get("stderr"), subprocess.DEVNULL)
        self.assertNotIn("capture_output", kwargs)

    def test_az_that_doesn_t_answer_warns(self):
        self.write(self.GOOD)
        with mock.patch.object(check_setup.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(["az"], 20)):
            self.assert_warns("az account show didn't answer", "az login")

    def test_no_server_never_runs_az(self):
        self.assertEqual(self.check()[0], "PASS")
        self.assertFalse((self.root / "az.args").exists())

    def test_a_misnamed_server_isn_t_signed_in_for(self):
        self.write(self.GOOD, name="ado")
        status, line, _ = self.check()
        self.assertIn("isn't named azure-devops", line)
        self.assertNotIn("organisation", line)

    def with_organisation(self, organisation):
        args = list(self.GOOD)
        args[args.index("fabrikam-example")] = organisation
        return args


class AzureDevOpsLoop(AzureDevOpsFixture):
    """SPEC-011 T021: for each project under projects/ whose origin is on Azure Repos, what the loop would refuse
    at start, az signed in, and git reaching origin, each by exit code alone. The projects the sign-in sees
    beyond the cleared ones are a count, never their names (SEC-004)."""

    URL = "https://dev.azure.com/fabrikam-example/Website/_git/web"

    def setUp(self):
        super().setUp()
        self.origin = self.root / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True, env=ISOLATED)
        (self.root / "loop.json").write_text("{}", encoding="utf-8")
        self.web = self.project("web", self.URL)
        self.seen, self.listed = ["Website"], []

    def project(self, name, url):
        path = self.root / "projects" / name
        subprocess.run(["git", "init", "-q", str(path)], check=True, env=ISOLATED)
        subprocess.run(["git", "-C", str(path), "remote", "add", "origin", url], check=True, env=ISOLATED)
        return path

    def check(self, environ=None):
        with mock.patch.object(check_setup, "reaches", side_effect=self.reaches) as self.reached:
            return check_setup.check_azure_devops_loop(self.root, which=self.which, projects_seen=self.projects,
                                                       environ={} if environ is None else environ)

    def reaches(self, folder):
        return Path(folder).name != "unreachable"

    def projects(self, repo, az):
        self.listed.append(repo.organisation)
        if self.seen is None:
            raise check_setup.azure_devops.AzureDevOpsError("projects", 403)
        return self.seen

    def test_a_cleared_signed_in_reachable_project_passes(self):
        status, line, fix = self.check()
        self.assertEqual(status, "PASS", line)
        self.assertIn("1 project", line)
        self.assertEqual((self.root / "az.args").read_text(encoding="utf-8"), "account show\n")
        self.reached.assert_called_once_with(self.web)
        self.assertEqual(self.listed, ["fabrikam-example"])

    def test_no_project_on_azure_repos_passes_without_asking_anything(self):
        import shutil as sh
        sh.rmtree(self.web)
        self.project("hub", "https://github.com/acme/hub.git")
        status, line, fix = self.check()
        self.assertEqual(status, "PASS")
        self.assertIn("no project under projects/ is on Azure Repos", line)
        self.assertFalse((self.root / "az.args").exists())

    def test_a_project_no_row_clears_warns(self):
        self.project("payroll", "https://dev.azure.com/fabrikam-example/Payroll/_git/pay")
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("projects/payroll", line)
        self.assertIn("company/DATA.md", line)
        self.assertNotIn("projects/web", line)

    def test_what_the_loop_refuses_at_start_warns_here_too(self):
        (self.root / "loop.json").write_text(json.dumps({"projects": {"web": {"fork": "pat/web"}}}), encoding="utf-8")
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("projects/web: fork is set", line)

    def test_a_signed_out_az_warns_once(self):
        self.fake_az("exit 1")
        self.project("web2", self.URL.replace("/web", "/web2"))
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertEqual(line.count("az isn't signed in"), 1)
        self.assertIn("az login", fix)
        self.assertEqual(self.listed, [], "a signed-out az lists nothing")

    def test_no_az_warns(self):
        self.az.unlink()
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("az isn't installed", line)
        self.assertEqual(self.listed, [])

    def test_the_line_names_the_az_profile_it_read(self):
        status, line, fix = self.check()
        self.assertIn("signed in through the default az profile", line)
        status, line, fix = self.check({"AZURE_CONFIG_DIR": str(Path.home() / ".azure-loop")})
        self.assertIn("signed in through the az profile in ~{}.azure-loop".format(os.sep), line)
        self.fake_az("exit 1")
        status, line, fix = self.check({"AZURE_CONFIG_DIR": "/srv/loop-az"})
        self.assertIn("az isn't signed in in the az profile in /srv/loop-az", line)
        self.assertIn("AZURE_CONFIG_DIR", fix)

    def test_a_loop_json_that_cant_be_read_warns_rather_than_crashes(self):
        for name, where, text in (("not JSON", self.web / "loop.json", "{not json"),
                                  ("not an object", self.root / "loop.json", "[]")):
            with self.subTest(name):
                (self.root / "loop.json").write_text("{}", encoding="utf-8")
                (self.web / "loop.json").unlink(missing_ok=True)
                where.write_text(text, encoding="utf-8")
                status, line, fix = self.check()
                self.assertEqual(status, "WARN", line)
                self.assertIn("projects/web: its loop.json or the factory's can't be read", line)
                self.assertIn("JSON object", fix)

    def test_an_origin_git_cant_reach_warns(self):
        self.project("unreachable", "https://dev.azure.com/fabrikam-example/Website/_git/gone")
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("projects/unreachable: git can't reach origin", line)
        self.assertIn("Git Credential Manager", fix)

    def test_projects_the_sign_in_sees_beyond_the_cleared_ones_are_counted_never_named(self):
        self.seen = ["Website", "Payroll", "HR Secret Project"]
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("sees 2 projects company/DATA.md doesn't clear", line)
        for name in ("Payroll", "HR Secret Project"):
            self.assertNotIn(name, line + (fix or ""))

    def test_a_project_list_it_cant_read_is_said(self):
        self.seen = None
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("couldn't list the projects the sign-in sees", line)

    def test_reaching_origin_asks_git_with_no_prompt_and_keeps_only_the_exit_code(self):
        ran = []
        real = subprocess.run

        def run(cmd, *args, **kwargs):
            ran.append((cmd, kwargs))
            return real(cmd, *args, **kwargs)

        local = self.project("local", str(self.origin))  # a bare repository here, so nothing leaves the machine
        with mock.patch.object(check_setup.subprocess, "run", run):
            self.assertTrue(check_setup.reaches(local))
        subprocess.run(["git", "-C", str(local), "remote", "set-url", "origin", str(self.root / "gone.git")],
                       check=True, env=ISOLATED)
        self.assertFalse(check_setup.reaches(local))
        (cmd, kwargs), = [r for r in ran if "ls-remote" in r[0]]
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertEqual(kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")
        self.assertEqual(kwargs["env"]["GCM_INTERACTIVE"], "never")
        self.assertIn("timeout", kwargs)

    def test_it_runs_in_the_setup_check(self):
        with mock.patch.object(check_setup, "check_azure_devops_loop", return_value=("PASS", "x", None)) as ran:
            check_setup.run(self.root)
        ran.assert_called_once_with(self.root)


class Mods(unittest.TestCase):
    """check_mods against a stand-in claude, on a PATH that holds only git and the stand-in."""
    SENTINEL = "/SENTINEL-install-path"

    def setUp(self):
        stand_ins.skip_on_windows("claude")  # check_mods runs the claude shutil.which finds
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "copy"
        self.root.mkdir()
        self.env = os.environ.copy()
        self.addCleanup(self.restore_env)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        (self.bin / "git").symlink_to(shutil.which("git"))
        os.environ["PATH"] = str(self.bin)
        self.write_root("market")

    def restore_env(self):
        os.environ.clear()
        os.environ.update(self.env)

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def write_root(self, market):
        self.market = market
        self.write(".claude-plugin/marketplace.json", {"name": market, "plugins": [
            {"name": "lens", "source": "./examples/mods/lens"},
            {"name": "stelliad", "source": {"source": "github", "repo": "o/r", "sha": "0" * 40}}]})
        self.write(".claude/settings.json", {"enabledPlugins": {
            "lens@" + market: True, "stelliad@" + market: True, "other@elsewhere": True}})
        self.write("examples/mods/lens/.claude-plugin/plugin.json", {"name": "lens", "version": "1.2.0"})

    def stand_in(self, script):
        claude = self.bin / "claude"
        stand_ins.install(claude.parent, claude.name, '#!/bin/sh\necho "$@" >> "{}"\n{}\n'.format(self.tmp / "claude.args", script), test=self)

    def listed(self, *entries):
        path = self.tmp / "plugins.json"
        path.write_text(json.dumps(list(entries)), encoding="utf-8")
        self.stand_in('exec /bin/cat "{}"'.format(path))

    def entry(self, name, version="1.2.0", scope="user", enabled=True, project=None, market=None,
              folder_version=None):
        found = {"id": "{}@{}".format(name, market or self.market), "version": version, "scope": scope,
                 "enabled": enabled, "installPath": "{}/{}".format(self.SENTINEL, name)}
        if project is not None:
            found["projectPath"] = str(project)
        if folder_version is not None:
            found["folderVersion"] = folder_version
        return found

    def check(self):
        return check_setup.check_mods(self.root)

    def test_every_mod_installed_on_and_current_passes(self):
        self.listed(self.entry("lens"), self.entry("stelliad", version="3.0.0"))
        status, line, fix = self.check()
        self.assertEqual(status, "PASS")
        self.assertIn("lens 1.2.0", line)
        self.assertIn("stelliad", line)
        self.assertIsNone(fix)
        self.assertEqual((self.tmp / "claude.args").read_text(encoding="utf-8").strip(), "plugin list --json")

    def test_a_mod_not_installed_warns_with_the_install_command(self):
        self.listed(self.entry("stelliad"))
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("not installed: lens", line)
        self.assertIn("claude plugin install lens@market --scope local", fix)

    def test_an_older_mod_warns_with_the_update_command_and_a_newer_one_passes(self):
        self.listed(self.entry("lens", version="1.1.9"), self.entry("stelliad"))
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("lens 1.1.9 (this repo has 1.2.0)", line)
        self.assertIn("claude plugin update lens@market", fix)
        # 1.10.0 is newer than 1.2.0, though it sorts before it as text.
        self.listed(self.entry("lens", version="1.10.0"), self.entry("stelliad"))
        self.assertEqual(self.check()[0], "PASS")

    def test_folder_version_is_never_read(self):
        self.listed(self.entry("lens", version="1.1.9", folder_version="1.2.0"), self.entry("stelliad"))
        self.assertIn("claude plugin update lens@market", self.check()[2])
        self.listed(self.entry("lens", version="1.2.0", folder_version="0.1.0"), self.entry("stelliad"))
        self.assertEqual(self.check()[0], "PASS")

    def test_a_repo_version_that_doesnt_parse_or_is_missing_is_said_and_not_passed(self):
        manifest = "examples/mods/lens/.claude-plugin/plugin.json"
        for written in ({"name": "lens", "version": "next"}, {"name": "lens"}, None):
            with self.subTest(written=written):
                if written is None:
                    (self.root / manifest).unlink()
                else:
                    self.write(manifest, written)
                self.listed(self.entry("lens", version="0.0.1"), self.entry("stelliad"))
                status, line, fix = self.check()
                self.assertEqual(status, "WARN")
                self.assertIn("version not compared, as this repo's copy has no version that parses: lens", line)
                self.assertIn(manifest, fix)
                self.assertNotIn("claude plugin update", fix)

    def test_a_name_that_cant_go_in_a_command_is_named_and_not_checked(self):
        self.write(".claude/settings.json", {"enabledPlugins": {
            "lens@market": True, "stelliad@market": True, "bad name;rm\n@market": True}})
        self.listed(self.entry("lens"), self.entry("stelliad"))
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("not checked, as the name can't go in a command: bad name;rm?", line)
        self.assertIn("by hand", fix)
        self.assertNotIn("\n", line + fix)
        self.assertNotIn("claude plugin", fix)

    def test_a_name_that_cant_go_in_a_command_warns_without_asking_claude(self):
        self.write(".claude/settings.json", {"enabledPlugins": {"bad name@market": True}})
        self.listed()
        status, line, _ = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("bad name", line)
        self.assertFalse((self.tmp / "claude.args").exists())

    def test_the_outside_calls_fit_inside_the_session_start_hook(self):
        # The hook runs check_setup.run(): gh and claude can each take their whole timeout, and a hook that's
        # killed loses its setup message, so both together leave this many seconds to spare.
        margin = 5
        hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]["SessionStart"]
        timeouts = [hook["timeout"] for block in hooks for hook in block["hooks"]
                    if "session_start.py" in hook["command"]]
        self.assertEqual(len(timeouts), 1)
        self.assertLessEqual(check_setup.GH_TIMEOUT + check_setup.CLAUDE_TIMEOUT + margin, timeouts[0])

    def test_a_version_that_doesnt_parse_counts_as_older(self):
        self.listed(self.entry("lens", version="next"), self.entry("stelliad"))
        status, _, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("claude plugin update lens@market", fix)

    def test_a_turned_off_mod_warns_with_the_enable_command_and_not_install(self):
        self.listed(self.entry("lens", enabled=False), self.entry("stelliad"))
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("turned off: lens", line)
        self.assertIn("claude plugin enable lens@market", fix)
        self.assertNotIn("install", fix)

    def test_an_entry_that_is_on_beats_one_that_is_off(self):
        self.listed(self.entry("lens", enabled=False), self.entry("lens", scope="local", project=self.root),
                    self.entry("stelliad"))
        self.assertEqual(self.check()[0], "PASS")

    def test_an_install_for_another_project_doesnt_count(self):
        elsewhere = self.tmp / "another-project"
        elsewhere.mkdir()
        self.listed(self.entry("lens", scope="local", project=elsewhere),
                    self.entry("lens", scope="project", project=elsewhere), self.entry("stelliad"))
        status, _, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("claude plugin install lens@market --scope local", fix)

    def test_an_install_for_this_checkout_through_a_link_counts(self):
        link = self.tmp / "link"
        link.symlink_to(self.root)
        for scope in ("local", "project"):
            with self.subTest(scope=scope):
                self.listed(self.entry("lens", scope=scope, project=link), self.entry("stelliad"))
                self.assertEqual(self.check()[0], "PASS")

    def test_a_mod_switched_off_for_you_is_named_and_doesnt_warn(self):
        self.write(".claude/settings.local.json", {"enabledPlugins": {"lens@market": False}})
        self.listed(self.entry("stelliad"))
        status, line, fix = self.check()
        self.assertEqual(status, "PASS")
        self.assertIn("switched off for you: lens", line)
        self.assertIsNone(fix)

    def test_a_switched_off_mod_stays_out_of_a_warning(self):
        self.write(".claude/settings.local.json", {"enabledPlugins": {"lens@market": False}})
        self.listed()
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("not installed: stelliad", line)
        self.assertNotIn("lens@market", fix)

    def test_stelliad_passes_at_any_version(self):
        for version in ("0.0.1", "99.0.0", "weird"):
            with self.subTest(version=version):
                self.listed(self.entry("lens"), self.entry("stelliad", version=version))
                self.assertEqual(self.check()[0], "PASS")

    def assert_couldnt_check(self):
        status, line, fix = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("couldn't check", line)
        self.assertIn("claude plugin list", fix)

    def test_no_claude_warns(self):
        self.assert_couldnt_check()

    def test_claude_failing_warns(self):
        self.stand_in("exit 1")
        self.assert_couldnt_check()

    def test_output_that_isnt_json_warns(self):
        self.stand_in("echo 'Installed plugins:'")
        self.assert_couldnt_check()

    def test_json_that_isnt_a_list_warns(self):
        self.stand_in("echo '{\"plugins\": []}'")
        self.assert_couldnt_check()

    def test_a_list_that_takes_too_long_warns(self):
        self.stand_in("exec /bin/sleep 5")
        with mock.patch.object(check_setup, "CLAUDE_TIMEOUT", 0.5):
            self.assert_couldnt_check()

    def test_a_check_that_couldnt_run_doesnt_change_the_exit_status(self):
        self.stand_in("exit 1")
        out = io.StringIO()
        with mock.patch.object(check_setup, "run", lambda root, home=None: [check_setup.check_mods(self.root)]), \
                contextlib.redirect_stdout(out):
            code = check_setup.main([])
        self.assertEqual(code, 0)
        self.assertIn("WARN mods: couldn't check", out.getvalue())

    def test_paths_from_the_list_are_never_printed(self):
        elsewhere = self.entry("lens", scope="local", project="/SENTINEL-project-path")
        for entries in ([self.entry("lens"), self.entry("stelliad"), elsewhere],
                        [self.entry("stelliad"), elsewhere]):
            with self.subTest(count=len(entries)):
                self.listed(*entries)
                _, line, fix = self.check()
                self.assertNotIn("SENTINEL", line + (fix or ""))

    def test_a_renamed_marketplace_shows_in_the_commands(self):
        self.write_root("acme-tools")
        self.listed(self.entry("lens", version="1.0.0"))
        _, _, fix = self.check()
        self.assertIn("claude plugin update lens@acme-tools", fix)
        self.assertIn("claude plugin install stelliad@acme-tools --scope local", fix)

    def test_it_runs_with_the_others(self):
        self.assertTrue(any(line.startswith("mods:") for _, line, _ in check_setup.run(self.root)))


def run_script(*args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_setup.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def check_lines(result):
    return [line for line in (result.stdout + result.stderr).splitlines()
            if line.startswith(("PASS", "WARN", "FAIL"))]


class SafeUrl(unittest.TestCase):
    def test_a_password_holding_an_at_is_never_printed(self):
        # Before T072 the cut stopped at the first @, and the password's tail printed (review after Phase 12).
        token = "made" + "up" + "tok" + "en42"
        self.assertEqual(check_setup.safe_url("https://u:p@" + token + "@github.com/o/r"), "https://github.com/o/r")
        self.assertEqual(check_setup.safe_url("git@github.com:o/r.git"), "git@github.com:o/r.git")


# Each scrub's cases, one table for both: check_setup.py keeps its own, since it runs before the harness is
# set up, and the two mustn't drift (review after Phase 13).
TOKEN = "made" + "up" + "tok" + "en42"
SCRUBS = (("https://u:p@" + TOKEN + "@github.com/o/r", "https://github.com/o/r"),
          ("https://someone:" + TOKEN + "@gitlab.example/o/r.git", "https://gitlab.example/o/r.git"),
          ("HTTPS://x:" + TOKEN + "@github.com/o/r", "HTTPS://github.com/o/r"),
          ("git@github.com:o/r.git", "git@github.com:o/r.git"),
          ("https://github.com/o/r", "https://github.com/o/r"),
          # Before T080 a quote in a password ended the user part, and the password printed (review after
          # Phase 14, security).
          ("https://u:pa'ss" + TOKEN + "@github.com/o/r", "https://github.com/o/r"))


class Scrubs(unittest.TestCase):
    def test_a_url_on_its_own_is_cut_whatever_its_password_holds(self):
        # A URL alone has no JSON around it, so nothing in its password ends the user part (review after
        # Phase 14, security).
        import loop  # noqa: E402  scripts/ is on the path
        for held in "'\"<>":
            url = "https://u:a" + held + TOKEN + "@github.com/o/r"
            with self.subTest(held=held):
                self.assertEqual(check_setup.safe_url(url), "https://github.com/o/r")
                self.assertEqual(loop.url_alone(url), "https://github.com/o/r")

    def test_both_scripts_cut_a_url_alike(self):
        import loop  # noqa: E402  scripts/ is on the path
        for url, want in SCRUBS:
            with self.subTest(url=url):
                self.assertEqual(check_setup.safe_url(url), want)
                self.assertEqual(loop.shown_url(url), want)


class Arguments(unittest.TestCase):
    def test_help_prints_usage_and_runs_no_check(self):
        result = run_script("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage:", result.stdout)
        self.assertEqual(check_lines(result), [])

    def test_an_unknown_flag_stops_and_runs_no_check(self):
        result = run_script("--chek")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(check_lines(result), [])


if __name__ == "__main__":
    unittest.main()
