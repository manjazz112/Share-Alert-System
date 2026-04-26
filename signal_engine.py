"""
signal_engine.py — Signal evaluation and background engine for Groww WebSocket data.

Architecture (WebSocket mode):
  1. Background thread A: Authenticate → load instruments → fetch open prices → start feed
  2. GrowwFeed pushes ticks → _on_tick() called for each price update
  3. _on_tick() evaluates BUY/SELL threshold and writes to SQLite
  4. Streamlit reads SQLite every 2s via st_autorefresh

Daily reset thread:
  - Checks every 60s if time ≥ 18:00 IST → clears today's alerts
"""
import logging
import threading
import time as _time
from datetime import datetime, time
from typing import Dict, Set

import pytz

import db
import data_fetch
from config import (
    BUY_THRESHOLD,
    SELL_THRESHOLD,
    MARKET_OPEN,
    MARKET_CLOSE,
    RESET_TIME,
    WATCHLIST_SYMBOLS,
)

logger = logging.getLogger(__name__)
IST = pytz.timezone("Asia/Kolkata")

# ── Shared state ───────────────────────────────────────────────────────────────
_lock                = threading.Lock()
_new_alert_count     = 0
_latest_prices: Dict[str, dict] = {}   # {symbol: last tick dict}
_engine_status       = "Starting…"     # human-readable status string
_open_price_loaded   = False


def get_new_alert_count() -> int:
    with _lock:
        return _new_alert_count


def reset_new_alert_count() -> None:
    global _new_alert_count
    with _lock:
        _new_alert_count = 0


def get_latest_prices() -> Dict[str, dict]:
    with _lock:
        return dict(_latest_prices)


def get_engine_status() -> str:
    return _engine_status


def _set_status(msg: str) -> None:
    global _engine_status
    _engine_status = msg
    logger.info("[ENGINE] %s", msg)


# ── Time helpers ───────────────────────────────────────────────────────────────

def _now_ist() -> datetime:
    return datetime.now(IST)


def _ist_time() -> time:
    return _now_ist().time()


def is_market_open() -> bool:
    t = _ist_time()
    return MARKET_OPEN <= t <= MARKET_CLOSE


def market_status() -> str:
    t = _ist_time()
    if t < MARKET_OPEN:
        return "Pre-Market"
    if MARKET_OPEN <= t <= MARKET_CLOSE:
        return "Open"
    return "Closed"


# ── Tick handler (called by GrowwFeed on every price update) ───────────────────

def _on_tick(tick: dict) -> None:
    """
    Called by data_fetch.start_feed() for every LTP tick from Groww.

    Only evaluates and stores during market hours.
    Deduplication: each symbol alerts only once per calendar day.
    """
    global _new_alert_count, _latest_prices

    # Update live price cache (always, so UI shows current prices)
    symbol = tick.get("ticker", "")
    if not symbol:
        return

    with _lock:
        _latest_prices[symbol] = tick

    # Only store signals during market hours
    if not is_market_open():
        return

    pct     = tick.get("percent_change", 0.0)
    price   = tick.get("price", 0.0)
    open_p  = tick.get("open_price", 0.0)
    company = tick.get("company", symbol)

    # Quick pre-check before hitting DB
    if -BUY_THRESHOLD < pct < abs(SELL_THRESHOLD):
        return  # fast path: not near threshold

    if pct >= BUY_THRESHOLD:
        signal = "BUY"
    elif pct <= SELL_THRESHOLD:
        signal = "SELL"
    else:
        return

    inserted = db.insert_alert(
        ticker=symbol,
        company=company,
        signal=signal,
        change_pct=round(pct, 2),
        price=price,
        open_price=open_p,
    )
    if inserted:
        with _lock:
            _new_alert_count += 1
        logger.info("🔔 ALERT  %-12s  %-4s  %+.2f%%  ₹%.2f", symbol, signal, pct, price)


# ── Daily reset watchdog ───────────────────────────────────────────────────────

def _reset_watchdog() -> None:
    """Runs as a daemon thread. Clears today's alerts at 18:00 IST."""
    reset_done_today = False

    while True:
        try:
            t = _ist_time()
            if t >= RESET_TIME:
                if not reset_done_today:
                    logger.info("18:00 IST — clearing today's alert list.")
                    db.clear_today_alerts()
                    reset_new_alert_count()
                    reset_done_today = True
            else:
                reset_done_today = False  # reset flag for next day
        except Exception as exc:
            logger.exception("Reset watchdog error: %s", exc)
        _time.sleep(60)


# ── Main engine thread ─────────────────────────────────────────────────────────

def _engine_main() -> None:
    """
    Main background thread:
      1. Init DB
      2. Authenticate with Groww
      3. Load instrument map (symbol → exchange token)
      4. Fetch today's open prices via REST
      5. Start WebSocket feed (blocks forever; reconnects on error)
    """
    global _open_price_loaded

    db.init_db()

    # ── Step 1: Authenticate ───────────────────────────────────────────────────
    _set_status("Authenticating with Groww…")
    retry_wait = 5
    while True:
        try:
            data_fetch.init_groww()
            _set_status("Authenticated ✓")
            break
        except Exception as exc:
            _set_status(f"Auth failed: {exc} — retrying in {retry_wait}s")
            _time.sleep(retry_wait)
            retry_wait = min(retry_wait * 2, 60)

    # ── Step 2: Load instruments ───────────────────────────────────────────────
    _set_status("Loading instrument map…")
    for attempt in range(3):
        imap = data_fetch.load_instrument_map(WATCHLIST_SYMBOLS)
        if imap:
            _set_status(f"Instruments loaded ({len(imap)} symbols) ✓")
            break
        logger.warning("Instrument map empty, attempt %d/3", attempt + 1)
        _time.sleep(5)
    else:
        _set_status("⚠️ Instrument map empty — check your watchlist / network")

    # ── Step 3: Fetch open prices (wait for market open if needed) ─────────────
    _set_status("Waiting for market open to fetch open prices…")
    while True:
        if is_market_open():
            break
        if _ist_time() >= RESET_TIME:
            _time.sleep(60)
            continue
        _time.sleep(30)

    _set_status("Fetching today's open prices via REST…")
    data_fetch.fetch_open_prices()
    _open_price_loaded = True
    _set_status(f"Open prices fetched ({len(data_fetch.get_open_prices())} stocks) ✓")

    # ── Step 4: Start WebSocket feed (reconnect loop) ─────────────────────────
    while True:
        try:
            _set_status("🟢 WebSocket feed live — streaming tick data")
            data_fetch.start_feed(on_tick=_on_tick)  # blocks
        except Exception as exc:
            _set_status(f"Feed error: {exc} — reconnecting in 10s…")
            logger.exception("Feed crashed: %s", exc)
            _time.sleep(10)


# ── Public starter ─────────────────────────────────────────────────────────────

_started = False
_start_lock = threading.Lock()


def start_engine() -> None:
    """Start the engine and reset watchdog threads (idempotent)."""
    global _started
    with _start_lock:
        if _started:
            return

        # Check if threads are already alive (hot-reload guard)
        names = {t.name for t in threading.enumerate()}
        if "StockEngine" in names:
            _started = True
            return

        db.init_db()

        t_engine = threading.Thread(
            target=_engine_main, name="StockEngine", daemon=True
        )
        t_reset = threading.Thread(
            target=_reset_watchdog, name="ResetWatchdog", daemon=True
        )
        t_engine.start()
        t_reset.start()
        _started = True
        logger.info("Engine and watchdog threads started.")
