"""
Protocol interfaces for Smart Money Tracker components.

These protocols define the contracts that implementations must follow,
enabling dependency injection, testing with mocks, and swappable implementations.
"""
from typing import Protocol, Optional, List, Dict, Any, Callable, Awaitable, runtime_checkable
from datetime import datetime


# Type aliases
NotificationHandler = Callable[[Dict[str, Any]], Awaitable[None]]
AlertCallback = Callable[[Dict[str, Any]], Awaitable[None]]


@runtime_checkable
class WalletRepositoryProtocol(Protocol):
    """Protocol for wallet data access."""
    
    async def upsert(self, wallet_address: str) -> None:
        """Insert or update a wallet record."""
        ...
    
    async def get(self, wallet_address: str) -> Optional[Dict[str, Any]]:
        """Get wallet by address."""
        ...
    
    async def update_stats(self, wallet_address: str) -> None:
        """Recalculate and update wallet statistics."""
        ...
    
    async def get_top_performers(
        self, 
        min_trades: int = 10, 
        min_win_rate: float = 0.6,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get wallets with high win rates."""
        ...
    
    async def mark_tracked(self, wallet_address: str, reason: str) -> None:
        """Mark a wallet as actively tracked."""
        ...


@runtime_checkable
class TradeRepositoryProtocol(Protocol):
    """Protocol for trade data access."""
    
    async def insert(
        self,
        wallet_address: str,
        market_id: str,
        outcome: str,
        side: str,
        amount: float,
        price: float,
        timestamp: datetime,
        transaction_hash: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> int:
        """Insert a new trade."""
        ...
    
    async def get_by_wallet(
        self, 
        wallet_address: str, 
        limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Get trades for a wallet."""
        ...
    
    async def get_pending_for_market(self, market_id: str) -> List[Dict[str, Any]]:
        """Get pending trades for a market."""
        ...
    
    async def update_result(self, trade_id: int, result: str, profit: float) -> None:
        """Update trade result after resolution."""
        ...
    
    async def batch_update_results(self, updates: List[tuple]) -> int:
        """Batch update trade results."""
        ...
    
    async def get_distinct_pending_market_ids(self) -> List[str]:
        """Get market IDs with pending trades."""
        ...


@runtime_checkable
class MarketRepositoryProtocol(Protocol):
    """Protocol for market data access."""
    
    async def upsert(
        self,
        market_id: str,
        condition_id: str,
        question: str,
        end_date: datetime,
        status: str = 'active',
        volume: Optional[float] = None,
        metadata: Optional[Dict] = None
    ) -> None:
        """Insert or update market information."""
        ...
    
    async def get(self, market_id: str) -> Optional[Dict[str, Any]]:
        """Get market by ID."""
        ...
    
    async def update_resolution(self, market_id: str, winning_outcome: str) -> None:
        """Mark market as resolved."""
        ...
    
    async def get_unresolved(self) -> List[Dict[str, Any]]:
        """Get unresolved markets."""
        ...


@runtime_checkable
class AlertRepositoryProtocol(Protocol):
    """Protocol for alert data access."""
    
    async def insert(
        self,
        wallet_address: str,
        market_id: str,
        alert_type: str,
        amount: float,
        outcome: str,
        wallet_win_rate: float,
        wallet_total_trades: int,
        metadata: Optional[Dict] = None
    ) -> int:
        """Insert a new alert."""
        ...
    
    async def mark_sent(self, alert_id: int) -> None:
        """Mark alert as sent."""
        ...
    
    async def get_unsent(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get unsent alerts."""
        ...


@runtime_checkable
class PerformanceSnapshotRepositoryProtocol(Protocol):
    """Protocol for performance snapshot data access."""
    
    async def create(self, wallet_address: str) -> None:
        """Create a performance snapshot."""
        ...


@runtime_checkable
class DatabaseProtocol(Protocol):
    """
    Protocol for the complete database interface.
    Provides access to all repositories.
    """
    
    @property
    def wallets(self) -> WalletRepositoryProtocol:
        """Access wallet repository."""
        ...
    
    @property
    def trades(self) -> TradeRepositoryProtocol:
        """Access trade repository."""
        ...
    
    @property
    def markets(self) -> MarketRepositoryProtocol:
        """Access market repository."""
        ...
    
    @property
    def alerts(self) -> AlertRepositoryProtocol:
        """Access alert repository."""
        ...
    
    @property
    def snapshots(self) -> PerformanceSnapshotRepositoryProtocol:
        """Access performance snapshot repository."""
        ...
    
    async def close(self) -> None:
        """Close database connections."""
        ...


@runtime_checkable
class PerformanceScorerProtocol(Protocol):
    """Protocol for performance scoring."""
    
    async def calculate_advanced_metrics(self, wallet_address: str) -> Dict[str, Any]:
        """Calculate advanced metrics for a wallet."""
        ...
    
    async def identify_top_performers(
        self,
        min_trades: Optional[int] = None,
        min_win_rate: Optional[float] = None,
        min_composite_score: Optional[float] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Identify top performing wallets."""
        ...
    
    async def should_track_wallet(self, wallet_address: str) -> tuple:
        """Determine if wallet should be tracked."""
        ...
    
    async def update_tracked_wallets(self) -> int:
        """Update tracking status for all wallets."""
        ...
    
    async def generate_leaderboard(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Generate leaderboard."""
        ...


@runtime_checkable
class MarketResolverProtocol(Protocol):
    """Protocol for market resolution."""
    
    async def resolve_market(self, market_id: str) -> bool:
        """Resolve a specific market."""
        ...
    
    async def check_and_resolve_markets(self) -> Dict[str, int]:
        """Check and resolve all pending markets."""
        ...
    
    async def backfill_resolutions(self, days_back: int = 30) -> Dict[str, int]:
        """Backfill historical resolutions."""
        ...
    
    async def run_resolution_loop(self) -> None:
        """Run continuous resolution checking."""
        ...
    
    def stop(self) -> None:
        """Stop the resolver."""
        ...


@runtime_checkable
class TradeListenerProtocol(Protocol):
    """Protocol for trade listening."""
    
    def add_callback(self, callback: AlertCallback) -> None:
        """Add alert callback."""
        ...
    
    async def subscribe_to_markets(self, token_ids: List[str]) -> None:
        """Subscribe to markets."""
        ...
    
    async def start_listening(self, token_ids: List[str]) -> None:
        """Start listening to trades."""
        ...
    
    def stop(self) -> None:
        """Stop listening."""
        ...


@runtime_checkable
class AlertSystemProtocol(Protocol):
    """Protocol for alert system."""
    
    def add_notification_handler(self, handler: NotificationHandler) -> None:
        """Add notification handler."""
        ...
    
    async def send_alert(self, alert_data: Dict[str, Any]) -> bool:
        """Send an alert."""
        ...
    
    async def process_unsent_alerts(self) -> int:
        """Process unsent alerts."""
        ...
    
    async def run_alert_processor(self, check_interval: int = 10) -> None:
        """Run continuous alert processing."""
        ...


@runtime_checkable
class MarketDiscoveryProtocol(Protocol):
    """Protocol for market discovery."""
    
    async def fetch_active_markets(
        self,
        tags: Optional[List[str]] = None,
        min_volume: float = 10000,
        limit: int = 100
    ) -> List[str]:
        """Fetch active markets."""
        ...
    
    async def fetch_niche_markets(
        self,
        exclude_tags: Optional[List[str]] = None,
        max_volume: float = 50000
    ) -> List[str]:
        """Fetch niche markets."""
        ...
