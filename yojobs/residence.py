"""Where a remote job's candidate must live, from the ad text.

Job boards often label a job only broadly ("Remote, Europe") while the ad narrows it:
"Our preference is for this role to be based either in-office or remote in the UK",
"Candidates must be located in the US", "Remote (UK only)", "remote-first within Canada",
"legally entitled to work in Canada". `lives_elsewhere()` finds
such phrases and says whether they name only places outside the allowed ones.

Only phrases about where the candidate or the role must be count. "Headquartered in
London" or "offices across Europe and the US" say where the company is, and are
ignored. A stated preference counts as a limit (the user's choice).
"""
from __future__ import annotations

import re
from typing import Callable

# Places a remote job may be limited to. Names match in any case; abbreviations only in
# capitals ("US", never the word "us"). Allowed places (from the profile) are checked first.
_NAMES = [
    "United Kingdom", "Great Britain", "England", "Scotland", "Wales", "Northern Ireland", "Britain",
    "London", "Manchester", "Edinburgh",
    "United States", "North America", "America", "Canada", "Mexico", "Brazil", "Argentina",
    "Latin America", "South America", "New York", "San Francisco", "Toronto",
    "Ireland", "Dublin", "Netherlands", "Amsterdam", "Belgium", "France", "Paris", "Spain",
    "Madrid", "Barcelona", "Portugal", "Lisbon", "Italy", "Poland", "Warsaw", "Sweden",
    "Stockholm", "Denmark", "Copenhagen", "Norway", "Finland", "Switzerland", "Zurich",
    "Austria", "Vienna", "Czech Republic", "Czechia", "Prague", "Romania", "Greece", "Estonia",
    "Lithuania", "Latvia", "Hungary", "Bulgaria", "Croatia", "Serbia", "Ukraine", "Turkey",
    "Cyprus", "Malta", "Israel", "Tel Aviv", "India", "Bangalore", "Singapore", "Japan",
    "Australia", "Sydney", "New Zealand", "Asia", "Africa", "South Africa", "Nigeria",
    "Philippines", "Middle East", "Dubai",
]
_ABBREVIATIONS = ["UK", "U.K.", "US", "U.S.", "USA", "U.S.A.", "LATAM", "APAC", "UAE", "NYC"]


def _alternatives(words):
    return "|".join(re.escape(w).replace(r"\ ", r"[\s-]+") for w in sorted(words, key=len, reverse=True))


_PLACE = re.compile(rf"(?<!\w)(?:(?i:{_alternatives(_NAMES)})|{_alternatives(_ABBREVIATIONS)})(?!\w)")

_WHERE = r"(?:located|based|living|resident|residing|reside|live|work(?:ing)?)"
# a phrase that says where the candidate / the role must be; the place follows it
_LEAD_IN = re.compile(
    r"\bremote(?:ly|[\s-]+first)?\s+(?:in|from|within)\b"
    r"|\b(?:legally\s+)?(?:entitled|eligible|authori[sz]ed|permitted)\s+to\s+(?:live\s+and\s+)?work\s+(?:in|within)\b"
    rf"|\b(?:must|need(?:s)?\s+to|should|required\s+to|ha(?:s|ve)\s+to)\s+(?:be\s+)?{_WHERE}\s+(?:in|within|from)\b"
    rf"|\b(?:candidates?|applicants?|you)\s+(?:who\s+are\s+|must\s+be\s+|should\s+be\s+)?{_WHERE}\s+(?:in|within)\b"
    rf"|\byou(?:'ll|\s+will)\s+be\s+{_WHERE}\s+(?:in|from|out\s+of)\b"
    r"|\b(?:open|available)\s+(?:only\s+)?to\s+(?:candidates|applicants|people|residents|those)\s+"
    rf"(?:{_WHERE}\s+|who\s+(?:live|reside)\s+)?(?:in|within|from)\b"
    r"|\b(?:this|the)\s+(?:role|position|job)\s+(?:is|will\s+be|must\s+be|needs\s+to\s+be)\s+"
    r"(?:located|based|remote)\s+(?:in|within|out\s+of)\b"
    r"|\bfor\s+this\s+(?:role|position)\s+to\s+(?:be\s+)?based\b"
    r"|\bresidents?\s+of\b",
    re.IGNORECASE)
# ... or follows the place: "UK only", "(US-only)", "UK-based candidates"
_TAIL = re.compile(
    rf"(?:{_PLACE.pattern})[\s-]+(?:only\b|based\s+(?:candidates|applicants|role|position|hire|only)\b)")

_SENTENCE = re.compile(r"(?<=[.!?;•\n])\s+|\n")
_SPAN = 120  # how far after a lead-in phrase its places may be


def requirements(text: str) -> list:
    """The parts of the ad that say where the candidate or role must be."""
    found = []
    for sentence in _SENTENCE.split(text or ""):
        for m in _LEAD_IN.finditer(sentence):
            found.append(sentence[m.end(): m.end() + _SPAN])
        found += [m.group(0) for m in _TAIL.finditer(sentence)]
    return found


def lives_elsewhere(text: str, allowed: Callable[[str], bool]) -> str:
    """The place the ad limits the job to, if every limit it states is outside the
    allowed places (`allowed(phrase)` says whether a phrase names one); otherwise ""."""
    parts = requirements(text)
    if any(allowed(p) for p in parts):
        return ""  # "remote in the UK or Germany": one allowed place is enough
    for p in parts:
        m = _PLACE.search(p)
        if m:
            return m.group(0)
    return ""
