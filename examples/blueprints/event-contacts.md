---
name: event-contacts
owner: Priya, events lead
trigger: Someone at an event sends the assistant a photo of a badge or a business card in a direct message
inputs: One photo of a badge or business card, the person's corrections and talking point, public web research on the company
inputs_live: A chat direct message with the assistant, a web search tool
frequency: 10 to 40 contacts a day per person during an event, none otherwise
rules: Brindle Lane Consulting's event contact rules, with the event's sponsor list, the do-not-name list and the team's offerings, in the team's shared folder
standard_status: written
output: A contact card in the person's direct message, then one row in the team's event contacts sheet with a talking point and a sourced "Likely:" note
done: The row is saved with name, company, any contact details printed on a card, the "Likely:" note and one line from the person on what they talked about
does: Each person working the event
approves: The person who met them, by sending the photo and replying save after reading the card
receives: The team, through the shared event contacts sheet
went_wrong: The wrong person or company saved (a misread name, the event or a sponsor taken as the company), a "Likely:" note claiming something about the company that isn't true
never: A client or partner named in the sheet or a note, contact details looked up rather than printed, a QR code decoded or a face read, anything sent to the contact
today: Notes on a phone, or not at all
measure: Contacts saved the same day against each person's rough count of people they met
systems: A chat app, a shared spreadsheet, a web search tool
incumbent: none
restricted_data: none
outcome: build
gaps:
---

# Event contacts

Invented for this example. Brindle Lane Consulting is a made-up small
consultancy, and the Tidewater Logistics Expo, its sponsors (Copperleaf
Freight, Bramblewood Analytics and Northfield Pallet Group), the team's clients
(Hartwell Grocers and Pinecrest Home Goods), and everyone the team met there
(Imani Okonjo of Saltmarsh Cold Storage, Marcus Feld of Quayside Pallet Co,
Lena Haugen, Dmitri Sokol, Theo Marchetti of Orchard Gate Packaging and
Ada Brennan of Wrenfield Tooling) are made up too.

It's a generalized copy of a workflow Sanvio Labs runs at events, with its own
systems and lists swapped for placeholders: a chat app, a shared spreadsheet, a
web search tool, an invented sponsor list, an invented do-not-name list and an
invented set of offerings.

## The data

A badge or a business card is business contact data: a name, a title, a
company, and on a card, the email, phone, address and website the person chose
to print. That's what the workflow reads. The photo can carry two more things
it never touches: a face, which would be biometric data, and the phone's
location in the photo's metadata, which would be precise location. The team's
own wiring strips the location metadata before the agent sees the photo and
keeps nothing from the photo after the turn, and the agent reads printed text
only. So restricted_data is none.

## The last real time

Priya, in her own words:

"Second morning at the Tidewater Logistics Expo. I met Imani Okonjo at the
Saltmarsh Cold Storage stand, took a photo of her card and sent it to the
assistant in a direct message. It came back with the card filled in: her name,
her title, the company, the email, the phone, the Ferry Road address in
Port Wexley and the website, each one with the line on the card it came from. I
checked it against the card in my hand, and replied save with one line on what
we talked about: they book dock slots by phone and a whiteboard. Then it looked
the company up, only the company, and added a Likely: note with a link for each
thing it said, and the row went into the team's sheet. The whole thing took
less time than finding a pen."

## The time it went sideways

"Marcus Feld's badge. The top of it says TIDEWATER LOGISTICS EXPO in huge
letters, and the bottom has the gold sponsor's band, COPPERLEAF FREIGHT, bigger
than anything else. His actual company, Quayside Pallet Co, is in small type in
the middle. The first version saved him as Copperleaf Freight, and the Likely:
note was all about a freight company he doesn't work for. Somebody on the team
nearly pitched him on the wrong business. Now the rules say the company can't be
the event or anyone on the sponsor list, and the card asks for the company
instead of picking the biggest name on the badge.

The other one I remember was a misread name: Lena Haugen came through as
Lena Hagen, so when I searched the sheet for her later, she wasn't there. That's why
every field says which printed line it came from, and anything hard to read gets
flagged before I save."
