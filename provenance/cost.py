"""What a model call costs, from the usage the API reports.

Prices are dollars per million tokens for Claude Opus 5.5 through the Message
Batches API, which bills every token at half the standard rate: $4 input and
$20 output standard, a cache read at 0.05 of input, a five-minute cache write at
1.25 of input (Anthropic's model and pricing pages, read 2026-12-06).
"""

from __future__ import annotations

from dataclasses import dataclass

STANDARD = {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00}
BATCH = {key: value / 2 for key, value in STANDARD.items()}


@dataclass
class Usage:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0
    requests: int = 0

    def add(self, usage: dict[str, int] | None) -> None:
        if not usage:
            return
        self.requests += 1
        self.input += usage.get("input_tokens") or 0
        self.output += usage.get("output_tokens") or 0
        self.cache_read += usage.get("cache_read_input_tokens") or 0
        self.cache_write += usage.get("cache_creation_input_tokens") or 0

    @property
    def total_input(self) -> int:
        return self.input + self.cache_read + self.cache_write

    def dollars(self, *, batch: bool = True) -> float:
        price = BATCH if batch else STANDARD
        return (
            self.input * price["input"]
            + self.output * price["output"]
            + self.cache_read * price["cache_read"]
            + self.cache_write * price["cache_write"]
        ) / 1_000_000

    def as_dict(self, *, batch: bool = True) -> dict[str, float | int]:
        return {
            "requests": self.requests,
            "input_tokens": self.input,
            "cache_read_input_tokens": self.cache_read,
            "cache_creation_input_tokens": self.cache_write,
            "output_tokens": self.output,
            "dollars": round(self.dollars(batch=batch), 4),
        }
