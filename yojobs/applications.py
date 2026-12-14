"""Your job applications, in config/applications.yaml (personal, git-ignored, read fresh every run):

    applications:
      - company: 1GLOBAL
        title: Site Reliability Engineering (SRE) Team Lead
        url: https://...
        applied: 2026-12-02
        status: applied        # applied | interview | offer | rejected | withdrawn | no answer
        updated: 2026-12-04    # when the status last changed (default: applied)
        notes: confirmation email 4 Dec

Edit it by hand, or with `--applied <link>` / `--set-status <link> <status>` / `--applications`.
yojobs uses it to mark a new match you already applied to ("⚠ you applied 2 Dec"), and the weekly
email lists the open ones, with "follow up?" after FOLLOW_UP_DAYS without news.
Idea from career-ops' tracker and follow-up cadence.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import List, Optional

import yaml

from .models import Job
from .store import norm_company, norm_title, similar_titles

FILE = "applications.yaml"
STATUSES = ["applied", "interview", "offer", "rejected", "withdrawn", "no answer"]
OPEN = {"applied", "interview", "offer"}
FOLLOW_UP_DAYS = 10
HEADER = ("# Your job applications (personal; see yojobs/applications.py for the fields).\n"
          "# status: " + " | ".join(STATUSES) + "\n")


class ApplicationsError(ValueError):
    pass


def _day(value) -> str:
    """A date as YYYY-MM-DD (YAML reads 2026-12-02 as a date; keep strings as written)."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value or "").strip()


def entries(cfg: dict) -> List[dict]:
    """The applications from the config, with every field present and dates as strings."""
    out = []
    for raw in cfg.get("applications") or []:
        if not isinstance(raw, dict):
            continue
        e = {k: raw.get(k) for k in ("company", "title", "url", "applied", "status", "updated", "notes")}
        e = {k: ("" if v is None else v) for k, v in e.items()}
        e["applied"], e["updated"] = _day(e["applied"]), _day(e["updated"]) or _day(e["applied"])
        e["status"] = str(e["status"] or "applied").strip().lower()
        out.append(e)
    return out


def find(apps: List[dict], job: Job) -> Optional[dict]:
    """The application for this job: the same link, or the same company with the same / a similar title."""
    company = norm_company(job.company)
    for a in apps:
        if a["url"] and a["url"] == job.url:
            return a
    for a in apps:
        if company and norm_company(str(a["company"])) == company and (
                norm_title(str(a["title"])) == norm_title(job.title) or similar_titles(str(a["title"]), job.title)):
            return a
    return None


def _short(day: str) -> str:
    try:
        return date.fromisoformat(day).strftime("%-d %b")
    except ValueError:
        return day or "?"


def note_for(app: dict) -> str:
    """'you applied 2 Dec' or 'you applied 2 Dec (rejected)'."""
    return f"you applied {_short(app['applied'])}" + ("" if app["status"] == "applied" else f" ({app['status']})")


def overview(apps: List[dict], today: Optional[date] = None) -> dict:
    """{"open": [entry + days_quiet + follow_up], "closed": {status: count}} for the weekly email."""
    today = today or date.today()
    open_, closed = [], {}
    for a in apps:
        if a["status"] in OPEN:
            try:
                quiet = (today - date.fromisoformat(a["updated"])).days
            except ValueError:
                quiet = None
            open_.append(dict(a, days_quiet=quiet,
                              follow_up=quiet is not None and quiet >= FOLLOW_UP_DAYS and a["status"] != "offer"))
        else:
            closed[a["status"]] = closed.get(a["status"], 0) + 1
    open_.sort(key=lambda a: a["applied"])
    return {"open": open_, "closed": closed}


# --- the file ------------------------------------------------------------------------

def file_path(config_path: Path) -> Path:
    if not config_path.is_dir():
        raise ApplicationsError(f"applications need the config/ folder, not {config_path.name} "
                                f"(convert it with --split-config)")
    return config_path / FILE


def read_file(path: Path) -> List[dict]:
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text()) or {}
    return entries(data if isinstance(data, dict) else {})


def write_file(path: Path, apps: List[dict]) -> None:
    clean = [{k: v for k, v in a.items() if v not in ("", None) and k in
              ("company", "title", "url", "applied", "status", "updated", "notes")} for a in apps]
    path.write_text(HEADER + yaml.safe_dump({"applications": clean}, sort_keys=False, allow_unicode=True, width=110))


def add(path: Path, company: str, title: str, url: str, today: Optional[date] = None, notes: str = "") -> dict:
    """Record an application (or return the one already recorded for that link)."""
    apps = read_file(path)
    for a in apps:
        if url and a["url"] == url:
            return a
    if not company or not title:
        raise ApplicationsError("need the company and the title (unknown link: add --company and --title)")
    day = (today or date.today()).isoformat()
    entry = dict(company=company, title=title, url=url, applied=day, status="applied", updated=day, notes=notes)
    write_file(path, apps + [entry])
    return entry


def set_status(path: Path, key: str, status: str, today: Optional[date] = None) -> dict:
    """Change the status of the application with this link (or, failing that, this company name)."""
    status = status.strip().lower()
    if status not in STATUSES:
        raise ApplicationsError(f"unknown status '{status}'; use one of: {', '.join(STATUSES)}")
    apps = read_file(path)
    hits = [a for a in apps if a["url"] == key] or \
           [a for a in apps if norm_company(str(a["company"])) == norm_company(key)]
    if len(hits) != 1:
        raise ApplicationsError(f"{len(hits)} applications match '{key}'; use the job's link")
    hits[0]["status"], hits[0]["updated"] = status, (today or date.today()).isoformat()
    write_file(path, apps)
    return hits[0]
