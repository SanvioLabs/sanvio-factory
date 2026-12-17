"""Run with: python3 -m unittest discover -s tests"""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
sys.path.insert(0, str(ROOT / "scripts"))
# The monthly review lists **Controls:** lines with these, so this test reads the log the same way.
from usage_report import CHANGELOG_CONTROLS as CONTROLS, CHANGELOG_HEADING as HEADING  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)
NEEDS = re.compile(r"^\*\*Needs:\*\* (.+)$", re.M)

# zsh ties these lowercase names to special variables: `path=x` empties PATH, so the next git isn't found.
ZSH_TIED = ("path", "cdpath", "fignore", "fpath", "mailpath", "manpath", "module_path", "psvar")
_TIED = "|".join(ZSH_TIED)
ZSH_TIED_USE = re.compile(
    r"(?<![\w$-])(?:{0})="          # an assignment, as in `path=<file>;`, but not `--path=` or `$path=`
    r"|\$\{{?(?:{0})(?!\w)"          # a read, as in "$path" or ${path}, but not $module_paths
    r"|`(?:{0})`\s+to\b".format(_TIED))  # an instruction, as in "set `path` to it"


def zsh_tied_names(text):
    """Each use of a name zsh ties to a special variable, as a shell variable a skill's commands set or read."""
    return [match.group(0) for match in ZSH_TIED_USE.finditer(text)]


def entries(text):
    """(date, name, body) for each entry, in file order."""
    found = list(HEADING.finditer(text))
    out = []
    for i, match in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(text)
        out.append((match.group(1), match.group(2), text[match.end():end]))
    return out


def register_ids():
    """The id of each control in the shipped controls.json."""
    return {entry["id"] for entry in json.loads((ROOT / "controls.json").read_text(encoding="utf-8"))}


def problems(text, ids=None):
    """Every reason skills/whats-new couldn't read this log, and every **Controls:** id that
    isn't in the register. Empty means the log reads and each id names a control.
    `ids` are the control ids a **Controls:** line may name, by default those in controls.json."""
    if ids is None:
        ids = register_ids()
    found = []
    items = entries(text)
    if not items:
        found.append("no entries: each starts with '## YYYY-MM-DD: Name'")
    names = [name for _, name, _ in items]
    for name in sorted({n for n in names if names.count(n) > 1}):
        found.append("two entries named '{}': headings are how copies are compared".format(name))
    for (date, name, _), (next_date, next_name, _) in zip(items, items[1:]):
        if next_date > date:
            found.append("'{}' is above the newer '{}': newest first".format(name, next_name))
    for _, name, body in items:
        if "**Do:**" not in body:
            found.append("'{}' has no **Do:** line".format(name))
    # A Needs item that isn't an older entry's heading would read as "not taken" in every copy.
    headings = ["{}: {}".format(date, name) for date, name, _ in items]
    for i, (_, name, body) in enumerate(items):
        for line in NEEDS.findall(body):
            for need in line.split("; "):
                if need not in headings[i + 1:]:
                    found.append("'{}' needs '{}', and no entry below it has that heading".format(name, need))
    # A Controls item that isn't in the register would send the monthly review's reader to nothing.
    for _, name, body in items:
        for line in CONTROLS.findall(body):
            for ident in line.split(", "):
                if ident not in ids:
                    found.append("'{}' names control '{}', and controls.json has no control with that id"
                                 .format(name, ident))
    return found


GOOD = """# What's new

## 2026-10-08: Second

Adds a thing.

**Do:** nothing.

## 2026-10-08: First

**Do:** run the setup check.
"""


class Changelog(unittest.TestCase):
    def test_the_log_sanvio_factory_ships_is_readable(self):
        self.assertEqual(problems((ROOT / "CHANGELOG.md").read_text(encoding="utf-8")), [])

    def test_a_good_log_passes(self):
        self.assertEqual(problems(GOOD), [])

    def test_an_entry_without_a_do_line_fails(self):
        self.assertIn("'First' has no **Do:** line", problems(GOOD.replace("**Do:** run the setup check.", "")))

    def test_an_older_entry_above_a_newer_one_fails(self):
        self.assertTrue(problems(GOOD.replace("2026-10-08: First", "2026-10-09: First")))

    def test_two_entries_with_one_name_fail(self):
        self.assertTrue(problems(GOOD.replace("2026-10-08: Second", "2026-10-08: First")))

    def test_a_log_with_no_entries_fails(self):
        self.assertTrue(problems("# What's new\n\nNothing yet.\n"))

    def test_each_needs_item_is_the_heading_of_an_entry_below_it(self):
        good = GOOD.replace("Adds a thing.\n", "Adds a thing.\n\n**Needs:** 2026-10-08: First\n")
        self.assertEqual(problems(good), [])
        typo = good.replace("**Needs:** 2026-10-08: First", "**Needs:** 2026-10-08: Frist")
        self.assertEqual(problems(typo), ["'Second' needs '2026-10-08: Frist', and no entry below it has that heading"])
        above = GOOD.replace("**Do:** run the setup check.", "**Needs:** 2026-10-08: Second\n\n**Do:** run the setup check.")
        self.assertEqual(problems(above), ["'First' needs '2026-10-08: Second', and no entry below it has that heading"])

    IDS = {"AU-9", "prompt-injection"}

    def with_controls(self, line, entry="Second"):
        """GOOD with a **Controls:** line in one entry, after its description."""
        if entry == "Second":
            return GOOD.replace("Adds a thing.\n", "Adds a thing.\n\n{}\n".format(line))
        return GOOD.replace("**Do:** run the setup check.", "{}\n\n**Do:** run the setup check.".format(line))

    def test_a_controls_line_naming_ids_in_the_register_passes(self):
        self.assertEqual(problems(self.with_controls("**Controls:** AU-9, prompt-injection"), self.IDS), [])

    def test_a_controls_id_not_in_the_register_fails_alone(self):
        found = problems(self.with_controls("**Controls:** AU-9, AU-99"), self.IDS)
        self.assertEqual(found, ["'Second' names control 'AU-99', and controls.json has no control with that id"])

    def test_an_entry_without_a_controls_line_adds_no_control_problem(self):
        self.assertEqual(problems(GOOD, set()), [])

    def test_a_bad_id_names_its_own_entry_and_no_other(self):
        found = problems(self.with_controls("**Controls:** AU-99"), self.IDS)
        self.assertEqual(len(found), 1)
        self.assertIn("'Second'", found[0])
        self.assertNotIn("'First'", found[0])
        found = problems(self.with_controls("**Controls:** AU-99", entry="First"), self.IDS)
        self.assertEqual(found, ["'First' names control 'AU-99', and controls.json has no control with that id"])

    def test_the_shipped_log_is_held_to_the_shipped_register(self):
        bad = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").replace("**Controls:** AU-9", "**Controls:** AU-9, XX-0", 1)
        self.assertIn("XX-0", bad)
        self.assertTrue(any("'XX-0'" in line for line in problems(bad)))

    def test_review_pr_flags_an_entry_without_a_controls_line(self):
        skill = (ROOT / "skills" / "review-pr" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Controls touched:", skill)
        changelog_check = next(line for line in skill.splitlines() if "This factory itself" in line)
        start = skill.index(changelog_check)
        bullet = skill[start:skill.index("\n5. ", start)]
        self.assertIn("**Controls:**", bullet)


class WhatsNewCommands(unittest.TestCase):
    """The listing commands in skills/whats-new/SKILL.md, run as written against a sample log."""

    LOG = "# What's new\n\nIntro.\n\n## 2026-10-13: Third\n\nx\n\n## 2026-10-13: Second\n\nx\n\n## 2026-10-12: First\n\nx\n\n## 2026-10-11: Older\n\nx\n"

    def command(self, starts):
        skill = (ROOT / "skills" / "whats-new" / "SKILL.md").read_text(encoding="utf-8")
        found = [line.strip() for line in skill.splitlines() if line.strip().startswith(starts)]
        self.assertEqual(len(found), 1, "one command starting " + starts)
        return found[0]

    def run_in(self, folder, cmd, env=None):
        import subprocess
        done = subprocess.run([stand_ins.bash(), "-c", cmd], cwd=folder, capture_output=True, text=True, env=env, encoding="utf-8")
        return [line for line in done.stdout.splitlines() if line]

    def test_since_a_date_lists_every_entry_on_or_after_it(self):
        import tempfile
        cmd = self.command("grep '^## ' CHANGELOG.md | awk")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "CHANGELOG.md").write_text(self.LOG, encoding="utf-8")
            got = self.run_in(tmp, cmd)
        self.assertEqual(got, ["## 2026-10-13: Third", "## 2026-10-13: Second", "## 2026-10-12: First"])


class WhatsNewAgainstItsRemote(unittest.TestCase):
    """The remote commands in skills/whats-new/SKILL.md, run as written in a clone whose origin moved on."""

    command = WhatsNewCommands.command
    run_in = WhatsNewCommands.run_in

    def setUp(self):
        import os
        import tempfile
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp = Path(self.tmp.name)
        self.remote, self.copy, self.other = tmp / "remote.git", tmp / "copy", tmp / "other"
        self.git(tmp, "init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git(tmp, "init", "-q", "-b", "main", "seed")
        self.commit(tmp / "seed", WhatsNewCommands.LOG)
        self.git(tmp / "seed", "push", "-q", str(self.remote), "main")
        self.git(tmp, "clone", "-q", str(self.remote), str(self.copy))
        self.git(tmp, "clone", "-q", str(self.remote), str(self.other))
        self.add_heading(self.other, "## 2026-10-14: Remote-only")
        self.git(self.other, "push", "-q", "origin", "main")
        self.add_heading(self.copy, "## 2026-10-14: Local-only")
        self.git(self.copy, "fetch", "-q", "origin")

    def git(self, folder, *args):
        import subprocess
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git"] + identity + list(args), cwd=folder, env=self.env, check=True, capture_output=True)

    def commit(self, folder, log):
        (folder / "CHANGELOG.md").write_text(log, encoding="utf-8")
        self.git(folder, "add", "CHANGELOG.md")
        self.git(folder, "commit", "-q", "-m", "log")

    def add_heading(self, folder, heading):
        log = (folder / "CHANGELOG.md").read_text(encoding="utf-8")
        self.commit(folder, log.replace("Intro.\n\n", "Intro.\n\n{}\n\nx\n\n".format(heading)))

    def test_whats_new_lists_only_the_remotes_headings_missing_here(self):
        cmd = self.command("git show origin/HEAD:CHANGELOG.md")
        self.assertEqual(self.run_in(self.copy, cmd, env=self.env), ["## 2026-10-14: Remote-only"])

    def test_the_count_is_ahead_then_behind(self):
        cmd = self.command("git rev-list --left-right --count")
        self.assertEqual(self.run_in(self.copy, cmd, env=self.env), ["1\t1"])
        self.add_heading(self.other, "## 2026-10-15: Remote again")
        self.git(self.other, "push", "-q", "origin", "main")
        self.git(self.copy, "fetch", "-q", "origin")
        self.assertEqual(self.run_in(self.copy, cmd, env=self.env), ["1\t2"])


class StarterUpdatesCommands(unittest.TestCase):
    """The commands in skills/factory-updates/SKILL.md, run as written against a scratch clone of a
    stand-in upstream and a copy that shares none of its history."""

    run_in = WhatsNewCommands.run_in
    git = WhatsNewAgainstItsRemote.git
    commit = WhatsNewAgainstItsRemote.commit
    add_heading = WhatsNewAgainstItsRemote.add_heading
    LOG = "# What's new\n\nIntro.\n\n## 2026-10-01: A\n\nx\n"

    def command(self, starts):
        skill = (ROOT / "skills" / "factory-updates" / "SKILL.md").read_text(encoding="utf-8")
        found = [line.strip() for line in skill.splitlines() if line.strip().startswith(starts)]
        self.assertEqual(len(found), 1, "one command starting " + starts)
        return found[0]

    def setUp(self):
        import os
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp = Path(self.tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", TMPDIR=str(tmp))
        starter, self.copy = tmp / "starter", tmp / "copy"
        self.starter = starter
        self.env["clone"] = str(tmp / "factory-updates" / "factory")
        self.git(tmp, "init", "-q", "-b", "main", str(starter))
        (starter / "one.md").write_text("one\n", encoding="utf-8")
        (starter / "two.md").write_text("two\n", encoding="utf-8")
        (starter / "lines.md").write_text("from A\n", encoding="utf-8")
        self.git(starter, "add", "one.md", "two.md", "lines.md")
        self.commit(starter, self.LOG)
        self.sha = {"A": self.head(starter)}
        (starter / "lines.md").write_text("from A\nfrom B\n", encoding="utf-8")
        self.git(starter, "add", "lines.md")
        self.add_heading(starter, "## 2026-10-02: B")
        self.sha["B"] = self.head(starter)
        self.add_heading(starter, "## 2026-10-03: C\n\nx\n\n**Needs:** 2026-10-02: B")
        self.sha["C"] = self.head(starter)
        self.git(tmp, "clone", "-q", str(starter), self.env["clone"])
        self.git(tmp, "init", "-q", "-b", "main", str(self.copy))
        (self.copy / "one.md").write_text("one, adapted\n", encoding="utf-8")
        (self.copy / "two.md").write_text("two\n", encoding="utf-8")
        self.git(self.copy, "add", "one.md", "two.md")
        self.commit(self.copy, self.LOG.replace("Intro.\n\n", "Intro.\n\n## 2026-10-04: Copy-only\n\nx\n\n"
                                                "## 2026-10-02: B\n\nx\n\n"))

    def head(self, folder):
        return self.run_in(folder, "git rev-parse HEAD", env=self.env)[0]

    def run_with(self, cmd, **values):
        env = dict(self.env, **values)
        return self.run_in(self.copy, cmd, env=env)

    def test_the_baseline_comes_from_a_starter_line(self):
        log = (self.copy / "CHANGELOG.md").read_text(encoding="utf-8")
        (self.copy / "CHANGELOG.md").write_text(log.replace("Intro.\n\n", "Intro.\n\nstarter: {}\n\n".format(self.sha["B"])), encoding="utf-8")
        self.assertEqual(self.run_with(self.command("awk '/^## /{exit}")), [self.sha["B"]])

    def test_the_baseline_comes_from_the_newest_shared_heading(self):
        heading = self.run_with(self.command("grep '^## ' CHANGELOG.md | grep -xF"))
        self.assertEqual(heading, ["## 2026-10-02: B"])
        found = self.run_with(self.command('git -C "$clone" log --reverse --format=%H -S'), heading=heading[0])
        self.assertEqual(found, [self.sha["B"]])

    def test_the_commits_after_the_baseline_are_listed_oldest_first(self):
        found = self.run_with(self.command("git -C \"$clone\" log --reverse --format='%H %s'"), base=self.sha["A"])
        self.assertEqual(found, [self.sha["B"] + " log", self.sha["C"] + " log"])

    def test_an_edited_file_is_adapted_and_an_untouched_one_isnt(self):
        cmd = self.command('git -C "$clone" show "$base:$target" |') + " && echo same || echo adapted"
        self.assertEqual(self.run_with(cmd, base=self.sha["A"], target="one.md"), ["adapted"])
        self.assertEqual(self.run_with(cmd, base=self.sha["A"], target="two.md"), ["same"])

    @unittest.skipUnless(shutil.which("zsh"), "zsh isn't installed here")
    def test_the_adapted_check_works_in_zsh_as_in_bash(self):
        cmd = self.command('git -C "$clone" show "$base:$target" |') + " && echo same || echo adapted"
        line = "base={} target=one.md; {}".format(self.sha["A"], cmd)
        # ZDOTDIR keeps this machine's own zsh startup files out of the run.
        env = dict(self.env, ZDOTDIR=self.tmp.name)

        def run(shell, text):
            done = subprocess.run([shell, "-c", text], cwd=self.copy, env=env, capture_output=True, text=True, encoding="utf-8")
            return [out for out in done.stdout.splitlines() if out], done.stderr

        for shell in ("zsh", "bash"):
            out, err = run(shell, line)
            self.assertEqual(out, ["adapted"], shell + ": " + err)
            self.assertNotIn("command not found", err, shell)
        # The sharpness check: with the old name, zsh's tied path empties PATH, so git and cmp aren't found.
        # The builtin echo still prints "adapted", so it's the stderr check above that catches the bug.
        out, err = run("zsh", line.replace("target", "path"))
        self.assertIn("command not found", err)

    def test_one_files_commits_leave_out_another_files(self):
        found = {}
        for name in ("one.md", "two.md"):
            (self.starter / name).write_text(name + ", changed upstream\n", encoding="utf-8")
            self.git(self.starter, "add", name)
            self.git(self.starter, "commit", "-q", "-m", "touch " + name)
            found[name] = self.head(self.starter)
        self.git(Path(self.env["clone"]), "fetch", "-q", "origin", "main")
        cmd = self.command("git -C \"$clone\" log --format='%H %s' \"$base\"..origin/main --")
        self.assertEqual(self.run_with(cmd, base=self.sha["A"], target="two.md"), [found["two.md"] + " touch two.md"])
        self.assertEqual(self.run_with(cmd, base=self.sha["A"], target="one.md"), [found["one.md"] + " touch one.md"])

    CAPABILITIES = 'git -C "$clone" show origin/main:skills/factory-updates/capabilities.md'

    def test_the_capabilities_table_is_read_from_the_clone(self):
        table = self.starter / "skills" / "factory-updates" / "capabilities.md"
        table.parent.mkdir(parents=True)
        table.write_text("| Name |\n|---|\n| The loop |\n", encoding="utf-8")
        self.git(self.starter, "add", "skills/factory-updates/capabilities.md")
        self.git(self.starter, "commit", "-q", "-m", "table")
        self.git(Path(self.env["clone"]), "fetch", "-q", "origin", "main")
        self.assertEqual(self.run_with(self.command(self.CAPABILITIES)), ["| Name |", "|---|", "| The loop |"])

    def test_an_upstream_without_the_capabilities_table_fails_the_command(self):
        cmd = self.command(self.CAPABILITIES) + " && echo found || echo missing"
        self.assertEqual(self.run_with(cmd), ["missing"])

    def test_an_entrys_needs_are_listed_and_one_without_lists_nothing(self):
        cmd = self.command('git -C "$clone" show "$sha" -- CHANGELOG.md | sed')
        self.assertEqual(self.run_with(cmd, sha=self.sha["C"]), ["2026-10-02: B"])
        self.assertEqual(self.run_with(cmd, sha=self.sha["B"]), [])

    def test_a_needed_entry_in_the_baseline_is_taken(self):
        need_sha = self.run_with(self.command('git -C "$clone" log --reverse --format=%H -S'),
                                 heading="## 2026-10-02: B")
        self.assertEqual(need_sha, [self.sha["B"]])
        cmd = self.command('git -C "$clone" merge-base --is-ancestor') + " && echo taken || echo not"
        self.assertEqual(self.run_with(cmd, need_sha=need_sha[0], base=self.sha["B"]), ["taken"])
        self.assertEqual(self.run_with(cmd, need_sha=need_sha[0], base=self.sha["A"]), ["not"])

    def test_a_needed_entry_the_copys_log_names_is_taken(self):
        cmd = self.command('grep -qF -- "$need" CHANGELOG.md') + " && echo taken || echo not"
        log = self.copy / "CHANGELOG.md"
        self.assertEqual(self.run_with(cmd, need="2026-10-02: B"), ["taken"])
        log.write_text("# What's new\n\n## 2026-10-04: Copy-only\n\n- Took \"2026-10-02: B\" from Sanvio Factory.\n", encoding="utf-8")
        self.assertEqual(self.run_with(cmd, need="2026-10-02: B"), ["taken"])
        log.write_text("# What's new\n\n## 2026-10-04: Copy-only\n\nx\n", encoding="utf-8")
        self.assertEqual(self.run_with(cmd, need="2026-10-02: B"), ["not"])

    HUNKS = 'git -C "$clone" show -U0'
    BLAME = 'git -C "$clone" blame -s -L "$start'
    RANGES = 'git -C "$clone" cat-file -e "$sha^'
    NEARBY_BLAME = 'git -C "$clone" blame -s -L "$first'

    def upstream_commit(self, name, text, message):
        (self.starter / name).write_text(text, encoding="utf-8")
        self.git(self.starter, "add", name)
        self.git(self.starter, "commit", "-q", "-m", message)
        self.git(Path(self.env["clone"]), "fetch", "-q", "origin", "main")
        return self.head(self.starter)

    def blamed(self, cmd, sha, target, **values):
        return {line.split()[0].lstrip("^") for line in self.run_with(cmd, sha=sha, target=target, **values)}

    def blame_changed(self, sha, target):
        found = set()
        for hunk in self.run_with(self.command(self.HUNKS), sha=sha, target=target):
            start, count = hunk.split()
            if count != "0":
                found |= self.blamed(self.command(self.BLAME), sha, target, start=start, count=count)
        return found

    def blame_nearby(self, sha, target):
        found = set()
        for line in self.run_with(self.command(self.RANGES), sha=sha, target=target):
            first, last = line.split()
            found |= self.blamed(self.command(self.NEARBY_BLAME), sha, target, first=first, last=last)
        return found

    def names(self, blamed):
        return {name for name, full in self.sha.items() for short in blamed if full.startswith(short)}

    def test_the_blame_backstop_names_the_commit_whose_lines_a_commit_changes(self):
        sha = self.upstream_commit("lines.md", "new first line\nfrom A\nfrom B, edited\n", "edit lines")
        hunks = self.run_with(self.command(self.HUNKS), sha=sha, target="lines.md")
        self.assertEqual(hunks, ["0 0", "2 1"])  # an added line, then "from B" changed
        blamed = self.blame_changed(sha, "lines.md")
        self.assertEqual(len(blamed), 1, blamed)
        self.assertFalse(self.sha["A"].startswith(next(iter(blamed))))
        self.assertTrue(self.sha["B"].startswith(next(iter(blamed))))

    def test_lines_added_below_an_entrys_lines_name_it_as_nearby(self):
        sha = self.upstream_commit("lines.md", "from A\nfrom B\nbelow B\n", "add below B")
        self.assertEqual(self.run_with(self.command(self.HUNKS), sha=sha, target="lines.md"), ["2 0"])
        # 3 lines either side of the insertion after line 2, kept inside the parent's 2 lines.
        self.assertEqual(self.run_with(self.command(self.RANGES), sha=sha, target="lines.md"), ["1 2"])
        changed = self.blame_changed(sha, "lines.md")
        self.assertEqual(changed, set())
        nearby = self.blame_nearby(sha, "lines.md") - changed
        self.assertEqual(self.names(nearby), {"A", "B"})
        taken = self.command('git -C "$clone" merge-base --is-ancestor') + " && echo taken || echo not"

        def reported(base):
            return {name for name in self.names(nearby)
                    if self.run_with(taken, need_sha=self.sha[name], base=self.sha[base]) == ["not"]}

        self.assertEqual(reported("A"), {"B"})
        self.assertEqual(reported("B"), set())

    def test_lines_added_at_the_top_of_a_file_blame_from_line_1(self):
        sha = self.upstream_commit("lines.md", "new first line\nfrom A\nfrom B, edited\n", "edit lines")
        ranges = self.run_with(self.command(self.RANGES), sha=sha, target="lines.md")
        self.assertEqual(ranges, ["1 2", "1 2"])  # the "0 0" hunk, then the "2 1" hunk
        first, last = ranges[0].split()
        lines = self.run_with(self.command(self.NEARBY_BLAME), sha=sha, target="lines.md", first=first, last=last)
        self.assertEqual(len(lines), 2, lines)

    def test_a_file_the_commit_creates_gets_no_range(self):
        sha = self.upstream_commit("new.md", "brand new\n", "add new.md")
        cmd = self.command(self.RANGES) + "; echo next"
        self.assertEqual(self.run_with(cmd, sha=sha, target="new.md"), ["next"])
        self.assertEqual(self.blame_nearby(sha, "new.md"), set())


class ZshTiedVariables(unittest.TestCase):
    """No skill's commands use a shell variable zsh gives a special meaning, so they run the same in zsh and bash."""

    def test_no_skill_uses_a_zsh_tied_name(self):
        skills = sorted((ROOT / "skills").glob("*/SKILL.md"))
        self.assertTrue(skills)
        for skill in skills:
            hits = zsh_tied_names(skill.read_text(encoding="utf-8"))
            self.assertEqual(hits, [], "{} uses {}".format(skill.relative_to(ROOT), hits))

    def test_each_name_is_caught_in_each_form(self):
        for name in ZSH_TIED:
            for text in (name + "=/a cmd", name + "=<file>;", '"$' + name + '"', "set `" + name + "` to it"):
                with self.subTest(text=text):
                    self.assertTrue(zsh_tied_names(text), text)

    def test_ordinary_text_isnt_flagged(self):
        for text in ("PATH=/usr/bin", "$PATH", "git log --path=x", "a table path", "target=<file>",
                     "$module_paths"):
            with self.subTest(text=text):
                self.assertEqual(zsh_tied_names(text), [])


if __name__ == "__main__":
    unittest.main()
