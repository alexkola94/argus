#!/usr/bin/env python3
"""Read the article page of a story whose feed gives only a line of text.

Only sources whose publishers allow AI bots (owner decision, 2026-12-22), and only while their robots.txt still does.
The pipeline runs as root and the pages are untrusted: https only, fixed hosts on every redirect hop, capped reads.
Any failure keeps the feed text and never stops the run.
"""
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from fnmatch import fnmatchcase
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from collect import UA

THIN_CHARS = 300  # under this a summary has no facts and the review gate blocks the issue
MAX_THIN = 3      # thin stories per issue: the cuts the review allows (repair_issue.MAX_DROP)

# A source that is not here is never read. Hacker News must stay out: its links point anywhere.
HOSTS = {
    "openai": {"openai.com", "www.openai.com"},
    "google": {"blog.google", "www.blog.google"},
    "the-decoder": {"the-decoder.com", "www.the-decoder.com"},
    "decrypt": {"decrypt.co", "www.decrypt.co"},
    "venturebeat": {"venturebeat.com", "www.venturebeat.com"},
}
# Our own name (as in UA) and the Claude agents: the text goes to a Claude model.
ROBOT_AGENTS = ("greek-ai-news", "ClaudeBot", "Claude-User", "anthropic-ai")

TEXT_LIMIT = 4000
MAX_READS = 40        # pages per run, so a dead site cannot hold the run for long
MAX_HOPS = 4
TIMEOUT_S = 10        # one socket wait
DEADLINE_S = 20       # one page, all hops together
PAGE_BYTES = 2_000_000
ROBOTS_BYTES = 500_000


class Refused(Exception):
    """We may not read this page."""


def is_thin(item):
    return len((item.get("text") or "").strip()) < THIN_CHARS


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would follow a hop before we check it, so a 3xx comes back as HTTPError and _get follows it."""

    def redirect_request(self, *args):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _check_host(url, hosts):
    parts = urlsplit(url)
    # The whole netloc must match, so a port or user@ part is refused too.
    if parts.scheme != "https" or parts.netloc.lower() not in hosts:
        raise Refused(f"address not allowed: {parts.scheme}://{parts.netloc}")


def _get(url, check, content_type, cap):
    """Return (text, whether the cap cut it). `check(url)` raises for a hop we may not take."""
    deadline = time.monotonic() + DEADLINE_S
    for _ in range(MAX_HOPS + 1):
        check(url)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with _OPENER.open(req, timeout=TIMEOUT_S) as resp:
                if resp.headers.get_content_type() != content_type:
                    raise ValueError(f"content type {resp.headers.get_content_type()}")
                data = b""
                while len(data) <= cap:
                    if time.monotonic() > deadline:
                        raise TimeoutError("page too slow")
                    chunk = resp.read1(min(65536, cap + 1 - len(data)))
                    if not chunk:
                        break
                    data += chunk
                charset = resp.headers.get_content_charset() or "utf-8"
                return data[:cap].decode(charset, errors="replace"), len(data) > cap
        except urllib.error.HTTPError as exc:
            exc.close()
            location = exc.headers.get("Location")
            if exc.code not in (301, 302, 303, 307, 308) or not location:
                raise
            url = urljoin(url, location)
    raise Refused("too many redirects")


def robots_allow(robots, agent, url):
    """RFC 9309: the agent's own groups together (else `*`), longest rule wins, Allow wins a tie.

    Not urllib.robotparser: it takes the first group and first rule and ignores wildcards, so it can miss a refusal."""
    name = agent.lower()
    groups, agents, in_rules = {}, set(), False
    for line in robots.lstrip("\ufeff").splitlines():
        key, _, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if in_rules:
                agents, in_rules = set(), False
            value = value.split("/")[0].strip().lower()
            if value in (name, "*"):
                agents.add(value)
                groups.setdefault(value, [])  # a group with no rules still counts: it allows everything
        elif key in ("allow", "disallow"):
            in_rules = True
            for each in agents:
                groups[each].append((value, key == "allow"))
    parts = urlsplit(url)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    hits = [(len(rule), allow) for rule, allow in groups.get(name, groups.get("*", []))
            if rule and _rule_matches(rule, path)]
    return max(hits)[1] if hits else True


def _rule_matches(rule, path):
    glob = rule.replace("[", "[[]").replace("?", "[?]")
    return fnmatchcase(path, glob[:-1] if glob.endswith("$") else glob + "*")


class _Paragraphs(HTMLParser):
    SKIP = {"script", "style", "nav", "header", "footer", "aside", "form", "figcaption"}
    BLOCK = {"p", "div", "section", "article", "main", "blockquote", "ul", "ol", "table",
             "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.skip, self.inside = [], Counter()
        self.article = 0
        self.paragraph = None
        self.found = defaultdict(list)  # "all", "main" and one number per <article>

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK:
            self._flush()
        if tag in self.SKIP:
            self.skip.append(tag)
            if len(self.skip) > 200:
                raise ValueError("page nested too deep")
        elif tag in ("article", "main"):
            if tag == "article" and not self.inside[tag]:
                self.article += 1
            self.inside[tag] += 1
        elif tag == "p":
            self.paragraph = []
        elif tag == "br":
            self.handle_data(" ")

    def handle_endtag(self, tag):
        if tag in self.BLOCK:
            self._flush()
        if tag in self.skip:
            while self.skip.pop() != tag:  # also closes what was left open inside it
                pass
        elif tag in ("article", "main") and self.inside[tag]:
            self.inside[tag] -= 1

    def handle_data(self, data):
        if self.paragraph is not None and not self.skip:
            self.paragraph.append(data)

    def _flush(self):
        text = " ".join("".join(self.paragraph or []).split())
        self.paragraph = None
        if text:
            self.found["all"].append(text)
            if self.inside["main"]:
                self.found["main"].append(text)
            if self.inside["article"]:
                self.found[self.article].append(text)

    def close(self):
        super().close()
        self._flush()


def extract(page):
    """Paragraph text of the longest <article>, else of <main>, else of the page; "" when none has enough."""
    parser = _Paragraphs()
    parser.feed(page)
    parser.close()
    found = {key: " ".join(texts) for key, texts in parser.found.items()}
    # Related stories often sit in their own <article>, so the articles are never joined.
    article = max((text for key, text in found.items() if isinstance(key, int)), key=len, default="")
    for text in (article, found.get("main", ""), found.get("all", "")):
        if len(text) >= THIN_CHARS:
            return _cut(text)
    return ""


def _cut(text):
    if len(text) <= TEXT_LIMIT:
        return text
    head = text[:TEXT_LIMIT]
    end = max(head.rfind(mark) for mark in (". ", "! ", "? "))
    return head[:end + 1] if end >= TEXT_LIMIT // 2 else head.rsplit(" ", 1)[0]


class Reader:
    """One run: robots.txt is fetched once per host."""

    def __init__(self):
        self.robots = {}  # host -> robots.txt text, or the Refused that says why it was not readable
        self.counts = Counter()

    def _robots(self, host, hosts):
        if host not in self.robots:
            try:
                text, cut = _get(f"https://{host}/robots.txt", lambda u: _check_host(u, hosts), "text/plain", ROBOTS_BYTES)
                self.robots[host] = Refused("robots.txt too long") if cut else text
            except Exception as exc:
                missing = isinstance(exc, urllib.error.HTTPError) and exc.code == 404
                self.robots[host] = "" if missing else Refused(f"robots.txt unreadable: {exc}")
        if isinstance(self.robots[host], Refused):
            raise self.robots[host]
        return self.robots[host]

    def _check_page(self, url, hosts):
        _check_host(url, hosts)
        robots = self._robots(urlsplit(url).netloc.lower(), hosts)
        for agent in ROBOT_AGENTS:
            if not robots_allow(robots, agent, url):
                raise Refused(f"robots.txt refuses {agent}")

    def enrich(self, item):
        """Replace a thin feed text with the article text, when we may read it and it says clearly more."""
        hosts = HOSTS.get(item["source"])
        if not hosts or not is_thin(item) or self.counts.total() >= MAX_READS:
            return
        try:
            page, _ = _get(item["url"], lambda u: self._check_page(u, hosts), "text/html", PAGE_BYTES)
            text = extract(page)
            if len(text) < 2 * len(item.get("text") or "") or not text:
                raise ValueError("no more text than the feed")
            item["text"] = text
            self.counts["read"] += 1
        except Exception as exc:  # one bad page must not kill the run
            self.counts["refused" if isinstance(exc, Refused) else "failed"] += 1
            # repr escapes line breaks and control characters a server may send.
            print(f"[article] [{item['source']}] kept the feed text: {exc!r:.200}", file=sys.stderr)

    def report(self):
        print("[article] " + ", ".join(f"{self.counts[k]} {k}" for k in ("read", "refused", "failed")), file=sys.stderr)
