"""The role's level as the ad states it: an individual-contributor role, or one that manages managers.

Titles hide it ("Lead Platform Engineer" is an IC role at Scout24, "Tech Operations Lead" leads team
leads at Riverty), but ads usually say it outright:
  IC:          "This is an individual-contributor role", "no direct reports"
  second-line: "experience leading leaders", "managing Engineering Managers", "manager of managers",
               "Your reports are Engineering Managers", "running several teams through their leads"

Only explicit wording counts; "work closely with Engineering Managers" or "6 direct reports" don't.
The result is a note in the email, never a filter: the reader decides.
"""
from __future__ import annotations

import re
from typing import List

IC = "IC role (no reports)"
SECOND_LINE = "manages managers"

_IC = re.compile(
    r"\bindividual[\s-]+contributor[\s-]+(?:role|position|track)\b"
    r"|\b(?:this|the)\s+(?:role|position|job)\s+is\s+an?\s+(?:individual[\s-]+contributor|IC)\b"
    r"|\bwork\s+as\s+(?:an\s+)?individual[\s-]+contributors?\b"
    r"|\b(?:no|without(?:\s+any)?)\s+(?:direct\s+reports|people[\s-]+management(?:\s+responsibilit(?:y|ies))?)\b"
    r"|\bnot\s+a\s+people[\s-]+(?:management|manager)\s+(?:role|position)\b",
    re.IGNORECASE)

_SECOND_LINE = re.compile(
    r"\bleading\s+leaders\b"
    r"|\bmanagers?\s+of\s+managers\b"
    r"|\bmanag(?:e|es|ing)\s+(?:and\s+grow\s+)?(?:(?:your|other|several|multiple|a\s+team\s+of)\s+)?"
    r"(?:engineering\s+)?managers\b"
    r"|\blead(?:s|ing)?\s+(?:(?:your|other|several|multiple|a\s+team\s+of)\s+)?engineering\s+managers\b"
    r"|\byour\s+(?:direct\s+)?reports\s+(?:are|will\s+be|include)\s+(?:\w+\s+){0,2}(?:managers|team\s+leads)\b"
    r"|\bthrough\s+(?:the|your|their)\s+(?:team\s+)?leads\b",
    re.IGNORECASE)


def flags(text: str) -> List[str]:
    """The level notes for an ad text: [], [IC], [SECOND_LINE] (or both, when the ad says both)."""
    text = text or ""
    return [label for label, pattern in ((IC, _IC), (SECOND_LINE, _SECOND_LINE)) if pattern.search(text)]
