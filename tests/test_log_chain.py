"""Run with: python3 -m unittest discover -s tests"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import log_chain  # noqa: E402
from log_chain import link, verify  # noqa: E402 (needs scripts/ on the path first)

ENTRIES = [{"ts": "2026-11-0{}T09:00:00Z".format(n), "event": "skill", "name": "skill-{}".format(n)}
           for n in range(1, 6)]


def chained(entries, before=None):
    """Each entry as a raw line, linked to the line before it; before is the line ahead of the first."""
    out = []
    for entry in entries:
        out.append(json.dumps(link(out[-1] if out else before, entry)))
    return out


class Verify(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "me.jsonl"

    def verify(self, lines):
        self.path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        return verify(self.path)

    def test_an_intact_log_is_intact(self):
        self.assertEqual(self.verify(chained(ENTRIES)), "intact")

    def test_an_edited_line_breaks_the_line_after_it(self):
        lines = chained(ENTRIES)
        edited = json.loads(lines[2])
        edited["name"] = "something-else"
        lines[2] = json.dumps(edited)
        self.assertEqual(self.verify(lines), 4)

    def test_a_removed_line_breaks_the_line_that_moved_up(self):
        lines = chained(ENTRIES)
        del lines[2]
        self.assertEqual(self.verify(lines), 3)

    def test_an_inserted_line_with_a_valid_prev_breaks_the_line_after_it(self):
        lines = chained(ENTRIES)
        lines.insert(2, json.dumps(link(lines[1], {"ts": "2026-11-02T10:00:00Z", "event": "skill", "name": "x"})))
        self.assertEqual(self.verify(lines), 4)

    def test_an_inserted_line_without_prev_is_the_break(self):
        lines = chained(ENTRIES)
        lines.insert(2, json.dumps({"ts": "2026-11-02T10:00:00Z", "event": "skill", "name": "x"}))
        self.assertEqual(self.verify(lines), 3)

    def test_a_log_with_no_prev_is_unchained(self):
        self.assertEqual(self.verify([json.dumps(e) for e in ENTRIES]), "unchained")

    def test_a_log_with_its_first_lines_dropped_is_intact(self):
        self.assertEqual(self.verify(chained(ENTRIES)[2:]), "intact")

    def test_an_unchained_head_then_a_chained_tail_is_intact(self):
        head = [json.dumps(e) for e in ENTRIES[:2]]
        self.assertEqual(self.verify(head + chained(ENTRIES[2:], before=head[-1])), "intact")

    def test_an_empty_file_is_unchained(self):
        self.path.write_bytes(b"")
        self.assertEqual(verify(self.path), "unchained")

    def test_a_missing_file_is_unchained(self):
        self.assertEqual(verify(self.path.with_name("missing.jsonl")), "unchained")


class Link(unittest.TestCase):
    def test_the_first_line_has_an_empty_prev(self):
        self.assertEqual(link(None, ENTRIES[0])["prev"], "")
        self.assertEqual(link("", ENTRIES[0])["prev"], "")

    def test_prev_is_the_sha256_of_the_raw_line_without_its_newline(self):
        raw = json.dumps(ENTRIES[0])
        expected = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        self.assertEqual(link(raw, ENTRIES[1])["prev"], expected)
        self.assertEqual(link(raw + "\n", ENTRIES[1])["prev"], expected)

    def test_the_entry_passed_in_is_not_changed(self):
        entry = dict(ENTRIES[1])
        out = link(json.dumps(ENTRIES[0]), entry)
        self.assertEqual(entry, ENTRIES[1])
        self.assertNotIn("prev", entry)
        self.assertEqual(dict(out, prev=None), dict(ENTRIES[1], prev=None))


if __name__ == "__main__":
    unittest.main()


class Append(unittest.TestCase):
    def test_appended_lines_verify_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.jsonl"
            for entry in ENTRIES:
                log_chain.append(path, entry)
            self.assertEqual(verify(path), "intact")
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), len(ENTRIES))

    def test_it_links_to_an_unchained_log_s_last_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.jsonl"
            path.write_text(json.dumps(ENTRIES[0]) + "\n" + json.dumps(ENTRIES[1]) + "\n", encoding="utf-8")
            log_chain.append(path, ENTRIES[2])
            log_chain.append(path, ENTRIES[3])
            self.assertEqual(verify(path), "intact")
            last = json.loads(path.read_text(encoding="utf-8").splitlines()[2])
            self.assertEqual(last["prev"], hashlib.sha256(json.dumps(ENTRIES[1]).encode()).hexdigest())

    def test_parallel_writers_keep_the_chain(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.jsonl"
            code = ("import sys; sys.path.insert(0, {!r}); import log_chain\n"
                    "for n in range(40): log_chain.append({!r}, {{'n': n, 'w': sys.argv[1]}})").format(
                str(ROOT / "scripts"), str(path))
            procs = [subprocess.Popen([sys.executable, "-c", code, str(w)]) for w in range(6)]
            for proc in procs:
                self.assertEqual(proc.wait(timeout=60), 0)
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 240)
            self.assertEqual(verify(path), "intact")



class LineEndings(unittest.TestCase):
    """A log reads the same with \\n or \\r\\n line endings, as Windows can give it (#1052), and append writes \\n."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "me.jsonl"

    def test_a_log_with_crlf_endings_is_intact_and_an_edit_still_shows(self):
        lines = chained(ENTRIES)
        self.path.write_bytes(b"".join(line.encode() + b"\r\n" for line in lines))
        self.assertEqual(verify(self.path), "intact")
        edited = json.loads(lines[2])
        edited["name"] = "something-else"
        lines[2] = json.dumps(edited)
        self.path.write_bytes(b"".join(line.encode() + b"\r\n" for line in lines))
        self.assertEqual(verify(self.path), 4)

    def test_a_log_chained_with_the_r_in_its_hashes_is_intact(self):
        raw, previous = [], None
        for entry in ENTRIES:  # as Windows wrote it before #1052: each prev hashes the line with its \r
            line = json.dumps(dict(entry, prev=hashlib.sha256(previous).hexdigest() if previous else "")).encode()
            raw.append(line + b"\r\n")
            previous = line + b"\r"
        self.path.write_bytes(b"".join(raw))
        self.assertEqual(verify(self.path), "intact")

    def test_append_writes_lf_and_links_past_a_crlf_line(self):
        self.path.write_bytes(json.dumps(ENTRIES[0]).encode() + b"\r\n")
        log_chain.append(self.path, ENTRIES[1])
        data = self.path.read_bytes()
        self.assertTrue(data.endswith(b"}\n") and not data.endswith(b"\r\n"), data)
        self.assertEqual(json.loads(data.split(b"\n")[1])["prev"], log_chain.digest(json.dumps(ENTRIES[0])))
        self.assertEqual(verify(self.path), "intact")
