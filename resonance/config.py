"""Central configuration, read from environment variables / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # optional dependency
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "brands"
RESULTS_DIR = ROOT / "results"


@dataclass(frozen=True)
class Settings:
    hindsight_url: str = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.vectorize.io")
    hindsight_api_key: str | None = os.getenv("HINDSIGHT_API_KEY") or None
    groq_api_key: str | None = os.getenv("GROQ_API_KEY") or None
    primary_model: str = os.getenv("RESONANCE_MODEL", "openai/gpt-oss-120b")
    fallback_model: str = os.getenv("RESONANCE_FALLBACK_MODEL", "openai/gpt-oss-20b")
    bank_prefix: str = os.getenv("RESONANCE_BANK_PREFIX", "resonance")
    # "hindsight" (default) or "local" (offline fallback, no Hindsight features)
    memory_backend: str = os.getenv("RESONANCE_MEMORY_BACKEND", "hindsight")

    def bank_id(self, brand_id: str) -> str:
        return f"{self.bank_prefix}-{brand_id}"


settings = Settings()
