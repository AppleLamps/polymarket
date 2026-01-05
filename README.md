# Polymarket Tools

Real-time monitoring and smart money tracking for [Polymarket](https://polymarket.com) prediction markets.

![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Node](https://img.shields.io/badge/node-%3E%3D18.0.0-blue)

## Overview

This repository contains two complementary tools:

1. **Whale Watcher** — Real-time web dashboard for monitoring large trades
2. **Smart Money Tracker** — Python system for tracking consistently winning wallets

---

## 🐋 Whale Watcher (Frontend)

A real-time monitoring dashboard that tracks "whale" activity—large trades from sophisticated market participants.

### Features

- **Real-Time Trade Monitoring** — WebSocket connection for instant trade notifications
- **Smart Filtering** — Focus on niche categories while excluding high-volume sports markets
- **Whale Alerts** — Visual highlighting and audio notifications for trades exceeding $5,000
- **Fresh Wallet Detection** — Quick links to PolygonScan to investigate trader history

### Quick Start

```bash
npm install
npm start
# Open http://localhost:3000
```

---

## 🎯 Smart Money Tracker (Python)

A performance-based tracking system that identifies and follows consistently winning wallets.

### Concept

Instead of looking for "hidden" wallets, this strategy looks for **winning wallets**. If Wallet X made $50k on the French Election and $100k on the Bitcoin ETF approval, you want to know immediately when they enter a new position.

### Features

- **Wallet Performance Scoring** — Win rate, profit factor, Sharpe ratio, consistency metrics
- **Real-Time Trade Ingestion** — Polls Polymarket Data API every 30 seconds
- **High Performer Alerts** — Immediate notifications when wallets with >60% win rate take new positions
- **SQLite Database** — Local storage for all trades, wallets, and performance snapshots
- **Market Resolution Tracking** — Automatic scoring when markets resolve

### Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the tracker (polling mode)
python run_tracker_polling.py
```

### How It Works

```
┌─────────────────────────────────────────────────────────────────────┐
│                         SMART MONEY TRACKER                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│   1. INGEST        Poll Data API every 30s for new trades           │
│                    ↓                                                 │
│   2. STORE         Save trades + wallets to SQLite database          │
│                    ↓                                                 │
│   3. SCORE         When markets resolve, calculate win/loss          │
│                    Update wallet performance metrics                 │
│                    ↓                                                 │
│   4. ALERT         When high-performer makes new trade → ALERT!      │
│                                                                      │
│   Thresholds:                                                        │
│   • Min 10 resolved trades                                           │
│   • Win rate ≥ 60%                                                   │
│   • New position ≥ $1,000                                            │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### Configuration

Edit thresholds in `smart_money_tracker/constants.py`:

```python
@dataclass(frozen=True)
class PerformanceThresholds:
    min_trades_for_tracking: int = 10      # Min trades before tracking
    min_win_rate: float = 0.60             # 60% win rate
    min_profit_factor: float = 1.5         # Profit/loss ratio
    alert_trade_size: float = 1000.0       # Min trade size for alerts
```

### Project Structure

```
polymarket/
├── run_tracker_polling.py     # Main entry point (polling mode)
├── requirements.txt           # Python dependencies
├── smart_money_tracker/
│   ├── __init__.py
│   ├── constants.py           # Configuration & enums
│   ├── async_database.py      # Async SQLite with repositories
│   ├── async_scorer.py        # Performance scoring
│   ├── async_components.py    # Alert system, market resolver
│   ├── async_tracker.py       # Main orchestrator
│   └── tests/                 # pytest tests
├── index.html                 # Whale Watcher frontend
├── app.js                     # Frontend logic
├── server.js                  # Express proxy server
└── docs/                      # Polymarket API documentation
```

---

## API Reference

### Polymarket Data API (Public)

Used for trade ingestion with wallet addresses:

```
GET https://data-api.polymarket.com/trades?limit=100
```

Returns trades with `proxyWallet`, `conditionId`, `side`, `size`, `price`, `outcome`, `title`.

### Polymarket Gamma API

Used for market discovery:

```
GET https://gamma-api.polymarket.com/events?active=true&limit=100
```

### Polymarket WebSocket

Real-time price updates (no wallet addresses):

```
wss://ws-subscriptions-clob.polymarket.com/ws/market
```

---

## Development

### Python Tests

```bash
pip install -r requirements-dev.txt
pytest smart_money_tracker/tests/ -v
```

### Environment Variables

Create `.env` for optional settings:

```bash
# Discord webhook for alerts
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...

# Telegram bot for alerts
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```

---

## License

MIT License — See [LICENSE](LICENSE) for details.

## Disclaimer

This tool is for informational and educational purposes only. It does not constitute financial advice. Trading on prediction markets involves risk. Always do your own research.

---

Built for tracking smart money, not becoming it.
