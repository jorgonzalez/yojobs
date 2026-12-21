"""The weekly summary email: is yojobs alive, how is each source doing, and the
near misses of the week (jobs that failed only the required words, e.g. a
platform leadership job whose ad never mentions Kubernetes).

config.yaml:
  weekly:
    enabled: true
    day: monday          # sent with the first scheduled run on/after this day
    near_misses: true

Send it now with:  python -m yojobs --weekly          (print only)
                   python -m yojobs --weekly --email  (send)
"""
from __future__ import annotations

import html
from datetime import datetime
from typing import List, Tuple

from . import applications
from .history import History
from .store import norm_company, similar_titles
from .mailer import _match_html, match_line


def _when(iso: str) -> str:
    if not iso:
        return "never"
    return datetime.fromisoformat(iso).astimezone().strftime("%a %d %b %H:%M")


def search_labels(sources_cfg: dict) -> dict:
    """{source: ["term · place", ...]} for the enabled search-based sources, in the
    same wording the sources record as found_by."""
    out = {}
    for source in ("linkedin", "indeed", "stepstone", "remotecom"):
        scfg = sources_cfg.get(source) or {}
        if not scfg.get("enabled", True) or not scfg.get("searches"):
            continue
        labels = []
        for s in scfg["searches"]:
            if source == "remotecom":
                label = f"{s['term']} · remote.com"
            elif source == "stepstone":
                if s.get("remote") or not s.get("location"):
                    continue
                label = f"{s['term']} · {s['location']}"
            else:
                place = s.get("location") or ("anywhere" if source == "linkedin" else scfg.get("country", "Germany"))
                label = f"{s['term']} · {place}{' (remote)' if s.get('remote') else ''}"
            if label not in labels:
                labels.append(label)
        out[source] = labels
    # the stapply dataset: one "search" per slice (found_by = the slice)
    st = sources_cfg.get("stapply") or {}
    if "stapply" in sources_cfg and st.get("enabled", True):
        from .sources.stapply import DEFAULT_SLICES
        out["stapply"] = list(st.get("slices") or DEFAULT_SLICES)
    # freehire: one "search" per title search × place
    fh = sources_cfg.get("freehire") or {}
    if "freehire" in sources_cfg and fh.get("enabled", True):
        from .sources.freehire import search_labels as freehire_labels
        out["freehire"] = freehire_labels(fh)
    return out


def _one_per_job(near: List[dict]) -> Tuple[List[dict], List[dict]]:
    """-> (kept, repeats): the same company with a near-identical title (as for alerts) is one job."""
    kept, repeats = [], []
    for n in near:
        company = norm_company(n["company"])
        if company and any(norm_company(k["company"]) == company and similar_titles(n["title"], k["title"])
                           for k in kept):
            repeats.append(n)
        else:
            kept.append(n)
    return kept, repeats


def build(history: History, cfg: dict, score=None, searches=None, discoveries=None,
          keep=None, flag=None, is_open=None, apps=None, apps_summary=None) -> Tuple[str, str, str, List[str]]:
    """-> (subject, text, html, near-miss urls done). `keep(near)` re-checks a stored near
    miss against today's rules; dropped ones and repeats aren't listed or scored, but are
    returned with the listed ones, so they're marked done too. `score(near)` may add a CV
    match ("match") to near misses; scored ones are then listed best first. `flag(company)`
    may return a label (company_lists, action: warn) shown with the near miss. `is_open(url)` (liveness)
    says whether the ad is still listed: False drops it (marked done), None keeps it. `apps` is
    applications.overview(): the open applications are listed, with "follow up?" when quiet;
    `apps_summary` (applications.summary()) adds the counts above them."""
    st = history.week_stats()
    near = history.pending_near_misses() if cfg.get("near_misses", True) else []
    dropped = [n for n in near if keep and not keep(n)]
    near, repeats = _one_per_job([n for n in near if n not in dropped])
    dropped += repeats
    closed = [n for n in near if is_open and is_open(n["url"]) is False]  # the ad is gone already
    near = [n for n in near if n not in closed]
    dropped += closed
    for n in near if flag else []:  # company_lists with action: warn
        label = flag(n["company"])
        if label:
            n["reason"] = f"{n['reason']} · ⚠ {label}"
    if near and score:
        score(near)
        near.sort(key=lambda n: -(n.get("match") or {}).get("score", -1))
    alerted = set(st["alerted"])
    broken = [s for s in st["sources"] if s["source"] in alerted]
    parts = st["parts"]
    empty = st.get("empty") or []
    apps = apps or {"open": [], "closed": {}}
    follow = [a for a in apps["open"] if a["follow_up"]]

    subject = (f"yojobs weekly: {st['runs']} runs, {st['emailed']} jobs emailed"
               + (f", {len(near)} near misses" if near else "")
               + (f", {len(broken)} source problem{'s' if len(broken) != 1 else ''}" if broken else "")
               + (f", {len(parts)} failing board{'s' if len(parts) != 1 else ''}" if parts else "")
               + (f", {len(empty)} empty board{'s' if len(empty) != 1 else ''}" if empty else "")
               + (f", {len(follow)} to follow up" if follow else ""))

    # --- plain text ---
    t = [f"Last 7 days: {st['runs']} runs, ~{st['jobs_per_run']:,} jobs checked per run, "
         f"{st['emailed']} jobs emailed.", ""]
    if broken:
        t += ["Sources with problems: " + ", ".join(s["source"] for s in broken), ""]
    counts = [applications.summary_line(apps_summary), applications.interview_line(apps_summary)] \
        if apps_summary and apps_summary["total"] else []
    if counts:
        t += counts + ([""] if not apps["open"] else [])
    if apps["open"]:
        t += [f"Open applications ({len(apps['open'])})" + _closed_text(apps["closed"]) + ":"]
        t += [f"  - {a['company']} — {a['title']}: {a['status']} since {_short_day(a['updated'])}"
              + (f", {a['days_quiet']} days without news — follow up?" if a["follow_up"] else "") for a in apps["open"]]
        t.append("")
    if apps.get("archived"):
        t += [f"Archived this week ({len(apps['archived'])}), no news for a long time:"]
        t += [f"  - {a['company']} — {a['title']}: {a['stages'][-1][11:]}" for a in apps["archived"]]
        t.append("")
    if near:
        t += [f"Near misses ({len(near)}): passed every rule except the required words. Worth a look:"
              + (f" ({len(closed)} more already closed, not listed)" if closed else ""), ""]
        for n in near:
            date = n["published"][:10] if n["published"] else "?"
            t += [f"- {n['title']} — {n['company']}", f"    {n['location'][:80]} · {n['source']} {date} · {n['reason']}"]
            if n.get("match"):
                t.append(f"    {match_line(n['match'])}")
            t.append(f"    {n['url']}")
        t.append("")
    if parts:
        t += [f"Company boards that failed this week ({len(parts)}): check the jobs page, update or remove the entry:"]
        t += [f"  {p['part']:32} failed {p['failed']} of {p['runs']} runs  ({p['last_error'][:70]})" for p in parts]
        t.append("")
    if empty:
        t += [f"Company boards with no jobs for 30+ days ({len(empty)}): the company may have moved to another",
              "job system. Check its jobs page, then update or remove the entry in config/companies.yaml:"]
        t += [f"  {b['board']:32} empty since {_since(b['since'])} ({b['days']} days)" for b in empty]
        t.append("")
    found = discoveries or []
    if found:
        t += [f"Companies hiring for your profile with a public job board ({len(found)}). To watch them, add the",
              "board to config/companies.yaml (system: [id, ...]):"]
        t += [f"  {d['board'].split(':')[0]}: {d['board'].split(':', 1)[1]:28}  {d['company']} (e.g. {d['example'][:50]})"
              for d in found]
        t.append("")
    stats = history.search_stats(searches) if searches else []
    if stats:
        t += ["Searches, last 7 days (matches emailed / near misses; 0/0 = candidates to drop):"]
        for source in dict.fromkeys(s["source"] for s in stats):
            t.append(f"  {source}:")
            t += [f"    {s['matches']:>3} / {s['near']:<3} {s['search']}" for s in stats if s["source"] == source]
        t.append("")
    t += ["Sources:", f"  {'source':20} {'runs':>4} {'errors':>6} {'jobs/run':>8} {'matched':>7}  last good run"]
    for s in st["sources"]:
        flag = " !" if s["source"] in alerted else ""
        t.append(f"  {s['source']:20} {s['runs']:>4} {s['errors']:>6} {s['avg_fetched']:>8} {s['matched']:>7}  "
                 f"{_when(s['last_ok'])}{flag}")

    # --- html ---
    e = html.escape
    cell = 'style="padding:3px 8px;border-bottom:1px solid #eee;font-size:12px"'
    rows = "".join(
        f'<tr style="{"background:#fff7ed;color:#9a3412" if s["source"] in alerted else ""}">'
        f'<td {cell}>{e(s["source"])}</td><td {cell} align="right">{s["runs"]}</td>'
        f'<td {cell} align="right">{s["errors"]}</td><td {cell} align="right">{s["avg_fetched"]:,}</td>'
        f'<td {cell} align="right">{s["matched"]}</td><td {cell}>{e(_when(s["last_ok"]))}</td></tr>'
        for s in st["sources"])
    near_html = "".join(
        f'<li style="margin-bottom:8px"><a href="{e(n["url"])}" style="font-weight:600;color:#1a1a1a">{e(n["title"])}</a>'
        f' — {e(n["company"])}<br><span style="font-size:12px;color:#666">{e(n["location"][:80])} · '
        f'{e(n["source"])} {e((n["published"] or "")[:10])} · <span style="color:#b45309">{e(n["reason"])}</span>'
        f'</span>{_match_html(n["match"]) if n.get("match") else ""}</li>' for n in near)
    body = (
        '<div style="font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;max-width:680px">'
        f'<p style="font-size:14px">Last 7 days: <b>{st["runs"]}</b> runs, ~<b>{st["jobs_per_run"]:,}</b> jobs checked '
        f'per run, <b>{st["emailed"]}</b> jobs emailed.</p>'
        + (f'<p style="font-size:13px;color:#9a3412">Sources with problems: '
           f'{e(", ".join(s["source"] for s in broken))}</p>' if broken else "")
        + (f'<h3 style="font-size:15px;margin:18px 0 4px">Applications</h3><p style="font-size:13px;margin:0 0 6px">'
           + "<br>".join(e(c) for c in counts) + "</p>" if counts else "")
        + (f'<h3 style="font-size:15px;margin:18px 0 4px">Open applications ({len(apps["open"])})</h3>'
           + (f'<p style="font-size:12px;color:#666;margin:0 0 6px">{e(_closed_text(apps["closed"]).strip(" ()"))}</p>'
              if apps["closed"] else "")
           + '<ul style="font-size:13px;padding-left:18px">'
           + "".join(f'<li>{_link(a)}: {e(a["status"])} since {e(_short_day(a["updated"]))}'
                     + (f' — <b style="color:#b45309">{a["days_quiet"]} days without news, follow up?</b>'
                        if a["follow_up"] else "") + "</li>" for a in apps["open"])
           + "</ul>" if apps["open"] else "")
        + (f'<h3 style="font-size:15px;margin:18px 0 4px">Archived this week ({len(apps["archived"])})</h3>'
           '<ul style="font-size:13px;padding-left:18px">'
           + "".join(f'<li>{_link(a)}: {e(a["stages"][-1][11:])}</li>' for a in apps["archived"])
           + "</ul>" if apps.get("archived") else "")
        + (f'<h3 style="font-size:15px;margin:18px 0 4px">Near misses ({len(near)})</h3>'
           f'<p style="font-size:12px;color:#666;margin:0 0 8px">Passed every rule except the required words. '
           f'Worth a look: recruiters often leave them out.'
           + (f' {len(closed)} more already closed, not listed.' if closed else "")
           + f'</p><ul style="padding-left:18px">{near_html}</ul>'
           if near else "")
        + (f'<h3 style="font-size:15px;margin:18px 0 4px">Company boards that failed this week ({len(parts)})</h3>'
           f'<p style="font-size:12px;color:#666;margin:0 0 6px">Check the jobs page, then update or remove the '
           f'entry in config.yaml.</p><ul style="font-size:12px;padding-left:18px">'
           + "".join(f'<li><b>{e(p["part"])}</b>: failed {p["failed"]} of {p["runs"]} runs '
                     f'<span style="color:#888">({e(p["last_error"][:90])})</span></li>' for p in parts)
           + "</ul>" if parts else "")
        + (f'<h3 style="font-size:15px;margin:18px 0 4px">Company boards with no jobs for 30+ days ({len(empty)})</h3>'
           f'<p style="font-size:12px;color:#666;margin:0 0 6px">The company may have moved to another job system. '
           f'Check its jobs page, then update or remove the entry in config/companies.yaml.</p>'
           f'<ul style="font-size:12px;padding-left:18px">'
           + "".join(f'<li><b>{e(b["board"])}</b>: empty since {e(_since(b["since"]))} ({b["days"]} days)</li>'
                     for b in empty)
           + "</ul>" if empty else "")
        + (f'<h3 style="font-size:15px;margin:18px 0 4px">Companies with a public job board ({len(found)})</h3>'
           f'<p style="font-size:12px;color:#666;margin:0 0 6px">They hire for your profile (from your matches and '
           f'near misses). To watch them, add the board to config/companies.yaml.</p><ul style="font-size:12px;padding-left:18px">'
           + "".join(f'<li><code>{e(d["board"].split(":")[0])}: {e(d["board"].split(":", 1)[1])}</code> — {e(d["company"])} '
                     f'<span style="color:#888">(e.g. {e(d["example"][:60])})</span></li>' for d in found)
           + "</ul>" if found else "")
        + (f'<h3 style="font-size:15px;margin:18px 0 4px">Searches, last 7 days</h3>'
           f'<p style="font-size:12px;color:#666;margin:0 0 6px">Matches emailed / near misses per search; '
           f'0 / 0 are candidates to drop.</p><table style="border-collapse:collapse">'
           + "".join(f'<tr style="{"color:#999" if not (s["matches"] or s["near"]) else ""}">'
                     f'<td {cell}>{e(s["source"])}</td><td {cell}>{e(s["search"])}</td>'
                     f'<td {cell} align="right">{s["matches"]}</td><td {cell} align="right">{s["near"]}</td></tr>'
                     for s in stats) + "</table>" if stats else "")
        + '<h3 style="font-size:15px;margin:18px 0 4px">Sources</h3>'
        f'<table style="border-collapse:collapse"><tr><th {cell} align="left">source</th><th {cell}>runs</th>'
        f'<th {cell}>errors</th><th {cell}>jobs/run</th><th {cell}>matched</th><th {cell} align="left">last good run</th>'
        f'</tr>{rows}</table></div>')
    return subject, "\n".join(t), body, [n["url"] for n in near + dropped]


def _since(iso: str) -> str:
    """"2026-11-12T06:31:00+00:00" -> "12 Nov"."""
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%-d %b")
    except (TypeError, ValueError):
        return "?"


def _short_day(day: str) -> str:
    """"2026-12-02" -> "2 Dec"."""
    try:
        return datetime.fromisoformat(day).strftime("%-d %b")
    except (TypeError, ValueError):
        return day or "?"


def _closed_text(closed: dict) -> str:
    """{"rejected": 2} -> " (also 2 rejected)"."""
    return f" (also {', '.join(f'{n} {s}' for s, n in sorted(closed.items()))})" if closed else ""


def _link(a: dict) -> str:
    label = html.escape(f"{a['company']} — {a['title']}")
    return f'<a href="{html.escape(a["url"])}">{label}</a>' if a.get("url") else label
