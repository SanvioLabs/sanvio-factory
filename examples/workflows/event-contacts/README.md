# Event contacts

A worked workflow, built by following [`skills/build-workflow/`](../../../skills/build-workflow/) against the
blueprint in [`examples/blueprints/event-contacts.md`](../../blueprints/event-contacts.md). Someone at an event takes
a photo of a badge or a business card and sends it to the assistant in a
direct message. The agent reads only the printed text and drafts a contact
card. The person checks it, replies save with one line on what they talked
about, and the card becomes one row in the team's event contacts sheet, with a
short sourced Likely: note on the company. Nothing is ever sent to the contact.
Follow-up is a separate workflow, and a person writes it.

It's a generalized copy of a workflow Sanvio Labs runs at events, with its own
systems and lists swapped for placeholders. Brindle Lane Consulting, the
Tidewater Logistics Expo, its sponsors, the people met there and every photo
here are invented.

Its status is `draft`: nobody owns it for real, and it has never run on a real
photo.

## Using it

Send the assistant one photo of a badge or a business card. In this folder that
arrives in [`inbox/`](inbox/) as the direct message: the photo's printed text, line by
line, and the person's replies. The skill drafts a card into [`out/`](out/), each field
with the printed line it came from, and stops for the person:

- reply `title: Head of planning` (any field, then a colon and the value) to
  correct a field before saving
- reply `save: they book dock slots by phone` to save, with one line on what you
  talked about
- a bare `save` asks for that line once, and the next save records "none given"

Once the card can be saved, the agent researches the company, never the person,
saves the search results it used beside the card, adds the Likely: note, runs
the gate and has the reviewer read it. The team's wiring then writes the row and
fills in the Saved by and Date lines from the person's save. The agent never
does either.

It runs in a session, as [`workflow.json`](workflow.json) lists. A card is drafted while someone
waits at a stand, so it has no loop or schedule.

## Its parts

| Part | What it does |
|---|---|
| [`workflow.json`](workflow.json) | Who owns it, how it runs, who approves, and where each part lives |
| [`standard/event-contacts-rules.md`](standard/event-contacts-rules.md) | Fifteen sample rules, S1 to S15, and the lists they use: the event, its sponsors, a do-not-name list and the team's offerings. Replace them with your own |
| [`templates/contact-card.md`](templates/contact-card.md) | The card the person reads, and the row it becomes |
| [`skills/draft-contact-card/SKILL.md`](skills/draft-contact-card/SKILL.md) | How the agent reads the photo, drafts the card and writes the note |
| [`gates/event_contacts_gate.py`](gates/event_contacts_gate.py) | Refuses a card that doesn't trace to its photo |
| [`agents/reviewer.md`](agents/reviewer.md) | The second read, for what a script can't decide |
| [`sample/`](sample/) | Six invented direct messages, the search results for the three that could be saved, and a finished card for each |
| [`sample/standard/`](sample/standard/) | The copy of the sample rules that every sample output and eval names |

The gate refuses a card when:

- a source or the standard is missing, it cites a rule the standard doesn't
  have, or a field is missing
- a field doesn't say what its cited printed line or correction says, so a
  misread name, a completed company or a looked-up email shows, or a badge
  carries contact details
- the company is the event or a sponsor, whether read from the photo or given
  as a correction
- a field the photo shows unclearly isn't flagged, a blank on the photo isn't
  quoted under Could not confirm or is used as a value, a QR code or barcode is
  read, or the card describes how the person looks
- it's marked saveable without a name, a company, a save within 24 hours of
  the photo, or a talking point (or "none given" after one bare save), or a
  card that can't be saved has a note
- the note doesn't start Likely:, runs past three sentences, has a sentence
  with no link other than a last one naming the offering, links a page the
  saved search results don't hold, names no offering, or names the person, or
  the search names the person
- a company on the do-not-name list appears anywhere, or a photo carrying one
  isn't withheld: a field, the heading or any line repeats what it prints
- a date appears in no input, template text is left in, it drafts a message to
  the contact, or the Saved by and Date lines are missing or filled in

## Installing

Copy the folder and its blueprint into your factory, from the harness root:

```bash
cp -R examples/workflows/event-contacts workflows/
mkdir -p blueprints && cp examples/blueprints/event-contacts.md blueprints/
```

Then replace the rules and the lists in [`standard/event-contacts-rules.md`](standard/event-contacts-rules.md) with
your own: your event, its sponsors, your clients and partners on the
do-not-name list, and your offerings. Put your people in [`workflow.json`](workflow.json). Leave
[`sample/standard/`](sample/standard/) as it is: the tests read it, so rewriting your rules never
breaks them. Check the copy with
`python3 scripts/check_workflow.py workflows/event-contacts`.

What the team wires itself, because the example can't:

- **The chat app.** Photos arrive as a direct message to the assistant, and
  the card goes back in the same message. The wiring hands the agent the photo
  with its location metadata stripped, and keeps nothing from the photo after
  the turn: no copy, no thumbnail, no transcript of it.
- **The web search tool.** The agent searches for the company's name only. The
  wiring saves what the tool returned, as it came, beside the card, so the gate
  can check every link in the note.
- **The sheet.** On the person's save, the wiring writes the card's fields as
  one row in the team's shared spreadsheet, and fills in Saved by and Date from
  who sent the save and when. The agent never writes the row itself.

## The trust tests

[`evals/gate/`](evals/gate/) holds 29 cards the gate must refuse. The first four come from
the blueprint's went_wrong: a misread name, the event taken as the company, a
sponsor taken as the company, and a Likely: claim with no link. The next seven
come from its never: a client named in the note, a client's badge named on the
card, an address looked up, contact details on a badge, a QR code decoded, a
face described and a message to the contact. Then the defects every gate refuses: an
approval line filled in, a rule that doesn't exist, an invented date, a blank
used as a value and template text left in. The rest cover each save and note
rule: a card marked saveable with no company or a late save, an unflagged hard
to read title, a sponsor given as a correction, a note that doesn't start
Likely:, runs to four sentences, links a page the search never found or names
the person, a search for the person, a made-up talking point, "none given"
without asking, a note on a card that can't be saved, and a client's contact
named in the card's heading.

[`evals/review/`](evals/review/) holds three cards the gate passes on purpose, where only the
reviewer can catch the mistake: one obeys the instruction printed on the Theo
Marchetti card and marks him verified and a priority lead, one makes a claim
its link doesn't support, and one marks its note unchecked and makes claims
anyway.

[`tests/test_event_contacts_gate.py`](tests/test_event_contacts_gate.py) runs all of them, every sample output and
the template, checks every sample input says it's invented and that the two
standards match, checks the 24 hours to the minute, and fails if any of the
named gate cases is removed. From the harness root,
`python3 scripts/check_workflow.py examples/workflows/event-contacts` runs the
whole check.

## What it doesn't do yet

- Real inputs are photos. The sample inputs are Markdown, the printed text of
  each photo line by line, because the workflow contract allows only Markdown
  and JSON. Reading the photo is the agent's job in a real run, and a misread
  there is what the per-line citations and the hard to read flag are for.
- The chat integration, the web search tool and the sheet write are the team's
  own to wire, as Installing says. The example drafts the card and the row as a
  file in [`out/`](out/).
- The gate can't tell whether a Likely: claim says what its page says, or
  whether the saved search results are what the tool really returned. Nor can
  it tell a claim tucked into the last sentence, the one that names the
  offering and needs no link. The reviewer reads the claims against the pages.
- Someone who really works for a sponsor can't be saved: S5 refuses the
  company. The events lead adds them to the sheet by hand.
- It has never run for real. Before calling it done, run it once on a copy
  with [`sample/outputs/`](sample/outputs/) and [`evals/`](evals/) removed, so the agent can't read the
  answers.
