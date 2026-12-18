"""Jobs you've seen before: a new match that is a repost or a changed ad of an earlier one (same company,
another title, mostly the same text), or one you applied to. They are still emailed, so a change is never
missed, but in their own section, with what they were before and where your application stands.

Example: "(Senior) Engineering Manager, Infrastructure" reposted as "Engineering Manager, Infrastructure &
Operations"; the link and title were new, so it came as a new job, with no "⚠ you applied" note.
"""
from __future__ import annotations

from datetime import date
from typing import List

from . import applications
from .models import Job


def _day(iso: str) -> str:
    try:
        return date.fromisoformat(iso[:10]).strftime("%-d %b")
    except ValueError:
        return iso or "?"


def mark(jobs: List[Job], store, apps: List[dict]) -> int:
    """Fill `seen_before` (and the "⚠ you applied" note via an earlier version); returns how many."""
    count = 0
    for j in jobs:
        app = applications.find(apps, j)
        earlier = store.earlier_version(j)
        if earlier:
            title, url, kind, day = earlier
            j.seen_before = f'was "{title}" · {kind} {_day(day)}'
            if app is None:
                app = applications.find(apps, Job(source="", title=title, company=j.company, url=url))
                if app:
                    j.notes = list(j.notes) + [f"⚠ {applications.note_for(app)}"]
        if app and not j.seen_before:
            j.seen_before = "a job you applied to"
        count += bool(j.seen_before)
    return count
