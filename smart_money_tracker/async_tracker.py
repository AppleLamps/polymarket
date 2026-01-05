"""
Async Smart Money Tracker orchestrator.

Coordinates all async components for a fully non-blocking system.
"""
import asyncio
import logging
import signal
import sys
import platform
from typing import Optional, List, Dict, Any, Callable, Awaitable

from .async_database import AsyncDatabase, create_async_database
from .async_scorer import AsyncPerformanceScorer
from .async_components import (
    AsyncAlertSystem,
    AsyncTradeListener,
    AsyncMarketResolver,
    AsyncMarketDiscovery,
    NotificationHandler,
)
from .constants import (
    PerformanceThresholds,
    ScoringWeights,
    ScoringNormalization,
    AlertConfig,
    WebSocketConfig,
    APIEndpoints,
    DEFAULT_THRESHOLDS,
    DEFAULT_SCORING_WEIGHTS,
    DEFAULT_SCORING_NORMALIZATION,
    DEFAULT_ALERT_CONFIG,
    DEFAULT_WEBSOCKET_CONFIG,
    DEFAULT_API_ENDPOINTS,
)


logger = logging.getLogger(__name__)


class AsyncSmartMoneyTracker:
    """
    Fully async Smart Money Tracker.
    
    Coordinates all components:
    - Async database (aiosqlite)
    - Trade listener (WebSocket)
    - Market resolver (resolution checking)
    - Performance scorer
    - Alert system
    
    Uses dependency injection for testability.
    """
    
    def __init__(
        self,
        db_path: str = "smart_money.db",
        thresholds: Optional[PerformanceThresholds] = None,
        weights: Optional[ScoringWeights] = None,
        normalization: Optional[ScoringNormalization] = None,
        alert_config: Optional[AlertConfig] = None,
        ws_config: Optional[WebSocketConfig] = None,
        api_endpoints: Optional[APIEndpoints] = None,
        min_trade_size: float = 100.0,
        resolution_check_interval: int = 300,
        alert_check_interval: int = 10,
        performance_update_interval: int = 3600
    ):
        """
        Initialize the async tracker.
        
        Args:
            db_path: Path to SQLite database
            thresholds: Performance thresholds
            weights: Scoring weights
            normalization: Scoring normalization
            alert_config: Alert system configuration
            ws_config: WebSocket configuration
            api_endpoints: API endpoints
            min_trade_size: Minimum trade size to track
            resolution_check_interval: Seconds between resolution checks
            alert_check_interval: Seconds between alert processing
            performance_update_interval: Seconds between performance updates
        """
        self.db_path = db_path
        self.thresholds = thresholds or DEFAULT_THRESHOLDS
        self.weights = weights or DEFAULT_SCORING_WEIGHTS
        self.normalization = normalization or DEFAULT_SCORING_NORMALIZATION
        self.alert_config = alert_config or DEFAULT_ALERT_CONFIG
        self.ws_config = ws_config or DEFAULT_WEBSOCKET_CONFIG
        self.api_endpoints = api_endpoints or DEFAULT_API_ENDPOINTS
        
        self.min_trade_size = min_trade_size
        self.resolution_check_interval = resolution_check_interval
        self.alert_check_interval = alert_check_interval
        self.performance_update_interval = performance_update_interval
        
        # Components (initialized in start())
        self.database: Optional[AsyncDatabase] = None
        self.scorer: Optional[AsyncPerformanceScorer] = None
        self.alert_system: Optional[AsyncAlertSystem] = None
        self.trade_listener: Optional[AsyncTradeListener] = None
        self.market_resolver: Optional[AsyncMarketResolver] = None
        self.market_discovery: Optional[AsyncMarketDiscovery] = None
        
        # Background tasks
        self._tasks: List[asyncio.Task] = []
        self._running = False
        self._shutdown_event = asyncio.Event()
    
    async def _initialize_components(self) -> None:
        """Initialize all async components."""
        logger.info("Initializing async components...")
        
        # Create database
        self.database = await create_async_database(self.db_path)
        
        # Create scorer
        self.scorer = AsyncPerformanceScorer(
            database=self.database,
            thresholds=self.thresholds,
            weights=self.weights,
            normalization=self.normalization
        )
        
        # Create alert system
        self.alert_system = AsyncAlertSystem(
            database=self.database,
            config=self.alert_config
        )
        
        # Create trade listener
        self.trade_listener = AsyncTradeListener(
            database=self.database,
            min_trade_size=self.min_trade_size,
            thresholds=self.thresholds,
            ws_config=self.ws_config,
            api_endpoints=self.api_endpoints
        )
        
        # Create market resolver
        self.market_resolver = AsyncMarketResolver(
            database=self.database,
            check_interval=self.resolution_check_interval,
            api_endpoints=self.api_endpoints
        )
        
        # Create market discovery
        self.market_discovery = AsyncMarketDiscovery(
            database=self.database,
            api_endpoints=self.api_endpoints
        )
        
        logger.info("All async components initialized")
    
    def add_notification_handler(self, handler: NotificationHandler) -> None:
        """Add notification handler to alert system."""
        if self.alert_system:
            self.alert_system.add_notification_handler(handler)
        else:
            logger.warning("Cannot add handler: alert_system not initialized")
    
    async def start(
        self,
        market_tags: Optional[List[str]] = None,
        min_market_volume: float = 10000,
        market_limit: int = 100,
        notification_handlers: Optional[List[NotificationHandler]] = None
    ) -> None:
        """
        Start the async Smart Money Tracker.
        
        Args:
            market_tags: Tags to filter markets
            min_market_volume: Minimum market volume to track
            market_limit: Maximum markets to track
            notification_handlers: Notification handlers to add
        """
        logger.info("=" * 60)
        logger.info("[START] ASYNC SMART MONEY TRACKER STARTING")
        logger.info("=" * 60)
        
        # Initialize components
        await self._initialize_components()
        
        # Add notification handlers
        if notification_handlers:
            for handler in notification_handlers:
                self.add_notification_handler(handler)
        
        # Discover markets
        logger.info("Discovering markets...")
        token_ids = await self.market_discovery.fetch_active_markets(
            tags=market_tags,
            min_volume=min_market_volume,
            limit=market_limit
        )
        
        if not token_ids:
            logger.warning("No markets discovered! Check your filters.")
            return
        
        logger.info(f"Discovered {len(token_ids)} markets")
        
        # Set up graceful shutdown
        self._setup_signal_handlers()
        
        # Start background tasks
        self._running = True
        
        self._tasks = [
            asyncio.create_task(
                self._trade_listener_task(token_ids),
                name="trade_listener"
            ),
            asyncio.create_task(
                self._resolution_loop_task(),
                name="resolution_loop"
            ),
            asyncio.create_task(
                self._alert_processor_task(),
                name="alert_processor"
            ),
            asyncio.create_task(
                self._performance_update_task(),
                name="performance_update"
            ),
        ]
        
        logger.info("=" * 60)
        logger.info("[OK] ASYNC SMART MONEY TRACKER RUNNING")
        logger.info(f"   Tracking {len(token_ids)} markets")
        logger.info(f"   Min trade size: ${self.min_trade_size}")
        logger.info("=" * 60)
        
        # Wait for shutdown
        await self._shutdown_event.wait()
    
    def _setup_signal_handlers(self) -> None:
        """Set up signal handlers for graceful shutdown."""
        if platform.system() == "Windows":
            logger.info("Running on Windows. Using Ctrl+C for shutdown.")
            
            def signal_handler(*args):
                logger.info("Received interrupt signal. Initiating shutdown...")
                asyncio.get_event_loop().call_soon_threadsafe(
                    lambda: asyncio.create_task(self.stop())
                )
            
            signal.signal(signal.SIGINT, signal_handler)
        else:
            loop = asyncio.get_event_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(
                    sig,
                    lambda: asyncio.create_task(self.stop())
                )
    
    async def _trade_listener_task(self, token_ids: List[str]) -> None:
        """Background task for trade listening."""
        try:
            await self.trade_listener.start_listening(token_ids)
        except asyncio.CancelledError:
            logger.info("Trade listener task cancelled")
        except Exception as e:
            logger.error(f"Trade listener error: {e}", exc_info=True)
    
    async def _resolution_loop_task(self) -> None:
        """Background task for resolution checking."""
        try:
            await self.market_resolver.run_resolution_loop()
        except asyncio.CancelledError:
            logger.info("Resolution loop task cancelled")
        except Exception as e:
            logger.error(f"Resolution loop error: {e}", exc_info=True)
    
    async def _alert_processor_task(self) -> None:
        """Background task for alert processing."""
        try:
            await self.alert_system.run_alert_processor(
                check_interval=self.alert_check_interval
            )
        except asyncio.CancelledError:
            logger.info("Alert processor task cancelled")
        except Exception as e:
            logger.error(f"Alert processor error: {e}", exc_info=True)
    
    async def _performance_update_task(self) -> None:
        """Background task for performance updates."""
        logger.info(f"Starting performance update loop (interval: {self.performance_update_interval}s)")
        
        while self._running:
            try:
                await asyncio.sleep(self.performance_update_interval)
                
                if not self._running:
                    break
                
                newly_tracked = await self.scorer.update_tracked_wallets()
                logger.info(f"[STATS] Performance update: {newly_tracked} newly tracked wallets")
                
            except asyncio.CancelledError:
                logger.info("Performance update task cancelled")
                break
            except Exception as e:
                logger.error(f"Performance update error: {e}", exc_info=True)
    
    async def stop(self) -> None:
        """Stop the tracker gracefully."""
        logger.info("[STOP] Stopping Async Smart Money Tracker...")
        
        self._running = False
        
        # Stop all components
        if self.trade_listener:
            self.trade_listener.stop()
        if self.market_resolver:
            self.market_resolver.stop()
        if self.alert_system:
            self.alert_system.stop()
        
        # Cancel background tasks
        for task in self._tasks:
            if not task.done():
                task.cancel()
        
        # Wait for tasks to complete
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        
        # Close database
        if self.database:
            await self.database.close()
        
        # Signal shutdown complete
        self._shutdown_event.set()
        
        logger.info("[OK] Async Smart Money Tracker stopped")
    
    async def get_status(self) -> Dict[str, Any]:
        """Get current tracker status."""
        if not self.database:
            return {'status': 'not_initialized'}
        
        stats = await self.database.get_system_stats()
        
        return {
            'status': 'running' if self._running else 'stopped',
            'database': stats,
            'tasks': [
                {'name': t.get_name(), 'done': t.done()}
                for t in self._tasks
            ]
        }
    
    async def get_leaderboard(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get current leaderboard."""
        if not self.scorer:
            return []
        return await self.scorer.generate_leaderboard(limit)
    
    async def analyze_wallet(self, wallet_address: str) -> Dict[str, Any]:
        """Get detailed wallet analysis."""
        if not self.scorer:
            return {}
        return await self.scorer.calculate_advanced_metrics(wallet_address)


# Console notification handler
async def console_notification_handler(alert_data: Dict[str, Any]) -> None:
    """Print alerts to console."""
    wallet = alert_data.get('wallet_address', 'unknown')[:10]
    market = alert_data.get('market_question', alert_data.get('market_id', 'unknown'))[:50]
    outcome = alert_data.get('outcome', 'unknown').upper()
    amount = alert_data.get('amount', 0)
    win_rate = alert_data.get('wallet_win_rate', alert_data.get('win_rate', 0))
    
    print("\n" + "=" * 60)
    print(f">>> SMART MONEY ALERT <<<")
    print(f"   Wallet: {wallet}...")
    print(f"   Market: {market}...")
    print(f"   Position: ${amount:,.0f} on {outcome}")
    print(f"   Win Rate: {win_rate:.1%}")
    print("=" * 60 + "\n")


# Factory function
async def create_tracker(
    db_path: str = "smart_money.db",
    thresholds: Optional[PerformanceThresholds] = None,
    min_trade_size: float = 100.0,
    **kwargs
) -> AsyncSmartMoneyTracker:
    """
    Factory function to create an async tracker.
    
    Args:
        db_path: Path to database
        thresholds: Performance thresholds
        min_trade_size: Minimum trade size
        **kwargs: Additional arguments
    
    Returns:
        Configured AsyncSmartMoneyTracker
    """
    return AsyncSmartMoneyTracker(
        db_path=db_path,
        thresholds=thresholds,
        min_trade_size=min_trade_size,
        **kwargs
    )


# Entry point
async def main(
    market_tags: Optional[List[str]] = None,
    min_volume: float = 10000,
    min_trade_size: float = 100.0,
    db_path: str = "smart_money.db"
) -> None:
    """
    Main entry point for the async tracker.
    
    Example:
        asyncio.run(main(market_tags=['crypto']))
    """
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler('smart_money_tracker.log')
        ]
    )
    
    # Create and start tracker
    tracker = await create_tracker(
        db_path=db_path,
        min_trade_size=min_trade_size
    )
    
    try:
        await tracker.start(
            market_tags=market_tags,
            min_market_volume=min_volume,
            notification_handlers=[console_notification_handler]
        )
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
        await tracker.stop()


if __name__ == "__main__":
    asyncio.run(main())
