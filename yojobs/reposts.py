"""Jobs you've seen before: a new match that is a repost or a changed ad of an earlier one (same company,
another title, mostly the same text), or one you applied to. They are still emailed, so a change is never
missed, but in their own section, with what they were before and where your application stands.

Example: "(Senior) Engineering Manager, Infrastructure" reposted as "Engineering Manager, Infrastructure &
Operations"; the link and title were new, so it came as a new job, with no "⚠ you applied" note.

`again()` brings back, once, jobs that dedupe would hide: an emailed ad (same link) whose text has changed a
lot since (`Store.changed_ad`), and a job you were rejected from or withdrew from that is still advertised
REMIND_AFTER days later, even when the ad is older than the run's window.
"""
from __future__ import annotations

from datetime import date
from typing import Iterable, List, Optional, Tuple

from . import applications
from .models import Job
from .store import norm_company, norm_title

REMIND_AFTER = 14     # days after a rejection / withdrawal before "still advertised" is worth an email
CLOSED = ("rejected", "withdrawn")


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


def reminder_key(app: dict) -> str:
    return f"{norm_company(str(app['company']))}|{norm_title(str(app['title'] or ''))}|{app['applied']}"


def _still_advertised(app: dict, today: date) -> Optional[str]:
    """'still advertised 30 days after your rejection (2 Mar)' for a closed application, else None."""
    if app.get("status") not in CLOSED or not app.get("updated"):
        return None
    try:
        days = (today - date.fromisoformat(str(app["updated"]))).days
    except ValueError:
        return None
    if days < REMIND_AFTER:
        return None
    what = "your rejection" if app["status"] == "rejected" else "you withdrew"
    return f"still advertised {days} days after {what} ({_day(str(app['updated']))})"


def again(outcomes, stale: Iterable[Job], store, apps: List[dict],
          today: Optional[date] = None) -> Tuple[List[Job], List[str]]:
    """Jobs to email again in the "seen before" section, and the reminder keys to save once they're sent.
    `outcomes` are sort_matches' (job, kind, earlier); `stale` are fitting jobs older than the run's window
    from companies you applied to."""
    today = today or date.today()
    out, keys, urls = [], [], set()
    sent = [j for j, kind, _ in outcomes if kind == "sent"]
    sent_ids = {id(j) for j in sent}
    for j in sent + list(stale):
        if j.url in urls:
            continue
        why, key = "", None
        changed = store.changed_ad(j) if id(j) in sent_ids else None
        if changed:
            title, first = changed
            why = f"ad changed since it was emailed {_day(first)}"
            if title and norm_title(title) != norm_title(j.title):
                why += f' (was "{title}")'
        app = applications.find(apps, j)
        if app:
            still = _still_advertised(app, today)
            k = reminder_key(app)
            if still and k not in keys and not store.reminded(k):
                why, key = (f"{why}; {still}" if why else still), k
            if why and not any(n.startswith("⚠ you applied") for n in j.notes):
                j.notes = list(j.notes) + [f"⚠ {applications.note_for(app)}"]
        if why:
            j.seen_before = why
            out.append(j)
            urls.add(j.url)
            if key:
                keys.append(key)
    return out, keys
