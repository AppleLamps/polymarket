"""
Constants and enums for Smart Money Tracker.
Centralizes all magic values to eliminate duplication and enable configuration.
"""
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, List


class TradeResult(str, Enum):
    """Possible results for a trade after market resolution."""
    WIN = "win"
    LOSS = "loss"
    PENDING = "pending"


class TradeSide(str, Enum):
    """Side of a trade (buy or sell)."""
    BUY = "buy"
    SELL = "sell"


class TradeOutcome(str, Enum):
    """Outcome being traded (yes or no)."""
    YES = "yes"
    NO = "no"


class MarketStatus(str, Enum):
    """Status of a market."""
    ACTIVE = "active"
    CLOSED = "closed"
    RESOLVED = "resolved"


class AlertType(str, Enum):
    """Types of alerts that can be generated."""
    HIGH_PERFORMER_ENTRY = "high_performer_entry"
    WHALE_ENTRY = "whale_entry"
    HOT_STREAK = "hot_streak"


@dataclass(frozen=True)
class PerformanceThresholds:
    """
    Configurable thresholds for identifying high performers.
    Immutable to prevent accidental modification at runtime.
    """
    # Minimum resolved trades before considering a wallet
    min_trades: int = 10
    
    # Minimum win rate (0.0-1.0) to be considered a high performer
    min_win_rate: float = 0.60
    
    # Minimum composite score (0-100) to be tracked
    min_composite_score: float = 65.0
    
    # Minimum total profit (USD) to be tracked
    min_profit: float = 1000.0
    
    # Minimum trade size (USD) to generate an alert
    min_alert_trade_size: float = 1000.0
    
    # Win rate threshold for "exceptional" status
    exceptional_win_rate: float = 0.70
    
    # Composite score threshold for "elite" status
    elite_composite_score: float = 75.0
    
    # Profit threshold for "highly profitable" status
    high_profit_threshold: float = 10000.0
    
    # Recent win rate threshold for "hot streak"
    hot_streak_win_rate: float = 0.70


@dataclass(frozen=True)
class ScoringWeights:
    """
    Weights for calculating composite score.
    Must sum to 100 for the score to be 0-100.
    """
    win_rate: float = 40.0
    trade_volume: float = 15.0
    profit_factor: float = 15.0
    consistency: float = 15.0
    sharpe_ratio: float = 10.0
    market_diversity: float = 5.0
    
    # Sub-weights for win rate calculation
    overall_win_rate_weight: float = 0.4
    recent_win_rate_weight: float = 0.6
    
    def __post_init__(self):
        total = (self.win_rate + self.trade_volume + self.profit_factor + 
                 self.consistency + self.sharpe_ratio + self.market_diversity)
        if abs(total - 100.0) > 0.01:
            raise ValueError(f"Scoring weights must sum to 100, got {total}")


@dataclass(frozen=True)
class ScoringNormalization:
    """
    Normalization parameters for scoring calculations.
    These caps prevent extreme values from skewing scores.
    """
    # Trade volume caps at this number for full points
    max_trades_for_full_score: int = 50
    
    # Profit factor capped at this value
    max_profit_factor: float = 5.0
    
    # Sharpe ratio capped at this value
    max_sharpe_ratio: float = 2.0
    min_sharpe_ratio: float = -1.0
    
    # Market diversity caps at this number
    max_markets_for_full_score: int = 20
    
    # Consistency scoring
    max_losing_streak_penalty: int = 10
    variance_multiplier: float = 10.0
    streak_weight: float = 0.6
    variance_weight: float = 0.4
    
    # Minimum chunk size for consistency calculation
    consistency_chunk_size: int = 5
    min_trades_for_consistency: int = 5


@dataclass(frozen=True)
class AlertConfig:
    """Configuration for alert system."""
    # Cooldown between alerts for same wallet-market pair (seconds)
    cooldown_seconds: int = 300
    
    # Maximum unsent alerts to process in one batch
    max_alerts_per_batch: int = 100


@dataclass(frozen=True)
class WebSocketConfig:
    """Configuration for WebSocket connections."""
    # Initial retry delay (seconds)
    initial_retry_delay: float = 1.0
    
    # Maximum retry delay (seconds)
    max_retry_delay: float = 60.0
    
    # Retry multiplier for exponential backoff
    retry_multiplier: float = 2.0


@dataclass(frozen=True)
class APIEndpoints:
    """API endpoints for Polymarket."""
    ws_uri: str = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
    clob_api: str = "https://clob.polymarket.com"
    gamma_api: str = "https://gamma-api.polymarket.com"


# Default instances for easy import
DEFAULT_THRESHOLDS = PerformanceThresholds()
DEFAULT_SCORING_WEIGHTS = ScoringWeights()
DEFAULT_SCORING_NORMALIZATION = ScoringNormalization()
DEFAULT_ALERT_CONFIG = AlertConfig()
DEFAULT_WEBSOCKET_CONFIG = WebSocketConfig()
DEFAULT_API_ENDPOINTS = APIEndpoints()
