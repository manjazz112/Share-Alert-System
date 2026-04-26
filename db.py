"""
db.py — SQLite schema and helper functions.
"""
import sqlite3
import threading
from datetime import datetime
from typing import List, Dict, Optional, Set

import pytz

from config import DB_PATH

IST = pytz.timezone("Asia/Kolkata")

# Thread-local connections for safety
_local = threading.local()


def _get_conn() -> sqlite3.Connection:
    """Return a per-thread SQLite connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
    return _local.conn


def init_db() -> None:
    """Create tables if they don't yet exist."""
    conn = _get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker       TEXT    NOT NULL,
            company      TEXT,
            signal       TEXT    NOT NULL,
            change_pct   REAL    NOT NULL,
            price        REAL,
            open_price   REAL,
            triggered_at TEXT    NOT NULL,
            alert_date   TEXT    NOT NULL
        )
    """)
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_ticker_date
        ON alerts (ticker, alert_date)
    """)
    conn.commit()


def _today_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def _now_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")


def insert_alert(
    ticker: str,
    company: str,
    signal: str,
    change_pct: float,
    price: float,
    open_price: float,
) -> bool:
    """
    Insert a new alert. Returns True if successfully inserted (new alert),
    False if the ticker was already alerted today (UNIQUE constraint).
    """
    conn = _get_conn()
    try:
        conn.execute(
            """
            INSERT INTO alerts
                (ticker, company, signal, change_pct, price, open_price,
                 triggered_at, alert_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (ticker, company, signal, change_pct, price, open_price,
             _now_ist(), _today_ist()),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False  # duplicate — same ticker already alerted today


def get_today_alerts() -> List[Dict]:
    """Return all alerts for today, newest first."""
    conn = _get_conn()
    rows = conn.execute(
        """
        SELECT ticker, company, signal, change_pct, price, open_price, triggered_at
        FROM   alerts
        WHERE  alert_date = ?
        ORDER  BY triggered_at DESC
        """,
        (_today_ist(),),
    ).fetchall()
    return [dict(r) for r in rows]


def get_alerted_tickers_today() -> Set[str]:
    """Return tickers that have already been alerted today."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT ticker FROM alerts WHERE alert_date = ?",
        (_today_ist(),),
    ).fetchall()
    return {r["ticker"] for r in rows}


def get_alert_count_today() -> int:
    conn = _get_conn()
    row = conn.execute(
        "SELECT COUNT(*) FROM alerts WHERE alert_date = ?",
        (_today_ist(),),
    ).fetchone()
    return row[0] if row else 0


def clear_today_alerts() -> None:
    """Wipe all alerts for today — called at 18:00 IST."""
    conn = _get_conn()
    conn.execute("DELETE FROM alerts WHERE alert_date = ?", (_today_ist(),))
    conn.commit()
