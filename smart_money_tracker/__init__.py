"""
Smart Money Tracker for Polymarket

A sophisticated system for tracking high-performing traders on Polymarket
and receiving real-time alerts when they make new trades.

Version 2.0.0 - Async Architecture Refactor
- Full async database with aiosqlite
- Protocol interfaces for dependency injection
- Repository pattern for data access
- Improved testability
"""

__version__ = "2.0.0"

# ============================================================================
# SYNCHRONOUS API (Legacy - still works)
# ============================================================================

# Core classes
from .database import Database
from .trade_listener import TradeListener, MarketDiscovery
from .market_resolver import MarketResolver
from .performance_scorer import PerformanceScorer, safe_parse_timestamp, safe_divide
from .alert_system import (
    AlertSystem,
    AlertFilter,
    console_notification_handler,
    create_webhook_handler,
    create_discord_handler,
    create_telegram_handler,
    create_file_log_handler,
)
from .tracker import SmartMoneyTracker, setup_logging

# ============================================================================
# ASYNC API (New - Recommended)
# ============================================================================

# Async database
from .async_database import (
    AsyncDatabase,
    AsyncWalletRepository,
    AsyncTradeRepository,
    AsyncMarketRepository,
    AsyncAlertRepository,
    AsyncPerformanceSnapshotRepository,
    create_async_database,
)

# Async components
from .async_components import (
    AsyncAlertSystem,
    AsyncTradeListener,
    AsyncMarketResolver,
    AsyncMarketDiscovery,
)

# Async scorer
from .async_scorer import AsyncPerformanceScorer

# Async tracker (main entry point)
from .async_tracker import (
    AsyncSmartMoneyTracker,
    console_notification_handler as async_console_handler,
    create_tracker,
    main as async_main,
)

# Interfaces (for type hints and dependency injection)
from .interfaces import (
    # Repository protocols
    WalletRepositoryProtocol,
    TradeRepositoryProtocol,
    MarketRepositoryProtocol,
    AlertRepositoryProtocol,
    PerformanceSnapshotRepositoryProtocol,
    DatabaseProtocol,
    # Component protocols
    PerformanceScorerProtocol,
    MarketResolverProtocol,
    TradeListenerProtocol,
    AlertSystemProtocol,
    MarketDiscoveryProtocol,
    # Type aliases
    NotificationHandler,
    AlertCallback,
)

# ============================================================================
# CONSTANTS AND CONFIGURATION
# ============================================================================

from .constants import (
    # Enums
    TradeResult,
    TradeSide,
    TradeOutcome,
    MarketStatus,
    AlertType,
    # Configuration dataclasses
    PerformanceThresholds,
    ScoringWeights,
    ScoringNormalization,
    AlertConfig,
    WebSocketConfig,
    APIEndpoints,
    # Default instances
    DEFAULT_THRESHOLDS,
    DEFAULT_SCORING_WEIGHTS,
    DEFAULT_SCORING_NORMALIZATION,
    DEFAULT_ALERT_CONFIG,
    DEFAULT_WEBSOCKET_CONFIG,
    DEFAULT_API_ENDPOINTS,
)

# ============================================================================
# EXPORTS
# ============================================================================

__all__ = [
    # =========== SYNC API (Legacy) ===========
    'SmartMoneyTracker',
    'setup_logging',
    'Database',
    'TradeListener',
    'MarketDiscovery',
    'MarketResolver',
    'PerformanceScorer',
    'AlertSystem',
    'AlertFilter',
    
    # Sync notification handlers
    'console_notification_handler',
    'create_webhook_handler',
    'create_discord_handler',
    'create_telegram_handler',
    'create_file_log_handler',
    
    # =========== ASYNC API (Recommended) ===========
    # Main entry point
    'AsyncSmartMoneyTracker',
    'create_tracker',
    'async_main',
    
    # Async database
    'AsyncDatabase',
    'AsyncWalletRepository',
    'AsyncTradeRepository',
    'AsyncMarketRepository',
    'AsyncAlertRepository',
    'AsyncPerformanceSnapshotRepository',
    'create_async_database',
    
    # Async components
    'AsyncAlertSystem',
    'AsyncTradeListener',
    'AsyncMarketResolver',
    'AsyncMarketDiscovery',
    'AsyncPerformanceScorer',
    
    # Async notification handler
    'async_console_handler',
    
    # =========== INTERFACES ===========
    'WalletRepositoryProtocol',
    'TradeRepositoryProtocol',
    'MarketRepositoryProtocol',
    'AlertRepositoryProtocol',
    'PerformanceSnapshotRepositoryProtocol',
    'DatabaseProtocol',
    'PerformanceScorerProtocol',
    'MarketResolverProtocol',
    'TradeListenerProtocol',
    'AlertSystemProtocol',
    'MarketDiscoveryProtocol',
    'NotificationHandler',
    'AlertCallback',
    
    # =========== UTILITIES ===========
    'safe_parse_timestamp',
    'safe_divide',
    
    # =========== ENUMS ===========
    'TradeResult',
    'TradeSide',
    'TradeOutcome',
    'MarketStatus',
    'AlertType',
    
    # =========== CONFIGURATION ===========
    'PerformanceThresholds',
    'ScoringWeights',
    'ScoringNormalization',
    'AlertConfig',
    'WebSocketConfig',
    'APIEndpoints',
    'DEFAULT_THRESHOLDS',
    'DEFAULT_SCORING_WEIGHTS',
    'DEFAULT_SCORING_NORMALIZATION',
    'DEFAULT_ALERT_CONFIG',
    'DEFAULT_WEBSOCKET_CONFIG',
    'DEFAULT_API_ENDPOINTS',
]
