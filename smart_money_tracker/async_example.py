#!/usr/bin/env python3
"""
Async Smart Money Tracker - Example Usage

This example demonstrates the new async architecture with:
- Fully async database operations
- Protocol-based dependency injection
- Non-blocking WebSocket handling
- Configurable thresholds

Run this file directly to start tracking:
    python -m smart_money_tracker.async_example
"""
import asyncio
import logging
from typing import Dict, Any

from smart_money_tracker import (
    # Main async entry point
    AsyncSmartMoneyTracker,
    create_tracker,
    
    # Configuration
    PerformanceThresholds,
    ScoringWeights,
    
    # Notification handlers
    async_console_handler,
    create_discord_handler,
    create_telegram_handler,
    create_webhook_handler,
)


# ============================================================================
# CUSTOM NOTIFICATION HANDLERS
# ============================================================================

async def custom_slack_handler(alert_data: Dict[str, Any]) -> None:
    """Example: Custom Slack notification handler."""
    wallet = alert_data.get('wallet_address', 'unknown')[:10]
    market = alert_data.get('market_question', 'Unknown market')[:50]
    amount = alert_data.get('amount', 0)
    outcome = alert_data.get('outcome', 'unknown').upper()
    win_rate = alert_data.get('wallet_win_rate', 0)
    
    # In real implementation, send to Slack webhook
    print(f"📣 [Slack] Smart Money: {wallet}... bet ${amount:.0f} on {outcome}")
    print(f"   Market: {market}")
    print(f"   Win Rate: {win_rate:.1%}")


async def logging_handler(alert_data: Dict[str, Any]) -> None:
    """Example: Log alerts to a structured logger."""
    logger = logging.getLogger("alerts")
    logger.info(
        "Smart Money Alert",
        extra={
            "wallet": alert_data.get('wallet_address'),
            "market_id": alert_data.get('market_id'),
            "amount": alert_data.get('amount'),
            "outcome": alert_data.get('outcome'),
            "win_rate": alert_data.get('wallet_win_rate'),
        }
    )


# ============================================================================
# CONFIGURATION EXAMPLES
# ============================================================================

def get_aggressive_thresholds() -> PerformanceThresholds:
    """More aggressive thresholds - more alerts, potentially lower quality."""
    return PerformanceThresholds(
        min_trades=5,           # Lower barrier
        min_win_rate=0.55,      # Accept 55% win rate
        min_composite_score=50.0,
        min_profit=500.0,       # Lower profit requirement
        min_alert_trade_size=500.0,  # Alert on smaller trades
    )


def get_conservative_thresholds() -> PerformanceThresholds:
    """Conservative thresholds - fewer alerts, higher quality."""
    return PerformanceThresholds(
        min_trades=20,          # Require more history
        min_win_rate=0.70,      # 70%+ win rate only
        min_composite_score=75.0,
        min_profit=5000.0,      # Proven profitable
        min_alert_trade_size=2000.0,  # Only large trades
    )


def get_whale_hunter_thresholds() -> PerformanceThresholds:
    """Target only whale-sized trades."""
    return PerformanceThresholds(
        min_trades=10,
        min_win_rate=0.60,
        min_composite_score=60.0,
        min_profit=10000.0,
        min_alert_trade_size=10000.0,  # $10k+ trades only
    )


# ============================================================================
# MAIN EXAMPLES
# ============================================================================

async def basic_example() -> None:
    """Basic usage - minimal configuration."""
    print("\n" + "=" * 60)
    print("🚀 BASIC ASYNC SMART MONEY TRACKER")
    print("=" * 60)
    
    tracker = await create_tracker(
        db_path="smart_money_basic.db",
        min_trade_size=100.0
    )
    
    await tracker.start(
        min_market_volume=10000,
        market_limit=50,
        notification_handlers=[async_console_handler]
    )


async def advanced_example() -> None:
    """Advanced usage - custom configuration."""
    print("\n" + "=" * 60)
    print("🚀 ADVANCED ASYNC SMART MONEY TRACKER")
    print("=" * 60)
    
    # Custom configuration
    thresholds = get_conservative_thresholds()
    
    tracker = AsyncSmartMoneyTracker(
        db_path="smart_money_advanced.db",
        thresholds=thresholds,
        min_trade_size=500.0,
        resolution_check_interval=180,  # Check every 3 minutes
        alert_check_interval=5,         # Process alerts every 5 seconds
        performance_update_interval=1800,  # Update tracking every 30 minutes
    )
    
    # Multiple notification handlers
    handlers = [
        async_console_handler,
        custom_slack_handler,
        logging_handler,
    ]
    
    await tracker.start(
        market_tags=None,  # Track all markets (no tag filter)
        min_market_volume=5000,  # Lower threshold to find more markets
        market_limit=100,
        notification_handlers=handlers
    )


async def crypto_only_example() -> None:
    """Focus on crypto markets only."""
    print("\n" + "=" * 60)
    print("CRYPTO-FOCUSED SMART MONEY TRACKER")
    print("=" * 60)
    
    tracker = await create_tracker(
        db_path="smart_money_crypto.db",
        thresholds=get_aggressive_thresholds(),
        min_trade_size=200.0
    )
    
    await tracker.start(
        market_tags=['Crypto'],  # Case-insensitive match
        min_market_volume=10000,  # Reasonable threshold
        market_limit=30,
        notification_handlers=[async_console_handler]
    )


async def whale_watching_example() -> None:
    """Track only whale-sized movements."""
    print("\n" + "=" * 60)
    print("🐋 WHALE WATCHING MODE")
    print("=" * 60)
    
    tracker = await create_tracker(
        db_path="smart_money_whales.db",
        thresholds=get_whale_hunter_thresholds(),
        min_trade_size=5000.0  # Only record large trades
    )
    
    await tracker.start(
        min_market_volume=100000,  # Only high-liquidity markets
        market_limit=50,
        notification_handlers=[async_console_handler]
    )


async def analysis_only_example() -> None:
    """Just analyze existing data without live tracking."""
    print("\n" + "=" * 60)
    print("📊 ANALYSIS MODE (No Live Tracking)")
    print("=" * 60)
    
    from smart_money_tracker import create_async_database, AsyncPerformanceScorer
    
    # Connect to existing database
    db = await create_async_database("smart_money.db")
    scorer = AsyncPerformanceScorer(database=db)
    
    try:
        # Get leaderboard
        print("\n📈 TOP PERFORMERS:")
        print("-" * 40)
        
        leaderboard = await scorer.generate_leaderboard(limit=10)
        
        for i, trader in enumerate(leaderboard, 1):
            print(f"\n{i}. Wallet: {trader['wallet_address'][:12]}...")
            print(f"   Score: {trader['composite_score']:.1f}/100")
            print(f"   Win Rate: {trader['overall_win_rate']:.1%}")
            print(f"   Total Profit: ${trader['total_profit']:,.0f}")
            print(f"   Trades: {trader['total_trades']}")
        
        if not leaderboard:
            print("No traders with sufficient history found.")
            print("Run the tracker first to collect data.")
        
        # Get system stats
        print("\n📊 DATABASE STATISTICS:")
        print("-" * 40)
        
        stats = await db.get_system_stats()
        for key, value in stats.items():
            print(f"   {key}: {value:,}")
    
    finally:
        await db.close()


async def interactive_menu() -> None:
    """Interactive mode selector."""
    print("\n" + "=" * 60)
    print("🎯 ASYNC SMART MONEY TRACKER")
    print("=" * 60)
    print("\nSelect a mode:")
    print("  1. Basic (All markets, default settings)")
    print("  2. Advanced (Custom thresholds, multiple handlers)")
    print("  3. Crypto Only (Crypto markets focus)")
    print("  4. Whale Watching ($10k+ trades only)")
    print("  5. Analysis Only (Analyze existing data)")
    print("  0. Exit")
    print()
    
    choice = input("Enter choice (0-5): ").strip()
    
    if choice == "1":
        await basic_example()
    elif choice == "2":
        await advanced_example()
    elif choice == "3":
        await crypto_only_example()
    elif choice == "4":
        await whale_watching_example()
    elif choice == "5":
        await analysis_only_example()
    elif choice == "0":
        print("Goodbye!")
    else:
        print("Invalid choice. Running basic example...")
        await basic_example()


def main() -> None:
    """Entry point."""
    import sys
    
    # Configure logging with UTF-8 encoding for Windows compatibility
    # Windows console (cp1252) can't display emojis, so we use UTF-8
    handlers = [
        logging.FileHandler('smart_money_tracker.log', encoding='utf-8')
    ]
    
    # For console, use UTF-8 if possible, otherwise use ASCII-safe output
    try:
        console_handler = logging.StreamHandler(sys.stdout)
        # On Windows, reconfigure stdout to use UTF-8
        if sys.platform == 'win32':
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        handlers.append(console_handler)
    except Exception:
        # Fallback: just use file logging
        pass
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=handlers
    )
    
    # Reduce noise from libraries
    logging.getLogger('websockets').setLevel(logging.WARNING)
    logging.getLogger('aiohttp').setLevel(logging.WARNING)
    
    try:
        asyncio.run(interactive_menu())
    except KeyboardInterrupt:
        print("\n\nShutdown complete.")


if __name__ == "__main__":
    main()
