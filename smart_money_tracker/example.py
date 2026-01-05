"""
Simple example script to get started with Smart Money Tracker.

This script demonstrates the basic usage:
1. Initialize the tracker with custom thresholds
2. Set up Discord notifications (optional)
3. Track politics markets
4. Display top performers
"""
import asyncio
import sys

# Add parent directory to path for imports
sys.path.insert(0, '..')

from tracker import SmartMoneyTracker, setup_logging
from alert_system import create_discord_handler
from constants import PerformanceThresholds


async def main():
    # Set up logging
    setup_logging()
    
    print("🎯 Smart Money Tracker - Example Script")
    print("=" * 80)
    
    # Optional: Create custom thresholds (less strict for demo)
    custom_thresholds = PerformanceThresholds(
        min_trades=5,           # Lower for demo
        min_win_rate=0.55,      # 55% win rate
        min_composite_score=50.0,
        min_profit=500.0,       # $500 minimum profit
        min_alert_trade_size=500.0  # Alert on $500+ trades
    )
    
    # Initialize tracker
    tracker = SmartMoneyTracker(
        db_path="example_smart_money.db",
        min_trade_size=100.0  # Track trades >= $100
    )
    
    # Update the performance scorer with custom thresholds
    tracker.performance_scorer.thresholds = custom_thresholds
    
    # Optional: Add Discord webhook for notifications
    # Uncomment and add your webhook URL:
    # discord_webhook = "https://discord.com/api/webhooks/YOUR_WEBHOOK_HERE"
    # discord_handler = create_discord_handler(discord_webhook)
    # tracker.add_notification_handler(discord_handler)
    # print("✅ Discord notifications enabled")
    
    # Define market filters
    market_filters = {
        'tags': ['Politics'],  # Only track politics markets
        'min_volume': 10000,   # Minimum $10k daily volume
        'limit': 50            # Track up to 50 markets
    }
    
    print("\n📊 Starting tracker with following settings:")
    print(f"  - Market Tags: {market_filters['tags']}")
    print(f"  - Min Volume: ${market_filters['min_volume']:,}")
    print(f"  - Min Trade Size: $100")
    print(f"  - Min Win Rate for Tracking: {custom_thresholds.min_win_rate:.0%}")
    print(f"  - Min Alert Size: ${custom_thresholds.min_alert_trade_size:,.0f}")
    print(f"  - Backfill: 7 days")
    print("\n⏳ Initializing... (this may take a minute)")
    
    # Start the tracker
    await tracker.start(
        market_filters=market_filters,
        backfill_days=7
    )
    
    # Give it a moment to gather data
    await asyncio.sleep(5)
    
    # Display system statistics
    print("\n📈 System Statistics:")
    print("=" * 80)
    stats = tracker.get_system_stats()
    print(f"Total Wallets: {stats['total_wallets']}")
    print(f"Tracked High Performers: {stats['tracked_wallets']}")
    print(f"Total Trades: {stats['total_trades']}")
    print(f"Active Markets: {stats['active_markets']}")
    print(f"Alerts Sent: {stats['total_alerts_sent']}")
    
    # Display top performers
    print("\n🏆 Top 10 Performers:")
    print("=" * 80)
    top_performers = tracker.get_top_performers(limit=10)
    
    if top_performers:
        print(f"{'Rank':<6}{'Wallet':<20}{'Score':<10}{'Win Rate':<12}{'Trades':<10}{'Profit':<12}")
        print("-" * 80)
        
        for i, performer in enumerate(top_performers, 1):
            wallet_short = performer['wallet_address'][:16] + "..."
            score = f"{performer['composite_score']:.1f}/100"
            win_rate = f"{performer['overall_win_rate']:.1%}"
            trades = str(performer['total_trades'])
            profit = f"${performer['total_profit']:,.0f}"
            
            print(f"{i:<6}{wallet_short:<20}{score:<10}{win_rate:<12}{trades:<10}{profit:<12}")
    else:
        print("No high performers identified yet. The system needs more data.")
        print("Keep it running to collect trades and identify winning wallets!")
    
    print("\n" + "=" * 80)
    print("✅ Tracker is now running!")
    print("💡 You'll receive alerts when high performers make new trades.")
    print("⚡ Press Ctrl+C to stop.")
    print("=" * 80 + "\n")
    
    # Run until interrupted
    try:
        # Use the proper wait method instead of sleep
        await tracker.wait_for_shutdown()
    
    except KeyboardInterrupt:
        print("\n\n⏹️  Stopping tracker...")
    finally:
        await tracker.stop()
        print("✅ Tracker stopped. Database saved.")
        print(f"📁 Data saved to: example_smart_money.db")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Goodbye!")
