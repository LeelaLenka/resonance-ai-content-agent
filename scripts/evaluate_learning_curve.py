"""Measure whether memory makes the agent better.

For each memory stage (0 = no memory, then what the agent knew after 10, 30 and all events)
the agent drafts posts for the same briefs. Each draft is scored against the client's HIDDEN
playbook, which the agent never sees. Results go to results/learning_curve_<brand>.json and
are charted in the app.

Stages are simulated from one bank using `stage-N` tags written at seed time, and recall is
limited to raw facts (world + experience) so later observations don't leak into early stages.
The final "all + observations" stage uses everything, including Hindsight's consolidated
observations.

    python scripts/evaluate_learning_curve.py --brand brew-and-bloom --runs 2
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from resonance.agent import ContentAgent  # noqa: E402
from resonance.config import RESULTS_DIR  # noqa: E402
from resonance.llm import GroqChat  # noqa: E402
from resonance.memory import STAGES, load_dataset, open_memory  # noqa: E402
from resonance.scoring import score_draft  # noqa: E402

BRIEFS = {
    "brew-and-bloom": [
        "Promote our new winter drink, the Jaggery Mocha.",
        "We want more people to buy our Araku Cold Brew bean bags for home brewing.",
        "Announce that our Gachibowli café now opens at 7 AM.",
    ],
    "kinetic-wear": [
        "Launch the new StrideLite 2.0 running shorts.",
        "Get more people to sign up for our December 10K training plan.",
        "Push the FlexCore leggings restock.",
    ],
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand", default="brew-and-bloom")
    ap.add_argument("--runs", type=int, default=1, help="drafts per brief per stage")
    args = ap.parse_args()

    ds = load_dataset(args.brand)
    brand, gt = ds["brand"], ds["ground_truth"]
    n_events = len(ds["posts"]) + len(ds["feedback"])
    mem = open_memory(brand)
    agent = ContentAgent(GroqChat(), mem, brand)

    stages = [("No memory", 0, None, None)]
    stages += [(f"After {s} events", s, [f"stage-{s}"], ["world", "experience"]) for s in STAGES]
    stages += [(f"All {n_events} events", n_events, None, ["world", "experience"]),
               ("All events + learned observations", n_events, None, None)]

    rows = []
    for label, k, tags, types in stages:
        scores = []
        for brief in BRIEFS[args.brand]:
            for _ in range(args.runs):
                try:
                    d = agent.draft(brief, use_memory=k > 0, tags=tags, types=types, temperature=0.7)
                    s = score_draft(d.caption, gt, fmt=d.format, day=d.day, time=d.time).total
                    scores.append(s)
                    print(f"  [{label:<34}] {s:>3}  {d.format:<12} {d.day:<9} {d.time:<5}  {brief[:40]}")
                except Exception as e:  # noqa: BLE001
                    print(f"  [{label}] draft failed: {e}")
                time.sleep(0.5)
        if scores:
            rows.append({"stage": label, "events": k, "mean": round(statistics.mean(scores), 1),
                         "min": min(scores), "max": max(scores), "n": len(scores)})
            print(f"==> {label}: mean brand-fit {rows[-1]['mean']}")

    out = RESULTS_DIR / f"learning_curve_{args.brand}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"brand": brand["name"], "stages": rows,
                               "generated_at": time.strftime("%Y-%m-%d %H:%M")}, indent=2), encoding="utf-8")
    print(f"\nSaved {out}")
    mem.close()


if __name__ == "__main__":
    main()
