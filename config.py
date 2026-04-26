"""
config.py — Central configuration for the Stock Alert Dashboard.

Credential resolution order (works both locally and on Streamlit Cloud):
  1. st.secrets  — used when deployed on Streamlit Cloud
  2. .env         — used for local development
"""
import os
from datetime import time
from dotenv import load_dotenv

load_dotenv()   # no-op on Streamlit Cloud, loads .env locally

def _secret(key: str, default: str = "") -> str:
    """Read from st.secrets (Streamlit Cloud) or os.environ (local .env)."""
    try:
        import streamlit as st
        val = st.secrets.get(key)
        if val:
            return str(val)
    except Exception:
        pass
    return os.getenv(key, default)


# ── Groww API credentials ──────────────────────────────────────────────────────
GROWW_API_KEY    = _secret("GROWW_API_KEY")
GROWW_API_SECRET = _secret("GROWW_API_SECRET")

# ── Thresholds ─────────────────────────────────────────────────────────────────
BUY_THRESHOLD  =  3.0   # % change >= this → BUY
SELL_THRESHOLD = -3.0   # % change <= this → SELL

# ── Market hours (IST, 24h) ────────────────────────────────────────────────────
MARKET_OPEN  = time(9,  0)    # 09:00 IST
MARKET_CLOSE = time(15, 0)    # 15:00 IST
RESET_TIME   = time(18, 0)    # 18:00 IST — daily alert list wipe

# ── Auth ───────────────────────────────────────────────────────────────────────
DASHBOARD_PASSWORD = _secret("DASHBOARD_PASSWORD", "admin123")

# ── DB ─────────────────────────────────────────────────────────────────────────
DB_PATH = "alerts.db"

# ── UI ─────────────────────────────────────────────────────────────────────────
UI_REFRESH_MS = 2000   # Streamlit auto-refresh interval (ms)

# ── Watchlist — Nifty 50 ──────────────────────────────────────────────────────
WATCHLIST_SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
    "HINDUNILVR", "ITC", "SBIN", "BHARTIARTL", "KOTAKBANK",
    "LT", "BAJFINANCE", "HCLTECH", "ASIANPAINT", "AXISBANK",
    "MARUTI", "TITAN", "SUNPHARMA", "ULTRACEMCO", "WIPRO",
    "ONGC", "NTPC", "POWERGRID", "M&M", "NESTLEIND",
    "TATAMOTORS", "TATASTEEL", "TECHM", "ADANIENT", "ADANIPORTS",
    "COALINDIA", "DIVISLAB", "DRREDDY", "EICHERMOT", "GRASIM",
    "HDFCLIFE", "HEROMOTOCO", "INDUSINDBK", "JSWSTEEL", "BAJAJFINSV",
    "BAJAJ-AUTO", "BPCL", "BRITANNIA", "CIPLA", "UPL",
    "TATACONSUM", "SBILIFE", "APOLLOHOSP", "HINDALCO", "LTIM",
]
