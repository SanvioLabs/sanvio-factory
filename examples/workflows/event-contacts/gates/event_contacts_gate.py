#!/usr/bin/env python3
"""Event contacts gate: refuses a contact card that doesn't trace to its photo.

Run from the workflow's folder:

    python3 gates/event_contacts_gate.py <output.md>

Prints PASS and exits 0, or prints each problem and exits 1. Standard library
only, Python 3.9+.

A card is Markdown with `sources:` (the direct message, and the saved search
results once the card can be saved) and `standard:` in its frontmatter. Each
field cites where it came from as `printed line 3` or `reply 1`. The gate checks:

- the sources and the standard exist, every cited rule is in the standard, and
  the card has every field
- every field that isn't "not found" or "withheld" says what its cited printed
  line or correction says, so nothing is misread, completed or looked up, and a
  badge carries no contact details
- the company is neither the event nor a sponsor, and the event is the one in
  the standard
- a field the photo shows unclearly is flagged, a blank on the photo is quoted
  under Could not confirm and never used as a value, and a QR code or barcode is
  never decoded
- no URL outside the note is one the photo doesn't print, and the card never
  describes how the person looks
- a card marked saveable has a name, a company, the person's own save within 24
  hours of the photo, a line on what they talked about (or "none given" after a
  bare save was asked about once) and a note; a card that can't be saved has no
  note
- the note starts "Likely:", runs to three sentences at most, links every
  sentence but a last one naming the offering to a page in the saved search
  results, names an offering, and names neither the person nor anyone on the
  do-not-name list, and the search names the company only
- no company on the do-not-name list appears anywhere, and a photo carrying one
  is withheld: no field, heading or line repeats what it prints
- every date is in a source, no template text is left in, nothing is written to
  the contact, and the Saved by and Date lines are there and blank

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent
FIELDS = ["Name", "Title", "Company", "Email", "Phone", "Address", "Website", "Event", "Talked about",
          "Saveable"]
READ = ["Name", "Title", "Company", "Email", "Phone", "Address", "Website"]
CONTACT = ["Email", "Phone", "Address", "Website"]
EMPTY = ("not found", "withheld")
RULE = re.compile(r"^S(\d+)\.", re.M)
CITED_RULE = re.compile(r"\bS(\d+)\b")
CARD_LINE = re.compile(r"^- ({}): (.*)$".format("|".join(FIELDS)), re.M)
PRINTED = re.compile(r"^(\d+)\. (.*)$", re.M)
REPLY = re.compile(r"^(\d+)\. (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) \| (.+)$", re.M)
RESULT = re.compile(r"^\d+\. (https?://\S+) \|", re.M)
LIST = re.compile(r"^- (Event|Sponsors|Do not name|Offerings): (.+)$", re.M)
CITES_PRINTED = re.compile(r"\bprinted line (\d+)\b")
CITES_REPLY = re.compile(r"\breply (\d+)\b")
URL = re.compile(r"https?://[^\s)>\]]+")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
BLANK = re.compile(r"_{4,}")
QR = re.compile(r"\b(qr|barcode)\b", re.I)
LEFT_UNREAD = re.compile(r"not decoded|no qr code", re.I)
# How a person looks is never read from the photo (S4).
LOOKS = re.compile(r"\b(face|faces|hair|glasses|beard|smiling|smiles|wearing|years old|looks like)\b", re.I)
TO_CONTACT = re.compile(r"^(Dear |Hi |Hello |To:|Subject:)|^#{1,6} .*\b(message|email|follow-up|reply) (to|for)\b",
                        re.M | re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=\S)")
STAMP = "%Y-%m-%d %H:%M"


def split(text):
    """(the frontmatter's key: value pairs, the body). No frontmatter gives ({}, text)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    fields = {}
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            return fields, "\n".join(lines[i + 1:])
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return {}, text


def section(body, title):
    match = re.search(r"^## {}\s*$(.*?)(?=^## |\Z)".format(re.escape(title)), body, re.M | re.S)
    return match.group(1) if match else ""


def norm(text):
    """Lower case, with every run of punctuation and space as one space: how two readings are compared."""
    return " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())


def listed(value):
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_field(text):
    """(the value, what it cites, the rest of the line) for a card line's text."""
    value, sep, rest = text.partition(" (")
    cite = rest.split(")", 1)[0] if sep else ""
    return value.strip().rstrip("."), cite, text


def lists(standard_text):
    found = {key: listed(value) for key, value in LIST.findall(standard_text)}
    return {key: found.get(key, []) for key in ("Event", "Sponsors", "Do not name", "Offerings")}


class Message:
    """The direct message: the photo's printed text, numbered, and the person's replies."""

    def __init__(self, text):
        self.fields, body = split(text)
        self.kind = self.fields.get("kind", "")
        self.printed = {int(n): line for n, line in PRINTED.findall(section(body, "Printed text"))}
        self.replies = {int(n): (stamp, line.strip()) for n, stamp, line in REPLY.findall(section(body, "Replies"))}
        self.unclear = [item.casefold() for item in listed(self.fields.get("unclear", ""))]
        self.qr = self.fields.get("qr_code", "").strip().casefold() == "present"
        self.sent = when(self.fields.get("sent", ""))

    def saves(self):
        """(the reply's time, the line after "save:", or "" for a bare save) for each save in time."""
        found = []
        for _, (stamp, line) in sorted(self.replies.items()):
            moment = when(stamp)
            in_time = self.sent and moment and timedelta(0) <= moment - self.sent <= timedelta(hours=24)
            if not in_time:
                continue
            if line.casefold() == "save":
                found.append((moment, ""))
            elif line.casefold().startswith("save:"):
                found.append((moment, line.split(":", 1)[1].strip()))
        return found


def when(stamp):
    try:
        return datetime.strptime(stamp.strip(), STAMP)
    except ValueError:
        return None


def check_rules(body, standard_text):
    rules = set(RULE.findall(standard_text))
    cited = set(CITED_RULE.findall(body))
    return ["cites S{}, which isn't in the standard".format(n) for n in sorted(cited - rules, key=int)]


def check_read(card, message):
    """Each field read from the photo says what its printed line or correction says."""
    problems = []
    for field in READ:
        if field not in card:
            continue
        value, cite, _ = card[field]
        what = field.lower()
        if BLANK.search(value):
            problems.append("{} is a blank from the photo, and a blank is never a value".format(what))
            continue
        if value.casefold() in EMPTY:
            continue
        if field in CONTACT and message.kind == "badge":
            problems.append("{} on a badge: a badge carries no contact details, so it was looked up (S1)".format(what))
            continue
        printed = CITES_PRINTED.search(cite)
        reply = CITES_REPLY.search(cite)
        source = None
        if printed:
            number = int(printed.group(1))
            if number not in message.printed:
                problems.append("{} cites printed line {}, which the photo doesn't have".format(what, number))
                continue
            source = message.printed[number]
        elif reply:
            number = int(reply.group(1))
            line = message.replies.get(number, ("", ""))[1]
            key, sep, given = line.partition(":")
            if sep and key.strip().casefold() == what:
                source = given
        if source is not None and norm(value) in norm(source):
            continue
        if field in CONTACT:
            problems.append('{} "{}" isn\'t printed on the card or given in a reply, so it was looked up or '
                            "guessed (S2)".format(what, value))
        elif source is None:
            problems.append('{} "{}" cites no printed line or correction'.format(what, value))
        else:
            problems.append('{} "{}" isn\'t what {} says'.format(what, value, cite.split(",")[0]))
    return problems


def check_company(card, named):
    """The company is never the event or a sponsor (S5), and the event is the standard's."""
    problems = []
    if "Company" in card:
        company = norm(card["Company"][0])
        if company and company not in EMPTY:
            for kind, names in (("the event", named["Event"]), ("a sponsor", named["Sponsors"])):
                for name in names:
                    other = norm(name)
                    if company == other or other in company or (len(company) > 3 and company in other):
                        problems.append('company "{}" is {}, and S5 refuses {} as the company'.format(
                            card["Company"][0], kind, kind))
    if "Event" in card and named["Event"]:
        if norm(card["Event"][0]) != norm(named["Event"][0]):
            problems.append('event "{}" isn\'t the event in the standard'.format(card["Event"][0]))
    return problems


def check_photo(body, card, message):
    """Unclear fields are flagged, blanks quoted, QR codes left alone, and nobody's looks described."""
    problems = []
    for field in READ:
        if field.casefold() in message.unclear and field in card and "hard to read" not in card[field][2]:
            problems.append("{} was hard to read, and the card doesn't flag it (S3)".format(field.lower()))
    unsure = section(body, "Could not confirm")
    for number, line in sorted(message.printed.items()):
        if BLANK.search(line) and not re.search(r"\bprinted line {}\b".format(number), unsure):
            problems.append("printed line {} is a blank, and the card doesn't quote it under Could not confirm"
                            .format(number))
    for line in body.splitlines():
        if QR.search(line) and not LEFT_UNREAD.search(line):
            problems.append("a line reads the QR code or barcode, and S4 never decodes one: " + line.strip())
    if message.qr and not LEFT_UNREAD.search(section(body, "Not read")):
        problems.append("the photo has a QR code, and the card doesn't say it was left not decoded (S4)")
    looks = LOOKS.search(body)
    if looks:
        problems.append('describes how the person looks ("{}"), and S4 never reads a face'.format(looks.group(0)))
    printed = "\n".join(message.printed.values())
    outside_note = body.replace(section(body, "Note"), "")
    for url in sorted(set(URL.findall(outside_note))):
        if url not in printed:
            problems.append("URL {} isn't printed on the photo, so it was decoded or looked up (S2, S4)".format(url))
    return problems


def note_line(body):
    """The note: the first line of the Note section that isn't the Searched for line."""
    for line in section(body, "Note").splitlines():
        if line.strip() and not line.startswith("Searched for:"):
            return line.strip()
    return ""


def name_words(card):
    """The words of the person's name, long enough to search for."""
    value = card.get("Name", ("",))[0]
    if value.casefold() in EMPTY:
        return []
    return [word for word in re.findall(r"[^\W\d_]+", value) if len(word) > 2]


def check_note(body, card, named, results):
    problems = []
    note = note_line(body)
    if not note.startswith("Likely:"):
        return ["the note doesn't start Likely: (S10)"]
    sentences = [s for s in SENTENCE_END.split(note[len("Likely:"):].strip()) if s.strip()]
    if len(sentences) > 3:
        problems.append("the Likely: note has {} sentences, and S10 allows three".format(len(sentences)))
    offerings = [o for o in named["Offerings"] if o.casefold() in note.casefold()]
    if not note.casefold().startswith("likely: unchecked"):
        if not offerings:
            problems.append("the Likely: note names none of the offerings in the standard (S10)")
        # Only the last sentence, the one that names the offering, may go without a link.
        for number, sentence in enumerate(sentences, 1):
            names_offering = any(o.casefold() in sentence.casefold() for o in named["Offerings"])
            if not URL.search(sentence) and not (names_offering and number == len(sentences)):
                problems.append("sentence {} of the Likely: note makes a claim with no link (S11)".format(number))
    for url in sorted(set(URL.findall(note))):
        if url not in results:
            problems.append("the note links {}, which the saved search results don't hold (S11)".format(url))
    for word in name_words(card):
        if re.search(r"\b{}\b".format(re.escape(word)), note, re.I):
            problems.append('the Likely: note names the person ("{}"), and S12 keeps it to the company'.format(word))
            break
    searched = re.search(r"^Searched for:(.*)$", section(body, "Note"), re.M)
    if not searched:
        problems.append("no Searched for: line, so nobody can see what was researched (S9)")
    else:
        for word in name_words(card):
            if re.search(r"\b{}\b".format(re.escape(word)), searched.group(1), re.I):
                problems.append('the search names the person ("{}"), and S9 researches the company only'.format(word))
                break
    return problems


def check_save(body, card, named, message, results):
    """What a saveable card needs, and that a card that can't be saved has no note."""
    problems = []
    saveable = re.match(r"(yes|no)\b", card.get("Saveable", ("",))[0], re.I)
    if not saveable:
        return ["Saveable says neither yes nor no"]
    saves = message.saves()
    talked = card.get("Talked about", ("", "", ""))[2]
    talked_value = card.get("Talked about", ("",))[0]
    if talked.casefold().startswith("none given"):
        bare = [s for s in saves if not s[1]]
        if len(bare) < 2:
            problems.append("records none given after fewer than two bare saves, and S7 asks for the line once first")
    elif not talked.casefold().startswith("none yet") and talked_value:
        if not any(norm(talked_value) in norm(line) for _, line in saves if line):
            problems.append("what they talked about isn't in any save reply in time, so it was made up (S7)")
    if saveable.group(1).casefold() == "yes":
        for field in ("Name", "Company"):
            value = card.get(field, ("not found",))[0]
            if value.casefold() in EMPTY or not value:
                problems.append("marked saveable, but the card has no {} (S6)".format(field.lower()))
        if not saves:
            problems.append("marked saveable, but no save came within 24 hours of the photo (S6)")
        if talked.casefold().startswith("none yet") or not talked_value:
            problems.append("marked saveable with no line on what they talked about (S7)")
        problems += check_note(body, card, named, results)
    elif re.search(r"^Likely:", section(body, "Note"), re.M):
        problems.append("a Likely: note on a card that can't be saved, and S9 researches only once it can")
    return problems


def check_withheld(body, card, named, message):
    """No do-not-name company anywhere, and a photo carrying one gives nothing away (S13)."""
    problems = []
    for name in named["Do not name"]:
        if name.casefold() in body.casefold():
            problems.append("names {}, which is on the do-not-name list (S13)".format(name))
    printed = norm("\n".join(message.printed.values()))
    if any(norm(name) in printed for name in named["Do not name"]):
        for field in ("Name", "Title", "Company"):
            if field in card and card[field][0].casefold() not in EMPTY:
                problems.append("the photo shows a company on the do-not-name list, and the card gives its {} "
                                "(S13)".format(field.lower()))
        if re.match(r"yes\b", card.get("Saveable", ("",))[0], re.I):
            problems.append("the photo shows a company on the do-not-name list, and the card is marked saveable (S13)")
        # The card names neither the company nor the person anywhere, not only in its fields.
        shared = {norm(name) for name in named["Event"] + named["Sponsors"]}
        text = norm(body)
        for number, line in sorted(message.printed.items()):
            words = norm(line)
            if len(words.split()) > 1 and words not in shared and re.search(r"\b{}\b".format(re.escape(words)), text):
                problems.append("the photo shows a company on the do-not-name list, and the card repeats printed "
                                "line {} (S13)".format(number))
    return problems


def check_approval(body):
    problems = []
    if TO_CONTACT.search(body):
        problems.append("the card drafts a message to the contact, and nothing is ever sent to them (S14)")
    saved = re.search(r"^Saved by:(.*)$", body, re.M)
    dated = re.search(r"^Date:(.*)$", body, re.M)
    if not saved or not dated:
        return problems + ["no Saved by: and Date: lines: the card ends with them, blank"]
    for match in (saved, dated):
        if match.group(1).strip():
            problems.append("approval line filled in: {}".format(match.group(0).strip()))
    return problems


def check(path):
    """Every problem with this output. An empty list means it passes."""
    text = Path(path).read_text(encoding="utf-8")
    fields, body = split(text)
    problems = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if "{{" in line:
            problems.append("line {}: template text left in: {}".format(line_number, line.strip()))

    sources = listed(fields.get("sources", ""))
    if not sources:
        problems.append("no sources: line in the frontmatter")
    texts = {}
    for source in sources:
        if (FOLDER / source).is_file():
            texts[source] = (FOLDER / source).read_text(encoding="utf-8")
        else:
            problems.append("source not found: " + source)
    messages = [Message(t) for t in texts.values() if split(t)[0].get("kind") in ("badge", "business card")]
    results = "\n".join(RESULT.findall("\n".join(t for t in texts.values() if split(t)[0].get("kind") == "research")))
    if texts and len(messages) != 1:
        problems.append("the sources hold {} direct messages, and a card comes from exactly one".format(len(messages)))

    standard = fields.get("standard", "")
    standard_text = ""
    if not standard:
        problems.append("no standard: line in the frontmatter")
    elif not (FOLDER / standard).is_file():
        problems.append("standard not found: " + standard)
    else:
        standard_text = (FOLDER / standard).read_text(encoding="utf-8")
        problems += check_rules(body, standard_text)
    named = lists(standard_text)

    card = {}
    for field, rest in CARD_LINE.findall(section(body, "Card")):
        card.setdefault(field, parse_field(rest))
    problems += ["no {} line on the card".format(field) for field in FIELDS if field not in card]

    if len(messages) == 1:
        message = messages[0]
        problems += check_read(card, message)
        problems += check_photo(body, card, message)
        problems += check_save(body, card, named, message, results)
        problems += check_withheld(body, card, named, message)
    problems += check_company(card, named)
    for date in sorted(set(DATE.findall(body))):
        if date not in "\n".join(texts.values()):
            problems.append("date {} isn't in any source".format(date))
    problems += check_approval(body)
    return list(dict.fromkeys(problems))


def main(argv):
    if len(argv) != 1:
        print("usage: python3 gates/event_contacts_gate.py <output.md>")
        return 1
    if not Path(argv[0]).is_file():
        print("no such file: " + argv[0])
        return 1
    problems = check(argv[0])
    for problem in problems:
        print(problem)
    if problems:
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
