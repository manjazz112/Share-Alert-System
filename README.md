# 📈 Real-Time Stock Alert Dashboard

A Streamlit-based real-time dashboard that monitors **Nifty 50 stocks** via the **Groww Trade API WebSocket** and fires **BUY / SELL signals** when intraday % change hits ±3%.

![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![Streamlit](https://img.shields.io/badge/Streamlit-1.32%2B-red)
![Groww API](https://img.shields.io/badge/Data-Groww%20Trade%20API-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## ✨ Features

| Feature | Details |
|---|---|
| **Live WebSocket stream** | Groww NATS feed — unlimited ticks, no polling budget |
| **Nifty 50 coverage** | 50 NSE stocks monitored simultaneously |
| **Signal logic** | BUY ≥ +3% · SELL ≤ –3% from day's open |
| **Deduplication** | Each stock alerted max once per day |
| **Daily reset** | Alert list wiped at 18:00 IST automatically |
| **Beep alert** | Browser plays a 3-note beep on new threshold hit |
| **Auto-refresh** | UI refreshes every 2 seconds |
| **Password gate** | Configured via secrets / env var |
| **Color-coded UI** | BUY → green rows · SELL → red rows |
| **SQLite storage** | Lightweight, no external DB needed |

---

## 🏗️ Project Structure

```
├── app.py            # Streamlit UI — main entry point
├── config.py         # Credentials, thresholds, market hours, watchlist
├── db.py             # SQLite helpers (schema, insert, read, clear)
├── data_fetch.py     # Groww API — instruments, open prices, WebSocket feed
├── signal_engine.py  # BUY/SELL logic + background daemon thread
├── requirements.txt  # Python dependencies
├── .env.example      # Local dev template — copy to .env
├── .streamlit/
│   └── secrets.toml.example   # Streamlit Cloud secrets template
└── README.md
```

---

## ⚙️ Local Setup

### 1. Clone the repo

```bash
git clone https://github.com/YOUR_USERNAME/realtime-share-alert.git
cd realtime-share-alert
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure credentials

```bash
copy .env.example .env
```

Edit `.env`:
```
GROWW_API_KEY=your_jwt_access_token_from_groww
GROWW_API_SECRET=your_secret_or_leave_blank
DASHBOARD_PASSWORD=your_secure_password
```

Get your Groww API key at: **https://groww.in/trade-api/api-keys**

> **Tip:** If you paste the full JWT access token as `GROWW_API_KEY`, the app auto-detects it and skips the auth step.

### 4. Run

```bash
streamlit run app.py
```

Open **http://localhost:8501**

---

## ☁️ Streamlit Cloud Deployment

### 1. Push to GitHub

```bash
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/YOUR_USERNAME/realtime-share-alert.git
git push -u origin main
```

### 2. Deploy on Streamlit Cloud

1. Go to **https://share.streamlit.io**
2. Click **"New app"** → select your repo
3. Set **Main file**: `app.py`
4. Click **"Advanced settings" → Secrets** and paste:

```toml
GROWW_API_KEY = "your_jwt_access_token_here"
GROWW_API_SECRET = "your_secret_here"
DASHBOARD_PASSWORD = "your_password_here"
```

5. Click **Deploy** 🚀

---

## 📡 How It Works

```
Groww WebSocket (NATS)
        │
        ▼  tick every ~1s per stock
  data_fetch._raw_handler()
        │
        ▼  normalise: ticker, LTP, open_price, % change
  signal_engine._on_tick()
        │  evaluate ±3% threshold
        │  skip if already alerted today (SQLite UNIQUE index)
        ▼
     SQLite alerts.db
        │
        ▼  every 2 seconds
  Streamlit auto-refresh
        │
        ▼
  Dashboard UI  +  Browser beep 🔔
```

---

## 🕐 Market Hours (IST)

| Time | Status |
|---|---|
| Before 09:00 | Pre-Market (feed connected, no signals stored) |
| 09:00 – 15:00 | ✅ **Market Open** — signals active |
| After 15:00 | Market Closed |
| **18:00** | 🗑️ **Alert list cleared** for next day |

---

## ⚠️ Disclaimer

This dashboard is for informational purposes only and does **not** constitute financial advice. Always do your own research before making investment decisions.
