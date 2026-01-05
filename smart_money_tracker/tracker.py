"""
Main Smart Money Tracker orchestrator.
Coordinates all components and provides the main entry point.

FIXED ISSUES:
- Windows signal handler crash (platform-specific handling)
- Proper task exception handling
- Graceful shutdown on all platforms
"""
import asyncio
import logging
import sys
from typing import List, Optional, Dict, Any
from datetime import datetime

from .database import Database
from .trade_listener import TradeListener, MarketDiscovery
from .market_resolver import MarketResolver
from .performance_scorer import PerformanceScorer
from .alert_system import AlertSystem, console_notification_handler
from .constants import DEFAULT_THRESHOLDS


# Configure logging once at module level
logger = logging.getLogger(__name__)


def setup_logging(level: int = logging.INFO) -> None:
    """Configure logging for the application."""
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )


class SmartMoneyTracker:
    """
    Main coordinator for the Smart Money Tracker system.
    Manages all components and provides a unified interface.
    """
    
    def __init__(
        self, 
        db_path: str = "smart_money.db",
        min_trade_size: float = 100.0,
        resolution_check_interval: int = 300,
        alert_check_interval: int = 10,
        performance_update_interval: int = 600
    ):
        """
        Initialize the Smart Money Tracker.
        
        Args:
            db_path: Path to SQLite database
            min_trade_size: Minimum trade size to track (USD)
            resolution_check_interval: How often to check for market resolutions (seconds)
            alert_check_interval: How often to check for new alerts (seconds)
            performance_update_interval: How often to update wallet tracking status (seconds)
        """
        self.database = Database(db_path)
        self.trade_listener = TradeListener(self.database, min_trade_size)
        self.market_resolver = MarketResolver(self.database, resolution_check_interval)
        self.performance_scorer = PerformanceScorer(self.database)
        self.alert_system = AlertSystem(self.database)
        self.market_discovery = MarketDiscovery(self.database)
        
        self.alert_check_interval = alert_check_interval
        self.performance_update_interval = performance_update_interval
        
        self.tasks: List[asyncio.Task] = []
        self._running = False
        self._shutdown_event = asyncio.Event()
        
        # Set up default console notifications
        self.alert_system.add_notification_handler(console_notification_handler)
        
        logger.info("Smart Money Tracker initialized")
    
    @property
    def running(self) -> bool:
        """Thread-safe check if tracker is running."""
        return self._running
    
    async def start(
        self,
        market_filters: Optional[Dict[str, Any]] = None,
        backfill_days: int = 7
    ) -> None:
        """
        Start the Smart Money Tracker system.
        
        Args:
            market_filters: Filters for market discovery (tags, min_volume, etc.)
            backfill_days: How many days of historical data to backfill
        """
        if self._running:
            logger.warning("Tracker is already running")
            return
        
        self._running = True
        self._shutdown_event.clear()
        logger.info("Starting Smart Money Tracker...")
        
        try:
            # Step 1: Discover markets to track
            logger.info("Discovering markets...")
            market_filters = market_filters or {}
            
            token_ids = await self.market_discovery.fetch_active_markets(
                tags=market_filters.get('tags'),
                min_volume=market_filters.get('min_volume', 10000),
                limit=market_filters.get('limit', 100)
            )
            
            if not token_ids:
                logger.warning("No markets found to track")
                self._running = False
                return
            
            logger.info(f"Found {len(token_ids)} token IDs to track")
            
            # Step 2: Backfill market resolutions if requested
            if backfill_days > 0:
                logger.info(f"Backfilling market resolutions for past {backfill_days} days...")
                await self.market_resolver.backfill_resolutions(backfill_days)
            
            # Step 3: Update wallet tracking status based on current performance
            logger.info("Updating wallet tracking status...")
            newly_tracked = self.performance_scorer.update_tracked_wallets()
            logger.info(f"Tracking {newly_tracked} high-performing wallets")
            
            # Step 4: Start background tasks with proper error handling
            logger.info("Starting background tasks...")
            
            # Trade listener
            trade_listener_task = asyncio.create_task(
                self._run_with_error_handling(
                    self.trade_listener.start_listening(token_ids),
                    "trade_listener"
                ),
                name="trade_listener"
            )
            self.tasks.append(trade_listener_task)
            
            # Market resolver
            resolver_task = asyncio.create_task(
                self._run_with_error_handling(
                    self.market_resolver.run_resolution_loop(),
                    "market_resolver"
                ),
                name="market_resolver"
            )
            self.tasks.append(resolver_task)
            
            # Alert processor
            alert_task = asyncio.create_task(
                self._run_with_error_handling(
                    self.alert_system.run_alert_processor(self.alert_check_interval),
                    "alert_processor"
                ),
                name="alert_processor"
            )
            self.tasks.append(alert_task)
            
            # Performance updater
            performance_task = asyncio.create_task(
                self._run_with_error_handling(
                    self._run_performance_updater(),
                    "performance_updater"
                ),
                name="performance_updater"
            )
            self.tasks.append(performance_task)
            
            logger.info(f"✅ Smart Money Tracker is running with {len(self.tasks)} background tasks")
            
            # Set up signal handlers (platform-specific)
            self._setup_signal_handlers()
            
        except Exception as e:
            logger.error(f"Failed to start Smart Money Tracker: {e}", exc_info=True)
            self._running = False
            raise
    
    async def _run_with_error_handling(self, coro, task_name: str) -> None:
        """
        Wrapper to run a coroutine with proper error handling.
        Logs errors and triggers shutdown on critical failures.
        """
        try:
            await coro
        except asyncio.CancelledError:
            logger.info(f"Task {task_name} cancelled")
            raise
        except Exception as e:
            logger.error(f"Critical error in task {task_name}: {e}", exc_info=True)
            # Don't let one task failure crash the whole system
            # But log it prominently
    
    def _setup_signal_handlers(self) -> None:
        """
        Set up signal handlers for graceful shutdown.
        Uses platform-specific approach for Windows compatibility.
        """
        if sys.platform == 'win32':
            # Windows: Use a different approach since add_signal_handler doesn't work
            # We can't use signal handlers on Windows in the same way
            # Instead, we rely on KeyboardInterrupt handling in the main loop
            logger.info("Windows detected: using KeyboardInterrupt for shutdown")
        else:
            # Unix-like systems: use signal handlers
            try:
                import signal
                loop = asyncio.get_running_loop()
                
                for sig in (signal.SIGTERM, signal.SIGINT):
                    loop.add_signal_handler(
                        sig,
                        lambda s=sig: asyncio.create_task(self._handle_signal(s))
                    )
                logger.info("Signal handlers registered for SIGTERM and SIGINT")
            except (NotImplementedError, RuntimeError) as e:
                # Some event loop implementations don't support signal handlers
                logger.warning(f"Could not set up signal handlers: {e}")
    
    async def _handle_signal(self, sig) -> None:
        """Handle shutdown signal."""
        logger.info(f"Received signal {sig}, initiating shutdown...")
        await self.stop()
    
    async def _run_performance_updater(self) -> None:
        """
        Periodically update wallet tracking status.
        Identifies new high performers and updates existing ones.
        """
        logger.info(f"Starting performance updater (interval: {self.performance_update_interval}s)")
        
        while self._running and not self._shutdown_event.is_set():
            try:
                # Use wait_for with the shutdown event to allow quick cancellation
                try:
                    await asyncio.wait_for(
                        self._shutdown_event.wait(),
                        timeout=self.performance_update_interval
                    )
                    # If we get here, shutdown was requested
                    break
                except asyncio.TimeoutError:
                    # Timeout means it's time to run the update
                    pass
                
                if not self._running:
                    break
                
                logger.info("Running periodic performance update...")
                newly_tracked = self.performance_scorer.update_tracked_wallets()
                
                if newly_tracked > 0:
                    logger.info(f"🎯 Discovered {newly_tracked} new high performers")
            
            except asyncio.CancelledError:
                logger.info("Performance updater cancelled")
                break
            except Exception as e:
                logger.error(f"Error in performance updater: {e}", exc_info=True)
    
    async def stop(self) -> None:
        """Stop the Smart Money Tracker and clean up resources."""
        if not self._running:
            return
        
        logger.info("Stopping Smart Money Tracker...")
        self._running = False
        self._shutdown_event.set()
        
        # Cancel all background tasks
        for task in self.tasks:
            if not task.done():
                task.cancel()
        
        # Wait for tasks to complete with timeout
        if self.tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*self.tasks, return_exceptions=True),
                    timeout=10.0
                )
            except asyncio.TimeoutError:
                logger.warning("Some tasks did not complete within timeout")
        
        self.tasks.clear()
        logger.info("Smart Money Tracker stopped")
    
    async def wait_for_shutdown(self) -> None:
        """
        Wait for shutdown signal.
        Use this in the main loop instead of sleep.
        """
        try:
            await self._shutdown_event.wait()
        except asyncio.CancelledError:
            pass
    
    def add_notification_handler(self, handler) -> None:
        """Add a custom notification handler to the alert system."""
        self.alert_system.add_notification_handler(handler)
    
    def get_top_performers(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get current top performing wallets."""
        return self.performance_scorer.identify_top_performers(limit=limit)
    
    def get_wallet_analysis(self, wallet_address: str) -> Dict[str, Any]:
        """Get comprehensive analysis for a specific wallet."""
        return self.performance_scorer.calculate_advanced_metrics(wallet_address)
    
    def get_leaderboard(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get the current leaderboard of top performers."""
        return self.performance_scorer.generate_leaderboard(limit)
    
    async def manual_resolve_market(self, market_id: str) -> bool:
        """Manually trigger resolution for a specific market."""
        return await self.market_resolver.resolve_market(market_id)
    
    def get_system_stats(self) -> Dict[str, Any]:
        """Get overall system statistics."""
        with self.database.get_connection() as conn:
            cursor = conn.cursor()
            
            stats = {}
            
            # Total wallets
            cursor.execute("SELECT COUNT(*) as count FROM wallets")
            stats['total_wallets'] = cursor.fetchone()['count']
            
            # Tracked wallets
            cursor.execute("SELECT COUNT(*) as count FROM wallets WHERE is_tracked = 1")
            stats['tracked_wallets'] = cursor.fetchone()['count']
            
            # Total trades
            cursor.execute("SELECT COUNT(*) as count FROM trades")
            stats['total_trades'] = cursor.fetchone()['count']
            
            # Pending trades
            cursor.execute("SELECT COUNT(*) as count FROM trades WHERE result = 'pending'")
            stats['pending_trades'] = cursor.fetchone()['count']
            
            # Total markets
            cursor.execute("SELECT COUNT(*) as count FROM markets")
            stats['total_markets'] = cursor.fetchone()['count']
            
            # Active markets
            cursor.execute("SELECT COUNT(*) as count FROM markets WHERE status = 'active'")
            stats['active_markets'] = cursor.fetchone()['count']
            
            # Unsent alerts
            cursor.execute("SELECT COUNT(*) as count FROM alerts WHERE sent = 0")
            stats['unsent_alerts'] = cursor.fetchone()['count']
            
            # Total alerts sent
            cursor.execute("SELECT COUNT(*) as count FROM alerts WHERE sent = 1")
            stats['total_alerts_sent'] = cursor.fetchone()['count']
        
        stats['running'] = self._running
        stats['active_tasks'] = len([t for t in self.tasks if not t.done()])
        
        return stats


# ==================== CLI / MAIN ENTRY POINT ====================

async def main():
    """Main entry point for running the tracker as a standalone application."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Smart Money Tracker for Polymarket')
    parser.add_argument('--db', default='smart_money.db', help='Database path')
    parser.add_argument('--min-trade-size', type=float, default=100.0, 
                       help='Minimum trade size to track (USD)')
    parser.add_argument('--tags', nargs='+', help='Market tags to track (e.g., Politics Crypto)')
    parser.add_argument('--min-volume', type=float, default=10000, 
                       help='Minimum market volume (USD)')
    parser.add_argument('--backfill-days', type=int, default=7,
                       help='Days of historical data to backfill')
    parser.add_argument('--webhook', help='Webhook URL for notifications')
    parser.add_argument('--discord-webhook', help='Discord webhook URL for notifications')
    parser.add_argument('--telegram-bot-token', help='Telegram bot token')
    parser.add_argument('--telegram-chat-id', help='Telegram chat ID')
    parser.add_argument('--log-level', default='INFO', 
                       choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       help='Logging level')
    
    args = parser.parse_args()
    
    # Set up logging
    setup_logging(getattr(logging, args.log_level))
    
    # Create tracker
    tracker = SmartMoneyTracker(
        db_path=args.db,
        min_trade_size=args.min_trade_size
    )
    
    # Add notification handlers
    if args.webhook:
        from .alert_system import create_webhook_handler
        handler = create_webhook_handler(args.webhook)
        tracker.add_notification_handler(handler)
        logger.info(f"Added webhook handler: {args.webhook}")
    
    if args.discord_webhook:
        from .alert_system import create_discord_handler
        handler = create_discord_handler(args.discord_webhook)
        tracker.add_notification_handler(handler)
        logger.info("Added Discord webhook handler")
    
    if args.telegram_bot_token and args.telegram_chat_id:
        from .alert_system import create_telegram_handler
        handler = create_telegram_handler(
            args.telegram_bot_token,
            args.telegram_chat_id
        )
        tracker.add_notification_handler(handler)
        logger.info("Added Telegram handler")
    
    # Set up market filters
    market_filters = {
        'tags': args.tags,
        'min_volume': args.min_volume,
        'limit': 100
    }
    
    # Start tracker
    await tracker.start(
        market_filters=market_filters,
        backfill_days=args.backfill_days
    )
    
    # Display initial stats
    print("\n" + "=" * 80)
    print("SMART MONEY TRACKER - SYSTEM STATUS")
    print("=" * 80)
    stats = tracker.get_system_stats()
    for key, value in stats.items():
        print(f"{key.replace('_', ' ').title()}: {value}")
    print("=" * 80)
    
    # Display top performers
    print("\n🏆 TOP PERFORMERS")
    print("=" * 80)
    top_performers = tracker.get_top_performers(limit=10)
    for i, performer in enumerate(top_performers, 1):
        print(f"{i}. {performer['wallet_address'][:16]}...")
        print(f"   Score: {performer['composite_score']:.1f}/100 | "
              f"Win Rate: {performer['overall_win_rate']:.1%} | "
              f"Trades: {performer['total_trades']} | "
              f"Profit: ${performer['total_profit']:,.0f}")
    print("=" * 80 + "\n")
    
    # Wait for shutdown (handles KeyboardInterrupt on Windows)
    try:
        await tracker.wait_for_shutdown()
    except KeyboardInterrupt:
        logger.info("Received KeyboardInterrupt")
    finally:
        await tracker.stop()


def run():
    """Entry point for running as a script."""
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Goodbye!")


if __name__ == "__main__":
    run()
