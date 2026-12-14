"""One durable cost ceiling across all P3 processes, including ambiguous failures and retries."""
from __future__ import annotations

import sqlite3
from pathlib import Path

# Standard direct API, USD per 1M tokens converted to integer nanodollars/token.
# DeepSeek: peak uncached rate, even for cache hits or off-peak calls.
RATES = {"gpt4o": (2500, 10000), "claude46": (3000, 15000), "deepseek_v4": (1320, 3960)}
LIMIT = 57_000_000_000  # Leave $3 below the user's $60 cap.
LEDGER = "budget.sqlite"


class Meter:
    def __init__(self, folder: Path):
        path = folder / LEDGER
        if path.is_symlink() or (not path.exists() and any(folder.glob("*_profile.jsonl"))):
            raise RuntimeError("Missing or symlinked budget ledger. Reconcile before resuming.")
        self.db = sqlite3.connect(path, timeout=30)
        self.db.execute("PRAGMA synchronous = FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS budget "
                        "(teacher TEXT PRIMARY KEY, attempts INTEGER, settled INTEGER, "
                        "input_tokens INTEGER, output_tokens INTEGER, spent INTEGER, held INTEGER)")
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO budget VALUES (?,0,0,0,0,0,0)", [(k,) for k in RATES])

    def report(self):
        amounts = self.db.execute("SELECT teacher, attempts, settled, input_tokens, output_tokens, spent, held "
                                  "FROM budget ORDER BY teacher").fetchall()
        return {t: dict(attempts=a, settled=b, input_tokens=i, output_tokens=o,
                        upper_cost_usd=s / 1e9, pending_or_failed_usd=h / 1e9) for t, a, b, i, o, s, h in amounts}

    def reserve(self, teacher, request):
        # Short English text only. Reserve a token per UTF-8 byte plus 256 for
        # message framing. Reserve *before* the transport, including every retry.
        count = len((request.system + request.user).encode("utf-8")) + 256
        if request.max_tokens != 8 or count > 1500:
            raise ValueError("Unexpected P3 token budget")
        rin, rout = RATES[teacher]
        hold = count * rin + 8 * rout
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            total = self.db.execute("SELECT SUM(spent+held) FROM budget").fetchone()[0]
            if total + hold > LIMIT:
                raise RuntimeError("P3 budget exhausted")
            self.db.execute("UPDATE budget SET attempts=attempts+1, held=held+? WHERE teacher=?", (hold, teacher))
        return hold

    def settle(self, teacher, hold, usage):
        i, o = usage.get("input_tokens"), usage.get("output_tokens")
        if type(i) is not int or type(o) is not int or i <= 0 or not 0 <= o <= 8:
            raise ValueError("Missing or invalid P3 token usage")
        rin, rout = RATES[teacher]
        cost = i * rin + o * rout
        with self.db:
            self.db.execute("UPDATE budget SET settled=settled+1, input_tokens=input_tokens+?, "
                            "output_tokens=output_tokens+?, spent=spent+?, held=held-? WHERE teacher=?",
                            (i, o, cost, hold, teacher))
        if cost > hold:
            raise RuntimeError("Unexpected provider overhead")


class MeteredTransport:
    """The outer LLMClient can retry. The inner SDK must make exactly one attempt per reservation."""

    def __init__(self, raw, teacher, meter):
        self.name = raw.name
        self.raw, self.teacher, self.meter = raw, teacher, meter
        self.raw.client.max_retries = 0
        if self.raw.client.max_retries != 0:
            raise RuntimeError("Disable SDK retries before making paid calls")

    async def complete(self, request):
        hold = self.meter.reserve(self.teacher, request)
        response = await self.raw.complete(request)
        self.meter.settle(self.teacher, hold, response.usage)
        return response
