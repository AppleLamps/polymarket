# Smart Money Tracker - Configuration Guide

This guide covers all configuration options for the Smart Money Tracker.

## Table of Contents

1. [Performance Thresholds](#performance-thresholds)
2. [Scoring Configuration](#scoring-configuration)
3. [Alert Configuration](#alert-configuration)
4. [WebSocket Configuration](#websocket-configuration)
5. [API Endpoints](#api-endpoints)
6. [Preset Configurations](#preset-configurations)

---

## Performance Thresholds

Control which wallets are considered "high performers" and when alerts trigger.

```python
from smart_money_tracker import PerformanceThresholds

thresholds = PerformanceThresholds(
    # === Core Tracking Thresholds ===
    
    min_trades=10,              # Minimum resolved trades before considering
                                # Higher = more data, fewer false positives
                                # Lower = faster identification, more noise
    
    min_win_rate=0.60,          # Minimum win rate (0.0 to 1.0)
                                # 0.60 = 60% win rate
                                # 0.50 = break-even level
    
    min_composite_score=65.0,   # Minimum composite score (0-100)
                                # Combines all metrics
                                # 65+ is "good", 75+ is "elite"
    
    min_profit=1000.0,          # Minimum total profit in USD
                                # Ensures profitability, not just win rate
    
    min_alert_trade_size=1000.0, # Minimum trade size to trigger alert
                                 # Filters out small test trades
    
    # === Classification Thresholds ===
    
    exceptional_win_rate=0.70,  # "Exceptional" status threshold
    elite_composite_score=75.0, # "Elite" status threshold
    high_profit_threshold=10000.0, # "Highly profitable" threshold
    hot_streak_win_rate=0.70,   # Recent performance "hot streak"
)
```

### Threshold Presets

#### Conservative (High Quality, Fewer Alerts)
```python
conservative = PerformanceThresholds(
    min_trades=25,
    min_win_rate=0.70,
    min_composite_score=75.0,
    min_profit=5000.0,
    min_alert_trade_size=2500.0,
)
```

#### Aggressive (More Alerts, Earlier Detection)
```python
aggressive = PerformanceThresholds(
    min_trades=5,
    min_win_rate=0.55,
    min_composite_score=50.0,
    min_profit=250.0,
    min_alert_trade_size=500.0,
)
```

#### Whale Hunter (Large Trades Only)
```python
whale_hunter = PerformanceThresholds(
    min_trades=10,
    min_win_rate=0.60,
    min_composite_score=60.0,
    min_profit=10000.0,
    min_alert_trade_size=10000.0,
)
```

---

## Scoring Configuration

Customize how the composite score is calculated.

### Scoring Weights

```python
from smart_money_tracker import ScoringWeights

# Weights MUST sum to 100
weights = ScoringWeights(
    # === Main Weights (must sum to 100) ===
    
    win_rate=40.0,           # Weight for win rate component
                             # Higher = prioritize raw win rate
    
    trade_volume=15.0,       # Weight for number of trades
                             # Rewards established traders
    
    profit_factor=15.0,      # Weight for profit factor (profit/loss ratio)
                             # Rewards risk management
    
    consistency=15.0,        # Weight for consistent performance
                             # Penalizes losing streaks
    
    sharpe_ratio=10.0,       # Weight for risk-adjusted returns
                             # Rewards stable returns
    
    market_diversity=5.0,    # Weight for trading variety
                             # Penalizes single-market specialists
    
    # === Sub-Weights for Win Rate ===
    
    overall_win_rate_weight=0.4,  # How much to weight all-time WR
    recent_win_rate_weight=0.6,   # How much to weight recent WR
                                  # Higher recent = favor current form
)
```

### Weight Strategy Examples

#### Win-Rate-Heavy (Simple Metric)
```python
wr_heavy = ScoringWeights(
    win_rate=60.0,
    trade_volume=10.0,
    profit_factor=10.0,
    consistency=10.0,
    sharpe_ratio=5.0,
    market_diversity=5.0,
)
```

#### Risk-Focused (Sharpe + Consistency)
```python
risk_focused = ScoringWeights(
    win_rate=25.0,
    trade_volume=10.0,
    profit_factor=20.0,
    consistency=25.0,
    sharpe_ratio=15.0,
    market_diversity=5.0,
)
```

#### Experienced Trader (Volume + Diversity)
```python
experienced = ScoringWeights(
    win_rate=30.0,
    trade_volume=25.0,
    profit_factor=15.0,
    consistency=10.0,
    sharpe_ratio=10.0,
    market_diversity=10.0,
)
```

### Scoring Normalization

Controls how raw values are normalized to scores.

```python
from smart_money_tracker import ScoringNormalization

normalization = ScoringNormalization(
    # === Caps for Full Score ===
    
    max_trades_for_full_score=50,   # Trades beyond 50 don't add more points
    max_profit_factor=5.0,          # Profit factor capped at 5x
    max_markets_for_full_score=20,  # Market diversity capped at 20
    
    # === Sharpe Ratio Range ===
    
    max_sharpe_ratio=2.0,    # Upper bound for Sharpe
    min_sharpe_ratio=-1.0,   # Lower bound (negative = losing)
    
    # === Consistency Scoring ===
    
    max_losing_streak_penalty=10,   # 10+ consecutive losses = 0 streak score
    variance_multiplier=10.0,       # How much variance hurts consistency
    streak_weight=0.6,              # Weight of streak vs variance
    variance_weight=0.4,
    
    consistency_chunk_size=5,       # Chunk size for variance calculation
    min_trades_for_consistency=5,   # Min trades for consistency calc
)
```

---

## Alert Configuration

Control alert behavior and rate limiting.

```python
from smart_money_tracker import AlertConfig

alert_config = AlertConfig(
    cooldown_seconds=300,       # 5 minute cooldown between alerts
                                # for same wallet+market pair
                                # Prevents spam on partial fills
    
    max_alerts_per_batch=100,   # Max alerts to process per cycle
                                # Prevents overwhelming notification systems
)
```

### Cooldown Strategies

#### Real-Time (No Cooldown)
```python
realtime = AlertConfig(cooldown_seconds=0, max_alerts_per_batch=1000)
```

#### Anti-Spam (Long Cooldown)
```python
antispam = AlertConfig(cooldown_seconds=3600, max_alerts_per_batch=50)
```

---

## WebSocket Configuration

Control WebSocket connection behavior.

```python
from smart_money_tracker import WebSocketConfig

ws_config = WebSocketConfig(
    initial_retry_delay=1.0,   # Start with 1 second retry
    max_retry_delay=60.0,      # Cap at 60 second retry
    retry_multiplier=2.0,      # Double delay on each failure
                               # 1s -> 2s -> 4s -> 8s -> ... -> 60s
)
```

---

## API Endpoints

Configure API endpoints (for testing or alternative deployments).

```python
from smart_money_tracker import APIEndpoints

endpoints = APIEndpoints(
    ws_uri="wss://ws-subscriptions-clob.polymarket.com/ws/market",
    clob_api="https://clob.polymarket.com",
    gamma_api="https://gamma-api.polymarket.com",
)
```

---

## Preset Configurations

### Production Configuration

```python
from smart_money_tracker import (
    AsyncSmartMoneyTracker,
    PerformanceThresholds,
    ScoringWeights,
    AlertConfig,
)

tracker = AsyncSmartMoneyTracker(
    db_path="/var/data/smart_money.db",
    
    thresholds=PerformanceThresholds(
        min_trades=15,
        min_win_rate=0.65,
        min_composite_score=70.0,
        min_profit=2500.0,
        min_alert_trade_size=1000.0,
    ),
    
    weights=ScoringWeights(
        win_rate=40.0,
        trade_volume=15.0,
        profit_factor=20.0,
        consistency=15.0,
        sharpe_ratio=5.0,
        market_diversity=5.0,
    ),
    
    alert_config=AlertConfig(
        cooldown_seconds=600,      # 10 minute cooldown
        max_alerts_per_batch=50,
    ),
    
    min_trade_size=500.0,
    resolution_check_interval=180,  # 3 minutes
    alert_check_interval=5,
    performance_update_interval=1800,  # 30 minutes
)
```

### Development Configuration

```python
dev_tracker = AsyncSmartMoneyTracker(
    db_path="dev_smart_money.db",
    
    thresholds=PerformanceThresholds(
        min_trades=3,           # Quick testing
        min_win_rate=0.50,
        min_composite_score=40.0,
        min_profit=0.0,         # No profit requirement
        min_alert_trade_size=10.0,  # Low threshold
    ),
    
    min_trade_size=1.0,         # Track all trades
    resolution_check_interval=30,  # Fast checking
    alert_check_interval=2,
    performance_update_interval=60,
)
```

### Paper Trading Configuration

```python
paper_tracker = AsyncSmartMoneyTracker(
    thresholds=PerformanceThresholds(
        min_trades=10,
        min_win_rate=0.60,
        min_composite_score=65.0,
        min_profit=1000.0,
        min_alert_trade_size=500.0,
    ),
    
    min_trade_size=100.0,
)

# Use logging handler only - no real notifications
async def paper_logger(alert: dict) -> None:
    import logging
    logging.info(f"PAPER ALERT: {alert}")

await paper_tracker.start(
    notification_handlers=[paper_logger]
)
```

---

## Environment-Based Configuration

```python
import os
from smart_money_tracker import PerformanceThresholds

thresholds = PerformanceThresholds(
    min_trades=int(os.getenv("SMT_MIN_TRADES", "10")),
    min_win_rate=float(os.getenv("SMT_MIN_WIN_RATE", "0.60")),
    min_composite_score=float(os.getenv("SMT_MIN_SCORE", "65.0")),
    min_profit=float(os.getenv("SMT_MIN_PROFIT", "1000.0")),
    min_alert_trade_size=float(os.getenv("SMT_MIN_ALERT_SIZE", "1000.0")),
)
```

Example `.env` file:
```env
SMT_MIN_TRADES=15
SMT_MIN_WIN_RATE=0.65
SMT_MIN_SCORE=70.0
SMT_MIN_PROFIT=2500.0
SMT_MIN_ALERT_SIZE=1000.0
```
