"""
High-level order placement logic.

Sits between the CLI and the raw API client:
  • Calls validators before touching the network
  • Enriches / formats the Binance response for display
  • Returns a typed OrderResult dataclass
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

from .client import BinanceFuturesClient, BinanceError
from .validators import validate_order_params

logger = logging.getLogger("trading_bot.orders")


# ── Result dataclass ─────────────────────────────────────────────────────────

@dataclass
class OrderResult:
    success: bool
    order_id: Optional[int] = None
    client_order_id: Optional[str] = None
    symbol: Optional[str] = None
    side: Optional[str] = None
    order_type: Optional[str] = None
    orig_qty: Optional[Decimal] = None
    executed_qty: Optional[Decimal] = None
    avg_price: Optional[Decimal] = None
    price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None
    status: Optional[str] = None
    time_in_force: Optional[str] = None
    created_time: Optional[int] = None
    raw: dict = field(default_factory=dict)
    error: Optional[str] = None

    # ── Convenience ──────────────────────────────────────────────────────────

    @classmethod
    def from_api(cls, data: dict) -> "OrderResult":
        def _dec(val: Optional[str]) -> Optional[Decimal]:
            if val is None or val == "":
                return None
            try:
                return Decimal(val)
            except Exception:
                return None

        return cls(
            success=True,
            order_id=data.get("orderId"),
            client_order_id=data.get("clientOrderId"),
            symbol=data.get("symbol"),
            side=data.get("side"),
            order_type=data.get("type"),
            orig_qty=_dec(data.get("origQty")),
            executed_qty=_dec(data.get("executedQty")),
            avg_price=_dec(data.get("avgPrice")),
            price=_dec(data.get("price")),
            stop_price=_dec(data.get("stopPrice")),
            status=data.get("status"),
            time_in_force=data.get("timeInForce"),
            created_time=data.get("updateTime") or data.get("time"),
            raw=data,
        )

    @classmethod
    def from_error(cls, error: str) -> "OrderResult":
        return cls(success=False, error=error)


# ── Order-placement functions ─────────────────────────────────────────────────

def place_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float | Decimal,
    price: str | float | Decimal | None = None,
    stop_price: str | float | Decimal | None = None,
    time_in_force: str = "GTC",
    reduce_only: bool = False,
    position_side: str = "BOTH",
    client_order_id: Optional[str] = None,
) -> OrderResult:
    """
    Validate inputs, call the API, and return an OrderResult.

    Never raises – errors are returned as OrderResult(success=False).
    """
    # 1. Validate
    try:
        params = validate_order_params(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
        )
    except ValueError as exc:
        logger.warning("Order validation failed", extra={"reason": str(exc)})
        return OrderResult.from_error(str(exc))

    # 2. Log request summary
    logger.info(
        "Order request",
        extra={
            "symbol": params["symbol"],
            "side": params["side"],
            "order_type": params["order_type"],
            "quantity": str(params["quantity"]),
            "price": str(params["price"]) if params.get("price") else "MARKET",
            "stop_price": str(params["stop_price"]) if params.get("stop_price") else None,
            "reduce_only": reduce_only,
        },
    )

    # 3. Place order via API client
    try:
        raw = client.place_order(
            symbol=params["symbol"],
            side=params["side"],
            order_type=params["order_type"],
            quantity=params["quantity"],
            price=params.get("price"),
            stop_price=params.get("stop_price"),
            time_in_force=time_in_force,
            reduce_only=reduce_only,
            position_side=position_side,
            client_order_id=client_order_id,
        )
    except BinanceError as exc:
        logger.error("Order placement failed", extra={"error": str(exc)})
        return OrderResult.from_error(str(exc))
    except Exception as exc:
        logger.exception("Unexpected error during order placement")
        return OrderResult.from_error(f"Unexpected error: {exc}")

    result = OrderResult.from_api(raw)

    logger.info(
        "Order result",
        extra={
            "success": result.success,
            "order_id": result.order_id,
            "status": result.status,
            "executed_qty": str(result.executed_qty),
            "avg_price": str(result.avg_price),
        },
    )

    return result


# ── Pretty-print helpers ──────────────────────────────────────────────────────

_BORDER = "─" * 56
_GREEN = "\033[32m"
_RED = "\033[31m"
_CYAN = "\033[36m"
_YELLOW = "\033[33m"
_BOLD = "\033[1m"
_DIM = "\033[2m"
_RESET = "\033[0m"


def _row(label: str, value: str, color: str = "") -> str:
    padded_label = f"{label:<20}"
    return f"  {_DIM}{padded_label}{_RESET} {color}{value}{_RESET}"


def print_order_summary(
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str,
    price: Optional[str] = None,
    stop_price: Optional[str] = None,
) -> None:
    """Print the order request summary box to stdout."""
    side_color = _GREEN if side.upper() == "BUY" else _RED
    print(f"\n{_BOLD}  ╔══ ORDER REQUEST {'═' * 37}╗{_RESET}")
    print(_row("Symbol", symbol, _CYAN))
    print(_row("Side", side.upper(), side_color + _BOLD))
    print(_row("Type", order_type.upper()))
    print(_row("Quantity", quantity))
    if price:
        print(_row("Limit Price", price, _YELLOW))
    if stop_price:
        print(_row("Stop Price", stop_price, _YELLOW))
    print(f"  {_BOLD}{'─' * 56}{_RESET}")


def print_order_result(result: OrderResult) -> None:
    """Print the order response box to stdout."""
    if result.success:
        status_color = _GREEN if result.status in {"FILLED", "NEW"} else _YELLOW
        print(f"  {_BOLD}  ORDER RESPONSE{_RESET}")
        print(_row("Order ID", str(result.order_id), _BOLD))
        print(_row("Client Order ID", str(result.client_order_id)))
        print(_row("Status", str(result.status), status_color + _BOLD))
        print(_row("Executed Qty", str(result.executed_qty or "0")))
        avg = str(result.avg_price) if result.avg_price and result.avg_price != Decimal("0") else "N/A (pending)"
        print(_row("Avg Price", avg))
        if result.time_in_force:
            print(_row("Time In Force", result.time_in_force))
        print(f"\n  {_GREEN}{_BOLD}✓ Order placed successfully!{_RESET}\n")
    else:
        print(f"  {_BOLD}  ORDER FAILED{_RESET}")
        print(_row("Error", str(result.error), _RED))
        print(f"\n  {_RED}{_BOLD}✗ Order was not placed.{_RESET}\n")
