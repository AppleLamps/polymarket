# Smart Money Tracker

A sophisticated async system for tracking high-performing traders on Polymarket and receiving real-time alerts when they make new trades.

## Features

- 🎯 **Smart Money Detection**: Identify wallets with consistent winning records
- ⚡ **Real-time Alerts**: WebSocket-based trade monitoring with instant notifications
- 📊 **Advanced Scoring**: Multi-factor composite scoring (win rate, profit factor, Sharpe ratio, consistency)
- 🔧 **Fully Configurable**: Customize thresholds, weights, and notification channels
- 🧪 **Testable Architecture**: Protocol-based interfaces for dependency injection
- 🔄 **Fully Async**: Non-blocking database and network operations

## Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Install dev dependencies (for testing)
pip install -r requirements-dev.txt
```

## Quick Start

### Basic Usage

```python
import asyncio
from smart_money_tracker import AsyncSmartMoneyTracker, async_console_handler

async def main():
    tracker = AsyncSmartMoneyTracker(
        db_path="smart_money.db",
        min_trade_size=100.0
    )
    
    await tracker.start(
        market_tags=['crypto'],  # Filter by tags
        min_market_volume=10000,
        notification_handlers=[async_console_handler]
    )

asyncio.run(main())
```

### Custom Configuration

```python
from smart_money_tracker import (
    AsyncSmartMoneyTracker,
    PerformanceThresholds,
    ScoringWeights,
)

# Define custom thresholds
thresholds = PerformanceThresholds(
    min_trades=15,           # Require 15 resolved trades
    min_win_rate=0.65,       # 65%+ win rate
    min_composite_score=70.0, # High composite score
    min_profit=2000.0,       # $2k+ profit
    min_alert_trade_size=1000.0,  # Alert on $1k+ trades
)

# Define custom scoring weights (must sum to 100)
weights = ScoringWeights(
    win_rate=50.0,          # Emphasize win rate
    trade_volume=10.0,
    profit_factor=15.0,
    consistency=10.0,
    sharpe_ratio=10.0,
    market_diversity=5.0,
)

tracker = AsyncSmartMoneyTracker(
    thresholds=thresholds,
    weights=weights,
    min_trade_size=500.0,
)
```

### Custom Notification Handlers

```python
from typing import Dict, Any

async def discord_webhook(alert_data: Dict[str, Any]) -> None:
    """Send alerts to Discord."""
    import aiohttp
    
    webhook_url = "https://discord.com/api/webhooks/..."
    
    message = {
        "content": f"🎯 Smart Money Alert!\n"
                   f"Wallet: {alert_data['wallet_address'][:12]}...\n"
                   f"Amount: ${alert_data['amount']:,.0f}\n"
                   f"Win Rate: {alert_data['wallet_win_rate']:.1%}"
    }
    
    async with aiohttp.ClientSession() as session:
        await session.post(webhook_url, json=message)

# Add to tracker
await tracker.start(
    notification_handlers=[discord_webhook, async_console_handler]
)
```

## Architecture

### Components

| Component | Description |
|-----------|-------------|
| `AsyncDatabase` | Async SQLite with repository pattern |
| `AsyncTradeListener` | WebSocket trade monitoring |
| `AsyncMarketResolver` | Market resolution tracking |
| `AsyncPerformanceScorer` | Multi-factor wallet scoring |
| `AsyncAlertSystem` | Notification management |

### Scoring System

The composite score (0-100) combines multiple factors:

| Factor | Default Weight | Description |
|--------|---------------|-------------|
| Win Rate | 40% | Overall and recent win rates |
| Trade Volume | 15% | Number of resolved trades |
| Profit Factor | 15% | Gross profit / gross loss |
| Consistency | 15% | Performance stability |
| Sharpe Ratio | 10% | Risk-adjusted returns |
| Market Diversity | 5% | Variety of markets traded |

### Database Schema

```
wallets         - Wallet addresses and statistics
trades          - Individual trade records
markets         - Market information and resolution
alerts          - Generated alerts
performance_snapshots - Historical snapshots
```

## API Reference

### AsyncSmartMoneyTracker

Main entry point for the tracking system.

```python
tracker = AsyncSmartMoneyTracker(
    db_path="smart_money.db",           # Database path
    thresholds=PerformanceThresholds(), # Performance thresholds
    weights=ScoringWeights(),           # Scoring weights
    min_trade_size=100.0,               # Min trade to track
    resolution_check_interval=300,      # Resolution check (seconds)
    alert_check_interval=10,            # Alert processing (seconds)
    performance_update_interval=3600,   # Wallet updates (seconds)
)

# Start tracking
await tracker.start(
    market_tags=['crypto'],
    min_market_volume=10000,
    market_limit=100,
    notification_handlers=[handler1, handler2]
)

# Get status
status = await tracker.get_status()

# Get leaderboard
leaders = await tracker.get_leaderboard(limit=50)

# Analyze specific wallet
analysis = await tracker.analyze_wallet("0x...")

# Stop gracefully
await tracker.stop()
```

### AsyncDatabase

Direct database access with repository pattern.

```python
from smart_money_tracker import create_async_database

db = await create_async_database("smart_money.db")

# Wallet operations
await db.wallets.upsert("0x...")
wallet = await db.wallets.get("0x...")
top = await db.wallets.get_top_performers(min_trades=10)

# Trade operations
trade_id = await db.trades.insert(
    wallet_address="0x...",
    market_id="market_001",
    outcome="yes",
    side=TradeSide.BUY,
    amount=1000.0,
    price=0.65,
    timestamp=datetime.now()
)

# Market operations
await db.markets.upsert(
    market_id="market_001",
    condition_id="cond_001",
    question="Will X happen?",
    end_date=datetime.now() + timedelta(days=30)
)

# System stats
stats = await db.get_system_stats()

await db.close()
```

### Interfaces (for Testing)

```python
from smart_money_tracker import (
    DatabaseProtocol,
    PerformanceScorerProtocol,
    AlertSystemProtocol,
)

# Create mocks that implement protocols
class MockDatabase(DatabaseProtocol):
    ...

# Inject into components
scorer = AsyncPerformanceScorer(database=mock_db)
```

## Configuration Reference

### PerformanceThresholds

| Parameter | Default | Description |
|-----------|---------|-------------|
| `min_trades` | 10 | Minimum resolved trades |
| `min_win_rate` | 0.60 | Minimum win rate (0-1) |
| `min_composite_score` | 65.0 | Minimum score (0-100) |
| `min_profit` | 1000.0 | Minimum total profit ($) |
| `min_alert_trade_size` | 1000.0 | Min trade for alert ($) |
| `exceptional_win_rate` | 0.70 | "Exceptional" threshold |
| `elite_composite_score` | 75.0 | "Elite" threshold |

### ScoringWeights

| Parameter | Default | Description |
|-----------|---------|-------------|
| `win_rate` | 40.0 | Win rate weight |
| `trade_volume` | 15.0 | Trade count weight |
| `profit_factor` | 15.0 | Profit factor weight |
| `consistency` | 15.0 | Consistency weight |
| `sharpe_ratio` | 10.0 | Sharpe ratio weight |
| `market_diversity` | 5.0 | Market diversity weight |

**Note**: Weights must sum to 100.

### AlertConfig

| Parameter | Default | Description |
|-----------|---------|-------------|
| `cooldown_seconds` | 300 | Alert cooldown (same wallet/market) |
| `max_alerts_per_batch` | 100 | Max alerts per processing cycle |

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=smart_money_tracker --cov-report=html

# Run specific test file
pytest tests/test_database.py

# Run only unit tests
pytest -m unit

# Run in parallel
pytest -n auto
```

## Development

```bash
# Install dev dependencies
pip install -r requirements-dev.txt

# Format code
black smart_money_tracker/
isort smart_money_tracker/

# Lint
ruff check smart_money_tracker/

# Type check
mypy smart_money_tracker/
```

## License

MIT
