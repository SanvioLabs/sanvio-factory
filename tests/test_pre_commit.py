"""Run with: python3 -m unittest discover -s tests"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)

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
                              capture_output=True, text=True, encoding="utf-8")

    def stage(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.assertEqual(self.git("add", "--", name).returncode, 0)

    def commit(self, env=None):
        done = subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "test"],
                              env=dict(ISOLATED, **(env or {})), capture_output=True, text=True, encoding="utf-8")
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
        stand_ins.install(gh.parent, gh.name, "#!/bin/sh\necho \"$@\" >> '{}'\n{}".format(folder / "gh.log", answer), test=self)
        self.addCleanup(shutil.rmtree, folder, True)
        return {"PATH": str(folder) + os.pathsep + os.environ["PATH"]}, folder / "gh.log"

    def test_the_starter_gitignore_keeps_the_company_record_out_of_add_all(self):
        shutil.copy2(ROOT / ".gitignore", self.root / ".gitignore")
        (self.root / "company").mkdir()
        (self.root / "company" / "COMPANY.md").write_text("# Company\n", encoding="utf-8")
        self.assertEqual(self.git("add", "-A").returncode, 0)
        self.assertNotIn("company/", self.git("diff", "--cached", "--name-only").stdout)
        self.assertEqual(self.git("add", "-f", "company/").returncode, 0)  # the opt-in a private copy makes
        self.assertIn("company/COMPANY.md", self.git("diff", "--cached", "--name-only").stdout)

    def test_the_company_record_is_refused_in_a_public_repo(self):
        env, _ = self.fake_gh("PUBLIC")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("origin pushes to https://github.com/acme/factory, which is public", out)
        self.git("config", "--local", "sanvio.private", "git@github.com:acme/factory.git")
        self.assertNotEqual(self.commit(env)[0], 0)  # gh saying public wins over the setting

    def test_the_company_record_is_refused_when_gh_cant_say_until_a_person_vouches(self):
        env, _ = self.fake_gh("", code=1)
        self.stage("company/DATA.md", "# Data\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("gh couldn't confirm https://github.com/acme/factory is private", out)
        self.assertIn("README.md's Where things live says how they vouch", out)
        self.assertNotIn("git config", out)  # no command an agent could run to clear it
        self.git("config", "--local", "sanvio.private", "true")  # a bare yes vouches for nothing
        self.assertNotEqual(self.commit(env)[0], 0)
        self.git("config", "--local", "sanvio.private", "git@github.com:acme/factory.git")
        self.assertEqual(self.commit(env)[0], 0)

    def test_a_token_in_a_push_url_is_never_printed(self):
        env, _ = self.fake_gh("", code=1)
        user, word = "x-access-token", "made" + "up"  # built here, so no scanner reads a credential
        for scheme in ("https", "HTTPS", "git+ssh", "ssh"):
            with self.subTest(scheme=scheme):
                self.git("remote", "set-url", "origin",
                         scheme + "://" + user + ":" + word + "@" + "github.com/acme/factory.git")
                self.stage("company/COMPANY.md", "# Company, " + scheme + "\n")
                code, out = self.commit(env)
                self.assertNotEqual(code, 0, out)
                self.assertIn("gh couldn't confirm https://github.com/acme/factory is private", out)
                self.assertNotIn(word, out)

    def test_a_push_url_with_nothing_to_ask_about_is_refused(self):
        env, _ = self.fake_gh("", code=1)
        for remote in ("/", ".git", "///"):
            with self.subTest(remote=remote):
                self.git("remote", "set-url", "origin", remote)
                self.stage("company/COMPANY.md", "# Company, " + remote + "\n")
                code, out = self.commit(env)
                self.assertNotEqual(code, 0, out)

    def test_the_public_starter_is_refused_whatever_gh_says(self):
        for said, exit_code, remote in (("PRIVATE", 0, "https://github.com/SanvioLabs/sanvio-factory.git"),
                                        ("", 1, "https://github.com/SanvioLabs/sanvio-factory.git"),
                                        ("", 1, "git+ssh://git@github.com/SanvioLabs/sanvio-factory.git"),
                                        ("", 1, "ssh://git@ssh.github.com:443/SanvioLabs/sanvio-factory.git"),
                                        ("", 1, "http://github.com/sanviolabs/sanvio-factory")):
            with self.subTest(said=said, remote=remote):
                env, _ = self.fake_gh(said, code=exit_code)
                self.git("remote", "set-url", "origin", remote)
                self.git("config", "--local", "sanvio.private", remote)
                self.stage("company/COMPANY.md", "# Company, " + said + remote + "\n")
                code, out = self.commit(env)
                self.assertNotEqual(code, 0, out)
                self.assertIn("sanvio-factory, which is public", out)

    def test_each_of_two_unconfirmed_push_urls_can_be_vouched_for(self):
        env, _ = self.fake_gh("", code=1)
        self.git("config", "--add", "remote.origin.pushurl", "git@github.com:acme/factory.git")
        self.git("config", "--add", "remote.origin.pushurl", "git@github.com:acme/mirror.git")
        self.git("config", "--local", "sanvio.private", "git@github.com:acme/factory.git")
        self.stage("company/COMPANY.md", "# Company\n")
        self.assertNotEqual(self.commit(env)[0], 0)  # the mirror isn't vouched for yet
        self.git("config", "--local", "--add", "sanvio.private", "git@github.com:acme/mirror.git")
        code, out = self.commit(env)
        self.assertEqual(code, 0, out)

    def test_a_vouch_stops_holding_once_origin_pushes_somewhere_else(self):
        env, _ = self.fake_gh("", code=1)
        self.git("config", "--local", "sanvio.private", "git@github.com:acme/factory.git")
        self.git("remote", "set-url", "origin", "git@github.com:acme/other.git")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("gh couldn't confirm https://github.com/acme/other is private", out)

    def test_a_vouch_in_global_config_counts_for_nothing(self):
        env, _ = self.fake_gh("", code=1)
        folder = self.root.parent / (self.root.name + "-home")
        folder.mkdir()
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "gitconfig").write_text("[sanvio]\n\tprivate = git@github.com:acme/factory.git\n", encoding="utf-8")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(dict(env, GIT_CONFIG_GLOBAL=str(folder / "gitconfig")))
        self.assertNotEqual(code, 0, out)
        self.assertIn("gh couldn't confirm", out)

    def test_the_company_record_is_committed_in_a_private_repo(self):
        for said in ("PRIVATE", "INTERNAL"):
            with self.subTest(said=said):
                env, _ = self.fake_gh(said)
                self.stage("company/COMPANY.md", "# Company, " + said + "\n")
                code, out = self.commit(env)
                self.assertEqual(code, 0, out)

    def test_every_push_url_of_origin_is_asked_about(self):
        env, log = self.fake_gh("PRIVATE", public="acme/public")
        self.git("config", "remote.origin.pushurl", "https://github.com/acme/public.git")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)  # fetched from a private repo, pushed to a public one
        self.assertIn("origin pushes to https://github.com/acme/public, which is public", out)
        self.git("config", "--unset", "remote.origin.pushurl")
        self.git("config", "--add", "remote.origin.pushurl", "git@github.com:acme/factory.git")
        self.git("config", "--add", "remote.origin.pushurl", "git@github.com:acme/public.git")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)  # one public push URL among private ones
        self.git("config", "--unset-all", "remote.origin.pushurl")
        self.git("config", "url.git@github.com:acme/public.git.pushInsteadOf", "git@github.com:acme/factory.git")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)  # a rewrite that sends pushes to a public repo
        self.assertIn("which is public", out)

    def test_github_is_asked_about_origin_not_another_remote(self):
        env, log = self.fake_gh("PRIVATE", public="acme/starter")
        self.git("remote", "add", "upstream", "https://github.com/acme/starter.git")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertEqual(code, 0, out)
        self.assertIn("repo view https://github.com/acme/factory --json", log.read_text(encoding="utf-8"))
        self.git("remote", "set-url", "origin", "https://someone@github.com/acme/starter.git")
        self.git("remote", "set-url", "upstream", "https://github.com/acme/factory.git")
        self.stage("company/COMPANY.md", "# Company, again\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("which is public", out)
        self.assertIn("repo view https://github.com/acme/starter --json", log.read_text(encoding="utf-8"))

    def test_each_form_of_a_github_remote_is_asked_about_as_its_https_address(self):
        for remote in ("git@github.com:acme/factory.git", "ssh://git@github.com/acme/factory.git",
                       "ssh://github.com/acme/factory.git", "ssh://git@github.com:22/acme/factory.git",
                       "https://someone@github.com/acme/factory.git", "https://github.com/acme/factory/"):
            with self.subTest(remote=remote):
                env, log = self.fake_gh("PRIVATE")
                self.git("remote", "set-url", "origin", remote)
                if log.exists():
                    log.unlink()
                self.stage("company/COMPANY.md", "# Company, " + remote + "\n")
                code, out = self.commit(env)
                self.assertEqual(code, 0, out)
                self.assertIn("repo view https://github.com/acme/factory --json", log.read_text(encoding="utf-8"))

    def test_the_company_record_in_another_case_is_held_to_the_same_rule(self):
        env, log = self.fake_gh("PUBLIC")
        self.stage("Company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("which is public", out)

    def test_a_company_folder_with_no_origin_is_refused(self):
        env, log = self.fake_gh("PRIVATE")
        self.git("remote", "remove", "origin")
        self.git("config", "--local", "sanvio.private", "true")
        self.stage("company/COMPANY.md", "# Company\n")
        code, out = self.commit(env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("has no origin to check", out)
        self.assertFalse(log.exists())

    def test_a_company_clone_staged_inside_the_repo_is_refused(self):
        for name in ("company", "Company"):
            with self.subTest(name=name):
                env, _ = self.fake_gh("PRIVATE")
                company = self.root / name
                company.mkdir()
                subprocess.run(["git", "-C", str(company), "init", "-q"], check=True, env=ISOLATED)
                (company / "COMPANY.md").write_text("# Company\n", encoding="utf-8")
                subprocess.run(["git", "-C", str(company), "add", "."], check=True, env=ISOLATED)
                subprocess.run(["git", "-C", str(company), "-c", "user.name=t", "-c", "user.email=t@example.com",
                                "commit", "-qm", "x"], check=True, env=ISOLATED)
                self.git("add", name)
                code, out = self.commit(env)
                self.assertNotEqual(code, 0, out)
                self.assertIn("company/ is a repo of its own", out)
                self.git("rm", "-q", "--cached", name)
                stand_ins.remove_tree(company)  # on macOS and Windows, Company/ and company/ are one folder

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
        with open(self.root / "new.txt", "a", encoding="utf-8") as f:
            f.write("key = " + FAKE_KEY + "\n")
        self.git("add", "new.txt")
        self.assertIn("R", self.git("diff", "--cached", "--name-status").stdout)
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("BLOCKED: new.txt contains", out)

    @unittest.skipIf(os.name == "nt", "Windows allows no \" in a file name")
    def test_a_name_git_quotes_is_blocked_unread(self):
        self.stage('q"x.txt', "key = " + FAKE_KEY + "\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("could not be read for scanning", out)
        self.assertIn("q", out)

    @unittest.skipIf(os.name == "nt", "git on Windows stores a link as a file unless core.symlinks is set")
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

    @unittest.skipIf(os.name == "nt", "Windows allows no : in a file name")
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
        if os.name == "nt" and subprocess.run(["python3", "-c", ""], capture_output=True).returncode != 0:
            # The hook runs the gate with python3, which on Windows is often only the Microsoft Store's alias: a fix
            # of its own follows #1052, and this skip goes with it.
            self.skipTest("python3 doesn't run here, and the hook's gate needs it")
        example = self.root / "examples" / "proposal"
        shutil.copytree(ROOT / "examples" / "proposal" / "gates", example / "gates")
        shutil.copytree(ROOT / "examples" / "proposal" / "data", example / "data")
        self.stage("examples/proposal/proposals/draft.md", "# Proposal\n\n" + "TO" + "DO\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0, out)
        self.assertIn("FAIL examples/proposal/proposals/draft.md", out)


if __name__ == "__main__":
    unittest.main()
