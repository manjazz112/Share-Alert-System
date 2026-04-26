"""
data_fetch.py — Groww Trade API integration (growwapi v1.5.x).

Instruments DataFrame columns (confirmed):
    exchange, exchange_token, trading_symbol, name, segment, series,
    instrument_type, isin, lot_size, tick_size, ...

segment value for NSE equities = "CASH_EQUITY"  (NOT "CASH")

WebSocket subscribe_ltp() instrument dict requires:
    { "exchange": "NSE", "segment": "CASH_EQUITY", "exchange_token": "2885" }

REST get_ohlc() / get_ltp():
    exchange_trading_symbols = ("NSE_RELIANCE", "NSE_INFY", ...)
    segment = GrowwAPI.SEGMENT_CASH  (= "CASH")
"""

import logging
import time as _time
from typing import Callable, Dict, List, Optional

import pandas as pd

logger = logging.getLogger(__name__)

# ── Module singletons ──────────────────────────────────────────────────────────
_api            = None
_feed           = None
_instrument_map: Dict[str, dict] = {}   # SYMBOL → {exchange_token, exchange, segment, company}
_open_prices:   Dict[str, float] = {}   # SYMBOL → open price


# ── Authentication ─────────────────────────────────────────────────────────────

def init_groww():
    """
    Initialise GrowwAPI.

    Mode A (auto-detected): GROWW_API_KEY starts with 'eyJ' → it's a JWT
                            access token — pass directly to GrowwAPI().
    Mode B: standard API key + secret → call get_access_token() first.
    """
    global _api
    from config import GROWW_API_KEY, GROWW_API_SECRET
    from growwapi import GrowwAPI

    if not GROWW_API_KEY or GROWW_API_KEY.strip().startswith("your_"):
        raise RuntimeError("GROWW_API_KEY is not set — fill it in .env")

    if GROWW_API_KEY.strip().startswith("eyJ"):
        logger.info("JWT access token detected — using directly.")
        _api = GrowwAPI(GROWW_API_KEY.strip())
        logger.info("GrowwAPI ready (Mode A — direct token).")
        return _api

    if not GROWW_API_SECRET or GROWW_API_SECRET.strip().startswith("your_"):
        raise RuntimeError("GROWW_API_SECRET is not set — fill it in .env")

    logger.info("Authenticating with API key + secret…")
    token = GrowwAPI.get_access_token(
        api_key=GROWW_API_KEY.strip(),
        secret=GROWW_API_SECRET.strip(),
    )
    _api = GrowwAPI(token)
    logger.info("GrowwAPI ready (Mode B — key+secret).")
    return _api


def get_api():
    global _api
    if _api is None:
        init_groww()
    return _api


# ── Instrument map ─────────────────────────────────────────────────────────────

def load_instrument_map(symbols: List[str]) -> Dict[str, dict]:
    """
    Download all instruments (get_all_instruments → pandas DataFrame).
    Build mapping: TRADING_SYMBOL → { exchange_token, exchange, segment, company }

    Confirmed columns: exchange, exchange_token, trading_symbol, name, segment
    Confirmed segment for NSE equities: "CASH_EQUITY"
    """
    global _instrument_map

    api = get_api()
    logger.info("Downloading instruments from Groww…")
    df: pd.DataFrame = api.get_all_instruments()
    logger.info("Downloaded %d instruments.", len(df))

    symbols_upper = {s.upper().strip() for s in symbols}
    mapping: Dict[str, dict] = {}

    for _, row in df.iterrows():
        exchange = str(row.get("exchange", "")).strip().upper()
        segment  = str(row.get("segment",  "")).strip()          # e.g. "CASH_EQUITY"
        sym      = str(row.get("trading_symbol", "")).strip().upper()
        token    = str(row.get("exchange_token", "")).strip()
        company  = str(row.get("name", sym)).strip()

        # NSE CASH equities only — segment is "CASH_EQUITY" in this SDK
        if exchange == "NSE" and "CASH" in segment.upper() and sym in symbols_upper:
            if not token or token in ("nan", "None", ""):
                continue
            mapping[sym] = {
                "exchange":       exchange,
                "segment":        segment,       # "CASH_EQUITY" — used for WebSocket
                "trading_symbol": sym,
                "exchange_token": token,          # required by subscribe_ltp
                "exchange_symbol": f"NSE_{sym}", # for REST get_ohlc / get_ltp
                "company":        company,
            }

    _instrument_map = mapping
    logger.info("Instrument map: %d / %d symbols resolved.", len(mapping), len(symbols))
    return mapping


def get_instrument_map() -> Dict[str, dict]:
    return _instrument_map


# ── Segment constant ────────────────────────────────────────────────────────────
try:
    from growwapi import GrowwAPI as _GA
    _SEGMENT_CASH = _GA.SEGMENT_CASH   # "CASH"
except Exception:
    _SEGMENT_CASH = "CASH"


# ── Open prices via LTP (REST fallback — OHLC may require higher tier) ─────────

def fetch_open_prices() -> Dict[str, float]:
    """
    Try to fetch today's open prices via get_ohlc() in batches of 50.
    If the subscription doesn't include OHLC, falls back to get_ltp()
    and uses LTP as a proxy for open (will be updated by first tick).

    exchange_trading_symbols format: tuple of "NSE_RELIANCE", "NSE_INFY" ...
    """
    global _open_prices
    api = get_api()
    syms = list(_instrument_map.keys())
    opens: Dict[str, float] = {}

    BATCH = 50
    for i in range(0, len(syms), BATCH):
        batch = syms[i : i + BATCH]
        ex_syms = tuple(f"NSE_{s}" for s in batch)

        # Try OHLC first
        try:
            data = api.get_ohlc(
                exchange_trading_symbols=ex_syms,
                segment=_SEGMENT_CASH,
            )
            for ex_sym, ohlc in (data or {}).items():
                sym = ex_sym.replace("NSE_", "")
                val = None
                if isinstance(ohlc, dict):
                    val = (ohlc.get("open") or
                           ohlc.get("ohlcData", {}).get("open") if isinstance(ohlc.get("ohlcData"), dict) else None)
                elif hasattr(ohlc, "open"):
                    val = ohlc.open
                if val is not None:
                    try:
                        opens[sym] = float(val)
                    except (TypeError, ValueError):
                        pass
            if opens:
                _time.sleep(0.15)
                continue
        except Exception as exc:
            logger.warning("OHLC batch %d unavailable (%s) — trying LTP…", i // BATCH, exc)

        # Fallback: LTP
        try:
            data = api.get_ltp(
                exchange_trading_symbols=ex_syms,
                segment=_SEGMENT_CASH,
            )
            for ex_sym, ltp_data in (data or {}).items():
                sym = ex_sym.replace("NSE_", "")
                val = None
                if isinstance(ltp_data, dict):
                    val = ltp_data.get("ltp") or ltp_data.get("last_price")
                elif hasattr(ltp_data, "ltp"):
                    val = ltp_data.ltp
                elif isinstance(ltp_data, (int, float)):
                    val = ltp_data
                if val is not None:
                    try:
                        opens[sym] = float(val)
                    except (TypeError, ValueError):
                        pass
        except Exception as exc:
            logger.warning("LTP batch %d also failed: %s", i // BATCH, exc)

        _time.sleep(0.15)

    _open_prices = opens
    logger.info("Open prices cached: %d symbols.", len(opens))
    return opens


def get_open_prices() -> Dict[str, float]:
    return _open_prices


def update_open_price(symbol: str, price: float) -> None:
    """Called by tick handler to seed open price if not already cached."""
    if symbol not in _open_prices and price:
        _open_prices[symbol] = price


# ── WebSocket feed ─────────────────────────────────────────────────────────────

def start_feed(on_tick: Callable[[dict], None]) -> None:
    """
    Subscribe to real-time LTP stream and block.

    subscribe_ltp() instrument dict MUST contain:
        { "exchange": "NSE", "segment": "CASH_EQUITY", "exchange_token": "2885" }

    `on_tick` receives normalised dict:
        { "ticker", "company", "price", "open_price", "percent_change" }
    """
    global _feed
    from growwapi import GrowwFeed

    api = get_api()
    if not _instrument_map:
        raise RuntimeError("Instrument map empty — call load_instrument_map() first.")

    # Build instrument_list using exchange_token (required by SDK)
    instrument_list = [
        {
            "exchange":       info["exchange"],
            "segment":        info["segment"],        # "CASH_EQUITY"
            "exchange_token": info["exchange_token"], # numeric token as string
        }
        for info in _instrument_map.values()
        if info.get("exchange_token")
    ]

    # Build reverse map: exchange_token → symbol (for fast tick lookup)
    token_to_sym = {
        info["exchange_token"]: sym
        for sym, info in _instrument_map.items()
    }

    logger.info(
        "Subscribing LTP WebSocket for %d instruments…", len(instrument_list)
    )

    def _raw_handler(raw_data):
        try:
            if isinstance(raw_data, dict):
                ltp_raw   = (raw_data.get("ltp") or
                             raw_data.get("last_price") or
                             raw_data.get("lastPrice") or 0)
                token_raw = str(raw_data.get("exchange_token") or
                                raw_data.get("exchangeToken") or "").strip()
            else:
                ltp_raw   = getattr(raw_data, "ltp", 0) or getattr(raw_data, "last_price", 0)
                token_raw = str(getattr(raw_data, "exchange_token", "") or "").strip()

            if not ltp_raw:
                return

            ltp = float(ltp_raw)

            # Lookup symbol from token
            sym = token_to_sym.get(token_raw)
            if not sym:
                return

            # Seed open price if not yet set (use first tick's LTP as open proxy)
            update_open_price(sym, ltp)

            open_p = _open_prices.get(sym, 0.0)
            pct    = ((ltp - open_p) / open_p * 100.0) if open_p else 0.0

            on_tick({
                "ticker":         sym,
                "company":        _instrument_map[sym].get("company", sym),
                "price":          ltp,
                "open_price":     open_p,
                "percent_change": round(pct, 4),
            })
        except Exception as exc:
            logger.debug("Tick parse error: %s | raw=%s", exc, raw_data)

    _feed = GrowwFeed(api)
    _feed.subscribe_ltp(
        instrument_list=instrument_list,
        on_data_received=_raw_handler,
    )
    logger.info("Feed active — consuming ticks (blocking)…")
    _feed.consume()
