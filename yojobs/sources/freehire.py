"""freehire (https://freehire.me): an open-source search engine over ~4.9M tech jobs read
from company hiring systems (Greenhouse, Lever, Ashby, but also Workday, SmartRecruiters,
SuccessFactors, Workable... that yojobs can't read directly) and other job sites.

Terms: the JSON API is free for personal, non-commercial use, without a key or account
(300 requests/minute per IP). Their robots.txt asks bots to use the API, not the pages.
API reference: https://freehire.me/docs/api

One request per search and place, newest first, with the full ad text
(`/agent/jobs/search`):
  * searches: title words, at most 5 per search joined with OR (`title:` = title only).
    The default two cover the profile's area words (SRE, Platform, Infrastructure,
    DevOps, Reliability / Cloud, GCP, Kubernetes); the role (Lead, Manager...) is left
    to the profile rules, since freehire's "people manager" tag misses most team leads.
  * places: Germany (any work mode) and remote jobs open to the EU or worldwide.
  * reposts from other job sites and social posts are left out (`source_type`
    aggregator, social): yojobs reads LinkedIn & co. itself, and reposts lose the
    company name and real location.
  * only jobs first seen by freehire since the last run (`open_within_days`, whole days).

Dates: a job's date is when freehire first recorded it (`created_at`), not the date its
board states: a Workday job posted two weeks ago that freehire only just found is still
new to yojobs, and the run's "from last N days" check would otherwise drop it.

Each job links to its freehire page (which links to the employer's own ad) and records
its search as found_by, for the weekly Searches table.
"""
from __future__ import annotations

import math
import time
from datetime import datetime, timezone

from ..http import get_json
from ..models import Job, parse_iso, strip_html
from ..progress import say

URL = "https://freehire.me/api/v1/agent/jobs/search"
FIND = "https://freehire.me/api/v1/jobs/find"          # a posting's own link -> freehire's slug
JOB = "https://freehire.me/api/v1/jobs/{}"             # one job by slug, with its ad text
JOB_PAGE = "https://freehire.me/jobs/{}"
PAGE_SIZE = 100

SEARCHES = [
    "title:SRE OR title:Platform OR title:Infrastructure OR title:DevOps OR title:Reliability",
    "title:Cloud OR title:GCP OR title:Kubernetes",
]
PLACES = {
    "Germany": {"countries": "de"},
    "remote EU/worldwide": {"work_mode": "remote", "regions": "eu,global"},
}
EXCLUDE_SOURCE_TYPES = ["aggregator", "social"]


def label(query: str) -> str:
    """'title:SRE OR title:Platform' -> 'SRE, Platform' (for found_by)."""
    return ", ".join(part.strip().removeprefix("title:").strip('"') for part in query.split(" OR "))


def search_labels(cfg: dict) -> list:
    """The found_by labels of the configured searches, for the weekly Searches table."""
    return [f"{label(q)} · {place}" for q in cfg.get("searches") or SEARCHES
            for place in cfg.get("places") or PLACES]


def days_back(since, now=None, default: int = 3) -> int:
    """freehire filters by whole days: the smallest number of days that covers `since`."""
    if since is None:
        return default
    now = now or datetime.now(timezone.utc)
    return max(1, math.ceil((now - since).total_seconds() / 86400))


def _location(j: dict) -> str:
    loc = (j.get("location") or "").strip()
    if loc:
        return loc
    places = list(j.get("cities") or []) + [c.upper() for c in j.get("countries") or []]
    if not places and j.get("work_mode") == "remote" and (j.get("regions") or []) == ["global"]:
        return "Remote, Worldwide"
    return ", ".join(places)


def to_job(j: dict, found_by: str = "") -> Job:
    mode = j.get("work_mode") or ""
    location = _location(j)
    if mode == "remote" and "remote" not in location.lower():
        location = f"Remote, {location}" if location else "Remote"
    return Job(
        source="freehire",
        title=(j.get("title") or "").strip(),
        company=(j.get("company") or "").strip(),
        url=JOB_PAGE.format(j.get("public_slug") or ""),
        location=location,
        published=parse_iso(j.get("created_at") or j.get("posted_at")),  # first seen by freehire, see above
        description=strip_html(j.get("description")),
        tags=list(j.get("skills") or []),
        remote=True if mode == "remote" else (False if mode in ("hybrid", "onsite") else None),
        work_mode=mode,
        found_by=found_by,
    )


def ad_text(url: str, get=get_json, pause: float = 2.0) -> str:
    """The ad text freehire keeps for a posting found elsewhere (e.g. a LinkedIn job whose page
    LinkedIn refused with 429): two API calls, link -> slug -> job. "" when freehire doesn't
    know the link, or on any error (the caller keeps the job as before)."""
    try:
        slug = ((get(FIND, {"url": url}) or {}).get("data") or {}).get("public_slug")
        if not slug:
            return ""
        if pause:
            time.sleep(pause)
        job = (get(JOB.format(slug), {"description_format": "text"}) or {}).get("data") or {}
        return strip_html(job.get("description"))
    except Exception:
        return ""


def fetch(cfg, since):
    searches = cfg.get("searches") or SEARCHES
    places = cfg.get("places") or PLACES
    exclude = cfg.get("exclude_source_types", EXCLUDE_SOURCE_TYPES)
    max_pages = int(cfg.get("max_pages", 3))
    delay = float(cfg.get("delay_seconds", 4))
    days = days_back(since)
    jobs, first = {}, True
    for query in searches:
        for place, filters in places.items():
            for page in range(max_pages):
                if not first:
                    time.sleep(delay)
                first = False
                say(f"    freehire: {label(query)} · {place} (page {page + 1})")
                params = {"q": query, "open_within_days": days, "limit": PAGE_SIZE,
                          "offset": page * PAGE_SIZE, "sort": "created_at",
                          "description_format": "text", **filters}
                if exclude:
                    params["source_type_exclude"] = ",".join(exclude)
                data = get_json(URL, params)
                batch = data.get("data") or []
                for j in batch:
                    slug = j.get("public_slug")
                    if slug and slug not in jobs:
                        jobs[slug] = to_job(j, found_by=f"{label(query)} · {place}")
                total = int((data.get("meta") or {}).get("total") or 0)
                if len(batch) < PAGE_SIZE or (page + 1) * PAGE_SIZE >= total:
                    break
    return list(jobs.values())
