"""Is a job ad still open? Asked through the hiring system's public API, for the systems yojobs already
reads (Greenhouse, Lever, Ashby, Personio); no job pages, no browser.

    is_open(url) -> True (still listed) | False (gone) | None (can't tell: another site, or an error)

Only a clear answer counts as closed: Greenhouse / Lever answering 404 for the job, or an Ashby /
Personio board that answers but no longer lists it. Anything else is None, and callers keep the job.
Each Ashby / Personio board is fetched once per Checker. Idea from career-ops' liveness check.
"""
from __future__ import annotations

import re
import time
import urllib.error
import xml.etree.ElementTree as ET
from typing import Callable, Dict, Optional, Set

from .http import get_bytes, get_json

_GREENHOUSE = re.compile(r"^https?://(?:job-boards|boards)(\.eu)?\.greenhouse\.io/([^/?#]+)/jobs/(\d+)")
_LEVER = re.compile(r"^https?://jobs(\.eu)?\.lever\.co/([^/?#]+)/([0-9a-f-]{36})")
_ASHBY = re.compile(r"^https?://jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})", re.I)
_PERSONIO = re.compile(r"^https?://([a-z0-9-]+)\.jobs\.personio\.(de|com)/job/(\d+)", re.I)

GH_JOB = "https://{}/v1/boards/{}/jobs/{}"
LEVER_JOB = "https://api{}.lever.co/v0/postings/{}/{}"
ASHBY_BOARD = "https://api.ashbyhq.com/posting-api/job-board/{}"
PERSONIO_FEED = "https://{}.jobs.personio.{}/xml"


def _ashby_ids(board: dict) -> Set[str]:
    """The posting ids a board lists (its "id", and the last part of its jobUrl)."""
    ids = set()
    for j in board.get("jobs", []):
        ids.add(str(j.get("id") or "").lower())
        ids.add(str(j.get("jobUrl") or "").rstrip("/").rsplit("/", 1)[-1].lower())
    return ids - {""}


def _not_found(exc: BaseException) -> bool:
    return isinstance(exc, urllib.error.HTTPError) and exc.code == 404


class Checker:
    def __init__(self, pause: float = 1.0, json_get: Callable = get_json, bytes_get: Callable = get_bytes):
        self.pause, self.json_get, self.bytes_get = pause, json_get, bytes_get
        self.boards: Dict[str, Optional[Set[str]]] = {}   # "ashby:<board>" -> ids listed (None = no answer)

    def _wait(self) -> None:
        if self.pause:
            time.sleep(self.pause)

    def _single(self, url: str) -> Optional[bool]:
        """A job asked for by its id: 404 = gone."""
        self._wait()
        try:
            self.json_get(url)
            return True
        except Exception as exc:
            return False if _not_found(exc) else None

    def _listed(self, key: str, load: Callable[[], Set[str]], job_id: str) -> Optional[bool]:
        if key not in self.boards:
            self._wait()
            try:
                self.boards[key] = load()
            except Exception:
                self.boards[key] = None
        ids = self.boards[key]
        return None if ids is None else job_id in ids

    def is_open(self, url: str) -> Optional[bool]:
        url = (url or "").strip()
        m = _GREENHOUSE.match(url)
        if m:
            host = "boards-api.greenhouse.io" if not m.group(1) else "boards.eu.greenhouse.io"
            return self._single(GH_JOB.format(host, m.group(2), m.group(3)))
        m = _LEVER.match(url)
        if m:
            return self._single(LEVER_JOB.format(m.group(1) or "", m.group(2), m.group(3)))
        m = _ASHBY.match(url)
        if m:
            board = m.group(1)
            return self._listed(f"ashby:{board.lower()}", lambda: _ashby_ids(self.json_get(ASHBY_BOARD.format(board))),
                                m.group(2).lower())
        m = _PERSONIO.match(url)
        if m:
            name, tld = m.group(1).lower(), m.group(2).lower()
            return self._listed(f"personio:{name}.{tld}", lambda: {
                (pos.findtext("id") or "").strip()
                for pos in ET.fromstring(self.bytes_get(PERSONIO_FEED.format(name, tld))).iter("position")
            }, m.group(3))
        return None
