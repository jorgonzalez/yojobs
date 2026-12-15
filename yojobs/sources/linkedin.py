"""LinkedIn via jobdrop (public guest job search; no LinkedIn account used).

To keep requests low (LinkedIn blocks aggressive scrapers):
  1. run each configured search WITHOUT descriptions (one request per 25 results)
  2. keep only jobs whose title/location already pass a profile (`_title_ok`)
  3. fetch the description only for those, to check required words (Kubernetes)
  4. pause between requests (default 20-40 s between searches, 8-15 s between job
     pages): LinkedIn reacts to bursts, and a scheduled run has time to spare

config.yaml:
  linkedin:
    enabled: true
    results_per_search: 50
    search_pause: [20, 40]   # seconds between searches (random within the range)
    page_pause: [8, 15]      # seconds between job pages
    searches:
      - {term: "DevOps Manager", location: Berlin}               # on-site/hybrid/remote in Berlin
      - {term: "DevOps Manager", location: Germany, remote: true} # remote within Germany
"""
from __future__ import annotations

import logging
import random
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Optional

from ..models import Job, strip_html, to_utc
from ..progress import is_verbose, note, say
from ..remote import remote_evidence, remote_region


def _published(value):
    if value is None or value != value:  # None / NaN
        return None
    if isinstance(value, datetime):
        return to_utc(value)
    try:  # datetime.date
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    except AttributeError:
        return None


def _str(value) -> str:
    return "" if value is None or value != value else str(value)


class Throttle:
    """Set when LinkedIn answers 429 (too many requests) to any request of this run."""

    def __init__(self):
        self.hit = False
        self.at = ""


def gentle_session_factory(create_session, throttle: Throttle):
    """Wrap jobdrop's create_session: no retries on 429 and no obeying Retry-After
    (jobdrop's default retried 429s 3x with backoff, honouring LinkedIn's Retry-After,
    which stalled single searches for ~15 minutes), short retries for 5xx only, and
    a response hook that records any 429."""
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    def make(*args, **kwargs):
        kwargs["has_retry"] = False
        session = create_session(*args, **kwargs)
        retry = Retry(total=2, connect=2, read=1, status=2, status_forcelist=[500, 502, 503, 504],
                      backoff_factor=2, respect_retry_after_header=False, raise_on_status=False)
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("http://", adapter)
        session.mount("https://", adapter)

        def record(response, *a, **k):
            if response.status_code == 429:
                throttle.hit = True
        session.hooks["response"].append(record)
        return session
    return make


def parse_job_page(page: str):
    """-> (description, location) from a public LinkedIn job page."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(page, "html.parser")
    desc = soup.find("div", class_=lambda x: x and "show-more-less-html__markup" in x)
    loc = soup.find(class_=lambda x: x and "topcard__flavor--bullet" in x)
    return (strip_html(str(desc)) if desc else "", loc.get_text(" ", strip=True) if loc else "")


def job_page(session, job_id: str):
    """Fetch one public job page (the same single request jobdrop makes for the
    description); -> (description, location), ("", "") on any failure."""
    try:
        r = session.get(f"https://www.linkedin.com/jobs/view/{job_id}", timeout=10)
        if r.status_code != 200 or "linkedin.com/signup" in r.url:
            return "", ""
        return parse_job_page(r.text)
    except Exception:
        return "", ""


SEARCH_PAUSE = (20, 40)
PAGE_PAUSE = (8, 15)


def fill_from_freehire(jobs, limit: int = 10, ad_text=None) -> int:
    """Ad text for LinkedIn jobs whose page we couldn't read, from freehire's copy of the same
    posting (its API, no LinkedIn request). At most `limit` jobs per run; -> how many were filled."""
    if not jobs:
        return 0
    if ad_text is None:
        from .freehire import ad_text
    filled = 0
    for job in jobs[:limit]:
        text = ad_text(job.url)
        if text:
            job.description = text
            job.source_notes = list(job.source_notes) + ["ad text from freehire (LinkedIn refused the page)"]
            filled += 1
    say(f"    linkedin: ad text from freehire for {filled}/{min(len(jobs), limit)} jobs LinkedIn didn't show")
    return filled


def pause_range(value, default):
    """[low, high] seconds from the config (a single number means exactly that), else default."""
    if isinstance(value, (int, float)):
        return float(value), float(value)
    try:
        low, high = (float(x) for x in value)
        return (low, high) if low <= high else (high, low)
    except (TypeError, ValueError):
        return default


STATE_KEY = "linkedin_next_search"   # meta table: the search the next run starts with
DONE_KEY = "linkedin_done:"           # + search_key: when that search last ran completely (UTC ISO)
MARGIN = timedelta(hours=2)           # lookback overlap, so nothing falls between two runs
MAX_LOOKBACK_DAYS = 7                 # a search not done for longer looks back this far at most


def search_key(s: dict) -> str:
    return f"{s.get('term')}|{s.get('location') or ''}|{'remote' if s.get('remote') else ''}"


def rotated(searches: list, start: str = None) -> list:
    """Start with the saved search (`start`, a search_key): where the last run stopped
    when LinkedIn throttled it, or the next one in line after a complete run. Unknown or
    no start (first run, searches changed) -> the configured order."""
    keys = [search_key(s) for s in searches]
    i = keys.index(start) if start in keys else 0
    return searches[i:] + searches[:i]


def next_start(searches: list, done: int, throttled: bool) -> str:
    """The search the next run starts with (`searches` in this run's rotated order, all of
    them). Throttled: the one LinkedIn stopped (it may be incomplete), so it's repeated.
    Only some done (searches_per_run): the next one not done. All done: the next in line,
    so the first place moves on."""
    if not searches:
        return ""
    if throttled:
        return search_key(searches[max(done - 1, 0)])
    return search_key(searches[done if 0 < done < len(searches) else 1 % len(searches)])


def search_since(s: dict, state, since: datetime, last_full_run: Optional[datetime], now: datetime) -> datetime:
    """How far back this search looks: since it last ran completely (- margin), so a search
    that runs every few days (searches_per_run) covers those days, at most MAX_LOOKBACK_DAYS.
    Never done: since LinkedIn's last full run when that's more recent than the general window."""
    done = state.get(DONE_KEY + search_key(s)) if state else None
    if done:
        try:
            return max(datetime.fromisoformat(done) - MARGIN, now - timedelta(days=MAX_LOOKBACK_DAYS))
        except ValueError:
            pass
    if last_full_run and last_full_run - MARGIN > since:
        return last_full_run - MARGIN
    return since


def fetch(cfg, since):
    import jobdrop.linkedin as jl
    from jobdrop import scrape_jobs, set_logger_level  # heavy import, only when enabled
    from jobdrop.linkedin import LinkedIn
    from jobdrop.model import DescriptionFormat

    throttle = Throttle()
    original = jl.create_session
    jl.create_session = gentle_session_factory(original, throttle)
    try:
        return _fetch(cfg, since, scrape_jobs, set_logger_level, LinkedIn, DescriptionFormat, throttle)
    finally:
        jl.create_session = original


def _fetch(cfg, since, scrape_jobs, set_logger_level, LinkedIn, DescriptionFormat, throttle):
    problems = cfg.get("_problems")

    # jobdrop warnings would break the one-line status display in quiet mode
    set_logger_level(logging.WARNING if is_verbose() else logging.ERROR)
    # Each search looks back only since it last ran completely (see search_since): fewer old
    # results, fewer pages, and with searches_per_run the days between its turns are covered.
    last = cfg.get("_last_full_run")
    now = datetime.now(timezone.utc)
    title_ok = cfg.get("_title_ok") or (lambda job: True)
    search_pause = pause_range(cfg.get("search_pause"), SEARCH_PAUSE)
    page_pause = pause_range(cfg.get("page_pause"), PAGE_PAUSE)

    jobs = {}
    state = cfg.get("_state")  # History (meta table): get(name) / set(name, value)
    searches = rotated(cfg.get("searches") or [], state.get(STATE_KEY) if state else None)
    # searches_per_run: only the next N searches in line each run (LinkedIn throttles)
    per_run = int(cfg.get("searches_per_run") or 0)
    todo = searches[:per_run] if per_run > 0 else searches
    if len(todo) < len(searches):
        say(f"    linkedin: {len(todo)} of {len(searches)} searches this run (searches_per_run: {per_run})")
    done = 0
    window = None   # the earliest date asked for: jobs since then are "recent" for this run
    for i, s in enumerate(todo):
        if throttle.hit:
            msg = (f"LinkedIn said 'too many requests' (429) after {i}/{len(todo)} searches; "
                   f"skipped the other {len(todo) - i} this run (the next run starts with "
                   f"\"{todo[i - 1]['term']}\", which LinkedIn interrupted)")
            note(f"linkedin: {msg}")
            if problems is not None:
                problems.append(("throttled", msg))
            break
        if i:
            time.sleep(random.uniform(*search_pause))
        where = f"{s.get('location') or 'anywhere'}{' (remote)' if s.get('remote') else ''}"
        s_since = search_since(s, state, since, last, now)
        window = min(window or s_since, s_since)
        hours_old = max(1, int((now - s_since).total_seconds() // 3600) + 1)
        say(f"    linkedin search {i + 1}/{len(todo)}: \"{s['term']}\" in {where} (last {hours_old} h)")
        remote = bool(s.get("remote"))
        done = i + 1
        started = datetime.now(timezone.utc)
        df = scrape_jobs(
            site_name="linkedin",
            search_term=s["term"],
            location=s.get("location"),
            is_remote=remote,
            hours_old=hours_old,
            results_wanted=cfg.get("results_per_search", 50),
            linkedin_fetch_description=False,
        )
        rows = df.to_dict("records")
        if throttle.hit:
            say(f"      {len(rows)} jobs before LinkedIn said 429")
        else:
            say(f"      {len(rows)} jobs")
            if state:
                state.set(DONE_KEY + search_key(s), started.isoformat(timespec="seconds"))
        for row in rows:
            url = _str(row.get("job_url"))
            if not url or url in jobs:
                continue
            # For remote jobs LinkedIn's location is where you may live/work from
            # ("Cork, Ireland" = remote within Ireland), so keep it as is.
            loc = _str(row.get("location"))
            jobs[url] = Job(
                source="linkedin",
                # provisional: lets remote-search jobs reach the description step;
                # decided for real once the description is known
                remote=True if remote else None,
                title=_str(row.get("title")),
                company=_str(row.get("company")),
                url=url,
                location=loc,
                published=_published(row.get("date_posted")),
                tags=[t for t in [_str(row.get("job_level")), _str(row.get("job_function"))] if t],
            )
            jobs[url].found_by = f"{s['term']} · {where}"
            jobs[url]._li_id = _str(row.get("id")).replace("li-", "")

    if state and searches:
        state.set(STATE_KEY, next_start(searches, done, throttle.hit))
    if window is not None:
        cfg["_window_start"] = window   # a search may look back further than the run's window

    # Only fetch descriptions for jobs that already pass title + location rules.
    known = cfg.get("_known") or (lambda job: False)
    candidates = [j for j in jobs.values() if title_ok(j)]
    # jobs already emailed or already near misses never come out differently: no job page
    already = [j for j in candidates if known(j)]
    candidates = [j for j in candidates if not known(j)]
    if already:
        say(f"    linkedin: {len(already)} of them already known (emailed or near miss); not reopened")
    say(f"    linkedin: {len(jobs)} jobs found, {len(candidates)} match title + location; fetching their descriptions")
    if candidates:
        li = LinkedIn()
        li.scraper_input = SimpleNamespace(description_format=DescriptionFormat.MARKDOWN)
        for n, job in enumerate(candidates):
            if throttle.hit:
                note(f"linkedin: 'too many requests' (429); skipped {len(candidates) - n} descriptions this run")
                break
            if n:
                time.sleep(random.uniform(*page_pause))
            say(f"    linkedin description {n + 1}/{len(candidates)}: {job.title[:60]}")
            job.description, page_location = job_page(li.session, job._li_id)
            # Search cards sometimes have no location; an empty location would count as
            # "no restriction" for a remote job, so take the job page's location instead.
            if not job.location and page_location:
                job.location = page_location
    # LinkedIn refused (429) or failed some job pages: freehire often keeps the same ad's text
    if candidates and cfg.get("freehire_fallback", True):
        fill_from_freehire([j for j in candidates if not j.description], int(cfg.get("freehire_fallback_max", 10)))
    # Decide remote for every job from the wording, not LinkedIn's filter.
    for job in jobs.values():
        where = remote_evidence(job.title, job.description)
        job.remote = bool(where)
        if where == "description":
            job.source_notes = ["remote per description, check"]
        # Where the remote role may be done from, if the ad says it ("fully remote and
        # global", "remote within the EU"): checked by remote_regions like a location.
        region = remote_region(job.description) if job.remote else ""
        if region:
            job.location = f"{job.location} (remote: {region})" if job.location else f"Remote: {region}"
            job.source_notes = job.source_notes + [f"remote region from the ad: {region}, check"]
    if candidates:
        missing = sum(1 for j in candidates if not j.description)
        if missing:
            note(f"linkedin: {missing}/{len(candidates)} descriptions could not be fetched "
                 f"(possibly rate-limited); those jobs can't pass the all_of check")
    return list(jobs.values())
