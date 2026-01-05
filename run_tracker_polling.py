#!/usr/bin/env python3
"""
Smart Money Tracker - Polling Version

Uses Polymarket Data API for reliable trade tracking with wallet addresses.
"""
import asyncio
import logging
import sys
import aiohttp
from datetime import datetime
from typing import Dict, Any, List, Optional, Set

# Setup logging first
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('smart_money_tracker.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

from smart_money_tracker import (
    create_async_database,
    AsyncDatabase,
    TradeSide,
)

# Reduce noise
logging.getLogger('aiohttp').setLevel(logging.WARNING)


class TradePoller:
    """Polls Polymarket Data API for recent trades."""
    
    def __init__(
        self,
        database: AsyncDatabase,
        poll_interval: int = 30,
        min_trade_size: float = 100.0
    ):
        self.database = database
        self.poll_interval = poll_interval
        self.min_trade_size = min_trade_size
        self.seen_trades: Set[str] = set()
        self.last_timestamp: Optional[int] = None
        self._running = False
        
        # Data API endpoint
        self.data_api = "https://data-api.polymarket.com"
    
    async def fetch_recent_trades(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Fetch recent trades from Data API."""
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.data_api}/trades"
                params = {'limit': limit}
                
                # If we have a last timestamp, only get newer trades
                if self.last_timestamp:
                    params['after'] = self.last_timestamp
                
                async with session.get(url, params=params, timeout=30) as response:
                    if response.status == 200:
                        trades = await response.json()
                        if trades:
                            # Update last timestamp (trades are sorted newest first)
                            self.last_timestamp = max(
                                t.get('timestamp', 0) for t in trades
                            )
                        return trades if isinstance(trades, list) else []
                    else:
                        logger.warning(f"Data API returned {response.status}")
                        return []
        except Exception as e:
            logger.error(f"Error fetching trades: {e}")
            return []
    
    async def process_trade(self, trade: Dict[str, Any]) -> None:
        """Process and store a single trade."""
        try:
            # Use transactionHash as unique ID
            trade_id = trade.get('transactionHash', '')
            if not trade_id:
                return
            
            # Skip if already seen
            if trade_id in self.seen_trades:
                return
            self.seen_trades.add(trade_id)
            
            # Keep seen_trades from growing too large
            if len(self.seen_trades) > 10000:
                self.seen_trades = set(list(self.seen_trades)[-5000:])
            
            # Extract trade data from Data API format
            wallet = trade.get('proxyWallet', '')
            if not wallet:
                return
            
            size = float(trade.get('size', 0))
            price = float(trade.get('price', 0))
            trade_value = size * price
            
            if trade_value < self.min_trade_size:
                return
            
            # Normalize outcome (Yes/No/Up/Down -> yes/no)
            outcome_raw = trade.get('outcome', '').lower()
            if outcome_raw in ('yes', 'up'):
                outcome = 'yes'
            elif outcome_raw in ('no', 'down'):
                outcome = 'no'
            else:
                outcome = 'yes'  # Default
            
            # Normalize side (BUY/SELL -> buy/sell)
            side_raw = trade.get('side', '').upper()
            side = TradeSide.BUY if side_raw == 'BUY' else TradeSide.SELL
            
            # Parse timestamp (Unix seconds)
            timestamp_int = trade.get('timestamp', 0)
            if timestamp_int:
                timestamp = datetime.fromtimestamp(timestamp_int)
            else:
                timestamp = datetime.now()
            
            # Get market info
            market_id = trade.get('conditionId', '')
            market_title = trade.get('title', '')
            asset_id = trade.get('asset', '')
            
            if not market_id:
                return
            
            # Upsert wallet FIRST (foreign key requirement)
            await self.database.wallets.upsert(wallet_address=wallet)
            
            # Upsert market (foreign key requirement)
            await self.database.markets.upsert(
                market_id=market_id,
                condition_id=market_id,
                question=market_title,
                end_date=datetime.now(),  # Will be updated when resolved
                status='active',
                volume=None,
                metadata={'slug': trade.get('slug', '')}
            )
            
            # Store trade in database
            await self.database.trades.insert(
                wallet_address=wallet,
                market_id=market_id,
                outcome=outcome,
                side=side,
                amount=size,
                price=price,
                timestamp=timestamp,
                transaction_hash=trade_id,
                metadata={
                    'market_question': market_title,
                    'trade_value': trade_value,
                    'asset_id': asset_id,
                    'slug': trade.get('slug', ''),
                }
            )
            
            logger.info(
                f"Trade: {wallet[:10]}... {side_raw} ${trade_value:.0f} "
                f"on {outcome.upper()} - {market_title[:50]}..."
            )
            
            # Check if this is a high performer
            await self.check_high_performer(wallet, market_id, outcome, trade_value)
            
        except Exception as e:
            logger.error(f"Error processing trade: {e}", exc_info=True)
    
    async def check_high_performer(
        self,
        wallet: str,
        market_id: str,
        outcome: str,
        trade_value: float
    ) -> None:
        """Check if wallet is a high performer and alert."""
        wallet_data = await self.database.wallets.get(wallet)
        if not wallet_data:
            return
        
        total_wins = wallet_data.get('total_wins', 0) or 0
        total_losses = wallet_data.get('total_losses', 0) or 0
        resolved = total_wins + total_losses
        win_rate = wallet_data.get('win_rate', 0) or 0
        
        # Check thresholds
        if resolved >= 10 and win_rate >= 0.60 and trade_value >= 1000:
            print("\n" + "=" * 60)
            print(">>> HIGH PERFORMER ALERT <<<")
            print(f"   Wallet: {wallet[:16]}...")
            print(f"   Win Rate: {win_rate:.1%} ({resolved} trades)")
            print(f"   Position: ${trade_value:,.0f} on {outcome.upper()}")
            print(f"   Total Profit: ${wallet_data.get('total_profit', 0):,.0f}")
            print("=" * 60 + "\n")
    
    async def poll_trades(self) -> int:
        """Poll for new trades and process them."""
        trades = await self.fetch_recent_trades(limit=100)
        processed = 0
        
        for trade in trades:
            try:
                await self.process_trade(trade)
                processed += 1
            except Exception as e:
                logger.error(f"Error processing trade: {e}")
        
        return processed
    
    async def run(self) -> None:
        """Main polling loop."""
        logger.info(f"Starting trade poller (interval: {self.poll_interval}s)")
        self._running = True
        
        while self._running:
            try:
                logger.info("Polling for trades...")
                processed = await self.poll_trades()
                
                if processed > 0:
                    logger.info(f"Processed {processed} new trades")
                    
                    # Get stats
                    stats = await self.database.get_system_stats()
                    logger.info(
                        f"Stats: {stats['total_trades']} trades, "
                        f"{stats['total_wallets']} wallets, "
                        f"{stats['tracked_wallets']} tracked"
                    )
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Polling error: {e}", exc_info=True)
            
            await asyncio.sleep(self.poll_interval)
    
    def stop(self):
        self._running = False


async def main():
    """Run the polling-based tracker."""
    print("=" * 60)
    print("SMART MONEY TRACKER (Polling Mode)")
    print("=" * 60)
    print("Press Ctrl+C to stop")
    print()
    
    # Create database
    db = await create_async_database("smart_money.db")
    
    # Create poller
    poller = TradePoller(
        database=db,
        poll_interval=30,  # Poll every 30 seconds
        min_trade_size=100.0
    )
    
    try:
        await poller.run()
    except KeyboardInterrupt:
        print("\nShutting down...")
        poller.stop()
    finally:
        await db.close()
    
    print("Shutdown complete.")


if __name__ == "__main__":
    try:
        if sys.platform == 'win32':
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except:
        pass
    
    asyncio.run(main())
