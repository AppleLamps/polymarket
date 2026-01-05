"""
Tests for async components (Alert System, Trade Listener, Market Resolver).

Tests cover:
- Alert system notification handling
- Alert cooldown logic
- Trade listener message processing
- Market resolver outcome determination
"""
import pytest
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any
from unittest.mock import AsyncMock, MagicMock, patch

from smart_money_tracker.async_database import AsyncDatabase
from smart_money_tracker.async_components import (
    AsyncAlertSystem,
    AsyncTradeListener,
    AsyncMarketResolver,
    AsyncMarketDiscovery,
)
from smart_money_tracker.constants import (
    TradeResult,
    TradeSide,
    MarketStatus,
    AlertConfig,
)


# ============================================================================
# ALERT SYSTEM TESTS
# ============================================================================

class TestAsyncAlertSystem:
    """Tests for async alert system."""
    
    @pytest.mark.asyncio
    async def test_add_notification_handler(self, async_database: AsyncDatabase):
        """Test adding notification handlers."""
        alert_system = AsyncAlertSystem(database=async_database)
        
        handler = AsyncMock()
        alert_system.add_notification_handler(handler)
        
        assert len(alert_system.notification_handlers) == 1
    
    @pytest.mark.asyncio
    async def test_send_alert_calls_handlers(self, async_database: AsyncDatabase):
        """Test that send_alert calls all handlers."""
        alert_system = AsyncAlertSystem(database=async_database)
        
        handler1 = AsyncMock()
        handler2 = AsyncMock()
        
        alert_system.add_notification_handler(handler1)
        alert_system.add_notification_handler(handler2)
        
        alert_data = {
            "wallet_address": "0xtest",
            "market_id": "market_001",
            "amount": 1000.0,
        }
        
        result = await alert_system.send_alert(alert_data)
        
        assert result is True
        handler1.assert_called_once_with(alert_data)
        handler2.assert_called_once_with(alert_data)
    
    @pytest.mark.asyncio
    async def test_alert_cooldown(self, async_database: AsyncDatabase):
        """Test alert cooldown prevents spam."""
        config = AlertConfig(cooldown_seconds=60)
        alert_system = AsyncAlertSystem(database=async_database, config=config)
        
        handler = AsyncMock()
        alert_system.add_notification_handler(handler)
        
        alert_data = {
            "wallet_address": "0xtest",
            "market_id": "market_001",
        }
        
        # First alert should succeed
        result1 = await alert_system.send_alert(alert_data)
        assert result1 is True
        assert handler.call_count == 1
        
        # Second alert within cooldown should be skipped
        result2 = await alert_system.send_alert(alert_data)
        assert result2 is False
        assert handler.call_count == 1  # Still 1
    
    @pytest.mark.asyncio
    async def test_cooldown_different_markets(self, async_database: AsyncDatabase):
        """Test cooldown is per wallet-market pair."""
        config = AlertConfig(cooldown_seconds=60)
        alert_system = AsyncAlertSystem(database=async_database, config=config)
        
        handler = AsyncMock()
        alert_system.add_notification_handler(handler)
        
        # Same wallet, different markets
        alert1 = {"wallet_address": "0xtest", "market_id": "market_001"}
        alert2 = {"wallet_address": "0xtest", "market_id": "market_002"}
        
        result1 = await alert_system.send_alert(alert1)
        result2 = await alert_system.send_alert(alert2)
        
        assert result1 is True
        assert result2 is True
        assert handler.call_count == 2
    
    @pytest.mark.asyncio
    async def test_handler_error_doesnt_stop_others(self, async_database: AsyncDatabase):
        """Test that one handler error doesn't prevent others."""
        alert_system = AsyncAlertSystem(database=async_database)
        
        failing_handler = AsyncMock(side_effect=Exception("Handler error"))
        success_handler = AsyncMock()
        
        alert_system.add_notification_handler(failing_handler)
        alert_system.add_notification_handler(success_handler)
        
        alert_data = {"wallet_address": "0xtest", "market_id": "market_001"}
        
        # Should not raise, but return False due to partial failure
        result = await alert_system.send_alert(alert_data)
        
        assert result is False
        success_handler.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_process_unsent_alerts(
        self,
        async_database: AsyncDatabase,
        sample_alert_data: Dict
    ):
        """Test processing unsent alerts."""
        db = async_database
        
        # Create prerequisite data
        await db.wallets.upsert(sample_alert_data['wallet_address'])
        await db.markets.upsert(
            market_id=sample_alert_data['market_id'],
            condition_id="cond",
            question="Test?",
            end_date=datetime.now() + timedelta(days=1),
        )
        
        # Create alert
        await db.alerts.insert(**sample_alert_data)
        
        # Create alert system with handler
        alert_system = AsyncAlertSystem(database=db)
        handler = AsyncMock()
        alert_system.add_notification_handler(handler)
        
        # Process alerts
        sent_count = await alert_system.process_unsent_alerts()
        
        assert sent_count == 1
        handler.assert_called_once()
        
        # Verify alert marked as sent
        unsent = await db.alerts.get_unsent()
        assert len(unsent) == 0


# ============================================================================
# TRADE LISTENER TESTS
# ============================================================================

class TestAsyncTradeListener:
    """Tests for async trade listener."""
    
    @pytest.mark.asyncio
    async def test_subscribe_to_markets(self, async_database: AsyncDatabase):
        """Test market subscription."""
        listener = AsyncTradeListener(database=async_database)
        
        await listener.subscribe_to_markets(["token_1", "token_2", "token_3"])
        
        assert len(listener.subscribed_markets) == 3
        assert "token_1" in listener.subscribed_markets
    
    @pytest.mark.asyncio
    async def test_add_callback(self, async_database: AsyncDatabase):
        """Test adding alert callbacks."""
        listener = AsyncTradeListener(database=async_database)
        
        callback = AsyncMock()
        listener.add_callback(callback)
        
        assert len(listener.callbacks) == 1
    
    @pytest.mark.asyncio
    async def test_stop(self, async_database: AsyncDatabase):
        """Test stopping the listener."""
        listener = AsyncTradeListener(database=async_database)
        listener._running = True
        
        listener.stop()
        
        assert listener._running is False


# ============================================================================
# MARKET RESOLVER TESTS
# ============================================================================

class TestAsyncMarketResolver:
    """Tests for async market resolver."""
    
    @pytest.mark.asyncio
    async def test_determine_winning_outcome_yes_wins(self, async_database: AsyncDatabase):
        """Test determining YES as winner."""
        resolver = AsyncMarketResolver(database=async_database)
        
        market_data = {
            "closed": True,
            "outcomePrices": ["1.0", "0.0"],
        }
        
        outcome = resolver.determine_winning_outcome(market_data)
        
        assert outcome == "yes"
    
    @pytest.mark.asyncio
    async def test_determine_winning_outcome_no_wins(self, async_database: AsyncDatabase):
        """Test determining NO as winner."""
        resolver = AsyncMarketResolver(database=async_database)
        
        market_data = {
            "closed": True,
            "outcomePrices": ["0.0", "1.0"],
        }
        
        outcome = resolver.determine_winning_outcome(market_data)
        
        assert outcome == "no"
    
    @pytest.mark.asyncio
    async def test_determine_winning_outcome_not_closed(self, async_database: AsyncDatabase):
        """Test that non-closed markets return None."""
        resolver = AsyncMarketResolver(database=async_database)
        
        market_data = {
            "closed": False,
            "outcomePrices": ["0.65", "0.35"],
        }
        
        outcome = resolver.determine_winning_outcome(market_data)
        
        assert outcome is None
    
    @pytest.mark.asyncio
    async def test_determine_winning_outcome_threshold(self, async_database: AsyncDatabase):
        """Test 95% threshold for clear winner."""
        resolver = AsyncMarketResolver(database=async_database)
        
        # YES at 98%
        market_data = {
            "closed": True,
            "outcomePrices": ["0.98", "0.02"],
        }
        
        outcome = resolver.determine_winning_outcome(market_data)
        assert outcome == "yes"
        
        # YES at 60% - still wins but via comparison
        market_data2 = {
            "closed": True,
            "outcomePrices": ["0.60", "0.40"],
        }
        
        outcome2 = resolver.determine_winning_outcome(market_data2)
        assert outcome2 == "yes"
    
    @pytest.mark.asyncio
    async def test_resolve_market_updates_trades(self, populated_database: AsyncDatabase):
        """Test that resolving a market updates pending trades."""
        db = populated_database
        resolver = AsyncMarketResolver(database=db)
        
        # Create a closed market with trades
        await db.markets.upsert(
            market_id="resolve_test",
            condition_id="cond",
            question="Resolution test?",
            end_date=datetime.now() - timedelta(days=1),
            status=MarketStatus.CLOSED,
        )
        
        await db.trades.insert(
            wallet_address="0xresolver_test",
            market_id="resolve_test",
            outcome="yes",
            side=TradeSide.BUY,
            amount=1000.0,
            price=0.6,
            timestamp=datetime.now(),
        )
        
        # Mock API response
        with patch.object(resolver, 'fetch_market_status', new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {
                "closed": True,
                "outcomePrices": ["1.0", "0.0"],  # YES won
            }
            
            result = await resolver.resolve_market("resolve_test")
        
        assert result is True
        
        # Check trade was updated
        trades = await db.trades.get_by_wallet("0xresolver_test")
        assert trades[0]['result'] == TradeResult.WIN.value
    
    @pytest.mark.asyncio
    async def test_stop(self, async_database: AsyncDatabase):
        """Test stopping the resolver."""
        resolver = AsyncMarketResolver(database=async_database)
        resolver._running = True
        
        resolver.stop()
        
        assert resolver._running is False


# ============================================================================
# MARKET DISCOVERY TESTS
# ============================================================================

class TestAsyncMarketDiscovery:
    """Tests for async market discovery."""
    
    @pytest.mark.asyncio
    async def test_fetch_active_markets_returns_list(self, async_database: AsyncDatabase):
        """Test that fetch returns a list (even if empty due to mock)."""
        discovery = AsyncMarketDiscovery(database=async_database)
        
        # Without mocking API, this will return empty list
        markets = await discovery.fetch_active_markets(limit=10)
        
        assert isinstance(markets, list)


# ============================================================================
# INTEGRATION TESTS
# ============================================================================

class TestComponentIntegration:
    """Integration tests for component interactions."""
    
    @pytest.mark.asyncio
    async def test_alert_flow_end_to_end(self, populated_database: AsyncDatabase):
        """Test complete alert flow from creation to send."""
        db = populated_database
        
        # 1. Create alert
        alert_id = await db.alerts.insert(
            wallet_address="0x1111111111111111111111111111111111111111",
            market_id="market_001",
            alert_type="test_alert",
            amount=5000.0,
            outcome="yes",
            wallet_win_rate=0.8,
            wallet_total_trades=20,
        )
        
        # 2. Create alert system
        alert_system = AsyncAlertSystem(database=db)
        received_alerts = []
        
        async def capture_handler(alert_data: Dict):
            received_alerts.append(alert_data)
        
        alert_system.add_notification_handler(capture_handler)
        
        # 3. Process alerts
        sent_count = await alert_system.process_unsent_alerts()
        
        assert sent_count == 1
        assert len(received_alerts) == 1
        assert received_alerts[0]['amount'] == 5000.0
    
    @pytest.mark.asyncio
    async def test_resolution_updates_wallet_stats(self, async_database: AsyncDatabase):
        """Test that resolution updates wallet statistics."""
        db = async_database
        resolver = AsyncMarketResolver(database=db)
        
        # Create wallet with trades
        wallet = "0xstats_update_test"
        await db.wallets.upsert(wallet)
        
        await db.markets.upsert(
            market_id="stats_test_market",
            condition_id="cond",
            question="Stats test?",
            end_date=datetime.now() - timedelta(days=1),
            status=MarketStatus.CLOSED,
        )
        
        # Create 5 trades
        for i in range(5):
            await db.trades.insert(
                wallet_address=wallet,
                market_id="stats_test_market",
                outcome="yes",
                side=TradeSide.BUY,
                amount=1000.0,
                price=0.6,
                timestamp=datetime.now() - timedelta(hours=i),
            )
        
        # Check initial stats
        wallet_before = await db.wallets.get(wallet)
        assert wallet_before['total_pending'] == 5
        assert wallet_before['total_wins'] == 0
        
        # Resolve market
        with patch.object(resolver, 'fetch_market_status', new_callable=AsyncMock) as mock:
            mock.return_value = {"closed": True, "outcomePrices": ["1.0", "0.0"]}
            await resolver.resolve_market("stats_test_market")
        
        # Check updated stats
        wallet_after = await db.wallets.get(wallet)
        assert wallet_after['total_wins'] == 5
        assert wallet_after['win_rate'] == 1.0
