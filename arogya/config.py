"""Settings, prices, and a spending stop shared by the app and evaluation."""

import json
import os
import threading
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RUNTIME = ROOT / ".runtime"

# OpenAI standard prices in USD per 1M tokens (input, output), checked 2026-12-12 at
# https://developers.openai.com/api/docs/pricing. Cached input is counted at full price.
PRICES = {
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "text-embedding-3-small": (0.02, 0.0),
}


def load_settings():
    load_dotenv(ROOT / ".env")
    # LangGraph installs LangSmith. Keep its tracing off so data goes only where configured.
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"


def setting(name, default):
    return os.getenv(name, "").strip() or default


class BudgetExceeded(RuntimeError):
    """The estimated spending limit was reached, so no further request was sent."""


class Ledger:
    """Add up estimated OpenAI spending across runs, and stop at the limit."""

    def __init__(self, path=RUNTIME / "spend.json"):
        self.path = path
        self.lock = threading.Lock()

    def total(self):
        return json.loads(self.path.read_text())["usd"] if self.path.exists() else 0.0

    def check(self):
        limit = float(setting("BUDGET_USD", "2.00"))
        if self.total() >= limit:
            raise BudgetExceeded(f"The ${limit:.2f} spending limit in .env has been reached.")

    def add(self, model, input_tokens, output_tokens=0):
        if model not in PRICES:
            raise ValueError(f"Add a price for {model} in arogya/config.py before using it.")
        price_in, price_out = PRICES[model]
        cost = (input_tokens * price_in + output_tokens * price_out) / 1_000_000
        with self.lock:
            self.path.parent.mkdir(exist_ok=True)
            self.path.write_text(json.dumps({"usd": round(self.total() + cost, 6)}))
        return cost
