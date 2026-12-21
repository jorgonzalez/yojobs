"""SQLite memory of jobs already reported, so each job is emailed only once.

A job counts as already seen if:
  * its URL was emailed before (forever), or
  * a job with the same normalized company + title was emailed within the last
    `key_days` days (catches reposts and the same job on another portal, while
    letting a genuinely reopened position through after a while), or one with a
    similar title from a related company name (`same_company`, `emailed_like`).

Normalization (see job_key):
  company: lowercase, punctuation removed, trailing legal suffixes dropped
           ("Acme GmbH" == "ACME" == "Acme, Inc.")
  title:   lowercase, gender tags "(m/w/d)" dropped, location tails dropped
           ("DevOps Engineer - Remote, Germany"), Sr/Jr/Mgr... expanded.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from .models import Job

# --- company -----------------------------------------------------------------

_LEGAL = {
    "gmbh", "ag", "se", "kg", "ug", "kgaa", "ohg", "mbh", "co", "inc", "incorporated", "ltd", "limited",
    "llc", "llp", "plc", "corp", "corporation", "company", "bv", "nv", "sa", "sas", "sarl", "srl", "spa",
    "and", "sl", "slu", "oy", "oyj", "ab", "as", "asa", "aps", "sp", "zoo", "pty", "group", "holding", "holdings",
}

# --- title -------------------------------------------------------------------

_GENDER = re.compile(r"\(\s*[mfwdxh](\s*[/|,]\s*[mfwdxh*]+)+\s*\)|\b[mfwdxh]/[mfwdxh](/[mfwdxh])?\b", re.I)

# Words that mark a title segment as "just a location / work-mode" tail.
_PLACE_WORDS = (
    "remote|hybrid|onsite|on-site|office|wfh|worldwide|anywhere|global|international|"
    "europe|european|eu|emea|cet|dach|germany|deutschland|berlin|munich|münchen|hamburg|frankfurt|cologne|köln|"
    "stuttgart|dusseldorf|düsseldorf|leipzig|uk|united kingdom|london|us|usa|united states|americas|latam|apac|"
    "spain|madrid|barcelona|portugal|lisbon|porto|netherlands|amsterdam|france|paris|poland|warsaw|"
    "austria|vienna|switzerland|zurich|ireland|dublin|belgium|brussels|italy|sweden|denmark|norway|finland|"
    "canada|india|brazil|mexico|timezone|timezones|time zone|only|based|full-time|full time|part-time"
)
_PLACE_RE = re.compile(rf"\b({_PLACE_WORDS})\b", re.I)

_ABBREV = {
    "sr": "senior", "snr": "senior", "jr": "junior", "jnr": "junior", "mgr": "manager", "mngr": "manager",
    "eng": "engineer", "engr": "engineer", "sw": "software", "infra": "infrastructure", "k8s": "kubernetes",
}

_NON_ALNUM = re.compile(r"[^a-z0-9äöüß]+")


def norm_company(company: str) -> str:
    words = _NON_ALNUM.sub(" ", (company or "").lower().replace(".", "").replace("&", " and ")).split()
    while len(words) > 1 and words[-1] in _LEGAL:
        words.pop()
    return " ".join(words)


def same_company(a: str, b: str) -> bool:
    """Two normalized company names for the same employer: equal, or the shorter one is the first words
    of the longer ("acme" and "acme software", "globex" and "globex and partners"). Job sites
    shorten names differently; callers also require the same or a similar title."""
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return len(short.replace(" ", "")) >= 4 and long_.startswith(short + " ")


def _is_place(segment: str) -> bool:
    """True if a title segment is only location / work-mode words."""
    leftover = _PLACE_RE.sub(" ", segment.lower())
    leftover = re.sub(r"\b(in|or|and|from|within|with|to|the|of|for|fully|\d+)\b|[^\w]", " ", leftover)
    return bool(_PLACE_RE.search(segment)) and not leftover.strip()


def norm_title(title: str) -> str:
    t = _GENDER.sub(" ", title or "")
    # drop parenthesised location bits: "DevOps Engineer (Remote, EU)"
    t = re.sub(r"\(([^)]*)\)", lambda m: " " if _is_place(m.group(1)) else f" {m.group(1)} ", t)
    # drop trailing location segments: "DevOps Engineer - Remote - Germany"
    parts = re.split(r"\s+[-–—|@]\s+|,\s+|:\s+", t)
    while len(parts) > 1 and _is_place(parts[-1]):
        parts.pop()
    # drop a trailing "in <place> ..." clause: "SRE Team Lead in Berlin or Freiburg" (the first
    # word after "in" must be a place, so "Engineer in Cloud Security" stays)
    parts[-1] = re.sub(r"\s+in\s+(.+)$", lambda m: "" if _PLACE_RE.match(m.group(1)) else m.group(0), parts[-1])
    t = " ".join(parts).lower().replace("&", " and ")
    words = [_ABBREV.get(w, w) for w in _NON_ALNUM.sub(" ", t).split()]
    words = [w for w in words if w not in ("remote",)]
    return " ".join(words)


# --- similar titles ------------------------------------------------------------
# Portals retitle the same job ("Hands-on Engineering Manager, Infrastructure" vs
# "Remote Hands-on Engineering Manager (DevOps, GCP, Kubernetes)"). Same company +
# mostly the same title words (brackets ignored) counts as the same job.

SIMILAR_TITLES = 0.65  # share of words in common (Jaccard) from which two titles are the same job
_BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_FILLER = {"remote", "of", "and", "the", "for", "with", "in", "at", "a", "an", "to"}


def title_words(title: str, keep_brackets: bool = False) -> set:
    text = (title or "") if keep_brackets else _BRACKETS.sub(" ", title or "")
    text = _BRACKETS.sub(lambda m: " " + m.group(0)[1:-1] + " ", text)  # "(a & b)" -> " a & b "
    return {w for w in norm_title(text).split() if w not in _FILLER}


def _jaccard(wa: set, wb: set) -> float:
    if len(wa) < 2 or len(wb) < 2:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def similar_titles(a: str, b: str) -> bool:
    """"Engineering Manager Platform" vs "Engineering Manager Data" (2 of 4 words) are
    different jobs; "Hands-on EM Infrastructure" vs "Hands-on EM DevOps (GCP)" (4 of 6
    without the brackets) are the same; so are "Head of Platform (Infrastructure & DevOps)"
    and "Head of Platform – Infrastructure, DevOps" (same words once the brackets are read).
    When only one title has a bracketed part, compare both without and with it and take the
    closer result; when both have one ("EM (Platform)" vs "EM (Data)"), the brackets count."""
    with_brackets = _jaccard(title_words(a, True), title_words(b, True))
    if _BRACKETS.search(a or "") and _BRACKETS.search(b or ""):
        return with_brackets >= SIMILAR_TITLES
    return max(with_brackets, _jaccard(title_words(a), title_words(b))) >= SIMILAR_TITLES


def job_key(job: Job) -> str:
    return f"{norm_company(job.company)}|{norm_title(job.title)}"


# --- copied ads ------------------------------------------------------------------
# The same ad under another company's name: ScoutFox24 Vergleichsportale UG listed Scout24's "Lead
# Platform Engineer" on StepStone with Scout24's own text ("Why Scout24? Scout24 is home of
# ImmoScout24..."). It's a copy when the titles are the same and the ad keeps talking about the other
# company (named at least twice, and more often than its own poster), or when the titles are similar
# and most of the two texts match.
COPY_SHARE = 0.5      # share of the shorter text's 8-word runs found in the other text
_SHINGLE = 8
AD_CHARS = 6000       # ad text kept per emailed job, to compare later ads with
CHANGED_SHARE = 0.7   # an emailed ad (same link) with less of its text left than this has changed


def _words(text: str) -> List[str]:
    return _NON_ALNUM.sub(" ", (text or "").lower()).split()


def _mentions(text: str, company: str) -> int:
    """How often the normalized company name appears as whole words in the text."""
    if len(company) < 4:
        return 0
    return len(re.findall(rf"(?<![a-z0-9äöüß]){re.escape(company)}(?![a-z0-9äöüß])", " ".join(_words(text))))


def text_share(a: str, b: str) -> Optional[float]:
    """Share of the shorter text's 8-word runs found in the other text; None if either has < 40 words."""
    wa, wb = _words(a), _words(b)
    if min(len(wa), len(wb)) < 40:
        return None
    sa = {tuple(wa[i:i + _SHINGLE]) for i in range(len(wa) - _SHINGLE + 1)}
    sb = {tuple(wb[i:i + _SHINGLE]) for i in range(len(wb) - _SHINGLE + 1)}
    return len(sa & sb) / min(len(sa), len(sb))


def same_text(a: str, b: str) -> bool:
    share = text_share(a, b)
    return share is not None and share >= COPY_SHARE


def copy_of(job: Job, company: str, title: str, ad: str) -> bool:
    """Is `job` the same ad as one by `company` titled `title` (ad text `ad`, may be empty)?"""
    own, other = norm_company(job.company), norm_company(company)
    if not own or not other or own == other:
        return False
    same_title = norm_title(job.title) == norm_title(title)
    if not same_title and not similar_titles(job.title, title):
        return False
    text = f"{job.title}\n{job.description}"
    named = _mentions(text, other)
    # naming the other company needs the very same title: group companies name each other in
    # their own ads (ImmoScout24's "Lead AI Platform Engineer" is not Scout24's "Lead Platform Engineer")
    if same_title and named >= 2 and named > _mentions(text, own):
        return True
    return same_text(job.description, ad)


# --- emailed jobs under another company name -------------------------------------

def _names(company: str, url: str) -> List[str]:
    """The employer names an emailed job stands for: its company, plus the name of the Ashby /
    Greenhouse / Lever board its link points to (an aggregator may have filed it under another company)."""
    from .employer import board_name, board_slug
    names = [norm_company(company)]
    slug = board_slug(url)
    if slug:
        names.append(norm_company(board_name(slug)))
    return [n for n in names if n]


def emailed_like(db: sqlite3.Connection, company: str, title: str, since: str) -> Optional[Tuple[str, str, str]]:
    """(title, source, first_seen) of a job emailed since `since` from the same company (`same_company`,
    or the board its link points to) with the same or a similar title; None if there is none."""
    company = norm_company(company)
    if not company or not (title or "").strip():
        return None
    for t, src, first, c, u in db.execute(
            "SELECT title, source, first_seen, company, url FROM seen WHERE first_seen >= ?", (since,)):
        if any(same_company(company, n) for n in _names(c or "", u or "")) and (
                norm_title(t or "") == norm_title(title) or similar_titles(title, t or "")):
            return t, src, first
    return None


# --- store -------------------------------------------------------------------


class Store:
    def __init__(self, path: Path, key_days: int = 60):
        self.key_days = key_days
        self.db = sqlite3.connect(str(path))
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS seen (
                   url TEXT PRIMARY KEY,
                   key TEXT NOT NULL,
                   title TEXT, company TEXT, source TEXT,
                   first_seen TEXT NOT NULL)"""
        )
        self.db.execute("CREATE INDEX IF NOT EXISTS seen_key ON seen(key)")
        # which search found an emailed job (added in v0.16.0), for the weekly "searches" table
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(seen)")}
        if "found_by" not in columns:
            self.db.execute("ALTER TABLE seen ADD COLUMN found_by TEXT")
            self.db.commit()
        # the ad text (added in v0.37.0), to spot the same ad later under another company's name
        if "ad" not in columns:
            self.db.execute("ALTER TABLE seen ADD COLUMN ad TEXT")
            self.db.commit()
        self._rekey()

    def _rekey(self) -> None:
        """Recompute keys from stored title/company, so normalization changes
        apply to jobs remembered by older versions."""
        rows = self.db.execute("SELECT url, title, company, key FROM seen").fetchall()
        updates = []
        for url, title, company, key in rows:
            new = f"{norm_company(company or '')}|{norm_title(title or '')}"
            if new != key:
                updates.append((new, url))
        if updates:
            self.db.executemany("UPDATE seen SET key = ? WHERE url = ?", updates)
            self.db.commit()

    def is_empty(self) -> bool:
        return self.db.execute("SELECT 1 FROM seen LIMIT 1").fetchone() is None

    def _cutoff(self) -> str:
        return (datetime.now(timezone.utc) - timedelta(days=self.key_days)).isoformat(timespec="seconds")

    def sent_before(self, job: Job) -> Optional[Tuple[str, str, str]]:
        """(title, source, first_seen) of the emailed job this one repeats, or None."""
        row = self.db.execute(
            "SELECT title, source, first_seen FROM seen WHERE url = ? OR (key = ? AND first_seen >= ?) LIMIT 1",
            (job.url, job_key(job), self._cutoff()),
        ).fetchone()
        if row is not None:
            return row
        # the same job under another title or company name on another portal
        # (similar title; "Acme" vs "Acme Software", or the board the emailed link points to)
        return emailed_like(self.db, job.company, job.title, self._cutoff())

    def copied_from(self, job: Job) -> Optional[Tuple[str, str, str, str]]:
        """(company, title, source, first_seen) of an emailed job whose ad this one copies, or None."""
        rows = self.db.execute(
            "SELECT company, title, source, first_seen, ad FROM seen WHERE first_seen >= ?", (self._cutoff(),)
        ).fetchall()
        return next(((c or "", t or "", s or "", f or "") for c, t, s, f, ad in rows
                     if copy_of(job, c or "", t or "", ad or "")), None)

    def earlier_version(self, job: Job) -> Optional[Tuple[str, str, str, str]]:
        """(title, url, "emailed" | "near miss", date) of an earlier ad of the same company with another
        title but mostly the same text (`same_text`): a repost or a changed ad, e.g.
        "(Senior) Engineering Manager, Infrastructure" renamed "Engineering Manager, Infrastructure & Operations"
        with most of the text unchanged. Any age; the oldest version wins."""
        company = norm_company(job.company)
        if not company or not (job.description or "").strip():
            return None
        rows = [(t, u, "emailed", f, ad) for t, u, f, ad in self.db.execute(
            "SELECT title, url, first_seen, ad FROM seen WHERE substr(key, 1, ?) = ? AND ad IS NOT NULL",
            (len(company) + 1, company + "|"))]
        try:  # the near misses table belongs to History; it may not exist yet
            rows += [(t, u, "near miss", f, d) for t, u, c, f, d in self.db.execute(
                "SELECT title, url, company, found_at, description FROM near_misses WHERE description IS NOT NULL")
                if norm_company(c or "") == company]
        except sqlite3.OperationalError:
            pass
        title = norm_title(job.title)
        for t, u, kind, first, text in sorted(rows, key=lambda r: r[3] or ""):
            if u == job.url or norm_title(t or "") == title:
                continue
            if same_text(job.description, text or ""):
                return t or "", u or "", kind, (first or "")[:10]
        return None

    def changed_ad(self, job: Job) -> Optional[Tuple[str, str]]:
        """(title, first_seen) of the emailed job at this link when its ad text has changed a lot since
        (less than CHANGED_SHARE of it left). An emailed job saved without ad text gets this one, quietly."""
        text = (job.description or "")[:AD_CHARS]
        row = self.db.execute("SELECT title, first_seen, ad FROM seen WHERE url = ?", (job.url,)).fetchone()
        if row is None or not text.strip():
            return None
        title, first, ad = row
        if not (ad or "").strip():
            self.db.execute("UPDATE seen SET ad = ? WHERE url = ?", (text, job.url))
            self.db.commit()
            return None
        share = text_share(text, ad)
        return (title or "", first or "") if share is not None and share < CHANGED_SHARE else None

    def retitled(self, job: Job) -> Optional[Tuple[str, str]]:
        """(title, first_seen) of the emailed job this one repeats under a changed title: the same link, or the
        same company with a similar title ("Director of Platform Engineering" now "Platform Engineering Lead"),
        when no emailed job of the company has this title (title_words: case, punctuation, (m/f/d) don't count)."""
        company = norm_company(job.company)
        rows = self.db.execute(
            "SELECT title, url, first_seen FROM seen WHERE url = ? OR (substr(key, 1, ?) = ? AND first_seen >= ?)"
            " ORDER BY first_seen", (job.url, len(company) + 1, company + "|", self._cutoff()),
        ).fetchall() if company else self.db.execute(
            "SELECT title, url, first_seen FROM seen WHERE url = ?", (job.url,)).fetchall()
        words = title_words(job.title)
        if not words or any(title_words(t or "") == words for t, _, _ in rows):
            return None
        return next(((t or "", f or "") for t, u, f in rows
                     if t and (u == job.url or similar_titles(job.title, t))), None)

    def is_seen(self, job: Job) -> bool:
        return self.sent_before(job) is not None

    def sort_matches(self, jobs: List[Job]) -> Tuple[List[Job], List[Tuple[Job, str, Tuple[str, str, str]]]]:
        """The new jobs, plus every match with its outcome and the job it repeats (title, source, first_seen):
        "new", "sent" (emailed before), "duplicate" (same job as an earlier match in this run) or "copy"
        (another company's ad, emailed before or earlier in this run; first_seen is then
        "<company>|<first_seen>", with an empty date for this run)."""
        new, outcomes, keys, taken = [], [], {}, []
        for j in jobs:
            k = job_key(j)
            company = norm_company(j.company)
            earlier = keys.get(k) or next((t for c, t in taken
                                           if c == company and company and similar_titles(j.title, t.title)), None)
            if earlier is not None:
                outcomes.append((j, "duplicate", (earlier.title, earlier.source, "")))
                continue
            sent = self.sent_before(j)
            copied = None if sent is not None else (
                next(((t.company, t.title, t.source, "") for _, t in taken
                      if copy_of(j, t.company, t.title, t.description)), None) or self.copied_from(j))
            if sent is not None:
                outcomes.append((j, "sent", (sent[0] or "", sent[1] or "", sent[2] or "")))
            elif copied is not None:
                outcomes.append((j, "copy", (copied[1], copied[2], f"{copied[0]}|{copied[3]}")))
                continue
            else:
                outcomes.append((j, "new", ("", "", "")))
                new.append(j)
            keys[k] = j
            taken.append((company, j))
        return new, outcomes

    def filter_new(self, jobs: List[Job]) -> List[Job]:
        return self.sort_matches(jobs)[0]

    def mark_seen(self, jobs: List[Job]) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # REPLACE refreshes first_seen when a reopened job (same URL is rare) is sent again
        self.db.executemany(
            "INSERT OR REPLACE INTO seen (url, key, title, company, source, first_seen, found_by, ad)"
            " VALUES (?,?,?,?,?,?,?,?)",
            [(j.url, job_key(j), j.title, j.company, j.source, now, j.found_by or None,
              (j.description or "")[:AD_CHARS] or None) for j in jobs],
        )
        self.db.commit()
