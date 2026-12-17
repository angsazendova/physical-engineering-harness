import re
from dataclasses import dataclass


def compact(text: str, limit: int = 6000) -> str:
    if len(text) <= limit:
        return text
    marker, tail_marker = "\n[omitted middle; diagnostics]\n", "\n[tail]\n"
    width = (limit - len(marker) - len(tail_marker)) // 3
    if width < 1:
        return text[:limit]
    head, tail = text[:width], text[-width:]
    errors = [
        line[:width] for line in text[width:-width].splitlines()
        if re.search(r"\b(error|failed|exception|warning|traceback)\b", line, re.I)
    ]
    kept = "\n".join(dict.fromkeys(errors))[:width]
    return f"{head}{marker}{kept}{tail_marker}{tail}"


@dataclass
class Budget:
    max_steps: int = 30
    max_tokens: int = 140_000
    reserve_steps: int = 3
    reserve_tokens: int = 12_000
    reserve_seconds: int = 75
    steps: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_tokens: int = 0

    def record(self, usage: dict) -> tuple[int, int, int]:
        def count(value):
            return value if type(value) is int and 0 <= value <= (2**53 - 1) else 0

        prompt = count(usage.get("prompt_tokens"))
        completion = count(usage.get("completion_tokens"))
        details = usage.get("prompt_tokens_details")
        cache = min(prompt, count(details.get("cached_tokens") if isinstance(details, dict) else None))
        self.steps += 1
        self.input_tokens += prompt
        self.output_tokens += completion
        self.cache_tokens += cache
        return prompt, completion, cache

    def finalizing(self, seconds: float | None) -> bool:
        return (
            self.steps >= self.max_steps - self.reserve_steps
            or self.input_tokens + self.output_tokens >= self.max_tokens - self.reserve_tokens
            or (seconds is not None and seconds <= self.reserve_seconds)
        )

    def stopped(self, seconds: float | None) -> bool:
        return (self.steps >= self.max_steps or self.input_tokens + self.output_tokens >= self.max_tokens
                or (seconds is not None and seconds <= 10))
