"""Memory layer: one isolated Hindsight memory bank per client brand.

Hindsight does the heavy lifting:
  * retain  - turns posts, metrics and client feedback into typed facts
              (world facts / experience facts) linked by entity, with timestamps
  * recall  - semantic + keyword + graph + temporal search, fused and re-ranked
  * reflect - an agentic loop over the bank that answers strategy questions with citations
  * observations - beliefs Hindsight consolidates automatically from many facts
  * mental models - a living "Brand Playbook" summary that refreshes as memory grows

`LocalMemory` is a tiny offline fallback so the UI still works (in degraded mode)
if Hindsight is unreachable. It has no consolidation, graph or reflect.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .config import RESULTS_DIR, settings

log = logging.getLogger(__name__)

STAGES = (10, 30)  # memory snapshots used by the learning-curve evaluation


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _date_str(v: Any) -> str:
    if not v:
        return ""
    s = str(v)
    return s[:10]


@dataclass
class MemoryItem:
    id: str
    text: str
    type: str = "world"  # world | experience | observation | mental_model
    date: str = ""
    tags: list[str] = field(default_factory=list)
    proof_count: int | None = None

    @property
    def label(self) -> str:
        return {
            "world": "World fact",
            "experience": "Experience",
            "observation": "Observation (learned)",
            "mental_model": "Mental model",
        }.get(self.type, self.type)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReflectAnswer:
    text: str
    citations: list[MemoryItem]


# ---------------------------------------------------------------------------
# Text builders: how raw data is phrased before Hindsight extracts facts.
# Good phrasing = good facts, so we spell out the brand, date and outcome.
# ---------------------------------------------------------------------------

def post_to_text(brand_name: str, post: dict[str, Any], avg_er: float | None = None) -> str:
    m = post["metrics"]
    rel = ""
    if avg_er:
        ratio = m["engagement_rate_pct"] / avg_er
        if ratio >= 1.5:
            rel = f" That is {ratio:.1f}x the brand's average engagement - a strong performer."
        elif ratio <= 0.6:
            rel = f" That is only {ratio:.1f}x the brand's average engagement - a poor performer."
        else:
            rel = f" That is about average ({ratio:.1f}x) for the brand."
    caption = post["caption"].replace("\n", " / ")
    return (
        f"On {post['day_of_week']} {post['date']} at {post['time']}, {brand_name} published a "
        f"{post['pillar'].replace('_', ' ')} {post['format'].replace('_', ' ')} post on Instagram "
        f"(post {post['post_id']}). Caption: \"{caption}\". Results: reach {m['reach']:,}, "
        f"{m['likes']:,} likes, {m['comments']:,} comments, {m['shares']:,} shares, {m['saves']:,} saves, "
        f"engagement rate {m['engagement_rate_pct']}%.{rel}"
    )


def feedback_to_text(brand_name: str, fb: dict[str, Any]) -> str:
    kind = {"approved": "Client approval", "rejected": "Client rejection", "note": "Note"}.get(fb["kind"], "Note")
    return f"{kind} for {brand_name} on {fb['date']}: {fb['note']}"


class _SingleThreadClient:
    """Runs every Hindsight call on ONE dedicated thread.

    The sync Hindsight client drives an aiohttp session on the calling thread's event loop.
    Streamlit reruns and parallel recalls use different threads, which breaks that session
    ("Timeout context manager should be used inside a task"). Pinning all calls to a single
    worker thread keeps one loop and one session for the client's whole life.
    """

    def __init__(self, factory):
        from concurrent.futures import ThreadPoolExecutor as _TPE

        self._ex = _TPE(max_workers=1, thread_name_prefix="hindsight")
        self._client = self._ex.submit(factory).result()

    def __getattr__(self, name):
        attr = getattr(self._client, name)
        if not callable(attr):
            return attr

        def call(*a, **kw):
            return self._ex.submit(attr, *a, **kw).result()

        return call


# ---------------------------------------------------------------------------
# Hindsight-backed memory
# ---------------------------------------------------------------------------

class BrandMemory:
    backend = "hindsight"

    def __init__(self, brand: dict[str, Any], client: Any | None = None):
        self.brand = brand
        self.bank_id = settings.bank_id(brand["id"])
        if client is None:
            from hindsight_client import Hindsight

            if not settings.hindsight_api_key and "vectorize.io" in settings.hindsight_url:
                raise RuntimeError("HINDSIGHT_API_KEY is not set. Add it to your .env file.")
            client = _SingleThreadClient(lambda: Hindsight(base_url=settings.hindsight_url,
                                                           api_key=settings.hindsight_api_key, timeout=120.0))
        self.client = client

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:  # noqa: BLE001
            pass

    # ----- bank setup ---------------------------------------------------
    def ensure_bank(self) -> bool:
        """Create the bank with a mission + disposition if it doesn't exist. Returns True if created."""
        name = self.brand["name"]
        try:
            self.client.get_bank_config(self.bank_id)
            return False
        except Exception:  # noqa: BLE001 - not found -> create
            pass
        self.client.create_bank(
            bank_id=self.bank_id,
            name=f"Resonance - {name}",
            mission=(
                f"I am Resonance, the content strategist memory for the client brand {name}. "
                "I remember every post the agency published, how it performed, and every piece of client "
                "feedback, so I can learn this brand's voice and what actually works for its audience."
            ),
            retain_mission=(
                "Extract: what was posted (content pillar, format, day, time, topic, tone, hashtags, emoji), "
                "how it performed relative to the brand's average, and any client feedback, rules, "
                "preferences, approvals, rejections and agency decisions. Keep dates."
            ),
            observations_mission=(
                f"Form durable beliefs about {name}: which content pillars, formats, posting days and times "
                "perform best and worst, the brand voice the client wants, words and styles the client "
                "rejects, and the effect of any experiments the agency ran."
            ),
            reflect_mission=(
                f"Act as a senior social media strategist for {name}. Base every recommendation on evidence "
                "from past posts and client feedback, quote numbers, and say when evidence is thin."
            ),
            disposition_skepticism=4,   # don't over-trust one lucky post
            disposition_literalism=3,
            disposition_empathy=3,
        )
        for d_name, content in (
            ("evidence-only", "Never invent engagement numbers, dates or client quotes. Only cite what is in memory."),
            ("client-first", "When client feedback conflicts with raw engagement data, follow the client's explicit rules and flag the conflict."),
        ):
            try:
                self.client.create_directive(self.bank_id, name=d_name, content=content, priority=1)
            except Exception as e:  # noqa: BLE001
                log.warning("directive %s not created: %s", d_name, e)
        return True

    def reset(self) -> None:
        try:
            self.client.delete_bank(self.bank_id)
        except Exception as e:  # noqa: BLE001
            log.info("delete_bank: %s", e)

    # ----- retain ----------------------------------------------------------
    def retain_items(self, items: list[dict[str, Any]], batch_size: int = 10, async_: bool = False) -> int:
        n = 0
        for i in range(0, len(items), batch_size):
            chunk = items[i:i + batch_size]
            self.client.retain_batch(self.bank_id, chunk, retain_async=async_)
            n += len(chunk)
        return n

    def retain_event(self, text: str, *, tags: Iterable[str] = (), context: str = "live app event",
                     timestamp: str | None = None) -> None:
        self.client.retain(
            self.bank_id, text,
            timestamp=timestamp or datetime.now(timezone.utc).isoformat(),
            context=context,
            tags=list(tags) + ["live"],
            document_id=f"live-{uuid.uuid4().hex[:10]}",
        )

    # ----- recall ----------------------------------------------------------
    def recall(self, query: str, *, max_tokens: int = 1800, tags: list[str] | None = None,
               types: list[str] | None = None, budget: str = "mid") -> list[MemoryItem]:
        kwargs: dict[str, Any] = dict(max_tokens=max_tokens, budget=budget)
        if tags:
            kwargs.update(tags=tags, tags_match="any_strict")
        if types:
            kwargs["types"] = types
        res = self.client.recall(self.bank_id, query, **kwargs)
        out = []
        for r in _get(res, "results", []) or []:
            out.append(MemoryItem(
                id=str(_get(r, "id", "")),
                text=_get(r, "text", ""),
                type=_get(r, "type", "world") or "world",
                date=_date_str(_get(r, "occurred_start") or _get(r, "mentioned_at")),
                tags=list(_get(r, "tags", []) or []),
                proof_count=_get(r, "proof_count"),
            ))
        return out

    def multi_recall(self, queries: list[str], **kw: Any) -> list[MemoryItem]:
        """Run several recalls and de-duplicate (sequential: the client is single-threaded)."""
        results = [self.recall(q, **kw) for q in queries]
        seen, merged = set(), []
        for batch in results:
            for m in batch:
                key = m.id or m.text
                if key not in seen:
                    seen.add(key)
                    merged.append(m)
        return merged

    # ----- reflect ---------------------------------------------------------
    def reflect(self, question: str, *, context: str | None = None, budget: str = "mid") -> ReflectAnswer:
        res = self.client.reflect(self.bank_id, question, budget=budget, context=context,
                                  include_facts=True, max_tokens=1500)
        cites: list[MemoryItem] = []
        based = _get(res, "based_on")
        for f in (_get(based, "memories", []) or []):
            cites.append(MemoryItem(id=str(_get(f, "id", "")), text=_get(f, "text", ""),
                                    type=_get(f, "type", "world") or "world",
                                    date=_date_str(_get(f, "occurred_start") or _get(f, "mentioned_at"))))
        for mm in (_get(based, "mental_models", []) or []):
            cites.append(MemoryItem(id=str(_get(mm, "id", "")), text=_get(mm, "name", "") or _get(mm, "content", ""),
                                    type="mental_model"))
        return ReflectAnswer(text=_get(res, "text", "") or "", citations=cites)

    # ----- introspection -------------------------------------------------
    def list_by_type(self, mem_type: str, limit: int = 50) -> tuple[list[MemoryItem], int]:
        res = self.client.list_memories(self.bank_id, type=mem_type, limit=limit)
        items = []
        for r in _get(res, "items", []) or []:
            items.append(MemoryItem(
                id=str(_get(r, "id", "")), text=_get(r, "text", ""), type=mem_type,
                date=_date_str(_get(r, "date") or _get(r, "occurred_start") or _get(r, "mentioned_at")),
                tags=list(_get(r, "tags", []) or []),
                proof_count=len(_get(r, "source_memory_ids", []) or []) or None,
            ))
        return items, int(_get(res, "total", len(items)) or 0)

    def stats(self) -> dict[str, int]:
        out = {}
        for t in ("world", "experience", "observation"):
            try:
                _, total = self.list_by_type(t, limit=1)
            except Exception:  # noqa: BLE001
                total = 0
            out[t] = total
        return out

    def ensure_playbook(self) -> str | None:
        """Create a mental model that keeps a living brand playbook up to date."""
        try:
            for mm in (_get(self.client.list_mental_models(self.bank_id), "items", []) or []):
                if _get(mm, "name") == "Brand Playbook":
                    return str(_get(mm, "id"))
            mm = self.client.create_mental_model(
                self.bank_id, name="Brand Playbook",
                source_query=(f"What is {self.brand['name']}'s brand voice, what rules has the client set, and which "
                              "content pillars, formats, days and times perform best and worst?"),
                trigger={"refresh_after_consolidation": True},
            )
            return str(_get(mm, "id") or _get(mm, "mental_model_id") or "")
        except Exception as e:  # noqa: BLE001
            log.warning("mental model unavailable: %s", e)
            return None

    def get_playbook(self) -> str | None:
        try:
            for mm in (_get(self.client.list_mental_models(self.bank_id, detail="content"), "items", []) or []):
                if _get(mm, "name") == "Brand Playbook":
                    return _get(mm, "content") or None
        except Exception as e:  # noqa: BLE001
            log.info("playbook read failed: %s", e)
        return None


# ---------------------------------------------------------------------------
# Offline fallback (degraded mode)
# ---------------------------------------------------------------------------

_WORD = re.compile(r"[a-z0-9#]+")


class LocalMemory:
    """Keyword-overlap memory stored as JSON. Used only when Hindsight is unavailable."""

    backend = "local"

    def __init__(self, brand: dict[str, Any], path: Path | None = None):
        self.brand = brand
        self.bank_id = settings.bank_id(brand["id"])
        self.path = path or (RESULTS_DIR / f"local-memory-{self.bank_id}.json")
        self.items: list[dict[str, Any]] = []
        if self.path.exists():
            self.items = json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")

    def ensure_bank(self) -> bool:
        return False

    def close(self) -> None:
        pass

    def reset(self) -> None:
        self.items = []
        self._save()

    def retain_items(self, items: list[dict[str, Any]], batch_size: int = 10, async_: bool = False) -> int:
        for it in items:
            tags = list(it.get("tags", []))
            kind = "experience" if ("feedback" in tags or "live" in tags) else "world"
            self.items.append({"id": uuid.uuid4().hex[:12], "text": it["content"], "type": kind,
                               "date": _date_str(it.get("timestamp")), "tags": tags})
        self._save()
        return len(items)

    def retain_event(self, text: str, *, tags: Iterable[str] = (), context: str = "", timestamp: str | None = None) -> None:
        self.retain_items([{"content": text, "tags": list(tags) + ["live"],
                            "timestamp": timestamp or datetime.now(timezone.utc).isoformat()}])

    def recall(self, query: str, *, max_tokens: int = 1800, tags: list[str] | None = None,
               types: list[str] | None = None, budget: str = "mid") -> list[MemoryItem]:
        q = set(_WORD.findall(query.lower()))
        scored = []
        for it in self.items:
            if tags and not set(tags) & set(it.get("tags", [])):
                continue
            if types and it["type"] not in types:
                continue
            words = set(_WORD.findall(it["text"].lower()))
            s = len(q & words) / (1 + len(q))
            if s > 0:
                scored.append((s, it))
        scored.sort(key=lambda x: -x[0])
        out, budget_chars = [], max_tokens * 4
        for _, it in scored:
            budget_chars -= len(it["text"])
            if budget_chars < 0:
                break
            out.append(MemoryItem(id=it["id"], text=it["text"], type=it["type"], date=it["date"], tags=it["tags"]))
        return out

    def multi_recall(self, queries: list[str], **kw: Any) -> list[MemoryItem]:
        seen, merged = set(), []
        for q in queries:
            for m in self.recall(q, **kw):
                if m.id not in seen:
                    seen.add(m.id)
                    merged.append(m)
        return merged

    def reflect(self, question: str, *, context: str | None = None, budget: str = "mid") -> ReflectAnswer:
        raise NotImplementedError("reflect needs Hindsight")

    def list_by_type(self, mem_type: str, limit: int = 50) -> tuple[list[MemoryItem], int]:
        rows = [it for it in self.items if it["type"] == mem_type]
        return [MemoryItem(id=r["id"], text=r["text"], type=r["type"], date=r["date"], tags=r["tags"])
                for r in rows[:limit]], len(rows)

    def stats(self) -> dict[str, int]:
        return {t: self.list_by_type(t)[1] for t in ("world", "experience", "observation")}

    def ensure_playbook(self) -> str | None:
        return None

    def get_playbook(self) -> str | None:
        return None


# ---------------------------------------------------------------------------
# Dataset -> memory items
# ---------------------------------------------------------------------------

def build_seed_items(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn a brand dataset into Hindsight retain items, in chronological order.

    Each item gets `stage-N` tags if it is among the first N events. The learning-curve
    evaluation recalls with tags=[stage-N] to simulate "what the agent knew after N events"
    from a single bank.
    """
    brand = dataset["brand"]
    name = brand["name"]
    posts = dataset["posts"]
    avg_er = sum(p["metrics"]["engagement_rate_pct"] for p in posts) / max(len(posts), 1)

    events: list[tuple[str, dict[str, Any]]] = []
    for p in posts:
        events.append((p["date"] + "T" + p["time"], {
            "content": post_to_text(name, p, avg_er),
            "timestamp": f"{p['date']}T{p['time']}:00+05:30",
            "context": f"{name} Instagram post performance report",
            "document_id": f"{brand['id']}-{p['post_id']}",
            "tags": ["post", f"pillar:{p['pillar']}", f"format:{p['format']}", f"day:{p['day_of_week']}"],
            "metadata": {"post_id": p["post_id"], "pillar": p["pillar"], "format": p["format"]},
        }))
    for i, fb in enumerate(dataset["feedback"]):
        events.append((fb["date"] + "T12:00", {
            "content": feedback_to_text(name, fb),
            "timestamp": f"{fb['date']}T12:00:00+05:30",
            "context": f"{name} client feedback / agency decision",
            "document_id": f"{brand['id']}-feedback-{i:02d}",
            "tags": ["feedback", f"feedback:{fb['kind']}"],
        }))
    events.sort(key=lambda e: e[0])

    items = []
    start = dataset["period"]["start"]
    for line_no, line in enumerate(dataset["onboarding_brief"]):
        items.append({
            "content": line,
            "timestamp": f"{start}T09:00:00+05:30",
            "context": f"{name} agency onboarding brief",
            "document_id": f"{brand['id']}-onboarding-{line_no:02d}",
            "tags": ["onboarding", "stage-0"] + [f"stage-{s}" for s in STAGES],
        })
    for idx, (_, it) in enumerate(events):
        it["tags"] = it["tags"] + [f"stage-{s}" for s in STAGES if idx < s]
        items.append(it)
    return items


def load_dataset(brand_id: str) -> dict[str, Any]:
    from .config import DATA_DIR

    return json.loads((DATA_DIR / f"{brand_id}.json").read_text(encoding="utf-8"))


def list_brands() -> list[dict[str, Any]]:
    from .config import DATA_DIR

    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(DATA_DIR.glob("*.json"))]


def open_memory(brand: dict[str, Any]) -> BrandMemory | LocalMemory:
    """Hindsight if configured and reachable, otherwise the local fallback."""
    if settings.memory_backend == "local":
        return LocalMemory(brand)
    try:
        return BrandMemory(brand)
    except Exception as e:  # noqa: BLE001
        log.warning("Hindsight unavailable (%s) - falling back to local memory", e)
        return LocalMemory(brand)
