"""
WebSocket trade listener for Polymarket.
Monitors real-time trades and stores them in the database.

FIXED ISSUES:
- Uses constants instead of hardcoded magic values
- Proper error handling for timestamp parsing
- Better separation of concerns
"""
import asyncio
import json
import logging
from datetime import datetime
from typing import List, Set, Optional, Callable, Awaitable, Dict, Any
import websockets
import aiohttp

from .database import Database
from .constants import (
    TradeOutcome,
    TradeSide,
    MarketStatus,
    PerformanceThresholds,
    WebSocketConfig,
    APIEndpoints,
    DEFAULT_THRESHOLDS,
    DEFAULT_WEBSOCKET_CONFIG,
    DEFAULT_API_ENDPOINTS,
)
from .performance_scorer import safe_parse_timestamp


logger = logging.getLogger(__name__)


# Type alias for alert callbacks
AlertCallback = Callable[[Dict[str, Any]], Awaitable[None]]


class TradeListener:
    """
    Listens to Polymarket's WebSocket feed for real-time trades.
    Tracks all trades across specified markets and identifies wallet activity.
    """
    
    def __init__(
        self, 
        database: Database, 
        min_trade_size: float = 100.0,
        thresholds: Optional[PerformanceThresholds] = None,
        ws_config: Optional[WebSocketConfig] = None,
        api_endpoints: Optional[APIEndpoints] = None
    ):
        """
        Initialize the trade listener.
        
        Args:
            database: Database instance
            min_trade_size: Minimum USD value to track
            thresholds: Performance thresholds for alerts
            ws_config: WebSocket configuration
            api_endpoints: API endpoint configuration
        """
        self.database = database
        self.min_trade_size = min_trade_size
        self.thresholds = thresholds or DEFAULT_THRESHOLDS
        self.ws_config = ws_config or DEFAULT_WEBSOCKET_CONFIG
        self.api = api_endpoints or DEFAULT_API_ENDPOINTS
        
        self.subscribed_markets: Set[str] = set()
        self.callbacks: List[AlertCallback] = []
        self._running = False
    
    def add_callback(self, callback: AlertCallback) -> None:
        """Add a callback function to be called when significant trades are detected."""
        self.callbacks.append(callback)
    
    async def _fetch_market_info(self, token_id: str) -> Optional[Dict[str, Any]]:
        """Fetch market information from the CLOB API."""
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.api.clob_api}/markets/{token_id}"
                async with session.get(url, timeout=10) as response:
                    if response.status == 200:
                        return await response.json()
                    else:
                        logger.warning(f"Failed to fetch market info for {token_id}: {response.status}")
                        return None
        except asyncio.TimeoutError:
            logger.warning(f"Timeout fetching market info for {token_id}")
            return None
        except Exception as e:
            logger.error(f"Error fetching market info for {token_id}: {e}")
            return None
    
    async def subscribe_to_markets(self, token_ids: List[str]) -> None:
        """Subscribe to trade updates for specified token IDs."""
        self.subscribed_markets.update(token_ids)
        logger.info(f"Subscribed to {len(token_ids)} markets")
    
    async def _handle_trade_message(self, data: Dict[str, Any]) -> None:
        """Process a trade message from the WebSocket."""
        try:
            event_type = data.get('event_type')
            
            if event_type == 'last_trade_price':
                # This is just a price update, not a trade
                return
            
            elif event_type == 'trade':
                await self._process_trade_event(data)
        
        except Exception as e:
            logger.error(f"Error handling trade message: {e}", exc_info=True)
    
    async def _process_trade_event(self, data: Dict[str, Any]) -> None:
        """Process a trade execution event."""
        trade_data = data.get('trade', {})
        
        market_id = trade_data.get('market')
        maker_address = trade_data.get('maker_address')
        taker_address = trade_data.get('taker_address')
        side = trade_data.get('side', '').upper()  # 'BUY' or 'SELL'
        
        # Parse numeric values safely
        try:
            size = float(trade_data.get('size', 0))
            price = float(trade_data.get('price', 0))
        except (ValueError, TypeError):
            logger.warning(f"Invalid size or price in trade: {trade_data}")
            return
        
        # Normalize outcome
        outcome_raw = trade_data.get('outcome', 'yes')
        outcome = outcome_raw.lower() if isinstance(outcome_raw, str) else 'yes'
        if outcome not in ('yes', 'no'):
            outcome = 'yes'  # Default fallback
        
        # Parse timestamp safely
        timestamp_str = trade_data.get('timestamp')
        timestamp = safe_parse_timestamp(timestamp_str)
        if timestamp is None:
            timestamp = datetime.now()
        
        tx_hash = trade_data.get('transaction_hash')
        
        # Calculate trade value in USD (size * price)
        trade_value = size * price
        
        # Only track trades above minimum size
        if trade_value < self.min_trade_size:
            return
        
        # Store both maker and taker trades
        # Maker is selling if side is BUY, buying if side is SELL
        # Taker is buying if side is BUY, selling if side is SELL
        
        if maker_address:
            maker_side = TradeSide.SELL if side == 'BUY' else TradeSide.BUY
            try:
                self.database.insert_trade(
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
                
                logger.info(
                    f"Recorded MAKER trade: {maker_address[:8]}... "
                    f"{maker_side.value} {size:.2f} @ ${price:.4f} = ${trade_value:.2f}"
                )
            except Exception as e:
                logger.error(f"Error inserting maker trade: {e}")
        
        if taker_address:
            taker_side = TradeSide.BUY if side == 'BUY' else TradeSide.SELL
            try:
                self.database.insert_trade(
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
                
                logger.info(
                    f"Recorded TAKER trade: {taker_address[:8]}... "
                    f"{taker_side.value} {size:.2f} @ ${price:.4f} = ${trade_value:.2f}"
                )
            except Exception as e:
                logger.error(f"Error inserting taker trade: {e}")
        
        # Check if either wallet is a high performer and trigger callbacks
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
        """Check if this wallet is a high performer and trigger alerts."""
        wallet = self.database.get_wallet(wallet_address)
        
        if not wallet:
            return
        
        # Calculate resolved trades
        total_wins = wallet.get('total_wins', 0) or 0
        total_losses = wallet.get('total_losses', 0) or 0
        resolved_trades = total_wins + total_losses
        win_rate = wallet.get('win_rate', 0) or 0
        
        # Check if this wallet meets high-performer criteria using configured thresholds
        if (resolved_trades >= self.thresholds.min_trades and 
            win_rate >= self.thresholds.min_win_rate and 
            trade_value >= self.thresholds.min_alert_trade_size):
            
            # This is a high performer making a significant trade
            logger.warning(
                f"🎯 HIGH PERFORMER ALERT: {wallet_address[:10]}... "
                f"(WR: {win_rate:.1%}, Trades: {resolved_trades}) "
                f"entered ${trade_value:.0f} {outcome.upper()} position on market {market_id[:8]}..."
            )
            
            # Create alert in database
            try:
                alert_id = self.database.insert_alert(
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
                
                # Trigger callbacks (for external notification systems)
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
        """
        Main listening loop. Connects to WebSocket and processes messages.
        Automatically reconnects on disconnect with exponential backoff.
        """
        retry_delay = self.ws_config.initial_retry_delay
        self._running = True
        
        while self._running:
            try:
                logger.info(f"Connecting to Polymarket WebSocket: {self.api.ws_uri}")
                
                async with websockets.connect(
                    self.api.ws_uri,
                    ping_interval=30,
                    ping_timeout=10
                ) as websocket:
                    logger.info("Connected to Polymarket WebSocket")
                    retry_delay = self.ws_config.initial_retry_delay  # Reset on success
                    
                    # Subscribe to all markets we're tracking
                    if self.subscribed_markets:
                        subscribe_msg = {
                            "type": "subscribe",
                            "channel": "market",
                            "markets": list(self.subscribed_markets)
                        }
                        
                        await websocket.send(json.dumps(subscribe_msg))
                        logger.info(f"Sent subscription for {len(self.subscribed_markets)} markets")
                    
                    # Listen for messages
                    async for message in websocket:
                        if not self._running:
                            break
                        
                        try:
                            data = json.loads(message)
                            await self._handle_trade_message(data)
                        except json.JSONDecodeError:
                            logger.error(f"Failed to decode message: {message[:100]}")
                        except Exception as e:
                            logger.error(f"Error processing message: {e}", exc_info=True)
            
            except asyncio.CancelledError:
                logger.info("WebSocket listener cancelled")
                self._running = False
                raise
            
            except websockets.exceptions.ConnectionClosed as e:
                if not self._running:
                    break
                logger.warning(f"WebSocket connection closed: {e}. Reconnecting in {retry_delay}s...")
                await asyncio.sleep(retry_delay)
                retry_delay = min(
                    retry_delay * self.ws_config.retry_multiplier, 
                    self.ws_config.max_retry_delay
                )
            
            except Exception as e:
                if not self._running:
                    break
                logger.error(f"WebSocket error: {e}. Reconnecting in {retry_delay}s...", exc_info=True)
                await asyncio.sleep(retry_delay)
                retry_delay = min(
                    retry_delay * self.ws_config.retry_multiplier, 
                    self.ws_config.max_retry_delay
                )
    
    async def start_listening(self, token_ids: List[str]) -> None:
        """
        Start listening to trades for specified token IDs.
        This is the main entry point for the listener.
        """
        await self.subscribe_to_markets(token_ids)
        await self.listen()
    
    def stop(self) -> None:
        """Signal the listener to stop."""
        self._running = False


class MarketDiscovery:
    """
    Discovers active markets to monitor.
    Can filter by various criteria like tags, volume, etc.
    """
    
    def __init__(
        self, 
        database: Database,
        api_endpoints: Optional[APIEndpoints] = None
    ):
        """
        Initialize market discovery.
        
        Args:
            database: Database instance
            api_endpoints: API endpoint configuration
        """
        self.database = database
        self.api = api_endpoints or DEFAULT_API_ENDPOINTS
    
    async def fetch_active_markets(
        self, 
        tags: Optional[List[str]] = None,
        min_volume: float = 10000,
        limit: int = 100
    ) -> List[str]:
        """
        Fetch active markets from Gamma API.
        
        Args:
            tags: Filter by tags (e.g., ['Politics', 'Crypto'])
            min_volume: Minimum 24h volume in USD
            limit: Maximum number of markets to return
        
        Returns:
            List of token IDs to monitor
        """
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.api.gamma_api}/events"
                params = {
                    'active': 'true',
                    'closed': 'false',
                    'limit': limit
                }
                
                async with session.get(url, params=params, timeout=30) as response:
                    if response.status != 200:
                        logger.error(f"Failed to fetch markets: {response.status}")
                        return []
                    
                    events = await response.json()
                    token_ids = []
                    
                    for event in events:
                        # Check tags if specified
                        event_tags = [
                            tag.get('label', '') 
                            for tag in event.get('tags', [])
                        ]
                        
                        if tags:
                            if not any(tag in event_tags for tag in tags):
                                continue
                        
                        # Process markets in this event
                        for market in event.get('markets', []):
                            try:
                                volume = float(market.get('volume', 0))
                            except (ValueError, TypeError):
                                volume = 0
                            
                            if volume >= min_volume:
                                clob_token_ids = market.get('clobTokenIds', [])
                                token_ids.extend(clob_token_ids)
                                
                                # Store market info in database
                                if clob_token_ids:
                                    end_date_str = market.get('endDate', '')
                                    end_date = safe_parse_timestamp(end_date_str)
                                    if end_date is None:
                                        end_date = datetime.now()
                                    
                                    try:
                                        self.database.upsert_market(
                                            market_id=clob_token_ids[0],
                                            condition_id=market.get('conditionId', ''),
                                            question=market.get('question', ''),
                                            end_date=end_date,
                                            status=MarketStatus.ACTIVE,
                                            volume=volume,
                                            metadata={
                                                'event_title': event.get('title'),
                                                'tags': event_tags
                                            }
                                        )
                                    except Exception as e:
                                        logger.error(f"Error upserting market: {e}")
                    
                    logger.info(f"Discovered {len(token_ids)} token IDs from {len(events)} events")
                    return token_ids
        
        except asyncio.TimeoutError:
            logger.error("Timeout fetching active markets")
            return []
        except Exception as e:
            logger.error(f"Error fetching active markets: {e}", exc_info=True)
            return []
    
    async def fetch_niche_markets(
        self, 
        exclude_tags: Optional[List[str]] = None,
        max_volume: float = 50000
    ) -> List[str]:
        """
        Fetch niche/low-volume markets where insider info might be more valuable.
        
        Args:
            exclude_tags: Tags to exclude (e.g., ['Sports', 'Crypto'])
            max_volume: Maximum 24h volume (to find "niche" markets)
        
        Returns:
            List of token IDs for niche markets
        """
        exclude_tags = exclude_tags or ['Sports', 'Entertainment']
        
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self.api.gamma_api}/events"
                params = {
                    'active': 'true',
                    'closed': 'false',
                    'limit': 200
                }
                
                async with session.get(url, params=params, timeout=30) as response:
                    if response.status != 200:
                        logger.error(f"Failed to fetch markets: {response.status}")
                        return []
                    
                    events = await response.json()
                    token_ids = []
                    
                    for event in events:
                        event_tags = [
                            tag.get('label', '') 
                            for tag in event.get('tags', [])
                        ]
                        
                        # Exclude unwanted tags
                        if any(tag in event_tags for tag in exclude_tags):
                            continue
                        
                        for market in event.get('markets', []):
                            try:
                                volume = float(market.get('volume', 0))
                            except (ValueError, TypeError):
                                volume = 0
                            
                            # Look for low-volume markets
                            if volume <= max_volume:
                                clob_token_ids = market.get('clobTokenIds', [])
                                token_ids.extend(clob_token_ids)
                                
                                if clob_token_ids:
                                    end_date_str = market.get('endDate', '')
                                    end_date = safe_parse_timestamp(end_date_str)
                                    if end_date is None:
                                        end_date = datetime.now()
                                    
                                    try:
                                        self.database.upsert_market(
                                            market_id=clob_token_ids[0],
                                            condition_id=market.get('conditionId', ''),
                                            question=market.get('question', ''),
                                            end_date=end_date,
                                            status=MarketStatus.ACTIVE,
                                            volume=volume,
                                            metadata={
                                                'event_title': event.get('title'),
                                                'tags': event_tags,
                                                'niche': True
                                            }
                                        )
                                    except Exception as e:
                                        logger.error(f"Error upserting niche market: {e}")
                    
                    logger.info(f"Discovered {len(token_ids)} niche market token IDs")
                    return token_ids
        
        except asyncio.TimeoutError:
            logger.error("Timeout fetching niche markets")
            return []
        except Exception as e:
            logger.error(f"Error fetching niche markets: {e}", exc_info=True)
            return []
