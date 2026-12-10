import logging
import time
from dataclasses import dataclass, field

from app.schemas.chat import Usage
from app.schemas.model import Pricing

metrics_logger = logging.getLogger("orchestration.metrics")


def _ms(start: float | None, end: float | None) -> float | None:
    return round((end - start) * 1000, 1) if start is not None and end is not None else None


@dataclass
class RequestMetrics:
    request_id: str
    user_id: str
    model_config_id: str
    provider: str
    model_id: str
    stream: bool
    pricing: Pricing | None = None
    started_at: float = field(default_factory=time.perf_counter)
    first_token_at: float | None = None
    ended_at: float | None = None
    status: str = "pending"
    error_code: str | None = None
    usage: Usage | None = None

    def first_token(self) -> None:
        if self.first_token_at is None:
            self.first_token_at = time.perf_counter()

    def finish(self, status: str, *, usage: Usage | None = None, error_code: str | None = None) -> None:
        if self.ended_at is not None:
            return
        self.ended_at = time.perf_counter()
        self.status = status
        self.error_code = error_code
        self.usage = usage or self.usage

    def estimated_cost(self) -> float | None:
        if not self.pricing or not self.usage:
            return None
        cost = 0.0
        if self.usage.input_tokens:
            cost += self.usage.input_tokens * self.pricing.input_per_million_tokens / 1_000_000
        if self.usage.output_tokens:
            cost += self.usage.output_tokens * self.pricing.output_per_million_tokens / 1_000_000
        return round(cost, 6)

    def as_fields(self) -> dict:
        return {
            "event": "chat_completion",
            "request_id": self.request_id,
            "user_id": self.user_id,
            "model_config_id": self.model_config_id,
            "provider": self.provider,
            "model_id": self.model_id,
            "stream": self.stream,
            "status": self.status,
            "error_code": self.error_code,
            "latency_ms": _ms(self.started_at, self.ended_at),
            "ttft_ms": _ms(self.started_at, self.first_token_at),
            "generation_ms": _ms(self.first_token_at, self.ended_at),
            "input_tokens": self.usage.input_tokens if self.usage else None,
            "output_tokens": self.usage.output_tokens if self.usage else None,
            "estimated_cost": self.estimated_cost(),
            "cost_currency": self.pricing.currency if self.pricing else None,
        }

    def log(self) -> None:
        if self.ended_at is None:
            self.finish("unknown")
        level = logging.INFO if self.status in ("success", "cancelled") else logging.WARNING
        metrics_logger.log(level, "chat_completion", extra={"fields": self.as_fields()})
