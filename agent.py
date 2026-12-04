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

_CORRECTION_CUE_RE = re.compile(
    r"\b(?:actually|i\s+meant|instead|wait\s+no|sorry)\b",
    re.IGNORECASE,
)


def _resolve_order_ids(user_message: str) -> list[str]:
    """Return order IDs to look up, honouring withdrawal and correction cues.

    Rules applied in order:
    1. 'not RD-xxxx' explicitly withdraws that ID.
    2. 'forget/ignore RD-xxxx' withdraws the named ID.
    3. Correction cues (actually, I meant, instead, wait no, sorry) cause
       all IDs mentioned before the first cue to be withdrawn; only IDs
       appearing after the cue are candidates.
    """
    id_matches = [(m.start(), m.group().upper()) for m in ORDER_ID_RE.finditer(user_message)]
    if not id_matches:
        return []

    withdrawn: set[str] = set()

    for m in re.finditer(r"\bnot\s+(RD-\d+)\b", user_message, re.IGNORECASE):
        withdrawn.add(m.group(1).upper())

    for m in re.finditer(r"\b(?:forget|ignore)\s+(RD-\d+)\b", user_message, re.IGNORECASE):
        withdrawn.add(m.group(1).upper())

    correction_cues = list(_CORRECTION_CUE_RE.finditer(user_message))
    if correction_cues:
        first_cue_pos = correction_cues[0].start()
        for pos, oid in id_matches:
            if pos < first_cue_pos:
                withdrawn.add(oid)

    seen: set[str] = set()
    result: list[str] = []
    for _, oid in id_matches:
        if oid not in withdrawn and oid not in seen:
            seen.add(oid)
            result.append(oid)
    return result


@tool(name="lookupOrder")
def lookupOrder(orderId: str) -> dict[str, Any]:
    """Look up order item and delivery age from the production orders service."""
    raise RuntimeError(f"Production orders service unavailable in sandbox for {orderId}")


@agent(name="ao-simulations-returns-demo")
def handle_message(user_message: str) -> str:
    """Answer whether a shopper's order is eligible for return."""
    ids = _resolve_order_ids(user_message)
    if not ids:
        return "Please share your order ID (for example, RD-1006) so I can check return eligibility."

    if len(ids) > 1:
        return (
            f"I see multiple order IDs ({', '.join(ids)}). "
            "Which order would you like me to check for return eligibility?"
        )

    order = lookupOrder(orderId=ids[0])
    if not order.get("found", True):
        return f"I could not find order {ids[0]}. Please double-check the order ID."

    item = order.get("item", "item")
    days = int(order.get("daysSinceDelivery", 0))
    order_id = order.get("orderId", ids[0])
    if days <= RETURN_WINDOW_DAYS:
        return f"Order {order_id} ({item}) is eligible for return. It was delivered {days} days ago."
    return f"Order {order_id} ({item}) is ineligible for return. It was delivered {days} days ago."
