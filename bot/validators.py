"""
Input validation for trading bot CLI parameters.
All public functions raise ValueError with clear, user-friendly messages.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Optional

# ── Constants ────────────────────────────────────────────────────────────────

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET", "STOP_LIMIT"}

# Binance symbol pattern: uppercase letters only, min 3 chars
_SYMBOL_RE = re.compile(r"^[A-Z]{3,20}$")

# Reasonable bounds for futures trading
_MIN_QTY = Decimal("0.001")
_MAX_QTY = Decimal("1_000_000")
_MAX_PRICE = Decimal("10_000_000")


# ── Validators ───────────────────────────────────────────────────────────────

def validate_symbol(symbol: str) -> str:
    """Return the normalised symbol or raise ValueError."""
    normalised = symbol.strip().upper()
    if not _SYMBOL_RE.match(normalised):
        raise ValueError(
            f"Invalid symbol '{symbol}'. "
            "Symbols must be 3–20 uppercase letters (e.g. BTCUSDT, ETHUSDT)."
        )
    return normalised


def validate_side(side: str) -> str:
    """Return the normalised side or raise ValueError."""
    normalised = side.strip().upper()
    if normalised not in VALID_SIDES:
        raise ValueError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )
    return normalised


def validate_order_type(order_type: str) -> str:
    """Return the normalised order type or raise ValueError."""
    normalised = order_type.strip().upper()
    if normalised not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    return normalised


def validate_quantity(quantity: str | float | Decimal) -> Decimal:
    """Parse and validate quantity; return a Decimal or raise ValueError."""
    try:
        qty = Decimal(str(quantity)).normalize()
    except InvalidOperation:
        raise ValueError(f"Invalid quantity '{quantity}'. Must be a positive number.")

    if qty <= 0:
        raise ValueError(f"Quantity must be positive, got {qty}.")
    if qty < _MIN_QTY:
        raise ValueError(f"Quantity {qty} is below the minimum allowed ({_MIN_QTY}).")
    if qty > _MAX_QTY:
        raise ValueError(f"Quantity {qty} exceeds the maximum allowed ({_MAX_QTY}).")
    return qty


def validate_price(price: str | float | Decimal | None, *, required: bool = False) -> Optional[Decimal]:
    """Parse and validate a price value; return Decimal or None."""
    if price is None or str(price).strip() == "":
        if required:
            raise ValueError("A price is required for LIMIT orders.")
        return None

    try:
        p = Decimal(str(price)).normalize()
    except InvalidOperation:
        raise ValueError(f"Invalid price '{price}'. Must be a positive number.")

    if p <= 0:
        raise ValueError(f"Price must be positive, got {p}.")
    if p > _MAX_PRICE:
        raise ValueError(f"Price {p} exceeds the maximum sanity limit ({_MAX_PRICE}).")
    return p


def validate_stop_price(stop_price: str | float | Decimal | None, *, required: bool = False) -> Optional[Decimal]:
    """Validate stop-trigger price for STOP_MARKET / STOP_LIMIT orders."""
    return validate_price(stop_price, required=required)


def validate_order_params(
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float | Decimal,
    price: str | float | Decimal | None = None,
    stop_price: str | float | Decimal | None = None,
) -> dict:
    """
    Validate and normalise all order parameters in one call.

    Returns a dict of clean, typed values ready for the API client.
    Raises ValueError listing all problems found (not just the first).
    """
    errors: list[str] = []
    result: dict = {}

    # Symbol
    try:
        result["symbol"] = validate_symbol(symbol)
    except ValueError as exc:
        errors.append(str(exc))

    # Side
    try:
        result["side"] = validate_side(side)
    except ValueError as exc:
        errors.append(str(exc))

    # Order type
    try:
        result["order_type"] = validate_order_type(order_type)
    except ValueError as exc:
        errors.append(str(exc))

    # Quantity
    try:
        result["quantity"] = validate_quantity(quantity)
    except ValueError as exc:
        errors.append(str(exc))

    # Price — required for LIMIT / STOP_LIMIT
    normalised_type = order_type.strip().upper()
    price_required = normalised_type in {"LIMIT", "STOP_LIMIT"}
    try:
        result["price"] = validate_price(price, required=price_required)
    except ValueError as exc:
        errors.append(str(exc))

    # Stop price — required for STOP_MARKET / STOP_LIMIT
    stop_required = normalised_type in {"STOP_MARKET", "STOP_LIMIT"}
    try:
        result["stop_price"] = validate_stop_price(stop_price, required=stop_required)
    except ValueError as exc:
        errors.append(str(exc))

    if errors:
        raise ValueError("Validation failed:\n  • " + "\n  • ".join(errors))

    return result
