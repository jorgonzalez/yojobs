"""`--applications --html`: your applications as one HTML page (config/applications.html, personal,
git-ignored), oldest first, with every stage and whether yojobs had emailed you the job.

"Found by" comes from what yojobs showed you (`records()`: the jobs it emailed, and the near misses
listed in a weekly email): the same link, or the same company
with the same / a similar title, emailed on or before the day you applied. `found_by: yojobs | outside`
on an application overrides that guess (e.g. a repost under another company name); `notes` show too.
The page needs no network: one file, inline styles and script, light and dark; click a
header to sort by that column.
"""
from __future__ import annotations

import html
from datetime import date
from typing import Iterable, List, Optional, Tuple

from . import applications as ap
from .store import norm_company, norm_title, similar_titles

FILE = "applications.html"
Seen = Tuple[str, str, str, str, str]   # url, company, title, first_seen, source


def records(db) -> List[Seen]:
    """What yojobs showed you: the jobs it emailed, and the near misses listed in a weekly email
    (dated by that email, labelled "weekly near miss")."""
    return db.execute("SELECT url, company, title, first_seen, source FROM seen UNION ALL "
                      "SELECT url, company, title, digested_at, 'weekly near miss, ' || source FROM near_misses "
                      "WHERE digested_at IS NOT NULL AND digested_at != ''").fetchall()


def found_by(app: dict, seen: Iterable[Seen]) -> Tuple[str, str]:
    """("yojobs" | "outside", why) for one application."""
    rows = list(seen)
    given = str(app.get("found_by") or "").strip().lower()
    if given in ("yojobs", "outside"):
        return given, ""
    applied = app["applied"]
    company = norm_company(str(app["company"]))
    for url, comp, title, first, source in sorted(rows, key=lambda r: r[3]):
        day = (first or "")[:10]
        if applied and day > applied:
            continue
        same_link = bool(app["url"]) and url == app["url"]
        same_job = company and norm_company(comp or "") == company and (
            norm_title(str(app["title"])) == norm_title(title or "") or similar_titles(str(app["title"]), title or ""))
        if same_link or same_job:
            return "yojobs", f"emailed {ap._short(day)}" + (f" ({source})" if source else "")
    firsts = sorted((r[3] or "")[:10] for r in rows if r[3])
    if applied and firsts and applied < firsts[0]:
        return "outside", f"before yojobs' first record ({ap._short(firsts[0])})"
    return "outside", ""


def _esc(value) -> str:
    return html.escape(str(value or ""))


def _long(day: str) -> str:
    try:
        return date.fromisoformat(day).strftime("%-d %b %Y")
    except ValueError:
        return _esc(day) or "—"


def page(apps: List[dict], seen: Iterable[Seen] = (), today: Optional[date] = None) -> str:
    today = today or date.today()
    seen = list(seen)
    s = ap.summary(apps, today)
    rows, via = [], 0
    for n, a in enumerate(sorted(apps, key=lambda a: (a["applied"] or "9999", str(a["company"]))), 1):
        how, why = found_by(a, seen)
        via += how == "yojobs"
        status = a["status"]
        css = status.replace(" ", "-")
        quiet = ""
        if status == "applied" and a["applied"]:
            try:
                quiet = f'<div class=sub>{(today - date.fromisoformat(a["applied"])).days} days, no answer</div>'
            except ValueError:
                pass
        title = _esc(a["title"]) or "<span class=sub>(role unknown)</span>"
        if a["url"]:
            title = f'<a href="{_esc(a["url"])}">{title}</a>'
        notes = f'<div class=sub>{_esc(a["notes"])}</div>' if a["notes"] else ""
        stages = "".join(f"<li>{_esc(st)}</li>" for st in a["stages"])
        order = ap.STATUSES.index(status) if status in ap.STATUSES else len(ap.STATUSES)
        rows.append(
            f'<tr class="st-{css}"><td class=num data-sort="{n}">{n}</td>'
            f'<td class=date data-sort="{_esc(a["applied"])}">{_long(a["applied"])}</td>'
            f'<td data-sort="{_esc(str(a["company"]).lower())}"><b>{_esc(a["company"])}</b></td>'
            f'<td data-sort="{_esc(str(a["title"]).lower())}">{title}{notes}</td>'
            f'<td data-sort="{order}"><span class="badge {css}">{_esc(status)}</span>{quiet}</td>'
            f'<td class=date data-sort="{_esc(a["updated"])}">{_long(a["updated"])}</td>'
            f'<td data-sort="{len(a["stages"])}"><ol>{stages}</ol></td>'
            f'<td data-sort="{how}"><span class="src {how}">{"yojobs" if how == "yojobs" else "outside yojobs"}</span>'
            f'<div class=sub>{_esc(why)}</div></td></tr>')
    meta = _esc(ap.summary_line(s))
    if apps:
        meta += f" · {_esc(ap.interview_line(s))} · {via} found through yojobs, {len(apps) - via} outside it"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Your applications</title>
<style>
:root {{ color-scheme: light dark; --bg:#fbfaf8; --fg:#1d1d1f; --mute:#6b6b70; --line:#e4e2dd; --card:#fff; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#17171a; --fg:#ececef; --mute:#9a9aa2; --line:#2e2e33; --card:#1f1f23; }} }}
body {{ font: 14px/1.45 -apple-system, system-ui, sans-serif; background: var(--bg); color: var(--fg); margin: 2rem; }}
h1 {{ font-size: 1.4rem; margin: 0 0 .3rem; }} p.meta {{ color: var(--mute); margin: 0 0 1.2rem; }}
table {{ border-collapse: collapse; width: 100%; background: var(--card); border: 1px solid var(--line); }}
th, td {{ text-align: left; vertical-align: top; padding: .55rem .7rem; border-bottom: 1px solid var(--line); }}
th {{ position: sticky; top: 0; background: var(--card); font-size: .78rem; text-transform: uppercase;
      letter-spacing: .04em; color: var(--mute); }}
th {{ cursor: pointer; user-select: none; }} th:hover {{ color: var(--fg); }}
th.asc::after {{ content: " ▲"; }} th.desc::after {{ content: " ▼"; }}
td.num {{ color: var(--mute); }} td.date {{ white-space: nowrap; }}
ol {{ margin: 0; padding-left: 1.1rem; }} li {{ margin: .1rem 0; }}
.sub {{ color: var(--mute); font-size: .82rem; margin-top: .2rem; }}
a {{ color: inherit; text-decoration-color: var(--mute); }}
.badge, .src {{ display: inline-block; padding: .1rem .5rem; border-radius: 999px; font-size: .8rem;
               font-weight: 600; white-space: nowrap; }}
.badge.interview, .badge.offer {{ background: #c3ecce; color: #0a6630; }}
.badge.applied {{ background: #cddcf5; color: #163f86; }}
.badge.rejected {{ background: #f3d3d3; color: #8b1f1f; }}
.badge.withdrawn {{ background: #eeeceb; color: #6b6460; }}
@media (prefers-color-scheme: dark) {{
  .badge.interview, .badge.offer {{ background: #1d4a2e; color: #b4eac6; }}
  .badge.applied {{ background: #1d3763; color: #c4d7fa; }}
  .badge.rejected {{ background: #552020; color: #f2c2c2; }}
}}
.badge.no-answer {{ background: #fbefd9; color: #8a5a07; }}
.src.yojobs {{ background: #ece4fb; color: #5a32a3; }} .src.outside {{ border: 1px solid var(--line); color: var(--mute); }}
tr.st-rejected td, tr.st-withdrawn td {{ opacity: .8; }}
</style></head><body>
<h1>Your applications</h1>
<p class="meta">{meta} · as of {today:%-d %b %Y} · oldest first · from config/applications.yaml</p>
<table id="apps"><thead><tr><th data-type=num>#</th><th>Applied</th><th>Company</th><th>Role</th>
<th data-type=num>Status</th><th>Last update</th><th data-type=num>Stages</th><th>Found by</th></tr></thead><tbody>
{chr(10).join(rows)}
</tbody></table>
<script>
// click a header to sort by it; click again to reverse (dates are ISO, status in pipeline order)
document.querySelectorAll("#apps th").forEach((th, col) => th.addEventListener("click", () => {{
  const body = document.querySelector("#apps tbody"), num = th.dataset.type === "num";
  const dir = th.classList.contains("asc") ? -1 : 1;
  document.querySelectorAll("#apps th").forEach(h => h.classList.remove("asc", "desc"));
  th.classList.add(dir === 1 ? "asc" : "desc");
  const key = tr => tr.children[col].dataset.sort || "";
  [...body.rows].sort((a, b) => {{
    const x = key(a), y = key(b);
    return dir * (num ? Number(x) - Number(y) : x.localeCompare(y)) || a.rowIndex - b.rowIndex;
  }}).forEach(tr => body.appendChild(tr));
}}));
</script></body></html>
"""
