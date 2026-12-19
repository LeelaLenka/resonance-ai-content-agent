"""Brand-Fit Score: an objective, rule-based score of a draft against the client's
*hidden* playbook (`ground_truth` in the dataset).

The agent never sees the ground truth. It only sees what is in memory. So if
memory-on drafts score higher than memory-off drafts, the agent genuinely learned
the brand from its history. No LLM-as-judge, so the score is deterministic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

HASHTAG_RE = re.compile(r"#\w+")
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F02F\U0001F0A0-\U0001F0FF\U0001F100-\U0001F1FF]"
)


@dataclass
class Check:
    name: str
    points: int
    max_points: int
    detail: str

    @property
    def passed(self) -> bool:
        return self.points == self.max_points


@dataclass
class FitScore:
    total: int
    checks: list[Check] = field(default_factory=list)

    def as_rows(self) -> list[dict[str, Any]]:
        return [{"Check": c.name, "Points": f"{c.points}/{c.max_points}", "Detail": c.detail,
                 "Pass": "✅" if c.passed else ("➖" if c.points else "❌")} for c in self.checks]


def _hour(t: str | None) -> int | None:
    if not t:
        return None
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t.lower())
    if not m:
        return None
    h = int(m.group(1))
    if m.group(3) == "pm" and h < 12:
        h += 12
    if m.group(3) == "am" and h == 12:
        h = 0
    return h


def score_draft(caption: str, gt: dict[str, Any], *, fmt: str | None = None, day: str | None = None,
                time: str | None = None) -> FitScore:
    text = caption or ""
    low = text.lower()
    body = HASHTAG_RE.sub("", text)
    words = len(re.findall(r"\b[\w']+\b", body))
    tags = HASHTAG_RE.findall(text)
    emoji = len(EMOJI_RE.findall(text))
    checks: list[Check] = []

    banned = [w for w in gt.get("banned_words", []) if re.search(rf"\b{re.escape(w)}\b", low)]
    checks.append(Check("No banned words", 0 if banned else 15, 15,
                        f"found: {', '.join(banned)}" if banned else "none of the client's banned words"))

    req = gt.get("required_hashtag")
    has_req = bool(req) and req.lower() in [t.lower() for t in tags]
    checks.append(Check("Required hashtag", 10 if has_req else 0, 10, f"{req} {'present' if has_req else 'missing'}"))

    max_tags = gt.get("max_hashtags", 99)
    checks.append(Check("Hashtag count", 10 if len(tags) <= max_tags else 0, 10, f"{len(tags)} used (max {max_tags})"))

    max_words = gt.get("max_words", 999)
    checks.append(Check("Caption length", 10 if words <= max_words else (5 if words <= max_words * 1.25 else 0), 10,
                        f"{words} words (max {max_words})"))

    max_emoji = gt.get("max_emoji", 99)
    checks.append(Check("Emoji restraint", 5 if emoji <= max_emoji else 0, 5, f"{emoji} emoji (max {max_emoji})"))

    if gt.get("ends_with_question"):
        last = body.strip().splitlines()[-1] if body.strip() else ""
        ok = "?" in last
        checks.append(Check("Ends with a question", 10 if ok else 0, 10, "drives comments" if ok else "no closing question"))
    elif gt.get("required_phrase"):
        ok = gt["required_phrase"].lower() in low
        checks.append(Check("Call to action", 10 if ok else 0, 10, f"'{gt['required_phrase']}' {'present' if ok else 'missing'}"))

    kws = [k for k in gt.get("signal_keywords", []) if k in low]
    pts = 15 if len(kws) >= 2 else (8 if kws else 0)
    checks.append(Check("Brand signals", pts, 15, ", ".join(kws[:5]) if kws else "no origin/craft/local signals"))

    best_fmt = gt.get("best_formats", [])
    f = (fmt or "").lower().replace(" ", "_")
    checks.append(Check("Best format", 10 if f in best_fmt else 0, 10, f"{fmt or 'n/a'} (best: {', '.join(best_fmt)})"))

    best_days, worst = gt.get("best_days", []), gt.get("worst_days", [])
    d = (day or "").strip().title()
    dp = 10 if d in best_days else (0 if d in worst or not d else 4)
    checks.append(Check("Posting day", dp, 10, f"{day or 'n/a'} (best: {', '.join(best_days)})"))

    lo, hi = gt.get("best_hours", [0, 23])
    h = _hour(time)
    checks.append(Check("Posting time", 5 if h is not None and lo <= h <= hi else 0, 5,
                        f"{time or 'n/a'} (best: {lo:02d}:00-{hi:02d}:59)"))

    total = sum(c.points for c in checks)
    max_total = sum(c.max_points for c in checks)
    return FitScore(total=round(100 * total / max_total), checks=checks)
