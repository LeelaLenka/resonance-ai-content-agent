"""Offline tests: no API keys needed. Run with `pytest -q`."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from resonance.agent import ContentAgent, format_memories  # noqa: E402
from resonance.llm import extract_json  # noqa: E402
from resonance.memory import BrandMemory, LocalMemory, MemoryItem, build_seed_items, load_dataset  # noqa: E402
from resonance.scoring import score_draft  # noqa: E402

DS = load_dataset("brew-and-bloom")
GT = DS["ground_truth"]


# ---------------------------------------------------------------- llm parsing
@pytest.mark.parametrize("raw", [
    '{"a": 1}',
    '```json\n{"a": 1}\n```',
    '<think>let me think {not json}</think>\nHere you go: {"a": 1} hope it helps',
    'prefix {"a": 1, "b": "has } brace"} suffix',
])
def test_extract_json(raw):
    assert extract_json(raw)["a"] == 1


def test_extract_json_fails_cleanly():
    with pytest.raises(ValueError):
        extract_json("no json here")


# ---------------------------------------------------------------- scoring
GOOD = ("5 AM at the Kondapur roastery.\nOur Araku farmers picked these cherries in November - "
        "now they're your Jaggery Mocha. ☕\nWhat's your winter order? #BrewAndBloom #Hyderabad")
BAD = ("SALE! 20% discount on all premium beverages. Buy now! ☕🔥🎉😍🙌 "
       "#coffee #sale #discount #deal #hyderabad #cafe")


def test_score_good_beats_bad():
    good = score_draft(GOOD, GT, fmt="carousel", day="Tuesday", time="08:00").total
    bad = score_draft(BAD, GT, fmt="single_image", day="Monday", time="18:00").total
    assert good >= 90, good
    assert bad <= 25, bad


def test_score_time_parsing():
    s = score_draft(GOOD, GT, fmt="reel", day="Thursday", time="8:30 AM")
    assert next(c for c in s.checks if c.name == "Posting time").passed


# ---------------------------------------------------------------- seed items
def test_seed_items_chronological_with_stage_tags():
    items = build_seed_items(DS)
    n_on = len(DS["onboarding_brief"])
    assert len(items) == n_on + len(DS["posts"]) + len(DS["feedback"])
    events = items[n_on:]
    assert [i["timestamp"] for i in events] == sorted(i["timestamp"] for i in events)
    assert sum("stage-10" in i["tags"] for i in events) == 10
    assert sum("stage-30" in i["tags"] for i in events) == 30
    assert all("stage-10" in i["tags"] for i in items[:n_on])  # onboarding known from day 1
    assert "engagement rate" in events[0]["content"] or "Client" in events[0]["content"]


# ---------------------------------------------------------------- fakes
class FakeLLM:
    """Returns an on-brand draft only if the prompt contains memories about the client's rules."""

    def __init__(self):
        self.prompts = []

    def complete(self, system, user, **kw):
        self.prompts.append(user)
        return "Strategy answer [M1]"

    def complete_json(self, system, user, **kw):
        self.prompts.append(user)
        if "check" in system.lower() or "qa reviewer" in system.lower():
            return {"fit": 20, "verdict": "Off-brand.", "issues": [{"issue": "Uses 'sale'", "evidence": ["M1"]}],
                    "rewrite": GOOD}
        if "discount" in user.lower() and "never" in user.lower():
            return {"caption": GOOD, "format": "carousel", "day": "Tue", "time": "08:00",
                    "rationale": ["client bans price language"], "memory_ids_used": ["M1", "[M2]", "M99"]}
        return {"caption": BAD, "format": "single_image", "day": "Monday", "time": "18:00",
                "rationale": "generic", "memory_ids_used": []}


@pytest.fixture()
def local_agent(tmp_path):
    mem = LocalMemory(DS["brand"], path=tmp_path / "mem.json")
    mem.retain_items(build_seed_items(DS))
    return ContentAgent(FakeLLM(), mem, DS["brand"]), mem


def test_memory_on_beats_memory_off(local_agent):
    agent, _ = local_agent
    on = agent.draft("Promote the Jaggery Mocha", use_memory=True)
    off = agent.draft("Promote the Jaggery Mocha", use_memory=False)
    s_on = score_draft(on.caption, GT, fmt=on.format, day=on.day, time=on.time).total
    s_off = score_draft(off.caption, GT, fmt=off.format, day=off.day, time=off.time).total
    assert s_on > s_off
    assert on.day == "Tuesday"           # day normalised
    assert len(on.used) == 2              # unknown id M99 ignored, "[M2]" cleaned
    assert on.memories and not off.memories


def test_feedback_is_retained_and_recalled(local_agent):
    agent, mem = local_agent
    agent.record_feedback("Some caption", "rejected", "Never mention the word espresso shots in captions")
    hits = mem.recall("espresso shots captions")
    assert any("espresso shots" in h.text for h in hits)
    assert hits[0].type == "experience"


def test_voice_check_maps_evidence(local_agent):
    agent, _ = local_agent
    vc = agent.check_voice(BAD)
    assert vc.fit == 20 and vc.issues[0]["evidence"]


def test_strategy_degraded_mode(local_agent):
    agent, _ = local_agent
    assert "Strategy" in agent.strategy("What should we post?").text


def test_format_memories_budget():
    mems = [MemoryItem(id=str(i), text="x" * 500) for i in range(100)]
    text, idx = format_memories(mems, limit_chars=2000)
    assert len(idx) < 100 and "[M1]" in text


# ---------------------------------------------------------------- Hindsight wrapper with a fake client
class FakeHindsight:
    def __init__(self):
        self.calls = []

    def get_bank_config(self, bank_id):
        raise RuntimeError("404")

    def create_bank(self, **kw):
        self.calls.append(("create_bank", kw))

    def create_directive(self, bank_id, **kw):
        self.calls.append(("create_directive", kw))

    def retain_batch(self, bank_id, items, retain_async=False):
        self.calls.append(("retain_batch", len(items)))

    def recall(self, bank_id, query, **kw):
        self.calls.append(("recall", query, kw))
        r = SimpleNamespace(id="m1", text=f"fact for {query[:10]}", type="observation",
                            occurred_start="2026-11-02T08:00:00", mentioned_at=None, tags=["post"], proof_count=4)
        return SimpleNamespace(results=[r])

    def reflect(self, bank_id, q, **kw):
        based = SimpleNamespace(memories=[{"id": "f1", "text": "BTS posts 3x", "type": "observation"}],
                                mental_models=[{"id": "mm", "name": "Brand Playbook"}], directives=[])
        return SimpleNamespace(text="Post BTS on Tuesday.", based_on=based)

    def list_memories(self, bank_id, type=None, limit=100):
        return {"items": [{"id": "o1", "text": "Monday posts flop", "date": "2026-12-01", "source_memory_ids": [1, 2]}],
                "total": 7}


def test_brand_memory_wrapper():
    fake = FakeHindsight()
    mem = BrandMemory(DS["brand"], client=fake)
    assert mem.ensure_bank() is True
    assert any(c[0] == "create_bank" and "mission" in c[1] for c in fake.calls)
    assert mem.retain_items(build_seed_items(DS), batch_size=10) == len(build_seed_items(DS))
    hits = mem.multi_recall(["a query", "b query"], tags=["stage-10"])
    assert len(hits) == 1 and hits[0].type == "observation" and hits[0].date == "2026-11-02"
    rc = [c for c in fake.calls if c[0] == "recall"][0][2]
    assert rc["tags"] == ["stage-10"] and rc["tags_match"] == "any_strict"
    ans = mem.reflect("what next?")
    assert ans.text and {c.type for c in ans.citations} == {"observation", "mental_model"}
    items, total = mem.list_by_type("observation")
    assert total == 7 and items[0].proof_count == 2
    assert mem.stats()["observation"] == 7


def test_dataset_has_learnable_patterns():
    by = {}
    for p in DS["posts"]:
        by.setdefault(p["pillar"], []).append(p["metrics"]["engagement_rate_pct"])
    mean = {k: sum(v) / len(v) for k, v in by.items()}
    assert mean["behind_the_scenes"] > 2 * mean["product"]
    assert mean["promo"] < mean["product"]
    json.dumps(DS)  # serialisable
