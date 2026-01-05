# Usage Examples

Complete examples for common use cases.

## Example 1: Basic Setup with Console Alerts

```python
import asyncio
from smart_money_tracker import SmartMoneyTracker

async def main():
    # Create tracker with default settings
    tracker = SmartMoneyTracker()
    
    # Track politics markets only
    market_filters = {
        'tags': ['Politics'],
        'min_volume': 10000,
        'limit': 50
    }
    
    # Start tracking
    await tracker.start(market_filters=market_filters)
    
    # Run indefinitely
    try:
        while True:
            await asyncio.sleep(3600)
    except KeyboardInterrupt:
        await tracker.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

## Example 2: Discord Bot Integration

```python
import asyncio
from smart_money_tracker import SmartMoneyTracker
from smart_money_tracker.alert_system import discord_notification_handler

async def main():
    tracker = SmartMoneyTracker(
        db_path="smart_money.db",
        min_trade_size=250.0  # Track trades >= $250
    )
    
    # Add Discord webhook
    discord_webhook = "https://discord.com/api/webhooks/YOUR_WEBHOOK_ID/YOUR_WEBHOOK_TOKEN"
    discord_handler = await discord_notification_handler(discord_webhook)
    tracker.add_notification_handler(discord_handler)
    
    # Track high-volume markets
    market_filters = {
        'min_volume': 50000,  # Only major markets
        'limit': 30
    }
    
    await tracker.start(market_filters=market_filters, backfill_days=14)
    
    # Keep running
    try:
        while True:
            await asyncio.sleep(3600)
    except KeyboardInterrupt:
        await tracker.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

## Example 3: Multiple Notification Channels

```python
import asyncio
from smart_money_tracker import SmartMoneyTracker
from smart_money_tracker.alert_system import (
    discord_notification_handler,
    telegram_notification_handler,
    file_log_notification_handler
)

async def main():
    tracker = SmartMoneyTracker()
    
    # Add Discord
    discord_handler = await discord_notification_handler(
        "https://discord.com/api/webhooks/..."
    )
    tracker.add_notification_handler(discord_handler)
    
    # Add Telegram
    telegram_handler = await telegram_notification_handler(
        bot_token="YOUR_BOT_TOKEN",
        chat_id="YOUR_CHAT_ID"
    )
    tracker.add_notification_handler(telegram_handler)
    
    # Add file logging
    file_handler = await file_log_notification_handler("alerts.log")
    tracker.add_notification_handler(file_handler)
    
    await tracker.start()
    
    # Run indefinitely
    try:
        while True:
            await asyncio.sleep(3600)
    except KeyboardInterrupt:
        await tracker.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

## Example 4: Custom Alert Filter

```python
import asyncio
from smart_money_tracker import SmartMoneyTracker, AlertFilter

async def custom_alert_handler(alert):
    """Custom handler for high-value alerts only."""
    if alert['amount'] >= 10000:
        print(f"🔥 HUGE TRADE: ${alert['amount']:,.0f} on {alert['market_question'][:50]}...")

async def main():
    tracker = SmartMoneyTracker()
    
    # Add custom handler
    tracker.add_notification_handler(custom_alert_handler)
    
    await tracker.start()
    
    try:
        while True:
            await asyncio.sleep(3600)
    except KeyboardInterrupt:
        await tracker.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

## Example 5: Query and Analysis

```python
import asyncio
from smart_money_tracker import SmartMoneyTracker

async def analyze_top_performers():
    tracker = SmartMoneyTracker()
    
    # Start tracker in background
    await tracker.start()
    await asyncio.sleep(10)  # Let it gather some data
    
    # Get top 20 performers
    top_performers = tracker.get_top_performers(limit=20)
    
    print("\n🏆 TOP 20 PERFORMERS\n")
    print(f"{'Rank':<6}{'Wallet':<20}{'Score':<8}{'Win Rate':<12}{'Trades':<8}{'Profit':<12}")
    print("=" * 80)
    
    for i, performer in enumerate(top_performers, 1):
        wallet_short = performer['wallet_address'][:16] + "..."
        score = performer['composite_score']
        win_rate = performer['overall_win_rate']
        trades = performer['total_trades']
        profit = performer['total_profit']
        
        print(f"{i:<6}{wallet_short:<20}{score:<8.1f}{win_rate:<12.1%}{trades:<8}{f'${profit:,.0f}':<12}")
    
    # Analyze a specific wallet
    if top_performers:
        best_wallet = top_performers[0]['wallet_address']
        analysis = tracker.get_wallet_analysis(best_wallet)
        
        print(f"\n📊 DETAILED ANALYSIS: {best_wallet[:16]}...\n")
        print(f"Overall Win Rate: {analysis['overall_win_rate']:.1%}")
        print(f"Recent 10 Win Rate: {analysis['recent_10_win_rate']:.1%}")
        print(f"Total Profit: ${analysis['total_profit']:,.2f}")
        print(f"Avg Profit/Trade: ${analysis['avg_profit_per_trade']:,.2f}")
        print(f"Profit Factor: {analysis['profit_factor']:.2f}")
        print(f"Consistency Score: {analysis['consistency_score']:.2f}")
        print(f"Sharpe Ratio: {analysis['sharpe_ratio']:.2f}")
        print(f"Unique Markets: {analysis['unique_markets']}")
    
    await tracker.stop()

if __name__ == "__main__":
    asyncio.run(analyze_top_performers())
```

## Example 6: Niche Markets Only

```python
import asyncio
from smart_money_tracker import SmartMoneyTracker

async def main():
    """Track only niche/low-volume markets where insider info is more valuable."""
    
    tracker = SmartMoneyTracker(
        min_trade_size=50.0  # Lower threshold for niche markets
    )
    
    # Use market discovery for niche markets
    from smart_money_tracker.trade_listener import MarketDiscovery
    discovery = MarketDiscovery(tracker.database)
    
    # Get niche markets (exclude sports/entertainment, max $50k volume)
    niche_token_ids = await discovery.fetch_niche_markets(
        exclude_tags=['Sports', 'Entertainment'],
        max_volume=50000
    )
    
    print(f"Found {len(niche_token_ids)} niche markets to track")
    
    # Start tracking these specific markets
    await tracker.trade_listener.subscribe_to_markets(niche_token_ids)
    await tracker.trade_listener.listen()

if __name__ == "__main__":
    asyncio.run(main())
```

## Example 7: Scheduled Reports

```python
import asyncio
from datetime import datetime
from smart_money_tracker import SmartMoneyTracker

async def send_daily_report(tracker):
    """Send a daily performance report."""
    leaderboard = tracker.get_leaderboard(limit=10)
    stats = tracker.get_system_stats()
    
    report = f"""
📊 DAILY SMART MONEY REPORT - {datetime.now().strftime('%Y-%m-%d')}

System Statistics:
- Total Wallets Tracked: {stats['total_wallets']}
- High Performers: {stats['tracked_wallets']}
- Total Trades Recorded: {stats['total_trades']}
- Alerts Sent Today: {stats['total_alerts_sent']}

🏆 Top 10 Performers:
"""
    
    for trader in leaderboard:
        report += f"\n{trader['rank']}. {trader['wallet_address'][:16]}... "
        report += f"Score: {trader['composite_score']:.1f} | "
        report += f"WR: {trader['overall_win_rate']:.1%} | "
        report += f"Profit: ${trader['total_profit']:,.0f}"
    
    print(report)
    # You could also send this via email, Discord, etc.

async def main():
    tracker = SmartMoneyTracker()
    await tracker.start()
    
    try:
        while True:
            # Send report every 24 hours
            await send_daily_report(tracker)
            await asyncio.sleep(86400)  # 24 hours
    except KeyboardInterrupt:
        await tracker.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

## Example 8: Custom Performance Criteria

```python
import asyncio
from smart_money_tracker import SmartMoneyTracker

async def main():
    """Track only elite performers with stricter criteria."""
    
    tracker = SmartMoneyTracker(
        db_path="elite_traders.db",
        min_trade_size=500.0
    )
    
    # Modify scorer criteria
    tracker.performance_scorer.MIN_TRADES = 20  # More trades required
    tracker.performance_scorer.MIN_WIN_RATE = 0.70  # 70% win rate
    tracker.performance_scorer.MIN_COMPOSITE_SCORE = 75.0  # Higher score
    
    # Modify alert criteria
    tracker.trade_listener.MIN_ALERT_SIZE = 5000  # Only alert on $5k+ trades
    
    await tracker.start()
    
    try:
        while True:
            await asyncio.sleep(3600)
    except KeyboardInterrupt:
        await tracker.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

## Example 9: Backfill and Analyze Historical Data

```python
import asyncio
from smart_money_tracker import SmartMoneyTracker

async def main():
    """Backfill historical data and analyze past performance."""
    
    tracker = SmartMoneyTracker()
    
    # Start with extensive backfill
    await tracker.start(backfill_days=30)  # 30 days of history
    
    # Wait for backfill to complete
    await asyncio.sleep(60)
    
    # Analyze the data
    stats = tracker.get_system_stats()
    print(f"\nBackfill Complete!")
    print(f"Total Trades: {stats['total_trades']}")
    print(f"Total Wallets: {stats['total_wallets']}")
    print(f"High Performers Identified: {stats['tracked_wallets']}")
    
    # Show top performers from historical data
    top_performers = tracker.get_top_performers(limit=10)
    print("\n🏆 Top Performers (Historical):")
    for p in top_performers:
        print(f"  {p['wallet_address'][:16]}... - "
              f"{p['overall_win_rate']:.1%} WR, "
              f"${p['total_profit']:,.0f} profit")
    
    # Continue monitoring
    try:
        while True:
            await asyncio.sleep(3600)
    except KeyboardInterrupt:
        await tracker.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

## Example 10: Programmatic Access

```python
import asyncio
from smart_money_tracker import Database, PerformanceScorer

async def main():
    """Direct database access for custom analysis."""
    
    # Connect to existing database
    db = Database("smart_money.db")
    scorer = PerformanceScorer(db)
    
    # Get all tracked wallets
    tracked_wallets = db.get_top_performers(
        min_trades=10,
        min_win_rate=0.60,
        limit=100
    )
    
    print(f"Found {len(tracked_wallets)} tracked wallets\n")
    
    # Analyze each one
    for wallet in tracked_wallets[:5]:  # Top 5
        address = wallet['wallet_address']
        metrics = scorer.calculate_advanced_metrics(address)
        
        print(f"Wallet: {address[:16]}...")
        print(f"  Composite Score: {metrics['composite_score']:.1f}/100")
        print(f"  Win Rate: {metrics['overall_win_rate']:.1%}")
        print(f"  Recent Form: {metrics['recent_10_win_rate']:.1%} (last 10)")
        print(f"  Profit Factor: {metrics['profit_factor']:.2f}")
        print(f"  Consistency: {metrics['consistency_score']:.2f}")
        print()
    
    # Get recent trades for top wallet
    if tracked_wallets:
        top_wallet = tracked_wallets[0]['wallet_address']
        recent_trades = db.get_wallet_trades(top_wallet, limit=10)
        
        print(f"Recent trades for {top_wallet[:16]}...:")
        for trade in recent_trades:
            print(f"  {trade['timestamp']}: {trade['side']} {trade['outcome']} "
                  f"${trade['amount'] * trade['price']:.2f} - {trade['result']}")

if __name__ == "__main__":
    asyncio.run(main())
```
