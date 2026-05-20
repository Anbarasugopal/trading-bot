#!/usr/bin/env python3
"""
Binance Futures Testnet Trading Bot — CLI entry point.

Usage examples
--------------
# Market buy
python cli.py order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# Limit sell
python cli.py order --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.1 --price 3500

# Stop-limit buy
python cli.py order --symbol BTCUSDT --side BUY --type STOP_LIMIT \
    --quantity 0.01 --price 68000 --stop-price 67500

# Account info
python cli.py account

# Cancel an order
python cli.py cancel --symbol BTCUSDT --order-id 123456789

# Interactive mode (bonus enhanced UX)
python cli.py interactive
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from decimal import Decimal
from typing import Optional

# ── Environment / config ──────────────────────────────────────────────────────
# API credentials are read from environment variables (12-factor).
# Export them before running:
#   export BINANCE_API_KEY="your_key"
#   export BINANCE_API_SECRET="your_secret"

_API_KEY = os.getenv("BINANCE_API_KEY", "")
_API_SECRET = os.getenv("BINANCE_API_SECRET", "")
_BASE_URL = os.getenv("BINANCE_BASE_URL", "https://testnet.binancefuture.com")

# ── Internal imports (after path is set) ─────────────────────────────────────
sys.path.insert(0, os.path.dirname(__file__))

from bot.logging_config import setup_logging
from bot.client import BinanceFuturesClient, BinanceAuthError, BinanceAPIError, BinanceNetworkError
from bot.orders import place_order, print_order_summary, print_order_result
from bot.validators import VALID_SIDES, VALID_ORDER_TYPES


# ── ANSI helpers ──────────────────────────────────────────────────────────────

_BOLD = "\033[1m"
_CYAN = "\033[36m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_RED = "\033[31m"
_DIM = "\033[2m"
_RESET = "\033[0m"

BANNER = f"""
{_CYAN}{_BOLD}
  ██████╗ ██╗███╗   ██╗ █████╗ ███╗   ██╗ ██████╗███████╗
  ██╔══██╗██║████╗  ██║██╔══██╗████╗  ██║██╔════╝██╔════╝
  ██████╔╝██║██╔██╗ ██║███████║██╔██╗ ██║██║     █████╗
  ██╔══██╗██║██║╚██╗██║██╔══██║██║╚██╗██║██║     ██╔══╝
  ██████╔╝██║██║ ╚████║██║  ██║██║ ╚████║╚██████╗███████╗
  ╚═════╝ ╚═╝╚═╝  ╚═══╝╚═╝  ╚═╝╚═╝  ╚═══╝ ╚═════╝╚══════╝
{_RESET}{_DIM}  Binance Futures Testnet Trading Bot  v1.0.0{_RESET}
"""


# ── Argument parser ───────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Binance Futures Testnet Trading Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable DEBUG-level console output.",
    )

    sub = parser.add_subparsers(dest="command", required=True, title="commands")

    # ── order ──────────────────────────────────────────────────────────────
    order_p = sub.add_parser("order", help="Place a new futures order.")
    order_p.add_argument("--symbol",     required=True,  help="Trading pair, e.g. BTCUSDT")
    order_p.add_argument("--side",       required=True,  choices=sorted(VALID_SIDES), help="BUY or SELL")
    order_p.add_argument("--type",       required=True,  dest="order_type",
                         choices=sorted(VALID_ORDER_TYPES), help="Order type")
    order_p.add_argument("--quantity",   required=True,  type=str, help="Order quantity (base asset)")
    order_p.add_argument("--price",      default=None,   type=str, help="Limit price (required for LIMIT/STOP_LIMIT)")
    order_p.add_argument("--stop-price", default=None,   dest="stop_price", type=str,
                         help="Stop trigger price (required for STOP_MARKET/STOP_LIMIT)")
    order_p.add_argument("--tif",        default="GTC",
                         choices=["GTC", "IOC", "FOK"], help="Time-in-force (default: GTC)")
    order_p.add_argument("--reduce-only", action="store_true", dest="reduce_only",
                         help="Mark order as reduce-only")
    order_p.add_argument("--client-id", default=None, dest="client_order_id",
                         help="Optional custom client order ID")

    # ── account ────────────────────────────────────────────────────────────
    sub.add_parser("account", help="Display account balances and margin info.")

    # ── positions ──────────────────────────────────────────────────────────
    pos_p = sub.add_parser("positions", help="Display open positions.")
    pos_p.add_argument("--symbol", default=None, help="Filter by symbol.")

    # ── open-orders ────────────────────────────────────────────────────────
    oo_p = sub.add_parser("open-orders", help="List all open orders.")
    oo_p.add_argument("--symbol", default=None, help="Filter by symbol.")

    # ── cancel ─────────────────────────────────────────────────────────────
    cancel_p = sub.add_parser("cancel", help="Cancel an open order by ID.")
    cancel_p.add_argument("--symbol",   required=True, help="Trading pair, e.g. BTCUSDT")
    cancel_p.add_argument("--order-id", required=True, dest="order_id", type=int)

    # ── interactive ────────────────────────────────────────────────────────
    sub.add_parser("interactive", help="Launch interactive order builder (bonus UX).")

    return parser


# ── Command handlers ──────────────────────────────────────────────────────────

def cmd_order(client: BinanceFuturesClient, args: argparse.Namespace, logger: logging.Logger) -> int:
    print_order_summary(
        symbol=args.symbol,
        side=args.side,
        order_type=args.order_type,
        quantity=args.quantity,
        price=args.price,
        stop_price=args.stop_price,
    )

    result = place_order(
        client,
        symbol=args.symbol,
        side=args.side,
        order_type=args.order_type,
        quantity=args.quantity,
        price=args.price,
        stop_price=args.stop_price,
        time_in_force=args.tif,
        reduce_only=args.reduce_only,
        client_order_id=args.client_order_id,
    )

    print_order_result(result)
    return 0 if result.success else 1


def cmd_account(client: BinanceFuturesClient, logger: logging.Logger) -> int:
    logger.info("Fetching account info…")
    try:
        info = client.get_account_info()
    except (BinanceAPIError, BinanceNetworkError) as exc:
        print(f"\n  {_RED}✗ {exc}{_RESET}\n")
        return 1

    assets = [a for a in info.get("assets", []) if float(a.get("walletBalance", 0)) > 0]

    print(f"\n{_BOLD}  ╔══ ACCOUNT INFO {'═' * 38}╗{_RESET}")
    print(f"  {'Asset':<12} {'Wallet Balance':>18} {'Available':>18} {'Unrealised PnL':>18}")
    print(f"  {'─'*12} {'─'*18} {'─'*18} {'─'*18}")
    for a in assets:
        pnl = float(a.get("unrealizedProfit", 0))
        pnl_color = _GREEN if pnl >= 0 else _RED
        print(
            f"  {a['asset']:<12} "
            f"{float(a['walletBalance']):>18.4f} "
            f"{float(a['availableBalance']):>18.4f} "
            f"{pnl_color}{pnl:>18.4f}{_RESET}"
        )
    print()
    return 0


def cmd_positions(client: BinanceFuturesClient, args: argparse.Namespace, logger: logging.Logger) -> int:
    logger.info("Fetching open positions…")
    try:
        positions = client.get_position_risk(symbol=args.symbol)
    except (BinanceAPIError, BinanceNetworkError) as exc:
        print(f"\n  {_RED}✗ {exc}{_RESET}\n")
        return 1

    open_pos = [p for p in positions if float(p.get("positionAmt", 0)) != 0]

    if not open_pos:
        print(f"\n  {_DIM}No open positions.{_RESET}\n")
        return 0

    print(f"\n{_BOLD}  ╔══ OPEN POSITIONS {'═' * 36}╗{_RESET}")
    print(f"  {'Symbol':<12} {'Amount':>12} {'Entry Price':>14} {'Mark Price':>12} {'PnL':>12} {'Leverage':>8}")
    print(f"  {'─'*12} {'─'*12} {'─'*14} {'─'*12} {'─'*12} {'─'*8}")
    for p in open_pos:
        amt = float(p["positionAmt"])
        pnl = float(p.get("unRealizedProfit", 0))
        pnl_color = _GREEN if pnl >= 0 else _RED
        print(
            f"  {p['symbol']:<12} "
            f"{amt:>12.4f} "
            f"{float(p.get('entryPrice',0)):>14.4f} "
            f"{float(p.get('markPrice',0)):>12.4f} "
            f"{pnl_color}{pnl:>12.4f}{_RESET} "
            f"{p.get('leverage','?'):>8}x"
        )
    print()
    return 0


def cmd_open_orders(client: BinanceFuturesClient, args: argparse.Namespace, logger: logging.Logger) -> int:
    logger.info("Fetching open orders…")
    try:
        orders = client.get_open_orders(symbol=args.symbol)
    except (BinanceAPIError, BinanceNetworkError) as exc:
        print(f"\n  {_RED}✗ {exc}{_RESET}\n")
        return 1

    if not orders:
        print(f"\n  {_DIM}No open orders.{_RESET}\n")
        return 0

    print(f"\n{_BOLD}  ╔══ OPEN ORDERS {'═' * 39}╗{_RESET}")
    print(f"  {'Order ID':>14} {'Symbol':<12} {'Side':<6} {'Type':<12} {'Qty':>10} {'Price':>12}")
    print(f"  {'─'*14} {'─'*12} {'─'*6} {'─'*12} {'─'*10} {'─'*12}")
    for o in orders:
        side_color = _GREEN if o["side"] == "BUY" else _RED
        print(
            f"  {o['orderId']:>14} "
            f"{o['symbol']:<12} "
            f"{side_color}{o['side']:<6}{_RESET} "
            f"{o['type']:<12} "
            f"{float(o.get('origQty', 0)):>10.4f} "
            f"{float(o.get('price', 0)):>12.4f}"
        )
    print()
    return 0


def cmd_cancel(client: BinanceFuturesClient, args: argparse.Namespace, logger: logging.Logger) -> int:
    logger.info("Cancelling order %s for %s", args.order_id, args.symbol)
    try:
        result = client.cancel_order(symbol=args.symbol.upper(), order_id=args.order_id)
        print(f"\n  {_GREEN}{_BOLD}✓ Order {result.get('orderId')} cancelled (status: {result.get('status')}).{_RESET}\n")
        return 0
    except (BinanceAPIError, BinanceNetworkError) as exc:
        print(f"\n  {_RED}✗ {exc}{_RESET}\n")
        return 1


def cmd_interactive(client: BinanceFuturesClient, logger: logging.Logger) -> int:
    """Enhanced interactive order builder with guided prompts and live validation."""

    def prompt(text: str, default: Optional[str] = None, choices: Optional[list] = None) -> str:
        hint = ""
        if choices:
            hint = f" [{'/'.join(choices)}]"
        if default:
            hint += f" (default: {default})"
        while True:
            try:
                val = input(f"  {_CYAN}?{_RESET} {text}{hint}: ").strip()
            except (KeyboardInterrupt, EOFError):
                print(f"\n  {_YELLOW}Aborted.{_RESET}\n")
                sys.exit(0)
            if not val and default:
                return default
            if choices and val.upper() not in [c.upper() for c in choices]:
                print(f"    {_RED}✗ Must be one of: {', '.join(choices)}{_RESET}")
                continue
            if val:
                return val if not choices else val.upper()
            print(f"    {_RED}✗ This field is required.{_RESET}")

    print(f"\n{_BOLD}  Interactive Order Builder{_RESET}")
    print(f"  {_DIM}Press Ctrl+C at any time to quit.{_RESET}\n")

    symbol = prompt("Symbol", default="BTCUSDT").upper()
    side = prompt("Side", choices=["BUY", "SELL"])
    order_type = prompt("Order type", choices=["MARKET", "LIMIT", "STOP_MARKET", "STOP_LIMIT"])
    quantity = prompt("Quantity")
    price = None
    stop_price = None

    if order_type in {"LIMIT", "STOP_LIMIT"}:
        price = prompt("Limit price")
    if order_type in {"STOP_MARKET", "STOP_LIMIT"}:
        stop_price = prompt("Stop trigger price")

    tif = "GTC"
    if order_type in {"LIMIT", "STOP_LIMIT"}:
        tif = prompt("Time-in-force", default="GTC", choices=["GTC", "IOC", "FOK"])

    # Confirm
    print(f"\n  {_BOLD}Review:{_RESET}")
    print_order_summary(
        symbol=symbol, side=side, order_type=order_type,
        quantity=quantity, price=price, stop_price=stop_price,
    )
    try:
        confirm = input(f"  {_YELLOW}?{_RESET} Confirm order? [y/N]: ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print(f"\n  {_YELLOW}Aborted.{_RESET}\n")
        return 0

    if confirm != "y":
        print(f"\n  {_YELLOW}Order cancelled by user.{_RESET}\n")
        return 0

    result = place_order(
        client,
        symbol=symbol, side=side, order_type=order_type,
        quantity=quantity, price=price, stop_price=stop_price,
        time_in_force=tif,
    )
    print_order_result(result)
    return 0 if result.success else 1


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    console_level = logging.DEBUG if args.verbose else logging.INFO
    logger = setup_logging(console_level=console_level)

    print(BANNER)

    # Guard: credentials required for all commands
    if not _API_KEY or not _API_SECRET:
        print(
            f"  {_RED}{_BOLD}✗ API credentials not set.{_RESET}\n"
            f"  {_DIM}Export BINANCE_API_KEY and BINANCE_API_SECRET before running.{_RESET}\n"
        )
        sys.exit(1)

    try:
        client = BinanceFuturesClient(_API_KEY, _API_SECRET, base_url=_BASE_URL)
    except BinanceAuthError as exc:
        print(f"  {_RED}✗ {exc}{_RESET}\n")
        sys.exit(1)

    # Route to command handler
    exit_code = 0
    command = args.command

    if command == "order":
        exit_code = cmd_order(client, args, logger)
    elif command == "account":
        exit_code = cmd_account(client, logger)
    elif command == "positions":
        exit_code = cmd_positions(client, args, logger)
    elif command == "open-orders":
        exit_code = cmd_open_orders(client, args, logger)
    elif command == "cancel":
        exit_code = cmd_cancel(client, args, logger)
    elif command == "interactive":
        exit_code = cmd_interactive(client, logger)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
