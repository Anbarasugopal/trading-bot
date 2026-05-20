"""
Binance Futures (USDT-M) REST API client.

Handles:
  • HMAC-SHA256 request signing
  • Timestamping + recvWindow
  • Retry with exponential back-off on transient failures
  • Structured logging of every request and response
  • Typed exception hierarchy
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
import urllib.parse
from decimal import Decimal
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger("trading_bot.client")

# ── Exception hierarchy ───────────────────────────────────────────────────────


class BinanceError(Exception):
    """Base class for all client-raised errors."""


class BinanceAPIError(BinanceError):
    """Raised when Binance returns a non-2xx status or an error payload."""

    def __init__(self, message: str, *, code: Optional[int] = None, status_code: Optional[int] = None):
        super().__init__(message)
        self.code = code                  # Binance error code (e.g. -1121)
        self.status_code = status_code    # HTTP status code


class BinanceNetworkError(BinanceError):
    """Raised on connection / timeout failures."""


class BinanceAuthError(BinanceError):
    """Raised when API key or secret is missing / invalid."""


# ── Client ───────────────────────────────────────────────────────────────────

_TESTNET_BASE = "https://testnet.binancefuture.com"

_TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}


def _build_session(*, max_retries: int = 3) -> requests.Session:
    retry = Retry(
        total=max_retries,
        backoff_factor=0.5,
        status_forcelist=_TRANSIENT_STATUS_CODES,
        allowed_methods={"GET", "POST", "DELETE"},
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class BinanceFuturesClient:
    """
    Thin, dependency-light wrapper around the Binance USDT-M Futures REST API.

    Parameters
    ----------
    api_key:       Binance Futures Testnet API key.
    api_secret:    Corresponding API secret.
    base_url:      Override default testnet base URL (useful for mocking).
    recv_window:   Maximum server lag tolerance in milliseconds (default 5000).
    timeout:       HTTP request timeout in seconds (default 10).
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        *,
        base_url: str = _TESTNET_BASE,
        recv_window: int = 5_000,
        timeout: int = 10,
    ) -> None:
        if not api_key or not api_secret:
            raise BinanceAuthError("Both api_key and api_secret must be provided.")

        self._api_key = api_key
        self._api_secret = api_secret
        self._base_url = base_url.rstrip("/")
        self._recv_window = recv_window
        self._timeout = timeout
        self._session = _build_session()
        self._session.headers.update({"X-MBX-APIKEY": self._api_key})

        logger.info(
            "BinanceFuturesClient initialised",
            extra={"base_url": self._base_url, "recv_window": recv_window},
        )

    # ── Private helpers ───────────────────────────────────────────────────────

    def _sign(self, params: dict) -> str:
        """Return HMAC-SHA256 hex signature of the query-string encoded params."""
        query = urllib.parse.urlencode(params)
        return hmac.new(
            self._api_secret.encode("utf-8"),
            query.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _signed_params(self, extra: dict) -> dict:
        params = {
            "timestamp": int(time.time() * 1000),
            "recvWindow": self._recv_window,
            **extra,
        }
        params["signature"] = self._sign(params)
        return params

    def _request(self, method: str, path: str, *, params: dict | None = None, signed: bool = False) -> Any:
        url = f"{self._base_url}{path}"
        payload = params or {}

        if signed:
            payload = self._signed_params(payload)

        logger.debug(
            "→ %s %s",
            method,
            path,
            extra={"url": url, "params": {k: v for k, v in payload.items() if k != "signature"}},
        )

        try:
            resp = self._session.request(
                method,
                url,
                params=payload if method == "GET" else None,
                data=payload if method == "POST" else None,
                timeout=self._timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise BinanceNetworkError(f"Request timed out after {self._timeout}s: {exc}") from exc
        except requests.exceptions.ConnectionError as exc:
            raise BinanceNetworkError(f"Connection error: {exc}") from exc
        except requests.exceptions.RequestException as exc:
            raise BinanceNetworkError(f"Request failed: {exc}") from exc

        logger.debug(
            "← %s %s  HTTP %s",
            method,
            path,
            resp.status_code,
            extra={"status_code": resp.status_code, "url": url},
        )

        return self._parse_response(resp)

    @staticmethod
    def _parse_response(resp: requests.Response) -> Any:
        try:
            body = resp.json()
        except ValueError:
            body = resp.text

        if resp.ok:
            return body

        # Structured Binance error
        if isinstance(body, dict) and "code" in body:
            code = body.get("code")
            msg = body.get("msg", "Unknown API error")
            logger.error(
                "Binance API error",
                extra={"binance_code": code, "binance_msg": msg, "http_status": resp.status_code},
            )
            raise BinanceAPIError(
                f"[{code}] {msg}",
                code=code,
                status_code=resp.status_code,
            )

        raise BinanceAPIError(
            f"HTTP {resp.status_code}: {body}",
            status_code=resp.status_code,
        )

    # ── Public API methods ────────────────────────────────────────────────────

    def ping(self) -> bool:
        """Return True if the server is reachable."""
        try:
            self._request("GET", "/fapi/v1/ping")
            return True
        except BinanceError:
            return False

    def get_server_time(self) -> int:
        """Return Binance server time as a Unix millisecond timestamp."""
        data = self._request("GET", "/fapi/v1/time")
        return data["serverTime"]

    def get_exchange_info(self, symbol: Optional[str] = None) -> dict:
        """Return exchange metadata; optionally filter by symbol."""
        params: dict = {}
        if symbol:
            params["symbol"] = symbol
        return self._request("GET", "/fapi/v1/exchangeInfo", params=params)

    def get_account_info(self) -> dict:
        """Return futures account details (signed)."""
        return self._request("GET", "/fapi/v2/account", signed=True)

    def get_position_risk(self, symbol: Optional[str] = None) -> list:
        """Return open position risk data (signed)."""
        params: dict = {}
        if symbol:
            params["symbol"] = symbol
        return self._request("GET", "/fapi/v2/positionRisk", params=params, signed=True)

    def get_open_orders(self, symbol: Optional[str] = None) -> list:
        """Return all open orders (signed)."""
        params: dict = {}
        if symbol:
            params["symbol"] = symbol
        return self._request("GET", "/fapi/v1/openOrders", params=params, signed=True)

    def place_order(
        self,
        *,
        symbol: str,
        side: str,
        order_type: str,
        quantity: Decimal,
        price: Optional[Decimal] = None,
        stop_price: Optional[Decimal] = None,
        time_in_force: str = "GTC",
        reduce_only: bool = False,
        position_side: str = "BOTH",
        client_order_id: Optional[str] = None,
    ) -> dict:
        """
        Place a futures order and return the full Binance response dict.

        Supported order_type values: MARKET, LIMIT, STOP_MARKET, STOP_LIMIT
        """
        params: dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": f"{quantity:f}",
            "positionSide": position_side,
        }

        if order_type in {"LIMIT", "STOP_LIMIT"}:
            if price is None:
                raise BinanceAPIError("price is required for LIMIT / STOP_LIMIT orders.")
            params["price"] = f"{price:f}"
            params["timeInForce"] = time_in_force

        if order_type in {"STOP_MARKET", "STOP_LIMIT"}:
            if stop_price is None:
                raise BinanceAPIError("stopPrice is required for STOP_MARKET / STOP_LIMIT orders.")
            params["stopPrice"] = f"{stop_price:f}"

        if reduce_only:
            params["reduceOnly"] = "true"

        if client_order_id:
            params["newClientOrderId"] = client_order_id

        logger.info(
            "Placing order",
            extra={
                "symbol": symbol,
                "side": side,
                "order_type": order_type,
                "quantity": str(quantity),
                "price": str(price) if price else None,
                "stop_price": str(stop_price) if stop_price else None,
            },
        )

        response = self._request("POST", "/fapi/v1/order", params=params, signed=True)

        logger.info(
            "Order placed successfully",
            extra={
                "order_id": response.get("orderId"),
                "client_order_id": response.get("clientOrderId"),
                "status": response.get("status"),
                "executed_qty": response.get("executedQty"),
                "avg_price": response.get("avgPrice"),
            },
        )

        return response

    def cancel_order(self, *, symbol: str, order_id: int) -> dict:
        """Cancel an open order by orderId (signed)."""
        params = {"symbol": symbol, "orderId": order_id}
        logger.info("Cancelling order", extra={"symbol": symbol, "order_id": order_id})
        response = self._request("DELETE", "/fapi/v1/order", params=params, signed=True)
        logger.info("Order cancelled", extra={"order_id": response.get("orderId"), "status": response.get("status")})
        return response

    def get_order(self, *, symbol: str, order_id: int) -> dict:
        """Fetch a specific order by orderId (signed)."""
        params = {"symbol": symbol, "orderId": order_id}
        return self._request("GET", "/fapi/v1/order", params=params, signed=True)
