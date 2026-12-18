"""The real employer of an aggregator's job, from the link to the company's own job board.

Aggregators sometimes file a job under the wrong company: StartupMap listed ClickHouse's
"Engineering Manager - ClickPipes Platform" (jobs.ashbyhq.com/clickhouse/...) under Langfuse, so the
email and its Kununu / Glassdoor links named Langfuse. When the link is an Ashby, Greenhouse or Lever
board and the board's name has nothing in common with the given company, the board wins.
Personio and Recruitee are left out: their addresses often carry a legal entity's name
(super-urlaub-gmbh.jobs.personio.de is GetAway Group), which would make the name worse.
"""
from __future__ import annotations

import re
from typing import Optional

from .models import Job

_BOARD = re.compile(
    r"^https?://(?:jobs\.ashbyhq\.com|(?:job-)?boards(?:\.eu)?\.greenhouse\.io|jobs(?:\.eu)?\.lever\.co)/([^/?#]+)/", re.I)
OWN_BOARDS = {"companies"}   # sources that read the company's own board: their names are right


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def board_slug(url: str) -> Optional[str]:
    """'clickhouse' for https://jobs.ashbyhq.com/clickhouse/<id>; None for other links."""
    m = _BOARD.match(url or "")
    return m.group(1) if m else None


def board_name(slug: str) -> str:
    """'clickhouse' -> 'Clickhouse', 'soundcloud71' -> 'Soundcloud', 'kraken-tech' -> 'Kraken Tech'."""
    return re.sub(r"\d+$", "", slug).replace("-", " ").replace("_", " ").strip().title() or slug


def related(company: str, slug: str) -> bool:
    """Does the board name belong to this company? ('SoundCloud', 'soundcloud71'), ('HubSpot', 'hubspotjobs'),
    ('Aikido Security', 'aikidosecurity'): yes. ('Langfuse', 'clickhouse'): no."""
    c, s = _letters(company), _letters(re.sub(r"\d+$", "", slug))
    if not c or not s:
        return True
    first = _letters(company.split()[0]) if company.split() else c
    return c in s or s in c or (len(first) >= 4 and first in s) or c[:5] == s[:5]


def fix_company(job: Job) -> bool:
    """Use the board's name when an aggregator's company doesn't match the job's board. True if changed."""
    if job.source in OWN_BOARDS:
        return False
    slug = board_slug(job.url)
    if not slug or related(job.company, slug):
        return False
    old = (job.company or "").strip()
    job.company = board_name(slug)
    if old:
        job.notes = list(job.notes) + [f"listed as {old} on {job.source}"]
    return True
