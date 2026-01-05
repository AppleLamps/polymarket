"""
Async versions of all core components.

These components work with AsyncDatabase and don't block the event loop.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Set, Callable, Awaitable
import aiohttp
import websockets

from .async_database import AsyncDatabase
from .constants import (
    TradeResult,
    TradeSide,
    TradeOutcome,
    MarketStatus,
    PerformanceThresholds,
    WebSocketConfig,
    APIEndpoints,
    AlertConfig,
    DEFAULT_THRESHOLDS,
    DEFAULT_WEBSOCKET_CONFIG,
    DEFAULT_API_ENDPOINTS,
    DEFAULT_ALERT_CONFIG,
)
from .performance_scorer import safe_parse_timestamp


logger = logging.getLogger(__name__)


# Type aliases
NotificationHandler = Callable[[Dict[str, Any]], Awaitable[None]]
AlertCallback = Callable[[Dict[str, Any]], Awaitable[None]]


class AsyncAlertSystem:
    """Async alert system that works with AsyncDatabase."""
    
    def __init__(
        self,
        database: AsyncDatabase,
        config: Optional[AlertConfig] = None
    ):
        self.database = database
        self.config = config or DEFAULT_ALERT_CONFIG
        self.notification_handlers: List[NotificationHandler] = []
        self.alert_cooldown: Dict[str, datetime] = {}
        self._running = False
    
    def add_notification_handler(self, handler: NotificationHandler) -> None:
        """Add notification handler."""
        self.notification_handlers.append(handler)
        handler_name = getattr(handler, '__name__', repr(handler))
        logger.info(f"Added notification handler: {handler_name}")
    
    def _should_send_alert(self, wallet_address: str, market_id: str) -> bool:
        """Check cooldown."""
        key = f"{wallet_address}:{market_id}"
        
        if key in self.alert_cooldown:
            elapsed = (datetime.now() - self.alert_cooldown[key]).total_seconds()
            if elapsed < self.config.cooldown_seconds:
                return False
        
        return True
    
    def _update_cooldown(self, wallet_address: str, market_id: str) -> None:
        """Update cooldown."""
        key = f"{wallet_address}:{market_id}"
        self.alert_cooldown[key] = datetime.now()
    
    async def send_alert(self, alert_data: Dict[str, Any]) -> bool:
        """Send alert through all handlers."""
        wallet_address = alert_data.get('wallet_address', '')
        market_id = alert_data.get('market_id', '')
        
        if not self._should_send_alert(wallet_address, market_id):
            return False
        
        self._update_cooldown(wallet_address, market_id)
        
        success = True
        for handler in self.notification_handlers:
            try:
                await handler(alert_data)
            except Exception as e:
                handler_name = getattr(handler, '__name__', repr(handler))
                logger.error(f"Error in notification handler {handler_name}: {e}")
                success = False
        
        return success
    
    async def process_unsent_alerts(self) -> int:
        """Process unsent alerts."""
        unsent_alerts = await self.database.alerts.get_unsent(
            limit=self.config.max_alerts_per_batch
        )
        
        if not unsent_alerts:
            return 0
        
        logger.info(f"Processing {len(unsent_alerts)} unsent alerts...")
        sent_count = 0
        
        for alert in unsent_alerts:
            try:
                market = await self.database.markets.get(alert['market_id'])
                wallet = await self.database.wallets.get(alert['wallet_address'])
                
                metadata = {}
                if alert.get('metadata'):
                    try:
                        metadata = json.loads(alert['metadata'])
                    except (json.JSONDecodeError, TypeError):
                        pass
                
                alert_data = {
                    'alert_id': alert['id'],
                    'alert_type': alert['alert_type'],
                    'wallet_address': alert['wallet_address'],
                    'market_id': alert['market_id'],
                    'outcome': alert.get('outcome', 'unknown'),
                    'amount': alert.get('amount', 0),
                    'wallet_win_rate': alert.get('wallet_win_rate', 0),
                    'wallet_total_trades': alert.get('wallet_total_trades', 0),
                    'timestamp': alert.get('timestamp', ''),
                    'market_question': market.get('question', 'Unknown') if market else 'Unknown',
                    'wallet_total_profit': wallet.get('total_profit', 0) if wallet else 0,
                    'metadata': metadata
                }
                
                sent = await self.send_alert(alert_data)
                
                if sent:
                    await self.database.alerts.mark_sent(alert['id'])
                    sent_count += 1
            
            except Exception as e:
                logger.error(f"Error processing alert {alert.get('id', 'unknown')}: {e}")
        
        logger.info(f"Successfully sent {sent_count}/{len(unsent_alerts)} alerts")
        return sent_count
    
    async def run_alert_processor(self, check_interval: int = 10) -> None:
        """Run continuous alert processing."""
        logger.info(f"Starting alert processor (interval: {check_interval}s)")
        self._running = True
        
        while self._running:
            try:
                sent_count = await self.process_unsent_alerts()
                if sent_count > 0:
                    logger.info(f"[ALERT] Processed {sent_count} alerts")
            except asyncio.CancelledError:
                logger.info("Alert processor cancelled")
                raise
            except Exception as e:
                logger.error(f"Error in alert processor: {e}", exc_info=True)
            
            await asyncio.sleep(check_interval)
    
    def stop(self) -> None:
        """Stop the alert processor."""
        self._running = False


class AsyncTradeListener:
    """Async trade listener that works with AsyncDatabase."""
    
    def __init__(
        self,
        database: AsyncDatabase,
        min_trade_size: float = 100.0,
        thresholds: Optional[PerformanceThresholds] = None,
        ws_config: Optional[WebSocketConfig] = None,
        api_endpoints: Optional[APIEndpoints] = None
    ):
        self.database = database
        self.min_trade_size = min_trade_size
        self.thresholds = thresholds or DEFAULT_THRESHOLDS
        self.ws_config = ws_config or DEFAULT_WEBSOCKET_CONFIG
        self.api = api_endpoints or DEFAULT_API_ENDPOINTS
        
        self.subscribed_markets: Set[str] = set()
        self.callbacks: List[AlertCallback] = []
        self._running = False
    
    def add_callback(self, callback: AlertCallback) -> None:
        """Add alert callback."""
        self.callbacks.append(callback)
    
    async def subscribe_to_markets(self, token_ids: List[str]) -> None:
        """Subscribe to markets."""
        self.subscribed_markets.update(token_ids)
        logger.info(f"Subscribed to {len(token_ids)} markets")
    
    async def _handle_trade_message(self, data: Dict[str, Any]) -> None:
        """Process trade message."""
        try:
            event_type = data.get('event_type')
            
            if event_type == 'trade':
                await self._process_trade_event(data)
        except Exception as e:
            logger.error(f"Error handling trade message: {e}", exc_info=True)
    
    async def _process_trade_event(self, data: Dict[str, Any]) -> None:
        """Process trade execution event."""
        trade_data = data.get('trade', {})
        
        market_id = trade_data.get('market')
        maker_address = trade_data.get('maker_address')
        taker_address = trade_data.get('taker_address')
        side = trade_data.get('side', '').upper()
        
        try:
            size = float(trade_data.get('size', 0))
            price = float(trade_data.get('price', 0))
        except (ValueError, TypeError):
            return
        
        outcome_raw = trade_data.get('outcome', 'yes')
        outcome = outcome_raw.lower() if isinstance(outcome_raw, str) else 'yes'
        if outcome not in ('yes', 'no'):
            outcome = 'yes'
        
        timestamp = safe_parse_timestamp(trade_data.get('timestamp'))
        if timestamp is None:
            timestamp = datetime.now()
        
        tx_hash = trade_data.get('transaction_hash')
        trade_value = size * price
        
        if trade_value < self.min_trade_size:
            return
        
        # Store trades
        if maker_address:
            maker_side = TradeSide.SELL if side == 'BUY' else TradeSide.BUY
            try:
                await self.database.trades.insert(
                    wallet_address=maker_address,
                    market_id=market_id,
                    outcome=outcome,
                    side=maker_side,
                    amount=size,
                    price=price,
                    timestamp=timestamp,
                    transaction_hash=tx_hash,
                    metadata={'role': 'maker', 'trade_value': trade_value}
                )
                logger.info(f"Recorded MAKER trade: {maker_address[:8]}... {maker_side.value} ${trade_value:.2f}")
            except Exception as e:
                logger.error(f"Error inserting maker trade: {e}")
        
        if taker_address:
            taker_side = TradeSide.BUY if side == 'BUY' else TradeSide.SELL
            try:
                await self.database.trades.insert(
                    wallet_address=taker_address,
                    market_id=market_id,
                    outcome=outcome,
                    side=taker_side,
                    amount=size,
                    price=price,
                    timestamp=timestamp,
                    transaction_hash=tx_hash,
                    metadata={'role': 'taker', 'trade_value': trade_value}
                )
                logger.info(f"Recorded TAKER trade: {taker_address[:8]}... {taker_side.value} ${trade_value:.2f}")
            except Exception as e:
                logger.error(f"Error inserting taker trade: {e}")
        
        # Check for high performers
        for wallet_address in [maker_address, taker_address]:
            if wallet_address:
                await self._check_wallet_performance(
                    wallet_address, market_id, outcome,
                    taker_side.value if taker_address else maker_side.value,
                    trade_value
                )
    
    async def _check_wallet_performance(
        self,
        wallet_address: str,
        market_id: str,
        outcome: str,
        side: str,
        trade_value: float
    ) -> None:
        """Check if wallet is high performer and trigger alerts."""
        wallet = await self.database.wallets.get(wallet_address)
        if not wallet:
            return
        
        total_wins = wallet.get('total_wins', 0) or 0
        total_losses = wallet.get('total_losses', 0) or 0
        resolved_trades = total_wins + total_losses
        win_rate = wallet.get('win_rate', 0) or 0
        
        if (resolved_trades >= self.thresholds.min_trades and
            win_rate >= self.thresholds.min_win_rate and
            trade_value >= self.thresholds.min_alert_trade_size):
            
            logger.warning(
                f"[!] HIGH PERFORMER ALERT: {wallet_address[:10]}... "
                f"(WR: {win_rate:.1%}, Trades: {resolved_trades}) "
                f"entered ${trade_value:.0f} {outcome.upper()}"
            )
            
            try:
                alert_id = await self.database.alerts.insert(
                    wallet_address=wallet_address,
                    market_id=market_id,
                    alert_type='high_performer_entry',
                    amount=trade_value,
                    outcome=outcome,
                    wallet_win_rate=win_rate,
                    wallet_total_trades=wallet.get('total_trades', 0),
                    metadata={
                        'side': side,
                        'total_profit': wallet.get('total_profit', 0),
                        'avg_position_size': wallet.get('avg_position_size', 0)
                    }
                )
                
                alert_data = {
                    'alert_id': alert_id,
                    'wallet_address': wallet_address,
                    'market_id': market_id,
                    'outcome': outcome,
                    'amount': trade_value,
                    'win_rate': win_rate,
                    'total_trades': resolved_trades,
                    'total_profit': wallet.get('total_profit', 0)
                }
                
                for callback in self.callbacks:
                    try:
                        await callback(alert_data)
                    except Exception as e:
                        logger.error(f"Error in callback: {e}")
            except Exception as e:
                logger.error(f"Error creating alert: {e}")
    
    async def listen(self) -> None:
        """Main WebSocket listening loop."""
        retry_delay = self.ws_config.initial_retry_delay
        self._running = True
        
        while self._running:
            try:
                logger.info(f"Connecting to WebSocket: {self.api.ws_uri}")
                
                async with websockets.connect(
                    self.api.ws_uri,
                    ping_interval=30,
                    ping_timeout=10
                ) as websocket:
                    logger.info("Connected to Polymarket WebSocket")
                    retry_delay = self.ws_config.initial_retry_delay
                    
                    if self.subscribed_markets:
                        # Polymarket WebSocket: initial subscription
                        # Cap at 100 assets for stable connection
                        market_list = list(self.subscribed_markets)[:100]
                        
                        # Initial subscription message
                        subscribe_msg = {
                            "type": "MARKET",  # Must be uppercase per docs
                            "assets_ids": market_list,
                        }
                        await websocket.send(json.dumps(subscribe_msg))
                        logger.info(f"Subscribed to {len(market_list)} markets")
                    
                    async for message in websocket:
                        if not self._running:
                            break
                        
                        try:
                            data = json.loads(message)
                            await self._handle_trade_message(data)
                        except json.JSONDecodeError:
                            logger.error(f"Failed to decode message")
            
            except asyncio.CancelledError:
                logger.info("WebSocket listener cancelled")
                self._running = False
                raise
            except websockets.exceptions.ConnectionClosed as e:
                if not self._running:
                    break
                logger.warning(f"WebSocket closed: {e}. Reconnecting in {retry_delay}s...")
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * self.ws_config.retry_multiplier, self.ws_config.max_retry_delay)
            except Exception as e:
                if not self._running:
                    break
                logger.error(f"WebSocket error: {e}. Reconnecting in {retry_delay}s...")
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * self.ws_config.retry_multiplier, self.ws_config.max_retry_delay)
    
    async def start_listening(self, token_ids: List[str]) -> None:
        """Start listening to trades."""
        await self.subscribe_to_markets(token_ids)
        await self.listen()
    
    def stop(self) -> None:
        """Stop listening."""
        self._running = False


class AsyncMarketResolver:
    """Async market resolver that works with AsyncDatabase."""
    
    def __init__(
        self,
        database: AsyncDatabase,
        check_interval: int = 300,
        api_endpoints: Optional[APIEndpoints] = None
    ):
        self.database = database
        self.check_interval = check_interval
        self.api = api_endpoints or DEFAULT_API_ENDPOINTS
        self._running = False
    
    async def fetch_market_status(self, market_id: str) -> Optional[Dict[str, Any]]:
        """Fetch market status from API."""
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.api.gamma_api}/markets/{market_id}"
                
                async with session.get(url, timeout=15) as response:
                    if response.status == 200:
                        return await response.json()
                    elif response.status == 404:
                        return await self._search_market_in_events(market_id)
                    return None
        except Exception as e:
            logger.error(f"Error fetching market status: {e}")
            return None
    
    async def _search_market_in_events(self, market_id: str) -> Optional[Dict[str, Any]]:
        """Search for market in events."""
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
                            if market_id in market.get('clobTokenIds', []):
                                return {'market': market, 'event': event}
                    
                    return None
        except Exception as e:
            logger.error(f"Error searching for market: {e}")
            return None
    
    def determine_winning_outcome(self, market_data: Dict[str, Any]) -> Optional[str]:
        """Determine winning outcome from market data."""
        try:
            market = market_data.get('market', market_data)
            
            if not market.get('closed', False):
                return None
            
            outcome_prices = market.get('outcomePrices', [])
            
            if not outcome_prices or len(outcome_prices) < 2:
                outcome_price = market.get('outcomePrice')
                if outcome_price is not None:
                    try:
                        price = float(outcome_price)
                        outcome_prices = [price, 1.0 - price]
                    except (ValueError, TypeError):
                        pass
            
            if not outcome_prices or len(outcome_prices) < 2:
                return None
            
            try:
                yes_price = float(outcome_prices[0]) if outcome_prices[0] is not None else None
                no_price = float(outcome_prices[1]) if outcome_prices[1] is not None else None
            except (ValueError, TypeError):
                return None
            
            if yes_price is not None and yes_price >= 0.95:
                return 'yes'
            elif no_price is not None and no_price >= 0.95:
                return 'no'
            elif yes_price is not None and no_price is not None:
                if abs(yes_price - 0.5) < 0.1 and abs(no_price - 0.5) < 0.1:
                    return 'invalid'
                return 'yes' if yes_price > no_price else 'no'
            
            return None
        except Exception as e:
            logger.error(f"Error determining outcome: {e}")
            return None
    
    async def resolve_market(self, market_id: str) -> bool:
        """Resolve a specific market."""
        market_data = await self.fetch_market_status(market_id)
        if not market_data:
            return False
        
        winning_outcome = self.determine_winning_outcome(market_data)
        if not winning_outcome:
            return False
        
        logger.info(f"Market {market_id} resolved: {winning_outcome.upper()}")
        
        await self.database.markets.update_resolution(market_id, winning_outcome)
        
        pending_trades = await self.database.trades.get_pending_for_market(market_id)
        
        if not pending_trades:
            return True
        
        logger.info(f"Resolving {len(pending_trades)} trades for market {market_id}")
        
        trade_updates = []
        affected_wallets = set()
        
        for trade in pending_trades:
            trade_outcome = trade.get('outcome', '').lower()
            trade_side = trade.get('side', '').lower()
            amount = trade.get('amount', 0) or 0
            price = trade.get('price', 0) or 0
            
            if trade_side == TradeSide.BUY.value:
                if trade_outcome == winning_outcome:
                    result = TradeResult.WIN.value
                    profit = amount * (1 - price)
                else:
                    result = TradeResult.LOSS.value
                    profit = -amount * price
            else:
                if trade_outcome != winning_outcome:
                    result = TradeResult.WIN.value
                    profit = amount * price
                else:
                    result = TradeResult.LOSS.value
                    profit = -amount * (1 - price)
            
            trade_updates.append((trade['id'], result, profit))
            affected_wallets.add(trade['wallet_address'])
        
        if trade_updates:
            await self.database.trades.batch_update_results(trade_updates)
        
        for wallet_address in affected_wallets:
            await self.database.wallets.update_stats(wallet_address)
            logger.info(f"Updated stats for wallet {wallet_address[:8]}...")
        
        return True
    
    async def check_and_resolve_markets(self) -> Dict[str, int]:
        """Check and resolve all pending markets."""
        stats = {'checked': 0, 'resolved': 0, 'trades_updated': 0, 'wallets_updated': 0}
        
        unresolved = await self.database.markets.get_unresolved()
        pending_ids = await self.database.trades.get_distinct_pending_market_ids()
        
        all_markets = list(set([m['market_id'] for m in unresolved] + pending_ids))
        stats['checked'] = len(all_markets)
        
        if not all_markets:
            return stats
        
        logger.info(f"Checking {len(all_markets)} markets for resolution...")
        
        for market_id in all_markets:
            try:
                pending_trades = await self.database.trades.get_pending_for_market(market_id)
                pending_count = len(pending_trades)
                affected_wallets = set(t['wallet_address'] for t in pending_trades)
                
                resolved = await self.resolve_market(market_id)
                
                if resolved:
                    stats['resolved'] += 1
                    stats['trades_updated'] += pending_count
                    stats['wallets_updated'] += len(affected_wallets)
            except Exception as e:
                logger.error(f"Error resolving market {market_id}: {e}")
        
        logger.info(f"Resolved {stats['resolved']} markets, {stats['trades_updated']} trades updated")
        return stats
    
    async def run_resolution_loop(self) -> None:
        """Run continuous resolution checking."""
        logger.info(f"Starting resolution loop (interval: {self.check_interval}s)")
        self._running = True
        
        while self._running:
            try:
                stats = await self.check_and_resolve_markets()
                if stats['resolved'] > 0:
                    logger.info(f"[OK] Resolved {stats['resolved']} markets")
            except asyncio.CancelledError:
                logger.info("Resolution loop cancelled")
                raise
            except Exception as e:
                logger.error(f"Error in resolution loop: {e}", exc_info=True)
            
            await asyncio.sleep(self.check_interval)
    
    async def backfill_resolutions(self, days_back: int = 30) -> Dict[str, int]:
        """Backfill historical resolutions."""
        logger.info(f"Backfilling resolutions for past {days_back} days...")
        
        # Get pending market IDs
        pending_ids = await self.database.trades.get_distinct_pending_market_ids()
        
        logger.info(f"Found {len(pending_ids)} markets to check")
        
        stats = {'markets_checked': len(pending_ids), 'markets_resolved': 0, 'trades_updated': 0}
        
        for market_id in pending_ids:
            try:
                pending_before = len(await self.database.trades.get_pending_for_market(market_id))
                resolved = await self.resolve_market(market_id)
                
                if resolved:
                    stats['markets_resolved'] += 1
                    pending_after = len(await self.database.trades.get_pending_for_market(market_id))
                    stats['trades_updated'] += (pending_before - pending_after)
            except Exception as e:
                logger.error(f"Error in backfill for {market_id}: {e}")
        
        logger.info(f"Backfill complete: {stats['markets_resolved']} markets resolved")
        return stats
    
    def stop(self) -> None:
        """Stop the resolver."""
        self._running = False


class AsyncMarketDiscovery:
    """Async market discovery."""
    
    def __init__(
        self,
        database: AsyncDatabase,
        api_endpoints: Optional[APIEndpoints] = None
    ):
        self.database = database
        self.api = api_endpoints or DEFAULT_API_ENDPOINTS
    
    async def fetch_active_markets(
        self,
        tags: Optional[List[str]] = None,
        min_volume: float = 10000,
        limit: int = 100
    ) -> List[str]:
        """Fetch active markets from API."""
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.api.gamma_api}/events"
                params = {'active': 'true', 'closed': 'false', 'limit': limit}
                
                async with session.get(url, params=params, timeout=30) as response:
                    if response.status != 200:
                        logger.error(f"Failed to fetch markets: {response.status}")
                        return []
                    
                    events = await response.json()
                    token_ids = []
                    
                    for event in events:
                        event_tags = [tag.get('label', '').lower() for tag in event.get('tags', [])]
                        
                        # Case-insensitive tag matching
                        if tags:
                            tags_lower = [t.lower() for t in tags]
                            if not any(tag in event_tags for tag in tags_lower):
                                continue
                        
                        for market in event.get('markets', []):
                            try:
                                volume = float(market.get('volume', 0))
                            except (ValueError, TypeError):
                                volume = 0
                            
                            if volume >= min_volume:
                                clob_ids = market.get('clobTokenIds', [])
                                token_ids.extend(clob_ids)
                                
                                if clob_ids:
                                    end_date = safe_parse_timestamp(market.get('endDate')) or datetime.now()
                                    
                                    await self.database.markets.upsert(
                                        market_id=clob_ids[0],
                                        condition_id=market.get('conditionId', ''),
                                        question=market.get('question', ''),
                                        end_date=end_date,
                                        status=MarketStatus.ACTIVE,
                                        volume=volume,
                                        metadata={'event_title': event.get('title'), 'tags': event_tags}
                                    )
                    
                    logger.info(f"Discovered {len(token_ids)} token IDs from {len(events)} events")
                    return token_ids
        except Exception as e:
            logger.error(f"Error fetching markets: {e}", exc_info=True)
            return []
