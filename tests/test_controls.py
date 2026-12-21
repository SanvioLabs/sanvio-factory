"""Run with: python3 -m unittest discover -s tests"""
import csv
import datetime
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "controls.py"
NIST = "NIST SP 800-53 Rev. 5"
OWASP = "OWASP Top 10 for LLM Applications"


def load_script():
    spec = importlib.util.spec_from_file_location("controls_script", str(SCRIPT))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CONTROLS = load_script()
NOTICE = CONTROLS.NOTICE


def control(ident, framework=NIST, status="core", evidence=("a.md",), **extra):
    entry = {"framework": framework, "id": ident, "name": "Name of " + ident, "status": status,
             "summary": "What " + ident + " does.", "evidence": list(evidence)}
    entry.update(extra)
    return entry


def clean_env():
    """This environment without the loop's or a hook's git settings, so git acts only on the temp repo."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return env


def run(*args, cwd=None, **env):
    code, out = run_raw(*args, cwd=cwd, **env)
    return code, out.splitlines()


def run_raw(*args, cwd=None, **env):
    done = subprocess.run([sys.executable, str(SCRIPT)] + list(args), cwd=cwd, env=dict(clean_env(), **env),
                          capture_output=True, text=True, encoding="utf-8")
    return done.returncode, done.stdout


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        for name in ("a.md", "b.md"):
            (self.dir / name).write_text("x\n", encoding="utf-8")
        (self.dir / "docs").mkdir()

    def check(self, entries, name="fixture.json"):
        path = self.dir / name
        path.write_text(json.dumps(entries), encoding="utf-8")
        return run("check", "--file", str(path))

    def test_a_good_register_passes_with_its_name_and_count(self):
        code, out = self.check([control("AC-5", evidence=("a.md", "docs/")), control("AU-9", evidence=("b.md",))])
        self.assertEqual((code, out), (0, ["fixture.json: 2 controls, all evidence present"]))

    def test_each_missing_path_gets_a_line_with_its_control(self):
        code, out = self.check([control("AC-5", evidence=("a.md", "gone.md")), control("AU-9", evidence=("lost/",))])
        self.assertEqual(code, 1)
        self.assertEqual(len(out), 2, out)
        self.assertIn("AC-5", out[0])
        self.assertIn("gone.md", out[0])
        self.assertIn("AU-9", out[1])
        self.assertIn("lost/", out[1])

    def test_each_missing_field_fails_naming_the_entry(self):
        for field in ("name", "status", "summary", "evidence"):
            with self.subTest(field=field):
                entry = control("AC-5")
                del entry[field]
                code, out = self.check([entry])
                self.assertEqual(code, 1)
                self.assertTrue(any(NIST + " AC-5" in line and field in line for line in out), out)

    def test_a_missing_id_or_framework_names_the_entry_by_its_place(self):
        for field in ("id", "framework"):
            with self.subTest(field=field):
                entry = control("AU-9")
                del entry[field]
                code, out = self.check([control("AC-5"), entry])
                self.assertEqual(code, 1)
                self.assertTrue(any("entry 2" in line and field in line for line in out), out)

    def test_an_empty_evidence_list_fails(self):
        code, out = self.check([control("AC-5", evidence=())])
        self.assertEqual(code, 1)
        self.assertTrue(any("AC-5" in line and "evidence" in line for line in out), out)

    def test_an_unknown_status_fails(self):
        code, out = self.check([control("AC-5", status="partial")])
        self.assertEqual(code, 1)
        self.assertTrue(any("AC-5" in line and "partial" in line for line in out), out)

    def test_every_listed_status_passes(self):
        for status in ("core", "configured", "gap-customer", "gap-limit", "enhancement", "na"):
            with self.subTest(status=status):
                code, out = self.check([control("AC-5", status=status, setup="Turn it on.")])
                self.assertEqual(code, 0, out)

    def test_configured_without_setup_fails(self):
        code, out = self.check([control("AC-5", status="configured")])
        self.assertEqual(code, 1)
        self.assertTrue(any("AC-5" in line and "setup" in line for line in out), out)

    def test_an_id_repeated_within_one_framework_fails(self):
        code, out = self.check([control("AC-5"), control("AC-5", evidence=("b.md",))])
        self.assertEqual(code, 1)
        self.assertTrue(any("AC-5" in line and "repeats" in line for line in out), out)

    def test_one_id_in_two_frameworks_passes(self):
        code, out = self.check([control("prompt-injection"), control("prompt-injection", framework=OWASP)])
        self.assertEqual((code, out), (0, ["fixture.json: 2 controls, all evidence present"]))

    def test_a_folder_written_without_a_slash_fails(self):
        code, out = self.check([control("AC-5", evidence=("docs",))])
        self.assertEqual(code, 1)
        self.assertTrue(any("AC-5" in line and "docs" in line and "trailing /" in line for line in out), out)

    def test_a_file_written_with_a_slash_fails(self):
        code, out = self.check([control("AC-5", evidence=("a.md/",))])
        self.assertEqual(code, 1)
        self.assertTrue(any("AC-5" in line and "a.md/" in line and "isn't a folder" in line for line in out), out)

    def test_a_path_outside_the_register_folder_fails_even_when_it_exists(self):
        (self.dir / "outside.md").write_text("x\n", encoding="utf-8")
        (self.dir / "inner").mkdir()
        code, out = self.check([control("AC-5", evidence=("../outside.md",))], name="inner/fixture.json")
        self.assertEqual(code, 1)
        self.assertTrue(any("AC-5" in line and "../outside.md" in line and "outside" in line for line in out), out)

    def test_the_shipped_register_passes(self):
        code, out = run("check", cwd=ROOT)
        self.assertEqual((code, out), (0, ["controls.json: 6 controls, all evidence present"]))

    def test_an_empty_register_passes_with_no_controls(self):
        self.assertEqual(self.check([], name="controls.json"), (0, ["controls.json: 0 controls, all evidence present"]))

    def test_any_framework_name_passes_such_as_soc_2(self):
        code, out = self.check([control("CC6.1", framework="SOC 2")])
        self.assertEqual((code, out), (0, ["fixture.json: 1 control, all evidence present"]))

    def test_the_example_a_project_copies_is_empty_and_passes(self):
        path = ROOT / "examples" / "controls" / "controls.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), [])
        self.assertEqual(run("check", "--file", str(path)), (0, ["controls.json: 0 controls, all evidence present"]))


class Touched(unittest.TestCase):
    REGISTER = [
        control("file", evidence=("AGENTS.md",)),
        control("folder", evidence=("scripts/",)),
        control("old", evidence=("old.md",)),
        control("new", evidence=("new.md",)),
    ]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        (self.repo / "controls.json").write_text(json.dumps(self.REGISTER), encoding="utf-8")
        (self.repo / "scripts").mkdir()
        for name in ("AGENTS.md", "old.md", "README.md", "scripts/loop.py", "scripts/other.py"):
            (self.repo / name).write_text("x\n", encoding="utf-8")
        self.commit("base")
        self.git("checkout", "-q", "-b", "change")

    def git(self, *args):
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git"] + identity + list(args), cwd=self.repo, env=clean_env(), check=True,
                       capture_output=True)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def edit(self, *names):
        for name in names:
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("changed\n", encoding="utf-8")
        self.commit("change")

    def touched(self):
        return run("touched", "main", "--file", str(self.repo / "controls.json"))

    def test_a_changed_file_names_its_control(self):
        self.edit("AGENTS.md")
        self.assertEqual(self.touched(), (0, [NIST + " file"]))

    def test_a_change_under_a_folder_names_its_control(self):
        self.edit("scripts/loop.py")
        self.assertEqual(self.touched(), (0, [NIST + " folder"]))

    def test_a_rename_names_the_controls_of_both_names(self):
        self.git("mv", "old.md", "new.md")
        self.commit("rename")
        self.assertEqual(self.touched(), (0, [NIST + " old", NIST + " new"]))

    def test_a_sibling_path_matches_nothing(self):
        self.edit("scriptsX/loop.py", "AGENTS.md.bak")
        self.assertEqual(self.touched(), (0, ["none"]))

    def test_an_unrelated_change_prints_none(self):
        self.edit("README.md")
        self.assertEqual(self.touched(), (0, ["none"]))

    def test_each_control_is_named_once_in_register_order(self):
        self.edit("scripts/other.py", "scripts/loop.py", "AGENTS.md")
        self.assertEqual(self.touched(), (0, [NIST + " file", NIST + " folder"]))

    def test_a_missing_register_says_so_and_passes(self):
        with tempfile.TemporaryDirectory() as empty:
            code, out = run("touched", "main", "--file", str(Path(empty) / "controls.json"), cwd=empty)
        self.assertEqual((code, out), (0, ["no controls.json"]))

    def test_with_no_file_it_reads_the_register_of_the_repo_it_runs_in(self):
        self.edit("scripts/loop.py")
        self.assertEqual(run("touched", "main", cwd=self.repo / "scripts"), (0, [NIST + " folder"]))

    def test_with_no_file_in_a_repo_without_a_register_it_never_reads_the_factorys(self):
        (self.repo / "controls.json").unlink()
        self.edit("AGENTS.md", "scripts/loop.py")
        self.assertEqual(run("touched", "main", cwd=self.repo), (0, ["no controls.json"]))

    def test_with_no_file_check_reads_the_register_at_the_git_root(self):
        (self.repo / "controls.json").write_text(json.dumps([control("only", evidence=("AGENTS.md",))]), encoding="utf-8")
        self.assertEqual(run("check", cwd=self.repo / "scripts"),
                         (0, ["controls.json: 1 control, all evidence present"]))


class OutsideGit(unittest.TestCase):
    """With no --file, a folder that isn't in a git repo reads controls.json in that folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "plain"
        self.dir.mkdir()
        # git may not look above the temp folder, so no repo around $TMPDIR can count.
        self.ceiling = os.path.realpath(self.tmp.name)

    def run_here(self, *args):
        return run(*args, cwd=self.dir, GIT_CEILING_DIRECTORIES=self.ceiling)

    def test_check_reads_the_register_in_the_current_folder(self):
        (self.dir / "a.md").write_text("x\n", encoding="utf-8")
        (self.dir / "controls.json").write_text(json.dumps([control("here")]), encoding="utf-8")
        self.assertEqual(self.run_here("check"), (0, ["controls.json: 1 control, all evidence present"]))

    def test_touched_with_no_register_in_the_current_folder_says_so(self):
        self.assertEqual(self.run_here("touched", "main"), (0, ["no controls.json"]))


class ReviewPrSkill(unittest.TestCase):
    def test_review_pr_lists_the_controls_a_change_touches(self):
        text = (ROOT / "skills" / "review-pr" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("python3 scripts/controls.py touched origin/<base>", text)
        self.assertIn("Controls touched:", text)


THE_NOTICE = ("This report is not a compliance assessment, certification or audit, and it does not say that you meet "
              "any control. It lists what this factory does toward each control in its register, in the factory's own "
              "words. Do your own compliance check, with someone qualified to make it, before you rely on any of it.")
NO_CONTROLS = "This register lists no controls."
HEADER = ["framework", "id", "name", "status", "summary", "setup", "evidence"]
SHIPPED = ("AC-5", "AT-2", "AU-9", "CM-3", "SA-9", "prompt-injection")
HOSTILE = '=1+1, "quoted"\n# Heading\n' + NOTICE


def rows_of(raw):
    return list(csv.reader(io.StringIO(raw)))


def block(lines, first):
    """The lines of one entry in a Markdown report: its bullet and the indented lines under it."""
    start = lines.index(first)
    end = start + 1
    while end < len(lines) and lines[end].startswith("  - "):
        end += 1
    return lines[start:end]


class Report(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "plain"
        self.dir.mkdir()
        for name in ("a.md", "b.md"):
            (self.dir / name).write_text("x\n", encoding="utf-8")
        # git may not look above the temp folder, so these registers are never in git.
        self.ceiling = os.path.realpath(self.tmp.name)

    def write(self, entries, name="controls.json"):
        path = self.dir / name
        path.write_text(entries if isinstance(entries, str) else json.dumps(entries), encoding="utf-8")
        return path

    def run_report(self, path, *args, raw=False):
        runner = run_raw if raw else run
        return runner("report", "--file", str(path), *args, cwd=self.dir, GIT_CEILING_DIRECTORIES=self.ceiling)

    def markdown(self, entries):
        return self.run_report(self.write(entries))

    def csv(self, entries):
        code, raw = self.run_report(self.write(entries), "--format", "csv", raw=True)
        return code, rows_of(raw)

    def test_the_notice_is_word_for_word_and_each_status_has_a_meaning(self):
        self.assertEqual(NOTICE, THE_NOTICE)
        self.assertEqual(tuple(CONTROLS.MEANINGS), CONTROLS.STATUSES)

    def test_the_notice_opens_and_closes_every_report_in_both_formats(self):
        registers = {"empty": [], "one entry": [control("AC-5")]}
        for label, entries in registers.items():
            with self.subTest(register=label, format="markdown"):
                code, out = self.markdown(entries)
                self.assertEqual((code, out[0], out[-1]), (0, NOTICE, NOTICE), out)
            with self.subTest(register=label, format="csv"):
                code, rows = self.csv(entries)
                self.assertEqual((code, rows[0], rows[-1]), (0, [NOTICE], [NOTICE]), rows)
        with self.subTest(register="shipped", format="markdown"):
            code, out = run("report", cwd=ROOT)
            self.assertEqual((code, out[0], out[-1]), (0, NOTICE, NOTICE), out)
        with self.subTest(register="shipped", format="csv"):
            code, raw = run_raw("report", "--format", "csv", cwd=ROOT)
            rows = rows_of(raw)
            self.assertEqual((code, rows[0], rows[1], rows[-1]), (0, [NOTICE], HEADER, [NOTICE]), rows)
            self.assertEqual([row[1] for row in rows[2:-1]], list(SHIPPED))

    def test_the_shipped_report_says_what_you_have_to_do_and_lists_all_six(self):
        code, out = run("report", cwd=ROOT)
        self.assertEqual(code, 0, out)
        start = out.index("## What you have to do")
        end = next(i for i in range(start + 1, len(out)) if out[i].startswith("## "))
        todo = [line for line in out[start + 1:end] if line.startswith("- ")]
        idents = []
        for line in todo:
            framework = next(f for f in (NIST, OWASP) if line.startswith("- {} ".format(f)))
            idents.append(line[len("- {} ".format(framework)):].split()[0])
        self.assertEqual(idents, ["AC-5", "AT-2", "AU-9", "CM-3", "prompt-injection"])
        self.assertIn("- {} AC-5 Separation of duties: Keep auto_merge off".format(NIST), "\n".join(todo))
        rest = out[end:]
        self.assertEqual([line for line in rest if line.startswith("## ")], ["## " + NIST, "## " + OWASP])
        for ident in SHIPPED:
            with self.subTest(control=ident):
                self.assertEqual(len([line for line in rest if line.startswith("- {} ".format(ident))]), 1)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, env=clean_env(), capture_output=True,
                              text=True, encoding="utf-8").stdout.strip()
        self.assertEqual(out[4], "Commit: " + head)
        # In a repo, the register's path from the repo's top, never the folders above it.
        self.assertEqual(out[3], "Register: controls.json")

    def test_the_header_lines_give_the_date_the_register_and_not_in_git(self):
        path = self.write([control("AC-5")])
        code, out = self.run_report(path)
        self.assertEqual(code, 0, out)
        # The register's name alone outside a repo: a report never carries the machine's own folders.
        self.assertEqual(out[1:6], ["", "Date: " + datetime.date.today().isoformat(), "Register: " + path.name,
                                    "Commit: not in git", ""])
        self.assertNotIn(str(path.parent), "\n".join(out))
        self.assertIn("  - Evidence: a.md (not in git)", out)

    def test_an_empty_register_says_so_between_the_notices(self):
        code, out = self.markdown([])
        self.assertEqual(code, 0, out)
        self.assertEqual(out[0], NOTICE)
        self.assertTrue(out[2].startswith("Date: "), out)
        self.assertEqual(out[5:], ["", NO_CONTROLS, "", NOTICE])
        self.assertEqual(self.csv([]), (0, [[NOTICE], HEADER, [NO_CONTROLS], [NOTICE]]))

    def test_nothing_to_do_says_nothing_listed(self):
        code, out = self.markdown([control("AC-5")])
        start = out.index("## What you have to do")
        self.assertEqual(out[start + 1:start + 4], ["", "Nothing listed.", ""])

    def test_each_status_heading_reads_its_meaning_and_count_in_order(self):
        entries = [control(status + "-1", status=status, setup="Turn it on.") for status in CONTROLS.STATUSES]
        entries.append(control("core-2"))
        code, out = self.markdown(entries)
        self.assertEqual(code, 0, out)
        want = ["### {}: {} ({})".format(s, CONTROLS.MEANINGS[s], 2 if s == "core" else 1)
                for s in CONTROLS.STATUSES]
        self.assertEqual([line for line in out if line.startswith("### ")], want)
        self.assertIn("### configured: Met once a customer does what setup says (1)", out)

    def test_an_empty_status_group_is_left_out(self):
        code, out = self.markdown([control("AC-5"), control("AU-9", status="na")])
        self.assertEqual([line for line in out if line.startswith("### ")],
                         ["### core: Met as shipped (1)", "### na: Doesn't apply to the factory (1)"])

    def test_the_meanings_match_the_docs_status_table(self):
        text = (ROOT / "docs" / "controls.md").read_text(encoding="utf-8")
        table = text.split("## The statuses", 1)[1].split("\n## ", 1)[0]
        found = {}
        for line in table.splitlines():
            cells = [c.strip().replace("`", "") for c in line.strip().strip("|").split("|")]
            if len(cells) == 2 and cells[0] in CONTROLS.STATUSES:
                found[cells[0]] = cells[1]
        self.assertEqual(found, CONTROLS.MEANINGS)

    def test_an_entry_lists_its_summary_setup_and_each_evidence_path(self):
        entries = [control("AC-5", status="configured", setup="Turn\n it   on.", evidence=("a.md", "b.md"))]
        code, out = self.markdown(entries)
        self.assertEqual(block(out, "- AC-5 Name of AC-5"),
                         ["- AC-5 Name of AC-5", "  - Summary: What AC-5 does.", "  - Setup: Turn it on.",
                          "  - Evidence: a.md (not in git)", "  - Evidence: b.md (not in git)"])
        self.assertIn("- {} AC-5 Name of AC-5: Turn it on.".format(NIST), out)

    def test_hostile_text_in_markdown_stays_on_its_summary_line(self):
        code, out = self.markdown([control("AC-5", summary=HOSTILE), control("AU-9", evidence=("b.md",))])
        self.assertEqual(code, 0, out)
        self.assertEqual([line for line in out if line.startswith("#")],
                         ["## What you have to do", "## " + NIST, "### core: Met as shipped (2)"])
        self.assertEqual([i for i, line in enumerate(out) if line == NOTICE], [0, len(out) - 1])
        self.assertIn("  - Summary: " + " ".join(HOSTILE.split()), out)

    def test_hostile_text_in_csv_stays_in_its_summary_cell(self):
        code, rows = self.csv([control("AC-5", summary=HOSTILE), control("AU-9", evidence=("b.md",))])
        self.assertEqual(code, 0, rows)
        self.assertEqual(len(rows), 5, rows)
        self.assertEqual([len(row) for row in rows[1:4]], [7, 7, 7])
        self.assertEqual(rows[2][4], "'" + " ".join(HOSTILE.split()))
        self.assertEqual(rows[-1], [NOTICE])

    def test_a_clean_neighbour_comes_out_as_it_does_alone(self):
        clean = control("AU-9", evidence=("b.md",))
        _, alone = self.markdown([clean])
        _, beside = self.markdown([control("AC-5", summary=HOSTILE), clean])
        self.assertEqual(block(beside, "- AU-9 Name of AU-9"), block(alone, "- AU-9 Name of AU-9"))
        _, rows_alone = self.csv([clean])
        _, rows_beside = self.csv([control("AC-5", summary=HOSTILE), clean])
        self.assertEqual(rows_beside[3], rows_alone[2])

    def test_a_csv_cell_that_starts_like_a_formula_gets_a_quote(self):
        names = ("=SUM(A1)", "+1", "-1", "@cmd", " \n=after space", "a=b")
        code, rows = self.csv([control("C{}".format(i), name=name) for i, name in enumerate(names)])
        self.assertEqual(code, 0, rows)
        self.assertEqual([row[2] for row in rows[2:-1]],
                         ["'=SUM(A1)", "'+1", "'-1", "'@cmd", "'=after space", "a=b"])

    def test_csv_joins_evidence_and_leaves_setup_empty_without_one(self):
        code, rows = self.csv([control("AC-5", evidence=("a.md", "b.md"))])
        self.assertEqual(rows[2], [NIST, "AC-5", "Name of AC-5", "core", "What AC-5 does.", "", "a.md; b.md"])

    def test_evidence_shows_its_last_commit_date_or_not_in_git(self):
        repo = Path(self.tmp.name) / "repo"
        repo.mkdir()
        (repo / "a.md").write_text("x\n", encoding="utf-8")
        (repo / "docs").mkdir()
        (repo / "docs" / "x.md").write_text("x\n", encoding="utf-8")
        (repo / "controls.json").write_text(json.dumps([control("AC-5", evidence=("a.md", "docs/", "b.md"))]), encoding="utf-8")
        env = dict(clean_env(), GIT_COMMITTER_DATE="2026-01-02T12:00:00+0000",
                   GIT_AUTHOR_DATE="2026-01-02T12:00:00+0000")
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "base"]):
            subprocess.run(["git"] + identity + args, cwd=repo, env=env, check=True, capture_output=True)
        (repo / "b.md").write_text("x\n", encoding="utf-8")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, env=env, capture_output=True,
                              text=True, encoding="utf-8").stdout.strip()
        code, out = run("report", "--file", str(repo / "controls.json"), cwd=repo,
                        GIT_CEILING_DIRECTORIES=self.ceiling)
        self.assertEqual(code, 0, out)
        self.assertEqual(out[4], "Commit: " + head)
        self.assertIn("  - Evidence: a.md (2026-01-02)", out)
        self.assertIn("  - Evidence: docs/ (2026-01-02)", out)
        self.assertIn("  - Evidence: b.md (not in git)", out)

    def test_a_failing_register_prints_the_notice_then_what_check_prints(self):
        cases = {"bad entries": [control("AC-5", evidence=("gone.md",)), control("AU-9", status="partial")],
                 "not json": "{not json", "not a list": "{}"}
        for label, entries in cases.items():
            path = self.write(entries, name="fixture.json")
            _, checked = run("check", "--file", str(path))
            self.assertTrue(checked)
            for fmt in ("markdown", "csv"):
                with self.subTest(register=label, format=fmt):
                    out_path = self.dir / "report.out"
                    self.assertEqual(self.run_report(path, "--format", fmt), (1, [NOTICE] + checked))
                    self.assertEqual(self.run_report(path, "--format", fmt, "--out", str(out_path)),
                                     (1, [NOTICE] + checked))
                    self.assertFalse(out_path.exists())

    def test_a_missing_register_prints_the_notice_and_no_controls_json(self):
        out_path = self.dir / "report.md"
        missing = self.dir / "controls.json"
        self.assertEqual(self.run_report(missing), (1, [NOTICE, "no controls.json"]))
        self.assertEqual(self.run_report(missing, "--out", str(out_path)), (1, [NOTICE, "no controls.json"]))
        self.assertFalse(out_path.exists())

    def test_a_projects_register_lists_only_its_own_and_out_changes_nothing_else(self):
        repo = Path(self.tmp.name) / "project"
        repo.mkdir()
        (repo / "policy.md").write_text("x\n", encoding="utf-8")
        (repo / "controls.json").write_text(json.dumps([control("CC6.1", framework="SOC 2",
                                                                evidence=("policy.md",))]), encoding="utf-8")
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "base"]):
            subprocess.run(["git"] + identity + args, cwd=repo, env=clean_env(), check=True, capture_output=True)

        def snapshot():
            return {str(p.relative_to(repo)): p.read_bytes() for p in repo.rglob("*") if p.is_file()}

        before = snapshot()
        register = str(repo / "controls.json")
        code, printed = run_raw("report", "--file", register, cwd=ROOT)
        self.assertEqual(code, 0, printed)
        out = printed.splitlines()
        self.assertIn("- CC6.1 Name of CC6.1", out)
        self.assertEqual([line for line in out if line.startswith("## ")], ["## What you have to do", "## SOC 2"])
        for ident in SHIPPED:
            self.assertFalse([line for line in out if ident in line], ident)
        for fmt, name in (("markdown", "report.md"), ("csv", "report.csv")):
            with self.subTest(format=fmt):
                out_path = repo / name
                self.assertEqual(run("report", "--file", register, "--format", fmt, "--out", str(out_path),
                                     cwd=ROOT), (0, [str(out_path)]))
                written = out_path.read_text(encoding="utf-8")
                self.assertEqual(written, run_raw("report", "--file", register, "--format", fmt, cwd=ROOT)[1])
                if fmt == "csv":
                    rows = rows_of(written)
                    self.assertEqual((rows[0], rows[-1], [row[1] for row in rows[2:-1]]),
                                     ([NOTICE], [NOTICE], ["CC6.1"]))
                out_path.unlink()
        self.assertEqual(snapshot(), before)


if __name__ == "__main__":
    unittest.main()
