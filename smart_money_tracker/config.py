"""
Configuration management for Smart Money Tracker.
"""
import os
from dataclasses import dataclass
from typing import Optional, List


@dataclass
class TrackerConfig:
    """Configuration for Smart Money Tracker."""
    
    # Database
    db_path: str = "smart_money.db"
    
    # Trade Tracking
    min_trade_size: float = 100.0  # Minimum USD value to track
    
    # Market Discovery
    market_tags: Optional[List[str]] = None  # Filter markets by tags (e.g., ['Politics'])
    min_market_volume: float = 10000.0  # Minimum 24h volume
    max_markets: int = 100  # Maximum number of markets to track
    
    # Performance Criteria (for identifying high performers)
    min_trades_for_tracking: int = 10  # Minimum resolved trades
    min_win_rate_for_tracking: float = 0.60  # Minimum win rate (60%)
    min_composite_score_for_tracking: float = 65.0  # Minimum composite score
    min_profit_for_tracking: float = 1000.0  # Minimum total profit
    
    # Alert Criteria (for sending notifications)
    min_alert_trade_size: float = 1000.0  # Only alert on positions >= this size
    alert_cooldown_seconds: int = 300  # Cooldown between alerts (5 minutes)
    
    # Update Intervals
    resolution_check_interval: int = 300  # Check for market resolutions every 5 minutes
    alert_check_interval: int = 10  # Check for new alerts every 10 seconds
    performance_update_interval: int = 600  # Update wallet tracking every 10 minutes
    
    # Backfill
    backfill_days: int = 7  # Days of historical data to backfill on startup
    
    # Notifications
    webhook_url: Optional[str] = None
    discord_webhook_url: Optional[str] = None
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    
    @classmethod
    def from_env(cls) -> 'TrackerConfig':
        """Load configuration from environment variables."""
        return cls(
            db_path=os.getenv('SMT_DB_PATH', 'smart_money.db'),
            min_trade_size=float(os.getenv('SMT_MIN_TRADE_SIZE', '100.0')),
            market_tags=os.getenv('SMT_MARKET_TAGS', '').split(',') if os.getenv('SMT_MARKET_TAGS') else None,
            min_market_volume=float(os.getenv('SMT_MIN_MARKET_VOLUME', '10000.0')),
            max_markets=int(os.getenv('SMT_MAX_MARKETS', '100')),
            min_trades_for_tracking=int(os.getenv('SMT_MIN_TRADES', '10')),
            min_win_rate_for_tracking=float(os.getenv('SMT_MIN_WIN_RATE', '0.60')),
            min_composite_score_for_tracking=float(os.getenv('SMT_MIN_SCORE', '65.0')),
            min_profit_for_tracking=float(os.getenv('SMT_MIN_PROFIT', '1000.0')),
            min_alert_trade_size=float(os.getenv('SMT_MIN_ALERT_SIZE', '1000.0')),
            alert_cooldown_seconds=int(os.getenv('SMT_ALERT_COOLDOWN', '300')),
            resolution_check_interval=int(os.getenv('SMT_RESOLUTION_INTERVAL', '300')),
            alert_check_interval=int(os.getenv('SMT_ALERT_INTERVAL', '10')),
            performance_update_interval=int(os.getenv('SMT_PERFORMANCE_INTERVAL', '600')),
            backfill_days=int(os.getenv('SMT_BACKFILL_DAYS', '7')),
            webhook_url=os.getenv('SMT_WEBHOOK_URL'),
            discord_webhook_url=os.getenv('SMT_DISCORD_WEBHOOK_URL'),
            telegram_bot_token=os.getenv('SMT_TELEGRAM_BOT_TOKEN'),
            telegram_chat_id=os.getenv('SMT_TELEGRAM_CHAT_ID'),
        )
