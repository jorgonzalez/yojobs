"""Jobs you've seen before: a new match that is a repost or a changed ad of an earlier one (same company,
another title, mostly the same text). They are still emailed, so a change is never missed, but in their own
section, with what they were before and, if you applied, where your application stands. Applying alone
doesn't put a job here: a new match you applied to is an ordinary match with its "⚠ you applied" note.

Example: "(Senior) Engineering Manager, Infrastructure" reposted as "Engineering Manager, Infrastructure &
Operations"; the link and title were new, so it came as a new job, with no "⚠ you applied" note.

`again()` brings back, once, jobs that dedupe would hide because they were emailed before: an ad whose text
has changed a lot since (`Store.changed_ad`), or whose title has changed ("Director of ..." now "... Lead",
`Store.retitled`). It also checks fitting jobs of companies you applied to that are older than the run's window.
"""
from __future__ import annotations

from datetime import date
from typing import Iterable, List

from . import applications
from .models import Job
from .store import norm_title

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
        count += bool(j.seen_before)
    return count


def again(outcomes, stale: Iterable[Job], store, apps: List[dict]) -> List[Job]:
    """Emailed jobs to send again in the "seen before" section: changed ad text or a changed title.
    `outcomes` are sort_matches' (job, kind, earlier); `stale` are fitting jobs older than the run's window
    from companies you applied to."""
    out, urls = [], set()
    for j in [j for j, kind, _ in outcomes if kind == "sent"] + list(stale):
        if j.url in urls:
            continue
        why, before = "", ""
        changed = store.changed_ad(j)
        if changed:
            before, first = changed
            why = f"ad changed since it was emailed {_day(first)}"
            if before and norm_title(before) != norm_title(j.title):
                why += f' (was "{before}")'
        else:
            renamed = store.retitled(j)
            if renamed:
                before, first = renamed
                why = f'title changed since it was emailed {_day(first)} (was "{before}")'
        if not why:
            continue
        # your application, also under the job's earlier title
        app = applications.find(apps, j) or (before and applications.find(
            apps, Job(source="", title=before, company=j.company, url="")))
        if app and not any(n.startswith("⚠ you applied") for n in j.notes):
            j.notes = list(j.notes) + [f"⚠ {applications.note_for(app)}"]
        j.seen_before = why
        out.append(j)
        urls.add(j.url)
    return out
