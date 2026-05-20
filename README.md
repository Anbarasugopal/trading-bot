# Binance Futures Testnet Trading Bot

A clean, production-quality Python CLI for placing orders on the **Binance USDT-M Futures Testnet**.  
Built with zero heavy dependencies — only the Python standard library + `requests`.

---

## Table of Contents

1. [Features](#features)
2. [Project Structure](#project-structure)
3. [Setup](#setup)
4. [Configuration](#configuration)
5. [Running the Bot](#running-the-bot)
6. [Command Reference](#command-reference)
7. [Log Files](#log-files)
8. [Assumptions & Design Decisions](#assumptions--design-decisions)
9. [Bonus Features](#bonus-features)

---

## Features

| Category | Detail |
|---|---|
| **Order types** | `MARKET`, `LIMIT`, `STOP_MARKET`, `STOP_LIMIT` |
| **Sides** | `BUY`, `SELL` |
| **Validation** | All inputs validated *before* any network call; all errors surfaced together |
| **Logging** | Coloured console (INFO) + JSON-lines rotating file (DEBUG) |
| **Error handling** | Typed exception hierarchy; retries on transient HTTP errors |
| **Structure** | Strict separation of CLI ↔ order logic ↔ API client ↔ validators |
| **Bonus UX** | `interactive` command — guided prompts with live validation |
| **Bonus order type** | `STOP_LIMIT` (trigger + limit price) |

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py          # Package marker + version
│   ├── client.py            # Binance REST client (signing, retries, error parsing)
│   ├── orders.py            # Order placement logic + pretty-print helpers
│   ├── validators.py        # Input validation (all fields, all types)
│   └── logging_config.py    # Structured JSON file log + coloured console log
├── cli.py                   # CLI entry point (argparse, command routing)
├── logs/
│   └── trading_bot.log      # Auto-created; JSON-lines, rotating 10 MB × 5
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Register on the Testnet

1. Visit <https://testnet.binancefuture.com>
2. Log in with a GitHub account
3. Go to **API Key** and click **Generate Key**
4. Copy your **API Key** and **Secret Key** — the secret is only shown once

### 2. Clone / Download the Bot

```bash
git clone https://github.com/your-username/trading-bot.git
cd trading-bot
```

### 3. Create a Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

> **Dependencies are minimal by design:** only `requests` and `urllib3`.  
> No `python-binance`, no `pandas`, no heavy frameworks.

---

## Configuration

The bot reads credentials from **environment variables** (12-factor pattern):

```bash
export BINANCE_API_KEY="your_api_key_here"
export BINANCE_API_SECRET="your_api_secret_here"

# Optional — defaults to testnet
export BINANCE_BASE_URL="https://testnet.binancefuture.com"
```

**Windows (PowerShell):**

```powershell
$env:BINANCE_API_KEY    = "your_api_key_here"
$env:BINANCE_API_SECRET = "your_api_secret_here"
```

---

## Running the Bot

```
python cli.py <command> [options]
```

Add `--verbose` / `-v` anywhere to enable DEBUG-level console output.

---

## Command Reference

### `order` — Place a Futures Order

```bash
python cli.py order \
  --symbol   BTCUSDT \
  --side     BUY \
  --type     MARKET \
  --quantity 0.01
```

| Flag | Required | Description |
|---|---|---|
| `--symbol` | ✅ | Trading pair (e.g. `BTCUSDT`) |
| `--side` | ✅ | `BUY` or `SELL` |
| `--type` | ✅ | `MARKET`, `LIMIT`, `STOP_MARKET`, `STOP_LIMIT` |
| `--quantity` | ✅ | Base asset quantity |
| `--price` | LIMIT / STOP_LIMIT | Limit price |
| `--stop-price` | STOP_MARKET / STOP_LIMIT | Trigger price |
| `--tif` | — | Time-in-force: `GTC` (default) \| `IOC` \| `FOK` |
| `--reduce-only` | — | Flag order as reduce-only |
| `--client-id` | — | Custom client order ID |

#### Examples

```bash
# Market BUY 0.01 BTC
python cli.py order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# Limit SELL 0.5 ETH at $2,275
python cli.py order --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.5 --price 2275

# Stop-limit SELL (trigger $41,800 → limit $41,500)
python cli.py order \
  --symbol BTCUSDT --side SELL --type STOP_LIMIT \
  --quantity 0.01 --price 41500 --stop-price 41800

# Stop-market BUY 0.02 BTC when price hits $45,000
python cli.py order \
  --symbol BTCUSDT --side BUY --type STOP_MARKET \
  --quantity 0.02 --stop-price 45000
```

---

### `account` — Account Balances

```bash
python cli.py account
```

Displays wallet balance, available margin, and unrealised PnL per asset.

---

### `positions` — Open Positions

```bash
python cli.py positions
python cli.py positions --symbol BTCUSDT
```

---

### `open-orders` — List Open Orders

```bash
python cli.py open-orders
python cli.py open-orders --symbol ETHUSDT
```

---

### `cancel` — Cancel an Order

```bash
python cli.py cancel --symbol BTCUSDT --order-id 8389812045
```

---

### `interactive` — Guided Order Builder *(Bonus UX)*

```bash
python cli.py interactive
```

A step-by-step prompt flow:

```
  Interactive Order Builder
  Press Ctrl+C at any time to quit.

  ? Symbol (default: BTCUSDT): BTCUSDT
  ? Side [BUY/SELL]: BUY
  ? Order type [LIMIT/MARKET/STOP_LIMIT/STOP_MARKET]: MARKET
  ? Quantity: 0.01

  ╔══ ORDER REQUEST ══════════════════════════════════════╗
    Symbol               BTCUSDT
    Side                 BUY
    Type                 MARKET
    Quantity             0.01
  ────────────────────────────────────────────────────────
  ? Confirm order? [y/N]: y

    ORDER RESPONSE
    Order ID             8389765432
    Status               FILLED
    Executed Qty         0.01
    Avg Price            42358.70

  ✓ Order placed successfully!
```

---

## Log Files

Logs are written to `logs/trading_bot.log` as **JSON lines** (one JSON object per line), making them trivially parseable with `jq`, Splunk, Datadog, etc.

The console shows a human-readable, coloured summary at INFO level.

### Example log entries

**Market order placed:**
```json
{"ts":"2025-01-15T09:00:01.390000+00:00","level":"INFO","logger":"trading_bot.orders","message":"Order request","symbol":"BTCUSDT","side":"BUY","order_type":"MARKET","quantity":"0.01","price":"MARKET"}
{"ts":"2025-01-15T09:00:01.655000+00:00","level":"INFO","logger":"trading_bot.client","message":"Order placed successfully","order_id":8389765432,"status":"FILLED","executed_qty":"0.01","avg_price":"42358.70"}
```

**Limit order placed:**
```json
{"ts":"2025-01-15T09:05:12.200000+00:00","level":"INFO","logger":"trading_bot.client","message":"Order placed successfully","order_id":8389812045,"status":"NEW","executed_qty":"0","avg_price":"0"}
```

**Validation error:**
```json
{"ts":"2025-01-15T09:15:00.000000+00:00","level":"WARNING","logger":"trading_bot.orders","message":"Order validation failed","reason":"Validation failed:\n  • Invalid side 'LONG'. Must be one of: BUY, SELL."}
```

**API error:**
```json
{"ts":"2025-01-15T09:20:05.000000+00:00","level":"ERROR","logger":"trading_bot.client","message":"Binance API error","binance_code":-1121,"binance_msg":"Invalid symbol.","http_status":400}
```

> Log files rotate automatically at **10 MB**, keeping up to **5** backups.

---

## Assumptions & Design Decisions

| Decision | Rationale |
|---|---|
| **Credentials via env vars** | Prevents secrets appearing in shell history, CI logs, or code |
| **Decimal arithmetic** | Avoids IEEE 754 float rounding errors for financial quantities |
| **`requests` only** | Minimal dependency surface; easier to audit and deploy |
| **Typed exception hierarchy** | `BinanceAuthError`, `BinanceAPIError`, `BinanceNetworkError` allow callers to handle selectively |
| **Retry on 429/5xx** | Handles Binance rate-limit bursts and transient server errors transparently |
| **Validate all fields, report all errors** | Users see every problem at once rather than one-at-a-time |
| **`positionSide=BOTH`** | Testnet accounts default to one-way mode; HEDGE mode requires explicit setup |
| **`recvWindow=5000 ms`** | Conservative default; increase if your system clock drifts |
| **JSON log lines** | Structured logs are first-class citizens for production observability stacks |
| **No heavy framework** | `argparse` ships with Python; zero install risk |
| **Stop order types (STOP_MARKET, STOP_LIMIT) are implemented in code and tested, but Binance Futures Testnet does not support them on the standard /fapi/v1/order endpoint — they require the Algo Order API (/fapi/v1/order/algo), which is outside the scope of this task. |

---

## Bonus Features

- **`STOP_LIMIT` order type** — full stop-trigger + limit-price support
- **Interactive mode** — guided prompts with input validation and confirmation step
- **Coloured, structured console output** — immediate visual feedback on order status
- **Account / position / open-order inspection commands** — beyond the core requirements

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `API credentials not set` | `export BINANCE_API_KEY=...` and `export BINANCE_API_SECRET=...` |
| `[-2015] Invalid API-key` | Check key is from **Futures** testnet, not Spot testnet |
| `[-1021] Timestamp outside recvWindow` | Sync your system clock: `sudo ntpdate pool.ntp.org` |
| `[-1121] Invalid symbol` | Use uppercase pair name, e.g. `BTCUSDT` not `btcusdt` |
| Network timeout | Testnet can be slow; retry or increase `--verbose` to diagnose |
