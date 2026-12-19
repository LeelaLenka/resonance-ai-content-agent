"""Resonance: the content strategist agent.

Loop:  recall -> draft -> client feedback / real performance -> retain -> (Hindsight consolidates
observations) -> next draft is better.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .llm import ChatModel
from .memory import BrandMemory, LocalMemory, MemoryItem, ReflectAnswer

log = logging.getLogger(__name__)

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

DRAFT_SYSTEM = """You are Resonance, a senior social media copywriter at a creative agency.
You write Instagram posts for client brands. You return a JSON object with these keys:
  "caption": the full Instagram caption including hashtags (string)
  "format": one of "carousel", "reel", "single_image"
  "day": the weekday to publish (e.g. "Tuesday")
  "time": the time to publish, 24h "HH:MM"
  "rationale": 2-4 short bullet points (array of strings) explaining your choices
  "memory_ids_used": array of memory ids like "M3" that shaped this draft (empty if none)
"""

DRAFT_WITH_MEMORY = """CLIENT BRAND: {brand_name} ({industry}, {city})

{playbook}WHAT YOU REMEMBER ABOUT THIS BRAND (from past posts, results and client feedback):
{memories}

TASK: Write one Instagram post for this brief:
\"\"\"{brief}\"\"\"

Use the memories. Follow every rule the client has stated. Copy the style of posts that performed
best and avoid what performed worst or was rejected. Pick the format, day and time the evidence says
works best. Cite the memory ids you used."""

DRAFT_NO_MEMORY = """CLIENT BRAND: {brand_name} ({industry}, {city})

TASK: Write one Instagram post for this brief:
\"\"\"{brief}\"\"\"

You have no history with this client. Use general social media best practice.
Set memory_ids_used to []."""

VOICE_SYSTEM = """You are Resonance, a brand-voice QA reviewer at a creative agency. You check a draft
Instagram caption against everything known about the client. Return JSON with keys:
  "fit": integer 0-100, how well the draft matches what this client wants and what performs
  "verdict": one short sentence
  "issues": array of {"issue": string, "evidence": array of memory ids like "M2"}
  "rewrite": an improved caption that fixes every issue (string)
Only raise issues you can back with a memory. If there is no evidence, say so."""

VOICE_USER = """CLIENT BRAND: {brand_name}

MEMORIES:
{memories}

DRAFT TO CHECK:
\"\"\"{caption}\"\"\"
{meta}"""


@dataclass
class Draft:
    caption: str
    format: str = ""
    day: str = ""
    time: str = ""
    rationale: list[str] = field(default_factory=list)
    memories: list[MemoryItem] = field(default_factory=list)  # everything recalled
    used: list[MemoryItem] = field(default_factory=list)      # what the model says it used
    used_memory: bool = True
    brief: str = ""


@dataclass
class VoiceCheck:
    fit: int
    verdict: str
    issues: list[dict[str, Any]]
    rewrite: str
    memories: list[MemoryItem]


def format_memories(mems: list[MemoryItem], limit_chars: int = 9000) -> tuple[str, dict[str, MemoryItem]]:
    lines, index, used = [], {}, 0
    for i, m in enumerate(mems, 1):
        key = f"M{i}"
        line = f"[{key}] ({m.label}{', ' + m.date if m.date else ''}) {m.text}"
        if used + len(line) > limit_chars:
            break
        used += len(line)
        lines.append(line)
        index[key] = m
    return ("\n".join(lines) if lines else "(no memories found)"), index


def _norm_day(d: str) -> str:
    d = (d or "").strip().title()
    for full in DAYS:
        if d and full.startswith(d[:3]):
            return full
    return d


class ContentAgent:
    def __init__(self, llm: ChatModel, memory: BrandMemory | LocalMemory, brand: dict[str, Any]):
        self.llm = llm
        self.memory = memory
        self.brand = brand
        self._playbook: tuple[float, str | None] | None = None

    def playbook(self) -> str | None:
        """The Brand Playbook mental model (cached for 5 minutes)."""
        import time as _t

        if self._playbook and _t.time() - self._playbook[0] < 300:
            return self._playbook[1]
        try:
            pb = self.memory.get_playbook()
        except Exception:  # noqa: BLE001
            pb = None
        if pb and len(pb) > 3500:
            pb = pb[:3500] + "..."
        self._playbook = (_t.time(), pb)
        return pb

    # ---------------------------------------------------------------- recall
    def recall_for(self, brief: str, *, tags: list[str] | None = None,
                   types: list[str] | None = None) -> list[MemoryItem]:
        name = self.brand["name"]
        queries = [
            f"{brief}",
            f"{name} client feedback: rules, rejections, approvals, words and styles to avoid, brand voice",
            f"Which {name} posts performed best and worst? Content pillar, format, day and posting time",
        ]
        mems = self.memory.multi_recall(queries, tags=tags, types=types, max_tokens=1500)
        # learned observations first, then client feedback, then raw facts
        order = {"observation": 0, "mental_model": 0, "experience": 1, "world": 2}
        mems.sort(key=lambda m: order.get(m.type, 3))
        return mems[:40]

    # ----------------------------------------------------------------- draft
    def draft(self, brief: str, *, use_memory: bool = True, tags: list[str] | None = None,
              types: list[str] | None = None, temperature: float = 0.6) -> Draft:
        b = self.brand
        mems: list[MemoryItem] = []
        index: dict[str, MemoryItem] = {}
        if use_memory:
            mems = self.recall_for(brief, tags=tags, types=types)
            mem_text, index = format_memories(mems)
            pb = self.playbook() if (tags is None and types is None) else None  # full memory only
            pb_text = f"BRAND PLAYBOOK (Hindsight mental model, synthesised from all memories):\n{pb}\n\n" if pb else ""
            user = DRAFT_WITH_MEMORY.format(brand_name=b["name"], industry=b["industry"], city=b["city"],
                                            memories=mem_text, brief=brief, playbook=pb_text)
        else:
            user = DRAFT_NO_MEMORY.format(brand_name=b["name"], industry=b["industry"], city=b["city"], brief=brief)
        out = self.llm.complete_json(DRAFT_SYSTEM, user, temperature=temperature)
        rationale = out.get("rationale") or []
        if isinstance(rationale, str):
            rationale = [rationale]
        used_ids = [str(x).strip("[] ") for x in (out.get("memory_ids_used") or [])]
        return Draft(
            caption=str(out.get("caption", "")).strip(),
            format=str(out.get("format", "")).strip().lower().replace(" ", "_"),
            day=_norm_day(str(out.get("day", ""))),
            time=str(out.get("time", "")).strip(),
            rationale=[str(r) for r in rationale],
            memories=mems,
            used=[index[i] for i in used_ids if i in index],
            used_memory=use_memory,
            brief=brief,
        )

    # ---------------------------------------------------------- voice check
    def check_voice(self, caption: str, *, fmt: str = "", day: str = "", time: str = "") -> VoiceCheck:
        mems = self.recall_for(caption)
        mem_text, index = format_memories(mems)
        meta = ""
        if fmt or day or time:
            meta = f"Planned: format={fmt or '?'}, day={day or '?'}, time={time or '?'}"
        out = self.llm.complete_json(VOICE_SYSTEM, VOICE_USER.format(
            brand_name=self.brand["name"], memories=mem_text, caption=caption, meta=meta), temperature=0.2)
        issues = []
        for it in out.get("issues") or []:
            if isinstance(it, dict):
                ev = [str(e).strip("[] ") for e in (it.get("evidence") or [])]
                issues.append({"issue": it.get("issue", ""), "evidence": [index[e] for e in ev if e in index]})
            else:
                issues.append({"issue": str(it), "evidence": []})
        try:
            fit = int(out.get("fit", 0))
        except (TypeError, ValueError):
            fit = 0
        return VoiceCheck(fit=max(0, min(100, fit)), verdict=str(out.get("verdict", "")), issues=issues,
                          rewrite=str(out.get("rewrite", "")), memories=mems)

    # ------------------------------------------------------- learning loop
    def record_feedback(self, draft: Draft | str, decision: str, note: str) -> str:
        caption = draft.caption if isinstance(draft, Draft) else draft
        today = datetime.now(timezone.utc).date().isoformat()
        verb = {"approved": "approved", "rejected": "rejected"}.get(decision, "commented on")
        text = (f"On {today} the client of {self.brand['name']} {verb} a Resonance draft. "
                f"Draft caption: \"{caption.replace(chr(10), ' / ')}\". Client said: \"{note.strip()}\"")
        self.memory.retain_event(text, tags=["feedback", f"feedback:{decision}"],
                                 context=f"{self.brand['name']} client feedback on an agent draft")
        return text

    def record_performance(self, caption: str, *, pillar: str, fmt: str, day: str, time: str,
                           reach: int, likes: int, comments: int, shares: int, saves: int) -> str:
        er = round(100 * (likes + comments + shares + saves) / max(reach, 1), 2)
        today = datetime.now(timezone.utc).date().isoformat()
        text = (f"On {day} {today} at {time}, {self.brand['name']} published a {pillar.replace('_', ' ')} "
                f"{fmt.replace('_', ' ')} post written by Resonance. Caption: \"{caption.replace(chr(10), ' / ')}\". "
                f"Results: reach {reach:,}, {likes:,} likes, {comments:,} comments, {shares:,} shares, "
                f"{saves:,} saves, engagement rate {er}%.")
        self.memory.retain_event(text, tags=["post", f"pillar:{pillar}", f"format:{fmt}"],
                                 context=f"{self.brand['name']} Instagram post performance report")
        return text

    # ------------------------------------------------------------ strategy
    def strategy(self, question: str) -> ReflectAnswer:
        if isinstance(self.memory, LocalMemory):
            # degraded mode: recall + LLM summary (no Hindsight reflect available)
            mems = self.recall_for(question)
            mem_text, _ = format_memories(mems)
            text = self.llm.complete(
                "You are a social media strategist. Answer using only the memories given. Cite them like [M2].",
                f"MEMORIES:\n{mem_text}\n\nQUESTION: {question}", temperature=0.3)
            return ReflectAnswer(text=text, citations=mems[:8])
        return self.memory.reflect(
            question,
            context=(f"The user is an account manager at a creative agency handling {self.brand['name']}. "
                     "Give specific, evidence-backed recommendations with numbers and dates."),
        )


def draft_to_dict(d: Draft) -> dict[str, Any]:
    return {
        "caption": d.caption, "format": d.format, "day": d.day, "time": d.time,
        "rationale": d.rationale, "used_memory": d.used_memory, "brief": d.brief,
        "memories_used": [m.to_dict() for m in d.used],
        "memories_recalled": len(d.memories),
    }


def dumps(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False, default=str)
