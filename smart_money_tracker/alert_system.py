"""
Alert and notification system for Smart Money Tracker.
Sends notifications when high-performing wallets make significant trades.

FIXED ISSUES:
- Factory functions are now sync (not async) - returns Callable correctly
- Uses constants for configuration
- Proper error handling
"""
import asyncio
import logging
from typing import List, Dict, Any, Optional, Callable, Awaitable
from datetime import datetime
import json

from .database import Database
from .constants import AlertConfig, DEFAULT_ALERT_CONFIG


logger = logging.getLogger(__name__)


# Type alias for notification handlers
NotificationHandler = Callable[[Dict[str, Any]], Awaitable[None]]


class AlertSystem:
    """
    Manages alerts and notifications for significant trading activity.
    Supports multiple notification channels (console, webhook, email, etc.)
    """
    
    def __init__(
        self, 
        database: Database,
        config: Optional[AlertConfig] = None
    ):
        """
        Initialize the alert system.
        
        Args:
            database: Database instance
            config: Alert configuration (defaults to DEFAULT_ALERT_CONFIG)
        """
        self.database = database
        self.config = config or DEFAULT_ALERT_CONFIG
        self.notification_handlers: List[NotificationHandler] = []
        self.alert_cooldown: Dict[str, datetime] = {}
    
    def add_notification_handler(self, handler: NotificationHandler) -> None:
        """
        Add a custom notification handler.
        
        Handler must be an async function with signature:
            async def handler(alert: Dict[str, Any]) -> None
        
        Args:
            handler: Async notification handler function
        """
        if not callable(handler):
            raise TypeError("handler must be callable")
        
        self.notification_handlers.append(handler)
        
        # Get handler name safely
        handler_name = getattr(handler, '__name__', repr(handler))
        logger.info(f"Added notification handler: {handler_name}")
    
    def _should_send_alert(self, wallet_address: str, market_id: str) -> bool:
        """Check if we should send an alert based on cooldown period."""
        key = f"{wallet_address}:{market_id}"
        
        if key in self.alert_cooldown:
            last_alert_time = self.alert_cooldown[key]
            elapsed = (datetime.now() - last_alert_time).total_seconds()
            
            if elapsed < self.config.cooldown_seconds:
                logger.debug(
                    f"Alert cooldown active for {wallet_address[:8]}... on market {market_id[:8]}... "
                    f"({int(self.config.cooldown_seconds - elapsed)}s remaining)"
                )
                return False
        
        return True
    
    def _update_cooldown(self, wallet_address: str, market_id: str) -> None:
        """Update the cooldown timestamp for a wallet-market pair."""
        key = f"{wallet_address}:{market_id}"
        self.alert_cooldown[key] = datetime.now()
    
    async def send_alert(self, alert_data: Dict[str, Any]) -> bool:
        """
        Send an alert through all configured notification handlers.
        
        Args:
            alert_data: Alert information dictionary
        
        Returns:
            True if alert was sent successfully, False otherwise
        """
        wallet_address = alert_data.get('wallet_address', '')
        market_id = alert_data.get('market_id', '')
        
        # Check cooldown
        if not self._should_send_alert(wallet_address, market_id):
            return False
        
        # Update cooldown
        self._update_cooldown(wallet_address, market_id)
        
        # Send through all handlers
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
        """
        Process all unsent alerts in the database.
        
        Returns:
            Number of alerts successfully sent
        """
        unsent_alerts = self.database.get_unsent_alerts(
            limit=self.config.max_alerts_per_batch
        )
        
        if not unsent_alerts:
            return 0
        
        logger.info(f"Processing {len(unsent_alerts)} unsent alerts...")
        
        sent_count = 0
        for alert in unsent_alerts:
            try:
                # Get full market and wallet info
                market = self.database.get_market(alert['market_id'])
                wallet = self.database.get_wallet(alert['wallet_address'])
                
                # Parse metadata safely
                metadata = {}
                if alert.get('metadata'):
                    try:
                        metadata = json.loads(alert['metadata'])
                    except (json.JSONDecodeError, TypeError):
                        pass
                
                # Prepare alert data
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
                
                # Send alert
                sent = await self.send_alert(alert_data)
                
                if sent:
                    # Mark as sent in database
                    self.database.mark_alert_sent(alert['id'])
                    sent_count += 1
            
            except Exception as e:
                logger.error(f"Error processing alert {alert.get('id', 'unknown')}: {e}")
        
        logger.info(f"Successfully sent {sent_count}/{len(unsent_alerts)} alerts")
        return sent_count
    
    async def run_alert_processor(self, check_interval: int = 10) -> None:
        """
        Continuously check for and process unsent alerts.
        
        Args:
            check_interval: How often to check for new alerts (seconds)
        """
        logger.info(f"Starting alert processor (check interval: {check_interval}s)")
        
        while True:
            try:
                sent_count = await self.process_unsent_alerts()
                
                if sent_count > 0:
                    logger.info(f"📢 Processed {sent_count} alerts")
            
            except asyncio.CancelledError:
                logger.info("Alert processor cancelled")
                raise
            except Exception as e:
                logger.error(f"Error in alert processor: {e}", exc_info=True)
            
            await asyncio.sleep(check_interval)


# ==================== BUILT-IN NOTIFICATION HANDLERS ====================

async def console_notification_handler(alert: Dict[str, Any]) -> None:
    """
    Simple console notification handler.
    Prints formatted alerts to the console.
    """
    wallet = alert.get('wallet_address', 'Unknown')
    market_question = alert.get('market_question', 'Unknown')
    outcome = str(alert.get('outcome', 'unknown')).upper()
    amount = alert.get('amount', 0)
    win_rate = alert.get('wallet_win_rate', 0)
    total_trades = alert.get('wallet_total_trades', 0)
    total_profit = alert.get('wallet_total_profit', 0)
    timestamp = alert.get('timestamp', '')
    
    print("\n" + "=" * 80)
    print("🎯 SMART MONEY ALERT")
    print("=" * 80)
    print(f"Wallet: {wallet}")
    print(f"Performance: {win_rate:.1%} win rate ({total_trades} trades, ${total_profit:,.0f} profit)")
    print(f"\nAction: Bought ${amount:,.0f} of {outcome}")
    print(f"Market: {market_question}")
    print(f"Time: {timestamp}")
    print("=" * 80 + "\n")


# ==================== HANDLER FACTORY FUNCTIONS ====================
# These are SYNC functions that return async handlers (not async functions that return handlers)

def create_webhook_handler(webhook_url: str) -> NotificationHandler:
    """
    Create a webhook notification handler.
    
    Args:
        webhook_url: URL to send POST requests to
    
    Returns:
        Async notification handler function
    """
    async def handler(alert: Dict[str, Any]) -> None:
        """Send alert to webhook."""
        import aiohttp
        
        try:
            payload = {
                'type': 'smart_money_alert',
                'wallet_address': alert.get('wallet_address'),
                'wallet_win_rate': alert.get('wallet_win_rate'),
                'wallet_total_trades': alert.get('wallet_total_trades'),
                'wallet_total_profit': alert.get('wallet_total_profit', 0),
                'market_id': alert.get('market_id'),
                'market_question': alert.get('market_question'),
                'outcome': alert.get('outcome'),
                'amount': alert.get('amount'),
                'timestamp': alert.get('timestamp')
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(webhook_url, json=payload, timeout=10) as response:
                    if response.status == 200:
                        logger.info(f"Webhook sent successfully to {webhook_url}")
                    else:
                        logger.error(f"Webhook failed: {response.status}")
        
        except Exception as e:
            logger.error(f"Error sending webhook: {e}")
    
    handler.__name__ = f"webhook_handler({webhook_url[:30]}...)"
    return handler


def create_discord_handler(webhook_url: str) -> NotificationHandler:
    """
    Create a Discord notification handler using webhook.
    
    Args:
        webhook_url: Discord webhook URL
    
    Returns:
        Async notification handler function
    """
    async def handler(alert: Dict[str, Any]) -> None:
        """Send alert to Discord."""
        import aiohttp
        
        try:
            wallet = alert.get('wallet_address', 'Unknown')
            market_question = alert.get('market_question', 'Unknown')
            outcome = str(alert.get('outcome', 'unknown')).upper()
            amount = alert.get('amount', 0)
            win_rate = alert.get('wallet_win_rate', 0)
            total_trades = alert.get('wallet_total_trades', 0)
            total_profit = alert.get('wallet_total_profit', 0)
            
            # Format as Discord embed
            embed = {
                'title': '🎯 Smart Money Alert',
                'color': 0x00ff00,  # Green
                'fields': [
                    {
                        'name': 'Wallet',
                        'value': f'`{wallet[:16]}...`',
                        'inline': False
                    },
                    {
                        'name': 'Performance',
                        'value': f'{win_rate:.1%} win rate | {total_trades} trades | ${total_profit:,.0f} profit',
                        'inline': False
                    },
                    {
                        'name': 'Action',
                        'value': f'💰 Bought **${amount:,.0f}** of **{outcome}**',
                        'inline': False
                    },
                    {
                        'name': 'Market',
                        'value': str(market_question)[:1024],  # Discord field limit
                        'inline': False
                    }
                ],
                'timestamp': alert.get('timestamp', datetime.now().isoformat()),
                'footer': {
                    'text': 'Smart Money Tracker'
                }
            }
            
            payload = {'embeds': [embed]}
            
            async with aiohttp.ClientSession() as session:
                async with session.post(webhook_url, json=payload, timeout=10) as response:
                    if response.status == 204:
                        logger.info("Discord notification sent successfully")
                    else:
                        logger.error(f"Discord notification failed: {response.status}")
        
        except Exception as e:
            logger.error(f"Error sending Discord notification: {e}")
    
    handler.__name__ = "discord_handler"
    return handler


def create_telegram_handler(bot_token: str, chat_id: str) -> NotificationHandler:
    """
    Create a Telegram notification handler.
    
    Args:
        bot_token: Telegram bot token
        chat_id: Telegram chat ID to send messages to
    
    Returns:
        Async notification handler function
    """
    async def handler(alert: Dict[str, Any]) -> None:
        """Send alert to Telegram."""
        import aiohttp
        
        try:
            wallet = alert.get('wallet_address', 'Unknown')
            market_question = alert.get('market_question', 'Unknown')
            outcome = str(alert.get('outcome', 'unknown')).upper()
            amount = alert.get('amount', 0)
            win_rate = alert.get('wallet_win_rate', 0)
            total_trades = alert.get('wallet_total_trades', 0)
            total_profit = alert.get('wallet_total_profit', 0)
            
            # Format message with Markdown
            message = (
                f"🎯 *Smart Money Alert*\n\n"
                f"*Wallet:* `{wallet[:16]}...`\n"
                f"*Performance:* {win_rate:.1%} win rate ({total_trades} trades, ${total_profit:,.0f} profit)\n\n"
                f"*Action:* 💰 Bought ${amount:,.0f} of *{outcome}*\n\n"
                f"*Market:* {market_question}\n"
            )
            
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            payload = {
                'chat_id': chat_id,
                'text': message,
                'parse_mode': 'Markdown'
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=10) as response:
                    if response.status == 200:
                        logger.info("Telegram notification sent successfully")
                    else:
                        logger.error(f"Telegram notification failed: {response.status}")
        
        except Exception as e:
            logger.error(f"Error sending Telegram notification: {e}")
    
    handler.__name__ = "telegram_handler"
    return handler


def create_file_log_handler(log_file: str = "smart_money_alerts.log") -> NotificationHandler:
    """
    Create a file logging notification handler.
    Logs all alerts to a file for later analysis.
    
    Args:
        log_file: Path to log file
    
    Returns:
        Async notification handler function
    """
    async def handler(alert: Dict[str, Any]) -> None:
        """Log alert to file."""
        try:
            log_entry = {
                'timestamp': alert.get('timestamp', datetime.now().isoformat()),
                'wallet_address': alert.get('wallet_address'),
                'wallet_win_rate': alert.get('wallet_win_rate'),
                'wallet_total_trades': alert.get('wallet_total_trades'),
                'wallet_total_profit': alert.get('wallet_total_profit', 0),
                'market_id': alert.get('market_id'),
                'market_question': alert.get('market_question'),
                'outcome': alert.get('outcome'),
                'amount': alert.get('amount')
            }
            
            # Use sync file I/O wrapped in executor to avoid blocking
            import asyncio
            loop = asyncio.get_event_loop()
            
            def write_log():
                with open(log_file, 'a', encoding='utf-8') as f:
                    f.write(json.dumps(log_entry) + '\n')
            
            await loop.run_in_executor(None, write_log)
            
            logger.debug(f"Alert logged to {log_file}")
        
        except Exception as e:
            logger.error(f"Error logging alert to file: {e}")
    
    handler.__name__ = f"file_log_handler({log_file})"
    return handler


# Legacy aliases for backwards compatibility
# These are now deprecated - use create_* functions instead
async def webhook_notification_handler(webhook_url: str) -> NotificationHandler:
    """DEPRECATED: Use create_webhook_handler() instead."""
    logger.warning("webhook_notification_handler is deprecated, use create_webhook_handler()")
    return create_webhook_handler(webhook_url)


async def discord_notification_handler(webhook_url: str) -> NotificationHandler:
    """DEPRECATED: Use create_discord_handler() instead."""
    logger.warning("discord_notification_handler is deprecated, use create_discord_handler()")
    return create_discord_handler(webhook_url)


async def telegram_notification_handler(bot_token: str, chat_id: str) -> NotificationHandler:
    """DEPRECATED: Use create_telegram_handler() instead."""
    logger.warning("telegram_notification_handler is deprecated, use create_telegram_handler()")
    return create_telegram_handler(bot_token, chat_id)


async def file_log_notification_handler(log_file: str = "smart_money_alerts.log") -> NotificationHandler:
    """DEPRECATED: Use create_file_log_handler() instead."""
    logger.warning("file_log_notification_handler is deprecated, use create_file_log_handler()")
    return create_file_log_handler(log_file)


# ==================== ALERT FILTER ====================

class AlertFilter:
    """
    Filter system to customize which alerts should be sent.
    Allows fine-tuning of alert criteria beyond database-level filtering.
    """
    
    def __init__(self):
        self.filters: List[Callable[[Dict[str, Any]], bool]] = []
    
    def add_filter(self, filter_func: Callable[[Dict[str, Any]], bool]) -> None:
        """
        Add a custom filter function.
        
        Filter should return True if alert should be sent, False otherwise.
        Example: lambda alert: alert['amount'] >= 5000
        """
        self.filters.append(filter_func)
    
    def should_send_alert(self, alert: Dict[str, Any]) -> bool:
        """Check if alert passes all filters."""
        return all(filter_func(alert) for filter_func in self.filters)
    
    # Pre-built filter factories
    
    @staticmethod
    def min_amount_filter(min_amount: float) -> Callable[[Dict[str, Any]], bool]:
        """Filter for minimum trade amount."""
        def _filter(alert: Dict[str, Any]) -> bool:
            return alert.get('amount', 0) >= min_amount
        _filter.__name__ = f"min_amount_filter({min_amount})"
        return _filter
    
    @staticmethod
    def min_win_rate_filter(min_win_rate: float) -> Callable[[Dict[str, Any]], bool]:
        """Filter for minimum wallet win rate."""
        def _filter(alert: Dict[str, Any]) -> bool:
            return alert.get('wallet_win_rate', 0) >= min_win_rate
        _filter.__name__ = f"min_win_rate_filter({min_win_rate})"
        return _filter
    
    @staticmethod
    def min_trades_filter(min_trades: int) -> Callable[[Dict[str, Any]], bool]:
        """Filter for minimum number of trades."""
        def _filter(alert: Dict[str, Any]) -> bool:
            return alert.get('wallet_total_trades', 0) >= min_trades
        _filter.__name__ = f"min_trades_filter({min_trades})"
        return _filter
    
    @staticmethod
    def min_profit_filter(min_profit: float) -> Callable[[Dict[str, Any]], bool]:
        """Filter for minimum total profit."""
        def _filter(alert: Dict[str, Any]) -> bool:
            return alert.get('wallet_total_profit', 0) >= min_profit
        _filter.__name__ = f"min_profit_filter({min_profit})"
        return _filter
    
    @staticmethod
    def market_keyword_filter(keywords: List[str]) -> Callable[[Dict[str, Any]], bool]:
        """Filter for markets containing specific keywords."""
        def _filter(alert: Dict[str, Any]) -> bool:
            question = str(alert.get('market_question', '')).lower()
            return any(keyword.lower() in question for keyword in keywords)
        _filter.__name__ = f"market_keyword_filter({keywords})"
        return _filter
    
    @staticmethod
    def exclude_market_keyword_filter(keywords: List[str]) -> Callable[[Dict[str, Any]], bool]:
        """Filter out markets containing specific keywords."""
        def _filter(alert: Dict[str, Any]) -> bool:
            question = str(alert.get('market_question', '')).lower()
            return not any(keyword.lower() in question for keyword in keywords)
        _filter.__name__ = f"exclude_market_keyword_filter({keywords})"
        return _filter
