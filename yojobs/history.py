"""Run history in the same SQLite file as the seen-jobs memory, for:

  * source health: a source that errors or returns 0 jobs for `failed_runs`
    runs in a row triggers one warning email (and another when it recovers is
    not sent; recovery is listed in the weekly summary)
  * the weekly summary email: runs, jobs checked, jobs emailed, per-source status
  * near misses: jobs that passed every rule except the required words (all_of),
    collected during runs and listed once in the weekly email

Only real runs (--email / scheduled) are recorded; previews leave no trace.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from .filter import NO_AD_TEXT
from .models import Job
from .store import emailed_like, job_key, norm_company, norm_title, same_company

RETRY_DAYS = 14   # near misses without ad text are opened again for this long
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass
class SourceRun:
    source: str
    status: str            # "ok" or "ERROR"
    fetched: int = 0
    recent: int = 0
    matched: int = 0
    seconds: float = 0.0
    error: str = ""
    parts_failed: List[Tuple[str, str]] = field(default_factory=list)  # e.g. [("greenhouse:acme", "HTTPError: 404")]


class History:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        db.executescript(
            """CREATE TABLE IF NOT EXISTS source_runs (
                   run_at TEXT NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL,
                   fetched INTEGER, recent INTEGER, matched INTEGER, seconds REAL, error TEXT);
               CREATE INDEX IF NOT EXISTS source_runs_src ON source_runs(source, run_at);
               CREATE TABLE IF NOT EXISTS near_misses (
                   url TEXT PRIMARY KEY, key TEXT, title TEXT, company TEXT, location TEXT,
                   source TEXT, published TEXT, reason TEXT, found_at TEXT NOT NULL, digested_at TEXT);
               CREATE TABLE IF NOT EXISTS part_failures (
                   run_at TEXT NOT NULL, source TEXT NOT NULL, part TEXT NOT NULL, error TEXT);
               CREATE INDEX IF NOT EXISTS part_failures_src ON part_failures(source, part, run_at);
               CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value TEXT);""")
        # ad text of near misses (added in v0.14.0), so the weekly email can CV-score them
        columns = {row[1] for row in db.execute("PRAGMA table_info(near_misses)")}
        if "description" not in columns:
            db.execute("ALTER TABLE near_misses ADD COLUMN description TEXT")
        if "found_by" not in columns:  # added in v0.16.0
            db.execute("ALTER TABLE near_misses ADD COLUMN found_by TEXT")
        db.commit()

    # --- meta ----------------------------------------------------------------

    def get(self, name: str, default=None):
        row = self.db.execute("SELECT value FROM meta WHERE name = ?", (name,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, name: str, value) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta (name, value) VALUES (?, ?)", (name, json.dumps(value)))
        self.db.commit()

    # --- runs & health -------------------------------------------------------

    def record(self, runs: List[SourceRun], when: Optional[str] = None) -> None:
        when = when or _now()
        self.db.executemany(
            "INSERT INTO source_runs VALUES (?,?,?,?,?,?,?,?)",
            [(when, r.source, r.status, r.fetched, r.recent, r.matched, r.seconds, r.error) for r in runs])
        self.db.executemany(
            "INSERT INTO part_failures VALUES (?,?,?,?)",
            [(when, r.source, part, error) for r in runs for part, error in r.parts_failed])
        cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
        self.db.execute("DELETE FROM source_runs WHERE run_at < ?", (cutoff,))
        self.db.execute("DELETE FROM part_failures WHERE run_at < ?", (cutoff,))
        self.db.commit()

    def failing(self, source: str, failed_runs: int) -> Optional[str]:
        """Why the source looks broken (its last `failed_runs` runs all errored or
        returned nothing), or None if it is fine."""
        rows = self.db.execute(
            "SELECT status, fetched, error FROM source_runs WHERE source = ? ORDER BY run_at DESC LIMIT ?",
            (source, failed_runs)).fetchall()
        if len(rows) < failed_runs:
            return None
        if all(s == "ERROR" for s, _, _ in rows):
            return f"failed the last {failed_runs} runs ({rows[0][2]})"
        if all(s == "ERROR" or not f for s, f, _ in rows):
            return f"returned no jobs in the last {failed_runs} runs (the site may have changed)"
        return None

    def search_stats(self, searches: Dict[str, List[str]], days: int = 7) -> List[dict]:
        """Per search of search-based sources: matches emailed and near misses in the
        last `days`, including configured searches that found nothing.
        `searches` = {source: ["term · place", ...]} from the config."""
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        counts: Dict[Tuple[str, str], List[int]] = {}
        for source, labels in searches.items():
            for label in labels:
                counts[(source, label)] = [0, 0]
        for col, (table, when) in enumerate((("seen", "first_seen"), ("near_misses", "found_at"))):
            for source, found_by, n in self.db.execute(
                    f"SELECT source, found_by, COUNT(*) FROM {table} WHERE found_by IS NOT NULL AND {when} >= ? "
                    f"GROUP BY source, found_by", (since,)):
                counts.setdefault((source, found_by), [0, 0])[col] += n
        return [dict(source=s, search=l, matches=c[0], near=c[1])
                for (s, l), c in sorted(counts.items(), key=lambda kv: (kv[0][0], -kv[1][0], -kv[1][1], kv[0][1]))]

    def last_full_run(self, source: str) -> Optional[datetime]:
        """When the source last ran without being throttled (UTC), or None."""
        throttled = {r for (r,) in self.db.execute(
            "SELECT run_at FROM part_failures WHERE source = ? AND part = 'throttled'", (source,))}
        for (r,) in self.db.execute("SELECT run_at FROM source_runs WHERE source = ? AND status = 'ok' "
                                    "ORDER BY run_at DESC LIMIT 20", (source,)):
            if r not in throttled:
                return datetime.fromisoformat(r)
        return None

    def known_near_miss(self, url: str) -> bool:
        """A near miss already judged. One kept only because its ad text was missing (LinkedIn 429)
        isn't "known" for RETRY_DAYS: sources open it again, and a later run may find it a match."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=RETRY_DAYS)).isoformat()
        return self.db.execute("SELECT 1 FROM near_misses WHERE url = ? AND NOT (reason = ? AND found_at >= ?) LIMIT 1",
                               (url, NO_AD_TEXT, cutoff)).fetchone() is not None

    def runs_today(self, source: str, now: Optional[datetime] = None) -> int:
        """How many times the source ran today (local date), throttled runs included: a site
        that throttled us shouldn't be asked again the same day. (The next day's run still
        looks back far enough: LinkedIn's searches each look back to their own last complete run.)"""
        now = now or datetime.now()
        rows = self.db.execute("SELECT run_at FROM source_runs WHERE source = ? AND status = 'ok' AND run_at >= ?",
                               (source, (datetime.now(timezone.utc) - timedelta(days=2)).isoformat())).fetchall()
        today = now.date()
        return sum(1 for (r,) in rows if datetime.fromisoformat(r).astimezone().date() == today)

    def failing_parts(self, source: str, failed_runs: int) -> Dict[str, str]:
        """Parts of a source (e.g. company boards) that failed in each of the
        source's last `failed_runs` successful runs -> {part: last error}."""
        runs = [r for (r,) in self.db.execute(
            "SELECT run_at FROM source_runs WHERE source = ? AND status = 'ok' ORDER BY run_at DESC LIMIT ?",
            (source, failed_runs))]
        if len(runs) < failed_runs:
            return {}
        marks = ",".join("?" * len(runs))
        rows = self.db.execute(
            f"""SELECT part, COUNT(DISTINCT run_at), MAX(run_at) FROM part_failures
                WHERE source = ? AND run_at IN ({marks}) GROUP BY part""", (source, *runs)).fetchall()
        out = {}
        for part, n, last in rows:
            if n == len(runs):
                err = self.db.execute("SELECT error FROM part_failures WHERE source = ? AND part = ? AND run_at = ?",
                                      (source, part, last)).fetchone()[0]
                out[part] = err
        return out

    def health_changes(self, sources: List[str], failed_runs: int) -> Tuple[Dict[str, str], List[str]]:
        """-> (newly broken {name: reason}, recovered [name]). Names are sources
        ("linkedin") or parts of one ("companies/greenhouse:acme"). 'Newly' = not
        warned about yet; call mark_alerted() once the warning email went out."""
        alerted = set(self.get("alerted_sources", []))
        broken, recovered = {}, []
        for s in sources:
            why = self.failing(s, failed_runs)
            if why and s not in alerted:
                broken[s] = why
            elif not why and s in alerted:
                recovered.append(s)
            parts = self.failing_parts(s, failed_runs)
            for part, error in parts.items():
                name = f"{s}/{part}"
                if name not in alerted:
                    broken[name] = (f"failed the last {failed_runs} runs ({error}); "
                                    f"the board may have moved: check its jobs page and update the config")
            recovered += [a for a in alerted if a.startswith(f"{s}/") and a.split("/", 1)[1] not in parts]
        return broken, recovered

    def mark_alerted(self, broken: List[str], recovered: List[str]) -> None:
        alerted = (set(self.get("alerted_sources", [])) | set(broken)) - set(recovered)
        self.set("alerted_sources", sorted(alerted))

    # --- near misses ---------------------------------------------------------

    def add_near_misses(self, items: List[Tuple[Job, str]]) -> None:
        self.db.executemany(
            "INSERT INTO near_misses (url, key, title, company, location, source, published, reason, found_at,"
            " description, found_by) VALUES (?,?,?,?,?,?,?,?,?,?,?)"
            # a retried near miss that now has its ad text gets the real reason (found_at stays)
            " ON CONFLICT(url) DO UPDATE SET reason = excluded.reason, description = excluded.description"
            f" WHERE near_misses.reason = '{NO_AD_TEXT}' AND excluded.reason != '{NO_AD_TEXT}'",
            [(j.url, job_key(j), j.title, j.company, j.location, j.source,
              j.published.isoformat() if j.published else None, reason, _now(), (j.description or "")[:20000],
              j.found_by or None) for j, reason in items])
        self.db.commit()

    def pending_near_misses(self, limit: int = 60) -> List[dict]:
        """Near misses not listed in a weekly email yet, and never emailed as a match;
        one per company + title (the same job from several portals)."""
        rows = self.db.execute(
            """SELECT url, key, title, company, location, source, published, reason, description FROM near_misses
               WHERE digested_at IS NULL AND key NOT IN (SELECT key FROM seen) AND url NOT IN (SELECT url FROM seen)
               ORDER BY published DESC""").fetchall()
        since = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat(timespec="seconds")
        out, picked = [], []
        for url, key, title, company, location, source, published, reason, description in rows:
            # one per job: "Acme" and "Acme Software" with the same title are one job on two portals
            if any(_same_job(company, title, c, t) for c, t in picked):
                continue
            # emailed as a match under a slightly other company name ("Acme" vs "Acme & Partners")
            if emailed_like(self.db, company or "", title or "", since):
                continue
            picked.append((company, title))
            out.append(dict(url=url, title=title, company=company, location=location or "", source=source,
                            published=published, reason=reason, description=description or ""))
        return out[:limit]

    def mark_digested(self, urls: List[str]) -> None:
        now = _now()
        # the same job from other portals (same key) is done too, so it doesn't come back next week
        self.db.executemany("UPDATE near_misses SET digested_at = ? WHERE digested_at IS NULL AND (url = ? OR key = "
                            "(SELECT key FROM near_misses WHERE url = ?))", [(now, u, u) for u in urls])
        # ... and under a slightly other company name ("Acme" vs "Acme Software")
        done = self.db.execute(f"SELECT company, title FROM near_misses WHERE url IN ({','.join('?' * len(urls))})",
                               urls).fetchall() if urls else []
        if done:
            rest = self.db.execute("SELECT url, company, title FROM near_misses WHERE digested_at IS NULL").fetchall()
            self.db.executemany("UPDATE near_misses SET digested_at = ? WHERE url = ?",
                                [(now, u) for u, c, t in rest if any(_same_job(c, t, dc, dt) for dc, dt in done)])
        # forget near misses after 60 days
        self.db.execute("DELETE FROM near_misses WHERE found_at < ?",
                        ((datetime.now(timezone.utc) - timedelta(days=60)).isoformat(),))
        self.db.commit()

    # --- weekly summary ------------------------------------------------------

    def weekly_due(self, cfg: dict, today: date) -> bool:
        """Due on the configured weekday, or the first run after it (laptop off
        on Monday -> sent on Tuesday), once per week."""
        if not cfg.get("enabled", True):
            return False
        target = WEEKDAYS.index(str(cfg.get("day", "monday")).lower())
        last_target = today - timedelta(days=(today.weekday() - target) % 7)
        last_sent = self.get("weekly_sent_on")
        return last_sent is None or date.fromisoformat(last_sent) < last_target

    def mark_weekly_sent(self, today: date) -> None:
        self.set("weekly_sent_on", today.isoformat())

    def empty_boards(self, days: int = 30, now: Optional[datetime] = None) -> List[dict]:
        """Company boards that have had no jobs at all for `days` or more, oldest first
        (recorded by the companies source under "empty_boards")."""
        now = now or datetime.now(timezone.utc)
        out = []
        for board, since in (self.get("empty_boards", {}) or {}).items():
            try:
                age = (now - datetime.fromisoformat(since)).days
            except (TypeError, ValueError):
                continue
            if age >= days:
                out.append(dict(board=board, since=since, days=age))
        return sorted(out, key=lambda b: -b["days"])

    def week_stats(self, days: int = 7) -> dict:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        runs = self.db.execute("SELECT COUNT(DISTINCT run_at) FROM source_runs WHERE run_at >= ?", (since,)).fetchone()[0]
        emailed = self.db.execute("SELECT COUNT(*) FROM seen WHERE first_seen >= ?", (since,)).fetchone()[0]
        per_run = self.db.execute(
            "SELECT AVG(total) FROM (SELECT SUM(fetched) total FROM source_runs WHERE run_at >= ? GROUP BY run_at)",
            (since,)).fetchone()[0]
        sources = []
        for source, n, errors, avg_fetched, matched, last_ok in self.db.execute(
                """SELECT source, COUNT(*), SUM(status = 'ERROR'), AVG(CASE WHEN status = 'ok' THEN fetched END),
                          SUM(matched), MAX(CASE WHEN status = 'ok' AND fetched > 0 THEN run_at END)
                   FROM source_runs WHERE run_at >= ? GROUP BY source ORDER BY source""", (since,)):
            sources.append(dict(source=source, runs=n, errors=errors or 0, avg_fetched=round(avg_fetched or 0),
                                matched=matched or 0, last_ok=last_ok))
        parts = [dict(source=s, part=p, failed=n, last_error=e) for s, p, n, e in self.db.execute(
            """SELECT f.source, f.part, COUNT(DISTINCT f.run_at),
                      (SELECT error FROM part_failures g WHERE g.source = f.source AND g.part = f.part
                       ORDER BY run_at DESC LIMIT 1)
               FROM part_failures f WHERE f.run_at >= ? GROUP BY f.source, f.part ORDER BY f.source, f.part""",
            (since,))]
        runs_per_source = {s["source"]: s["runs"] - s["errors"] for s in sources}
        for p in parts:
            p["runs"] = runs_per_source.get(p["source"], p["failed"])
        return dict(runs=runs, emailed=emailed, jobs_per_run=round(per_run or 0), sources=sources,
                    parts=parts, alerted=self.get("alerted_sources", []), empty=self.empty_boards())


def _same_job(company_a, title_a, company_b, title_b) -> bool:
    """Near misses of one job: related company names and the same title ("Acme" and "Acme Software";
    similar titles stay apart: "EM, Agentic Platform" and "EM, FDE Agentic Platform" can be two jobs)."""
    return same_company(norm_company(company_a or ""), norm_company(company_b or "")) and \
        norm_title(title_a or "") == norm_title(title_b or "")
