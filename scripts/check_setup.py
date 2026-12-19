"""Quick sanity check: are the API keys set and do Hindsight + Groq respond?

    python scripts/check_setup.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from resonance.config import settings  # noqa: E402


def main() -> int:
    ok = True
    print("Hindsight URL :", settings.hindsight_url)
    print("Hindsight key :", "set" if settings.hindsight_api_key else "MISSING")
    print("Groq key      :", "set" if settings.groq_api_key else "MISSING")

    try:
        from hindsight_client import Hindsight

        hs = Hindsight(base_url=settings.hindsight_url, api_key=settings.hindsight_api_key, timeout=30)
        v = hs.get_version()
        print("Hindsight     : OK", getattr(v, "api_version", "") or v)
        try:
            hs.close()
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        ok = False
        print("Hindsight     : FAILED ->", e)

    try:
        from resonance.llm import GroqChat

        llm = GroqChat()
        out = llm.complete_json("You are a test.", 'Return {"ok": true}', max_tokens=300)
        print("Groq          : OK", out, "via", llm.last_model_used)
    except Exception as e:  # noqa: BLE001
        ok = False
        print("Groq          : FAILED ->", e)

    print("\nAll good - run: python scripts/seed_memory.py" if ok else "\nFix the failures above first.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
