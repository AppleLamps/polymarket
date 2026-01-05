"""
Market resolution checker and trade result updater.
Monitors markets for resolution and updates trade outcomes accordingly.

FIXED ISSUES:
- Uses constants instead of hardcoded values
- Proper timestamp handling
- Better error handling
"""
import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import aiohttp

from .database import Database
from .constants import (
    TradeResult,
    TradeSide,
    MarketStatus,
    APIEndpoints,
    DEFAULT_API_ENDPOINTS,
)
from .performance_scorer import safe_parse_timestamp


logger = logging.getLogger(__name__)


class MarketResolver:
    """
    Monitors markets for resolution and updates trade results.
    This is critical for calculating wallet win rates accurately.
    """
    
    def __init__(
        self, 
        database: Database, 
        check_interval: int = 300,
        api_endpoints: Optional[APIEndpoints] = None
    ):
        """
        Initialize the market resolver.
        
        Args:
            database: Database instance
            check_interval: How often to check for resolutions (seconds)
            api_endpoints: API endpoint configuration
        """
        self.database = database
        self.check_interval = check_interval
        self.api = api_endpoints or DEFAULT_API_ENDPOINTS
        self._running = False
    
    async def fetch_market_status(self, market_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch current market status from Gamma API.
        
        Returns market data including closed status and outcome prices.
        """
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.api.gamma_api}/markets/{market_id}"
                
                async with session.get(url, timeout=15) as response:
                    if response.status == 200:
                        return await response.json()
                    elif response.status == 404:
                        # Try querying events to find this market
                        return await self._search_market_in_events(market_id)
                    else:
                        logger.warning(f"Failed to fetch market {market_id}: {response.status}")
                        return None
        
        except asyncio.TimeoutError:
            logger.warning(f"Timeout fetching market status for {market_id}")
            return None
        except Exception as e:
            logger.error(f"Error fetching market status for {market_id}: {e}")
            return None
    
    async def _search_market_in_events(self, market_id: str) -> Optional[Dict[str, Any]]:
        """Search for market in events if direct lookup fails."""
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.api.gamma_api}/events"
                params = {'limit': 100, 'closed': 'true'}
                
                async with session.get(url, params=params, timeout=30) as response:
                    if response.status != 200:
                        return None
                    
                    events = await response.json()
                    
                    for event in events:
                        for market in event.get('markets', []):
                            token_ids = market.get('clobTokenIds', [])
                            if market_id in token_ids:
                                return {
                                    'market': market,
                                    'event': event
                                }
                    
                    return None
        
        except asyncio.TimeoutError:
            logger.warning(f"Timeout searching for market {market_id}")
            return None
        except Exception as e:
            logger.error(f"Error searching for market {market_id}: {e}")
            return None
    
    def determine_winning_outcome(self, market_data: Dict[str, Any]) -> Optional[str]:
        """
        Determine the winning outcome from market data.
        
        Polymarket markets typically resolve to either:
        - 'yes' (outcome price = 1.0 or close to 1.0)
        - 'no' (outcome price = 0.0 or close to 0.0)
        - 'invalid' (in rare cases)
        
        Returns:
            'yes', 'no', 'invalid', or None if not resolved
        """
        try:
            # Check if market is closed
            market = market_data.get('market', market_data)
            closed = market.get('closed', False)
            
            if not closed:
                return None
            
            # Check outcome prices
            outcome_prices = market.get('outcomePrices', [])
            
            if not outcome_prices or len(outcome_prices) < 2:
                # Try alternative field names
                outcome_price = market.get('outcomePrice')
                if outcome_price is not None:
                    try:
                        price = float(outcome_price)
                        outcome_prices = [price, 1.0 - price]
                    except (ValueError, TypeError):
                        pass
            
            if not outcome_prices or len(outcome_prices) < 2:
                logger.warning(f"No outcome prices found in market data")
                return None
            
            # Convert to floats safely
            try:
                yes_price = float(outcome_prices[0]) if outcome_prices[0] is not None else None
                no_price = float(outcome_prices[1]) if outcome_prices[1] is not None else None
            except (ValueError, TypeError) as e:
                logger.warning(f"Could not parse outcome prices: {outcome_prices} - {e}")
                return None
            
            # Determine winner based on prices
            # Threshold of 0.95 to account for small discrepancies
            RESOLUTION_THRESHOLD = 0.95
            INVALID_THRESHOLD = 0.1
            
            if yes_price is not None and yes_price >= RESOLUTION_THRESHOLD:
                return 'yes'
            elif no_price is not None and no_price >= RESOLUTION_THRESHOLD:
                return 'no'
            elif yes_price is not None and no_price is not None:
                # If both prices are around 0.5, market might be invalid
                if abs(yes_price - 0.5) < INVALID_THRESHOLD and abs(no_price - 0.5) < INVALID_THRESHOLD:
                    return 'invalid'
                # Otherwise, pick the higher one
                elif yes_price > no_price:
                    return 'yes'
                else:
                    return 'no'
            
            return None
        
        except Exception as e:
            logger.error(f"Error determining winning outcome: {e}")
            return None
    
    async def resolve_market(self, market_id: str) -> bool:
        """
        Resolve a specific market and update all pending trades.
        
        Returns:
            True if market was successfully resolved, False otherwise
        """
        # Fetch market status
        market_data = await self.fetch_market_status(market_id)
        if not market_data:
            logger.warning(f"Could not fetch market data for {market_id}")
            return False
        
        # Determine winning outcome
        winning_outcome = self.determine_winning_outcome(market_data)
        if not winning_outcome:
            logger.debug(f"Market {market_id} is not resolved yet")
            return False
        
        logger.info(f"Market {market_id} resolved: {winning_outcome.upper()} wins")
        
        # Use a single connection for all database operations
        with self.database.get_connection() as conn:
            # Update market in database
            self.database.update_market_resolution(market_id, winning_outcome, conn=conn)
            
            # Get all pending trades for this market
            pending_trades = self.database.get_pending_trades_for_market(market_id, conn=conn)
            
            if not pending_trades:
                logger.info(f"No pending trades to resolve for market {market_id}")
                return True
            
            logger.info(f"Resolving {len(pending_trades)} trades for market {market_id}")
            
            # Prepare batch updates
            trade_updates = []
            affected_wallets = set()
            
            for trade in pending_trades:
                trade_outcome = trade.get('outcome', '').lower()
                trade_side = trade.get('side', '').lower()
                amount = trade.get('amount', 0) or 0
                price = trade.get('price', 0) or 0
                
                # Determine if this trade won or lost
                # A trade wins if:
                # - They bought the winning outcome
                # - They sold (shorted) the losing outcome
                if trade_side == TradeSide.BUY.value:
                    # Bought an outcome
                    if trade_outcome == winning_outcome:
                        result = TradeResult.WIN.value
                        # Profit = amount * (1 - purchase_price)
                        profit = amount * (1 - price)
                    else:
                        result = TradeResult.LOSS.value
                        # Loss = amount * purchase_price
                        profit = -amount * price
                
                else:  # sell
                    # Sold (shorted) an outcome
                    if trade_outcome != winning_outcome:
                        result = TradeResult.WIN.value
                        # Profit = amount * price (they sold at this price, outcome goes to 0)
                        profit = amount * price
                    else:
                        result = TradeResult.LOSS.value
                        # Loss = amount * (1 - price) (they sold, but outcome went to 1)
                        profit = -amount * (1 - price)
                
                trade_updates.append((trade['id'], result, profit))
                affected_wallets.add(trade['wallet_address'])
                
                logger.debug(
                    f"Trade {trade['id']}: {trade['wallet_address'][:8]}... "
                    f"{result.upper()} (${profit:.2f})"
                )
            
            # Batch update trade results
            if trade_updates:
                self.database.batch_update_trade_results(trade_updates, conn=conn)
            
            # Update wallet statistics for all affected wallets
            for wallet_address in affected_wallets:
                self.database.update_wallet_stats(wallet_address, conn=conn)
                logger.info(f"Updated stats for wallet {wallet_address[:8]}...")
        
        return True
    
    async def check_and_resolve_markets(self) -> Dict[str, int]:
        """
        Check all unresolved markets and resolve any that are now closed.
        
        Returns:
            Statistics about resolution activity
        """
        stats = {
            'checked': 0,
            'resolved': 0,
            'trades_updated': 0,
            'wallets_updated': 0
        }
        
        # Get all markets that need resolution checking
        unresolved_markets = self.database.get_unresolved_markets()
        
        # Also check active markets that may have recently closed
        pending_market_ids = self.database.get_distinct_pending_market_ids()
        
        all_markets_to_check = list(set(
            [m['market_id'] for m in unresolved_markets] + pending_market_ids
        ))
        
        stats['checked'] = len(all_markets_to_check)
        
        if not all_markets_to_check:
            return stats
        
        logger.info(f"Checking {stats['checked']} markets for resolution...")
        
        for market_id in all_markets_to_check:
            try:
                # Get pending trades count before resolution
                pending_trades = self.database.get_pending_trades_for_market(market_id)
                pending_count = len(pending_trades)
                affected_wallets = set(t['wallet_address'] for t in pending_trades)
                
                # Attempt to resolve
                resolved = await self.resolve_market(market_id)
                
                if resolved:
                    stats['resolved'] += 1
                    stats['trades_updated'] += pending_count
                    stats['wallets_updated'] += len(affected_wallets)
            
            except Exception as e:
                logger.error(f"Error resolving market {market_id}: {e}", exc_info=True)
        
        logger.info(
            f"Resolution check complete: {stats['resolved']} markets resolved, "
            f"{stats['trades_updated']} trades updated, "
            f"{stats['wallets_updated']} wallets updated"
        )
        
        return stats
    
    async def run_resolution_loop(self) -> None:
        """
        Continuously check for market resolutions.
        This should run as a background task.
        """
        logger.info(f"Starting market resolution loop (check interval: {self.check_interval}s)")
        self._running = True
        
        while self._running:
            try:
                stats = await self.check_and_resolve_markets()
                
                # Log summary
                if stats['resolved'] > 0:
                    logger.info(f"✅ Resolved {stats['resolved']} markets in this cycle")
            
            except asyncio.CancelledError:
                logger.info("Market resolution loop cancelled")
                self._running = False
                raise
            except Exception as e:
                logger.error(f"Error in resolution loop: {e}", exc_info=True)
            
            # Wait before next check
            await asyncio.sleep(self.check_interval)
    
    def stop(self) -> None:
        """Signal the resolver to stop."""
        self._running = False
    
    async def resolve_specific_markets(self, market_ids: List[str]) -> Dict[str, bool]:
        """
        Resolve specific markets by ID.
        Useful for manual resolution or testing.
        
        Returns:
            Dictionary mapping market_id to resolution success status
        """
        results = {}
        
        for market_id in market_ids:
            try:
                resolved = await self.resolve_market(market_id)
                results[market_id] = resolved
            except Exception as e:
                logger.error(f"Error resolving market {market_id}: {e}")
                results[market_id] = False
        
        return results
    
    async def backfill_resolutions(self, days_back: int = 30) -> Dict[str, int]:
        """
        Backfill market resolutions for trades from the past N days.
        Useful when starting the system to resolve historical trades.
        
        Args:
            days_back: How many days of historical trades to backfill
        
        Returns:
            Statistics about backfill operation
        """
        logger.info(f"Starting resolution backfill for past {days_back} days...")
        
        cutoff_date = datetime.now() - timedelta(days=days_back)
        
        with self.database.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT DISTINCT market_id FROM trades
                WHERE (result = ? OR result IS NULL)
                  AND timestamp >= ?
            """, (TradeResult.PENDING.value, cutoff_date.isoformat()))
            
            market_ids = [row['market_id'] for row in cursor.fetchall()]
        
        logger.info(f"Found {len(market_ids)} markets with pending trades in past {days_back} days")
        
        stats = {
            'markets_checked': len(market_ids),
            'markets_resolved': 0,
            'trades_updated': 0
        }
        
        for market_id in market_ids:
            try:
                pending_before = len(self.database.get_pending_trades_for_market(market_id))
                resolved = await self.resolve_market(market_id)
                
                if resolved:
                    stats['markets_resolved'] += 1
                    pending_after = len(self.database.get_pending_trades_for_market(market_id))
                    stats['trades_updated'] += (pending_before - pending_after)
                
            except Exception as e:
                logger.error(f"Error in backfill for market {market_id}: {e}")
        
        logger.info(
            f"Backfill complete: {stats['markets_resolved']} markets resolved, "
            f"{stats['trades_updated']} trades updated"
        )
        
        return stats
