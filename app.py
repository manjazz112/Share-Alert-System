"""
app.py — Streamlit Real-Time Indian Stock Alert Dashboard
"""
import logging
import threading

import pandas as pd
import streamlit as st
from streamlit_autorefresh import st_autorefresh

import db
import signal_engine
from config import (
    DASHBOARD_PASSWORD,
    UI_REFRESH_MS,
    MARKET_OPEN,
    MARKET_CLOSE,
    RESET_TIME,
    BUY_THRESHOLD,
    SELL_THRESHOLD,
    WATCHLIST_SYMBOLS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Stock Alert Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Inject CSS ─────────────────────────────────────────────────────────────────
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');

* { font-family: 'Inter', sans-serif !important; box-sizing: border-box; }

/* ── App background ── */
.stApp {
    background: linear-gradient(135deg, #0d1117 0%, #161b22 50%, #0d1117 100%);
    color: #e6edf3;
}

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #161b22 0%, #0d1117 100%) !important;
    border-right: 1px solid #30363d;
}
[data-testid="stSidebar"] * { color: #e6edf3 !important; }

/* ── Cards ── */
.stat-card {
    background: linear-gradient(145deg, #1c2333, #21262d);
    border: 1px solid #30363d;
    border-radius: 16px;
    padding: 20px 24px;
    text-align: center;
    transition: transform 0.2s, box-shadow 0.2s;
}
.stat-card:hover { transform: translateY(-2px); box-shadow: 0 8px 24px rgba(0,0,0,0.4); }
.stat-card .label { font-size: 0.75rem; color: #8b949e; letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 6px; }
.stat-card .value { font-size: 2rem; font-weight: 800; }

/* ── Badges ── */
.badge-buy  { background: #0d2e1a; color: #2ea043; border: 1px solid #238636; padding: 4px 14px; border-radius: 20px; font-weight: 700; font-size: 0.85rem; }
.badge-sell { background: #2d0f0f; color: #f85149; border: 1px solid #da3633; padding: 4px 14px; border-radius: 20px; font-weight: 700; font-size: 0.85rem; }
.badge-green { background: #0d2e1a; color: #2ea043; border: 1px solid #238636; padding: 2px 10px; border-radius: 12px; font-size:0.78rem; }
.badge-red   { background: #2d0f0f; color: #f85149; border: 1px solid #da3633; padding: 2px 10px; border-radius: 12px; font-size:0.78rem; }

/* ── Market status pill ── */
.market-open   { background:#0d2e1a; color:#2ea043; border:1px solid #238636; padding:6px 16px; border-radius:20px; font-weight:600; font-size:0.85rem; display:inline-block; }
.market-closed { background:#2d0f0f; color:#f85149; border:1px solid #da3633; padding:6px 16px; border-radius:20px; font-weight:600; font-size:0.85rem; display:inline-block; }
.market-pre    { background:#1c2333; color:#e3b341; border:1px solid #9e6a03; padding:6px 16px; border-radius:20px; font-weight:600; font-size:0.85rem; display:inline-block; }

/* ── Alert rows ── */
.alert-row-buy  { background: rgba(46,160,67,0.08); border-left: 3px solid #2ea043; padding: 12px 16px; border-radius: 8px; margin-bottom: 6px; }
.alert-row-sell { background: rgba(248,81,73,0.08); border-left: 3px solid #f85149; padding: 12px 16px; border-radius: 8px; margin-bottom: 6px; }

/* ── Divider override ── */
hr { border-color: #30363d !important; }

/* ── Input / button overrides ── */
.stTextInput input, .stPasswordInput input {
    background: #1c2333 !important;
    border: 1px solid #30363d !important;
    color: #e6edf3 !important;
    border-radius: 10px !important;
}
.stButton > button {
    background: linear-gradient(135deg, #238636, #2ea043) !important;
    color: #fff !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    transition: opacity 0.2s;
}
.stButton > button:hover { opacity: 0.85 !important; }

/* ── Scrollable table ── */
.alerts-table-wrap { max-height: 520px; overflow-y: auto; }

/* ── Pulse animation for live dot ── */
@keyframes pulse {
  0%,100% { opacity:1; transform:scale(1); }
  50%      { opacity:0.5; transform:scale(1.3); }
}
.live-dot {
    display:inline-block; width:10px; height:10px; border-radius:50%;
    background:#2ea043; animation:pulse 1.6s ease-in-out infinite; margin-right:6px;
}

/* ── Login screen ── */
.login-card {
    max-width: 420px; margin: 80px auto;
    background: linear-gradient(145deg, #1c2333, #21262d);
    border: 1px solid #30363d; border-radius: 20px;
    padding: 40px 36px;
}
.login-title { font-size: 1.6rem; font-weight: 800; color: #e6edf3; margin-bottom: 4px; }
.login-sub   { font-size: 0.9rem; color: #8b949e; margin-bottom: 28px; }

/* ── Ticker scroll in top bar ── */
.ticker-bar {
    background: #21262d; border-radius: 10px; padding: 8px 16px;
    font-size: 0.82rem; color: #8b949e; letter-spacing: 0.04em;
    border: 1px solid #30363d; margin-bottom: 20px;
}

/* Dataframe overrides */
[data-testid="stDataFrame"] { border-radius: 12px !important; }

/* No data message */
.no-data { color: #8b949e; font-size: 0.95rem; text-align: center; padding: 48px 0; }
</style>
""",
    unsafe_allow_html=True,
)

# ── Web Audio beep via JS ──────────────────────────────────────────────────────
BEEP_JS = """
<script>
(function() {
    try {
        var ctx = new (window.AudioContext || window.webkitAudioContext)();
        function beep(freq, dur, vol) {
            var osc  = ctx.createOscillator();
            var gain = ctx.createGain();
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.frequency.value = freq;
            osc.type = 'sine';
            gain.gain.setValueAtTime(vol, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + dur);
            osc.start(ctx.currentTime);
            osc.stop(ctx.currentTime + dur);
        }
        beep(880, 0.18, 0.4);
        setTimeout(function(){ beep(1100, 0.22, 0.35); }, 200);
        setTimeout(function(){ beep(1320, 0.30, 0.30); }, 430);
    } catch(e) {}
})();
</script>
"""

# ── Poller singleton ───────────────────────────────────────────────────────────
_POLLER_STARTED_KEY = "_poller_started"

def _ensure_engine_running() -> None:
    """Start the Groww engine exactly once per process."""
    if not st.session_state.get(_POLLER_STARTED_KEY, False):
        # Check if thread already alive (e.g. hot-reload)
        for t in threading.enumerate():
            if t.name == "StockEngine":
                st.session_state[_POLLER_STARTED_KEY] = True
                return
        signal_engine.start_engine()
        st.session_state[_POLLER_STARTED_KEY] = True


# ── Auth ───────────────────────────────────────────────────────────────────────
def _render_login() -> None:
    st.markdown("""
    <div class="login-card">
        <div class="login-title">📈 Stock Alert Dashboard</div>
        <div class="login-sub">Enter your access password to continue</div>
    </div>""", unsafe_allow_html=True)

    col_l, col_m, col_r = st.columns([1, 2, 1])
    with col_m:
        with st.form("login_form", clear_on_submit=True):
            pwd = st.text_input("Password", type="password", placeholder="••••••••", label_visibility="collapsed")
            submit = st.form_submit_button("🔓 Unlock Dashboard", use_container_width=True)
            if submit:
                if pwd == DASHBOARD_PASSWORD:
                    st.session_state.authenticated = True
                    st.rerun()
                else:
                    st.error("❌ Incorrect password. Please try again.")


# ── Beep trigger ───────────────────────────────────────────────────────────────
def _maybe_beep() -> None:
    """Fire beep JS if new alerts appeared since last render."""
    current_count = signal_engine.get_new_alert_count()
    last_count = st.session_state.get("last_alert_count", 0)

    if current_count > last_count:
        # New alert(s) — play beep
        import streamlit.components.v1 as components
        components.html(BEEP_JS, height=0)

    st.session_state.last_alert_count = current_count


# ── Market status helper ───────────────────────────────────────────────────────
def _market_badge() -> str:
    status = signal_engine.market_status()
    if status == "Open":
        return '<span class="market-open"><span class="live-dot"></span>Market Open</span>'
    if status == "Pre-Market":
        return '<span class="market-pre">⏳ Pre-Market</span>'
    return '<span class="market-closed">🔴 Market Closed</span>'


# ── Sidebar ────────────────────────────────────────────────────────────────────
def _render_sidebar(alerts: list) -> str:
    """Render sidebar and return filter value."""
    with st.sidebar:
        st.markdown("## 📡 Dashboard Control")
        st.markdown("---")

        # Market status
        st.markdown(_market_badge(), unsafe_allow_html=True)
        st.markdown(f"<div style='color:#8b949e;font-size:0.8rem;margin-top:8px;'>Market: 09:00 – 15:00 IST<br>Reset at: 18:00 IST</div>", unsafe_allow_html=True)
        st.markdown("---")

        # Stats
        buy_count  = sum(1 for a in alerts if a["signal"] == "BUY")
        sell_count = sum(1 for a in alerts if a["signal"] == "SELL")

        st.markdown(f"""
        <div class="stat-card" style="margin-bottom:12px;">
            <div class="label">🟢 BUY Signals</div>
            <div class="value" style="color:#2ea043;">{buy_count}</div>
        </div>
        <div class="stat-card">
            <div class="label">🔴 SELL Signals</div>
            <div class="value" style="color:#f85149;">{sell_count}</div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("---")

        # Filter
        st.markdown("**🔍 Filter Signals**")
        signal_filter = st.radio(
            "Show",
            ["All", "BUY only", "SELL only"],
            label_visibility="collapsed",
        )

        st.markdown("---")

        # Engine status
        status = signal_engine.get_engine_status()
        color  = "#2ea043" if "live" in status.lower() or "✓" in status else "#e3b341"
        if "error" in status.lower() or "failed" in status.lower():
            color = "#f85149"
        st.markdown(
            f"**Engine Status**<br><span style='color:{color};font-size:0.78rem;'>{status}</span>",
            unsafe_allow_html=True,
        )
        st.markdown(f"<div style='color:#8b949e;font-size:0.72rem;margin-top:6px;'>Watching {len(WATCHLIST_SYMBOLS)} stocks (Nifty 50)</div>", unsafe_allow_html=True)

        st.markdown("---")

        # Manual clear
        if st.button("🗑️ Clear All Alerts", use_container_width=True):
            db.clear_today_alerts()
            signal_engine.reset_new_alert_count()
            st.session_state.last_alert_count = 0
            st.rerun()

        # Logout
        if st.button("🔒 Logout", use_container_width=True):
            st.session_state.authenticated = False
            st.rerun()

        st.markdown(f"<div style='color:#444d56;font-size:0.72rem;margin-top:16px;text-align:center;'>Refresh: every {UI_REFRESH_MS//1000}s<br>v1.0 · IndianAPI</div>", unsafe_allow_html=True)

    return signal_filter


# ── Alert table ────────────────────────────────────────────────────────────────
def _render_alerts_table(alerts: list, signal_filter: str) -> None:
    if signal_filter == "BUY only":
        alerts = [a for a in alerts if a["signal"] == "BUY"]
    elif signal_filter == "SELL only":
        alerts = [a for a in alerts if a["signal"] == "SELL"]

    if not alerts:
        st.markdown(
            '<div class="no-data">📭 No signals yet — waiting for threshold hits…</div>',
            unsafe_allow_html=True,
        )
        return

    # Build a styled DataFrame
    df = pd.DataFrame(
        [
            {
                "Stock":      a["ticker"],
                "Company":    (a.get("company") or a["ticker"])[:28],
                "Signal":     a["signal"],
                "Change %":   f"{a['change_pct']:+.2f}%",
                "Price ₹":    f"₹{a.get('price', 0):,.2f}" if a.get("price") else "—",
                "Open ₹":     f"₹{a.get('open_price', 0):,.2f}" if a.get("open_price") else "—",
                "Time (IST)": a["triggered_at"][-8:],
            }
            for a in alerts
        ]
    )

    def _style_row(row):
        if row["Signal"] == "BUY":
            return ["background-color: rgba(46,160,67,0.12); color:#2ea043" if c == "Signal"
                    else "background-color: rgba(46,160,67,0.05); color:#e6edf3"
                    for c in row.index]
        else:
            return ["background-color: rgba(248,81,73,0.12); color:#f85149" if c == "Signal"
                    else "background-color: rgba(248,81,73,0.05); color:#e6edf3"
                    for c in row.index]

    styled = df.style.apply(_style_row, axis=1).hide(axis="index")

    st.dataframe(
        styled,
        use_container_width=True,
        height=min(48 + len(df) * 38, 520),
    )


# ── Top mover banner ──────────────────────────────────────────────────────────
def _top_mover_html(alerts: list) -> str:
    if not alerts:
        return ""
    best = max(alerts, key=lambda a: abs(a["change_pct"]))
    color = "#2ea043" if best["signal"] == "BUY" else "#f85149"
    arrow = "▲" if best["signal"] == "BUY" else "▼"
    return (
        f'<div class="ticker-bar">🏆 Top Mover: '
        f'<strong style="color:{color};">{best["ticker"]}</strong> '
        f'{arrow} <strong style="color:{color};">{best["change_pct"]:+.2f}%</strong>'
        f' &nbsp;·&nbsp; {best.get("company","")}'
        f'</div>'
    )


# ── Main dashboard ─────────────────────────────────────────────────────────────
def _render_dashboard() -> None:
    _ensure_engine_running()

    # Auto-refresh (does not rerun immediately on first load)
    st_autorefresh(interval=UI_REFRESH_MS, key="dashboard_refresh")

    # Check for new alerts → trigger beep
    _maybe_beep()

    # Load data
    alerts = db.get_today_alerts()

    # Sidebar
    signal_filter = _render_sidebar(alerts)

    # ── Header ────────────────────────────────────────────────────────────────
    col_title, col_status = st.columns([4, 1])
    with col_title:
        st.markdown("# 📈 Real-Time Stock Alert Dashboard")
        st.markdown(
            f"<div style='color:#8b949e;font-size:0.88rem;'>Live signals from NSE/BSE · "
            f"BUY ≥ +{BUY_THRESHOLD}% &nbsp;|&nbsp; SELL ≤ {SELL_THRESHOLD}% · "
            f"Resets 18:00 IST</div>",
            unsafe_allow_html=True,
        )
    with col_status:
        st.markdown("<div style='text-align:right;padding-top:8px;'>" + _market_badge() + "</div>", unsafe_allow_html=True)

    st.markdown("---")

    # ── KPI row ───────────────────────────────────────────────────────────────
    buy_c  = sum(1 for a in alerts if a["signal"] == "BUY")
    sell_c = sum(1 for a in alerts if a["signal"] == "SELL")
    total  = len(alerts)
    top_mv = max((abs(a["change_pct"]) for a in alerts), default=0.0)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(f'<div class="stat-card"><div class="label">Total Alerts Today</div><div class="value" style="color:#58a6ff;">{total}</div></div>', unsafe_allow_html=True)
    with k2:
        st.markdown(f'<div class="stat-card"><div class="label">🟢 BUY Signals</div><div class="value" style="color:#2ea043;">{buy_c}</div></div>', unsafe_allow_html=True)
    with k3:
        st.markdown(f'<div class="stat-card"><div class="label">🔴 SELL Signals</div><div class="value" style="color:#f85149;">{sell_c}</div></div>', unsafe_allow_html=True)
    with k4:
        st.markdown(f'<div class="stat-card"><div class="label">Max Move</div><div class="value" style="color:#e3b341;">{top_mv:+.2f}%</div></div>', unsafe_allow_html=True)

    st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)

    # ── Top mover banner ──────────────────────────────────────────────────────
    banner = _top_mover_html(alerts)
    if banner:
        st.markdown(banner, unsafe_allow_html=True)

    # ── Section: Alert list ───────────────────────────────────────────────────
    col_head, col_count = st.columns([3, 1])
    with col_head:
        st.markdown("### 🔔 Today's Alert List")
    with col_count:
        st.markdown(
            f"<div style='text-align:right;padding-top:18px;color:#8b949e;font-size:0.85rem;'>"
            f"{len(alerts)} signal{'s' if len(alerts)!=1 else ''}</div>",
            unsafe_allow_html=True,
        )

    _render_alerts_table(alerts, signal_filter)

    # ── Footer ────────────────────────────────────────────────────────────────
    st.markdown("---")
    from datetime import datetime
    import pytz
    now_ist = datetime.now(pytz.timezone("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S IST")
    st.markdown(
        f"<div style='color:#444d56;font-size:0.78rem;text-align:center;'>"
        f"Last refreshed: {now_ist} · Data via Groww Trade API · "
        f"Only BUY/SELL signals shown, not financial advice."
        f"</div>",
        unsafe_allow_html=True,
    )


# ── Entry point ────────────────────────────────────────────────────────────────
def main() -> None:
    if not st.session_state.get("authenticated", False):
        _render_login()
    else:
        _render_dashboard()


if __name__ == "__main__":
    main()
