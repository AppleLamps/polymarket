#!/usr/bin/env python3
"""
Simple script to run the Smart Money Tracker.
No interactive menu - just starts tracking immediately.
"""
import asyncio
import logging
import sys

from smart_money_tracker import AsyncSmartMoneyTracker


async def console_handler(alert_data: dict) -> None:
    """Print alerts to console (ASCII-safe for Windows)."""
    wallet = alert_data.get('wallet_address', 'unknown')[:10]
    market = alert_data.get('market_question', alert_data.get('market_id', 'unknown'))[:50]
    outcome = alert_data.get('outcome', 'unknown').upper()
    amount = alert_data.get('amount', 0)
    win_rate = alert_data.get('wallet_win_rate', alert_data.get('win_rate', 0))
    
    print("\n" + "=" * 60)
    print(">>> SMART MONEY ALERT <<<")
    print(f"   Wallet: {wallet}...")
    print(f"   Market: {market}...")
    print(f"   Position: ${amount:,.0f} on {outcome}")
    print(f"   Win Rate: {win_rate:.1%}")
    print("=" * 60 + "\n")


async def main():
    """Run the tracker."""
    tracker = AsyncSmartMoneyTracker(
        db_path="smart_money.db",
        min_trade_size=100.0,
    )
    
    print("=" * 60)
    print("SMART MONEY TRACKER - Starting...")
    print("=" * 60)
    print("Press Ctrl+C to stop")
    print()
    
    await tracker.start(
        market_tags=None,  # All markets
        min_market_volume=50000,  # Higher volume = fewer, more active markets
        market_limit=20,  # Limit to top 20 events
        notification_handlers=[console_handler]
    )


if __name__ == "__main__":
    # Configure logging for Windows
    handlers = [
        logging.FileHandler('smart_money_tracker.log', encoding='utf-8')
    ]
    
    try:
        console = logging.StreamHandler(sys.stdout)
        if sys.platform == 'win32':
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        handlers.append(console)
    except Exception:
        pass
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=handlers
    )
    
    # Reduce noise
    logging.getLogger('websockets').setLevel(logging.WARNING)
    logging.getLogger('aiohttp').setLevel(logging.WARNING)
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nShutdown complete.")
