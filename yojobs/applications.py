"""Your job applications, in config/applications.yaml (optional, personal, git-ignored, read fresh every run).
Off until that file exists (`--applied <link>` creates it, or copy config.example/optional/applications.yaml):
without it, emails show nothing about applications and `--applications` says tracking is off.


    applications:
      - company: Globex
        title: Site Reliability Engineering (SRE) Team Lead
        url: https://...
        applied: 2026-12-02
        status: applied        # applied | interview | offer | rejected | withdrawn | no answer
        updated: 2026-12-04    # when the status last changed (default: applied)
        stages:                # what happened, oldest first ("<date> <what>")
          - 2026-12-02 application received
          - 2026-12-04 recruiter call
        notes: confirmation email 4 Dec
        found_by: outside   # optional: yojobs | outside (else guessed from the jobs yojobs emailed)

Edit it by hand, or with `--applied <link>` / `--set-status <link> <status>` / `--applications`
(a summary: how many, per status, how many reached an interview, then one line per application;
add `--html` for a full page with every stage, see applications_page.py).
yojobs uses it to mark a new match you already applied to ("⚠ you applied 2 Dec"), and the weekly
email lists the open ones, with "follow up?" after FOLLOW_UP_DAYS without news (a status change or a
new stage). After `archive_applications_days` (settings.yaml, default ARCHIVE_DAYS; 0 = never) without
news, an open application (not an offer) is archived: status "no answer", with an "archived" stage that
says why. Each run does this (`archive()`) and says so; the weekly email lists the week's archived ones.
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
ARCHIVE_DAYS = 45
ARCHIVED = "archived: no news for"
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
        e = {k: raw.get(k) for k in ("company", "title", "url", "applied", "status", "updated", "stages", "notes", "found_by")}
        e = {k: ("" if v is None else v) for k, v in e.items()}
        e["applied"], e["updated"] = _day(e["applied"]), _day(e["updated"]) or _day(e["applied"])
        e["stages"] = _stages(e["stages"])
        e["status"] = str(e["status"] or "applied").strip().lower()
        out.append(e)
    return out


def _stages(raw) -> List[str]:
    """Stages as "YYYY-MM-DD what" strings, oldest first; accepts strings or {date, stage} items."""
    out = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict):
            text = f"{_day(item.get('date'))} {str(item.get('stage') or '').strip()}".strip()
        else:
            text = " ".join(str(item).split())
        if text:
            out.append(text)
    return sorted(out, key=lambda t: t[:10])


def last_stage(app: dict) -> str:
    """'rejection (20 Nov)' from the latest stage, else the status."""
    if not app["stages"]:
        return app["status"]
    day, _, what = app["stages"][-1].partition(" ")
    return f"{what or app['status']} ({_short(day)})"


def last_news(app: dict) -> Optional[date]:
    """The latest of: applied, the last status change, the last stage."""
    days = []
    for d in [app["applied"], app["updated"]] + [st[:10] for st in app["stages"]]:
        try:
            days.append(date.fromisoformat(d))
        except (TypeError, ValueError):
            pass
    return max(days) if days else None


def archive_days(cfg: dict) -> int:
    try:
        return max(0, int(cfg.get("archive_applications_days", ARCHIVE_DAYS)))
    except (TypeError, ValueError):
        return ARCHIVE_DAYS


def archive(path: Path, days: int, today: Optional[date] = None) -> List[dict]:
    """Archive the open applications (not offers) with no news for `days` days; returns them (the file
    is only written when something changed)."""
    if days <= 0 or not path.exists():
        return []
    today = today or date.today()
    apps, done = read_file(path), []
    for a in apps:
        news = last_news(a)
        if a["status"] in OPEN and a["status"] != "offer" and news and (today - news).days >= days:
            a["status"], a["updated"] = "no answer", today.isoformat()
            a["stages"] = list(a["stages"]) + [f"{today.isoformat()} {ARCHIVED} {days} days"]
            done.append(a)
    if done:
        write_file(path, apps)
    return done


def archived_lately(apps: List[dict], today: Optional[date] = None, within: int = 7) -> List[dict]:
    """Applications archived automatically in the last `within` days (for the weekly email)."""
    today = today or date.today()
    out = []
    for a in apps:
        last = a["stages"][-1] if a["stages"] else ""
        try:
            fresh = (today - date.fromisoformat(last[:10])).days < within
        except ValueError:
            fresh = False
        if a["status"] == "no answer" and ARCHIVED in last and fresh:
            out.append(a)
    return out


def interviewed(app: dict) -> bool:
    return app["status"] in ("interview", "offer") or any(
        w in st.lower() for st in app["stages"] for w in ("interview", "assessment", "offer"))


def find(apps: List[dict], job: Job) -> Optional[dict]:
    """The application for this job: the same link, or the same company with the same / a similar title.
    Applied twice to the same job (e.g. once through a job site, later directly): the latest."""
    company = norm_company(job.company)
    for a in apps:
        if a["url"] and a["url"] == job.url:
            return a
    same = [a for a in apps if company and norm_company(str(a["company"])) == company and (
            norm_title(str(a["title"])) == norm_title(job.title) or similar_titles(str(a["title"]), job.title))]
    return max(same, key=lambda a: a["applied"] or "") if same else None


def _short(day: str) -> str:
    try:
        return date.fromisoformat(day).strftime("%-d %b")
    except ValueError:
        return day or "?"


def note_for(app: dict) -> str:
    """'you applied 2 Dec' or 'you applied 2 Dec (rejected)'."""
    return f"you applied {_short(app['applied'])}" + ("" if app["status"] == "applied" else f" ({app['status']})")


def overview(apps: List[dict], today: Optional[date] = None) -> dict:
    """{"open": [entry + days_quiet + follow_up], "closed": {status: count}, "archived": [entry]}
    for the weekly email."""
    today = today or date.today()
    open_, closed = [], {}
    for a in apps:
        if a["status"] in OPEN:
            news = last_news(a)
            quiet = (today - news).days if news else None
            open_.append(dict(a, days_quiet=quiet,
                              follow_up=quiet is not None and quiet >= FOLLOW_UP_DAYS and a["status"] != "offer"))
        else:
            closed[a["status"]] = closed.get(a["status"], 0) + 1
    open_.sort(key=lambda a: a["applied"])
    return {"open": open_, "closed": closed, "archived": archived_lately(apps, today)}


def summary(apps: List[dict], today: Optional[date] = None) -> dict:
    """Counts for the report and the weekly email."""
    today = today or date.today()
    o = overview(apps, today)
    by_status = {}
    for a in apps:
        by_status[a["status"]] = by_status.get(a["status"], 0) + 1
    firsts = sorted(a["applied"] for a in apps if a["applied"])
    return dict(total=len(apps), since=firsts[0] if firsts else "", by_status=by_status,
                interviewed=sum(1 for a in apps if interviewed(a)),
                follow_up=sum(1 for a in o["open"] if a["follow_up"]))


def summary_line(s: dict) -> str:
    """'Since 1 Nov: 23 applications — 2 interview, 14 rejected, 7 applied (3 to follow up)'."""
    if not s["total"]:
        return "No applications recorded yet"
    order = STATUSES + sorted(set(s["by_status"]) - set(STATUSES))
    parts = [f"{s['by_status'][k]} {k}" for k in order if s["by_status"].get(k)]
    head = (f"Since {_short(s['since'])}: " if s["since"] else "") + \
        f"{s['total']} application{'s' if s['total'] != 1 else ''} — " + ", ".join(parts)
    return head + (f" ({s['follow_up']} to follow up)" if s["follow_up"] else "")


def interview_line(s: dict) -> str:
    return f"Reached an interview or more: {s['interviewed']} of {s['total']} ({round(100 * s['interviewed'] / s['total'])}%)" \
        if s["total"] else ""


def report(apps: List[dict], today: Optional[date] = None) -> List[str]:
    """The --applications output: summary, then one line per application (oldest first)."""
    s = summary(apps, today)
    lines = [summary_line(s)]
    if not apps:
        return lines
    lines += [interview_line(s), ""]
    rows = [(_short(a["applied"]), str(a["company"]), str(a["title"]), a["status"], last_stage(a))
            for a in sorted(apps, key=lambda a: a["applied"])]
    head = ("applied", "company", "role", "status", "last stage")
    widths = [min(max(len(r[i]) for r in rows + [head]), (8, 24, 40, 10, 40)[i]) for i in range(5)]
    for r in [head] + rows:
        lines.append("  ".join(c[:w].ljust(w) for c, w in zip(r, widths)).rstrip())
    return lines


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
    clean = [{k: v for k, v in a.items() if v not in ("", None, []) and k in
              ("company", "title", "url", "applied", "status", "updated", "stages", "notes", "found_by")} for a in apps]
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
    entry = dict(company=company, title=title, url=url, applied=day, status="applied", updated=day,
                 stages=[f"{day} applied"], notes=notes)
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
    day = (today or date.today()).isoformat()
    hits[0]["status"], hits[0]["updated"] = status, day
    hits[0]["stages"] = list(hits[0]["stages"]) + [f"{day} {status}"]
    write_file(path, apps)
    return hits[0]
