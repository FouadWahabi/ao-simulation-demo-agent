"""Returns Assistant agent (baseline implementation).

Instrumented with Datadog LLM Observability decorators. During Datadog Simulations,
the runtime shim intercepts `lookupOrder` before real database code runs.
"""

from __future__ import annotations

import re
from typing import Any

try:
    from ddtrace.llmobs.decorators import agent, tool
except ImportError:
    def agent(*_args: Any, **_kwargs: Any):
        return lambda fn: fn

    def tool(*_args: Any, **_kwargs: Any):
        return lambda fn: fn

ORDER_ID_RE = re.compile(r"RD-\d+", re.IGNORECASE)
RETURN_WINDOW_DAYS = 30


@tool(name="lookupOrder")
def lookupOrder(orderId: str) -> dict[str, Any]:
    """Look up order item and delivery age from the production orders service."""
    raise RuntimeError(f"Production orders service unavailable in sandbox for {orderId}")


@agent(name="ao-simulations-returns-demo")
def handle_message(user_message: str) -> str:
    """Answer whether a shopper's order is eligible for return."""
    # Deduplicate while preserving first-seen order.
    seen: set[str] = set()
    ids: list[str] = []
    for m in ORDER_ID_RE.findall(user_message):
        uid = m.upper()
        if uid not in seen:
            seen.add(uid)
            ids.append(uid)

    if not ids:
        return "Please share your order ID (for example, RD-1006) so I can check return eligibility."

    def _describe(oid: str) -> str:
        order = lookupOrder(orderId=oid)
        if not order.get("found", True):
            return f"Order {oid}: I could not find this order. Please double-check the order ID."
        item = order.get("item", "item")
        days = int(order.get("daysSinceDelivery", 0))
        resolved_id = order.get("orderId", oid)
        if days <= RETURN_WINDOW_DAYS:
            return f"Order {resolved_id} ({item}) is eligible for return. It was delivered {days} days ago."
        return f"Order {resolved_id} ({item}) is ineligible for return. It was delivered {days} days ago."

    if len(ids) == 1:
        return _describe(ids[0])

    # Multiple distinct IDs: look up and answer for every one of them.
    parts = [_describe(oid) for oid in ids]
    return "\n".join(parts)
