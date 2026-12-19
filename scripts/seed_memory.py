"""Load each brand's history (onboarding brief, 3 months of posts + metrics, client feedback)
into its own Hindsight memory bank.

    python scripts/seed_memory.py                 # all brands
    python scripts/seed_memory.py --brand brew-and-bloom --reset
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from resonance.memory import build_seed_items, list_brands, open_memory  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand", help="brand id (default: all)")
    ap.add_argument("--reset", action="store_true", help="delete the bank first")
    ap.add_argument("--async", dest="async_", action="store_true", help="retain asynchronously (faster)")
    args = ap.parse_args()

    for ds in list_brands():
        brand = ds["brand"]
        if args.brand and brand["id"] != args.brand:
            continue
        mem = open_memory(brand)
        print(f"\n=== {brand['name']}  ->  bank '{mem.bank_id}'  [{mem.backend}]")
        if args.reset:
            mem.reset()
            print("  bank reset")
        created = mem.ensure_bank()
        print("  bank created with mission, disposition and directives" if created else "  bank exists")
        items = build_seed_items(ds)
        t0 = time.time()
        n = mem.retain_items(items, batch_size=5, async_=args.async_)
        print(f"  retained {n} memories in {time.time() - t0:.0f}s")
        mm = mem.ensure_playbook()
        if mm:
            print("  'Brand Playbook' mental model ready")
        try:
            print("  memory stats:", mem.stats())
        except Exception as e:  # noqa: BLE001
            print("  stats unavailable:", e)
        mem.close()
    print("\nDone. Observations keep consolidating in the background for a minute or two.")


if __name__ == "__main__":
    main()
