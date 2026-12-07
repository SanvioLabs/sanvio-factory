"""Run with: python3 -m unittest discover -s tests"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".githooks" / "pre-commit"

# Built when the test runs, so this file never trips the hook or CI's gitleaks itself.
FAKE_KEY = "AKIA" + "A" * 16

# Keep the person's own git config, and any repo a calling hook points at, out of these repos.
ISOLATED = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ISOLATED.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


class PreCommitHook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "core.hooksPath", ".githooks")
        (self.root / ".githooks").mkdir()
        shutil.copy2(HOOK, self.root / ".githooks" / "pre-commit")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root)] + list(args), env=ISOLATED,
                              capture_output=True, text=True)

    def stage(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.assertEqual(self.git("add", "--", name).returncode, 0)

    def commit(self, env=None):
        done = subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "test"],
                              env=dict(ISOLATED, **(env or {})), capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def fake_gh(self, said, code=0, public=None):
        """A gh on PATH that prints said for repo view, or PUBLIC when its arguments name public, and logs
        each call. Every test repo pushes to acme/factory unless it sets its own origin."""
        if subprocess.run(["git", "-C", str(self.root), "config", "--get", "remote.origin.url"],
                          capture_output=True, env=ISOLATED).returncode:
            self.git("remote", "add", "origin", "git@github.com:acme/factory.git")
        folder = self.root.parent / (self.root.name + "-bin")
        folder.mkdir(exist_ok=True)
        gh = folder / "gh"
        answer = "echo {}\nexit {}\n".format(said, code)
        if public:
            answer = 'case "$*" in *{}*) echo PUBLIC; exit 0 ;; esac\n'.format(public) + answer
        gh.write_text("#!/bin/sh\necho \"$@\" >> '{}'\n{}".format(folder / "gh.log", answer))
        gh.chmod(0o755)
        self.addCleanup(shutil.rmtree, folder, True)
        return {"PATH": str(folder) + os.pathsep + os.environ["PATH"]}, folder / "gh.log"

    def test_the_company_record_is_refused_in_a_public_repo(self):
        env, _ = self.fake_gh("PUBLIC")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("BLOCKED: company/ is staged, and this repo is public", out)
        self.git("config", "sanvio.private", "true")  # gh saying public wins over the setting
        self.assertNotEqual(self.commit(env)[0], 0)

    def test_the_company_record_is_refused_when_gh_cant_say(self):
        env, _ = self.fake_gh("", code=1)
        self.stage("company/DATA.md", "# Data\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("gh couldn't confirm this repo is private", out)
        self.git("config", "sanvio.private", "true")
        self.assertEqual(self.commit(env)[0], 0)

    def test_the_company_record_is_committed_in_a_private_repo(self):
        for said in ("PRIVATE", "INTERNAL"):
            with self.subTest(said=said):
                env, _ = self.fake_gh(said)
                self.stage("company/COMPANY.md", "# Company, " + said + "\n")
                code, out = self.commit(env)
                self.assertEqual(code, 0, out)

    def test_github_is_asked_about_origin_not_another_remote(self):
        env, log = self.fake_gh("PRIVATE", public="acme/starter")
        self.git("remote", "add", "upstream", "https://github.com/acme/starter.git")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertEqual(code, 0, out)
        self.assertIn("repo view https://github.com/acme/factory --json", log.read_text())
        self.git("remote", "set-url", "origin", "https://someone@github.com/acme/starter.git")
        self.git("remote", "set-url", "upstream", "https://github.com/acme/factory.git")
        self.stage("company/COMPANY.md", "# Company, again\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("this repo is public", out)
        self.assertIn("repo view https://github.com/acme/starter --json", log.read_text())

    def test_a_company_folder_with_no_origin_is_refused_unless_vouched_for(self):
        env, log = self.fake_gh("PRIVATE")
        self.git("remote", "remove", "origin")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("gh couldn't confirm", out)
        self.assertFalse(log.exists())

    def test_a_company_clone_staged_inside_the_repo_is_refused(self):
        env, _ = self.fake_gh("PRIVATE")
        company = self.root / "company"
        company.mkdir()
        subprocess.run(["git", "-C", str(company), "init", "-q"], check=True, env=ISOLATED)
        (company / "COMPANY.md").write_text("# Company\n")
        subprocess.run(["git", "-C", str(company), "add", "."], check=True, env=ISOLATED)
        subprocess.run(["git", "-C", str(company), "-c", "user.name=t", "-c", "user.email=t@example.com",
                        "commit", "-qm", "x"], check=True, env=ISOLATED)
        self.git("add", "company")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("company/ is a repo of its own", out)

    def test_a_commit_without_the_company_record_never_asks_github(self):
        env, log = self.fake_gh("PUBLIC")
        self.stage("companies.md", "not the record\n")
        self.stage("docs/company/notes.md", "not the record either\n")
        code, out = self.commit(env)
        self.assertEqual(code, 0, out)
        self.assertFalse(log.exists())

    def test_a_secret_in_a_name_with_a_space_is_blocked(self):
        self.stage("a b.txt", "key = " + FAKE_KEY + "\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("BLOCKED: a b.txt contains", out)

    def test_a_secret_added_to_a_renamed_file_is_blocked(self):
        self.stage("old.txt", "".join("line {}\n".format(n) for n in range(20)))
        self.assertEqual(self.commit()[0], 0)
        self.assertEqual(self.git("mv", "old.txt", "new.txt").returncode, 0)
        with open(self.root / "new.txt", "a") as f:
            f.write("key = " + FAKE_KEY + "\n")
        self.git("add", "new.txt")
        self.assertIn("R", self.git("diff", "--cached", "--name-status").stdout)
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("BLOCKED: new.txt contains", out)

    def test_a_name_git_quotes_is_blocked_unread(self):
        self.stage('q"x.txt', "key = " + FAKE_KEY + "\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("could not be read for scanning", out)
        self.assertIn("q", out)

    def test_a_secret_in_a_symlink_turned_file_is_blocked(self):
        os.symlink("target.txt", self.root / "link")
        self.assertEqual(self.git("add", "link").returncode, 0)
        self.assertEqual(self.commit()[0], 0)
        os.remove(self.root / "link")
        self.stage("link", "key = " + FAKE_KEY + "\n")
        self.assertIn("T\tlink", self.git("diff", "--cached", "--name-status").stdout)
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("BLOCKED: link contains", out)

    def test_a_secret_in_a_name_with_a_colon_is_blocked(self):
        self.stage("0:x.txt", "key = " + FAKE_KEY + "\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("BLOCKED: 0:x.txt contains", out)

    def test_a_staged_deletion_commits(self):
        self.stage("gone.txt", "Nothing secret here.\n")
        self.assertEqual(self.commit()[0], 0)
        self.assertEqual(self.git("rm", "-q", "gone.txt").returncode, 0)
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_a_staged_env_file_is_blocked_by_name(self):
        self.stage(".env", "NAME=value\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("BLOCKED: .env looks like a credential file", out)

    def test_an_env_file_in_a_folder_is_blocked_by_name(self):
        for name in ("config/.env.local", "deploy/id_rsa"):
            self.stage(name, "NAME=value\n")
            code, out = self.commit()
            self.assertNotEqual(code, 0, out)
            self.assertIn("BLOCKED: {} looks like a credential file".format(name), out)
            self.git("reset", "-q", "--", name)

    def test_a_clean_file_with_a_space_commits(self):
        self.stage("notes file.txt", "Nothing secret here.\n")
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_an_unfinished_proposal_is_blocked_by_its_gate(self):
        example = self.root / "examples" / "proposal"
        shutil.copytree(ROOT / "examples" / "proposal" / "gates", example / "gates")
        shutil.copytree(ROOT / "examples" / "proposal" / "data", example / "data")
        self.stage("examples/proposal/proposals/draft.md", "# Proposal\n\n" + "TO" + "DO\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("FAIL examples/proposal/proposals/draft.md", out)


if __name__ == "__main__":
    unittest.main()
