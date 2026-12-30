"""Jira Cloud for the loop's tracker (SPEC-014): the client every call to its REST API goes through, and the reader
that turns an issue's rich text into the Markdown the loop's agents read. loop.py's JiraTracker is the tracker itself.

Standard library only, as the rest of scripts/ is. Jira Cloud only (Q7). Sign-in is an Atlassian API token, read once
from what's piped in or typed, and held in memory. Never from the environment: another program running as the same
user can read a process's environment, even once the process has dropped it.

The client and the reader come from the jira extension of Sanvio Factory Extensions by Sanvio Labs, MIT:
https://github.com/SanvioLabs/sanvio-factory-extensions
From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""

import base64
import collections
import getpass
import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

# Where every call goes, with the site's cloud ID after it: the address Atlassian gives for a scoped API token, a
# service account's among them. No setting changes the host, so a clone can't send the token anywhere else; a test
# patches it to reach the fake.
BASE = "https://api.atlassian.com/ex/jira"
EMAIL, TOKEN = "JIRA_EMAIL", "JIRA_API_TOKEN"  # nosec B105 (the variables' names, not a token)
CLOUD_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PROJECT = re.compile(r"[A-Z][A-Z0-9_]{1,99}")
CALL_TIMEOUT = 60  # seconds a call may take
MAX_WAIT = 300  # the longest Retry-After waited out. A longer one fails the call, and the loop's next poll tries again
MOST_BYTES = 50_000_000  # the most of one answer that's read

Call = collections.namedtuple("Call", "method path")
# Every call the tracker can make (REQ-008). One not named here is refused before anything is sent, and the tests'
# fake serves these alone. There is no transition here, so the loop can't change an issue's status (REQ-004).
CALLS = {
    "myself": Call("GET", "myself"),
    "permissions": Call("GET", "mypermissions"),
    "search": Call("POST", "search/jql"),
    "issues": Call("POST", "issue/bulkfetch"),
    "issue": Call("GET", "issue/{key}"),
    "labels": Call("PUT", "issue/{key}"),
    "comment": Call("POST", "issue/{key}/comment"),
}


def settings_problem(settings):
    """None, or why a project's "jira" in the factory's loop.json can't be used."""
    said = settings if isinstance(settings, dict) else {}
    if not (isinstance(said.get("cloud_id"), str) and CLOUD_ID.fullmatch(said["cloud_id"])
            and isinstance(said.get("project"), str) and PROJECT.fullmatch(said["project"])):
        return ('"jira" needs the site\'s "cloud_id" and the "project" key in capitals, such as '
                '{"cloud_id": "11111111-2222-3333-4444-555555555555", "project": "SHOP"}')
    return None


def label_problem(label):
    """None, or why Jira can't hold label."""
    if not isinstance(label, str) or not label or re.search(r"\s", label):
        return "{!r} is empty or has a space, and a Jira label can't".format(label)[:200]
    return None


class JiraError(Exception):
    """A call that failed: its HTTP status, or why it never got one. Never the answer's body or a header, which can
    carry an issue's text or what the request sent."""

    def __init__(self, why, status=None):
        self.status = status
        super().__init__(why)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would follow a redirect with the Authorization header still on it. A redirect is a failed call."""

    def redirect_request(self, *args, **kwargs):
        return None


_kept = {}  # the sign-in, in memory alone
IN_ENVIRONMENT = "in environment"  # set in _kept when a token was found there, which is refused
TOKEN_ROOM = 8192  # the most read for a token: Atlassian's are a few hundred characters
TOKEN_WAIT = 120  # seconds to wait for one to be piped in: long enough for a person to unlock a keychain


def clear_environment():
    """Take the sign-in's names out of this process's environment, so nothing it starts is given them. The email is
    kept. A token there is dropped, and only that there was one is remembered, for sign_in_problem() to refuse."""
    email, token = os.environ.pop(EMAIL, None), os.environ.pop(TOKEN, None)
    if email and email.strip():
        _kept[EMAIL] = email.strip()
    if token is not None:
        _kept[IN_ENVIRONMENT] = True


def private_stdin():
    """What's piped to this process, as a file descriptor of its own, with stdin left empty, so nothing started
    afterwards can read a token off it. Nothing is read here. None at a terminal, or with no stdin."""
    try:
        if os.isatty(0):
            return None
        pipe = os.dup(0)  # no child inherits it
        empty = os.open(os.devnull, os.O_RDONLY)
    except OSError:
        return None
    os.dup2(empty, 0)
    os.close(empty)
    return pipe


def first_line(pipe):
    """The first line that comes down pipe within TOKEN_WAIT seconds, or all of it when it closes without one. Blank
    when neither happens in time: part of a line is no token. Read on a thread, since Windows can't wait on a pipe
    with a limit any other way; the thread closes the pipe, so it's never closed under a read."""
    said = []

    def read():
        text = b""
        try:
            while len(text) < TOKEN_ROOM and b"\n" not in text:
                more = os.read(pipe, TOKEN_ROOM - len(text))
                if not more:
                    break
                text += more
            said.append(text)
        except OSError:
            pass
        finally:
            os.close(pipe)
    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    reader.join(TOKEN_WAIT)
    return said[0].split(b"\n")[0].decode("utf-8-sig") if said else ""  # PowerShell can put a mark at the front


def read_token(pipe):
    """Keep the API token: the first line from pipe, a file descriptor, which is closed, or asked for with nothing
    shown when pipe is None and there's a terminal. One that's refused already, or has no email to go with it, is
    never read. Windows calls its empty device a terminal, so nothing is asked for there."""
    if _kept.get(IN_ENVIRONMENT) or not _kept.get(EMAIL):
        if pipe is not None:
            os.close(pipe)
        return
    said = ""
    try:
        if pipe is not None:
            said = first_line(pipe)
        elif os.name != "nt" and os.isatty(0):
            said = getpass.getpass("Jira API token (nothing shows): ")
    except (EOFError, OSError, UnicodeDecodeError):
        said = ""
    if said.strip():
        _kept[TOKEN] = said.strip()


def credentials():
    """(email, token), None for one there isn't."""
    return _kept.get(EMAIL), _kept.get(TOKEN)


def sign_in_problem():
    """Why there's no sign-in, or None. Never says any of the token."""
    if _kept.get(IN_ENVIRONMENT):
        return TOKEN + " is set in the environment, where other programs running as you can read it, so it isn't " \
            "used. Unset it and pipe the token in: HOW-IT-WORKS.md has the command"
    if not _kept.get(EMAIL):
        return EMAIL + " isn't set where this starts, so it can't sign in to Jira: HOW-IT-WORKS.md has the command"
    if not _kept.get(TOKEN):
        return "no Jira API token was piped in, so it can't sign in to Jira. If the command that prints it failed, " \
            "that looks the same: HOW-IT-WORKS.md has the command"
    return None


class Client:
    """Calls one Jira Cloud site's REST API. The token is held in memory and sent only in the Authorization header:
    never logged, written, or put in a URL, a command line or an error. sleep is time's, swapped in tests."""

    def __init__(self, cloud_id, email, token, sleep=time.sleep):
        self.cloud_id, self.sleep = cloud_id, sleep
        self._basic = base64.b64encode("{}:{}".format(email, token).encode("utf-8")).decode("ascii")
        self._opener = urllib.request.build_opener(_NoRedirect())

    def call(self, name, query=None, body=None, key=None):
        """The parsed JSON a call on CALLS answers with, or None for an empty answer."""
        call = CALLS.get(name)
        if call is None:
            raise JiraError("not a call the tracker makes")
        url = "{}/{}/rest/api/3/{}".format(BASE, self.cloud_id, call.path.replace("{key}", quote(key or "", safe="")))
        if query:
            url += "?" + urlencode(query)
        data = None if body is None else json.dumps(body).encode("utf-8")
        status, headers, raw = self._send(call.method, url, data)
        if status == 429:
            wait = headers.get("Retry-After") or ""
            if re.fullmatch(r"[0-9]{1,6}", wait) and int(wait) <= MAX_WAIT:
                self.sleep(int(wait))
                status, headers, raw = self._send(call.method, url, data)
        if status == 401:
            raise JiraError("HTTP 401: the API token was refused, has expired, or lacks a scope", 401)
        if not 200 <= status < 300:
            raise JiraError("HTTP {}".format(status), status)
        try:
            return json.loads(raw) if raw else None
        except (ValueError, RecursionError):
            raise JiraError("Jira's answer wasn't JSON the loop can read")

    def _send(self, method, url, data):
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Authorization", "Basic " + self._basic)
        request.add_header("Accept", "application/json")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            # BASE is a fixed https address, never a setting, so no scheme a caller chose is opened.
            with self._opener.open(request, timeout=CALL_TIMEOUT) as answer:  # nosec B310
                raw = answer.read(MOST_BYTES + 1)
                if len(raw) > MOST_BYTES:
                    raise JiraError("Jira's answer was too long to read")
                return answer.status, answer.headers, raw
        except urllib.error.HTTPError as err:
            with err:
                return err.code, err.headers, b""
        except (urllib.error.URLError, http.client.HTTPException, OSError):
            raise JiraError("couldn't reach Jira")


# Atlassian Document Format, what Jira keeps rich text in, to Markdown and back.

WHITE = (255, 255, 255)
INK = (0x17, 0x2b, 0x4d)  # the colour of text nobody has coloured
PANELS = {"info": "#deebff", "note": "#eae6ff", "success": "#e3fcef", "warning": "#fffae6", "error": "#ffebe6"}
LEAST_CONTRAST = 1.1  # text closer than this to what's behind it is hidden. Pale yellow (#fff0b3) on white is 1.14
DEEPEST = 40  # levels of nesting read. Jira's editor allows a handful
LANGUAGE = re.compile(r"[A-Za-z0-9+#.-]{1,30}")
# Characters a page shows nothing for that can carry words: zero-width, direction controls, tags, variation selectors.
# A joiner or a selector inside an emoji, and a soft hyphen, are ordinary text.
UNSEEN = re.compile("[\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f\U000e0100-\U000e01ef]")


def colour(value):
    """(r, g, b) of a colour as Jira writes one, #rrggbb, or None for one this can't read."""
    text = str(value or "").strip().lower()
    if text == "white":
        return WHITE
    found = re.fullmatch(r"#?([0-9a-f]{6}|[0-9a-f]{3})", text)
    if not found:
        return None
    digits = found.group(1) if len(found.group(1)) == 6 else "".join(d * 2 for d in found.group(1))
    return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))


def contrast(one, other):
    """How far apart two colours read, 1 for the same and 21 for black on white, as WCAG 2 measures it."""
    def light(rgb):
        parts = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    high, low = sorted((light(one), light(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def unseen(text):
    """Whether text holds a character that shows as nothing and can carry words, as UNSEEN lists."""
    return bool(UNSEEN.search(text or ""))


MEDIA = ("media", "mediaInline", "mediaSingle", "mediaGroup")
INLINE = {"text", "hardBreak", "mention", "emoji", "placeholder", "status", "date", "inlineCard", "mediaInline",
          "inlineExtension"}


class Reader:
    """A document to Markdown (REQ-011). Nothing is dropped without a word: what Markdown can't show, such as an
    attachment, a macro or a kind of content this reader doesn't know, leaves a line in brackets saying so, with any
    text it holds. hides is True when the document has text a person reading the issue's page wouldn't see: in a
    colour too close to what's behind it, in characters that show as nothing, or nested past DEEPEST (REQ-013)."""

    def __init__(self):
        self.hides = False

    def markdown(self, doc):
        if isinstance(doc, str):  # a plain text field
            self.hides = self.hides or unseen(doc)
            return doc.strip()
        if not isinstance(doc, dict):
            return ""
        if self.depth(doc) > DEEPEST:  # measured without recursion, so a hostile one can't end the loop
            self.hides = True
            return "[content nested too deeply to read: open the issue in Jira to see it]"
        text = self.blocks(self.content(doc), WHITE).strip("\n")
        self.hides = self.hides or unseen(text)
        return text

    @staticmethod
    def depth(doc):
        deepest, todo = 0, [(doc, 1)]
        while todo:
            node, level = todo.pop()
            deepest = max(deepest, level)
            if level <= DEEPEST:
                todo += [(child, level + 1) for child in Reader.content(node)]
        return deepest

    @staticmethod
    def content(node):
        held = node.get("content")
        return [n for n in held if isinstance(n, dict)] if isinstance(held, list) else []

    @staticmethod
    def kind(node):
        return node["type"] if isinstance(node.get("type"), str) else None

    @staticmethod
    def attrs(node):
        return node["attrs"] if isinstance(node.get("attrs"), dict) else {}

    @staticmethod
    def number(value, least=1):
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= least else least

    def blocks(self, nodes, backed):
        return "\n\n".join(text for text in (self.block(node, backed) for node in nodes) if text.strip())

    def block(self, node, backed):
        kind, attrs, inside = self.kind(node), self.attrs(node), self.content(node)
        if kind in ("paragraph", "caption"):
            return self.inline(inside, backed)
        if kind == "heading":
            return "#" * min(self.number(attrs.get("level")), 6) + " " + self.inline(inside, backed)
        if kind in ("bulletList", "orderedList", "taskList", "decisionList"):
            return self.items(kind, self.number(attrs.get("order"), 0), inside, backed)
        if kind == "codeBlock":
            code = "".join(str(n.get("text") or "") for n in inside)
            fence = "`" * max([3] + [len(run) + 1 for run in re.findall(r"`+", code)])
            language = str(attrs.get("language") or "")
            return "{}{}\n{}\n{}".format(fence, language if LANGUAGE.fullmatch(language) else "", code, fence)
        if kind in ("blockquote", "panel"):
            if kind == "panel":
                backed = colour(attrs.get("panelColor") or PANELS.get(str(attrs.get("panelType")), "white"))
            return "\n".join(("> " + line).rstrip() for line in self.blocks(inside, backed).split("\n"))
        if kind == "rule":
            return "---"
        if kind in ("expand", "nestedExpand"):
            title = " ".join(str(attrs.get("title") or "").split())
            return "\n\n".join(part for part in ("**{}** (collapsed on the page)".format(title or "Expand"),
                                                 self.blocks(inside, backed)) if part)
        if kind == "table":
            return self.table(inside)
        if kind in ("layoutSection", "layoutColumn"):
            return self.blocks(inside, backed)
        if kind in ("blockCard", "embedCard"):
            return self.card(attrs)
        if kind in ("mediaSingle", "mediaGroup") and inside:
            return self.blocks(inside, backed)
        if kind in INLINE:  # out of place, but its text is still the issue's
            return self.span(node, backed)
        held = self.blocks(inside, backed)
        return self.unshown(kind, attrs) + ("\n\n" + held if held else "")

    @staticmethod
    def unshown(kind, attrs=None):
        # An attachment's alt text isn't on the page, so it's left out rather than quoted.
        kind = kind if isinstance(kind, str) and re.fullmatch(r"[A-Za-z]{1,40}", kind) else "unknown"
        return "[{} not shown here: open the issue in Jira to see it]".format(
            "attachment" if kind in MEDIA else "Jira content ({})".format(kind))

    @staticmethod
    def card(attrs):
        url = str(attrs.get("url") or "")
        return "<{}>".format(url) if re.fullmatch(r"https?://[^\s<>]+", url) else Reader.unshown("link")

    def items(self, kind, first, nodes, backed):
        out = []
        for at, node in enumerate(nodes):
            if node.get("type") in ("taskList", "decisionList"):  # a nested one is a child of the list, not of an item
                out.append("  " + self.block(node, backed).replace("\n", "\n  "))
                continue
            done = (self.attrs(node)).get("state") == "DONE"
            mark = "{}. ".format(first + at) if kind == "orderedList" else \
                "- [{}] ".format("x" if done else " ") if kind == "taskList" else "- "
            inside = self.content(node)
            if node.get("type") in ("taskItem", "decisionItem"):
                text = self.inline(inside, backed)
            else:
                text = self.blocks(inside, backed)
                if all(n.get("type") in ("paragraph", "bulletList", "orderedList") for n in inside):
                    text = re.sub(r"\n{2,}", "\n", text)
            out.append(mark + text.replace("\n", "\n" + " " * (len(mark) if kind == "orderedList" else 2)))
        return "\n".join(out)

    def table(self, rows):
        out = []
        for row in rows:
            cells = []
            for cell in self.content(row):
                behind = self.attrs(cell).get("background")
                text = self.blocks(self.content(cell), colour(behind) if behind else WHITE)
                cells.append(re.sub(r"\n+", "<br>", text).replace("|", "\\|"))
            out.append("| " + " | ".join(cells) + " |")
            if len(out) == 1:
                out.append("|" + " --- |" * len(cells))
        return "\n".join(out)

    def inline(self, nodes, backed):
        return "".join(self.span(node, backed) for node in nodes)

    def span(self, node, backed):
        kind, attrs = self.kind(node), self.attrs(node)
        if kind == "text":
            return self.text(node, backed)
        if kind == "hardBreak":
            return "\n"
        if kind == "mention":
            return " ".join(str(attrs.get("text") or "").split())[:80]
        if kind == "emoji":  # the page draws it from its name, so words in its text aren't on the page
            text, name = str(attrs.get("text") or ""), str(attrs.get("shortName") or "")
            return text if re.fullmatch(r"[^\w\s]{1,12}", text) else \
                name if re.fullmatch(r":[\w+~-]{1,60}:", name) else "[emoji]"
        if kind == "placeholder":  # a template's hint, which the page shows only while it's edited
            return "[an unfilled placeholder]"
        if kind == "status":
            return "[{}]".format(" ".join(str(attrs.get("text") or "").split()))
        if kind == "date":
            try:
                return (datetime(1970, 1, 1, tzinfo=timezone.utc)
                        + timedelta(milliseconds=int(attrs.get("timestamp")))).strftime("%Y-%m-%d")
            except (TypeError, ValueError, OverflowError):
                return "[date]"
        if kind == "inlineCard":
            return self.card(attrs)
        return self.unshown(kind, attrs) + self.inline(self.content(node), backed)

    def text(self, node, backed):
        text = str(node.get("text") or "")
        held = node.get("marks")
        marks = {str(m.get("type")): self.attrs(m) for m in held if isinstance(m, dict)} \
            if isinstance(held, list) else {}
        body = text.strip()
        if not body:
            return text
        behind = colour(marks["backgroundColor"].get("color")) if "backgroundColor" in marks else backed
        ink = colour(marks["textColor"].get("color")) if "textColor" in marks else INK
        # A colour this can't read could be anything, so it counts as hidden.
        if ink is None or behind is None or contrast(ink, behind) < LEAST_CONTRAST:
            self.hides = True
        lead, tail = text[:len(text) - len(text.lstrip())], text[len(text.rstrip()):]
        if "code" in marks:
            body = "`` {} ``".format(body) if "`" in body else "`{}`".format(body)
        for mark, sign in (("strong", "**"), ("em", "*"), ("strike", "~~")):
            if mark in marks:
                body = sign + body + sign
        href = (marks.get("link") or {}).get("href")
        if href and not re.fullmatch(r"[^\s<>()]+(?:\([^\s<>()]*\)[^\s<>()]*)*", str(href)):
            self.hides = True  # the page shows a link's text and not where it goes, and this isn't an address
        elif href and href != body:
            body = "[{}]({})".format(body, href)
        return lead + body + tail


MARKDOWN_SPAN = re.compile(r"`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https?://[^\s)]+)\)|(https?://[^\s<>)]+)")
MOST_COMMENT = 30000  # characters of a comment sent; Jira refuses one that's too long, and the loop's are short


def _spans(line):
    """One line of the loop's Markdown as text nodes: code, bold and links keep their shape, all else is as written."""
    out, at = [], 0

    def add(text, mark=None):
        if text:  # Jira refuses an empty text node
            out.append(dict({"type": "text", "text": text}, **({"marks": [mark]} if mark else {})))
    for found in MARKDOWN_SPAN.finditer(line):
        add(line[at:found.start()])
        code, bold, words, href, url = found.groups()
        at = found.end()
        if code:
            add(code, {"type": "code"})
        elif bold:
            add(bold, {"type": "strong"})
        elif words:
            add(words, {"type": "link", "attrs": {"href": href}})
        else:
            kept = url.rstrip(".,;:!?'\"")
            at -= len(url) - len(kept)
            add(kept, {"type": "link", "attrs": {"href": kept}})
    add(line[at:])
    return out


def document(text):
    """A comment the loop wrote in Markdown, as the document Jira takes: paragraphs, bullet lists and code blocks."""
    text = text if len(text) <= MOST_COMMENT else text[:MOST_COMMENT] + "\n\n(Cut here to fit a Jira comment.)"
    out, lines, code = [], [], None

    def flush():
        spans = []
        for line in lines:
            spans += ([{"type": "hardBreak"}] if spans else []) + _spans(line)
        if spans:
            out.append({"type": "paragraph", "content": spans})
        lines.clear()

    def block(rows):
        body = "\n".join(rows)
        out.append(dict({"type": "codeBlock"}, **({"content": [{"type": "text", "text": body}]} if body else {})))
    for line in text.splitlines():
        if line.startswith("```"):
            if code is None:
                flush()
                code = []
            else:
                block(code)
                code = None
        elif code is not None:
            code.append(line)
        elif line.startswith("- ") and line[2:].strip():
            flush()
            if not (out and out[-1]["type"] == "bulletList"):
                out.append({"type": "bulletList", "content": []})
            out[-1]["content"].append({"type": "listItem", "content": [
                {"type": "paragraph", "content": _spans(line[2:].strip())}]})
        elif line.strip():
            lines.append(line.strip())
        else:
            flush()
    if code is not None:
        block(code)
    flush()
    return {"type": "doc", "version": 1, "content": out or [{"type": "paragraph", "content": []}]}
